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
from views.annual_plan import edit_selections, save_revision, select_revision, select_year, show_plan
from views.backup import backup_panel
from views.dashboard import priority_queue
from views.equipment import equipment_register
from money import dollars, parse_dollars
from views.reviews import review_register


def return_cap(store: Storage, displayed: PlanRevision, key: str) -> None:
    """Validate the cap and apply it to the submission Finance reviewed."""
    # A blank leaves the submission pending. Zero is a valid spending limit.
    amount = st.session_state[key + "_amount"].strip()
    if not amount:
        st.error("Enter a spending cap. Use 0 for a zero cap.")
        return
    try:
        cents = parse_dollars(amount)
    except ValueError as error:
        st.error(str(error))
        return
    try:
        store.return_cap(displayed.plan_id, displayed.revision, cents,
                         st.session_state[key + "_reason"])
    except StaleRevisionError:
        st.warning("This submission changed. Nothing was saved. Refresh and review the latest plan.")
    except ValueError:
        st.error("That cap is too large to store. Enter a smaller amount.")


def finance_form(store: Storage, plan: PlanRevision) -> None:
    """Collect a spending limit and optional reason for one pending revision."""
    # Isolate unsaved values when Finance switches years or receives a new submission.
    key = f"cap_{plan.plan_id}_{plan.revision}"
    with st.form(key, enter_to_submit=False):
        st.subheader("Return a spending cap to IT")
        st.text_input("Spending cap (USD)", placeholder="2,500.00", max_chars=32,
                      key=key + "_amount")
        st.text_input("Reason (optional)", key=key + "_reason")
        st.form_submit_button("Return cap", key="return_cap", type="primary",
                              on_click=return_cap, args=(store, plan, key))


def submit(store: Storage, displayed: PlanRevision) -> None:
    """Submit the displayed IT snapshot for a new Finance decision."""
    try:
        store.submit_plan(displayed)
    except StaleRevisionError as error:
        st.warning(f"Nothing was submitted. {error}")


def main():
    """Render the selected view and restrict plan edits to the latest revision."""
    st.set_page_config(page_title="AssetLogic", layout="wide")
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
    title, roles, actions = st.columns([3, 2, 1], vertical_alignment="center")
    title.title("AssetLogic")
    role = roles.radio("Demo role", ["IT", "Finance"], horizontal=True)
    # A button click reruns the page. Always reread SQLite below, including on Refresh.
    actions.button("Refresh", icon=":material/refresh:", key="refresh")

    if role == "IT":
        registers = {"Subscriptions": "subscription", "Purchase requests": "request"}
        page = st.radio("IT view", ["Priority queue", "Annual plan", "Equipment", *registers,
                                    "Backup & restore"],
                        horizontal=True, key="it_view")
        if page == "Backup & restore":
            backup_panel(store)
            return
        if page == "Priority queue":
            priority_queue(store)
            return
        if page == "Equipment":
            equipment_register(store)
            return
        if page in registers:
            review_register(store, registers[page])
            return

    # IT and Finance share the same revision selector, figures and comparison.
    plan_id = select_year(store, role)
    if plan_id is None:
        return
    plan, original, latest = select_revision(store, plan_id, role)
    if plan is None:
        st.info("This plan is unavailable. Refresh to reload the list of years.")
        return

    st.header(f"{plan.year} annual plan")
    st.caption(f"{plan.plan_id} · Revision {plan.revision} · {plan.state.capitalize()}")
    if plan.submitted_at:
        stamp = datetime.fromisoformat(plan.submitted_at)
        action = "Revised" if plan.state == "revised" else "Submitted"
        st.caption(f"{action} by IT on {stamp:%Y-%m-%d at %H:%M:%S} UTC")
    if plan.state == "submitted":
        st.success("Submitted to Finance. Awaiting a spending cap.")
    elif plan.cap_cents is not None:
        st.info(f"Finance returned a cap of {dollars(plan.cap_cents)} for revision {original.revision}.")
        if plan.returned_at:
            stamp = datetime.fromisoformat(plan.returned_at)
            st.caption(f"Returned by Finance on {stamp:%Y-%m-%d at %H:%M:%S} UTC")
        if plan.cap_reason:
            st.text(f"Finance reason: {plan.cap_reason}")

    if not latest:
        st.caption("Read-only history. Select Latest to return to the current plan.")
    draft = plan.state == "draft"
    if draft:
        st.info("IT draft. Choose Edit draft to add expenses. Finance sees the plan after submission.")
    editing = (latest and role == "IT" and plan.state in ("draft", "returned", "revised")
               and st.toggle("Edit draft" if draft else "Revise selections", key=f"revise_{plan.revision}"))
    # Rebuild the preview on each rerun. Bind its lines and equipment versions
    # to the save button so IT saves exactly what was displayed.
    preview = plan
    if editing:
        preview, versions = edit_selections(store, plan)
        if preview is None:
            return
    show_plan(preview, original, editing=editing)

    if role == "Finance":
        st.download_button(
            f"Download revision {plan.revision} CSV", data=export_plan_csv(plan),
            file_name=f"{plan.plan_id}-r{plan.revision}-{plan.state}.csv",
            mime="text/csv", on_click="ignore",
            help=f"Includes all scheduled years. Totals and gaps cover {plan.year} only.",
        )

    if not latest:
        return
    if editing:
        if not draft:
            st.caption("Saving shares the revised schedule with Finance under the existing cap.")
        st.button("Save draft" if draft else "Save revision", key="save_revision",
                  type="primary", disabled=preview == plan,
                  on_click=save_revision, args=(store, preview, versions))
    elif role == "Finance":
        if plan.state == "submitted":
            finance_form(store, plan)
        else:
            st.caption("Waiting for IT to submit a new revision. Select Refresh to check again.")
    elif plan.state in ("draft", "returned", "revised"):
        st.caption("Submit these figures as a new dated revision. Finance will set a new cap.")
        st.button(f"Submit {plan.year} plan", key="submit", type="primary",
                  on_click=submit, args=(store, plan))


if __name__ == "__main__":
    main()
