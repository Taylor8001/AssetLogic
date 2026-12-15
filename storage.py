"""Persist IT records and annual plans in one local SQLite database.

Storage owns transaction boundaries. Helpers that accept a connection use
the caller's transaction so a record, its history and its links commit together.
Item revisions track register edits. Plan snapshots freeze the selected expenses
so Finance can still see the prices and reasons IT originally submitted. Only
returning a cap advances the public plan revision.
"""

import json
import os
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import asdict, astuple, replace
from datetime import UTC, datetime
from pathlib import Path

import backup
from equipment_csv import EquipmentBatch, parse_equipment_csv
from planning import MAX_LIFESPAN_YEARS, CarryForward, Expense, Item, ItemChange, PlanRevision, Review
from purchases import DECISIONS, OrderSubscription, PurchaseRequest
from sample_data import demo
from subscriptions import Subscription


DEFAULT_DB = Path(__file__).resolve().parent / "data" / "assetlogic.sqlite3"

# Fresh databases start with the same core tables as early installations.
# _initialize_equipment then adds the register fields and item history to both.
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
        submitted_at TEXT, cap_reason TEXT, returned_at TEXT, carry_baseline TEXT,
        PRIMARY KEY (plan_id, revision)
    ) STRICT""",
    """CREATE TABLE plan_lines (
        plan_id TEXT, revision INTEGER, position INTEGER,
        source_id TEXT NOT NULL REFERENCES items, expense_id TEXT NOT NULL,
        year INTEGER NOT NULL, bucket TEXT NOT NULL
            CHECK (bucket IN ('required', 'planned', 'contingency')),
        priority TEXT NOT NULL, reason TEXT NOT NULL,
        one_time_cents INTEGER, recurring_cents INTEGER,
        partial_recurring INTEGER NOT NULL DEFAULT 0 CHECK (partial_recurring IN (0, 1)),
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
    """Derive an issued service's bills from its parent order and acquisition date."""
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
    """Find the last order details saved at or before the requested item revision."""
    # An approval changes the item revision without writing new order details.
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
    """Load the latest decision and prior agreements visible at this item revision."""
    rows = db.execute(
        """SELECT item_id, purchased_seats, active_seats, usage_start, usage_end, action,
                  proposed_seats, unit_price_cents, billing_period, renewal_date,
                  notice_deadline, effective_date, confirmed
           FROM subscription_terms WHERE item_id = ? AND (? IS NULL OR revision <= ?)
           ORDER BY revision DESC""",
        (item_id, revision, revision),
    )
    latest = rows.fetchone()
    if latest is None:
        return None
    history = [Subscription(*row[:-1], confirmed=True) for row in rows if row[-1]]
    return Subscription(*latest[:-1], confirmed=bool(latest[-1]), history=tuple(reversed(history)))


def _insert_subscription(db, terms, revision):
    db.execute(
        """INSERT INTO subscription_terms
           (item_id, revision, purchased_seats, active_seats, usage_start, usage_end,
            action, proposed_seats, unit_price_cents, billing_period, renewal_date,
            notice_deadline, effective_date, confirmed)
           VALUES (:item_id, :revision, :purchased_seats, :active_seats, :usage_start,
                   :usage_end, :action, :proposed_seats, :unit_price_cents, :billing_period,
                   :renewal_date, :notice_deadline, :effective_date, :confirmed)""",
        {**asdict(replace(terms, history=())), "revision": revision},
    )


class StaleRevisionError(ValueError):
    """A save conflicts with stored state. Reload before retrying."""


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
    "lifespan_years": f"INTEGER CHECK (lifespan_years BETWEEN 1 AND {MAX_LIFESPAN_YEARS})",
}
# Positional reads such as Item(*row) depend on the dataclass field order.
_ITEM_FIELDS = ("item_id", "name", *_EQUIPMENT_COLUMNS)
_ITEM_SELECT = f"SELECT {', '.join(_ITEM_FIELDS)} FROM items"
_REVIEW_SELECT = """SELECT review_id, item_id, reviewed_on, reviewer, priority, reason,
                           owner, next_action, deadline, request_decision FROM reviews"""


