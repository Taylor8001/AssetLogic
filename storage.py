"""Host-local SQLite persistence for IT records, reviews and plan revisions."""

import json
import os
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import asdict, astuple, replace
from datetime import UTC, datetime
from pathlib import Path

from equipment_csv import EquipmentBatch, parse_equipment_csv
from planning import Expense, Item, ItemChange, PlanRevision, Review
from purchases import DECISIONS, OrderSubscription, PurchaseRequest
from sample_data.p0 import p0_fixture
from subscriptions import Subscription


DEFAULT_DB = Path(__file__).resolve().parent / "data" / "assetlogic.sqlite3"

_SCHEMA = (
    """CREATE TABLE items (
        item_id TEXT PRIMARY KEY, name TEXT NOT NULL
    ) STRICT""",
    """CREATE TABLE reviews (
        review_id TEXT PRIMARY KEY, item_id TEXT NOT NULL REFERENCES items,
        reviewed_on TEXT NOT NULL, reviewer TEXT NOT NULL,
        priority TEXT NOT NULL, reason TEXT NOT NULL,
        owner TEXT NOT NULL DEFAULT '', next_action TEXT NOT NULL DEFAULT '', deadline TEXT,
        request_decision TEXT
    ) STRICT""",
    """CREATE TABLE plan_revisions (
        plan_id TEXT, year INTEGER NOT NULL, revision INTEGER CHECK (revision > 0),
        state TEXT NOT NULL, cap_cents INTEGER CHECK (cap_cents >= 0),
        submitted_at TEXT, cap_reason TEXT, returned_at TEXT,
        PRIMARY KEY (plan_id, revision)
    ) STRICT""",
    """CREATE TABLE plan_lines (
        plan_id TEXT, revision INTEGER, position INTEGER,
        source_id TEXT NOT NULL REFERENCES items, expense_id TEXT NOT NULL,
        year INTEGER NOT NULL, bucket TEXT NOT NULL
            CHECK (bucket IN ('required', 'planned', 'contingency')),
        priority TEXT NOT NULL, reason TEXT NOT NULL,
        one_time_cents INTEGER, recurring_cents INTEGER,
        PRIMARY KEY (plan_id, revision, position),
        UNIQUE (plan_id, revision, expense_id, year),
        FOREIGN KEY (plan_id, revision) REFERENCES plan_revisions
    ) STRICT""",
)


_LINK_SCHEMA = """CREATE TABLE acquisition_links (
    request_id TEXT REFERENCES items, position INTEGER,
    result_id TEXT NOT NULL UNIQUE REFERENCES items,
    PRIMARY KEY (request_id, position)
) STRICT"""


def _order_subscription(db, item_id):
    row = db.execute(
        """SELECT request_id, parent.purchase_date, parent.revision
           FROM acquisition_links
           JOIN items AS parent ON parent.item_id = request_id
           JOIN items AS child ON child.item_id = result_id
           WHERE result_id = ? AND child.record_type = 'subscription'""",
        (item_id,),
    ).fetchone()
    if row:
        request_id, acquired_on, revision = row
        return OrderSubscription(item_id, _request(db, request_id, revision), acquired_on)
    return None


_REQUEST_SCHEMA = """CREATE TABLE purchase_requests (
    item_id TEXT, revision INTEGER,
    kind TEXT NOT NULL, purpose TEXT NOT NULL, quantity INTEGER NOT NULL CHECK (quantity > 0),
    unit_price_cents INTEGER, target_date TEXT NOT NULL,
    service_fee_cents INTEGER, billing_frequency TEXT NOT NULL,
    PRIMARY KEY (item_id, revision),
    FOREIGN KEY (item_id, revision) REFERENCES item_history
) STRICT"""


