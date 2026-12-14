"""End-to-end tests of the browser interface using Flask's test client."""

import io
import unittest
from datetime import date

from assetlogic.web import create_app

TODAY = date(2026, 12, 8)


class WebTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(":memory:", today=TODAY)
        self.client = self.app.test_client()
        self.db = self.app.extensions["assetlogic_db"]

    def tearDown(self):
        self.db.close()

    def add(self, **kw):
        data = {"asset_tag": "LAP-100", "category": "Laptop", "status": "Active",
                "purchase_date": "2024-02-01", "purchase_cost": "1200"}
        data.update(kw)
        return self.client.post("/assets/new", data=data, follow_redirects=True)

    def test_empty_dashboard_offers_import(self):
        r = self.client.get("/")
        self.assertIn(b"No assets yet", r.data)

    def test_all_pages_load_with_sample_data(self):
        self.client.post("/sample-data")
        self.assertEqual(len(self.db.list_assets()), 49)
        for url in ["/", "/assets", "/assets/1", "/assets/1/edit", "/assets/new", "/import",
                    "/lifecycle", "/reports", "/reports/summary", "/settings"]:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_add_edit_delete_asset(self):
        r = self.add()
        self.assertIn(b"Asset LAP-100 added", r.data)
        aid = self.db.get_asset_by_tag("LAP-100")["id"]
        data = dict(asset_tag="LAP-100", category="Laptop", status="In Repair",
                    purchase_date="2024-02-01", purchase_cost="1200")
        r = self.client.post(f"/assets/{aid}/edit", data=data, follow_redirects=True)
        self.assertIn(b"updated", r.data)
        self.assertEqual(self.db.get_asset(aid)["status"], "In Repair")
        r = self.client.post(f"/assets/{aid}/delete", follow_redirects=True)
        self.assertIn(b"deleted", r.data)
        self.assertIsNone(self.db.get_asset(aid))

    def test_invalid_form_shows_errors_and_keeps_input(self):
        r = self.add(purchase_cost="abc", name="Keep me")
        self.assertIn(b"not a valid amount", r.data)
        self.assertIn(b"Keep me", r.data)
        self.assertEqual(self.db.list_assets(), [])

    def test_duplicate_tag_rejected(self):
        self.add()
        r = self.add()
        self.assertIn(b"already exists", r.data)
        self.assertEqual(len(self.db.list_assets()), 1)

    def test_filtering(self):
        self.add(asset_tag="A-1", department="Sales")
        self.add(asset_tag="B-1", department="Billing")
        r = self.client.get("/assets?department=Billing")
        self.assertIn(b"B-1", r.data)
        self.assertNotIn(b">A-1<", r.data)

    def test_maintenance_add_and_validate(self):
        self.add()
        aid = self.db.get_asset_by_tag("LAP-100")["id"]
        r = self.client.post(f"/assets/{aid}/maintenance",
                             data={"date": "2026-11-01", "description": "Screen", "cost": "180"},
                             follow_redirects=True)
        self.assertIn(b"Maintenance record added", r.data)
        r = self.client.post(f"/assets/{aid}/maintenance",
                             data={"date": "2026-11-01", "description": "", "cost": "-1"},
                             follow_redirects=True)
        self.assertIn(b"cannot be negative", r.data)
        self.assertEqual(len(self.db.list_maintenance(aid)), 1)

    def test_upload_csv_and_reject_wrong_file_type(self):
        csv_bytes = b"asset_tag,category,purchase_date,purchase_cost\nPC-1,Desktop,2022-01-01,900\nPC-2,Desktop,bad,900\n"
        r = self.client.post("/import", data={"file": (io.BytesIO(csv_bytes), "inv.csv"), "on_duplicate": "skip"},
                             content_type="multipart/form-data")
        self.assertIn(b"1 added", r.data)
        self.assertIn(b"Row 3", r.data)
        r = self.client.post("/import", data={"file": (io.BytesIO(b"x"), "inv.xlsx")},
                             content_type="multipart/form-data")
        self.assertIn(b"Only .csv files", r.data)

    def test_exports_are_csv_downloads(self):
        self.client.post("/sample-data")
        for kind in ("inventory", "findings", "forecast"):
            r = self.client.get(f"/export/{kind}.csv")
            self.assertEqual(r.mimetype, "text/csv")
            self.assertIn("attachment", r.headers["Content-Disposition"])

    def test_settings_validation(self):
        good = {"warranty_warning_days": "60", "replacement_warning_days": "120", "support_warning_days": "90",
                "annual_price_increase": "4", "forecast_years": "5"}
        self.client.post("/settings", data=good)
        s = self.db.get_settings()
        self.assertEqual((s["warranty_warning_days"], s["annual_price_increase"]), (60, 0.04))
        r = self.client.post("/settings", data=dict(good, forecast_years="99"), follow_redirects=True)
        self.assertIn(b"must be between", r.data)
        self.assertEqual(self.db.get_settings()["forecast_years"], 5)

    def test_policy_validation(self):
        r = self.client.post("/settings/policy", data={"category": "Projector", "lifespan_years": "abc"},
                             follow_redirects=True)
        self.assertIn(b"whole number", r.data)
        self.client.post("/settings/policy", data={"category": "Projector", "lifespan_years": "8"})
        self.assertEqual(self.db.get_lifespans()["Projector"], 8)

    def test_clear_all_requires_confirmation(self):
        self.add()
        self.client.post("/settings/clear-assets", data={"confirm": "yes"})
        self.assertEqual(len(self.db.list_assets()), 1)
        self.client.post("/settings/clear-assets", data={"confirm": "DELETE"})
        self.assertEqual(len(self.db.list_assets()), 0)

    def test_missing_asset_returns_404(self):
        self.assertEqual(self.client.get("/assets/12345").status_code, 404)


if __name__ == "__main__":
    unittest.main()
