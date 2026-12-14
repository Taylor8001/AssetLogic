"""SQLite persistence for AssetLogic.

One small class wraps every database operation so the web layer never writes SQL.
Dates are stored as ISO text (YYYY-MM-DD); costs as REAL.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime

from .lifecycle import DEFAULT_LIFESPANS, DEFAULT_SETTINGS

SCHEMA = """
CREATE TABLE IF NOT EXISTS assets (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_tag     TEXT NOT NULL UNIQUE COLLATE NOCASE,
    name          TEXT,
    category      TEXT NOT NULL,
    department    TEXT,
    status        TEXT NOT NULL DEFAULT 'Active',
    purchase_date TEXT NOT NULL,
    purchase_cost REAL NOT NULL CHECK (purchase_cost >= 0),
    warranty_end  TEXT,
    support_end   TEXT,
    assigned_to   TEXT,
    notes         TEXT,
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS maintenance (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id    INTEGER NOT NULL REFERENCES assets(id) ON DELETE CASCADE,
    date        TEXT NOT NULL,
    description TEXT NOT NULL,
    cost        REAL NOT NULL DEFAULT 0 CHECK (cost >= 0)
);
CREATE TABLE IF NOT EXISTS policies (
    category       TEXT PRIMARY KEY COLLATE NOCASE,
    lifespan_years INTEGER NOT NULL CHECK (lifespan_years BETWEEN 1 AND 30)
);
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

ASSET_FIELDS = ["asset_tag", "name", "category", "department", "status", "purchase_date",
                "purchase_cost", "warranty_end", "support_end", "assigned_to", "notes"]


class DuplicateAssetError(ValueError):
    """Raised when an asset tag is already in use."""


class Database:
    def __init__(self, path: str):
        self.path = path
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(SCHEMA)
        self._seed_defaults()

    def close(self):
        self.conn.close()

    def _seed_defaults(self):
        with self.conn:
            self.conn.executemany("INSERT OR IGNORE INTO policies VALUES (?, ?)",
                                  DEFAULT_LIFESPANS.items())
            self.conn.executemany("INSERT OR IGNORE INTO settings VALUES (?, ?)",
                                  [(k, str(v)) for k, v in DEFAULT_SETTINGS.items()])

    # ------------------------------------------------------------ assets
    def list_assets(self) -> list[dict]:
        rows = self.conn.execute("SELECT * FROM assets ORDER BY asset_tag").fetchall()
        return [dict(r) for r in rows]

    def get_asset(self, asset_id: int) -> dict | None:
        row = self.conn.execute("SELECT * FROM assets WHERE id = ?", (asset_id,)).fetchone()
        return dict(row) if row else None

    def get_asset_by_tag(self, tag: str) -> dict | None:
        row = self.conn.execute("SELECT * FROM assets WHERE asset_tag = ?", (tag,)).fetchone()
        return dict(row) if row else None

    def add_asset(self, data: dict) -> int:
        now = datetime.now().isoformat(timespec="seconds")
        values = [data.get(f) for f in ASSET_FIELDS] + [now, now]
        try:
            with self.conn:
                cur = self.conn.execute(
                    f"INSERT INTO assets ({', '.join(ASSET_FIELDS)}, created_at, updated_at) "
                    f"VALUES ({', '.join('?' * (len(ASSET_FIELDS) + 2))})", values)
        except sqlite3.IntegrityError as exc:
            if "UNIQUE" in str(exc):
                raise DuplicateAssetError(f"Asset tag '{data.get('asset_tag')}' already exists.") from exc
            raise
        return cur.lastrowid

    def update_asset(self, asset_id: int, data: dict) -> None:
        now = datetime.now().isoformat(timespec="seconds")
        sets = ", ".join(f"{f} = ?" for f in ASSET_FIELDS)
        values = [data.get(f) for f in ASSET_FIELDS] + [now, asset_id]
        try:
            with self.conn:
                self.conn.execute(f"UPDATE assets SET {sets}, updated_at = ? WHERE id = ?", values)
        except sqlite3.IntegrityError as exc:
            if "UNIQUE" in str(exc):
                raise DuplicateAssetError(f"Asset tag '{data.get('asset_tag')}' already exists.") from exc
            raise

    def delete_asset(self, asset_id: int) -> bool:
        with self.conn:
            cur = self.conn.execute("DELETE FROM assets WHERE id = ?", (asset_id,))
        return cur.rowcount > 0

    def delete_all_assets(self) -> int:
        with self.conn:
            cur = self.conn.execute("DELETE FROM assets")
        return cur.rowcount

    def distinct_values(self, column: str) -> list[str]:
        if column not in ("department", "category", "status"):
            raise ValueError("Unsupported column")
        rows = self.conn.execute(
            f"SELECT DISTINCT {column} FROM assets WHERE {column} IS NOT NULL AND {column} != '' "
            f"ORDER BY {column}").fetchall()
        return [r[0] for r in rows]

    # ------------------------------------------------------------ maintenance
    def list_maintenance(self, asset_id: int) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM maintenance WHERE asset_id = ? ORDER BY date DESC, id DESC", (asset_id,))
        return [dict(r) for r in rows]

    def add_maintenance(self, asset_id: int, date_str: str, description: str, cost: float) -> int:
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO maintenance (asset_id, date, description, cost) VALUES (?, ?, ?, ?)",
                (asset_id, date_str, description, cost))
        return cur.lastrowid

    def delete_maintenance(self, record_id: int) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM maintenance WHERE id = ?", (record_id,))

    def maintenance_totals(self) -> dict[int, float]:
        rows = self.conn.execute("SELECT asset_id, SUM(cost) FROM maintenance GROUP BY asset_id")
        return {r[0]: round(r[1], 2) for r in rows}

    # ------------------------------------------------------------ policies & settings
    def get_lifespans(self) -> dict[str, int]:
        rows = self.conn.execute("SELECT category, lifespan_years FROM policies ORDER BY category")
        return {r[0]: r[1] for r in rows}

    def set_lifespan(self, category: str, years: int) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT INTO policies VALUES (?, ?) "
                "ON CONFLICT(category) DO UPDATE SET lifespan_years = excluded.lifespan_years",
                (category, years))

    def delete_policy(self, category: str) -> None:
        if category.lower() == "other":
            raise ValueError("The 'Other' policy is the fallback and cannot be removed.")
        with self.conn:
            self.conn.execute("DELETE FROM policies WHERE category = ?", (category,))

    def get_settings(self) -> dict:
        rows = self.conn.execute("SELECT key, value FROM settings").fetchall()
        raw = {r[0]: r[1] for r in rows}
        out = dict(DEFAULT_SETTINGS)
        for key, default in DEFAULT_SETTINGS.items():
            if key in raw:
                out[key] = type(default)(float(raw[key])) if isinstance(default, int) else float(raw[key])
        return out

    def set_setting(self, key: str, value) -> None:
        if key not in DEFAULT_SETTINGS:
            raise KeyError(key)
        with self.conn:
            self.conn.execute(
                "INSERT INTO settings VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, str(value)))
