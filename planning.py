"""Shared immutable records and annual calculations. All amounts are USD cents."""

from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date
from typing import Literal


RECORD_TYPES = ("equipment", "subscription", "request")
PRIORITIES = ("Critical", "Severe", "High", "Medium", "Low")
MAX_LIFESPAN_YEARS = 100
LIFESPAN_ERROR = f"Enter a lifespan of 1 to {MAX_LIFESPAN_YEARS} whole years or leave it blank."


def validate_lifespan(years: int | None) -> None:
    """A blank override follows the category policy, even if that policy changes."""
    if years is not None and (type(years) is not int or not 1 <= years <= MAX_LIFESPAN_YEARS):
        raise ValueError(LIFESPAN_ERROR)


def validate_date(value: str, label: str) -> None:
    """Raise ValueError unless the field holds a real date in YYYY-MM-DD form."""
    # Dates are also compared as text, so require one sortable representation.
    try:
        if date.fromisoformat(value).isoformat() != value:
            raise ValueError
    except (ValueError, TypeError):
        raise ValueError(f"Use YYYY-MM-DD for {label}.") from None


@dataclass(frozen=True)
class Item:
    """Represent one version of a device, subscription or purchase request.

    IDs are unique across all three registers. Storage checks the revision
    on edits and keeps prior versions so historical decisions remain readable.
    """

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
    lifespan_years: int | None = None

    def __post_init__(self):
        if self.record_type not in RECORD_TYPES:
            raise ValueError("Unknown record type.")
        if self.lifespan_years is not None and self.record_type != "equipment":
            raise ValueError("Only equipment can have an expected lifespan.")
        validate_lifespan(self.lifespan_years)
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
    """Pair a dated register action with the item as it stood after the action."""

    changed_at: str
    action: str
    item: Item


@dataclass(frozen=True)
class Review:
    """Record IT's assessment of an item on a particular date.

    The deadline is for the next decision. Replacement and billing dates
    belong to the device or contract and can fall in a different year.
    """

    review_id: str
    item_id: str
    reviewed_on: str  # ISO date
    reviewer: str
    priority: str
    reason: str
    owner: str = ""
    next_action: str = ""
    deadline: str | None = None
    request_decision: str | None = None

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
    """Capture one year's charges and IT rationale for a scheduled expense.

    source_id identifies the register item. A shared expense_id links a
    contingency to its future purchase across years. Either cost component
    can be unknown (None) while the other contributes to the known total.
    """

    source_id: str
    expense_id: str
    year: int
    bucket: Literal["required", "planned", "contingency"]
    priority: str
    reason: str
    one_time_cents: int | None
    recurring_cents: int | None
    # A year can include both priced bills and bills awaiting a quote.
    # Keep the known subtotal (even zero) separate from an entirely unknown year.
    partial_recurring: bool = False

    @property
    def recurring_unknown(self) -> bool:
        """Report any outstanding bill, including one within a known subtotal."""
        return self.recurring_cents is None or self.partial_recurring

    @property
    def missing_quote(self) -> bool:
        return self.one_time_cents is None or self.recurring_unknown

    @property
    def has_purchase(self) -> bool:
        """Return whether the line includes a purchase that IT can reschedule."""
        # A cancelled subscription and a free device can both have two zeros.
        # The SUB prefix keeps the former tied to its billing schedule.
        if self.expense_id == f"SUB:{self.source_id}" and self.one_time_cents == 0:
            return False
        return self.one_time_cents != 0 or self.recurring_cents == 0


def _schedules(lines: tuple[Expense, ...]) -> dict[str, tuple[Expense, ...]]:
    """Group a purchase and any linked reserve by expense, in year order."""
    result = {}
    for line in sorted(lines, key=lambda entry: entry.year):
        result.setdefault(line.expense_id, []).append(line)
    return {key: tuple(group) for key, group in result.items()}


@dataclass(frozen=True)
class CarryForward:
    """Compare the last accepted source schedule with the latest eligible costs.

    Each selection replaces a whole expense across years. Other expenses and
    the destination plan's Finance decision stay independent.
    """

    source_id: str
    source_year: int
    source_snapshot: int
    baseline: tuple[Expense, ...]
    incoming: tuple[Expense, ...]
    selected: frozenset[str] = frozenset()

    def changes(self, lines: tuple[Expense, ...]):
        """Yield changed source schedules, marking any conflicting local edits."""
        old, new, local = map(_schedules, (self.baseline, self.incoming, lines))
        for key in sorted(old.keys() | new.keys()):
            before, after, current = old.get(key, ()), new.get(key, ()), local.get(key, ())
            if before != after and current != after:
                yield key, current, after, current != before

    def apply(self, lines: tuple[Expense, ...]) -> tuple[Expense, ...]:
        """Apply checked changes only, preserving order for all untouched lines."""
        kept = [line for line in lines if line.expense_id not in self.selected]
        kept.extend(line for line in self.incoming if line.expense_id in self.selected)
        return tuple(kept)


