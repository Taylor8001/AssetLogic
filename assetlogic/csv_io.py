"""CSV import and export so AssetLogic works alongside existing spreadsheets."""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from datetime import date

from .db import Database, DuplicateAssetError
from .lifecycle import AssetAnalysis, Finding
from .validation import clean_asset

MAX_IMPORT_BYTES = 5 * 1024 * 1024
REQUIRED_COLUMNS = ["asset_tag", "category", "purchase_date", "purchase_cost"]

# Spreadsheet headings people commonly use -> AssetLogic field names
HEADER_ALIASES = {
    "asset_tag": ["asset_tag", "tag", "asset_id", "asset_number", "asset_no", "asset"],
    "name": ["name", "description", "asset_name", "model", "device", "device_name"],
    "category": ["category", "type", "asset_type", "device_type"],
    "department": ["department", "dept", "location", "team"],
    "status": ["status", "state"],
    "purchase_date": ["purchase_date", "purchased", "date_purchased", "acquired", "acquisition_date", "in_service_date"],
    "purchase_cost": ["purchase_cost", "cost", "price", "purchase_price", "acquisition_cost", "amount"],
    "warranty_end": ["warranty_end", "warranty_expiration", "warranty_expires", "warranty_end_date", "warranty"],
    "support_end": ["support_end", "end_of_support", "eos", "eos_date", "support_end_date", "support_expires"],
    "assigned_to": ["assigned_to", "user", "owner", "employee", "assignee"],
    "notes": ["notes", "comments", "comment"],
}


@dataclass
class ImportResult:
    added: int = 0
    updated: int = 0
    skipped: int = 0
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def rows_processed(self) -> int:
        return self.added + self.updated + self.skipped + len(self.errors)


def _normalize(header: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", (header or "").strip().lower()).strip("_")


def map_headers(headers: list[str]) -> dict[str, str]:
    """Map original CSV headers to AssetLogic fields. Returns {original_header: field}."""
    mapping: dict[str, str] = {}
    used: set[str] = set()
    for original in headers:
        norm = _normalize(original)
        for target, aliases in HEADER_ALIASES.items():
            if target not in used and norm in aliases:
                mapping[original] = target
                used.add(target)
                break
    return mapping


def decode_upload(data: bytes) -> str:
    """Decode uploaded bytes; Excel CSVs are often UTF-8 with BOM or Windows-1252."""
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("The file's text encoding could not be read. Save it as 'CSV UTF-8' and try again.")


def import_csv(db: Database, text: str, on_duplicate: str = "skip", today: date | None = None) -> ImportResult:
    """Import asset rows. Valid rows are saved; invalid rows are reported with row numbers.

    on_duplicate: "skip" leaves existing assets untouched, "update" overwrites them.
    """
    if on_duplicate not in ("skip", "update"):
        raise ValueError("on_duplicate must be 'skip' or 'update'")
    result = ImportResult()
    if not text or not text.strip():
        raise ValueError("The file is empty.")

    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    if not reader.fieldnames:
        raise ValueError("No header row was found.")

    mapping = map_headers(reader.fieldnames)
    missing = [c for c in REQUIRED_COLUMNS if c not in mapping.values()]
    if missing:
        raise ValueError("Missing required column(s): " + ", ".join(missing)
                         + ". Found: " + ", ".join(h for h in reader.fieldnames if h))
    ignored = [h for h in reader.fieldnames if h and h not in mapping]
    if ignored:
        result.warnings.append("Ignored column(s): " + ", ".join(ignored))

    categories = list(db.get_lifespans().keys())
    seen_tags: set[str] = set()
    for row_number, row in enumerate(reader, start=2):  # row 1 is the header
        raw = {field_name: row.get(original) for original, field_name in mapping.items()}
        if not any((v or "").strip() for v in raw.values() if isinstance(v, str)):
            continue  # blank line
        rec, errors, warnings = clean_asset(raw, categories, today)
        if errors:
            result.errors.append(f"Row {row_number} ({rec.get('asset_tag') or 'no tag'}): " + " ".join(errors))
            continue
        tag = rec["asset_tag"]
        if tag in seen_tags:
            result.errors.append(f"Row {row_number} ({tag}): duplicate tag within this file.")
            continue
        seen_tags.add(tag)
        for w in warnings:
            result.warnings.append(f"Row {row_number} ({tag}): {w}")

        existing = db.get_asset_by_tag(tag)
        if existing:
            if on_duplicate == "update":
                db.update_asset(existing["id"], rec)
                result.updated += 1
            else:
                result.skipped += 1
            continue
        try:
            db.add_asset(rec)
            result.added += 1
        except DuplicateAssetError as exc:
            result.errors.append(f"Row {row_number}: {exc}")
    return result


# ---------------------------------------------------------------- exports

def _write(header: list[str], rows: list[list]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return buf.getvalue()


def export_inventory(analyses: list[AssetAnalysis]) -> str:
    """Original fields plus computed lifecycle columns. Re-importable."""
    header = ["asset_tag", "name", "category", "department", "status", "purchase_date", "purchase_cost",
              "warranty_end", "support_end", "assigned_to", "notes",
              "age_years", "lifespan_years", "replacement_date", "warranty_status", "support_status", "priority"]
    rows = []
    for a in analyses:
        s = a.asset
        rows.append([s["asset_tag"], s.get("name") or "", s["category"], s.get("department") or "",
                     s["status"], s["purchase_date"], f"{float(s['purchase_cost']):.2f}",
                     s.get("warranty_end") or "", s.get("support_end") or "", s.get("assigned_to") or "",
                     s.get("notes") or "", a.age_years, a.lifespan_years, a.replacement_date.isoformat(),
                     a.warranty_state, a.support_state, a.priority])
    return _write(header, rows)


def export_findings(findings: list[Finding]) -> str:
    header = ["priority", "asset_tag", "name", "department", "category", "finding", "date", "detail"]
    rows = [[f.priority, f.asset_tag, f.name, f.department, f.category, f.finding,
             f.due_date.isoformat() if f.due_date else "", f.detail] for f in findings]
    return _write(header, rows)


def export_forecast(fc: dict) -> str:
    header = ["year", "asset_count", "projected_cost", "assets"]
    rows = [[year, v["count"], f"{v['cost']:.2f}", "; ".join(f"{t} (${c:,.2f})" for t, c in v["assets"])]
            for year, v in sorted(fc.items())]
    return _write(header, rows)
