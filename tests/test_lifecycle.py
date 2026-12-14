"""T6 date boundaries and replacement decisions."""

import unittest
from dataclasses import replace
from datetime import date

from lifecycle import evaluate_lifecycle
from planning import Item


AS_OF = date(2027, 2, 28)


class LifecycleTests(unittest.TestCase):
    """Check date boundaries independently of IT's priority and planned replacement."""

    def test_t6_independent_warranty_and_support_boundaries(self):
        # April 29 is exactly 60 days after AS_OF, the last day inside "Due soon".
        cases = [
            ("2027-02-27", "Expired"),
            ("2027-02-28", "Due soon"),
            ("2027-04-29", "Due soon"),
            ("2027-04-30", "Current"),
            (None, "Unknown"),
        ]
        for warranty, warranty_flag in cases:
            for support, support_flag in cases:
                with self.subTest(warranty=warranty, support=support):
                    item = Item("T6", "Laptop", warranty_end=warranty, support_end=support)
                    result = evaluate_lifecycle(item, AS_OF)
                    self.assertEqual(result.warranty_flag, warranty_flag)
                    self.assertEqual(result.support_flag, support_flag)

    def test_t6_leap_day_age_and_deferral(self):
        item = Item("T6", "Laptop", category=" LAPTOP ", purchase_date="2024-02-29")
        for day, completed in [
            (date(2024, 2, 29), 0),
            (date(2027, 2, 27), 2),
            (AS_OF, 3),
            (date(2028, 2, 28), 3),
            (date(2028, 2, 29), 4),
        ]:
            with self.subTest(day=day):
                self.assertEqual(evaluate_lifecycle(item, day).age_years, completed)

        original = evaluate_lifecycle(item, AS_OF)
        self.assertEqual(original.policy_date, "2027-02-28")
        self.assertIsNone(original.planned_date)
        self.assertEqual(original.forecast_date, original.policy_date)
        self.assertEqual(original.forecast_source, "Policy fallback")
        deferred = replace(item, planned_replacement_date="2028-06-01")
        result = evaluate_lifecycle(deferred, AS_OF)
        self.assertEqual(result.policy_date, original.policy_date)
        self.assertEqual(result.forecast_date, "2028-06-01")
        self.assertEqual(result.forecast_source, "IT plan")

    def test_missing_dates_and_unmapped_category(self):
        item = Item("T6", "Printer", category="Printer")
        result = evaluate_lifecycle(item, AS_OF)
        self.assertIsNone(result.age_years)
        self.assertIsNone(result.policy_date)
        self.assertIsNone(result.forecast_date)
        item = replace(item, purchase_date="2025-03-01", planned_replacement_date="2029-09-12")
        result = evaluate_lifecycle(item, AS_OF)
        self.assertEqual(result.age_years, 1)
        self.assertIsNone(result.policy_date)
        self.assertEqual(result.forecast_date, "2029-09-12")
