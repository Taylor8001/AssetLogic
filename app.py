"""Route Streamlit reruns through the IT registers and Finance plan review.

The demo role controls navigation. Both views read the same SQLite database.
Callbacks receive the record displayed when the user opened the form so
storage can reject a save if another session has since changed that record.
"""

from datetime import datetime

import streamlit as st

from planning import PlanRevision
from plan_csv import export_plan_csv
from storage import StaleRevisionError, Storage
from views.annual_plan import (
    changed_submission, edit_selections, save_revision, select_revision, select_year,
    show_plan, show_schedule,
)
from views.backup import backup_panel
from views.dashboard import priority_queue
from views.equipment import equipment_register
from views.navigation import (
    IT_VIEWS, REGISTERS, finish_page, form_actions, guard_plan, jump, navigation_style,
)
from money import dollars, parse_dollars
from views.reviews import review_register


def return_cap(store: Storage, displayed: PlanRevision, key: str) -> None:
    """Return a cap only for the exact submission Finance has reviewed."""
    # A blank leaves the submission pending. Zero is a valid spending limit.
    amount = st.session_state[key + "_amount"].strip()
    cents = None
    try:
        if not amount:
            raise ValueError("Enter a spending cap. Use 0 for a zero cap.")
        cents = parse_dollars(amount)
        revision = store.return_cap(displayed, cents, st.session_state[key + "_reason"])
    except ValueError as error:
        # Even a blank or invalid entry triggers a refresh. If the plan also
        # changed, show that fact before asking for a new amount.
        if not isinstance(error, StaleRevisionError):
            if store.get_plan(displayed.plan_id) == displayed:
                st.error(str(error) if cents is None else "That cap is too large to store. Enter a smaller amount.")
                return
            cents = None
        st.session_state.pop(key + "_amount", None)
        st.session_state.pop(key + "_reason", None)
        st.session_state.changed_submission = (displayed, cents)
    else:
        st.success(f"Returned {dollars(cents)} for {displayed.plan_id} revision {revision}. "
                   "Switch to IT and refresh the plan to review it.")


def finance_form(store: Storage, plan: PlanRevision) -> None:
    """Collect a spending limit and optional reason for one pending submission."""
    # Isolate unsaved values when Finance switches years or receives a new submission.
    key = f"cap_{plan.plan_id}_{plan.snapshot_id}"
    with st.form(key, enter_to_submit=False):
        st.subheader("Return a spending cap to IT", icon=":material/payments:")
        st.text_input("Spending cap (USD, required)", placeholder="2,500.00", max_chars=32,
                      key=key + "_amount")
        st.text_input("Reason (optional)", key=key + "_reason")
        st.caption("We check for IT edits before saving. Returning a cap advances this year's revision.")
        form_actions("Return cap", "return_cap", return_cap, (store, plan, key), prefix=key + "_")


def submit(store: Storage, displayed: PlanRevision) -> None:
    """Submit the displayed IT snapshot for a new Finance decision."""
    try:
        store.submit_plan(displayed)
    except StaleRevisionError as error:
        st.warning(f"Nothing was submitted. {error}")
    else:
        st.session_state.handoff_year = str(displayed.year)


def discard_plan(key: str) -> None:
    """Close the editor so its unsaved widgets are discarded on this rerun."""
    st.session_state[key] = False
    jump("assetlogic")


def confirm_submission(plan: PlanRevision) -> bool:
    """Ask for confirmation before sending a schedule with no current-year costs."""
    if any(line.year == plan.year for line in plan.lines):
        return True
    st.warning(f"No expenses are scheduled for {plan.year}.")
    return st.checkbox(f"Submit an empty {plan.year} plan for review",
                       key=f"empty_{plan.plan_id}_{plan.snapshot_id}")


def submission_controls(store: Storage, plan: PlanRevision) -> None:
    """Distinguish submitting a plan from sharing a revision under an existing cap."""
    revised = plan.state == "revised"
    if revised:
        st.caption("Finance can already see this revision. Request another cap only if the limit must change.")
    else:
        st.caption("Submit these figures for a new spending cap. The revision advances when Finance responds.")
    if not confirm_submission(plan):
        return
    st.button(f"Request a new {plan.year} cap" if revised else f"Submit {plan.year} plan",
              key="submit", type="secondary" if revised else "primary", icon=":material/send:",
              on_click=submit, args=(store, plan))


