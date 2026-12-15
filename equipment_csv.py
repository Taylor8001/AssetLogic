"""One CSV contract for the equipment register, preview and download."""

import csv
from collections.abc import Iterable
from dataclasses import dataclass, field
from io import StringIO

from money import parse_dollars
from planning import LIFESPAN_ERROR, Item, validate_date, validate_lifespan


HEADERS = (
    "item_id", "name", "category", "vendor", "location", "department",
    "responsible_person", "purchase_date", "purchase_price_usd", "replacement_cost_usd",
    "condition", "lifecycle_status", "warranty_end", "support_end", "planned_replacement_date",
    "lifespan_years",
)
DATE_FIELDS = ("purchase_date", "warranty_end", "support_end", "planned_replacement_date")
PRICE_FIELDS = {"purchase_price_usd": "purchase_price_cents",
                "replacement_cost_usd": "replacement_cost_cents"}


@dataclass
class EquipmentBatch:
    """Collect the upload preview, validation errors and converted device records.

    Rows with the right column count remain visible even when a field fails.
    The items list can contain valid devices from a rejected batch. Storage
    inserts them only when the entire batch passes, including the ID check.
    """

    rows: list[dict] = field(default_factory=list)
    errors: list[dict] = field(default_factory=list)
    items: list[Item] = field(default_factory=list)

    def error(self, row: int, column: str, message: str):
        """Append a problem using the file's line number and template field name."""
        self.errors.append({"Row": row, "Field": column, "Problem": message})

    def check_existing(self, existing_ids: set[str]):
        """Flag collisions with IDs reserved across all registers and retired devices."""
        for row in self.rows:
            if row["item_id"] in existing_ids:
                self.error(row["Row"], "item_id", f"{row['item_id']} already exists. Edit the existing record.")


def _validate_row(batch, row_number, row, seen):
    """Collect field errors and build an Item only if this row adds no errors."""
    before = len(batch.errors)
    for key in ("item_id", "name", "lifecycle_status"):
        if not row[key]:
            batch.error(row_number, key, "Required value is missing.")
    item_id = row["item_id"]
    if item_id:
        if item_id in seen:
            batch.error(row_number, "item_id", f"{item_id} repeats row {seen[item_id]}.")
        else:
            seen[item_id] = row_number
    if row["lifecycle_status"].casefold() == "retired":
        batch.error(row_number, "lifecycle_status", "Import active equipment only.")

    values = row.copy()
    years = row.get("lifespan_years", "")
    try:
        if years and not years.isdecimal():
            raise ValueError
        values["lifespan_years"] = int(years) if years else None
        validate_lifespan(values["lifespan_years"])
    except ValueError:
        batch.error(row_number, "lifespan_years", LIFESPAN_ERROR)
    for key in DATE_FIELDS:
        values[key] = row[key] or None
        if row[key]:
            try:
                validate_date(row[key], key)
            except ValueError:
                batch.error(row_number, key, "Enter a real date in YYYY-MM-DD format.")
    for key, target in PRICE_FIELDS.items():
        raw = values.pop(key)
        try:
            cents = parse_dollars(raw) if raw else None
            # SQLite stores prices as signed 64-bit integers.
            if cents is not None and cents >= 2**63:
                raise ValueError
            values[target] = cents
        except ValueError:
            batch.error(row_number, key, "Enter a nonnegative USD price with at most two decimals or leave blank.")
    if len(batch.errors) == before:
        batch.items.append(Item(**values))


def parse_equipment_csv(content: bytes) -> EquipmentBatch:
    """Parse UTF-8 equipment CSV bytes without reading or changing the database.

    Accept either the current template or earlier exports without lifespan_years.
    Other columns are required exactly once, in any order. Storage separately
    checks IDs against saved records before accepting the batch.
    """
    batch = EquipmentBatch()
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        batch.error(1, "file", "Save the CSV as UTF-8.")
        return batch

    reader = csv.reader(StringIO(text, newline=""), strict=True)
    try:
        headers = [name.strip() for name in next(reader, [])]
        columns = set(headers)
        if len(headers) != len(columns) or columns not in (set(HEADERS), set(HEADERS) - {"lifespan_years"}):
            batch.error(1, "header", "Include each template column exactly once and no extra columns.")
            return batch
        seen = {}
        while True:
            # A quoted field may span lines. Report the record's starting line.
            row_number = reader.line_num + 1
            cells = next(reader, None)
            if cells is None:
                break
            if not cells:
                continue
            if len(cells) != len(headers):
                batch.error(row_number, "row", f"Expected {len(headers)} columns, found {len(cells)}.")
                continue
            row = dict(zip(headers, (cell.strip() for cell in cells)))
            batch.rows.append({"Row": row_number, **row})
            _validate_row(batch, row_number, row, seen)
    except csv.Error as error:
        batch.error(reader.line_num, "CSV", str(error))
    if not batch.rows and not batch.errors:
        batch.error(2, "file", "Include at least one device below the header.")
    return batch


def export_equipment_csv(items: Iterable[Item]) -> bytes:
    """Return active equipment as UTF-8 CSV with blank unknown prices and 0.00 for zero."""
    output = StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=HEADERS)
    writer.writeheader()
    for item in items:
        if item.record_type != "equipment" or item.lifecycle_status == "Retired":
            continue
        row = {name: getattr(item, name) for name in HEADERS if name not in PRICE_FIELDS}
        for name, attr in PRICE_FIELDS.items():
            cents = getattr(item, attr)
            row[name] = "" if cents is None else f"{cents // 100}.{cents % 100:02d}"
        writer.writerow(row)
    return output.getvalue().encode("utf-8")
