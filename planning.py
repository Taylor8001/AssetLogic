"""Shared immutable records and annual calculations. All amounts are USD cents."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from typing import Literal


RECORD_TYPES = ("equipment", "subscription", "request")
PRIORITIES = ("Critical", "Severe", "High", "Medium", "Low")


def validate_date(value: str, label: str) -> None:
    try:
        if date.fromisoformat(value).isoformat() != value:
            raise ValueError
    except (ValueError, TypeError):
        raise ValueError(f"Use YYYY-MM-DD for {label}.") from None


@dataclass(frozen=True)
class Item:
    item_id: str
    name: str
    category: str = ""
    vendor: str = ""
    location: str = ""
    department: str = ""
    responsible_person: str = ""
    purchase_date: str | None = None
    purchase_price_cents: int | None = None
    replacement_cost_cents: int | None = None
    condition: str = ""
    lifecycle_status: str = "Active"
    warranty_end: str | None = None
    support_end: str | None = None
    planned_replacement_date: str | None = None
    revision: int = 1
    record_type: str = "equipment"

    def __post_init__(self):
        if self.record_type not in RECORD_TYPES:
            raise ValueError("Unknown record type.")
        if not self.item_id.strip() or not self.name.strip():
            raise ValueError("Record ID and name are required.")
        if self.item_id != self.item_id.strip():
            raise ValueError("Remove spaces around the record ID.")
        if not self.lifecycle_status.strip():
            raise ValueError("Lifecycle status is required.")
        for field in ("purchase_date", "warranty_end", "support_end", "planned_replacement_date"):
            value = getattr(self, field)
            if value is not None:
                validate_date(value, field.replace("_", " "))
        for cost in (self.purchase_price_cents, self.replacement_cost_cents):
            if cost is not None and (type(cost) is not int or not 0 <= cost < 2**63):
                raise ValueError("Equipment costs must be nonnegative whole cents within range.")


@dataclass(frozen=True)
class ItemChange:
    changed_at: str
    action: str
    item: Item


@dataclass(frozen=True)
class Review:
    review_id: str
    item_id: str
    reviewed_on: str  # ISO date
    reviewer: str
    priority: str
    reason: str
    owner: str = ""
    next_action: str = ""
    deadline: str | None = None

    def __post_init__(self):
        if not all(value.strip() for value in (self.review_id, self.item_id, self.reviewer, self.reason)):
            raise ValueError("A review needs IDs, a reviewer and a technical reason.")
        if self.priority not in PRIORITIES:
            raise ValueError("Select an IT priority.")
        validate_date(self.reviewed_on, "review date")
        if self.deadline is not None:
            validate_date(self.deadline, "decision deadline")


@dataclass(frozen=True)
class Expense:
    """One annual line. The same expense_id can appear in different years."""

    source_id: str
    expense_id: str
    year: int
    bucket: Literal["required", "planned", "contingency"]
    priority: str
    reason: str
    one_time_cents: int | None
    recurring_cents: int | None


@dataclass(frozen=True)
class PlanRevision:
    plan_id: str
    year: int
    revision: int
    state: str
    lines: tuple[Expense, ...]
    cap_cents: int | None = None
    submitted_at: str | None = None  # ISO 8601 UTC, absent on undated demo history
    cap_reason: str | None = None
    returned_at: str | None = None

    def __post_init__(self):
        sources = {}
        seen = set()
        for line in self.lines:
            if sources.setdefault(line.expense_id, line.source_id) != line.source_id:
                raise ValueError("An expense cannot change source across years")
            key = (line.expense_id, line.year)
            if key in seen:
                raise ValueError("Duplicate expense in the same year")
            seen.add(key)


@dataclass(frozen=True)
class PlanSummary:
    """Known cents for one year. Gaps describe alternative scenarios and never add up."""

    required_cents: int
    critical_required_cents: int
    planned_cents: int
    upper_cents: int
    balance_cents: int | None
    required_gap_cents: int | None
    planned_gap_cents: int | None
    upper_gap_cents: int | None
    unpriced_count: int = 0
    unpriced_required_count: int = 0
    unpriced_critical_required_count: int = 0
    unpriced_planned_count: int = 0
    unpriced_contingency_count: int = 0

    @property
    def unpriced_by_bucket(self) -> dict[str, int]:
        """The planned bucket excludes required items, unlike the planned total."""
        return {
            "required": self.unpriced_required_count,
            "planned": self.unpriced_planned_count,
            "contingency": self.unpriced_contingency_count,
        }

    @property
    def incomplete(self) -> bool:
        return self.unpriced_count > 0

    @property
    def incomplete_fields(self) -> frozenset[str]:
        """Identify partial amounts, including only comparisons with a supplied cap."""
        fields = set()
        if self.unpriced_critical_required_count:
            fields.add("critical_required_cents")
        if self.unpriced_required_count:
            fields.add("required_cents")
            if self.required_gap_cents is not None:
                fields.add("required_gap_cents")
        if self.unpriced_required_count or self.unpriced_planned_count:
            fields.add("planned_cents")
            if self.balance_cents is not None:
                fields.update(("balance_cents", "planned_gap_cents"))
        if self.incomplete:
            fields.add("upper_cents")
            if self.upper_gap_cents is not None:
                fields.add("upper_gap_cents")
        return frozenset(fields)


def summarize_plan(
    lines: Iterable[Expense], year: int, cap_cents: int | None = None
) -> PlanSummary:
    """Summarize scheduled charges without funding, moving or modifying any line.

    None means a pending quote for a charge and awaiting review for the cap.
    An explicit zero is a known amount in either case.
    """
    if cap_cents is not None and (type(cap_cents) is not int or cap_cents < 0):
        raise ValueError("A cap must be a nonnegative integer in cents or None.")
    totals = {"required": 0, "planned": 0, "contingency": 0}
    unpriced = {bucket: set() for bucket in totals}
    critical_required = 0
    unpriced_critical = set()
    seen = set()
    for line in lines:
        if line.year != year:
            continue
        if line.bucket not in totals:
            raise ValueError(f"Unknown expense bucket: {line.bucket}")
        if line.expense_id in seen:
            raise ValueError(f"Duplicate expense {line.expense_id} in {year}")
        seen.add(line.expense_id)

        amounts = (line.one_time_cents, line.recurring_cents)
        known = 0
        for amount in amounts:
            if amount is None:
                continue
            if type(amount) is not int or amount < 0:
                raise ValueError("Charges must be nonnegative integer cents or None.")
            known += amount
        totals[line.bucket] += known
        if None in amounts:
            unpriced[line.bucket].add(line.source_id)
        if line.bucket == "required" and line.priority == "Critical":
            critical_required += known
            if None in amounts:
                unpriced_critical.add(line.source_id)

    required = totals["required"]
    planned = required + totals["planned"]
    upper = planned + totals["contingency"]

    def gap(cost: int) -> int | None:
        return None if cap_cents is None else max(0, cost - cap_cents)

    return PlanSummary(
        required_cents=required,
        critical_required_cents=critical_required,
        planned_cents=planned,
        upper_cents=upper,
        balance_cents=None if cap_cents is None else cap_cents - planned,
        required_gap_cents=gap(required),
        planned_gap_cents=gap(planned),
        upper_gap_cents=gap(upper),
        unpriced_count=len(set().union(*unpriced.values())),
        unpriced_required_count=len(unpriced["required"]),
        unpriced_critical_required_count=len(unpriced_critical),
        unpriced_planned_count=len(unpriced["planned"]),
        unpriced_contingency_count=len(unpriced["contingency"]),
    )
