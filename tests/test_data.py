"""Database, validation, and CSV import/export tests."""

import os
import tempfile
import unittest
from datetime import date

from assetlogic.csv_io import decode_upload, export_inventory, import_csv, map_headers
from assetlogic.db import Database, DuplicateAssetError
from assetlogic.lifecycle import DEFAULT_LIFESPANS, DEFAULT_SETTINGS, analyze_all
from assetlogic.validation import clean_asset, parse_date, parse_money

TODAY = date(2026, 12, 8)
CATS = list(DEFAULT_LIFESPANS)
GOOD = {"asset_tag": "lap-001", "name": "ThinkPad", "category": "laptop", "department": "Sales",
        "purchase_date": "2024-01-15", "purchase_cost": "$1,250.00", "warranty_end": "01/15/2027"}


class Validation(unittest.TestCase):
    def test_clean_normalizes_values(self):
        rec, errors, warnings = clean_asset(GOOD, CATS, TODAY)
        self.assertEqual(errors, [])
        self.assertEqual(rec["asset_tag"], "LAP-001")
        self.assertEqual(rec["category"], "Laptop")
        self.assertEqual(rec["purchase_cost"], 1250.0)
        self.assertEqual(rec["warranty_end"], "2027-01-15")
        self.assertEqual(rec["status"], "Active")

    def test_missing_required_fields(self):
        _, errors, _ = clean_asset({}, CATS, TODAY)
        self.assertEqual(len(errors), 4)

    def test_problem_values_rejected(self):
        bad = dict(GOOD, purchase_date="2027-05-01", purchase_cost="-5", status="Lost")
        _, errors, _ = clean_asset(bad, CATS, TODAY)
        text = " ".join(errors)
        self.assertIn("future", text)
        self.assertIn("negative", text)
        self.assertIn("Status", text)

    def test_warranty_before_purchase_rejected(self):
        _, errors, _ = clean_asset(dict(GOOD, warranty_end="2020-01-01"), CATS, TODAY)
        self.assertTrue(any("before the purchase date" in e for e in errors))

    def test_unknown_category_is_warning_not_error(self):
        _, errors, warnings = clean_asset(dict(GOOD, category="Projector"), CATS, TODAY)
        self.assertEqual(errors, [])
        self.assertEqual(len(warnings), 1)

    def test_parsers(self):
        self.assertEqual(parse_date("3/5/2024"), date(2024, 3, 5))
        self.assertEqual(parse_date("2024-03-05 00:00:00"), date(2024, 3, 5))
        self.assertIsNone(parse_date("  "))
        self.assertEqual(parse_money("(50.00)"), -50.0)
        with self.assertRaises(ValueError):
            parse_date("next tuesday")
        with self.assertRaises(ValueError):
            parse_money("twelve")


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")
        self.rec = clean_asset(GOOD, CATS, TODAY)[0]

    def tearDown(self):
        self.db.close()

    def test_crud(self):
        aid = self.db.add_asset(self.rec)
        self.assertEqual(self.db.get_asset(aid)["asset_tag"], "LAP-001")
        self.db.update_asset(aid, dict(self.rec, department="Billing"))
        self.assertEqual(self.db.get_asset(aid)["department"], "Billing")
        self.assertTrue(self.db.delete_asset(aid))
        self.assertIsNone(self.db.get_asset(aid))

    def test_duplicate_tag_case_insensitive(self):
        self.db.add_asset(self.rec)
        with self.assertRaises(DuplicateAssetError):
            self.db.add_asset(dict(self.rec, asset_tag="lap-001"))

    def test_maintenance_deleted_with_asset(self):
        aid = self.db.add_asset(self.rec)
        self.db.add_maintenance(aid, "2026-05-01", "Battery replaced", 129.0)
        self.assertEqual(self.db.maintenance_totals(), {aid: 129.0})
        self.db.delete_asset(aid)
        self.assertEqual(self.db.maintenance_totals(), {})

    def test_policies_and_settings(self):
        self.db.set_lifespan("Projector", 8)
        self.assertEqual(self.db.get_lifespans()["Projector"], 8)
        self.db.set_setting("warranty_warning_days", 45)
        self.assertEqual(self.db.get_settings()["warranty_warning_days"], 45)
        with self.assertRaises(ValueError):
            self.db.delete_policy("Other")

    def test_data_persists_between_sessions(self):
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        try:
            db1 = Database(path)
            db1.add_asset(self.rec)
            db1.set_setting("forecast_years", 3)
            db1.close()
            db2 = Database(path)
            self.assertEqual(len(db2.list_assets()), 1)
            self.assertEqual(db2.get_settings()["forecast_years"], 3)
            db2.close()
        finally:
            os.remove(path)


