"""Backups must remain portable and leave existing data recoverable."""

import os
import sqlite3
import unittest
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import streamlit as st
from streamlit.testing.v1 import AppTest

from plan_csv import export_plan_csv
from planning import Item, revise_expense
from storage import StaleRevisionError, Storage
from tests.fixtures import require_record
from tests.test_purchases import CAMERAS, REVIEW


APP = Path(__file__).resolve().parents[1] / "app.py"


def records(path):
    """Include row IDs in the comparison because they order same-day reviews."""
    with closing(sqlite3.connect(path)) as db:
        tables = db.execute("SELECT name FROM sqlite_schema WHERE type = 'table'")
        return {name: db.execute(f"SELECT rowid, * FROM {name} ORDER BY rowid").fetchall()
                for name, in tables}


class BackupTests(unittest.TestCase):
    """Exercise transfer and recovery between two disposable databases."""

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.source = Storage(self.root / "source.sqlite3")
        self.dest = Storage(self.root / "destination.sqlite3")

    def test_full_transfer_repeat_restart_and_recovery(self):
        src = self.source
        order = src.add_item(Item("CAM-1", "Cameras", department="Facilities", record_type="request"))
        saved = src.save_request(order, CAMERAS)
        src.add_review(replace(REVIEW, request_decision="Approved"), expected_revision=saved.revision)
        approved = require_record(src.get_item("CAM-1"))
        issued = src.acquire_request("CAM-1", approved.revision, "2027-07-01")
        pending = src.submit_plan(require_record(src.get_plan("PLAN-2027")))
        src.return_cap(pending, 250_000, "Keep the router")
        original = require_record(src.get_plan("PLAN-2027"))
        src.save_revision(revise_expense(original, "L1", "defer", 2028))
        src.create_plan(2028)
        src.add_item(Item("ZERO", "Spare", purchase_price_cents=0))
        before = src.path.read_bytes()
        data = src.create_backup()
        self.dest.add_item(Item("LOCAL", "Keep a recovery copy"))
        previous = records(self.dest.path)
        preview = self.dest.preview_backup(data)
        self.assertEqual(preview.revisions, 4)
        self.assertEqual(records(self.dest.path), previous)
        recovery = self.dest.restore_backup(data, preview)
        self.assertEqual(records(recovery), previous)
        dest = Storage(self.dest.path)
        self.assertEqual(records(dest.path), records(src.path))
        self.assertEqual(dest.acquired_items("CAM-1"), issued)
        transferred = require_record(dest.get_plan("PLAN-2027", original.snapshot_id))
        self.assertEqual(export_plan_csv(transferred), export_plan_csv(original))
        self.assertEqual(require_record(dest.get_plan("PLAN-2027")).cap_reason, "Keep the router")
        self.assertEqual(require_record(dest.get_plan("PLAN-2028")).state, "draft")
        with self.assertRaises(StaleRevisionError):
            dest.restore_backup(data, preview)
        dest.restore_backup(data, dest.preview_backup(data))
        self.assertEqual(records(dest.path), records(src.path))
        dest.save_item(replace(require_record(dest.get_item("ZERO")), name="Edited independently"))
        self.assertEqual(require_record(Storage(dest.path).get_item("ZERO")).name, "Edited independently")
        self.assertEqual(src.path.read_bytes(), before)
        undo = recovery.read_bytes()
        dest.restore_backup(undo, dest.preview_backup(undo))
        self.assertEqual(records(Storage(dest.path).path), previous)

    def test_non_demo_database_replaces_seed_and_stays_unseeded(self):
        empty = Storage(self.root / "empty.sqlite3", seed_demo=False)
        empty.add_item(Item("UNIQUE", "Only this record"))
        data = empty.create_backup()
        self.dest.restore_backup(data, self.dest.preview_backup(data))
        self.assertEqual(records(Storage(self.dest.path).path), records(empty.path))

    def test_rejects_damaged_unrelated_or_modified_schema_and_broken_links(self):
        data = self.source.create_backup()
        before = self.dest.path.read_bytes()
        bad = [b"not a backup", data[:1024], self.source.path.read_bytes()]
        temp = self.root / "bad.sqlite3"
        for statement in ["DROP TABLE reviews", "ALTER TABLE items ADD COLUMN unexpected TEXT",
                          "CREATE VIEW extra AS SELECT name FROM items",
                          "UPDATE plan_revisions SET carry_baseline = 'broken'",
                          "UPDATE reviews SET item_id = 'unavailable'"]:
            temp.write_bytes(data)
            with closing(sqlite3.connect(temp)) as db, db:
                db.execute(statement)
            bad.append(temp.read_bytes())
        preview = self.dest.preview_backup(data)
        for i, content in enumerate(bad):
            with self.subTest(example=i):
                with self.assertRaises((ValueError, sqlite3.Error)):
                    self.dest.preview_backup(content)
                with self.assertRaises((ValueError, sqlite3.Error)):
                    self.dest.restore_backup(content, preview)
                self.assertEqual(self.dest.path.read_bytes(), before)

    def test_stale_preview_and_stale_same_revision_form(self):
        content = self.source.create_backup()
        preview = self.dest.preview_backup(content)
        self.source.add_item(Item("SECOND", "Another file"))
        with self.assertRaises(StaleRevisionError):
            self.dest.restore_backup(self.source.create_backup(), preview)
        other = Storage(self.dest.path)
        other.add_item(Item("LOCAL", "Changed since preview"))
        with self.assertRaises(StaleRevisionError):
            self.dest.restore_backup(content, preview)
        self.assertIsNotNone(other.get_item("LOCAL"))
        # Both files have the same plan ID and revision. A restore must still
        # invalidate a form opened against the previous database.
        plan = require_record(other.get_plan("PLAN-2027"))
        self.dest.restore_backup(content, self.dest.preview_backup(content))
        with self.assertRaises(StaleRevisionError):
            other.submit_plan(plan)
        self.assertEqual(Storage(other.path).get_plan("PLAN-2027"), plan)

    def test_failed_recovery_or_restore_cannot_leave_partial_changes(self):
        def fail_mid_restore(db, source):
            """Fail after a write so the test exercises transaction rollback."""
            db.execute("DELETE FROM reviews")
            raise sqlite3.OperationalError("interrupted")

        content = self.source.create_backup()
        preview = self.dest.preview_backup(content)
        before = self.dest.path.read_bytes()
        with patch("backup.save_recovery", side_effect=OSError("out of space")):
            with self.assertRaises(OSError):
                self.dest.restore_backup(content, preview)
        self.assertEqual(self.dest.path.read_bytes(), before)
        with patch("backup.replace_records", side_effect=fail_mid_restore):
            with self.assertRaises(sqlite3.OperationalError):
                self.dest.restore_backup(content, preview)
        self.assertEqual(self.dest.path.read_bytes(), before)

    def test_it_download_upload_confirm_and_old_tab(self):
        def app():
            return AppTest.from_file(str(APP), default_timeout=60).run()

        self.source.add_item(Item("PORTABLE", "From the other installation"))
        with patch.dict(os.environ, {"ASSETLOGIC_DB_PATH": str(self.source.path)}):
            first = app()
            with patch("streamlit.download_button", wraps=st.download_button) as download:
                first.segmented_control(key="it_view").set_value("Backup & restore").run()
            self.assertFalse(first.exception)
            data = download.call_args.args[1]
            name = download.call_args.kwargs["file_name"]
        with patch.dict(os.environ, {"ASSETLOGIC_DB_PATH": str(self.dest.path)}):
            stale = app()
            stale.segmented_control(key="it_view").set_value("Annual plan").run()
            second = app()
            second.segmented_control(key="it_view").set_value("Backup & restore").run()
            second.file_uploader[0].set_value((name, b"broken", "application/vnd.sqlite3")).run()
            self.assertTrue(second.error)
            self.assertNotIn("Restore backup", [b.label for b in second.button])
            second.file_uploader[0].set_value((name, data, "application/vnd.sqlite3")).run()
            self.assertFalse(second.exception)
            self.assertTrue(second.button(key="restore_backup").disabled)
            second.checkbox[0].check().run()
            self.assertFalse(second.button(key="restore_backup").disabled)
            self.assertIsNone(self.dest.get_item("PORTABLE"))
            second.button(key="restore_backup").click().run()
            self.assertFalse(second.exception)
            self.assertTrue(second.success)
            self.assertEqual(records(self.dest.path), records(self.source.path))
            second.run()
            self.assertEqual(len(list((self.root / "backups").glob("*.sqlite3"))), 1)
            stale.button(key="submit").click().run()
            self.assertFalse(stale.exception)
            self.assertTrue(stale.warning)
            self.assertEqual(records(self.dest.path), records(self.source.path))
