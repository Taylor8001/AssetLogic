"""IT selections and the shared, read-only plan comparison."""

from dataclasses import replace
from datetime import date
from hashlib import sha256
from typing import Literal

import streamlit as st

from lifecycle import plan_replacement
from money import dollars
from planning import (CarryForward, PlanRevision, PlanSummary, revise_expense, summarize_plan,
                      unresolved_critical)
from purchases import OrderSubscription, PurchaseRequest
from storage import StaleRevisionError, Storage
from views.navigation import guard_plan, jump
from views.summary import amount_cards


def _create_plan(store, year, carry):
    """Select the new draft on the next rerun only if creation succeeds."""
    try:
        store.create_plan(year, carry_forward=carry)
    except ValueError as error:
        st.warning(str(error))
    else:
        st.session_state.plan_year = str(year)
        st.success(f"Created the {year} draft. Choose Edit draft to plan expenses.")


def select_year(store: Storage, role: str, controls) -> str | None:
    """Return the selected plan ID from the years visible to this role.

    Return None while IT sets up a new draft or Finance has no submissions.
    """
    years = store.plan_years(include_drafts=role == "IT")
    current = date.today().year
    choices: dict[str, str | None] = {str(year): plan_id for year, plan_id in years.items()}
    new = "Start a new plan…"
    if role == "IT":
        choices[new] = None
    if not choices:
        st.info("No submitted plans yet. Refresh after IT submits a plan.")
        return None

    state = st.session_state
    overview = store.finance_overview() if role == "Finance" else ()
    pending = ([str(plan.year) for plan in overview if plan.state == "submitted"]
               if role == "Finance" else [str(year) for year in store.awaiting_cap()])
    # Keep independent year choices. A new submission takes Finance to the
    # handoff, but a draft must never replace IT's choice with Finance's year.
    changed_role = state.get("year_role") != role
    previous = state.get("year_IT")
    selected = state.get("plan_year")
    if changed_role or selected not in choices:
        nearest = str(min(years, key=lambda y: abs(y - current))) if years else new
        candidates = [state.get("year_" + role), nearest]
        if role == "Finance":
            candidates = [state.pop("handoff_year", None), state.get("year_Finance"),
                          *pending, previous, nearest]
        selected = next(value for value in candidates if value in choices)
    state.year_role = role

    def year_label(value):
        label = f"{value} · Current year" if value == str(current) else value
        return f"{label} · Awaiting cap" if value in pending else label

    # Send the current label to the closed selectbox too. A submission or
    # return changes “Awaiting cap” without changing the selected year.
    state.plan_year = selected
    choice = controls.selectbox(
        "Plan year", list(choices), key="plan_year", format_func=year_label, width=248,
        on_change=guard_plan, args=("plan_year",),
        help="Switching years opens the latest saved plan. Save or discard changes first.",
    )
    if role == "Finance":
        if changed_role and previous and previous not in choices:
            st.markdown(f"**Showing {choice}.** The {previous} plan is an IT draft until submitted.")
        show_finance_overview(overview, pending)
    if choice == new:
        st.header("Start an annual plan", icon=":material/calendar_month:")
        default = current
        while default in years and default < 9999:
            default += 1
        year = st.number_input("New plan year", min_value=1000, max_value=9999,
                               value=default, step=1, key="new_plan_year", width=248)
        if year in years:
            st.info(f"{year} already has a plan. Select it in Plan year above.")
            return None
        prior = max((y for y in years if y < year), default=None)
        carry = False
        if prior:
            carry = st.checkbox(f"Carry forward scheduled costs from {prior}", value=True,
                                key=f"carry_{prior}")
            st.caption("Includes deferred purchases and scheduled bills from the latest saved "
                       "revision. Review later changes in the plan editor. Leave unchecked for an independent plan.")
        st.caption("IT can edit the draft before submitting it to Finance for a new spending cap.")
        st.button(f"Create {year} draft", key="create_plan", type="primary", icon=":material/add:",
                  on_click=_create_plan, args=(store, year, carry))
        return None
    state["year_" + role] = choice
    return choices[choice]


