"""Exercise the P1 equipment register, lifecycle display and schema upgrades."""

import os
import sqlite3
import unittest
from contextlib import closing
from dataclasses import replace
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from planning import Item, Review
from sample_data.p0 import p0_fixture
from storage import StaleRevisionError, Storage
from tests.fixtures.p0 import p0_store


APP = Path(__file__).resolve().parents[1] / "app.py"


class EquipmentTests(unittest.TestCase):
    """Follow saved device records and their history through edits and retirement."""

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "equipment.sqlite3"
        env = patch.dict(os.environ, {"ASSETLOGIC_DB_PATH": str(self.path)})
        env.start()
        self.addCleanup(env.stop)
        self.store = p0_store(self.path)

    def open_register(self):
        """Reopen the register with fresh widget state and the same test database."""
        app = AppTest.from_file(str(APP), default_timeout=60).run()
        app.segmented_control(key="it_view").set_value("Equipment").run()
        self.assertFalse(app.exception)
        return app

    def test_t6_expiry_preserves_priority_and_deferral_survives_reopening(self):
        laptop = self.store.get_item("LAP-001")
        saved = self.store.save_item(replace(
            laptop, category="Laptop", purchase_date="2024-02-29",
            warranty_end="2027-02-27", support_end="2027-04-30",
        ))
        reviews = self.store.list_reviews(laptop.item_id)
        plan = self.store.get_plan("PLAN-2027")
        self.assertEqual(reviews[-1].priority, "Medium")

        app = self.open_register()
        app.selectbox(key="device_id").select("LAP-001").run()

        def metrics(page, day):
            page.date_input(key="as_of").set_value(day).run()
            self.assertFalse(page.exception)
            return {m.label: m.value for m in page.metric}

        before = metrics(app, date(2027, 2, 27))
        self.assertEqual(before["Warranty"], "Due soon")
        self.assertEqual(before["IT priority"], "Medium")
        expired = metrics(app, date(2027, 2, 28))
        self.assertEqual(expired["Warranty"], "Expired")
        self.assertEqual(expired["Software / firmware support"], "Current")
        self.assertEqual(expired["IT priority"], "Medium")
        self.assertEqual(expired["Age in completed years"], "3")
        self.assertEqual(expired["IT planned date"], "Not set")
        self.assertEqual(expired["Forecast date"], "2027-02-28")
        self.assertIn("Policy fallback", [c.value for c in app.caption])
        self.assertEqual(self.store.get_item(laptop.item_id), saved)

        planned = next(box for box in app.text_input if box.label == "Planned replacement date")
        planned.set_value("2028-06-01")
        app.button(key="save_device").click().run()
        self.assertFalse(app.exception)
        reopened = self.open_register()
        reopened.selectbox(key="device_id").select("LAP-001").run()
        after = metrics(reopened, date(2027, 2, 28))
        self.assertEqual(after["Policy recommendation"], "2027-02-28")
        self.assertEqual(after["IT planned date"], "2028-06-01")
        self.assertEqual(after["Forecast date"], "2028-06-01")
        self.assertIn("IT plan", [c.value for c in reopened.caption])
        self.assertEqual(after["IT priority"], "Medium")
        self.assertEqual(self.store.list_reviews(laptop.item_id), reviews)
        self.assertEqual(self.store.get_plan("PLAN-2027"), plan)

    def test_add_edit_reopen_retire_and_reopen_in_streamlit(self):
        app = self.open_register()
        app.segmented_control(key="inventory").set_value("Add device").run()
        inputs = {
            "Device ID": "TAB-001", "Device name": "Receiving tablet", "Category": "Tablet",
            "Vendor": "Demo vendor", "Location": "Dock A", "Department": "Receiving",
            "Responsible person": "Alex", "Condition": "Good", "Lifecycle status": "In use",
            "Purchase date": "2024-02-29", "Purchase price (USD)": "0",
            "Estimated replacement cost (USD)": "1,200.05", "Warranty end": "2027-01-01",
            "Software or firmware support end": "2028-06-30",
            "Planned replacement date": "2027-09-15",
        }
        self.assertEqual({box.label for box in app.text_input}, set(inputs))
        for box in app.text_input:
            box.set_value(inputs[box.label])
        app.button(key="save_device").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox[0].value, "TAB-001")
        added = Item("TAB-001", "Receiving tablet", "Tablet", "Demo vendor", "Dock A",
                     "Receiving", "Alex", "2024-02-29", 0, 120_005, "Good", "In use",
                     "2027-01-01", "2028-06-30", "2027-09-15")
        self.assertEqual(self.store.get_item(added.item_id), added)
        fields = {box.label: box for box in app.text_input}
        self.assertTrue(fields["Device ID"].disabled)
        fields["Location"].set_value("Dock B")
        fields["Warranty end"].set_value("")
        app.button(key="save_device").click().run()
        self.assertFalse(app.exception)

        edited = replace(added, revision=2, location="Dock B", warranty_end=None)
        self.assertEqual(Storage(self.path).get_item(added.item_id), edited)
        app = self.open_register()
        app.selectbox[0].select("TAB-001").run()
        self.assertEqual(next(x.value for x in app.text_input if x.label == "Location"), "Dock B")
        review = Review("REV-T1", added.item_id, "2026-12-13", "Alex", "Low", "Moved to Dock B")
        self.store.add_review(review)
        app.checkbox(key="retire_TAB-001_2").check().run()
        app.button(key="retire_device").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.segmented_control(key="inventory").value, "Retired")
        retired = replace(edited, revision=3, lifecycle_status="Retired")
        reopened = Storage(self.path)
        self.assertNotIn("TAB-001", [item.item_id for item in reopened.list_items()])
        self.assertEqual(reopened.list_items(retired=True), (retired,))
        self.assertEqual(reopened.get_item("TAB-001"), retired)
        self.assertEqual([change.item for change in reopened.item_history("TAB-001")],
                         [added, edited, retired])
        self.assertEqual(reopened.list_reviews("TAB-001"), (review,))

        app = self.open_register()
        self.assertFalse(any(opt.startswith("TAB-001 ") for opt in app.selectbox[0].options))
        app.segmented_control(key="inventory").set_value("Retired").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox[0].value, "TAB-001")
        self.assertTrue(all(field.disabled for field in app.text_input))
        self.assertIn("Moved to Dock B", app.text[0].value)
        self.assertIn("Dock A", app.dataframe[1].value["Before"].tolist())
        self.assertEqual([b.key for b in app.button], ["refresh", "back_to_queue"])

    def test_stale_edits_retirement_and_duplicate_ids(self):
        original = self.store.get_item("LAP-001")
        latest = self.store.save_item(replace(original, department="Operations"))
        with self.assertRaises(StaleRevisionError):
            self.store.save_item(replace(original, department="IT"))
        with self.assertRaises(StaleRevisionError):
            self.store.retire_item(original.item_id, original.revision)
        with self.assertRaises(ValueError):
            self.store.add_item(original)
        self.assertEqual(self.store.save_item(latest), latest)
        retired = self.store.retire_item(latest.item_id, latest.revision)
        with self.assertRaises(ValueError):
            self.store.add_item(original)
        with self.assertRaises(StaleRevisionError):
            self.store.save_item(replace(retired, lifecycle_status="Active"))
        self.assertEqual(len(self.store.item_history(original.item_id)), 3)
        self.assertEqual(self.store.get_plan("PLAN-2027"), p0_fixture()[2])

    def test_invalid_form_does_not_write(self):
        app = self.open_register()
        app.segmented_control(key="inventory").set_value("Add device").run()
        app.text_input(key="new_device_item_id").set_value("MON-001")
        app.text_input(key="new_device_name").set_value("Monitor")
        for field, value in [("purchase_price_cents", "-1"), ("support_end", "2027-02-29"),
                             ("name", " "), ("item_id", " ")]:
            with self.subTest(field=field):
                box = app.text_input(key="new_device_" + field)
                old = box.value
                box.set_value(value)
                app.button(key="save_device").click().run()
                self.assertFalse(app.exception)
                self.assertTrue(app.error)
                self.assertIsNone(self.store.get_item("MON-001"))
                app.text_input(key="new_device_" + field).set_value(old)

    def test_existing_p0_database_keeps_ids_reviews_and_plans(self):
        # Recreate the two-column P0 items table in this disposable database.
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("DROP TABLE item_history")
            db.execute("CREATE TABLE old_items (item_id TEXT PRIMARY KEY, name TEXT NOT NULL) STRICT")
            db.execute("INSERT INTO old_items SELECT item_id, name FROM items")
            db.execute("DROP TABLE items")
            db.execute("ALTER TABLE old_items RENAME TO items")
        store = Storage(self.path)
        items, reviews, plan = p0_fixture()
        self.assertCountEqual(store.list_items(), items)
        store.retire_item("RTR-001", 1)
        reopened = Storage(self.path)
        self.assertEqual(reopened.get_plan(plan.plan_id), plan)
        self.assertEqual(reopened.list_reviews("RTR-001"), (reviews[0],))
        self.assertEqual([c.action for c in reopened.item_history("RTR-001")],
                         ["Initial record", "Retired"])
