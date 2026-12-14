"""Verify the two-device P0 data contract without opening a database."""

import unittest
from dataclasses import replace

from planning import PlanSummary, summarize_plan
from sample_data.p0 import p0_fixture


class P0Tests(unittest.TestCase):
    """Check how L1 links the 2027 contingency and the 2028 laptop purchase."""

    def setUp(self):
        self.items, self.reviews, self.plan = p0_fixture()

    def test_snapshot_matches_reviews_and_fixture(self):
        self.assertEqual({item.item_id for item in self.items}, {"RTR-001", "LAP-001"})
        reviews = {review.item_id: review for review in self.reviews}
        for line in self.plan.lines:
            review = reviews[line.source_id]
            self.assertEqual((line.priority, line.reason), (review.priority, review.reason))
            self.assertEqual(line.recurring_cents, 0)
        self.assertEqual(
            [(x.source_id, x.expense_id, x.year, x.bucket, x.priority, x.one_time_cents)
             for x in self.plan.lines],
            [("RTR-001", "R1", 2027, "required", "Critical", 200_000),
             ("LAP-001", "L1", 2027, "contingency", "Medium", 120_000),
             ("LAP-001", "L1", 2028, "planned", "Medium", 120_000)],
        )

    def test_l1_counted_only_in_selected_year(self):
        plan = self.plan
        self.assertEqual((plan.year, plan.cap_cents), (2027, 250_000))
        self.assertEqual(summarize_plan(plan.lines, plan.year, plan.cap_cents),
                         PlanSummary(200_000, 200_000, 200_000, 320_000, 50_000, 0, 0, 70_000))
        self.assertEqual(summarize_plan(plan.lines, 2028),
                         PlanSummary(0, 0, 120_000, 120_000, None, None, None, None))

    def test_reject_broken_expense_links(self):
        router, reserve, purchase = self.plan.lines
        for invalid in (replace(purchase, year=2027), replace(purchase, source_id="RTR-001")):
            with self.assertRaises(ValueError):
                replace(self.plan, lines=(router, reserve, invalid))

    def test_zero_cap_and_missing_quote(self):
        line = replace(self.plan.lines[0], one_time_cents=None, recurring_cents=100)
        self.assertEqual(summarize_plan([line], 2027, 0),
                         PlanSummary(100, 100, 100, 100, -100, 100, 100, 100,
                                     unpriced_count=1, unpriced_required_count=1,
                                     unpriced_critical_required_count=1))