def _request(db, item_id, revision):
    row = db.execute(
        """SELECT item_id, kind, purpose, quantity, unit_price_cents, target_date,
                  service_fee_cents, billing_frequency
           FROM purchase_requests WHERE item_id = ? AND (? IS NULL OR revision <= ?)
           ORDER BY revision DESC LIMIT 1""",
        (item_id, revision, revision),
    ).fetchone()
    return PurchaseRequest(*row) if row else None


_SUBSCRIPTION_SCHEMA = """CREATE TABLE subscription_terms (
    item_id TEXT, revision INTEGER,
    purchased_seats INTEGER NOT NULL, active_seats INTEGER NOT NULL,
    usage_start TEXT NOT NULL, usage_end TEXT NOT NULL,
    action TEXT NOT NULL, proposed_seats INTEGER NOT NULL,
    unit_price_cents INTEGER, billing_period TEXT NOT NULL,
    renewal_date TEXT NOT NULL, notice_deadline TEXT NOT NULL, effective_date TEXT NOT NULL,
    confirmed INTEGER NOT NULL CHECK (confirmed IN (0, 1)),
    PRIMARY KEY (item_id, revision),
    FOREIGN KEY (item_id, revision) REFERENCES item_history
) STRICT"""


def _subscription(db, item_id, revision):
    row = db.execute(
        """SELECT item_id, purchased_seats, active_seats, usage_start, usage_end, action,
                  proposed_seats, unit_price_cents, billing_period, renewal_date,
                  notice_deadline, effective_date, confirmed
           FROM subscription_terms WHERE item_id = ? AND (? IS NULL OR revision <= ?)
           ORDER BY revision DESC LIMIT 1""",
        (item_id, revision, revision),
    ).fetchone()
    return Subscription(*row[:-1], confirmed=bool(row[-1])) if row else None


class StaleRevisionError(ValueError):
    """The record changed since the caller loaded it."""


# Only these fixed column definitions are interpolated into SQL. Values are bound.
_EQUIPMENT_COLUMNS = {
    "category": "TEXT NOT NULL DEFAULT ''",
    "vendor": "TEXT NOT NULL DEFAULT ''",
    "location": "TEXT NOT NULL DEFAULT ''",
    "department": "TEXT NOT NULL DEFAULT ''",
    "responsible_person": "TEXT NOT NULL DEFAULT ''",
    "purchase_date": "TEXT",
    "purchase_price_cents": "INTEGER CHECK (purchase_price_cents >= 0)",
    "replacement_cost_cents": "INTEGER CHECK (replacement_cost_cents >= 0)",
    "condition": "TEXT NOT NULL DEFAULT ''",
    "lifecycle_status": "TEXT NOT NULL DEFAULT 'Active'",
    "warranty_end": "TEXT",
    "support_end": "TEXT",
    "planned_replacement_date": "TEXT",
    "revision": "INTEGER NOT NULL DEFAULT 1",
    "record_type": "TEXT NOT NULL DEFAULT 'equipment' CHECK (record_type IN ('equipment', 'subscription', 'request'))",
}
_ITEM_FIELDS = ("item_id", "name", *_EQUIPMENT_COLUMNS)
_ITEM_SELECT = f"SELECT {', '.join(_ITEM_FIELDS)} FROM items"
_REVIEW_SELECT = """SELECT review_id, item_id, reviewed_on, reviewer, priority, reason,
                           owner, next_action, deadline, request_decision FROM reviews"""


def _record_change(db, item, action):
    db.execute(
        """INSERT INTO item_history (item_id, revision, changed_at, action, snapshot)
           VALUES (?, ?, ?, ?, ?)""",
        (item.item_id, item.revision, datetime.now(UTC).isoformat(timespec="seconds"),
         action, json.dumps(asdict(item))),
    )


