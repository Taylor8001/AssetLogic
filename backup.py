"""Create and inspect single-file SQLite backups for offline transfers.

Storage coordinates preview, recovery and the final write transaction.
The file contains both roles' records in plain SQLite format. Its format
tag and integrity checks cannot authenticate whoever supplied it.
"""

import hashlib
import json
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

from planning import MAX_LIFESPAN_YEARS, Expense

# The SQLite application ID encodes "ALB" and backup format version 1.
_APPLICATION_ID = 0x414C4201
# Parents precede children for inserts. Deleting in reverse keeps links valid.
_TABLES = ("items", "item_history", "reviews", "subscription_terms", "purchase_requests",
           "acquisition_links", "plan_revisions", "plan_lines")


@dataclass(frozen=True)
class BackupPreview:
    """Pair the incoming record counts with hashes of both files being compared.

    Comparing previews detects a changed upload or a new local edit even
    when the number of records is unchanged.
    """

    incoming_hash: str
    current_hash: str
    items: int
    reviews: int
    revisions: int


def snapshot(db: sqlite3.Connection) -> bytes:
    """Return a validated snapshot including changes committed to the write-ahead log."""
    with TemporaryDirectory() as folder:
        path = Path(folder) / "backup.sqlite3"
        with closing(sqlite3.connect(path)) as target:
            db.backup(target)
            # Make the copy self-contained so only one file needs to travel.
            target.execute("PRAGMA journal_mode = DELETE")
            target.execute(f"PRAGMA application_id = {_APPLICATION_ID}")
            _validate(target)
        return path.read_bytes()


def _columns(db):
    """Check the table set and return sorted column names and types for comparison."""
    tables = {name for name, in db.execute(
        "SELECT name FROM sqlite_schema WHERE type = 'table'"
    )}
    if tables != set(_TABLES) or db.execute(
        "SELECT 1 FROM sqlite_schema WHERE type != 'table' AND sql IS NOT NULL"
    ).fetchone():
        raise ValueError("Unexpected database objects. Choose a compatible AssetLogic backup.")
    return {name: sorted((row[1], row[2]) for row in db.execute(f"PRAGMA table_xinfo({name})"))
            for name in _TABLES}


def _validate(db):
    """Check the file tag, SQLite integrity and record links before returning its fields."""
    db.execute("PRAGMA trusted_schema = OFF")
    if db.execute("PRAGMA application_id").fetchone()[0] != _APPLICATION_ID:
        raise ValueError("This file is not a supported AssetLogic backup.")
    fields = _columns(db)
    if (db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
            or db.execute("PRAGMA foreign_key_check").fetchone()):
        raise ValueError("The backup is damaged or contains broken links.")
    return fields


@contextmanager
def open_backup(content):
    """Yield a read-only connection and validated fields for the uploaded bytes.

    Opening the temporary file directly avoids the migrations and sample data
    that Storage can apply when it opens a working database.
    """
    if not content.startswith(b"SQLite format 3\0"):
        raise ValueError("Choose an AssetLogic .sqlite3 backup.")
    with TemporaryDirectory() as folder:
        path = Path(folder) / "upload.sqlite3"
        path.write_bytes(content)
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as source:
            yield source, _validate(source)


def _restore_columns(db, fields):
    """Allow older backups to omit fields added with safe defaults.

    The destination supplies NULL for optional fields and zero for partial billing.
    All other names and types must still match.
    """
    expected = _columns(db)
    for table, column in (("items", ("lifespan_years", "INTEGER")),
                          ("plan_revisions", ("carry_baseline", "TEXT")),
                          ("plan_lines", ("partial_recurring", "INTEGER"))):
        if column not in fields[table] and column in expected[table]:
            expected[table].remove(column)
    if fields != expected:
        raise ValueError("Incompatible backup. Use the same AssetLogic version.")
    return expected


def _check_carry_baselines(source):
    """Validate the embedded schedules that SQLite foreign keys cannot check."""
    years = dict(source.execute("SELECT DISTINCT plan_id, year FROM plan_revisions"))
    for year, raw in source.execute(
        "SELECT year, carry_baseline FROM plan_revisions WHERE carry_baseline IS NOT NULL"
    ):
        try:
            saved = json.loads(raw)
            if years[saved["source"]] >= year or not isinstance(saved["lines"], list):
                raise ValueError
            seen = set()
            for fields in saved["lines"]:
                line = Expense(**fields)
                key = (line.expense_id, line.year)
                if (not isinstance(line.expense_id, str) or type(line.year) is not int
                        or line.year < year or key in seen):
                    raise ValueError
                seen.add(key)
        except (ValueError, KeyError, TypeError, RecursionError) as error:
            raise ValueError("The backup contains an invalid carry-forward schedule.") from error


def describe(source, fields, db, content, current):
    """Build a preview from an open backup and the destination's snapshot bytes.

    Compare the uploaded fields with the live schema before counting records.
    The counts describe the upload, including retired items and draft revisions.
    """
    _restore_columns(db, fields)
    if ("carry_baseline", "TEXT") in fields["plan_revisions"]:
        _check_carry_baselines(source)
    if ("lifespan_years", "INTEGER") in fields["items"] and source.execute(
        """SELECT 1 FROM items WHERE lifespan_years IS NOT NULL AND
           (record_type != 'equipment' OR typeof(lifespan_years) != 'integer'
            OR lifespan_years NOT BETWEEN 1 AND ?) LIMIT 1""", (MAX_LIFESPAN_YEARS,)
    ).fetchone():
        raise ValueError("The backup contains an invalid equipment lifespan.")
    counts = source.execute(
        """SELECT (SELECT count(*) FROM items), (SELECT count(*) FROM reviews),
                  (SELECT count(*) FROM plan_revisions)"""
    ).fetchone()
    return BackupPreview(hashlib.sha256(content).hexdigest(),
                         hashlib.sha256(current).hexdigest(), *counts)


def save_recovery(path: Path, content: bytes) -> Path:
    """Write the pre-restore snapshot beside the database and return its verified path."""
    folder = path.parent / "backups"
    folder.mkdir(exist_ok=True)
    prefix = datetime.now().strftime("AssetLogic-before-restore-%Y%m%d-%H%M%S-")
    with NamedTemporaryFile(dir=folder, prefix=prefix, suffix=".sqlite3", delete=False) as file:
        file.write(content)
    saved = Path(file.name)
    if saved.read_bytes() != content:
        raise OSError("Could not verify the recovery file.")
    return saved


def replace_records(db, source):
    """Replace destination rows using the caller's open write transaction.

    The destination supplies the table and column names. Only row values
    come from the validated upload. The caller rolls back on any failure.
    """
    destination = _restore_columns(db, _columns(source))
    for table in reversed(_TABLES):
        db.execute(f"DELETE FROM {table}")
    for table, fields in destination.items():
        # rowid breaks ties between reviews saved on the same day.
        columns = ", ".join(["rowid", *(name for name, _ in fields)])
        rows = source.execute(f"SELECT {columns} FROM {table}")
        params = ", ".join("?" for _ in rows.description)
        db.executemany(f"INSERT INTO {table} ({columns}) VALUES ({params})", rows)
