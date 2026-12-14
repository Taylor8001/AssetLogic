"""Business-rule tests. A fixed 'today' keeps results reproducible."""

import unittest
from datetime import date

from assetlogic.lifecycle import (DEFAULT_LIFESPANS, DEFAULT_SETTINGS, add_years, analyze_all, attention_list,
                                  analyze_asset, collect_findings, dashboard_metrics, forecast,
                                  projected_cost)

TODAY = date(2026, 12, 8)


def asset(**kw):
    base = {"asset_tag": "T-1", "name": "Test", "category": "Laptop", "department": "Sales",
            "status": "Active", "purchase_date": "2025-01-15", "purchase_cost": 1000.0,
            "warranty_end": None, "support_end": None}
    base.update(kw)
    return base


def run(a, settings=None, lifespans=None):
    return analyze_asset(a, lifespans or DEFAULT_LIFESPANS, settings or DEFAULT_SETTINGS, TODAY)


class DateHelpers(unittest.TestCase):
    def test_add_years_normal(self):
        self.assertEqual(add_years(date(2022, 3, 15), 4), date(2026, 3, 15))

    def test_add_years_leap_day(self):  # alternative case: Feb 29 purchase
        self.assertEqual(add_years(date(2024, 2, 29), 3), date(2027, 2, 28))


class ReplacementRule(unittest.TestCase):
    def test_new_asset_has_no_replacement_finding(self):
        r = run(asset(purchase_date="2025-06-01"))
        self.assertEqual(r.replacement_date, date(2029, 6, 1))  # laptop = 4 years
        self.assertEqual(r.priority, "OK")

    def test_overdue_is_high(self):
        r = run(asset(purchase_date="2021-01-10"))  # due 2025-01-10
        self.assertEqual([f.finding for f in r.findings], ["Replacement overdue"])
        self.assertEqual(r.priority, "High")

    def test_due_soon_within_window_is_medium(self):
        r = run(asset(purchase_date="2023-03-01"))  # due 2027-03-01, 83 days away
        self.assertEqual(r.findings[0].finding, "Replacement due soon")
        self.assertEqual(r.priority, "Medium")

    def test_boundary_exactly_on_replacement_date_is_due_soon_not_overdue(self):
        r = run(asset(purchase_date="2022-12-08"))
        self.assertEqual(r.days_to_replacement, 0)
        self.assertEqual(r.findings[0].finding, "Replacement due soon")

    def test_custom_lifespan_policy_changes_result(self):
        r = run(asset(purchase_date="2021-01-10"), lifespans={**DEFAULT_LIFESPANS, "Laptop": 7})
        self.assertEqual(r.priority, "OK")

    def test_unknown_category_uses_other_policy(self):
        r = run(asset(category="3D Printer", purchase_date="2020-01-01"))
        self.assertEqual(r.lifespan_years, DEFAULT_LIFESPANS["Other"])


class WarrantyRule(unittest.TestCase):
    def test_expiring_within_window(self):
        r = run(asset(warranty_end="2027-01-20"))
        self.assertEqual(r.warranty_state, "Warranty expiring soon")
        self.assertEqual(r.priority, "Medium")

    def test_expired_is_low(self):
        r = run(asset(warranty_end="2026-01-01"))
        self.assertEqual(r.warranty_state, "Warranty expired")
        self.assertEqual(r.priority, "Low")

    def test_outside_window_ok(self):
        self.assertEqual(run(asset(warranty_end="2028-01-01")).warranty_state, "OK")

    def test_missing_warranty_not_flagged(self):
        r = run(asset())
        self.assertEqual(r.warranty_state, "Not recorded")
        self.assertEqual(r.findings, [])

    def test_threshold_setting_changes_result(self):
        r = run(asset(warranty_end="2027-01-20"), settings={**DEFAULT_SETTINGS, "warranty_warning_days": 30})
        self.assertEqual(r.warranty_state, "OK")