class CsvImport(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")

    def tearDown(self):
        self.db.close()

    def test_normal_import(self):
        text = ("asset_tag,category,purchase_date,purchase_cost\n"
                "PC-1,Desktop,2022-01-01,900\nPC-2,Desktop,2023-01-01,950\n")
        r = import_csv(self.db, text, today=TODAY)
        self.assertEqual((r.added, r.errors), (2, []))

    def test_spreadsheet_style_headers_and_formats(self):
        text = ("Asset Tag,Type,Date Purchased,Cost,Dept,Warranty Expiration,Color\n"
                "PC-9,Desktop,03/15/2022,\"$1,100.00\",Billing,03/15/2025,Black\n")
        r = import_csv(self.db, text, today=TODAY)
        self.assertEqual(r.added, 1)
        self.assertTrue(any("Color" in w for w in r.warnings))
        a = self.db.get_asset_by_tag("PC-9")
        self.assertEqual((a["purchase_date"], a["purchase_cost"], a["department"]), ("2022-03-15", 1100.0, "Billing"))

    def test_semicolon_delimited_file(self):
        text = "asset_tag;category;purchase_date;purchase_cost\nPC-1;Desktop;2022-01-01;900\n"
        self.assertEqual(import_csv(self.db, text, today=TODAY).added, 1)

    def test_bad_rows_reported_good_rows_kept(self):
        text = ("asset_tag,category,purchase_date,purchase_cost\n"
                "PC-1,Desktop,2022-01-01,900\n"
                ",Desktop,2022-01-01,900\n"
                "PC-3,Desktop,not a date,900\n"
                "PC-1,Desktop,2022-01-01,900\n")
        r = import_csv(self.db, text, today=TODAY)
        self.assertEqual(r.added, 1)
        self.assertEqual(len(r.errors), 3)
        self.assertTrue(r.errors[0].startswith("Row 3"))

    def test_duplicates_skip_or_update(self):
        import_csv(self.db, "asset_tag,category,purchase_date,purchase_cost\nPC-1,Desktop,2022-01-01,900\n", today=TODAY)
        newer = "asset_tag,category,purchase_date,purchase_cost\nPC-1,Desktop,2022-01-01,999\n"
        self.assertEqual(import_csv(self.db, newer, "skip", TODAY).skipped, 1)
        self.assertEqual(self.db.get_asset_by_tag("PC-1")["purchase_cost"], 900)
        self.assertEqual(import_csv(self.db, newer, "update", TODAY).updated, 1)
        self.assertEqual(self.db.get_asset_by_tag("PC-1")["purchase_cost"], 999)

    def test_missing_required_column_rejected(self):
        with self.assertRaises(ValueError) as ctx:
            import_csv(self.db, "asset_tag,category\nPC-1,Desktop\n", today=TODAY)
        self.assertIn("purchase_date", str(ctx.exception))

    def test_empty_file_rejected(self):
        with self.assertRaises(ValueError):
            import_csv(self.db, "", today=TODAY)

    def test_excel_encodings(self):
        self.assertTrue(decode_upload("﻿asset_tag\n".encode("utf-8")).startswith("asset_tag"))
        self.assertIn("é", decode_upload("Café".encode("cp1252")))

    def test_header_mapping(self):
        self.assertEqual(map_headers(["Asset ID", "EOS Date"]), {"Asset ID": "asset_tag", "EOS Date": "support_end"})


class CsvExport(unittest.TestCase):
    def test_export_round_trip(self):
        db = Database(":memory:")
        import_csv(db, "asset_tag,category,purchase_date,purchase_cost,notes\n"
                       "PC-1,Desktop,2020-01-01,900,\"has, comma\"\n", today=TODAY)
        analyses = analyze_all(db.list_assets(), db.get_lifespans(), DEFAULT_SETTINGS, TODAY)
        text = export_inventory(analyses)
        self.assertIn("replacement_date", text.splitlines()[0])
        db2 = Database(":memory:")
        r = import_csv(db2, text, today=TODAY)  # exported file can be imported again
        self.assertEqual(r.added, 1)
        self.assertEqual(db2.get_asset_by_tag("PC-1")["notes"], "has, comma")
        db.close()
        db2.close()


if __name__ == "__main__":
    unittest.main()
