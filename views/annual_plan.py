"""IT selections and the shared, read-only plan comparison."""

from dataclasses import replace

import streamlit as st

from money import dollars
from planning import PlanRevision, PlanSummary, revise_expense, summarize_plan, unresolved_critical
from purchases import OrderSubscription
from storage import StaleRevisionError, Storage


def select_revision(store: Storage, plan_id: str):
    history = store.plan_history(plan_id)
    if not history:
        return None, None, False
    latest = history[0][0]
    revision = latest
    if len(history) > 1:
        options = {"Latest": latest}
        options.update({f"Revision {number} · {state.capitalize()}": number
                        for number, state in history[1:]})
        revision = options[st.selectbox("Plan revision", list(options), key="plan_history")]
    plan = store.get_plan(plan_id, revision)
    original = plan
    if plan.state == "revised":
        # Several IT edits can follow one return. Compare each to that submission.
        number = next(n for n, state in history if n < revision and state == "returned")
        original = store.get_plan(plan_id, number)
    return plan, original, revision == latest


def _include_registers(store: Storage, plan: PlanRevision) -> tuple[PlanRevision, set[str]]:
    """Offer each reviewed charge once. All changes stay in the preview until saved."""
    lines = {(line.expense_id, line.year): line for line in plan.lines}
    acquired = set()
    for kind, lookup in (("subscription", store.get_subscription), ("request", store.get_request)):
        for item in store.list_items(record_type=kind):
            terms = lookup(item.item_id, item.revision)
            if isinstance(terms, OrderSubscription):
                # The original order already supplies this schedule under REQ:<id>.
                continue
            reviews = store.list_reviews(item.item_id)
            if not terms or not reviews:
                st.caption(f"{item.item_id} needs saved details and an IT review before planning.")
                continue
            if kind == "request":
                acquired_on = item.purchase_date if item.lifecycle_status == "Acquired" else None
                charge = terms.expense(plan.year, reviews[-1], acquired_on=acquired_on)
                linked = [key for key in lines if key[0] == f"REQ:{item.item_id}"]
                if acquired_on:
                    acquired.add(f"REQ:{item.item_id}")
                    if linked:
                        # Reconcile the order in the preview only. Keep past snapshots intact.
                        for year in {plan.year, *(key[1] for key in linked)}:
                            key = (f"REQ:{item.item_id}", year)
                            scheduled = terms.expense(year, reviews[-1], acquired_on=acquired_on)
                            if scheduled is None:
                                lines.pop(key, None)
                            else:
                                if key in lines and lines[key].bucket == "required":
                                    scheduled = replace(scheduled, bucket="required")
                                lines[key] = scheduled
                        continue
                excluded = item.lifecycle_status in ("On hold", "Declined")
                if excluded or charge is None:
                    removed = [key for key in linked if excluded or key[1] == plan.year]
                    if removed:
                        st.info(f"{item.item_id} is excluded from this preview. "
                                "Save the revision to remove its previous selection.")
                        for key in removed:
                            del lines[key]
                    continue
                # Only the schedule editor can bring a deferred purchase back into this year.
                if any(lines[key].has_purchase and key[1] > plan.year for key in linked):
                    continue
            else:
                charge = terms.expense(plan.year, reviews[-1])
            key = (charge.expense_id, charge.year)
            if key in lines:
                charge = replace(charge, bucket=lines[key].bucket)
                if charge == lines[key]:
                    continue
            verb = "Update" if key in lines else "Include"
            label = f"{verb} {item.name} ({item.item_id}) · {plan.year}"
            if kind == "request":
                label += f" · {item.lifecycle_status} · {dollars(charge.one_time_cents)} once"
            label += f" · {dollars(charge.recurring_cents)} recurring"
            widget = f"include_{plan.revision}_{item.item_id}_{item.revision}_{reviews[-1].review_id}"
            if st.checkbox(label, key=widget):
                lines[key] = charge
    return replace(plan, lines=tuple(lines.values())), acquired


def edit_selections(store: Storage, plan: PlanRevision) -> PlanRevision | None:
    st.subheader("Revise selections")
    st.caption("Fund puts the purchase in this year's planned total. Defer moves it to a later "
               "year. Reserve also includes it in this year's upper scenario. Billing dates stay fixed.")
    plan, acquired = _include_registers(store, plan)
    preview = plan
    valid = True
    expenses = {}
    for line in sorted(plan.lines, key=lambda line: line.year):
        if line.year >= plan.year:
            expenses.setdefault(line.expense_id, []).append(line)
    for expense_id, lines in expenses.items():
        key = f"decision_{plan.revision}_{expense_id}"
        choice, year, details = st.columns([3, 2, 4], vertical_alignment="center")
        purchases = [line for line in lines if line.has_purchase]
        actions = {"Keep schedule": None}
        if any(line.year == plan.year for line in lines) or (purchases and expense_id not in acquired):
            actions.update({"Required": "required", "Fund as planned": "planned"})
        if purchases and expense_id not in acquired:
            actions.update({"Defer": "defer", "Reserve": "reserve"})
        label = f"{lines[0].source_id} · {expense_id}"
        action = actions[choice.selectbox(label, list(actions), key=key, disabled=len(actions) == 1)]
        details.caption(" · ".join(f"{line.year} {line.bucket}" for line in lines))
        if not action:
            continue
        target = None
        if action in ("defer", "reserve"):
            default = next((line.year for line in purchases if line.year > plan.year), plan.year + 1)
            target = year.number_input(f"Purchase year for {expense_id}", min_value=plan.year + 1,
                                       max_value=9999, value=default, key=f"year_{key}")
        try:
            preview = revise_expense(preview, expense_id, action, target)
        except ValueError as error:
            st.error(f"{label} — {error}")
            valid = False
    return preview if valid else None