def select_revision(store: Storage, plan_id: str, role: str, controls):
    """Return a saved snapshot, its comparison baseline and whether it is latest.

    A revised plan uses the preceding Finance return as its baseline. Other
    states use the selected revision itself. Empty history yields (None, None, False).
    """
    history = store.plan_history(plan_id, include_drafts=role == "IT")
    if not history:
        return None, None, False
    latest = history[0][0]
    # Each plan numbers snapshots independently. Reset selection and editing
    # when switching to a different plan or a role with different visibility.
    if st.session_state.get("displayed_plan") != (role, plan_id):
        st.session_state.displayed_plan = (role, plan_id)
        st.session_state.pop("plan_history", None)
        st.session_state.pop(f"revise_{latest}", None)
        st.session_state.pop(f"amend_{latest}", None)
    snapshot_id = latest
    if len(history) > 1:
        options = {"Latest": latest}
        for number, state, revision in history[1:]:
            if state == "returned":
                label = f"Revision {revision} · Returned"
            else:
                status = "Superseded" if state == "submitted" else state.capitalize()
                label = f"Snapshot {number} · {status}"
            options[label] = number
        selected = controls.selectbox(
            "View history", list(options), key="plan_history", width=248, filter_mode=None,
            help="Older snapshots are read-only. Only a returned cap advances the revision.",
            on_change=guard_plan, args=("plan_history",),
        )
        snapshot_id = options[selected]
    plan = store.get_plan(plan_id, snapshot_id)
    if plan is None:
        return None, None, False
    original = plan
    if plan.state == "revised":
        # Several IT edits can follow one return. Compare each to that submission.
        number = next(n for n, state, _ in history if n < snapshot_id and state == "returned")
        original = store.get_plan(plan_id, number)
    return plan, original, snapshot_id == latest


def _include_registers(store: Storage, plan: PlanRevision, offered):
    """Offer register charges and retain the versions behind the preview.

    Deferred orders are refreshed beside their scheduling controls, where IT
    can keep the existing dates or explicitly bring the purchase forward.
    """
    lines = {(line.expense_id, line.year): line for line in plan.lines}
    acquired = set()
    deferred = {}
    versions = {}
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
            review = reviews[-1]
            version = (item.revision, review.review_id)
            if isinstance(terms, PurchaseRequest):
                acquired_on = item.purchase_date if item.lifecycle_status == "Acquired" else None
                charge = terms.expense(plan.year, review, acquired_on=acquired_on)
                expense_id = f"REQ:{item.item_id}"
                linked = [key for key in lines if key[0] == expense_id]
                if linked:
                    versions[item.item_id] = version
                if acquired_on:
                    acquired.add(expense_id)
                    if linked:
                        # Reconcile the order in the preview only. Keep past snapshots intact.
                        for year in {plan.year, *(key[1] for key in linked)}:
                            key = (expense_id, year)
                            scheduled = terms.expense(year, review, acquired_on=acquired_on)
                            if scheduled is None:
                                lines.pop(key, None)
                            else:
                                if key in lines and lines[key].bucket == "required":
                                    scheduled = replace(scheduled, bucket="required")
                                lines[key] = scheduled
                        continue
                excluded = item.lifecycle_status in ("On hold", "Declined")
                if not excluded and any(lines[key].has_purchase and key[1] > plan.year for key in linked):
                    deferred[expense_id] = (item, terms, review)
                    continue
                selected = lines.get((expense_id, plan.year))
                if (not acquired_on and selected and selected.has_purchase
                        and int(terms.target_date[:4]) < plan.year):
                    # IT may have deferred this purchase into the newly opened year.
                    # The target-date schedule alone would drop it or keep only the service.
                    charge = replace(selected, one_time_cents=terms.one_time_cents,
                                     recurring_cents=terms.recurring_cents(plan.year),
                                     priority=review.priority, reason=review.reason)
                if excluded or charge is None:
                    removed = [key for key in linked if excluded or key[1] == plan.year]
                    if removed:
                        st.info(f"{item.item_id} is excluded from this preview. "
                                "Save the changes to remove its previous selection.")
                        for key in removed:
                            del lines[key]
                    continue
            else:
                charge = terms.expense(plan.year, review)
            key = (charge.expense_id, charge.year)
            if key in lines:
                versions[item.item_id] = version
                charge = replace(charge, bucket=lines[key].bucket)
                if charge == lines[key]:
                    continue
            if (charge,) in offered:
                # The same live bill is already a choice in the carry-forward review.
                continue
            verb = "Update" if key in lines else "Include"
            label = f"{verb} {item.name} ({item.item_id}) · {plan.year}"
            if kind == "request":
                label += f" · {item.lifecycle_status} · {dollars(charge.one_time_cents)} once"
            label += f" · {dollars(charge.recurring_cents, incomplete=charge.partial_recurring)} recurring"
            # Updating either the item or its review requires a fresh selection.
            widget = f"include_{plan.snapshot_id}_{item.item_id}_{item.revision}_{review.review_id}"
            if st.checkbox(label, key=widget):
                lines[key] = charge
                versions[item.item_id] = version
    return replace(plan, lines=tuple(lines.values())), acquired, deferred, versions


