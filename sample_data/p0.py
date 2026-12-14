"""Isolate the router and laptop budget example for tests and the demo.

Run python -m sample_data.p0 from the project root to inspect the schedule
and totals without opening a database.
"""

from dataclasses import replace

from planning import Expense, Item, PlanRevision, Review, summarize_plan


def p0_fixture() -> tuple[tuple[Item, ...], tuple[Review, ...], PlanRevision]:
    """Return two items, their IT reviews and a 2027 plan with a $2,500 cap."""
    router = Item("RTR-001", "Router")
    laptop = Item("LAP-001", "Laptop")
    router_review = Review("REV-R1", router.item_id, "2026-12-12", "Demo IT",
                           "Critical", "Vendor support ended. Replace in 2027.",
                           "Network team", "Request a replacement quote", "2027-01-08")
    laptop_review = Review("REV-L1", laptop.item_id, "2026-12-12", "Demo IT",
                           "Medium", "Defer to 2028 unless the laptop fails early.",
                           "Service desk", "Recheck laptop condition", "2027-06-01")
    required = Expense(router.item_id, "R1", 2027, "required", router_review.priority,
                       router_review.reason, 200_000, 0)
    reserve = Expense(laptop.item_id, "L1", 2027, "contingency", laptop_review.priority,
                      laptop_review.reason, 120_000, 0)
    # Both lines share L1 so funding the laptop early removes the future purchase.
    purchase = replace(reserve, year=2028, bucket="planned")
    plan = PlanRevision("PLAN-2027", 2027, 1, "returned",
                        (required, reserve, purchase), cap_cents=250_000)
    return (router, laptop), (router_review, laptop_review), plan


if __name__ == "__main__":
    _, _, plan = p0_fixture()
    for line in plan.lines:
        print(line.year, line.source_id, line.expense_id, line.bucket, line.one_time_cents)
    print(plan.year, summarize_plan(plan.lines, plan.year, plan.cap_cents))