def save_revision(store: Storage, preview: PlanRevision) -> None:
    try:
        saved = store.save_revision(preview)
    except StaleRevisionError as error:
        st.warning(f"Nothing was saved. Refresh and review the latest revision. {error}")
    else:
        st.success(f"Revision {saved.revision} saved. Finance can refresh to see it.")


def _amount(summary: PlanSummary, field: str) -> str:
    value = getattr(summary, field)
    if value is None:
        return "Awaiting cap"
    suffix = " (incomplete)" if field in summary.incomplete_fields else ""
    return dollars(value) + suffix


def _compare(original: PlanRevision, summary: PlanSummary, plan: PlanRevision, label: str):
    before = summarize_plan(original.lines, original.year, original.cap_cents)
    start = f"Original · Revision {original.revision}"
    st.subheader(f"Comparison with revision {original.revision}")
    st.table([
        {"Measure": name, start: _amount(before, field), label: _amount(summary, field)}
        for name, field in (
            ("Critical required", "critical_required_cents"), ("Required", "required_cents"),
            ("Planned", "planned_cents"), ("With contingencies", "upper_cents"),
            ("Balance", "balance_cents"), ("Required gap", "required_gap_cents"),
            ("Planned gap", "planned_gap_cents"), ("Upper gap", "upper_gap_cents"),
        )
    ], hide_index=True)

    def schedule(snapshot):
        return {(line.expense_id, line.year): line for line in snapshot.lines}

    def describe(line):
        if not line:
            return "—"
        return (f"{line.bucket.capitalize()} · {dollars(line.one_time_cents)} once"
                f" · {dollars(line.recurring_cents)} recurring")

    old, new = schedule(original), schedule(plan)
    changes = []
    for key in sorted(old.keys() | new.keys()):
        if old.get(key) != new.get(key):
            expense, year = key
            changes.append({"Expense": expense, "Year": str(year), start: describe(old.get(key)),
                            label: describe(new.get(key))})
    if changes:
        st.table(changes, hide_index=True)
    else:
        st.caption("The schedule matches the original submission.")


def show_plan(plan: PlanRevision, original: PlanRevision, *, editing: bool):
    summary = summarize_plan(plan.lines, plan.year, plan.cap_cents)
    if editing:
        st.subheader("Unsaved preview")
    if summary.unpriced_count:
        st.warning(f"Items with pending quotes: {summary.unpriced_count}. "
                   "Incomplete figures include known amounts only.")
    required, planned, upper = st.columns(3)
    required.metric("Required", _amount(summary, "required_cents"))
    planned.metric("Planned", _amount(summary, "planned_cents"))
    upper.metric("With contingencies", _amount(summary, "upper_cents"))
    if plan.cap_cents is not None:
        st.text(f"Balance after planned costs: {_amount(summary, 'balance_cents')}"
                f"    |    Gap with contingencies: {_amount(summary, 'upper_gap_cents')}")
        st.text(f"Required gap: {_amount(summary, 'required_gap_cents')}"
                f"    |    Planned gap: {_amount(summary, 'planned_gap_cents')}")
    st.text(f"Critical required: {_amount(summary, 'critical_required_cents')}")
    issues = unresolved_critical(plan, summary)
    if issues:
        st.warning("Unresolved Critical work\n\n" + "\n\n".join(issues))
    if editing or plan.state == "revised":
        _compare(original, summary, plan, "Preview" if editing else f"Revision {plan.revision}")
    for year in sorted({plan.year} | {line.year for line in plan.lines}):
        st.subheader(f"{year} expenses")
        rows = [
            {"Item": line.source_id, "Expense": line.expense_id, "Category": line.bucket.capitalize(),
             "Priority": line.priority, "IT reason": line.reason,
             "One-time": dollars(line.one_time_cents), "Recurring": dollars(line.recurring_cents)}
            for line in plan.lines if line.year == year
        ]
        if rows:
            st.table(rows, hide_index=True, border="horizontal")
        else:
            st.caption("No expenses scheduled.")