def _refresh_deferred(plan, item, terms, review, *, rescheduling):
    """Offer a quote refresh on its own and always use current terms when rescheduling."""
    try:
        updated = terms.refresh_purchase(plan, review)
    except ValueError as error:
        if rescheduling:
            raise
        # A newly added service may conflict with an existing reserve.
        # Keep the saved order intact while IT edits other expenses.
        st.warning(f"{item.item_id} · {error}")
        return plan
    if updated == plan:
        return plan
    details = (f"{item.name} ({item.item_id}) · {review.priority} · "
               f"{dollars(terms.one_time_cents)} once · "
               f"{dollars(terms.recurring_cents(plan.year))} recurring in {plan.year}")
    if rescheduling:
        st.info(f"Using the latest request and IT review for {details}")
        return updated
    widget = f"include_{plan.snapshot_id}_{item.item_id}_{item.revision}_{review.review_id}"
    if st.checkbox(f"Update {details} · keep schedule", key=widget, help=review.reason):
        return updated
    return plan


def _include_equipment(store: Storage, plan: PlanRevision, offered):
    """Preview equipment changes and collect inputs for scheduling and saving.

    Return the preview, selected item and review versions, forecasts by
    expense ID and acquisition years by item ID. The schedule editor can
    use a forecast even when the saved quote already matches the register.
    """
    lines = {(line.expense_id, line.year): line for line in plan.lines}
    versions = {}
    forecasts = {}
    issued = {}
    today = date.today()
    st.caption("Use the replacement estimate and latest IT review. New replacements start as planned. "
               "Updating a quote or review keeps the saved schedule. Change years below.")
    for item, review, acquired_year in store.equipment_for_planning():
        if acquired_year:
            issued[item.item_id] = acquired_year
        if item.lifecycle_status == "Retired":
            retired = [key for key, line in lines.items() if line.source_id == item.item_id
                       and line.year >= plan.year and line.has_purchase]
            if retired and st.checkbox(f"Remove retired device replacement ({item.item_id})",
                                       key=f"remove_{plan.snapshot_id}_{item.item_id}"):
                # Retirement removes the purchase. Keep any separate service
                # charge or missing service quote on the same line.
                for key in retired:
                    if lines[key].recurring_cents == 0:
                        del lines[key]
                    else:
                        lines[key] = replace(lines[key], one_time_cents=0)
            continue
        try:
            forecast = plan_replacement(plan, item, review, today, acquired_year)
        except ValueError as error:
            st.caption(f"{item.item_id} · {error}")
            continue
        forecasts[forecast.lines[0].expense_id] = forecast
        changes = {(line.expense_id, line.year): line for line in forecast.lines}
        if forecast.lines in offered or all(lines.get(key) == line for key, line in changes.items()):
            continue
        updating = any(key in lines for key in changes)
        verb = "Update" if updating else "Include"
        schedule = "keep schedule" if updating else f"plan in {forecast.year}"
        label = (f"{verb} {item.name} ({item.item_id}) · {review.priority} · "
                 f"{dollars(item.replacement_cost_cents)} · {forecast.date_source} "
                 f"{forecast.forecast_date} · {schedule}")
        key = f"include_{plan.snapshot_id}_{item.item_id}_{item.revision}_{review.review_id}"
        if st.checkbox(label, key=key, help=review.reason):
            lines.update(changes)
            versions[item.item_id] = forecast.version
    return replace(plan, lines=tuple(lines.values())), versions, forecasts, issued


def _describe(line):
    """Use the same amounts and IT rationale in both schedule comparisons."""
    if not line:
        return "—"
    return (f"{line.source_id} · {line.bucket.capitalize()} · {dollars(line.one_time_cents)} once"
            f" · {dollars(line.recurring_cents, incomplete=line.partial_recurring)} recurring"
            f" · {line.priority} · {line.reason}")


