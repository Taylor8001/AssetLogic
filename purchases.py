"""New purchases and their order-wide service charges, independent of inventory."""

from calendar import monthrange
from dataclasses import dataclass
from datetime import date

from planning import Expense, Review, validate_date


KINDS = ("Equipment", "Software", "Service")
FREQUENCIES = ("None", "Annual", "Monthly")
# The keys are the request states from which IT can still make a decision.
DECISIONS = {
    "Proposed": ("Approved", "On hold", "Declined"),
    "On hold": ("Approved", "Declined"),
}


@dataclass(frozen=True)
class PurchaseRequest:
    """Describe an order before or after IT records its acquisition.

    Quantity multiplies the unit price only. Each service fee covers the
    entire order for one billing period. Both prices use USD cents and
    accept None for a pending quote when that charge applies.
    """

    item_id: str
    kind: str
    purpose: str
    quantity: int
    unit_price_cents: int | None
    target_date: str
    service_fee_cents: int | None = 0
    billing_frequency: str = "None"

    def __post_init__(self):
        if not self.item_id.strip() or self.kind not in KINDS or not self.purpose.strip():
            raise ValueError("Enter the request ID, type and purpose.")
        validate_date(self.target_date, "target date")
        if type(self.quantity) is not int or not 1 <= self.quantity < 2**63:
            raise ValueError("Quantity must be a positive whole number.")
        if self.billing_frequency not in FREQUENCIES:
            raise ValueError("Choose a service billing frequency.")
        if self.billing_frequency == "None" and self.service_fee_cents != 0:
            raise ValueError("Choose Annual or Monthly for a service fee.")
        for amount, multiplier in ((self.unit_price_cents, self.quantity),
                                   (self.service_fee_cents, 12 if self.billing_frequency == "Monthly" else 1)):
            if amount is not None and (type(amount) is not int or not 0 <= amount * multiplier < 2**63):
                raise ValueError("Costs must be nonnegative whole cents within range.")

    @property
    def one_time_cents(self) -> int | None:
        """Return the acquisition subtotal or None while the unit price is unknown."""
        return None if self.unit_price_cents is None else self.quantity * self.unit_price_cents

    def bills(self, year: int, acquired_on: str | None = None) -> tuple[tuple[date, int | None], ...]:
        """Return (due date, fee in cents) pairs for the selected calendar year.

        The acquisition date replaces the proposed target as the first bill.
        Each month uses that original day, clamped to the last day available.
        """
        start = date.fromisoformat(acquired_on or self.target_date)
        if year < start.year or self.billing_frequency == "None":
            return ()
        months = (start.month,)
        if self.billing_frequency == "Monthly":
            months = range(start.month if year == start.year else 1, 13)
        return tuple(
            (date(year, month, min(start.day, monthrange(year, month)[1])), self.service_fee_cents)
            for month in months
        )

    def recurring_cents(self, year: int, acquired_on: str | None = None) -> int | None:
        """Sum fees due that year, returning zero for no bills or None for an unknown fee."""
        costs = [cost for _, cost in self.bills(year, acquired_on)]
        return None if None in costs else sum(costs)

    def charges(self, year: int, acquired_on: str | None = None) -> tuple[int | None, int | None] | None:
        """Return (purchase cents, service cents) or None to omit the year's line.

        Keep the acquisition year even for a free purchase. Within a returned
        pair, None marks a component awaiting a price.
        """
        start = date.fromisoformat(acquired_on or self.target_date).year
        recurring = self.recurring_cents(year, acquired_on)
        if year != start and recurring == 0:
            return None
        return (self.one_time_cents if year == start else 0, recurring)

    def expense(self, year: int, review: Review, *, acquired_on: str | None = None) -> Expense | None:
        """Build the order's planned expense when charges apply that year.

        Raise ValueError if the supplied review belongs to another item.
        """
        if review.item_id != self.item_id:
            raise ValueError("Use the IT review for this request.")
        amounts = self.charges(year, acquired_on)
        if amounts is None:
            return None
        return Expense(self.item_id, f"REQ:{self.item_id}", year, "planned", review.priority,
                       review.reason, *amounts)


@dataclass(frozen=True)
class OrderSubscription:
    """A linked service shares its order's schedule. It has no independent per-seat bill."""

    item_id: str
    request: PurchaseRequest
    acquired_on: str

    def bills(self, year: int) -> tuple[tuple[date, int | None], ...]:
        """Read the parent order's service schedule from the acquisition date."""
        return self.request.bills(year, self.acquired_on)

    def scheduled_cents(self, year: int) -> int | None:
        """Return the order's scheduled service cost in cents or None if unpriced."""
        return self.request.recurring_cents(year, self.acquired_on)