class SupportRule(unittest.TestCase):
    def test_support_expired_is_critical_and_outranks_others(self):
        r = run(asset(category="Desktop", purchase_date="2019-03-01", warranty_end="2022-03-01",
                      support_end="2025-10-14"))
        self.assertEqual(r.priority, "Critical")
        self.assertEqual(r.findings[0].finding, "Support expired")
        self.assertEqual(len(r.findings), 3)  # support, replacement, warranty

    def test_no_support_date_never_flags_support(self):
        r = run(asset(purchase_date="2015-01-01"))
        self.assertEqual(r.support_state, "Not recorded")
        self.assertNotIn("Support expired", [f.finding for f in r.findings])


class InactiveAssets(unittest.TestCase):
    def test_retired_assets_have_no_findings_and_no_forecast(self):
        a = asset(status="Retired", purchase_date="2015-01-01", support_end="2020-01-01")
        r = run(a)
        self.assertEqual(r.priority, "Inactive")
        self.assertEqual(r.findings, [])
        fc = forecast([r], DEFAULT_SETTINGS, TODAY)
        self.assertEqual(sum(v["count"] for v in fc.values()), 0)


class Forecasting(unittest.TestCase):
    def test_projected_cost_compounds(self):
        self.assertEqual(projected_cost(1000, date(2024, 1, 1), 2026, 0.03), 1060.9)

    def test_overdue_goes_in_current_year_and_future_in_its_year(self):
        analyses = analyze_all([
            asset(asset_tag="A", purchase_date="2020-01-01", purchase_cost=1000),   # overdue
            asset(asset_tag="B", purchase_date="2024-05-01", purchase_cost=2000),   # due 2028
            asset(asset_tag="C", purchase_date="2026-01-01", category="Server", purchase_cost=5000),  # 2032, outside
        ], DEFAULT_LIFESPANS, DEFAULT_SETTINGS, TODAY)
        fc = forecast(analyses, DEFAULT_SETTINGS, TODAY)
        self.assertEqual(sorted(fc), [2026, 2027, 2028, 2029, 2030])
        self.assertEqual(fc[2026]["count"], 1)
        self.assertEqual(fc[2026]["cost"], round(1000 * 1.03 ** 6, 2))
        self.assertEqual(fc[2028]["assets"][0][0], "B")
        self.assertEqual(sum(v["count"] for v in fc.values()), 2)

    def test_zero_cost_asset_is_allowed(self):
        r = run(asset(purchase_cost=0, purchase_date="2020-01-01"))
        fc = forecast([r], DEFAULT_SETTINGS, TODAY)
        self.assertEqual(fc[2026]["cost"], 0.0)


class Aggregates(unittest.TestCase):
    def test_findings_sorted_by_priority(self):
        analyses = analyze_all([
            asset(asset_tag="W", warranty_end="2026-01-01"),
            asset(asset_tag="S", support_end="2026-01-01"),
            asset(asset_tag="R", purchase_date="2020-01-01"),
        ], DEFAULT_LIFESPANS, DEFAULT_SETTINGS, TODAY)
        self.assertEqual([f.priority for f in collect_findings(analyses)], ["Critical", "High", "Low"])

    def test_attention_list_one_row_per_asset(self):
        analyses = analyze_all([
            asset(asset_tag="X", purchase_date="2019-01-01", warranty_end="2020-01-01", support_end="2025-01-01"),
            asset(asset_tag="Y", warranty_end="2026-01-01"),
            asset(asset_tag="Z"),
        ], DEFAULT_LIFESPANS, DEFAULT_SETTINGS, TODAY)
        rows = attention_list(analyses)
        self.assertEqual([a.asset["asset_tag"] for a in rows], ["X", "Y"])
        self.assertEqual(len(rows[0].findings), 3)

    def test_dashboard_metrics_empty_inventory(self):
        m = dashboard_metrics([], DEFAULT_SETTINGS, TODAY)
        self.assertEqual(m["total_assets"], 0)
        self.assertEqual(m["forecast_total"], 0)


if __name__ == "__main__":
    unittest.main()