def _review_carry(plan: PlanRevision, carry: CarryForward, changes) -> CarryForward:
    """Offer each changed schedule once, including any linked reserve and purchase."""
    selected = set()
    with st.expander(f"Review changes from {carry.source_year}", icon=":material/compare_arrows:",
                     expanded=True):
        st.caption("Check the expenses to use in this preview. Saving replaces their entire "
                   "schedule. Unchecked expenses keep their current values.")
        for expense_id, current, incoming, conflict in changes:
            action = "Remove" if not incoming else "Update" if current else "Add"
            item_id = (incoming or current)[0].source_id
            # A changed bill can invalidate a previous check even when the source
            # plan itself has not been saved again.
            token = sha256(repr(incoming).encode()).hexdigest()[:16]
            key = f"carry_change_{plan.plan_id}_{plan.snapshot_id}_{expense_id}_{token}"
            if st.checkbox(f"{action} {item_id} · {expense_id}", key=key):
                selected.add(expense_id)
            if conflict:
                st.warning(f"IT also edited this expense in {plan.year}. Applying this change "
                           "will replace those edits.")
            old = {line.year: line for line in current}
            new = {line.year: line for line in incoming}
            st.table([{"Year": str(year), "In this plan": _describe(old.get(year)),
                       f"From {carry.source_year}": _describe(new.get(year))}
                      for year in sorted(old.keys() | new.keys())],
                     hide_index=True, alt=f"Current and proposed schedules for {item_id}.")
    return replace(carry, selected=frozenset(selected))


def edit_selections(store: Storage, plan: PlanRevision, carry: CarryForward | None = None):
    """Build an unsaved plan with the equipment and source data to recheck.

    If any scheduling choice is invalid, return None in place of the plan
    so a partially applied set of decisions cannot be saved.
    """
    st.subheader("Expenses and timing", icon=":material/tune:")
    st.caption("Fund puts the purchase in this year's planned total. Defer moves it to a later "
               "year. Reserve also includes it in this year's upper scenario. Billing dates stay fixed.")
    changes = list(carry.changes(plan.lines)) if carry else []
    offered = {incoming for _, _, incoming, _ in changes}
    if carry and changes:
        carry = _review_carry(plan, carry, changes)
        if carry.selected:
            plan = replace(plan, lines=carry.apply(plan.lines))
    plan, acquired, deferred, versions = _include_registers(store, plan, offered)
    with st.expander("Equipment replacements", expanded=True, icon=":material/devices:"):
        plan, equipment_versions, forecasts, issued = _include_equipment(store, plan, offered)
        versions.update(equipment_versions)
    preview = plan
    valid = True
    expenses = {}
    # One decision controls all linked years, including an earlier reserve
    # and the later purchase it covers.
    for line in sorted(plan.lines, key=lambda line: line.year):
        if line.year >= plan.year:
            expenses.setdefault(line.expense_id, []).append(line)
    for expense_id, lines in expenses.items():
        key = f"decision_{plan.snapshot_id}_{expense_id}"
        purchases = [line for line in lines if line.has_purchase]
        actions: dict[str, Literal["forecast", "required", "planned", "defer", "reserve"] | None] = {
            "Keep schedule": None,
        }
        source_id = lines[0].source_id
        # The original order already accounts for the device in its acquisition year.
        can_fund = issued.get(source_id, 0) < plan.year
        forecast = forecasts.get(expense_id)
        if forecast and purchases and forecast.year != purchases[-1].year:
            actions[f"Use {forecast.date_source} {forecast.forecast_date} → {forecast.year}"] = "forecast"
        if can_fund and (any(line.year == plan.year for line in lines) or
                         (purchases and expense_id not in acquired)):
            actions.update({"Required": "required", "Fund as planned": "planned"})
        if purchases and expense_id not in acquired and max(plan.year, issued.get(source_id, 0)) < 9999:
            actions["Defer"] = "defer"
            if can_fund:
                actions["Reserve"] = "reserve"
        label = f"{source_id} · {expense_id}"
        row = st.container(horizontal=True, vertical_alignment="center")
        action = actions[row.selectbox(label, list(actions), key=key, disabled=len(actions) == 1, width=320)]
        schedule = " · ".join(f"{line.year} {line.bucket}" for line in lines)
        if forecast:
            schedule += f" · {forecast.date_source} {forecast.forecast_date}"
        target = None
        if action == "forecast":
            versions[source_id] = forecast.version
            if forecast.year == plan.year:
                action = "planned"
            else:
                action = "reserve" if any(p.bucket == "contingency" for p in purchases) else "defer"
                target = forecast.year
        elif action in ("defer", "reserve"):
            earliest = max(plan.year, issued.get(source_id, 0)) + 1
            default = next((line.year for line in purchases if line.year > plan.year), plan.year + 1)
            target = row.number_input(f"Purchase year for {expense_id}", min_value=earliest,
                                      max_value=9999, value=max(earliest, default), key=f"year_{key}", width=208)
        row.caption(schedule)
        try:
            if action:
                preview = revise_expense(preview, expense_id, action, target)
            if expense_id in deferred:
                preview = _refresh_deferred(preview, *deferred[expense_id], rescheduling=bool(action))
        except ValueError as error:
            st.error(f"{label} — {error}")
            valid = False
    return (preview if valid else None), versions, carry