def _initialize_equipment(db):
    """Upgrade P0 rows in place, keeping their existing review and plan links."""
    for name, definition in _EQUIPMENT_COLUMNS.items():
        db.execute(f"ALTER TABLE items ADD COLUMN {name} {definition}")
    db.execute("""CREATE TABLE item_history (
        item_id TEXT REFERENCES items, revision INTEGER, changed_at TEXT NOT NULL,
        action TEXT NOT NULL, snapshot TEXT NOT NULL,
        PRIMARY KEY (item_id, revision)
    ) STRICT""")
    for row in db.execute(_ITEM_SELECT):
        _record_change(db, Item(*row), "Initial record")


def _get_item(db, item_id):
    row = db.execute(_ITEM_SELECT + " WHERE item_id = ?", (item_id,)).fetchone()
    return Item(*row) if row else None


def _update_item(db, item, action):
    updated = replace(item, revision=item.revision + 1)
    assignments = ", ".join(f"{field} = :{field}" for field in _ITEM_FIELDS[1:])
    db.execute(f"UPDATE items SET {assignments} WHERE item_id = :item_id", asdict(updated))
    _record_change(db, updated, action)
    return updated


def _write_item(db, item, *, adding=False):
    current = _get_item(db, item.item_id)
    if adding and current:
        raise ValueError("Record ID already in use. IDs must be unique across all record types.")
    if item.lifecycle_status.strip().casefold() == "retired":
        raise ValueError("Use Retire device to retire an existing device.")
    if item.record_type == "request":
        if current and current.lifecycle_status == "Acquired" and current != item:
            raise ValueError("An acquired request is a historical record.")
        if current is None and item.lifecycle_status == "Active":
            item = replace(item, lifecycle_status="Proposed")
        if item.lifecycle_status != (current.lifecycle_status if current else "Proposed"):
            raise ValueError("Record a request decision in the IT review.")
    if current is None:
        if item.revision != 1:
            raise StaleRevisionError("Device unavailable. Refresh the register.")
        db.execute(
            f"INSERT INTO items ({', '.join(_ITEM_FIELDS)}) "
            f"VALUES ({', '.join(':' + field for field in _ITEM_FIELDS)})",
            asdict(item),
        )
        _record_change(db, item, "Added")
        return item
    if current.record_type != item.record_type:
        raise ValueError("Cannot change the type of an existing record.")
    if current.revision != item.revision or current.lifecycle_status == "Retired":
        raise StaleRevisionError("This device changed. Refresh and review it before saving.")
    if current == item:
        return current
    return _update_item(db, item, "Edited")


def _insert_review(db, review):
    db.execute(
        """INSERT INTO reviews
           (review_id, item_id, reviewed_on, reviewer, priority, reason, owner, next_action,
            deadline, request_decision)
           VALUES (:review_id, :item_id, :reviewed_on, :reviewer, :priority, :reason,
                   :owner, :next_action, :deadline, :request_decision)""",
        asdict(review),
    )


def _insert_plan(db, plan):
    db.execute(
        """INSERT INTO plan_revisions
           (plan_id, year, revision, state, cap_cents, submitted_at, cap_reason, returned_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (plan.plan_id, plan.year, plan.revision, plan.state, plan.cap_cents,
         plan.submitted_at, plan.cap_reason, plan.returned_at),
    )
    db.executemany(
        """INSERT INTO plan_lines
           (plan_id, revision, position, source_id, expense_id, year, bucket,
            priority, reason, one_time_cents, recurring_cents)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        ((plan.plan_id, plan.revision, i, *astuple(line))
         for i, line in enumerate(plan.lines)),
    )