def main():
    """Render the selected view and restrict plan edits to the latest revision."""
    st.set_page_config(page_title="AssetLogic", page_icon=":material/layers:", layout="wide")
    navigation_style()
    store = Storage()
    # A restore can reuse IDs and revision numbers from a different dataset.
    # Discard stale widget values before any form reads them.
    if st.session_state.get("db_generation", store.generation) != store.generation:
        st.session_state.clear()
        st.warning("The database was restored. Previous forms were cleared. Reopen the record before editing.")
    st.session_state.db_generation = store.generation
    recovery = st.session_state.pop("recovery_path", None)
    if recovery:
        st.success("Backup restored. Your previous records are available in this recovery file.")
        st.code(recovery, language=None)
    # Guard callbacks run before the script. Recompute the guard every run so
    # successful saves, stale revisions and restores cannot leave a stuck editor.
    st.session_state.pop("unsaved_plan", None)
    with st.container(horizontal=True, vertical_alignment="bottom"):
        st.title("AssetLogic", anchor="assetlogic", icon=":material/layers:")
        role = st.segmented_control("Demo role", ["IT", "Finance"], required=True, default="IT",
                                    key="demo_role", on_change=guard_plan, args=("demo_role",))
        # A button click reruns the page. Always reread SQLite below, including on Refresh.
        st.button("Refresh", icon=":material/refresh:", key="refresh")

    if role == "IT":
        page = st.segmented_control("IT view", IT_VIEWS, required=True, key="it_view", wrap=True,
                                    default="Priority queue", width="stretch", label_visibility="collapsed",
                                    persist_state="session", on_change=guard_plan, args=("it_view",))
        if page == "Backup & restore":
            backup_panel(store)
            return
        if page == "Priority queue":
            priority_queue(store)
            return
        if page == "Equipment":
            equipment_register(store)
            return
        if page in REGISTERS:
            review_register(store, REGISTERS[page])
            return

    # IT and Finance share the same revision selector, figures and comparison.
    controls = st.container(horizontal=True, vertical_alignment="bottom")
    plan_id = select_year(store, role, controls)
    if plan_id is None:
        return
    plan, original, latest = select_revision(store, plan_id, role, controls)
    if plan is None or original is None:
        st.info("This plan is unavailable. Refresh to reload the list of years.")
        return

    if role == "Finance":
        stale = st.session_state.pop("changed_submission", None)
        if stale:
            displayed, proposed = stale
            changed_submission(displayed, plan, proposed)
        revision = f"r{plan.revision}" if plan.revision else "unassigned"
        with controls:
            st.download_button(
                "Download plan CSV", data=export_plan_csv(plan),
                icon=":material/download:",
                file_name=f"{plan.plan_id}-{revision}-{plan.state}-s{plan.snapshot_id}.csv",
                mime="text/csv", on_click="ignore",
                help=f"Includes all scheduled years. Totals and gaps cover {plan.year} only.",
            )

    # Keep the Finance decision beside the totals on a laptop. Streamlit
    # stacks the two columns on narrow screens.
    if role == "Finance" and latest and plan.state == "submitted":
        overview, decision = st.columns([3, 2], gap="medium")
        with overview:
            plan_status(plan, original, role, latest)
            summary = show_plan(plan, editing=False)
        with decision:
            finance_form(store, plan)
        show_schedule(plan, original, summary, editing=False)
        return

    plan_status(plan, original, role, latest)
    plan_details(store, plan, original, latest, role)


