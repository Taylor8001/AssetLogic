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
from sample_data.p0 import p0_fixture


DEFAULT_DB = Path(__file__).resolve().parent / "data" / "assetlogic.sqlite3"

_SCHEMA = (
    """CREATE TABLE items (
        item_id TEXT PRIMARY KEY, name TEXT NOT NULL
    ) STRICT""",
    """CREATE TABLE reviews (
        review_id TEXT PRIMARY KEY, item_id TEXT NOT NULL REFERENCES items,
        reviewed_on TEXT NOT NULL, reviewer TEXT NOT NULL,
        priority TEXT NOT NULL, reason TEXT NOT NULL,
        owner TEXT NOT NULL DEFAULT '', next_action TEXT NOT NULL DEFAULT '', deadline TEXT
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
           (review_id, item_id, reviewed_on, reviewer, priority, reason, owner, next_action, deadline)
           VALUES (:review_id, :item_id, :reviewed_on, :reviewer, :priority, :reason,
                   :owner, :next_action, :deadline)""",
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
                return
            for statement in _SCHEMA:
                db.execute(statement)
            _initialize_equipment(db)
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
            if item is None or item.revision != revision or item.lifecycle_status == "Retired":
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

    def add_review(self, review: Review, *, expected_count: int | None = None) -> None:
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
            _insert_review(db, review)

    def list_reviews(self, item_id: str) -> tuple[Review, ...]:
        """Oldest first. For equal review dates, the last appended decision wins."""
        with self._transaction() as db:
            rows = db.execute(
                """SELECT review_id, item_id, reviewed_on, reviewer, priority, reason,
                          owner, next_action, deadline
                   FROM reviews WHERE item_id = ? ORDER BY reviewed_on, rowid""",
                (item_id,),
            )
            return tuple(Review(*row) for row in rows)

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

    def submit_plan(self, displayed: PlanRevision) -> PlanRevision:
        """Submit exactly the displayed version, never a newer one loaded on click."""
        if displayed.state not in ("draft", "returned"):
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
