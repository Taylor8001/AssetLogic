"""P4 calculation checks using the two-device P0 fixture."""

import unittest
from dataclasses import replace

from planning import Expense, revise_expense, summarize_plan
from sample_data.p0 import p0_fixture


class PlanCalculationTests(unittest.TestCase):
    """Check annual totals in cents as IT changes linked expenses and estimates."""

    def setUp(self):
        _, _, self.original = p0_fixture()
        self.lines = self.original.lines

    def test_t2_original_and_explicit_funded_revision(self):
        result = summarize_plan(self.lines, 2027, 250_000)
        self.assertEqual(result.required_cents, 200_000)
        self.assertEqual(result.critical_required_cents, 200_000)
        self.assertEqual((result.planned_cents, result.upper_cents), (200_000, 320_000))
        self.assertEqual(result.balance_cents, 50_000)
        self.assertEqual(result.upper_gap_cents, 70_000)
        self.assertEqual((result.required_gap_cents, result.planned_gap_cents), (0, 0))
        self.assertFalse(result.incomplete)
        self.assertFalse(result.incomplete_fields)

        # A higher cap alone does not move a purchase. Model IT's choice separately.
        higher_cap = summarize_plan(self.lines, 2027, 320_000)
        self.assertEqual(higher_cap.balance_cents, 120_000)
        self.assertEqual(higher_cap.upper_gap_cents, 0)
        router, reserve, purchase = self.lines
        self.assertEqual(reserve.expense_id, purchase.expense_id)
        revised = revise_expense(replace(self.original, cap_cents=320_000), "L1", "planned")
        self.assertEqual(revised.lines, (router, replace(purchase, year=2027)))
        self.assertEqual(revise_expense(revised, "L1", "planned"), revised)
        funded = summarize_plan(revised.lines, revised.year, revised.cap_cents)
        self.assertEqual((funded.planned_cents, funded.upper_cents), (320_000, 320_000))
        self.assertEqual((funded.balance_cents, funded.upper_gap_cents), (0, 0))
        self.assertEqual(summarize_plan(revised.lines, 2028).upper_cents, 0)
        self.assertEqual(summarize_plan(self.lines, 2028).planned_cents, 120_000)
        self.assertEqual(self.original, p0_fixture()[2])

    def test_funding_preserves_scheduled_components_even_on_linked_lines(self):
        router, reserve, purchase = self.lines
        charges = (
            replace(reserve, expense_id="S1", bucket="required", one_time_cents=0,
                    recurring_cents=12_000),
            replace(purchase, expense_id="S1", one_time_cents=0, recurring_cents=12_000),
            replace(purchase, year=2029, one_time_cents=0, recurring_cents=None),
        )
        original = replace(self.original, lines=(
            router, reserve, replace(purchase, recurring_cents=5_000), *charges,
        ))
        # L1 carries a purchase and a recurring fee on the same line. Only
        # the purchase moves to 2027 when IT funds the laptop early.
        funded = revise_expense(original, "L1", "planned")
        self.assertEqual(funded.lines, (router, replace(purchase, year=2027),
                                        replace(purchase, one_time_cents=0, recurring_cents=5_000),
                                        *charges))
        self.assertEqual(summarize_plan(funded.lines, 2027).planned_cents, 332_000)
        self.assertEqual(summarize_plan(funded.lines, 2028).planned_cents, 17_000)
        self.assertEqual(revise_expense(funded, "L1", "planned"), funded)
        deferred = revise_expense(funded, "L1", "defer", 2028)
        self.assertEqual(deferred.lines, (router, original.lines[2], *charges))
        self.assertEqual(revise_expense(deferred, "L1", "reserve", 2028).lines[-1], reserve)

    def test_invalid_revision_cannot_move_billing_or_edit_a_submission(self):
        with self.assertRaises(ValueError):
            revise_expense(replace(self.original, state="submitted"), "L1", "planned")
        for action, year in (("defer", 2027), ("reserve", None), ("defer", 2026)):
            with self.assertRaises(ValueError):
                revise_expense(self.original, "L1", action, year)
        billing = replace(self.lines[0], one_time_cents=0, recurring_cents=5_000)
        with self.assertRaises(ValueError):
            revise_expense(replace(self.original, lines=(billing,)), "R1", "defer", 2028)
        self.assertEqual(self.original, p0_fixture()[2])

    def test_t5_caps_are_not_interchangeable(self):
        for cap, balance, required_gap, planned_gap, upper_gap in (
            (180_000, -20_000, 20_000, 20_000, 140_000),
            (0, -200_000, 200_000, 200_000, 320_000),
            (None, None, None, None, None),
        ):
            with self.subTest(cap=cap):
                result = summarize_plan(self.lines, 2027, cap)
                self.assertEqual(result.balance_cents, balance)
                self.assertEqual(result.required_gap_cents, required_gap)
                self.assertEqual(result.planned_gap_cents, planned_gap)
                self.assertEqual(result.upper_gap_cents, upper_gap)
                self.assertEqual(result.unpriced_count, 0)
                self.assertFalse(result.incomplete)

    def test_t5_critical_quote_missing_versus_confirmed_zero(self):
        quote = Expense("SW-001", "S1", 2027, "required", "Critical", "Replace switch", None, 0)
        unknown = summarize_plan((*self.lines, quote), 2027, 250_000)
        self.assertEqual(unknown.critical_required_cents, 200_000)
        self.assertEqual(unknown.required_cents, 200_000)
        self.assertEqual((unknown.planned_cents, unknown.upper_cents), (200_000, 320_000))
        self.assertEqual((unknown.balance_cents, unknown.upper_gap_cents), (50_000, 70_000))
        self.assertTrue(unknown.incomplete)
        self.assertEqual(unknown.unpriced_count, 1)
        self.assertEqual(unknown.unpriced_critical_required_count, 1)
        self.assertEqual(unknown.unpriced_by_bucket, {"required": 1, "planned": 0, "contingency": 0})
        self.assertEqual(unknown.incomplete_fields, {
            "critical_required_cents", "required_cents", "planned_cents", "upper_cents",
            "balance_cents", "required_gap_cents", "planned_gap_cents", "upper_gap_cents",
        })
        free = replace(quote, one_time_cents=0)
        self.assertEqual(summarize_plan((*self.lines, free), 2027, 250_000),
                         summarize_plan(self.lines, 2027, 250_000))

    def test_distinct_gaps_and_critical_subset(self):
        other = Expense("SUB-1", "A", 2027, "required", "High", "Seats", 0, 30_000)
        extra = Expense("REQ-1", "B", 2027, "planned", "Critical", "Install", 40_000, 10_000)
        result = summarize_plan(iter((*self.lines, other, extra)), 2027, 240_000)
        self.assertEqual(result.critical_required_cents, 200_000)
        self.assertEqual(result.required_cents, 230_000)
        self.assertEqual(result.planned_cents, 280_000)
        self.assertEqual(result.upper_cents, 400_000)
        self.assertEqual(result.balance_cents, -40_000)
        self.assertEqual(result.required_gap_cents, 0)
        self.assertEqual(result.planned_gap_cents, 40_000)
        self.assertEqual(result.upper_gap_cents, 160_000)

    def test_distinct_unpriced_sources_and_partial_components(self):
        missing = Expense("REQ-1", "A", 2027, "planned", "High", "Install", None, 500)
        second = replace(missing, expense_id="B", one_time_cents=300, recurring_cents=None)
        reserve = replace(missing, expense_id="C", bucket="contingency", recurring_cents=None)
        future = replace(missing, source_id="REQ-2", expense_id="D", year=2028)
        result = summarize_plan((missing, second, reserve, future), 2027, 1_000)
        self.assertEqual(result.unpriced_by_bucket, {"required": 0, "planned": 1, "contingency": 1})
        self.assertEqual(result.unpriced_count, 1)
        self.assertEqual((result.planned_cents, result.balance_cents), (800, 200))
        self.assertEqual(result.incomplete_fields, {
            "planned_cents", "upper_cents", "balance_cents", "planned_gap_cents", "upper_gap_cents",
        })
        reserve_only = summarize_plan((reserve,), 2027, 0)
        self.assertEqual(reserve_only.incomplete_fields, {"upper_cents", "upper_gap_cents"})
        self.assertEqual(summarize_plan((reserve,), 2027).incomplete_fields, {"upper_cents"})

    def test_invalid_money_and_duplicate_expenses_are_rejected(self):
        for invalid in (-1, 1.5, True):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    summarize_plan(self.lines, 2027, invalid)
                with self.assertRaises(ValueError):
                    summarize_plan([replace(self.lines[0], recurring_cents=invalid)], 2027)
        with self.assertRaises(ValueError):
            summarize_plan((*self.lines, self.lines[0]), 2027)
