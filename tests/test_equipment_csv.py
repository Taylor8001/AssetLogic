"""Test equipment CSV round trips and all-or-nothing imports using the sample template."""

import csv
import os
import sqlite3
import unittest
from contextlib import closing
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from equipment_csv import HEADERS, export_equipment_csv, parse_equipment_csv
from planning import Item
from storage import Storage
from tests.fixtures.p0 import p0_store


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (ROOT / "sample_data" / "equipment_template.csv").read_bytes()
# Keep the first device valid so a row-by-row importer would leave a partial batch.
IMPOSSIBLE = TEMPLATE.replace(b"2025-06-01", b"2025-02-29")
EXISTING = TEMPLATE.replace(b"SW-102", b"RTR-001")


class EquipmentCSVTests(unittest.TestCase):
    """Check add-only validation at both preview and confirmation."""

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "host.sqlite3"
        env = patch.dict(os.environ, {"ASSETLOGIC_DB_PATH": str(self.path)})
        env.start()
        self.addCleanup(env.stop)
        self.store = p0_store(self.path)

    def csv_page(self):
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
        app.segmented_control(key="it_view").set_value("Equipment").run()
        app.segmented_control(key="inventory").set_value("CSV import & export").run()
        self.assertFalse(app.exception)
        return app

    def snapshot(self):
        """Capture file bytes and SQL contents to detect writes during a failed import."""
        with closing(sqlite3.connect(self.path)) as db:
            return self.path.read_bytes(), tuple(db.iterdump())

    def test_t3_mixed_batch_and_existing_id_cannot_change_database(self):
        original = self.snapshot()
        router = self.store.get_item("RTR-001")
        app = self.csv_page()
        for upload, column in [(IMPOSSIBLE, "purchase_date"), (EXISTING, "item_id")]:
            with self.subTest(column=column):
                app.file_uploader[0].set_value(("batch.csv", upload, "text/csv")).run()
                self.assertFalse(app.exception)
                self.assertTrue(app.error)
                self.assertNotIn("Import all devices", [button.label for button in app.button])
                errors = app.dataframe[0].value
                self.assertEqual(list(errors["Row"]), [3])
                self.assertEqual(list(errors["Field"]), [column])
                self.assertEqual(len(app.dataframe[1].value), 2)
                self.assertEqual(self.snapshot(), original)
                # Confirmation must reject the same invalid bytes even outside the UI.
                result = self.store.equipment_csv(upload, confirm=True)
                self.assertEqual([(e["Row"], e["Field"]) for e in result.errors], [(3, column)])
                reopened = Storage(self.path)
                self.assertIsNone(reopened.get_item("TAB-101"))
                self.assertEqual(reopened.get_item("RTR-001"), router)
                self.assertEqual(self.snapshot(), original)

    def test_t3_template_preview_confirm_and_export_round_trip(self):
        app = self.csv_page()
        self.assertEqual([b.label for b in app.download_button],
                         ["Download example template", "Export active inventory"])
        before = self.snapshot()
        app.file_uploader[0].set_value(("valid.csv", TEMPLATE, "text/csv")).run()
        self.assertFalse(app.exception)
        self.assertEqual(list(app.dataframe[0].value["item_id"]), ["TAB-101", "SW-102"])
        self.assertEqual(self.snapshot(), before)
        next(b for b in app.button if b.label == "Import all devices").click().run()
        self.assertFalse(app.exception)
        self.assertTrue(app.success)
        app.run()
        self.assertNotIn("Import all devices", [b.label for b in app.button])
        reopened = Storage(self.path)
        active = reopened.list_items()
        self.assertEqual(len(active), 4)
        self.assertEqual(len(reopened.item_history("TAB-101")), 1)
        self.assertEqual(reopened.get_item("TAB-101").purchase_price_cents, 0)
        self.assertIsNone(reopened.get_item("SW-102").purchase_price_cents)

        exported = export_equipment_csv(active)
        reader = csv.DictReader(StringIO(exported.decode("utf-8"), newline=""))
        self.assertEqual(tuple(reader.fieldnames), HEADERS)
        rows = {r["item_id"]: r for r in reader}
        self.assertEqual(rows["TAB-101"]["location"], "Dock A, Chicago")
        self.assertEqual(rows["TAB-101"]["purchase_price_usd"], "0.00")
        self.assertEqual(rows["TAB-101"]["replacement_cost_usd"], "425.50")
        self.assertEqual(rows["SW-102"]["purchase_price_usd"], "")
        self.assertEqual(rows["SW-102"]["replacement_cost_usd"], "0.00")
        copy = Storage(self.path.with_name("copy.sqlite3"), seed_demo=False)
        self.assertFalse(copy.equipment_csv(exported, confirm=True).errors)
        self.assertEqual(copy.list_items(), active)

    def test_all_errors_collected_across_rows(self):
        invalid = (IMPOSSIBLE.replace(b"SW-102", b"TAB-101")
                   .replace(b"0.00,425.50", b"-1.00,-2.50"))
        batch = self.store.equipment_csv(invalid, confirm=True)
        self.assertEqual({(e["Row"], e["Field"]) for e in batch.errors}, {
            (2, "purchase_price_usd"), (2, "replacement_cost_usd"),
            (3, "item_id"), (3, "purchase_date"),
        })
        self.assertEqual(len(self.store.list_items()), 2)

    def test_revalidate_after_preview_and_exclude_non_active_equipment(self):
        self.assertFalse(self.store.equipment_csv(TEMPLATE).errors)
        other = Storage(self.path)
        subscription = other.add_item(Item("SW-102", "License", record_type="subscription"))
        retired = other.retire_item("LAP-001", 1)
        before = self.snapshot()
        for content in (TEMPLATE, TEMPLATE.replace(b"SW-102", b"LAP-001")):
            result = self.store.equipment_csv(content, confirm=True)
            self.assertEqual(result.errors[0]["Field"], "item_id")
            self.assertEqual(self.snapshot(), before)
        self.assertEqual(export_equipment_csv([retired, subscription]),
                         export_equipment_csv([]))

    def test_malformed_batches_fail_closed(self):
        for content in (b"", b"\xff", TEMPLATE.splitlines()[0], TEMPLATE + b'"unfinished',
                        TEMPLATE.replace(b"item_id,", b"name,"), TEMPLATE + b"too,few",
                        TEMPLATE.replace(b"SW-102,", b","), TEMPLATE.replace(b"Active", b"Retired")):
            with self.subTest(content=content[:25]):
                self.assertTrue(self.store.equipment_csv(content, confirm=True).errors)
                self.assertEqual(len(self.store.list_items()), 2)
        self.assertFalse(parse_equipment_csv(b"\xef\xbb\xbf" + TEMPLATE).errors)

    def test_database_error_on_second_row_rolls_back_items_and_history(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("""CREATE TRIGGER fail_history BEFORE INSERT ON item_history
                          WHEN NEW.item_id = 'SW-102'
                          BEGIN SELECT RAISE(ABORT, 'simulated failure'); END""")
        before = self.snapshot()
        with self.assertRaisesRegex(sqlite3.IntegrityError, "simulated failure"):
            self.store.equipment_csv(TEMPLATE, confirm=True)
        self.assertEqual(self.snapshot(), before)
