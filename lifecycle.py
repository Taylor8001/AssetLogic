"""Read-only equipment lifecycle calculations for the saved device record."""

from calendar import monthrange
from dataclasses import dataclass
from datetime import date

from planning import Item


WARNING_DAYS = 60
# Demo policy in calendar years. An unlisted category has no recommendation.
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
    age_years: int | None
    lifespan_years: int | None
    policy_date: str | None
    planned_date: str | None
    warranty_flag: str
    support_flag: str

    @property
    def forecast_date(self) -> str | None:
        return self.planned_date or self.policy_date

    @property
    def forecast_source(self) -> str:
        if self.planned_date:
            return "IT plan"
        return "Policy fallback" if self.policy_date else "No date available"


def _anniversary(purchased: date, year: int) -> date:
    # Always start from the original purchase so leap years retain February 29.
    last_day = monthrange(year, purchased.month)[1]
    return date(year, purchased.month, min(purchased.day, last_day))


def _coverage_flag(end: str | None, as_of: date) -> str:
    if end is None:
        return "Unknown"
    days = (date.fromisoformat(end) - as_of).days
    if days < 0:
        return "Expired"
    return "Due soon" if days <= WARNING_DAYS else "Current"


def evaluate_lifecycle(item: Item, as_of: date) -> Lifecycle:
    """Use the supplied date for age and coverage, independent of IT reviews."""
    age = None
    policy = None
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
