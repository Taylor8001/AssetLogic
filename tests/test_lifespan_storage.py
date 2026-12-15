"""Check device lifespans across edits, lifecycle decisions and older data formats."""

import json
import sqlite3
import unittest
from contextlib import closing
from dataclasses import replace
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from equipment_csv import export_equipment_csv, parse_equipment_csv
from lifecycle import evaluate_lifecycle
from planning import MAX_LIFESPAN_YEARS, Item
from storage import StaleRevisionError, Storage


LAPTOP = Item("MY-LAP", "Test laptop", category="Laptop", purchase_date="2024-02-29")
AS_OF = date(2027, 2, 28)


class LifespanTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "register.sqlite3"
        self.store = Storage(self.path, seed_demo=False)

    def test_override_preserves_it_date_and_clearing_restores_category_policy(self):
        initial = self.store.add_item(replace(LAPTOP, lifespan_years=4))
        edited = self.store.save_item(replace(initial, lifespan_years=5,
                                              planned_replacement_date="2030-06-01"))
        reopened = Storage(self.path)
        self.assertEqual(reopened.get_item(initial.item_id), edited)
        self.assertEqual(evaluate_lifecycle(initial, AS_OF).forecast_date, "2028-02-29")
        dates = evaluate_lifecycle(edited, AS_OF)
        self.assertEqual((dates.policy_date, dates.forecast_date), ("2029-02-28", "2030-06-01"))
        with self.assertRaises(StaleRevisionError):
            self.store.save_item(replace(initial, lifespan_years=6))
        cleared = reopened.save_item(replace(edited, lifespan_years=None))
        self.assertEqual(evaluate_lifecycle(cleared, AS_OF).policy_date, "2027-02-28")
        self.assertEqual([c.item.lifespan_years for c in reopened.item_history(initial.item_id)],
                         [4, 5, None])

    def test_unlisted_category_and_invalid_values(self):
        other = replace(LAPTOP, category="Scanner", lifespan_years=6)
        self.assertEqual(evaluate_lifecycle(other, AS_OF).policy_date, "2030-02-28")
        self.assertIsNone(evaluate_lifecycle(replace(other, purchase_date=None), AS_OF).policy_date)
        for invalid in (True, 0, -1, 2.5, MAX_LIFESPAN_YEARS + 1):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                replace(LAPTOP, lifespan_years=invalid)
        with self.assertRaises(ValueError):
            replace(other, record_type="subscription")

    def test_csv_preserves_overrides_and_accepts_previous_template(self):
        custom = replace(LAPTOP, item_id="CUSTOM", lifespan_years=7)
        data = export_equipment_csv([LAPTOP, custom])
        # Earlier CSVs omitted the trailing lifespan column entirely.
        old = b"\n".join(line.rsplit(b",", 1)[0] for line in data.splitlines())
        self.assertEqual(parse_equipment_csv(old).items, [LAPTOP, replace(custom, lifespan_years=None)])
        for bad in (b"0", b"3.5", b"101", b"abc"):
            with self.subTest(bad=bad):
                invalid = data.rsplit(b",", 1)[0] + b"," + bad
                result = self.store.equipment_csv(invalid, confirm=True)
                self.assertEqual([(e["Row"], e["Field"]) for e in result.errors], [(3, "lifespan_years")])
                self.assertEqual(self.store.list_items(), ())
        self.assertFalse(self.store.equipment_csv(data, confirm=True).errors)
        self.assertEqual(self.store.get_item(custom.item_id), custom)

    def test_previous_database_and_backup_upgrade_without_rewriting_history(self):
        self.store.add_item(LAPTOP)
        old_path = self.path.with_name("previous.sqlite3")
        old_path.write_bytes(self.store.create_backup())
        # Reconstruct an old backup, including the original JSON snapshot format.
        with closing(sqlite3.connect(old_path)) as db, db:
            db.execute("ALTER TABLE items DROP COLUMN lifespan_years")
            original = json.loads(db.execute("SELECT snapshot FROM item_history").fetchone()[0])
            del original["lifespan_years"]
            db.execute("UPDATE item_history SET snapshot = ?", (json.dumps(original),))
        old_backup = old_path.read_bytes()
        upgraded = Storage(old_path)
        self.assertEqual(upgraded.list_items(), (LAPTOP,))
        self.assertEqual([c.item for c in upgraded.item_history(LAPTOP.item_id)], [LAPTOP])
        self.assertEqual(evaluate_lifecycle(upgraded.get_item(LAPTOP.item_id), AS_OF).lifespan_years, 3)

        edited = self.store.save_item(replace(LAPTOP, lifespan_years=5))
        preview = self.store.preview_backup(old_backup)
        recovery = self.store.restore_backup(old_backup, preview).read_bytes()
        self.assertEqual(Storage(self.path).list_items(), (LAPTOP,))
        self.store.restore_backup(recovery, self.store.preview_backup(recovery))
        self.assertEqual(Storage(self.path).list_items(), (edited,))

    def test_backup_rejects_a_lifespan_on_a_subscription(self):
        self.store.add_item(Item("LICENSE", "Design app", record_type="subscription"))
        upload = self.path.with_name("invalid.sqlite3")
        upload.write_bytes(self.store.create_backup())
        with closing(sqlite3.connect(upload)) as db, db:
            db.execute("UPDATE items SET lifespan_years = 4")
        with self.assertRaisesRegex(ValueError, "lifespan"):
            self.store.preview_backup(upload.read_bytes())