def save_revision(store: Storage, preview: PlanRevision, versions, carry=None) -> None:
    """Save only while the plan, register records and latest reviews are still current."""
    try:
        saved = store.save_revision(preview, expected_sources=versions, carry=carry)
    except StaleRevisionError as error:
        st.warning(f"Nothing was saved. Refresh and review the latest revision. {error}")
    else:
        if saved.state == "draft":
            st.success(f"Draft saved for {saved.year}. Submit when ready for Finance.")
        elif saved.state == "submitted":
            st.session_state.handoff_year = str(saved.year)
            jump("assetlogic")
        else:
            st.success(f"Changes saved under revision {saved.revision}. Finance can refresh to see them.")


def _amount(summary: PlanSummary, field: str) -> str:
    """Distinguish a pending cap from a known amount with outstanding quotes."""
    value = getattr(summary, field)
    if value is None:
        return "Awaiting cap"
    return dollars(value, incomplete=field in summary.incomplete_fields)


@st.dialog("The plan changed", dismissible=False)
def changed_submission(displayed: PlanRevision, latest: PlanRevision, proposed: int | None) -> None:
    """Compare the refreshed plan with what Finance saw, without reusing the stale cap."""
    if latest.state == "submitted":
        st.warning("Nothing was saved. IT updated this plan while you were reviewing it.")
        if proposed is not None:
            st.write(f"Check the new figures against your proposed cap of {dollars(proposed)}. "
                     "Review the expenses, then enter a cap again.")
        else:
            st.write("Review the latest expenses before entering a valid cap.")
        before = summarize_plan(displayed.lines, displayed.year, proposed)
        after = summarize_plan(latest.lines, latest.year, proposed)
        st.table([
            {"Measure": name, "You reviewed": _amount(before, field), "Latest": _amount(after, field)}
            for name, field in (
                ("Required", "required_cents"), ("Planned", "planned_cents"),
                ("With contingencies", "upper_cents"), ("Balance", "balance_cents"),
                ("Upper gap", "upper_gap_cents"),
            )
        ], hide_index=True, alt="Earlier and refreshed plan totals compared against the unsaved spending cap.")
        if before == after:
            st.caption("The totals match. Check the updated line items and reasons before deciding.")
    else:
        st.warning("Nothing was saved. This plan already has a Finance response.")
        st.write("The latest decision is now on screen. Your entry did not replace it.")
    if st.button("Review latest plan", key="review_changes", type="primary"):
        st.rerun()


def show_finance_overview(plans: tuple[PlanRevision, ...], pending: list[str]) -> None:
    """Put pending years first and distinguish each current plan from earlier caps."""
    status = "Awaiting a cap for " + ", ".join(pending) if pending else "No requests awaiting a cap"
    with st.expander(f"Finance overview · {status}", expanded=not pending,
                     icon=":material/account_balance:"):
        if pending:
            st.markdown("Choose a pending **Plan year** and open **Latest** to return a cap.")
        else:
            st.markdown("**All caught up.** Once IT submits a plan, select **Refresh** to review it and return a cap.")
        rows = []
        seen = set()
        for plan in plans:
            summary = summarize_plan(plan.lines, plan.year, plan.cap_cents)
            if plan.year in seen:
                label = "Previous cap"
            elif plan.state == "submitted":
                label = "Awaiting cap"
            else:
                label = "Revised by IT" if plan.state == "revised" else "Cap returned"
            seen.add(plan.year)
            rows.append({
                "Year": str(plan.year), "Revision": str(plan.revision) if plan.revision else "None yet",
                "Status": label,
                "Planned": _amount(summary, "planned_cents"),
                "Cap": dollars(plan.cap_cents) if plan.cap_cents is not None else "Pending",
                "Balance": _amount(summary, "balance_cents"),
            })
        st.dataframe(rows, hide_index=True,
                     alt="Pending requests, current planned costs, returned caps and balances by year.")
        st.markdown("Choose a **Plan year** to review or export. **View history** shows earlier snapshots when available.")


