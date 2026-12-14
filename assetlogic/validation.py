"""Input cleaning and validation shared by the web form and CSV import."""

from __future__ import annotations

from datetime import date, datetime

from .lifecycle import STATUSES

DATE_FORMATS = ["%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%m-%d-%Y", "%Y/%m/%d"]


def parse_date(value) -> date | None:
    """Parse common spreadsheet date formats. Blank -> None. Invalid -> ValueError."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    # Spreadsheets sometimes export "2024-03-01 00:00:00"
    text = text.split(" ")[0].split("T")[0]
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"'{value}' is not a recognized date (use YYYY-MM-DD or MM/DD/YYYY)")


def parse_money(value) -> float | None:
    """Parse '$1,250.00', '1250', '(50)' etc. Blank -> None. Invalid -> ValueError."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    negative = text.startswith("(") and text.endswith(")")
    cleaned = text.strip("()").replace("$", "").replace(",", "").strip()
    try:
        amount = float(cleaned)
    except ValueError:
        raise ValueError(f"'{value}' is not a valid amount") from None
    return -amount if negative else amount


def _text(value, max_len: int = 200) -> str:
    return ("" if value is None else str(value)).strip()[:max_len]


def clean_asset(raw: dict, known_categories: list[str], today: date | None = None) -> tuple[dict, list[str], list[str]]:
    """Validate one asset record.

    Returns (clean_record, errors, warnings). The record is only safe to save if
    errors is empty. Warnings are informational (e.g. unknown category).
    """
    today = today or date.today()
    errors: list[str] = []
    warnings: list[str] = []
    rec: dict = {}

    rec["asset_tag"] = _text(raw.get("asset_tag"), 40).upper()
    if not rec["asset_tag"]:
        errors.append("Asset tag is required.")

    rec["name"] = _text(raw.get("name"))
    rec["department"] = _text(raw.get("department"), 80)
    rec["assigned_to"] = _text(raw.get("assigned_to"), 120)
    rec["notes"] = _text(raw.get("notes"), 1000)

    category = _text(raw.get("category"), 60)
    if not category:
        errors.append("Category is required.")
    else:
        match = next((c for c in known_categories if c.lower() == category.lower()), None)
        if match:
            category = match
        else:
            warnings.append(f"Category '{category}' has no lifespan policy; the 'Other' lifespan will be used.")
    rec["category"] = category

    status = _text(raw.get("status"), 30) or "Active"
    match = next((s for s in STATUSES if s.lower() == status.lower()), None)
    if match is None:
        errors.append(f"Status '{status}' is not valid (choose: {', '.join(STATUSES)}).")
    rec["status"] = match or status

    purchase = None
    try:
        purchase = parse_date(raw.get("purchase_date"))
        if purchase is None:
            errors.append("Purchase date is required.")
        elif purchase > today:
            errors.append("Purchase date cannot be in the future.")
    except ValueError as exc:
        errors.append(f"Purchase date: {exc}")
    rec["purchase_date"] = purchase.isoformat() if purchase else None

    try:
        cost = parse_money(raw.get("purchase_cost"))
        if cost is None:
            errors.append("Purchase cost is required.")
        elif cost < 0:
            errors.append("Purchase cost cannot be negative.")
        rec["purchase_cost"] = round(cost, 2) if cost is not None else None
    except ValueError as exc:
        errors.append(f"Purchase cost: {exc}")
        rec["purchase_cost"] = None

    for key, label in (("warranty_end", "Warranty end"), ("support_end", "Support end")):
        try:
            d = parse_date(raw.get(key))
            if d and purchase and d < purchase:
                errors.append(f"{label} date cannot be before the purchase date.")
            rec[key] = d.isoformat() if d else None
        except ValueError as exc:
            errors.append(f"{label}: {exc}")
            rec[key] = None

    return rec, errors, warnings