@dataclass(frozen=True)
class PlanRevision:
    """Snapshot a plan year, its multi-year schedule and any Finance response.

    revision counts Finance returns for this plan, starting at zero. IT
    saves get unique snapshot IDs even when the revision stays the same.
    Construction raises ValueError if a single expense ID refers to multiple
    source items or appears twice in one year within this revision.
    """

    plan_id: str
    year: int
    revision: int
    state: str
    lines: tuple[Expense, ...]
    cap_cents: int | None = None
    submitted_at: str | None = None  # ISO 8601 UTC, absent on undated demo history
    cap_reason: str | None = None
    returned_at: str | None = None
    snapshot_id: int = 1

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

    @property
    def allows_changes(self) -> bool:
        """Allow previews for valid plan states. Storage checks that the revision is current."""
        if self.state == "submitted":
            return self.cap_cents is None and self.returned_at is None and self.cap_reason is None
        return self.state == "draft" or (
            self.state in ("returned", "revised") and self.cap_cents is not None
        )


def revise_expense(
    plan: PlanRevision, expense_id: str,
    action: Literal["required", "planned", "defer", "reserve"],
    future_year: int | None = None,
) -> PlanRevision:
    """Return an unsaved preview with the same plan ID and revision number.

    Required and planned bring a purchase into the plan year. Defer and
    reserve schedule it in future_year, with reserve also keeping a current
    contingency. Recurring charges stay in their original billing years.

    Raise ValueError for a locked plan, an invalid action or year, or a
    schedule that cannot represent the requested change under one ID.
    """
    if not plan.allows_changes:
        raise ValueError("This plan cannot be edited. Refresh and check its status.")
    if action not in ("required", "planned", "defer", "reserve"):
        raise ValueError("Choose a valid planning action.")
    moving_out = action in ("defer", "reserve")
    target = plan.year
    if moving_out:
        if type(future_year) is not int or not plan.year < future_year <= 9999:
            raise ValueError("Choose a future purchase year.")
        target = future_year

    linked = {line.year: line for line in plan.lines
              if line.expense_id == expense_id and line.year >= plan.year}
    current = linked.get(plan.year)
    purchases = [line for line in linked.values() if line.has_purchase]
    if not purchases:
        if not current or moving_out:
            raise ValueError("Only a one-time purchase can be deferred or reserved.")
        linked[plan.year] = replace(current, bucket=action)
    else:
        future = [line for line in purchases if line.year > plan.year]
        if len(future) > 1 or (future and current and current.has_purchase
                               and current.bucket != "contingency"):
            raise ValueError("Separate distinct purchases with different expense IDs.")
        purchase = future[0] if future else purchases[0]
        # Strip only the linked purchase and its earlier reserve. Leave billing in place.
        for line in purchases:
            if line.recurring_cents == 0:
                del linked[line.year]
            else:
                linked[line.year] = replace(line, one_time_cents=0)

        bucket = "planned" if moving_out else action
        billing = linked.get(target)
        # A request's service and purchase share one classification when IT
        # brings the order back into this year, even after an earlier deferral.
        order = expense_id == f"REQ:{purchase.source_id}"
        reclassifying = current and target == plan.year and (current.has_purchase or order)
        if billing and not reclassifying and billing.bucket != bucket:
            raise ValueError("This year already has a recurring charge in another category.")
        linked[target] = replace(purchase, year=target, bucket=bucket,
                                 recurring_cents=billing.recurring_cents if billing else 0)
        if action == "reserve":
            if plan.year in linked:
                raise ValueError("A reserve needs a separate ID from a scheduled recurring charge.")
            linked[plan.year] = replace(purchase, year=plan.year, bucket="contingency",
                                        recurring_cents=0)

    # Keep the positions of existing charges stable, including on repeat selections.
    lines = []
    for line in plan.lines:
        if line.expense_id != expense_id or line.year < plan.year:
            lines.append(line)
        elif line.year in linked:
            lines.append(linked.pop(line.year))
    return replace(plan, lines=(*lines, *linked.values()))


@dataclass(frozen=True)
class PlanSummary:
    """Report one year's known costs and distinct items awaiting quotes.

    Balance is signed. Each gap is the shortfall for one alternative
    scenario, so adding gaps would double count costs. Comparisons are
    None until Finance supplies a cap.
    """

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
        """Return whether any source in the selected year still needs a quote."""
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
    An explicit zero is a known amount in either case. Required costs form
    part of the planned total, and contingencies increase only the upper total.

    Raise ValueError for an invalid cap or for an invalid amount, unknown
    bucket or repeated expense ID in the selected year.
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
        # Several expense IDs may rely on the same item's missing quote.
        if line.missing_quote:
            unpriced[line.bucket].add(line.source_id)
        if line.bucket == "required" and line.priority == "Critical":
            critical_required += known
            if line.missing_quote:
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


def unresolved_critical(plan: PlanRevision, summary: PlanSummary) -> tuple[str, ...]:
    """Describe Critical work at risk using the summary for this revision.

    A shortfall flags every affected line for review. Only IT can choose
    which individual purchases to fund under the cap.
    """
    issues = []
    for line in plan.lines:
        if line.priority != "Critical" or line.year < plan.year:
            continue
        label = f"{line.source_id} ({line.expense_id})"
        if line.year > plan.year:
            if line.has_purchase:
                issues.append(f"{label} is deferred to {line.year}.")
            continue
        if line.missing_quote:
            issues.append(f"{label} has a pending quote.")
        if line.bucket == "contingency":
            issues.append(f"{label} is only reserved in {plan.year}.")
        elif plan.cap_cents is None:
            issues.append(f"{label} is awaiting a spending cap.")
        elif line.bucket == "required" and summary.required_gap_cents:
            issues.append(f"{label} needs review. The cap cannot cover all required work.")
        elif line.bucket == "planned" and summary.planned_gap_cents:
            issues.append(f"{label} needs review. The cap cannot cover all planned work.")
    return tuple(issues)