def _compare(original: PlanRevision, summary: PlanSummary, plan: PlanRevision, label: str):
    """Compare annual totals and show line changes across all scheduled years."""
    before = summarize_plan(original.lines, original.year, original.cap_cents)
    if original.state in ("draft", "submitted"):
        start = "Saved draft" if original.state == "draft" else "Submitted plan"
        st.subheader(f"Comparison with the {start.lower()}")
    else:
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
    ], hide_index=True, alt="Annual costs, available balance and gaps compared with the submission.")

    def schedule(snapshot):
        return {(line.expense_id, line.year): line for line in snapshot.lines}

    old, new = schedule(original), schedule(plan)
    changes = []
    # Include removed years as well as new ones when a purchase moves.
    for key in sorted(old.keys() | new.keys()):
        if old.get(key) != new.get(key):
            expense, year = key
            changes.append({"Expense": expense, "Year": str(year), start: _describe(old.get(key)),
                            label: _describe(new.get(key))})
    if changes:
        st.table(changes, hide_index=True, alt="Expenses that changed, including IT priority and reason.")
    else:
        st.caption("The schedule matches the original submission.")


def show_plan(plan: PlanRevision, *, editing: bool, superseded: bool = False) -> PlanSummary:
    """Show annual figures first so decisions can sit directly beneath the totals."""
    summary = summarize_plan(plan.lines, plan.year, plan.cap_cents)
    if editing:
        st.subheader("Unsaved preview", anchor="plan-actions", icon=":material/preview:")
    if summary.unpriced_count:
        st.warning(f"Items with pending quotes: {summary.unpriced_count}. "
                   "Incomplete figures include known amounts only.")
    amount_cards(
        ("Required", _amount(summary, "required_cents")),
        ("Planned", _amount(summary, "planned_cents")),
        ("With contingencies", _amount(summary, "upper_cents")),
    )
    with st.container(gap="xsmall"):
        if plan.cap_cents is not None:
            st.text(f"Balance after planned costs: {_amount(summary, 'balance_cents')}"
                    f"    |    Gap with contingencies: {_amount(summary, 'upper_gap_cents')}")
            st.text(f"Required gap: {_amount(summary, 'required_gap_cents')}"
                    f"    |    Planned gap: {_amount(summary, 'planned_gap_cents')}")
        st.text(f"Critical required: {_amount(summary, 'critical_required_cents')}")
    # A superseded submission can no longer receive a cap or require action.
    issues = () if superseded else unresolved_critical(plan, summary)
    if issues:
        st.warning("\n\n".join(issues), title="Unresolved Critical work", icon=":material/warning:")
    return summary


def show_schedule(plan: PlanRevision, original: PlanRevision, summary: PlanSummary, *, editing: bool):
    """Show the same calculated totals in comparisons and keep every linked year visible."""
    if editing or plan.state == "revised":
        _compare(original, summary, plan, "Preview" if editing else "IT update")
    for year in sorted({plan.year} | {line.year for line in plan.lines}):
        st.subheader(f"{year} expenses")
        rows = [
            {"Item": line.source_id, "Expense": line.expense_id, "Category": line.bucket.capitalize(),
             "Priority": line.priority, "IT reason": line.reason,
             "One-time": dollars(line.one_time_cents),
             "Recurring": dollars(line.recurring_cents, incomplete=line.partial_recurring)}
            for line in plan.lines if line.year == year
        ]
        if rows:
            st.table(rows, hide_index=True, border="horizontal",
                     alt=f"{year} costs and IT rationale for each scheduled expense.")
        else:
            st.caption("No expenses scheduled.")
