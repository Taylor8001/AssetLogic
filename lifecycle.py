"""Equipment lifecycle calculations and replacement forecasts."""

from calendar import monthrange
from dataclasses import dataclass, replace
from datetime import date

from planning import Expense, Item, PlanRevision, Review


WARNING_DAYS = 60
# Default lifespans in calendar years, used unless IT specifies one for a device.
LIFESPAN_YEARS = {
    "laptop": 3,
    "tablet": 3,
    "desktop": 5,
    "router": 5,
    "switch": 5,
    "server": 5,
}


@dataclass(frozen=True)
class Lifecycle:
    """Keep the policy recommendation, IT decision and coverage flags separate."""

    age_years: int | None
    lifespan_years: int | None
    policy_date: str | None
    planned_date: str | None
    warranty_flag: str
    support_flag: str

    @property
    def forecast_date(self) -> str | None:
        """Prefer IT's planned date, using policy only when IT has set no date."""
        return self.planned_date or self.policy_date

    @property
    def forecast_source(self) -> str:
        """Identify the basis of the forecast or explain that no date exists."""
        if self.planned_date:
            return "IT plan"
        return "Policy fallback" if self.policy_date else "No date available"


def _anniversary(purchased: date, year: int) -> date:
    # Always start from the original purchase so leap years retain February 29.
    last_day = monthrange(year, purchased.month)[1]
    return date(year, purchased.month, min(purchased.day, last_day))


def _coverage_flag(end: str | None, as_of: date) -> str:
    """Treat coverage ending today through day 60 as due soon."""
    if end is None:
        return "Unknown"
    days = (date.fromisoformat(end) - as_of).days
    if days < 0:
        return "Expired"
    return "Due soon" if days <= WARNING_DAYS else "Current"


def evaluate_lifecycle(item: Item, as_of: date) -> Lifecycle:
    """Evaluate completed years of age and coverage on the supplied date.

    A future or missing purchase date leaves age unknown. Policy requires
    a purchase date and a lifespan, either entered by IT or supplied by
    the category default. IT priority comes from reviews.
    """
    age = None
    policy = None
    years = item.lifespan_years
    if years is None:
        years = LIFESPAN_YEARS.get(item.category.strip().casefold())
    if item.purchase_date:
        purchased = date.fromisoformat(item.purchase_date)
        if purchased <= as_of:
            age = as_of.year - purchased.year
            if as_of < _anniversary(purchased, as_of.year):
                age -= 1
        if years and purchased.year + years <= date.max.year:
            policy = _anniversary(purchased, purchased.year + years).isoformat()

    return Lifecycle(
        age_years=age,
        lifespan_years=years,
        policy_date=policy,
        planned_date=item.planned_replacement_date,
        warranty_flag=_coverage_flag(item.warranty_end, as_of),
        support_flag=_coverage_flag(item.support_end, as_of),
    )


@dataclass(frozen=True)
class Replacement:
    """Carry a register forecast and the lines proposed for a plan.

    The suggested year can differ from a previously saved schedule.
    The item revision and review ID in version let storage detect stale
    quotes or decisions before committing the preview.
    """

    year: int
    date_source: str
    forecast_date: str
    version: tuple[int, str]
    lines: tuple[Expense, ...]


def plan_replacement(plan: PlanRevision, item: Item, review: Review | None,
                     as_of: date, acquired_year: int | None = None) -> Replacement:
    """Propose a replacement or refresh its quote and review on the saved schedule.

    Overdue replacements enter the selected plan year. For equipment issued
    by an order, acquired_year keeps the initial purchase on that order.
    Raise ValueError if the device lacks eligibility, a review or a date,
    or if its existing purchase schedule is ambiguous.
    """
    if item.record_type != "equipment" or item.lifecycle_status == "Retired":
        raise ValueError("Choose an active device.")
    if not review or review.item_id != item.item_id:
        raise ValueError("Add an IT review before planning.")
    forecast = evaluate_lifecycle(item, as_of)
    if not forecast.forecast_date:
        raise ValueError("Set a planned date, or enter a purchase date and choose a lifespan or supported category.")
    year = max(plan.year, date.fromisoformat(forecast.forecast_date).year)
    if acquired_year and year <= acquired_year:
        raise ValueError(f"The order covers acquisition in {acquired_year}. Set a later replacement date.")

    # A reserve and its deferred purchase share an ID such as L1. Separate
    # service bills on the same device must keep their own dates and amounts.
    purchases = [line for line in plan.lines if line.source_id == item.item_id
                 and line.year >= plan.year and line.has_purchase]
    if purchases:
        if len({line.expense_id for line in purchases}) > 1:
            raise ValueError("Multiple purchase IDs exist. Review their schedules individually.")
        lines = tuple(replace(line, priority=review.priority, reason=review.reason,
                              one_time_cents=item.replacement_cost_cents) for line in purchases)
    else:
        expense_id = f"EQ:{item.item_id}"
        if any(line.expense_id == expense_id and (line.source_id != item.item_id or line.year == year)
               for line in plan.lines):
            raise ValueError("The replacement ID is already in use. Check the saved schedule.")
        lines = (Expense(item.item_id, expense_id, year, "planned", review.priority,
                         review.reason, item.replacement_cost_cents, 0),)
    return Replacement(year, forecast.forecast_source, forecast.forecast_date,
                       (item.revision, review.review_id), lines)
