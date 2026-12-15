"""Named-seat renewal decisions and scheduled charges for existing subscriptions."""

from calendar import monthrange
from dataclasses import dataclass, field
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
    # Loaded from earlier confirmed rows. Exclude it from proposal equality
    # so confirmation checks the submitted fields against the saved proposal.
    history: tuple["Subscription", ...] = field(default=(), compare=False, repr=False)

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
            annual = self.annual_cost(self.purchased_seats)
            if annual is not None and annual >= 2**63:
                raise ValueError("Annual cost exceeds the supported range.")

    @property
    def usage_days(self) -> int:
        """Count both endpoints of the observed usage window."""
        return (date.fromisoformat(self.usage_end) - date.fromisoformat(self.usage_start)).days + 1

    def validate_successor(self, previous: "Subscription") -> None:
        """Keep confirmed cycles in order, even while editing a later proposal."""
        if self.renewal_date <= previous.renewal_date or self.effective_date <= previous.effective_date:
            raise ValueError("Use a later renewal date and a later effective date than the last agreement.")
        if previous.proposed_seats and self.purchased_seats != previous.proposed_seats:
            raise ValueError(f"The last confirmed agreement has {previous.proposed_seats} seats.")
        if not previous.proposed_seats and (self.action != "Renew" or not self.proposed_seats):
            raise ValueError("To restart a cancelled subscription, choose Renew and enter a positive seat count.")

    def _terms_on(self, day: date) -> tuple["Subscription", int]:
        """Find the rate and seat count in effect, ignoring unconfirmed proposals."""
        for terms in reversed((*self.history, self)):
            if terms.confirmed and day.isoformat() >= terms.effective_date:
                return terms, terms.proposed_seats
        first = self.history[0] if self.history else self
        return first, first.purchased_seats

    def seats_on(self, day: date) -> int:
        """Return the billable seat count on the given date."""
        return self._terms_on(day)[1]

    def annual_cost_on(self, day: date) -> int | None:
        """Annualize the agreement in effect on the selected date."""
        terms, seats = self._terms_on(day)
        return terms.annual_cost(seats)

    def annual_cost(self, seats: int) -> int | None:
        """Annualize a fixed seat count in cents for comparing renewal options.

        Zero seats cost zero even when the unit price is unknown. Use
        scheduled_cost for a year in which the seat count or rate can change.
        """
        if self.unit_price_cents is None:
            return None if seats else 0
        return seats * self.unit_price_cents * (12 if self.billing_period == "Monthly" else 1)

    @property
    def previous_cost_cents(self) -> int | None:
        """Compare the proposal with the last confirmed rate, even before renewal."""
        if not self.history:
            return self.annual_cost(self.purchased_seats)
        previous = self.history[-1]
        return previous.annual_cost(previous.proposed_seats)

    @property
    def savings_cents(self) -> int | None:
        """Return the annualized price difference, which can precede confirmation."""
        before = self.previous_cost_cents
        after = self.annual_cost(self.proposed_seats)
        return None if before is None or after is None else before - after

    def bills(self, year: int) -> tuple[tuple[date, int, int | None], ...]:
        """Return (due date, seats, cents) for each date with billable seats.

        An existing subscription can bill before the renewal month. Each
        due date uses the original renewal day, clamped for short months.
        Confirmed changes apply to whole bills on or after their effective date.
        """
        # Each confirmed agreement owns a non-overlapping interval. The first
        # also describes the original seats and rate before the first renewal.
        agreements = self.history
        if self.confirmed or not agreements:
            agreements = (*agreements, self)
        rows = []
        for index, terms in enumerate(agreements):
            renewal = date.fromisoformat(terms.renewal_date)
            months = range(1, 13) if terms.billing_period == "Monthly" else (renewal.month,)
            for month in months:
                due = date(year, month, min(renewal.day, monthrange(year, month)[1]))
                if index and due.isoformat() < terms.effective_date:
                    continue
                if index + 1 < len(agreements) and due.isoformat() >= agreements[index + 1].effective_date:
                    continue
                seats = terms.seats_on(due)
                if seats:
                    price = terms.unit_price_cents
                    rows.append((due, seats, None if price is None else seats * price))
        return tuple(rows)

    def scheduled_cost(self, year: int) -> tuple[int | None, bool]:
        """Return known cents and whether that subtotal covers only some bills.

        No bills cost zero. A year with bills but no prices is entirely unknown.
        """
        amounts = [amount for _, _, amount in self.bills(year)]
        known = [amount for amount in amounts if amount is not None]
        if amounts and not known:
            return None, False
        return sum(known), len(known) < len(amounts)

    def scheduled_cents(self, year: int) -> int | None:
        """Return the known subtotal. Use scheduled_cost to check completeness."""
        return self.scheduled_cost(year)[0]

    def expense(self, year: int, review: Review) -> Expense:
        """Build a required line using scheduled bills and the matching IT review.

        Raise ValueError if the review belongs to a different item.
        """
        if review.item_id != self.item_id:
            raise ValueError("Use the IT review for this subscription.")
        return Expense(self.item_id, f"SUB:{self.item_id}", year, "required", review.priority,
                       review.reason, 0, *self.scheduled_cost(year))
