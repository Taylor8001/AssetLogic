"""Flask web interface for AssetLogic (runs locally in the browser)."""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path

from flask import (Flask, Response, abort, flash, g, redirect, render_template, request,
                   url_for)

from . import __version__
from .csv_io import (MAX_IMPORT_BYTES, decode_upload, export_findings, export_forecast,
                     export_inventory, import_csv)
from .db import Database, DuplicateAssetError
from .lifecycle import (DEFAULT_SETTINGS, PRIORITY_ORDER, STATUSES, analyze_all, attention_list,
                        collect_findings, dashboard_metrics, forecast)
from .validation import clean_asset, parse_date, parse_money

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SAMPLE_CSV = PROJECT_ROOT / "sample_data" / "sample_assets.csv"
PRIORITIES = ["Critical", "High", "Medium", "Low", "OK", "Inactive"]

SETTING_LABELS = {
    "warranty_warning_days": ("Warranty warning window (days)", 0, 730),
    "replacement_warning_days": ("Replacement warning window (days)", 0, 1095),
    "support_warning_days": ("Support warning window (days)", 0, 1095),
    "annual_price_increase": ("Annual replacement price increase (%)", 0, 50),
    "forecast_years": ("Forecast horizon (years)", 1, 10),
}


def create_app(db_path: str | None = None, today: date | None = None) -> Flask:
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.environ.get("ASSETLOGIC_SECRET", os.urandom(24).hex())
    app.config["MAX_CONTENT_LENGTH"] = MAX_IMPORT_BYTES
    default_db = PROJECT_ROOT / "data" / "assetlogic.db"
    app.config["DB_PATH"] = db_path or os.environ.get("ASSETLOGIC_DB", str(default_db))
    app.config["FIXED_TODAY"] = today
    if app.config["DB_PATH"] != ":memory:":
        Path(app.config["DB_PATH"]).parent.mkdir(parents=True, exist_ok=True)

    # A single shared connection keeps ':memory:' databases alive for tests.
    shared_db = Database(app.config["DB_PATH"])
    app.extensions["assetlogic_db"] = shared_db

    def get_db() -> Database:
        return app.extensions["assetlogic_db"]

    def today_() -> date:
        return app.config["FIXED_TODAY"] or date.today()

    def analysis_context():
        db = get_db()
        lifespans, settings = db.get_lifespans(), db.get_settings()
        analyses = analyze_all(db.list_assets(), lifespans, settings, today_())
        return db, lifespans, settings, analyses

    @app.context_processor
    def inject_globals():
        return {"version": __version__, "today": today_(), "nav": request.endpoint}

    @app.template_filter("money")
    def money(value):
        try:
            return f"${float(value):,.2f}"
        except (TypeError, ValueError):
            return ""

    @app.template_filter("plural")
    def plural(count, singular, plural_form=None):
        return f"{count} {singular if count == 1 else (plural_form or singular + 's')}"

    @app.template_filter("money0")
    def money0(value):
        try:
            return f"${float(value):,.0f}"
        except (TypeError, ValueError):
            return ""

    # ------------------------------------------------------------ dashboard
    @app.route("/")
    def dashboard():
        db, _, settings, analyses = analysis_context()
        metrics = dashboard_metrics(analyses, settings, today_())
        attention = attention_list(analyses)
        fc = forecast(analyses, settings, today_())
        return render_template("dashboard.html", metrics=metrics, attention=attention[:10],
                               attention_count=len(attention), chart=bar_chart(fc), settings=settings)

    # ------------------------------------------------------------ inventory
    @app.route("/assets")
    def assets():
        db, _, _, analyses = analysis_context()
        f = {k: request.args.get(k, "").strip() for k in ("q", "department", "category", "status", "priority")}
        rows = analyses
        if f["q"]:
            q = f["q"].lower()
            rows = [a for a in rows if any(q in str(a.asset.get(k) or "").lower()
                                           for k in ("asset_tag", "name", "assigned_to", "notes"))]
        for key in ("department", "category", "status"):
            if f[key]:
                rows = [a for a in rows if (a.asset.get(key) or "") == f[key]]
        if f["priority"]:
            rows = [a for a in rows if a.priority == f["priority"]]
        sort = request.args.get("sort", "priority")
        sorters = {
            "tag": lambda a: a.asset["asset_tag"],
            "replacement": lambda a: a.replacement_date,
            "age": lambda a: -a.age_years,
            "cost": lambda a: -float(a.asset["purchase_cost"]),
            "priority": lambda a: (PRIORITY_ORDER.get(a.priority, 9), a.replacement_date),
        }
        rows = sorted(rows, key=sorters.get(sort, sorters["priority"]))
        return render_template("assets.html", rows=rows, filters=f, sort=sort, total=len(analyses),
                               departments=db.distinct_values("department"),
                               categories=db.distinct_values("category"),
                               statuses=STATUSES, priorities=PRIORITIES)

    def form_from_request() -> dict:
        return {k: request.form.get(k, "") for k in
                ("asset_tag", "name", "category", "department", "status", "purchase_date",
                 "purchase_cost", "warranty_end", "support_end", "assigned_to", "notes")}

    @app.route("/assets/new", methods=["GET", "POST"])
    def asset_new():
        db = get_db()
        categories = list(db.get_lifespans().keys())
        form = {"status": "Active"}
        if request.method == "POST":
            form = form_from_request()
            rec, errors, warnings = clean_asset(form, categories, today_())
            if not errors:
                try:
                    new_id = db.add_asset(rec)
                    for w in warnings:
                        flash(w, "warning")
                    flash(f"Asset {rec['asset_tag']} added.", "success")
                    return redirect(url_for("asset_detail", asset_id=new_id))
                except DuplicateAssetError as exc:
                    errors = [str(exc)]
            for e in errors:
                flash(e, "error")
        return render_template("asset_form.html", form=form, categories=categories,
                               statuses=STATUSES, editing=False)

    @app.route("/assets/<int:asset_id>/edit", methods=["GET", "POST"])
    def asset_edit(asset_id):
        db = get_db()
        asset = db.get_asset(asset_id) or abort(404)
        categories = list(db.get_lifespans().keys())
        form = {k: ("" if v is None else v) for k, v in asset.items()}
        if request.method == "POST":
            form = form_from_request()
            rec, errors, warnings = clean_asset(form, categories, today_())
            if not errors:
                try:
                    db.update_asset(asset_id, rec)
                    for w in warnings:
                        flash(w, "warning")
                    flash(f"Asset {rec['asset_tag']} updated.", "success")
                    return redirect(url_for("asset_detail", asset_id=asset_id))
                except DuplicateAssetError as exc:
                    errors = [str(exc)]
            for e in errors:
                flash(e, "error")
        return render_template("asset_form.html", form=form, categories=categories,
                               statuses=STATUSES, editing=True, asset_id=asset_id)

    @app.route("/assets/<int:asset_id>")
    def asset_detail(asset_id):
        db, lifespans, settings, _ = analysis_context()
        asset = db.get_asset(asset_id) or abort(404)
        analysis = analyze_all([asset], lifespans, settings, today_())[0]
        records = db.list_maintenance(asset_id)
        return render_template("asset_detail.html", a=analysis, records=records,
                               maintenance_total=round(sum(r["cost"] for r in records), 2))

    @app.route("/assets/<int:asset_id>/delete", methods=["POST"])
    def asset_delete(asset_id):
        db = get_db()
        asset = db.get_asset(asset_id) or abort(404)
        db.delete_asset(asset_id)
        flash(f"Asset {asset['asset_tag']} deleted.", "success")
        return redirect(url_for("assets"))

    @app.route("/assets/<int:asset_id>/maintenance", methods=["POST"])
    def maintenance_add(asset_id):
        db = get_db()
        db.get_asset(asset_id) or abort(404)
        errors = []
        description = request.form.get("description", "").strip()[:300]
        try:
            d = parse_date(request.form.get("date"))
            if d is None:
                errors.append("Maintenance date is required.")
            elif d > today_():
                errors.append("Maintenance date cannot be in the future.")
        except ValueError as exc:
            errors.append(str(exc))
            d = None
        try:
            cost = parse_money(request.form.get("cost")) or 0.0
            if cost < 0:
                errors.append("Maintenance cost cannot be negative.")
        except ValueError as exc:
            errors.append(str(exc))
            cost = 0.0
        if not description:
            errors.append("Describe the repair or maintenance performed.")
        if errors:
            for e in errors:
                flash(e, "error")
        else:
            db.add_maintenance(asset_id, d.isoformat(), description, round(cost, 2))
            flash("Maintenance record added.", "success")
        return redirect(url_for("asset_detail", asset_id=asset_id) + "#maintenance")

    @app.route("/maintenance/<int:record_id>/delete", methods=["POST"])
    def maintenance_delete(record_id):
        asset_id = request.form.get("asset_id", type=int)
        get_db().delete_maintenance(record_id)
        flash("Maintenance record removed.", "success")
        return redirect(url_for("asset_detail", asset_id=asset_id) + "#maintenance"
                        if asset_id else url_for("assets"))

    # ------------------------------------------------------------ import
    @app.route("/import", methods=["GET", "POST"])
    def import_page():
        result = None
        if request.method == "POST":
            upload = request.files.get("file")
            if not upload or not upload.filename:
                flash("Choose a CSV file to import.", "error")
            elif not upload.filename.lower().endswith((".csv", ".txt")):
                flash("Only .csv files can be imported. In Excel use File > Save As > CSV.", "error")
            else:
                try:
                    text = decode_upload(upload.read())
                    result = import_csv(get_db(), text, request.form.get("on_duplicate", "skip"), today_())
                    flash(f"Import finished: {result.added} added, {result.updated} updated, "
                          f"{result.skipped} skipped, {len(result.errors)} rejected.",
                          "success" if not result.errors else "warning")
                except ValueError as exc:
                    flash(f"Import failed: {exc}", "error")
        return render_template("import.html", result=result)

    @app.route("/sample-data", methods=["POST"])
    def load_sample():
        try:
            text = SAMPLE_CSV.read_text(encoding="utf-8")
            result = import_csv(get_db(), text, "skip", today_())
            flash(f"Sample data loaded: {result.added} added, {result.skipped} already present.", "success")
        except (OSError, ValueError) as exc:
            flash(f"Could not load sample data: {exc}", "error")
        return redirect(url_for("dashboard"))

    # ------------------------------------------------------------ lifecycle planning
    @app.route("/lifecycle")
    def lifecycle():
        _, lifespans, settings, analyses = analysis_context()
        findings = collect_findings(analyses)
        priority = request.args.get("priority", "")
        if priority:
            findings = [f for f in findings if f.priority == priority]
        fc = forecast(analyses, settings, today_())
        return render_template("lifecycle.html", findings=findings, forecast=fc, chart=bar_chart(fc),
                               settings=settings, priority=priority, priorities=PRIORITIES[:4])

    # ------------------------------------------------------------ reports & export
    @app.route("/reports")
    def reports():
        return render_template("reports.html")

    def csv_response(text: str, name: str) -> Response:
        filename = f"assetlogic_{name}_{today_().isoformat()}.csv"
        return Response(text, mimetype="text/csv",
                        headers={"Content-Disposition": f"attachment; filename={filename}"})

    @app.route("/export/<kind>.csv")
    def export(kind):
        _, _, settings, analyses = analysis_context()
        if kind == "inventory":
            return csv_response(export_inventory(analyses), "inventory")
        if kind == "findings":
            return csv_response(export_findings(collect_findings(analyses)), "findings")
        if kind == "forecast":
            return csv_response(export_forecast(forecast(analyses, settings, today_())), "forecast")
        abort(404)

    @app.route("/reports/summary")
    def summary():
        db, _, settings, analyses = analysis_context()
        findings = collect_findings(analyses)
        fc = forecast(analyses, settings, today_())
        by_dept: dict[str, dict] = {}
        for a in analyses:
            d = by_dept.setdefault(a.asset.get("department") or "Unassigned",
                                   {"assets": 0, "cost": 0.0, "attention": 0})
            d["assets"] += 1
            d["cost"] += float(a.asset["purchase_cost"])
            d["attention"] += 1 if a.findings else 0
        counts = {p: sum(1 for f in findings if f.priority == p) for p in PRIORITIES[:4]}
        maint = db.maintenance_totals()
        top = [a for a in attention_list(analyses) if a.priority in ("Critical", "High")]
        return render_template("summary.html", metrics=dashboard_metrics(analyses, settings, today_()),
                               top=top, forecast=fc, chart=bar_chart(fc), by_dept=by_dept,
                               counts=counts, settings=settings,
                               maintenance_total=round(sum(maint.values()), 2))

    # ------------------------------------------------------------ settings
    @app.route("/settings", methods=["GET", "POST"])
    def settings_page():
        db = get_db()
        if request.method == "POST":
            errors, new_values = [], {}
            for key, (label, lo, hi) in SETTING_LABELS.items():
                raw = request.form.get(key, "").strip()
                try:
                    value = float(raw)
                except ValueError:
                    errors.append(f"{label}: '{raw}' is not a number.")
                    continue
                if not lo <= value <= hi:
                    errors.append(f"{label} must be between {lo} and {hi}.")
                    continue
                if key == "annual_price_increase":
                    value = round(value / 100, 4)
                elif isinstance(DEFAULT_SETTINGS[key], int):
                    if value != int(value):
                        errors.append(f"{label} must be a whole number.")
                        continue
                    value = int(value)
                new_values[key] = value
            if errors:
                for e in errors:
                    flash(e, "error")
            else:
                for k, v in new_values.items():
                    db.set_setting(k, v)
                flash("Settings saved.", "success")
                return redirect(url_for("settings_page"))
        return render_template("settings.html", settings=db.get_settings(), labels=SETTING_LABELS,
                               lifespans=db.get_lifespans())

    @app.route("/settings/policy", methods=["POST"])
    def policy_save():
        category = request.form.get("category", "").strip()[:60]
        raw = request.form.get("lifespan_years", "").strip()
        try:
            years = int(raw)
            if not category:
                raise ValueError("Category name is required.")
            if not 1 <= years <= 30:
                raise ValueError("Lifespan must be between 1 and 30 years.")
        except ValueError as exc:
            flash(str(exc) if "invalid literal" not in str(exc) else
                  f"Lifespan '{raw}' must be a whole number of years.", "error")
            return redirect(url_for("settings_page") + "#policies")
        get_db().set_lifespan(category, years)
        flash(f"{category} lifespan set to {years} years.", "success")
        return redirect(url_for("settings_page") + "#policies")

    @app.route("/settings/policy/delete", methods=["POST"])
    def policy_delete():
        try:
            get_db().delete_policy(request.form.get("category", ""))
            flash("Policy removed. Assets in that category now use the 'Other' lifespan.", "success")
        except ValueError as exc:
            flash(str(exc), "error")
        return redirect(url_for("settings_page") + "#policies")

    @app.route("/settings/clear-assets", methods=["POST"])
    def clear_assets():
        if request.form.get("confirm", "").strip().upper() != "DELETE":
            flash("Type DELETE to confirm removing all assets.", "error")
        else:
            n = get_db().delete_all_assets()
            flash(f"Removed {n} assets and their maintenance history.", "success")
        return redirect(url_for("settings_page") + "#danger")

    # ------------------------------------------------------------ errors
    @app.errorhandler(404)
    def not_found(_):
        return render_template("error.html", title="Not found",
                               message="That page or asset does not exist."), 404

    @app.errorhandler(413)
    def too_large(_):
        return render_template("error.html", title="File too large",
                               message=f"Imports are limited to {MAX_IMPORT_BYTES // (1024 * 1024)} MB."), 413

    @app.errorhandler(500)
    def server_error(_):
        return render_template("error.html", title="Something went wrong",
                               message="The action could not be completed. Your saved data was not changed."), 500

    return app


def bar_chart(fc: dict) -> dict:
    """Geometry for a simple SVG bar chart (no JavaScript or chart library needed)."""
    years = sorted(fc)
    peak = max([fc[y]["cost"] for y in years] + [1])
    width, height, left, bottom, top = 640, 240, 70, 30, 20
    plot_h = height - bottom - top
    slot = (width - left - 10) / max(len(years), 1)
    bar_w = slot * 0.55
    bars = []
    for i, y in enumerate(years):
        h = fc[y]["cost"] / peak * plot_h
        x = left + i * slot + (slot - bar_w) / 2
        bars.append({"year": y, "cost": fc[y]["cost"], "count": fc[y]["count"],
                     "x": round(x, 1), "y": round(top + plot_h - h, 1), "w": round(bar_w, 1),
                     "h": round(h, 1), "cx": round(x + bar_w / 2, 1)})
    ticks = [{"value": peak * f, "y": round(top + plot_h - plot_h * f, 1)} for f in (0, 0.5, 1)]
    return {"bars": bars, "ticks": ticks, "width": width, "height": height,
            "left": left, "baseline": top + plot_h}