def plan_status(plan: PlanRevision, original: PlanRevision, role: str, latest: bool) -> None:
    """Identify the exact snapshot, submission and any Finance response."""
    superseded = plan.state == "submitted" and not latest
    status = "Superseded" if superseded else plan.state.capitalize()
    revision = f"Revision {plan.revision}" if plan.revision else "No revision yet"
    with st.container(horizontal=True, vertical_alignment="center"):
        st.header(f"{plan.year} annual plan", icon=":material/calendar_month:", width="content")
        st.caption(f"{plan.plan_id} · {revision} · {status}", width="content")
    with st.container(horizontal=True, gap="medium"):
        if plan.submitted_at:
            stamp = datetime.fromisoformat(plan.submitted_at)
            action = "Revised" if plan.state == "revised" else "Submitted"
            st.caption(f"{action} by IT on {stamp:%Y-%m-%d at %H:%M:%S} UTC", width="content")
        if plan.returned_at:
            stamp = datetime.fromisoformat(plan.returned_at)
            st.caption(f"Returned by Finance on {stamp:%Y-%m-%d at %H:%M:%S} UTC", width="content")
    if superseded:
        st.info("IT replaced this submission before a cap was returned. Its figures and CSV "
                "show what was originally submitted.")
    elif plan.state == "submitted":
        st.success("Submitted to Finance. Awaiting a spending cap. " +
                   ("Switch to Finance to review it." if role == "IT" else "Review the totals before returning a cap."))
    elif plan.cap_cents is not None:
        with st.container(gap="xsmall"):
            st.info(f"Finance returned a cap of {dollars(plan.cap_cents)} for revision {original.revision}.",
                    icon=":material/account_balance_wallet:")
            if plan.cap_reason:
                st.text(f"Finance reason: {plan.cap_reason}")


def plan_details(store: Storage, plan: PlanRevision, original: PlanRevision, latest: bool, role: str):
    """Show a saved plan or an editable preview and the actions for this role."""
    if not latest:
        st.caption("Read-only history. Select Latest to return to the current plan.")
    draft = plan.state == "draft"
    if draft:
        st.info("IT draft. Choose Edit draft to add expenses. Finance sees the plan after submission.")
    pending = plan.state == "submitted"
    # Finance can return a cap on this same snapshot. Never carry an open
    # correction into a different workflow under the newly returned cap.
    edit_key = f"amend_{plan.snapshot_id}" if pending else f"revise_{plan.snapshot_id}"
    if draft:
        edit_label, save_label = "Edit draft", "Save draft"
    elif pending:
        edit_label, save_label = "Edit submission", "Resubmit to Finance"
    else:
        edit_label, save_label = "Revise selections", "Save changes"
    editable = latest and role == "IT" and plan.allows_changes
    editing = editable and st.toggle(edit_label, key=edit_key, on_change=guard_plan, args=(edit_key,))
    carry = store.carry_review(plan) if editable else None
    if not editing and carry and any(carry.changes(plan.lines)):
        st.info(f"Costs carried from {carry.source_year} have changed. "
                f"Open {edit_label} to review them. Your saved figures are unchanged.")
    # Rebuild the preview on each rerun. Bind its lines and equipment versions
    # to the save button so IT saves exactly what was displayed.
    preview = plan
    versions = {}
    if editing:
        if pending:
            st.caption("Finance sees the saved submission until you resubmit. "
                       "The previous figures stay in history and the revision stays the same.")
        preview, versions, carry = edit_selections(store, plan, carry)
        if preview != plan:
            st.session_state.unsaved_plan = {
                "demo_role": "IT", "it_view": "Annual plan", "plan_year": str(plan.year),
                "plan_history": "Latest", edit_key: True,
            }
            st.markdown("**Unsaved changes** · Save or discard before leaving this plan.")
        if preview is None:
            st.subheader("Fix the selection above or discard your changes", anchor="plan-actions")
            st.button("Discard changes", on_click=discard_plan, args=(edit_key,))
            return
    summary = show_plan(preview, editing=editing, superseded=pending and not latest)

    if editing:
        if not draft and not pending:
            st.caption("Saving shares the revised schedule with Finance under the existing cap.")
        ready = preview != plan and (not pending or confirm_submission(preview))
        with st.container(horizontal=True):
            st.button(save_label, key="save_revision", type="primary", disabled=not ready,
                      icon=":material/send:" if pending else ":material/save:",
                      on_click=save_revision, args=(store, preview, versions, carry))
            st.button("Discard changes" if preview != plan else "Cancel", key="discard_plan",
                      on_click=discard_plan, args=(edit_key,))
    elif latest and role == "IT" and not pending:
        submission_controls(store, plan)
    show_schedule(preview, original, summary, editing=editing)


if __name__ == "__main__":
    main()
    finish_page()
