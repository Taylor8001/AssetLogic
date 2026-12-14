"""Business rules for AssetLogic.

All functions here are pure (no database, no GUI) so they can be unit tested
with a fixed "today" date. Findings are indicators for human review, not proof
that equipment is defective or must be replaced.

Business rules
--------------
1. Replacement date = purchase date + expected lifespan for the asset's category.
   - "Replacement overdue"  -> replacement date is before today.
   - "Replacement due soon" -> replacement date is within the replacement warning window.
2. Warranty monitoring (based on the recorded warranty end date).
   - "Warranty expired"        -> warranty end date is before today.
   - "Warranty expiring soon"  -> warranty end date is within the warranty warning window.
3. Security support (based ONLY on a recorded end-of-support date).
   - "Support expired"      -> support end date is before today.
   - "Support ending soon"  -> support end date is within the support warning window.
4. Priority of an asset is the most serious finding it has:
   Critical (support expired) > High (replacement overdue)
   > Medium (warranty expiring soon, replacement due soon, support ending soon)
   > Low (warranty expired only) > OK (no findings).
5. Retired and Disposed assets are excluded from findings and budget forecasts.
6. Budget forecast: each active asset's replacement cost is projected as
   purchase cost x (1 + annual price increase) ^ (years from purchase to replacement).
   Overdue replacements are budgeted in the current year.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import date

STATUSES = ["Active", "In Repair", "In Storage", "Retired", "Disposed"]
INACTIVE_STATUSES = {"Retired", "Disposed"}

DEFAULT_LIFESPANS = {
    "Desktop": 5,
    "Laptop": 4,
    "Server": 6,
    "Network": 7,
    "Printer": 5,
    "Monitor": 6,
    "Phone": 3,
    "Tablet": 3,
    "Other": 5,
}

DEFAULT_SETTINGS = {
    "warranty_warning_days": 90,
    "replacement_warning_days": 180,
    "support_warning_days": 180,
    "annual_price_increase": 0.03,
    "forecast_years": 5,
}

PRIORITY_ORDER = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3, "OK": 4}

FINDING_PRIORITY = {
    "Support expired": "Critical",
    "Replacement overdue": "High",
    "Warranty expiring soon": "Medium",
    "Replacement due soon": "Medium",
    "Support ending soon": "Medium",
    "Warranty expired": "Low",
}


@dataclass
class Finding:
    asset_tag: str
    name: str
    department: str
    category: str
    finding: str
    priority: str
    due_date: date | None
    detail: str = ""
    asset_id: int | None = None


@dataclass
class AssetAnalysis:
    asset: dict
    age_years: float
    lifespan_years: int
    replacement_date: date
    days_to_replacement: int
    warranty_state: str
    support_state: str
    priority: str
    findings: list[Finding] = field(default_factory=list)


# ---------------------------------------------------------------- date helpers

def add_years(d: date, years: int) -> date:
    """Add whole years to a date; Feb 29 falls back to Feb 28 in non-leap years."""
    target_year = d.year + years
    last_day = calendar.monthrange(target_year, d.month)[1]
    return date(target_year, d.month, min(d.day, last_day))


def age_in_years(purchase: date, today: date) -> float:
    return round(max((today - purchase).days, 0) / 365.25, 1)


def to_date(value) -> date | None:
    """Accept a date or an ISO string (YYYY-MM-DD); empty values become None."""
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


def lifespan_for(category: str, lifespans: dict) -> int:
    if category in lifespans:
        return int(lifespans[category])
    return int(lifespans.get("Other", DEFAULT_LIFESPANS["Other"]))


# ---------------------------------------------------------------- analysis

def _window_state(end: date | None, today: date, warning_days: int,
                  expired_label: str, soon_label: str) -> str:
    if end is None:
        return "Not recorded"
    days_left = (end - today).days
    if days_left < 0:
        return expired_label
    if days_left <= warning_days:
        return soon_label
    return "OK"


def analyze_asset(asset: dict, lifespans: dict, settings: dict, today: date) -> AssetAnalysis:
    purchase = to_date(asset["purchase_date"])
    warranty_end = to_date(asset.get("warranty_end"))
    support_end = to_date(asset.get("support_end"))
    lifespan = lifespan_for(asset.get("category", "Other"), lifespans)
    replacement = add_years(purchase, lifespan)
    days_to_replacement = (replacement - today).days

    warranty_state = _window_state(warranty_end, today, int(settings["warranty_warning_days"]),
                                   "Warranty expired", "Warranty expiring soon")
    support_state = _window_state(support_end, today, int(settings["support_warning_days"]),
                                  "Support expired", "Support ending soon")

    analysis = AssetAnalysis(
        asset=asset,
        age_years=age_in_years(purchase, today),
        lifespan_years=lifespan,
        replacement_date=replacement,
        days_to_replacement=days_to_replacement,
        warranty_state=warranty_state,
        support_state=support_state,
        priority="OK",
    )

    if asset.get("status") in INACTIVE_STATUSES:
        analysis.priority = "Inactive"
        return analysis

    def add(finding: str, due: date | None, detail: str):
        analysis.findings.append(Finding(
            asset_tag=asset["asset_tag"], name=asset.get("name") or "",
            department=asset.get("department") or "", category=asset.get("category") or "",
            finding=finding, priority=FINDING_PRIORITY[finding], due_date=due, detail=detail,
            asset_id=asset.get("id")))

    if support_state in ("Support expired", "Support ending soon"):
        add(support_state, support_end, f"End of support recorded as {support_end.isoformat()}")
    if days_to_replacement < 0:
        add("Replacement overdue", replacement,
            f"{-days_to_replacement} days past {lifespan}-year lifespan")
    elif days_to_replacement <= int(settings["replacement_warning_days"]):
        add("Replacement due soon", replacement,
            f"Reaches {lifespan}-year lifespan in {days_to_replacement} days")
    if warranty_state in ("Warranty expired", "Warranty expiring soon"):
        add(warranty_state, warranty_end, f"Warranty end recorded as {warranty_end.isoformat()}")

    if analysis.findings:
        analysis.findings.sort(key=lambda f: PRIORITY_ORDER[f.priority])
        analysis.priority = analysis.findings[0].priority
    return analysis


def analyze_all(assets: list[dict], lifespans: dict, settings: dict, today: date) -> list[AssetAnalysis]:
    return [analyze_asset(a, lifespans, settings, today) for a in assets]


def collect_findings(analyses: list[AssetAnalysis]) -> list[Finding]:
    findings = [f for a in analyses for f in a.findings]
    findings.sort(key=lambda f: (PRIORITY_ORDER[f.priority], f.due_date or date.max, f.asset_tag))
    return findings


def attention_list(analyses: list[AssetAnalysis]) -> list[AssetAnalysis]:
    """One entry per asset that has findings, most serious first."""
    flagged = [a for a in analyses if a.findings]
    flagged.sort(key=lambda a: (PRIORITY_ORDER[a.priority], a.findings[0].due_date or date.max,
                                a.asset["asset_tag"]))
    return flagged


# ---------------------------------------------------------------- forecasting

def projected_cost(purchase_cost: float, purchase: date, replacement_year: int, rate: float) -> float:
    years = max(replacement_year - purchase.year, 0)
    return round(float(purchase_cost) * (1 + float(rate)) ** years, 2)


def forecast(analyses: list[AssetAnalysis], settings: dict, today: date) -> dict:
    """Projected replacement spending by year.

    Returns {year: {"count": int, "cost": float, "assets": [(tag, cost)]}} for the
    current year through the forecast horizon. Overdue items go in the current year.
    """
    horizon = int(settings["forecast_years"])
    rate = float(settings["annual_price_increase"])
    years = {today.year + i: {"count": 0, "cost": 0.0, "assets": []} for i in range(horizon)}
    for a in analyses:
        if a.asset.get("status") in INACTIVE_STATUSES:
            continue
        year = max(a.replacement_date.year, today.year)
        if year not in years:
            continue
        cost = projected_cost(a.asset["purchase_cost"], to_date(a.asset["purchase_date"]), year, rate)
        years[year]["count"] += 1
        years[year]["cost"] = round(years[year]["cost"] + cost, 2)
        years[year]["assets"].append((a.asset["asset_tag"], cost))
    return years


def dashboard_metrics(analyses: list[AssetAnalysis], settings: dict, today: date) -> dict:
    active = [a for a in analyses if a.asset.get("status") not in INACTIVE_STATUSES]
    fc = forecast(analyses, settings, today)
    return {
        "total_assets": len(analyses),
        "active_assets": len(active),
        "replacement_due": sum(1 for a in active if a.days_to_replacement <= int(settings["replacement_warning_days"])),
        "warranty_expiring": sum(1 for a in active if a.warranty_state == "Warranty expiring soon"),
        "support_expired": sum(1 for a in active if a.support_state == "Support expired"),
        "total_acquisition_cost": round(sum(float(a.asset["purchase_cost"]) for a in analyses), 2),
        "current_year_replacement_cost": fc.get(today.year, {}).get("cost", 0.0),
        "forecast_total": round(sum(v["cost"] for v in fc.values()), 2),
    }