def _record_change(db, item, action, changed_at=None):
    """Store the complete item at this revision for later history comparisons."""
    db.execute(
        """INSERT INTO item_history (item_id, revision, changed_at, action, snapshot)
           VALUES (?, ?, ?, ?, ?)""",
        (item.item_id, item.revision, changed_at or datetime.now(UTC).isoformat(timespec="seconds"),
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


def _update_item(db, item, action, *, changed_at=None):
    """Advance the item revision and record its history after the caller checks it."""
    updated = replace(item, revision=item.revision + 1)
    assignments = ", ".join(f"{field} = :{field}" for field in _ITEM_FIELDS[1:])
    db.execute(f"UPDATE items SET {assignments} WHERE item_id = :item_id", asdict(updated))
    _record_change(db, updated, action, changed_at)
    return updated


def _write_item(db, item, *, adding=False, added_at=None):
    """Insert or edit a shared item, reserving existing IDs when adding is true.

    A matching, unchanged item keeps its revision. Retirement, approval and
    acquisition have separate workflows that enforce their own prerequisites.
    """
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
        _record_change(db, item, "Added", added_at)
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


def _latest_reviews(db):
    """Map each reviewed item to its latest assessment by date, then insertion order."""
    # Keep this tie-breaker in sync with list_reviews and the backup restore order.
    return {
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


# Existing databases use "revision" as the key joining each saved schedule
# to its lines. Keep that key for compatibility. The public revision counts
# Finance returns through this snapshot, including any earlier demo return.
# Count before filtering history so older exports keep their original number.
_PLAN_SNAPSHOTS = """
    WITH snapshots AS (
        SELECT plan_id, year, revision AS snapshot_id, state, cap_cents,
               submitted_at, cap_reason, returned_at,
               SUM(state = 'returned') OVER (
                   PARTITION BY plan_id ORDER BY revision
               ) AS finance_revision
        FROM plan_revisions
    )
"""


def _insert_plan(db, plan, carry_baseline=None):
    """Save a snapshot header and its full schedule in display order."""
    db.execute(
        """INSERT INTO plan_revisions
           (plan_id, year, revision, state, cap_cents, submitted_at, cap_reason, returned_at, carry_baseline)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (plan.plan_id, plan.year, plan.snapshot_id, plan.state, plan.cap_cents,
         plan.submitted_at, plan.cap_reason, plan.returned_at, carry_baseline),
    )
    # The expense columns follow the field order used by astuple below.
    db.executemany(
        """INSERT INTO plan_lines
           (plan_id, revision, position, source_id, expense_id, year, bucket,
            priority, reason, one_time_cents, recurring_cents, partial_recurring)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        ((plan.plan_id, plan.snapshot_id, i, *astuple(line))
         for i, line in enumerate(plan.lines)),
    )


def _plan_lines(db, plan_id, snapshot_id):
    rows = db.execute(
        """SELECT source_id, expense_id, year, bucket, priority, reason,
                  one_time_cents, recurring_cents, partial_recurring
           FROM plan_lines WHERE plan_id = ? AND revision = ? ORDER BY position""",
        (plan_id, snapshot_id),
    )
    return tuple(Expense(*line[:-1], partial_recurring=bool(line[-1])) for line in rows)


def _load_snapshot(db, row) -> PlanRevision:
    """Attach the exact schedule to one row from the snapshots query."""
    plan_id, year, snapshot_id, state, cap, submitted_at, reason, returned_at, revision = row
    return PlanRevision(plan_id, year, revision, state, _plan_lines(db, plan_id, snapshot_id),
                        cap, submitted_at, reason, returned_at, snapshot_id)


def _get_plan(db, plan_id: str, snapshot_id: int | None = None) -> PlanRevision | None:
    """Read within the caller's transaction so Finance can check and save atomically."""
    row = db.execute(
        _PLAN_SNAPSHOTS + """
        SELECT * FROM snapshots WHERE plan_id = ? AND (? IS NULL OR snapshot_id = ?)
        ORDER BY snapshot_id DESC LIMIT 1""",
        (plan_id, snapshot_id, snapshot_id),
    ).fetchone()
    return _load_snapshot(db, row) if row else None


def _prior_plan(db, year):
    """Pick a source at creation. A later insertion of an intervening year cannot redirect it."""
    return db.execute(
        """SELECT plan_id, year, revision FROM plan_revisions WHERE year < ?
           ORDER BY year DESC, revision DESC LIMIT 1""", (year,)
    ).fetchone()


def _carry_forward(db, year, source):
    """Use the same future purchases and live billing rules at creation and review."""
    schedules = {}
    for line in _plan_lines(db, source[0], source[2]):
        schedules.setdefault(line.expense_id, {})[line.year] = line

    lines = []
    for expense_id, schedule in schedules.items():
        # A reserve and a future purchase can share an expense ID. Use the
        # closest applicable line as a template when projecting another bill.
        previous_year = max((y for y in schedule if y <= year), default=min(schedule))
        prior = schedule[previous_year]
        item = _get_item(db, prior.source_id)
        if item.lifecycle_status in ("Retired", "On hold", "Declined"):
            continue
        remaining = {y: line for y, line in schedule.items() if y >= year}
        if expense_id == f"SUB:{item.item_id}":
            terms = _subscription(db, item.item_id, item.revision)
            if terms:
                if not terms.bills(year):
                    continue
                recurring, partial = terms.scheduled_cost(year)
                remaining[year] = replace(prior, year=year, one_time_cents=0,
                                          recurring_cents=recurring, partial_recurring=partial)
        elif expense_id == f"REQ:{item.item_id}":
            order = _request(db, item.item_id, item.revision)
            if order and item.lifecycle_status == "Acquired":
                # The actual order supersedes any tentative deferral.
                remaining.clear()
                due = order.charges(year, item.purchase_date)
                if due:
                    remaining[year] = replace(prior, year=year, one_time_cents=due[0],
                                              recurring_cents=due[1])
            elif order:
                # Keep a deferred purchase even when its original target was earlier.
                recurring = order.recurring_cents(year)
                if year in remaining:
                    remaining[year] = replace(remaining[year], recurring_cents=recurring)
                elif recurring != 0:
                    remaining[year] = replace(prior, year=year, one_time_cents=0,
                                              recurring_cents=recurring)
        lines.extend(remaining.values())
    return tuple(lines)


def _baseline(source_id, lines):
    # Billing can change independently of the source plan's snapshot number.
    # Keep the actual accepted schedule so a changed rate is detectable too.
    return json.dumps({"source": source_id, "lines": [asdict(line) for line in lines]})


def _carry_review(db, plan):
    """Read the most recent accepted baseline, even after unrelated IT or Finance saves."""
    row = db.execute(
        """SELECT carry_baseline FROM plan_revisions
           WHERE plan_id = ? AND revision <= ? AND carry_baseline IS NOT NULL
           ORDER BY revision DESC LIMIT 1""", (plan.plan_id, plan.snapshot_id)
    ).fetchone()
    if row:
        saved = json.loads(row[0])
        source = db.execute(
            """SELECT plan_id, year, revision FROM plan_revisions
               WHERE plan_id = ? AND year < ? ORDER BY revision DESC LIMIT 1""",
            (saved["source"], plan.year),
        ).fetchone()
        baseline = tuple(Expense(**line) for line in saved["lines"])
    else:
        # Older builds only populated opening drafts through carry-forward.
        # An empty initial draft could be intentional, so leave it independent.
        first = _get_plan(db, plan.plan_id, 1)
        if not first or first.state != "draft" or not first.lines:
            return None
        source = _prior_plan(db, plan.year)
        baseline = first.lines
    if not source:
        return None
    incoming = _carry_forward(db, plan.year, source)
    # A register addition uses EQ:<device> even when an earlier plan calls
    # the same replacement L1 or R1. Keep the destination ID so the review
    # compares the two schedules instead of offering a second purchase.
    replacements = {line.source_id: line.expense_id for line in (*baseline, *plan.lines)
                    if line.has_purchase}
    aliases = {}
    for line in incoming:
        local_id = replacements.get(line.source_id)
        if (local_id and line.has_purchase
                and f"EQ:{line.source_id}" in (line.expense_id, local_id)):
            aliases[line.expense_id] = local_id
    if aliases:
        incoming = tuple(replace(line, expense_id=aliases[line.expense_id])
                         if line.expense_id in aliases else line for line in incoming)
    source_id, source_year, snapshot_id = source
    return CarryForward(source_id, source_year, snapshot_id, baseline, incoming)


def _seed_demo(db):
    """Keep all linked demo history in the fresh schema's transaction."""
    for item in demo.ITEMS:
        _write_item(db, item, adding=True, added_at=demo.INITIAL_AT)
    proposal = _update_item(db, demo.LICENSE, "Renewal proposed", changed_at=demo.PROPOSED_AT)
    _insert_subscription(db, demo.TERMS, proposal.revision)
    _update_item(db, demo.DEFERRED, "Edited", changed_at=demo.DEFERRED_AT)
    for review in demo.REVIEWS:
        _insert_review(db, review)
    _insert_plan(db, demo.PLAN)


class Storage:
    """Provide short-lived connections to one persistent AssetLogic database.

    Pass the revision displayed to the user when saving an edit. A restore
    also changes the database generation, invalidating earlier write handles
    even when the restored records happen to have the same revision numbers.
    """

    def __init__(self, path: str | Path | None = None, *, seed_demo: bool = True):
        """Open or initialize the database and upgrade recognized older schemas.

        An explicit path takes precedence over ASSETLOGIC_DB_PATH and the
        project default. Set seed_demo=False for an empty new database.
        Existing installations keep their records regardless of this flag.
        """
        self.path = Path(path or os.getenv("ASSETLOGIC_DB_PATH") or DEFAULT_DB).resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Serialize the fresh-database check with schema creation and seeding.
        with self._transaction(write=True) as db:
            self.generation = db.execute("PRAGMA user_version").fetchone()[0]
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
                if "carry_baseline" not in columns:
                    db.execute("ALTER TABLE plan_revisions ADD COLUMN carry_baseline TEXT")
                if "partial_recurring" not in {r[1] for r in db.execute("PRAGMA table_info(plan_lines)")}:
                    # Older snapshots used NULL for an unknown year. Never reprice history.
                    db.execute("ALTER TABLE plan_lines ADD COLUMN partial_recurring "
                               "INTEGER NOT NULL DEFAULT 0 CHECK (partial_recurring IN (0, 1))")
                if "item_history" not in tables:
                    _initialize_equipment(db)
                else:
                    # Existing devices and historical snapshots keep their category
                    # policy until IT explicitly saves a device-specific lifespan.
                    item_columns = {r[1] for r in db.execute("PRAGMA table_info(items)")}
                    for name in ("record_type", "lifespan_years"):
                        if name not in item_columns:
                            db.execute(f"ALTER TABLE items ADD COLUMN {name} {_EQUIPMENT_COLUMNS[name]}")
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
                _seed_demo(db)

    @contextmanager
    def _transaction(self, *, write=False):
        """Yield a connection, commit on success and roll back on an exception."""
        with closing(sqlite3.connect(self.path, isolation_level=None)) as db:
            db.execute("PRAGMA foreign_keys = ON")
            with db:
                # Take the writer lock before checking versions so another
                # session cannot change the records between check and save.
                db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                # Construction reads the initial generation under this same lock.
                if write and hasattr(self, "generation"):
                    if db.execute("PRAGMA user_version").fetchone()[0] != self.generation:
                        raise StaleRevisionError("Database restored. Refresh before saving.")
                yield db

    def create_backup(self) -> bytes:
        """Return the complete saved dataset as a validated SQLite file in memory."""
        with self._transaction() as db:
            return backup.snapshot(db)

    def preview_backup(self, content: bytes, *, current: bytes | None = None) -> backup.BackupPreview:
        """Validate an upload and bind its preview to the current database snapshot.

        The screen may reuse the backup bytes it already prepared for download.
        Restore always checks a fresh snapshot before replacing any records.
        """
        with backup.open_backup(content) as (source, fields), self._transaction() as db:
            return backup.describe(source, fields, db, content, current or backup.snapshot(db))

    def restore_backup(self, content: bytes, preview: backup.BackupPreview) -> Path:
        """Replace all records in one transaction and return the recovery file path.

        Raise StaleRevisionError if the upload or destination changed since
        preview. The recovery file must be written and verified before deletion.
        """
        with backup.open_backup(content) as (source, fields), self._transaction(write=True) as db:
            # The write lock excludes edits. SQLite backup needs a separate reader
            # because backing up a connection with a pending write would block.
            current = self.create_backup()
            if backup.describe(source, fields, db, content, current) != preview:
                raise StaleRevisionError("Database or backup changed. Review the new preview.")
            recovery = backup.save_recovery(self.path, current)
            backup.replace_records(db, source)
            # Invalidate open forms even if restored IDs and revision numbers match.
            generation = (self.generation + 1) % (2**31)
            db.execute(f"PRAGMA user_version = {generation}")
        self.generation = generation
        return recovery

    def list_items(self, *, retired: bool = False, record_type: str = "equipment") -> tuple[Item, ...]:
        """List one record type by ID. Set retired=True for retired records only."""
        with self._transaction() as db:
            rows = db.execute(
                _ITEM_SELECT + " WHERE record_type = ? AND (lifecycle_status = 'Retired') = ? ORDER BY item_id",
                (record_type, retired),
            )
            return tuple(Item(*row) for row in rows)

    def get_item(self, item_id: str) -> Item | None:
        """Return the current record, including a retired one, or None for an unknown ID."""
        with self._transaction() as db:
            return _get_item(db, item_id)

    def add_item(self, item: Item) -> Item:
        """Insert a new item, rejecting IDs already used by any register or retired item."""
        with self._transaction(write=True) as db:
            return _write_item(db, item, adding=True)

    def equipment_csv(self, content: bytes, *, confirm: bool = False) -> EquipmentBatch:
        """Preview an equipment upload or add the complete valid batch on confirmation.

        Each call parses the supplied bytes. Confirmation rechecks reserved
        IDs under the write lock in case a record was added after preview.
        A batch with validation errors leaves the database unchanged.
        """
        batch = parse_equipment_csv(content)
        with self._transaction(write=confirm) as db:
            batch.check_existing({row[0] for row in db.execute("SELECT item_id FROM items")})
            if confirm and not batch.errors:
                for item in batch.items:
                    _write_item(db, item, adding=True)
        return batch

    def save_item(self, item: Item) -> Item:
        """Insert a new item or save edits against its current revision and return it."""
        with self._transaction(write=True) as db:
            return _write_item(db, item)

    def retire_item(self, item_id: str, revision: int) -> Item:
        """Retire the displayed equipment revision, preserving its ID and history."""
        with self._transaction(write=True) as db:
            item = _get_item(db, item_id)
            if (item is None or item.record_type != "equipment" or item.revision != revision
                    or item.lifecycle_status == "Retired"):
                raise StaleRevisionError("This device changed. Refresh before retiring it.")
            return _update_item(db, replace(item, lifecycle_status="Retired"), "Retired")

    def item_history(self, item_id: str) -> tuple[ItemChange, ...]:
        """Return saved item snapshots in revision order, including retirement."""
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
        """Append an IT review and apply any request decision in the same transaction.

        Supply expected_count to detect a competing review. A request decision
        also requires the displayed item revision and cannot predate its latest
        review. Ordinary backdated reviews remain available in history.
        """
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

    def equipment_for_planning(self):
        """Return (device, latest review, acquisition year) for each device.

        The last two values may be None. Include retired devices so IT can
        remove replacements already present in a saved plan.
        """
        with self._transaction() as db:
            reviews = _latest_reviews(db)
            issued = {result: int(day[:4]) for result, day in db.execute(
                """SELECT result_id, purchase_date FROM acquisition_links
                   JOIN items ON item_id = request_id"""
            )}
            return tuple((Item(*row), reviews.get(row[0]), issued.get(row[0]))
                         for row in db.execute(_ITEM_SELECT + " WHERE record_type = 'equipment' ORDER BY item_id"))

    def queue_records(self):
        """Read (item, latest review, terms) together for the priority queue.

        Reviews and terms may be absent. The dashboard applies the remaining
        eligibility rules for request status and effective cancellations.
        """
        with self._transaction() as db:
            latest = _latest_reviews(db)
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
        """Return order details as of an item revision, or the latest by default."""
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
        """Return the originating request ID, or None for an independently added item."""
        with self._transaction() as db:
            row = db.execute("SELECT request_id FROM acquisition_links WHERE result_id = ?",
                             (result_id,)).fetchone()
            return row[0] if row else None

    def acquire_request(self, request_id: str, expected_revision: int, acquired_on: str) -> tuple[Item, ...]:
        """Record receipt of an approved order and return its linked items.

        Issue one device per equipment unit and one subscription for any
        order-wide service. A software or service order issues one subscription.
        The status change and all links commit together. A repeat raises
        StaleRevisionError so callers can reopen the original issued records.
        """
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
                # A manually entered ID may already match the generated one.
                # Keep the link authoritative even when a suffix is needed.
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
        """Return the order's billing schedule or the named-seat terms, if available.

        The revision limit applies only to named-seat terms. A linked service
        always uses the originating order's acquisition date and charges.
        """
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
            if previous:
                if previous.confirmed:
                    if terms.confirmed:
                        raise ValueError("These renewal terms have already been confirmed.")
                    terms.validate_successor(previous)
                elif previous.history:
                    terms.validate_successor(previous.history[-1])
            if terms.confirmed and (item != current or previous != replace(terms, confirmed=False)):
                raise ValueError("Save the proposed terms before confirming them.")
            if previous == terms and current == item:
                return current
            action = "Terms confirmed" if terms.confirmed else "Renewal proposed"
            updated = _update_item(db, item, action)
            _insert_subscription(db, terms, updated.revision)
            return updated

    def plan_years(self, *, include_drafts=True) -> dict[int, str]:
        """Map years to plan IDs, newest first. Finance excludes draft-only years."""
        with self._transaction() as db:
            return dict(db.execute(
                """SELECT DISTINCT year, plan_id FROM plan_revisions
                   WHERE ? OR state != 'draft' ORDER BY year DESC""", (include_drafts,)
            ))

    def awaiting_cap(self) -> tuple[int, ...]:
        """List years whose latest submission is still waiting for Finance."""
        with self._transaction() as db:
            return tuple(year for year, in db.execute(
                """SELECT year FROM plan_revisions p
                   WHERE state = 'submitted' AND NOT EXISTS (
                       SELECT 1 FROM plan_revisions newer
                       WHERE newer.plan_id = p.plan_id AND newer.revision > p.revision
                   ) ORDER BY year DESC"""
            ))

    def finance_overview(self) -> tuple[PlanRevision, ...]:
        """Read pending requests, current schedules and prior cap decisions together.

        Superseded submissions stay in revision history. Only the latest request
        for a year needs a decision, even when earlier submissions have no cap.
        """
        with self._transaction() as db:
            rows = db.execute(
                _PLAN_SNAPSHOTS + """
                   SELECT * FROM snapshots p
                   WHERE state = 'returned' OR (
                       state IN ('submitted', 'revised') AND NOT EXISTS (
                           SELECT 1 FROM plan_revisions newer
                           WHERE newer.plan_id = p.plan_id AND newer.revision > p.snapshot_id
                       )
                   )
                   ORDER BY (state = 'submitted') DESC, year DESC, snapshot_id DESC"""
            )
            return tuple(_load_snapshot(db, row) for row in rows)

    def create_plan(self, year: int, *, carry_forward: bool = True) -> PlanRevision:
        """Start an uncapped IT draft with carried costs or an empty schedule.

        Raise StaleRevisionError if the year already has a plan, including
        one another session created while the form was open.
        """
        if type(year) is not int or not 1000 <= year <= 9999:
            raise ValueError("Enter a four-digit plan year.")
        plan_id = f"PLAN-{year}"
        with self._transaction(write=True) as db:
            if db.execute("SELECT 1 FROM plan_revisions WHERE year = ? OR plan_id = ?",
                          (year, plan_id)).fetchone():
                raise StaleRevisionError(f"A plan for {year} already exists. Open it in Plan year.")
            source = _prior_plan(db, year) if carry_forward else None
            lines = _carry_forward(db, year, source) if source else ()
            draft = PlanRevision(plan_id, year, 0, "draft", lines)
            _insert_plan(db, draft, _baseline(source[0], lines) if source else None)
            return draft

    def carry_review(self, plan: PlanRevision) -> CarryForward | None:
        """Preview upstream differences without writing either plan."""
        with self._transaction() as db:
            return _carry_review(db, plan)

    def get_plan(self, plan_id: str, snapshot_id: int | None = None) -> PlanRevision | None:
        """Read a specific saved snapshot or the latest, including all years."""
        with self._transaction() as db:
            return _get_plan(db, plan_id, snapshot_id)

    def plan_history(self, plan_id: str, *, include_drafts=True) -> tuple[tuple[int, str, int], ...]:
        """Return (snapshot ID, state, Finance revision) newest first, optionally hiding drafts."""
        with self._transaction() as db:
            return tuple(db.execute(
                _PLAN_SNAPSHOTS + """
                   SELECT snapshot_id, state, finance_revision FROM snapshots
                   WHERE plan_id = ? AND (? OR state != 'draft') ORDER BY snapshot_id DESC""",
                (plan_id, include_drafts),
            ))

    def save_revision(self, preview: PlanRevision, *, carry: CarryForward | None = None,
                      expected_sources: dict[str, tuple[int, str]] | None = None,
                      expected_equipment: dict[str, tuple[int, str]] | None = None) -> PlanRevision:
        """Append a draft, a corrected submission or an update under the returned cap.

        The preview must keep the latest snapshot's metadata. When provided,
        expected_sources maps each register ID to its displayed item revision
        and latest review ID. Older equipment-only callers can still supply
        expected_equipment.
        """
        draft = preview.state == "draft"
        if not preview.allows_changes:
            raise ValueError("This plan cannot be edited. Refresh and check its status.")
        parent = self.get_plan(preview.plan_id)
        if parent is None or replace(parent, lines=preview.lines) != preview:
            raise StaleRevisionError("Refresh the plan before saving.")
        if parent.lines == preview.lines:
            raise ValueError("Change at least one selection before saving.")
        snapshot = replace(
            preview, snapshot_id=preview.snapshot_id + 1,
            state=preview.state if draft or preview.state == "submitted" else "revised",
            submitted_at=None if draft else datetime.now(UTC).isoformat(timespec="seconds"),
        )
        # Check again under the write lock in case Finance has just answered.
        self.save_plan(snapshot, expected_sources=expected_sources, expected_equipment=expected_equipment,
                       expected_state=parent.state, carry=carry)
        return snapshot

    def submit_plan(self, displayed: PlanRevision) -> PlanRevision:
        """Append the displayed plan as a dated submission awaiting a new Finance cap."""
        if displayed.state not in ("draft", "returned", "revised"):
            raise StaleRevisionError("This plan is already awaiting Finance review.")
        snapshot = replace(
            displayed, snapshot_id=displayed.snapshot_id + 1, state="submitted",
            cap_cents=None, cap_reason=None, returned_at=None,
            submitted_at=datetime.now(UTC).isoformat(timespec="seconds"),
        )
        self.save_plan(snapshot, expected_state=displayed.state)
        return snapshot

    def save_plan(self, plan: PlanRevision, *, carry: CarryForward | None = None,
                  expected_sources: dict[str, tuple[int, str]] | None = None,
                  expected_equipment: dict[str, tuple[int, str]] | None = None,
                  expected_state: str | None = None) -> None:
        """Append the next snapshot. IT cannot assign a new Finance revision."""
        with self._transaction(write=True) as db:
            row = db.execute(
                _PLAN_SNAPSHOTS + """
                SELECT snapshot_id, state, finance_revision FROM snapshots
                WHERE plan_id = ? ORDER BY snapshot_id DESC LIMIT 1""",
                (plan.plan_id,),
            ).fetchone()
            latest = row[0] if row else 0
            if plan.snapshot_id != latest + 1:
                raise StaleRevisionError("Reload the latest plan before saving.")
            # A cap changes the state in place. Check after taking the write
            # lock so a late IT correction cannot supersede a Finance response.
            if expected_state is not None and (not row or row[1] != expected_state):
                raise StaleRevisionError("The plan status changed. Check the Finance response.")
            # The starter fixture may begin with one historical return.
            if row and plan.state == "returned":
                raise ValueError("Only Finance can return a cap on an existing plan.")
            expected_revision = row[2] if row else int(plan.state == "returned")
            if plan.revision != expected_revision:
                raise StaleRevisionError("The Finance revision changed. Refresh the plan.")
            if db.execute(
                """SELECT 1 FROM plan_revisions WHERE (plan_id = ? AND year <> ?)
                   OR (year = ? AND plan_id <> ?)""",
                (plan.plan_id, plan.year, plan.year, plan.plan_id),
            ).fetchone():
                raise StaleRevisionError("Each plan year has its own plan ID. Reload the plan.")
            # Adding an IT review alone need not advance the item's revision.
            # Check both identifiers after obtaining the write lock.
            versions = {**(expected_equipment or {}), **(expected_sources or {})}
            if versions:
                reviews = _latest_reviews(db)
                for item_id, (revision, review_id) in versions.items():
                    item = _get_item(db, item_id)
                    review = reviews.get(item_id)
                    if (not item or item.lifecycle_status == "Retired" or item.revision != revision
                            or not review or review.review_id != review_id):
                        raise StaleRevisionError(f"{item_id} or its IT review changed. Reload the register.")
            # A request may have been held or declined in another IT session.
            excluded = {row[0] for row in db.execute(
                """SELECT item_id FROM items WHERE record_type = 'request'
                   AND lifecycle_status IN ('On hold', 'Declined')"""
            )}
            if any(line.source_id in excluded for line in plan.lines):
                raise StaleRevisionError("Revise selections to remove held or declined requests.")
            # The request already pays for issued devices and their service.
            # A later replacement can still be planned against a device ID.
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
            baseline = None
            if carry and carry.selected:
                # Check both the source snapshot and recalculated bills under
                # the same lock as the destination save. Never accept unseen changes.
                current = _get_plan(db, plan.plan_id)
                if not current or _carry_review(db, current) != replace(carry, selected=frozenset()):
                    raise StaleRevisionError("Carried costs changed. Review the source year again.")
                baseline = _baseline(carry.source_id, carry.apply(carry.baseline))
            _insert_plan(db, plan, baseline)

    def return_cap(self, displayed: PlanRevision, cap_cents: int, reason: str | None = None) -> int:
        """Check the exact submission, return one cap and report the new Finance revision.

        Recheck under the SQLite write lock. Comparing the whole snapshot
        catches new submissions, changed details and prior decisions even
        when the displayed totals or Finance revision are unchanged.
        """
        if type(cap_cents) is not int or not 0 <= cap_cents <= 2**63 - 1:
            raise ValueError("A cap must fit in a nonnegative SQLite integer in cents.")
        reason = (reason or "").strip() or None
        with self._transaction(write=True) as db:
            current = _get_plan(db, displayed.plan_id)
            if current != displayed or displayed.state != "submitted" or displayed.cap_cents is not None:
                raise StaleRevisionError("Review the latest submission before returning a cap.")
            result = db.execute(
                """UPDATE plan_revisions
                   SET state = 'returned', cap_cents = ?, cap_reason = ?, returned_at = ?
                   WHERE plan_id = ? AND revision = ? AND state = 'submitted'
                   AND cap_cents IS NULL""",
                (cap_cents, reason, datetime.now(UTC).isoformat(timespec="seconds"),
                 displayed.plan_id, displayed.snapshot_id),
            )
            if result.rowcount != 1:
                raise StaleRevisionError("Reload the latest submission before returning a cap.")
            return displayed.revision + 1
