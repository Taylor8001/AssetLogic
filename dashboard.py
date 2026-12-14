"""Read-only IT queue rules. The latest assessment is the only source of priority."""

from dataclasses import dataclass
from datetime import date

from planning import PRIORITIES, Item, Review
from purchases import OrderSubscription, PurchaseRequest
from subscriptions import Subscription


UNREVIEWED = "Unreviewed"
LEVELS = (*PRIORITIES, UNREVIEWED)


@dataclass(frozen=True)
class QueueEntry:
    """Combine a register item with the next deadline and current review flags."""

    item: Item
    review: Review | None
    due: str | None
    notice: bool
    overdue: bool
    missing_price: bool

    @property
    def priority(self):
        """Keep unreviewed items separate from the five IT-assigned levels."""
        return self.review.priority if self.review else UNREVIEWED

    @property
    def department(self):
        """Group blank departments under the shared Unassigned filter."""
        return self.item.department or "Unassigned"


def build_queue(records, as_of: date) -> tuple[QueueEntry, ...]:
    """Build the actionable queue from Storage.queue_records() for a given day.

    Each record contains an item, its latest review and any related terms.
    Current register prices drive quote flags. Within each priority, dated
    work comes first, with the earliest deadline at the top.
    """
    today = as_of.isoformat()
    entries = []
    for item, review, terms in records:
        if item.lifecycle_status == "Retired":
            continue
        if item.record_type == "request" and item.lifecycle_status in ("Declined", "Acquired"):
            continue
        due = review.deadline if review else None
        notice = False
        if isinstance(terms, Subscription):
            if terms.confirmed and terms.action == "Cancel" and terms.effective_date <= today:
                continue
            # The last day to give notice wins a tie with the IT deadline.
            if not terms.confirmed and (not due or terms.notice_deadline <= due):
                due = terms.notice_deadline
                notice = True
            missing = terms.unit_price_cents is None
        elif isinstance(terms, OrderSubscription):
            missing = terms.request.service_fee_cents is None or item.purchase_price_cents is None
        elif isinstance(terms, PurchaseRequest):
            missing = terms.unit_price_cents is None or terms.service_fee_cents is None
        elif item.record_type == "equipment":
            missing = item.replacement_cost_cents is None
        else:
            # An identity-only request or subscription has no quote yet.
            missing = True
        entries.append(QueueEntry(item, review, due, notice, bool(due and due < today), missing))

    return tuple(sorted(entries, key=lambda row: (
        LEVELS.index(row.priority), row.due is None, row.due, row.item.item_id,
    )))


def filter_queue(entries, *, search="", record_type=None, department=None, status=None, priority=None):
    """Return matching entries in queue order.

    Search the ID and name for a case-insensitive substring. All selected
    filters must match the corresponding record values exactly.
    """
    query = search.strip().casefold()
    return tuple(
        row for row in entries
        if (query in row.item.item_id.casefold() or query in row.item.name.casefold())
        and (not record_type or row.item.record_type == record_type)
        and (not department or row.department == department)
        and (not status or row.item.lifecycle_status == status)
        and (not priority or row.priority == priority)
    )
