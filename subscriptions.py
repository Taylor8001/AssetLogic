"""Named-seat renewal decisions and scheduled charges for existing subscriptions."""

from calendar import monthrange
from dataclasses import dataclass
from datetime import date

from planning import Expense, Review, validate_date


@dataclass(frozen=True)
class Subscription:
    """Represent an existing license and IT's proposed or confirmed renewal.

    unit_price_cents covers one seat for one billing period. The usage
    window informs the decision. Confirmation and the effective date
    determine when the proposed seat count applies to bills.
    """

    item_id: str
    purchased_seats: int
    active_seats: int
    usage_start: str
    usage_end: str
    action: str
    proposed_seats: int
    unit_price_cents: int | None
    billing_period: str
    renewal_date: str
    notice_deadline: str
    effective_date: str
    confirmed: bool = False

    def __post_init__(self):
        for field in ("usage_start", "usage_end", "renewal_date", "notice_deadline", "effective_date"):
            validate_date(getattr(self, field), field.replace("_", " "))
        if self.usage_end < self.usage_start:
            raise ValueError("Usage end must be on or after usage start.")
        if self.notice_deadline >= self.renewal_date:
            raise ValueError("Notice deadline must be earlier than renewal.")
        for count in (self.purchased_seats, self.active_seats, self.proposed_seats):
            if type(count) is not int or not 0 <= count < 2**63:
                raise ValueError("Seat counts must be nonnegative whole numbers.")
        if self.active_seats > self.purchased_seats:
            raise ValueError("Active seats cannot exceed purchased seats.")
        if self.action not in ("Renew", "Reduce", "Cancel"):
            raise ValueError("Choose Renew, Reduce or Cancel.")
        if self.action == "Renew" and self.proposed_seats != self.purchased_seats:
            raise ValueError("Renew keeps the purchased seat count.")
        if self.action == "Reduce" and not 0 < self.proposed_seats < self.purchased_seats:
            raise ValueError("Reduce requires fewer seats and at least one. Use Cancel for zero.")
        if self.action == "Cancel" and self.proposed_seats != 0:
            raise ValueError("Cancel requires zero proposed seats.")
        if self.billing_period not in ("Annual", "Monthly"):
            raise ValueError("Select annual or monthly billing.")
        if self.unit_price_cents is not None:
            if type(self.unit_price_cents) is not int or not 0 <= self.unit_price_cents < 2**63:
                raise ValueError("Use a nonnegative price in whole cents within range.")
            if self.annual_cost(self.purchased_seats) >= 2**63:
                raise ValueError("Annual cost exceeds the supported range.")

    @property
    def usage_days(self) -> int:
        """Count both endpoints of the observed usage window."""
        return (date.fromisoformat(self.usage_end) - date.fromisoformat(self.usage_start)).days + 1

    def seats_on(self, day: date) -> int:
        """Return the billable seat count on the given date."""
        # Select an absolute count. A rerun never subtracts another reduction.
        if self.confirmed and day.isoformat() >= self.effective_date:
            return self.proposed_seats
        return self.purchased_seats

    def annual_cost(self, seats: int) -> int | None:
        """Annualize a fixed seat count in cents for comparing renewal options.

        Zero seats cost zero even when the unit price is unknown. Use
        scheduled_cents for a year in which the seat count can change.
        """
        if self.unit_price_cents is None:
            return None if seats else 0
        return seats * self.unit_price_cents * (12 if self.billing_period == "Monthly" else 1)

    @property
    def savings_cents(self) -> int | None:
        """Return the annualized price difference, which can precede confirmation."""
        return self.annual_cost(self.purchased_seats - self.proposed_seats)

    def bills(self, year: int) -> tuple[tuple[date, int, int | None], ...]:
        """Return (due date, seats, cents) for each date with billable seats.

        An existing subscription can bill before the renewal month. Each
        due date uses the original renewal day, clamped for short months.
        Confirmed changes apply to whole bills on or after their effective date.
        """
        renewal = date.fromisoformat(self.renewal_date)
        months = range(1, 13) if self.billing_period == "Monthly" else (renewal.month,)
        rows = []
        for month in months:
            due = date(year, month, min(renewal.day, monthrange(year, month)[1]))
            seats = self.seats_on(due)
            if seats:
                cost = None if self.unit_price_cents is None else seats * self.unit_price_cents
                rows.append((due, seats, cost))
        return tuple(rows)

    def scheduled_cents(self, year: int) -> int | None:
        """Sum the year's bills in cents, returning None if a due bill is unpriced."""
        amounts = [amount for _, _, amount in self.bills(year)]
        return None if None in amounts else sum(amounts)

    def expense(self, year: int, review: Review) -> Expense:
        """Build a required line using scheduled bills and the matching IT review.

        Raise ValueError if the review belongs to a different item.
        """
        if review.item_id != self.item_id:
            raise ValueError("Use the IT review for this subscription.")
        return Expense(self.item_id, f"SUB:{self.item_id}", year, "required", review.priority,
                       review.reason, 0, self.scheduled_cents(year))
