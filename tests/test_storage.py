"""Verify SQLite initialization, upgrades and transactional plan history."""

import os
import sqlite3
import unittest
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from planning import revise_expense
from sample_data import demo
from sample_data.p0 import p0_fixture
from storage import StaleRevisionError, Storage
from tests.fixtures import require_record
from tests.fixtures.p0 import p0_store


class StorageTests(unittest.TestCase):
    """Check durable state across independent connections to a disposable file."""

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "demo.sqlite3"
        _, _, self.plan = p0_fixture()

    def counts(self):
        """Count items, reviews, revisions and lines directly, bypassing app filters."""
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute(
                """SELECT (SELECT count(*) FROM items), (SELECT count(*) FROM reviews),
                          (SELECT count(*) FROM plan_revisions), (SELECT count(*) FROM plan_lines)"""
            ).fetchone()

    def test_reopen_keeps_edits_and_seeds_only_once(self):
        with patch.dict(os.environ, {"ASSETLOGIC_DB_PATH": str(self.path)}):
            first = Storage()
            self.assertEqual(self.counts(), (5, 11, 1, 3))
            self.assertEqual(first.get_plan(self.plan.plan_id), demo.PLAN)
            edited = replace(demo.ROUTER, name="IT's router")
            history = first.list_reviews(edited.item_id)
            inventory = first.list_items()
            first.save_item(edited)
            review = replace(history[-1], review_id="REV-R2", reviewed_on="2026-12-13")
            first.add_review(review)
            second = Storage()
            self.assertEqual(self.counts(), (5, 12, 1, 3))
            self.assertCountEqual(second.list_items(), [
                replace(edited, revision=2) if item == demo.ROUTER else item for item in inventory])
            self.assertEqual(second.item_history(edited.item_id)[0].item, demo.ROUTER)
            self.assertEqual(second.list_reviews(edited.item_id), (*history, review))
            self.assertEqual(second.get_plan(self.plan.plan_id), demo.PLAN)

    def test_submission_cap_and_history_across_connections(self):
        it = p0_store(self.path)
        finance = Storage(self.path)
        plan_id = self.plan.plan_id
        submitted = replace(self.plan, snapshot_id=2, state="submitted", cap_cents=None)
        it.save_plan(submitted)
        self.assertEqual(finance.get_plan(plan_id), submitted)
        with self.assertRaises(ValueError):
            finance.return_cap(submitted, -1)
        self.assertEqual(finance.return_cap(submitted, 0), 2)
        with self.assertRaises(StaleRevisionError):
            finance.return_cap(submitted, 100)
        with self.assertRaises(StaleRevisionError):
            it.save_plan(submitted)
        reopened = Storage(self.path)
        returned = require_record(reopened.get_plan(plan_id))
        self.assertIsNotNone(returned.returned_at)
        self.assertEqual(returned, replace(submitted, state="returned", revision=2, cap_cents=0,
                                           returned_at=returned.returned_at))
        self.assertEqual(reopened.get_plan(plan_id, 1), self.plan)
        self.assertEqual(self.counts(), (2, 2, 2, 6))

    def test_no_reseed_for_initialized_empty_database(self):
        Storage(self.path, seed_demo=False)
        self.assertEqual(Storage(self.path).list_items(), ())
        self.assertEqual(self.counts(), (0, 0, 0, 0))

    def test_revision_keeps_return_terms_until_explicit_resubmission(self):
        store = p0_store(self.path)
        preview = revise_expense(self.plan, "L1", "planned")
        with self.assertRaises(ValueError):
            store.save_revision(self.plan)
        with self.assertRaises(StaleRevisionError):
            store.save_revision(replace(preview, cap_cents=320_000))
        self.assertEqual(self.counts(), (2, 2, 1, 3))
        saved = store.save_revision(preview)
        self.assertEqual(saved.cap_cents, self.plan.cap_cents)
        with self.assertRaises(StaleRevisionError):
            store.save_revision(preview)
        request = store.submit_plan(saved)
        self.assertEqual((request.state, request.cap_cents), ("submitted", None))
        self.assertEqual(request.lines, saved.lines)
        self.assertEqual(store.get_plan(saved.plan_id, 2), saved)
        self.assertEqual(store.get_plan(saved.plan_id, 1), self.plan)

    def test_existing_database_gains_timestamp_without_redating_history(self):
        p0_store(self.path)
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("ALTER TABLE plan_revisions DROP COLUMN submitted_at")
            db.execute("ALTER TABLE plan_revisions DROP COLUMN cap_reason")
            db.execute("ALTER TABLE plan_revisions DROP COLUMN returned_at")
        store = Storage(self.path)
        self.assertEqual(store.get_plan(self.plan.plan_id), self.plan)
        saved = store.submit_plan(self.plan)
        self.assertIsNotNone(saved.submitted_at)
        reopened = Storage(self.path)
        self.assertEqual(reopened.get_plan(saved.plan_id), saved)
        reopened.return_cap(saved, 250_000, "Keep a reserve")
        self.assertEqual(require_record(reopened.get_plan(saved.plan_id)).cap_reason, "Keep a reserve")
        self.assertEqual(reopened.get_plan(saved.plan_id, 1), self.plan)

    def test_failed_line_rolls_back_entire_revision(self):
        store = p0_store(self.path)
        # Fail the second line's foreign key after the header and first line insert.
        bad = replace(self.plan.lines[1], source_id="missing")
        with self.assertRaises(sqlite3.IntegrityError):
            store.save_plan(replace(self.plan, snapshot_id=2, state="revised", lines=(self.plan.lines[0], bad)))
        self.assertEqual(self.counts(), (2, 2, 1, 3))
        self.assertEqual(store.get_plan(self.plan.plan_id), self.plan)

    def test_unrecognized_database_left_alone(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("CREATE TABLE existing AS SELECT 42 AS value")
            with self.assertRaises(ValueError):
                Storage(self.path)
            self.assertEqual(db.execute("SELECT * FROM existing").fetchall(), [(42,)])
            self.assertEqual(db.execute("SELECT name FROM sqlite_master").fetchall(), [("existing",)])

    def test_pending_correction_checks_status_inside_the_write_transaction(self):
        it = p0_store(self.path)
        finance = Storage(self.path)
        pending = it.submit_plan(self.plan)
        preview = revise_expense(pending, "L1", "defer", 2028)
        append = it.save_plan

        def return_cap_before_write(snapshot, **kwargs):
            # The snapshot ID stays the same between IT's preliminary read
            # and its write lock, even though Finance has answered in that gap.
            finance.return_cap(pending, 250_000, "Approved limit")
            append(snapshot, **kwargs)

        with patch.object(it, "save_plan", side_effect=return_cap_before_write):
            with self.assertRaises(StaleRevisionError):
                it.save_revision(preview)
        saved = require_record(Storage(self.path).get_plan(pending.plan_id))
        self.assertEqual((saved.revision, saved.state, saved.cap_cents), (2, "returned", 250_000))
        self.assertEqual(saved.lines, pending.lines)

    def test_pending_correction_cannot_repeat_or_replace_another_correction(self):
        store = p0_store(self.path)
        pending = store.submit_plan(self.plan)
        with self.assertRaises(ValueError):
            store.save_revision(pending)
        with self.assertRaises(StaleRevisionError):
            store.submit_plan(pending)
        preview = revise_expense(pending, "L1", "defer", 2028)
        saved = store.save_revision(preview)
        with self.assertRaises(StaleRevisionError):
            store.save_revision(preview)
        with self.assertRaises(StaleRevisionError):
            store.save_revision(revise_expense(pending, "L1", "planned"))
        self.assertEqual(store.finance_overview(), (saved, self.plan))
        self.assertEqual(store.get_plan(pending.plan_id, 2), pending)

    def test_only_successful_returns_advance_revision_across_years_and_restart(self):
        store = p0_store(self.path)
        plan_id = self.plan.plan_id
        with self.assertRaises(StaleRevisionError):
            store.submit_plan(replace(self.plan, revision=33))
        pending = store.submit_plan(self.plan)
        corrected = store.save_revision(revise_expense(pending, "L1", "defer", 2028))
        self.assertEqual((pending.revision, corrected.revision), (1, 1))
        self.assertNotEqual(pending.snapshot_id, corrected.snapshot_id)
        with self.assertRaises(StaleRevisionError):
            store.return_cap(replace(corrected, revision=33), 250_000)
        with self.assertRaises(StaleRevisionError):
            store.return_cap(pending, 250_000)
        self.assertEqual(store.return_cap(corrected, 250_000), 2)
        with self.assertRaises(StaleRevisionError):
            store.return_cap(corrected, 100_000)
        returned = store.get_plan(plan_id)
        updated = store.save_revision(revise_expense(returned, "L1", "planned"))
        next_request = store.submit_plan(updated)
        self.assertEqual((returned.revision, updated.revision, next_request.revision), (2, 2, 2))
        self.assertEqual(store.return_cap(next_request, 0), 3)
        other = store.submit_plan(store.create_plan(2028))
        self.assertEqual(other.revision, 0)
        self.assertEqual(store.return_cap(other, 75_000), 1)
        reopened = Storage(self.path)
        self.assertEqual(require_record(reopened.get_plan(other.plan_id)).revision, 1)
        self.assertEqual(require_record(reopened.get_plan(plan_id)).revision, 3)
        self.assertEqual(reopened.get_plan(plan_id, pending.snapshot_id), pending)
        self.assertEqual(reopened.get_plan(plan_id, returned.snapshot_id), returned)
        self.assertEqual(reopened.get_plan(plan_id, updated.snapshot_id), updated)

    def test_return_rechecks_lines_even_when_snapshot_id_and_totals_are_unchanged(self):
        store = p0_store(self.path)
        pending = store.submit_plan(self.plan)
        # Simulate another writer modifying a line behind the open Finance form.
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE plan_lines SET reason = ? WHERE plan_id = ? AND revision = ? AND position = 0",
                       ("New technical risk", pending.plan_id, pending.snapshot_id))
        with self.assertRaises(StaleRevisionError):
            store.return_cap(pending, 250_000)
        latest = store.get_plan(pending.plan_id)
        self.assertEqual((latest.revision, latest.state, latest.cap_cents), (1, "submitted", None))
        self.assertEqual(store.return_cap(latest, 250_000), 2)
