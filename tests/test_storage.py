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
        submitted = replace(self.plan, revision=2, state="submitted", cap_cents=None)
        it.save_plan(submitted)
        self.assertEqual(finance.get_plan(plan_id), submitted)
        with self.assertRaises(ValueError):
            finance.return_cap(plan_id, 2, -1)
        finance.return_cap(plan_id, 2, 0)
        with self.assertRaises(StaleRevisionError):
            finance.return_cap(plan_id, 2, 100)
        with self.assertRaises(StaleRevisionError):
            it.save_plan(submitted)
        reopened = Storage(self.path)
        returned = reopened.get_plan(plan_id)
        self.assertIsNotNone(returned.returned_at)
        self.assertEqual(returned, replace(submitted, state="returned", cap_cents=0,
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
        reopened.return_cap(saved.plan_id, saved.revision, 250_000, "Keep a reserve")
        self.assertEqual(reopened.get_plan(saved.plan_id).cap_reason, "Keep a reserve")
        self.assertEqual(reopened.get_plan(saved.plan_id, 1), self.plan)

    def test_failed_line_rolls_back_entire_revision(self):
        store = p0_store(self.path)
        # Fail the second line's foreign key after the header and first line insert.
        bad = replace(self.plan.lines[1], source_id="missing")
        with self.assertRaises(sqlite3.IntegrityError):
            store.save_plan(replace(self.plan, revision=2, lines=(self.plan.lines[0], bad)))
        self.assertEqual(self.counts(), (2, 2, 1, 3))
        self.assertEqual(store.get_plan(self.plan.plan_id), self.plan)

    def test_unrecognized_database_left_alone(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("CREATE TABLE existing AS SELECT 42 AS value")
            with self.assertRaises(ValueError):
                Storage(self.path)
            self.assertEqual(db.execute("SELECT * FROM existing").fetchall(), [(42,)])
            self.assertEqual(db.execute("SELECT name FROM sqlite_master").fetchall(), [("existing",)])