class Storage:
    def __init__(self, path: str | Path | None = None, *, seed_demo: bool = True):
        self.path = Path(path or os.getenv("ASSETLOGIC_DB_PATH") or DEFAULT_DB).resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Serialize the fresh-database check with schema creation and seeding.
        with self._transaction(write=True) as db:
            tables = {r[0] for r in db.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )}
            if tables:
                if not {"items", "reviews", "plan_revisions", "plan_lines"} <= tables:
                    raise ValueError("Unrecognized database. Check the AssetLogic database path.")
                # Preserve older revisions without inventing submission dates.
                columns = {row[1] for row in db.execute("PRAGMA table_info(plan_revisions)")}
                if "submitted_at" not in columns:
                    db.execute("ALTER TABLE plan_revisions ADD COLUMN submitted_at TEXT")
                if "cap_reason" not in columns:
                    db.execute("ALTER TABLE plan_revisions ADD COLUMN cap_reason TEXT")
                if "returned_at" not in columns:
                    db.execute("ALTER TABLE plan_revisions ADD COLUMN returned_at TEXT")
                if "item_history" not in tables:
                    _initialize_equipment(db)
                elif "record_type" not in {r[1] for r in db.execute("PRAGMA table_info(items)")}:
                    db.execute("ALTER TABLE items ADD COLUMN record_type " + _EQUIPMENT_COLUMNS["record_type"])
                review_columns = {r[1] for r in db.execute("PRAGMA table_info(reviews)")}
                if "owner" not in review_columns:
                    db.execute("ALTER TABLE reviews ADD COLUMN owner TEXT NOT NULL DEFAULT ''")
                if "next_action" not in review_columns:
                    db.execute("ALTER TABLE reviews ADD COLUMN next_action TEXT NOT NULL DEFAULT ''")
                if "deadline" not in review_columns:
                    db.execute("ALTER TABLE reviews ADD COLUMN deadline TEXT")
                if "request_decision" not in review_columns:
                    db.execute("ALTER TABLE reviews ADD COLUMN request_decision TEXT")
                if "purchase_requests" not in tables:
                    db.execute(_REQUEST_SCHEMA)
                if "acquisition_links" not in tables:
                    db.execute(_LINK_SCHEMA)
                if "subscription_terms" not in tables:
                    db.execute(_SUBSCRIPTION_SCHEMA)
                return
            for statement in _SCHEMA:
                db.execute(statement)
            _initialize_equipment(db)
            db.execute(_REQUEST_SCHEMA)
            db.execute(_LINK_SCHEMA)
            db.execute(_SUBSCRIPTION_SCHEMA)
            if seed_demo:
                items, reviews, plan = p0_fixture()
                for item in items:
                    _write_item(db, item, adding=True)
                for review in reviews:
                    _insert_review(db, review)
                _insert_plan(db, plan)

    @contextmanager
    def _transaction(self, *, write=False):
        with closing(sqlite3.connect(self.path, isolation_level=None)) as db:
            db.execute("PRAGMA foreign_keys = ON")
            with db:
                db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                yield db

    def list_items(self, *, retired: bool = False, record_type: str = "equipment") -> tuple[Item, ...]:
        with self._transaction() as db:
            rows = db.execute(
                _ITEM_SELECT + " WHERE record_type = ? AND (lifecycle_status = 'Retired') = ? ORDER BY item_id",
                (record_type, retired),
            )
            return tuple(Item(*row) for row in rows)

    def get_item(self, item_id: str) -> Item | None:
        with self._transaction() as db:
            return _get_item(db, item_id)

    def add_item(self, item: Item) -> Item:
        with self._transaction(write=True) as db:
            return _write_item(db, item, adding=True)

    def equipment_csv(self, content: bytes, *, confirm: bool = False) -> EquipmentBatch:
        """Preview by default. Confirmation validates the exact upload again under a write lock."""
        batch = parse_equipment_csv(content)
        with self._transaction(write=confirm) as db:
            batch.check_existing({row[0] for row in db.execute("SELECT item_id FROM items")})
            if confirm and not batch.errors:
                for item in batch.items:
                    _write_item(db, item, adding=True)
        return batch

    def save_item(self, item: Item) -> Item:
        """Keep the P0 upsert contract and check the version before editing."""
        with self._transaction(write=True) as db:
            return _write_item(db, item)

    def retire_item(self, item_id: str, revision: int) -> Item:
        with self._transaction(write=True) as db:
            item = _get_item(db, item_id)
            if (item is None or item.record_type != "equipment" or item.revision != revision
                    or item.lifecycle_status == "Retired"):
                raise StaleRevisionError("This device changed. Refresh before retiring it.")
            return _update_item(db, replace(item, lifecycle_status="Retired"), "Retired")

    def item_history(self, item_id: str) -> tuple[ItemChange, ...]:
        with self._transaction() as db:
            rows = db.execute(
                """SELECT changed_at, action, snapshot FROM item_history
                   WHERE item_id = ? ORDER BY revision""",
                (item_id,),
            )
            return tuple(ItemChange(when, action, Item(**json.loads(data)))
                         for when, action, data in rows)

    def add_review(self, review: Review, *, expected_count: int | None = None,
                   expected_revision: int | None = None) -> None:
        """Append without overwriting decisions. Reject a stale open review form."""
        with self._transaction(write=True) as db:
            item = _get_item(db, review.item_id)
            if item is None or item.lifecycle_status == "Retired":
                raise ValueError("Reviews require an active record.")
            if expected_count is not None:
                count = db.execute("SELECT count(*) FROM reviews WHERE item_id = ?",
                                   (review.item_id,)).fetchone()[0]
                if count != expected_count:
                    raise StaleRevisionError("Another review was saved. Check the history and try again.")
            if review.request_decision is not None:
                if item.revision != expected_revision:
                    raise StaleRevisionError("Request changed. Refresh and review its details.")
                if item.record_type != "request" or not _request(db, item.item_id, item.revision):
                    raise ValueError("Save the purchase details before deciding.")
                if review.request_decision not in DECISIONS.get(item.lifecycle_status, ()):
                    raise ValueError("This decision is unavailable for the current request status.")
                latest = db.execute("SELECT MAX(reviewed_on) FROM reviews WHERE item_id = ?",
                                    (item.item_id,)).fetchone()[0]
                if latest and review.reviewed_on < latest:
                    raise ValueError("A status change cannot predate the latest review.")
                _update_item(db, replace(item, lifecycle_status=review.request_decision),
                             review.request_decision)
            _insert_review(db, review)

    def list_reviews(self, item_id: str) -> tuple[Review, ...]:
        """Oldest first. For equal review dates, the last appended decision wins."""
        with self._transaction() as db:
            rows = db.execute(
                _REVIEW_SELECT + " WHERE item_id = ? ORDER BY reviewed_on, rowid",
                (item_id,),
            )
            return tuple(Review(*row) for row in rows)

    def queue_records(self):
        """Read the registers, latest reviews and related terms in one SQLite snapshot."""
        with self._transaction() as db:
            latest = {
                row[1]: Review(*row) for row in db.execute(
                    _REVIEW_SELECT + """ WHERE rowid IN (
                        SELECT id FROM (
                            SELECT rowid AS id, row_number() OVER (
                                PARTITION BY item_id ORDER BY reviewed_on DESC, rowid DESC
                            ) AS position FROM reviews
                        ) WHERE position = 1
                    )"""
                )
            }
            records = []
            for row in db.execute(_ITEM_SELECT + " WHERE lifecycle_status != 'Retired'"):
                item = Item(*row)
                terms = None
                if item.record_type == "request":
                    terms = _request(db, item.item_id, item.revision)
                elif item.record_type == "subscription":
                    terms = (_order_subscription(db, item.item_id)
                             or _subscription(db, item.item_id, item.revision))
                records.append((item, latest.get(item.item_id), terms))
            return tuple(records)

    def get_request(self, item_id: str, revision: int | None = None) -> PurchaseRequest | None:
        with self._transaction() as db:
            return _request(db, item_id, revision)

    def save_request(self, item: Item, request: PurchaseRequest) -> Item:
        """Save the order and the shared item snapshot together, without acquiring anything."""
        if item.record_type != "request" or request.item_id != item.item_id:
            raise ValueError("Use the matching purchase request.")
        if not item.department.strip():
            raise ValueError("Enter the requesting department.")
        with self._transaction(write=True) as db:
            current = _get_item(db, item.item_id)
            if not current or current.revision != item.revision or current.record_type != "request":
                raise StaleRevisionError("Request changed. Refresh before saving.")
            # Older identity-only requests used the generic Active status.
            status = "Proposed" if current.lifecycle_status == "Active" else current.lifecycle_status
            if status not in DECISIONS:
                raise ValueError("Only proposed or held requests can be edited.")
            item = replace(current, name=item.name, department=item.department, lifecycle_status=status)
            if item == current and request == _request(db, item.item_id, item.revision):
                return current
            saved = _update_item(db, item, "Request details saved")
            db.execute(
                """INSERT INTO purchase_requests
                   (item_id, revision, kind, purpose, quantity, unit_price_cents, target_date,
                    service_fee_cents, billing_frequency)
                   VALUES (:item_id, :revision, :kind, :purpose, :quantity, :unit_price_cents,
                           :target_date, :service_fee_cents, :billing_frequency)""",
                {**asdict(request), "revision": saved.revision},
            )
            return saved

    def acquired_items(self, request_id: str) -> tuple[Item, ...]:
        """Return the actual issued records, including any later retired equipment."""
        with self._transaction() as db:
            rows = db.execute(
                _ITEM_SELECT + """ JOIN acquisition_links ON result_id = items.item_id
                                  WHERE request_id = ? ORDER BY position""",
                (request_id,),
            )
            return tuple(Item(*row) for row in rows)

    def source_request_id(self, result_id: str) -> str | None:
        with self._transaction() as db:
            row = db.execute("SELECT request_id FROM acquisition_links WHERE result_id = ?",
                             (result_id,)).fetchone()
            return row[0] if row else None

    def acquire_request(self, request_id: str, expected_revision: int, acquired_on: str) -> tuple[Item, ...]:
        """Issue all records and their links once, under the same lock as the approval check."""
        with self._transaction(write=True) as db:
            item = _get_item(db, request_id)
            if not item or item.record_type != "request":
                raise ValueError("Choose an existing purchase request.")
            if item.lifecycle_status == "Acquired":
                raise StaleRevisionError("Already acquired. Refresh to see the issued IDs.")
            if item.revision != expected_revision:
                raise StaleRevisionError("Request changed. Refresh before recording acquisition.")
            request = _request(db, request_id, expected_revision)
            if item.lifecycle_status != "Approved" or not request:
                raise ValueError("Acquisition requires an approved request.")
            acquired = replace(item, lifecycle_status="Acquired", purchase_date=acquired_on)
            if not acquired.purchase_date:
                raise ValueError("Enter the acquisition date.")
            _update_item(db, acquired, "Acquired")
            issued = []

            def issue(base_id, name, record_type, price):
                result_id = base_id
                suffix = 1
                while _get_item(db, result_id):
                    suffix += 1
                    result_id = f"{base_id}-{suffix}"
                result = Item(result_id, name, record_type=record_type, department=item.department,
                              vendor=item.vendor, purchase_date=acquired_on, purchase_price_cents=price)
                _write_item(db, result, adding=True)
                db.execute("INSERT INTO acquisition_links (request_id, position, result_id) VALUES (?, ?, ?)",
                           (request_id, len(issued), result_id))
                issued.append(result)

            equipment = request.kind == "Equipment"
            if equipment:
                for number in range(1, request.quantity + 1):
                    issue(f"{request_id}-EQ-{number:03d}", f"{item.name} #{number}",
                          "equipment", request.unit_price_cents)
            if not equipment or request.billing_frequency != "None":
                # A service bundled with equipment carries no second purchase price.
                issue(f"{request_id}-SUB", f"{item.name} service" if equipment else item.name,
                      "subscription", 0 if equipment else request.one_time_cents)
            return tuple(issued)

    def get_subscription(self, item_id: str, revision: int | None = None) -> Subscription | OrderSubscription | None:
        with self._transaction() as db:
            return _order_subscription(db, item_id) or _subscription(db, item_id, revision)

    def save_subscription(self, item: Item, terms: Subscription) -> Item:
        """Append a proposal or confirm the exact saved terms in one item revision."""
        if terms.item_id != item.item_id or item.record_type != "subscription":
            raise ValueError("Use the matching subscription record.")
        if not item.vendor.strip() or not item.department.strip():
            raise ValueError("Enter a vendor and department.")
        with self._transaction(write=True) as db:
            current = _get_item(db, item.item_id)
            if not current or current.revision != item.revision or current.record_type != "subscription":
                raise StaleRevisionError("Subscription changed. Refresh before saving.")
            if _order_subscription(db, item.item_id):
                raise ValueError("This subscription is billed once through its purchase request.")
            previous = _subscription(db, item.item_id, item.revision)
            if previous and previous.confirmed:
                raise ValueError("These renewal terms have already been confirmed.")
            if terms.confirmed and (item != current or previous != replace(terms, confirmed=False)):
                raise ValueError("Save the proposed terms before confirming them.")
            if previous == terms and current == item:
                return current
            action = "Terms confirmed" if terms.confirmed else "Renewal proposed"
            updated = _update_item(db, item, action)
            db.execute(
                """INSERT INTO subscription_terms
                   (item_id, revision, purchased_seats, active_seats, usage_start, usage_end,
                    action, proposed_seats, unit_price_cents, billing_period, renewal_date,
                    notice_deadline, effective_date, confirmed)
                   VALUES (:item_id, :revision, :purchased_seats, :active_seats, :usage_start,
                           :usage_end, :action, :proposed_seats, :unit_price_cents, :billing_period,
                           :renewal_date, :notice_deadline, :effective_date, :confirmed)""",
                {**asdict(terms), "revision": updated.revision},
            )
            return updated

    def get_plan(self, plan_id: str, revision: int | None = None) -> PlanRevision | None:
        """Read a specific revision or the latest, including lines for all years."""
        with self._transaction() as db:
            row = db.execute(
                """SELECT year, revision, state, cap_cents, submitted_at, cap_reason, returned_at
                   FROM plan_revisions
                   WHERE plan_id = ? AND (? IS NULL OR revision = ?)
                   ORDER BY revision DESC LIMIT 1""",
                (plan_id, revision, revision),
            ).fetchone()
            if row is None:
                return None
            year, revision, state, cap, submitted_at, cap_reason, returned_at = row
            rows = db.execute(
                """SELECT source_id, expense_id, year, bucket, priority, reason,
                          one_time_cents, recurring_cents
                   FROM plan_lines WHERE plan_id = ? AND revision = ? ORDER BY position""",
                (plan_id, revision),
            )
            lines = tuple(Expense(*line) for line in rows)
            return PlanRevision(plan_id, year, revision, state, lines, cap, submitted_at,
                                cap_reason, returned_at)

    def plan_history(self, plan_id: str) -> tuple[tuple[int, str], ...]:
        """Newest first. A run of IT revisions uses the preceding Finance return."""
        with self._transaction() as db:
            return tuple(db.execute(
                "SELECT revision, state FROM plan_revisions WHERE plan_id = ? ORDER BY revision DESC",
                (plan_id,),
            ))

    def save_revision(self, preview: PlanRevision) -> PlanRevision:
        """Publish IT's revised selection against the same returned cap."""
        if preview.state not in ("returned", "revised") or preview.cap_cents is None:
            raise ValueError("A revision requires a returned plan.")
        parent = self.get_plan(preview.plan_id)
        if parent is None or replace(parent, lines=preview.lines) != preview:
            raise StaleRevisionError("Refresh the returned plan before saving.")
        if parent.lines == preview.lines:
            raise ValueError("Change at least one selection before saving.")
        snapshot = replace(
            preview, revision=preview.revision + 1, state="revised",
            submitted_at=datetime.now(UTC).isoformat(timespec="seconds"),
        )
        # save_plan checks the version again under the write lock.
        self.save_plan(snapshot)
        return snapshot

    def submit_plan(self, displayed: PlanRevision) -> PlanRevision:
        """Submit exactly the displayed version, never a newer one loaded on click."""
        if displayed.state not in ("draft", "returned", "revised"):
            raise StaleRevisionError("This plan is already awaiting Finance review.")
        snapshot = replace(
            displayed, revision=displayed.revision + 1, state="submitted",
            cap_cents=None, cap_reason=None, returned_at=None,
            submitted_at=datetime.now(UTC).isoformat(timespec="seconds"),
        )
        # save_plan checks the revision and inserts all lines in one transaction.
        self.save_plan(snapshot)
        return snapshot

    def save_plan(self, plan: PlanRevision) -> None:
        """Append revision 1 or exactly the next revision, without replacing history."""
        with self._transaction(write=True) as db:
            latest = db.execute(
                "SELECT COALESCE(MAX(revision), 0) FROM plan_revisions WHERE plan_id = ?",
                (plan.plan_id,),
            ).fetchone()[0]
            if plan.revision != latest + 1:
                raise StaleRevisionError("Reload the latest plan before saving.")
            # A request may have been held or declined in another IT session.
            excluded = {row[0] for row in db.execute(
                """SELECT item_id FROM items WHERE record_type = 'request'
                   AND lifecycle_status IN ('On hold', 'Declined')"""
            )}
            if any(line.source_id in excluded for line in plan.lines):
                raise StaleRevisionError("Revise selections to remove held or declined requests.")
            # Newly issued devices have inventory prices, not additional purchase bills.
            linked = {}
            acquired = {}
            for request_id, result, kind, day in db.execute(
                """SELECT request_id, result_id, child.record_type, parent.purchase_date
                   FROM acquisition_links JOIN items AS child ON result_id = child.item_id
                   JOIN items AS parent ON request_id = parent.item_id"""
            ):
                linked[result] = (kind, int(day[:4]))
                acquired[request_id] = day
            for line in plan.lines:
                if line.source_id in linked:
                    kind, acquired_year = linked[line.source_id]
                    if kind == "subscription" or (line.year == acquired_year and line.one_time_cents != 0):
                        raise StaleRevisionError("Use the original request for acquisition and service charges.")
                if line.source_id in acquired:
                    day = acquired[line.source_id]
                    request = _request(db, line.source_id, None)
                    if (line.expense_id != f"REQ:{line.source_id}" or line.bucket == "contingency"
                            or (line.one_time_cents, line.recurring_cents) != request.charges(line.year, day)):
                        raise StaleRevisionError("Revise selections to use the recorded acquisition date.")
            _insert_plan(db, plan)

    def return_cap(self, plan_id: str, revision: int, cap_cents: int,
                   reason: str | None = None) -> None:
        """Return a cap exactly once for the submitted revision Finance reviewed."""
        if type(cap_cents) is not int or not 0 <= cap_cents <= 2**63 - 1:
            raise ValueError("A cap must fit in a nonnegative SQLite integer in cents.")
        reason = (reason or "").strip() or None
        with self._transaction(write=True) as db:
            result = db.execute(
                """UPDATE plan_revisions
                   SET state = 'returned', cap_cents = ?, cap_reason = ?, returned_at = ?
                   WHERE plan_id = ? AND revision = ? AND state = 'submitted'
                   AND cap_cents IS NULL AND revision = (
                       SELECT MAX(revision) FROM plan_revisions WHERE plan_id = ?
                   )""",
                (cap_cents, reason, datetime.now(UTC).isoformat(timespec="seconds"),
                 plan_id, revision, plan_id),
            )
            if result.rowcount != 1:
                raise StaleRevisionError("Reload the latest submission before returning a cap.")
