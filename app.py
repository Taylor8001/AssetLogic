"""AssetLogic equipment register and annual planning demo."""

from datetime import datetime

import streamlit as st

from planning import PlanRevision
from storage import StaleRevisionError, Storage
from views.annual_plan import edit_selections, save_revision, select_revision, show_plan
from views.dashboard import priority_queue
from views.equipment import equipment_register
from money import dollars, parse_dollars
from views.reviews import review_register


def return_cap(store: Storage, displayed: PlanRevision, key: str) -> None:
    # Only the form callback writes. Bind the ID and revision before the rerun.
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
    key = f"cap_{plan.plan_id}_{plan.revision}"
    with st.form(key, enter_to_submit=False):
        st.subheader("Return a spending cap to IT")
        st.text_input("Spending cap (USD)", placeholder="2,500.00", max_chars=32,
                      key=key + "_amount")
        st.text_input("Reason (optional)", key=key + "_reason")
        st.form_submit_button("Return cap", key="return_cap", type="primary",
                              on_click=return_cap, args=(store, plan, key))


def submit(store: Storage, displayed: PlanRevision) -> None:
    # Streamlit binds callback arguments when the button is rendered.
    try:
        store.submit_plan(displayed)
    except StaleRevisionError as error:
        st.warning(f"Nothing was submitted. {error}")


def main():
    st.set_page_config(page_title="AssetLogic", layout="wide")
    title, roles, actions = st.columns([3, 2, 1], vertical_alignment="center")
    title.title("AssetLogic")
    role = roles.radio("Demo role", ["IT", "Finance"], horizontal=True)
    # A button click reruns the page. Always reread SQLite below, including on Refresh.
    actions.button("Refresh", icon=":material/refresh:", key="refresh")

    store = Storage()
    if role == "IT":
        registers = {"Subscriptions": "subscription", "Purchase requests": "request"}
        page = st.radio("IT view", ["Priority queue", "Annual plan", "Equipment", *registers],
                        horizontal=True, key="it_view")
        if page == "Priority queue":
            priority_queue(store)
            return
        if page == "Equipment":
            equipment_register(store)
            return
        if page in registers:
            review_register(store, registers[page])
            return

    plan, original, latest = select_revision(store, "PLAN-2027")
    if plan is None:
        st.info("PLAN-2027 is missing. Check the host database. No demo records were added.")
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
    editing = (latest and role == "IT" and plan.state in ("returned", "revised")
               and st.toggle("Revise selections", key=f"revise_{plan.revision}"))
    preview = edit_selections(store, plan) if editing else plan
    if preview is None:
        return
    show_plan(preview, original, editing=editing)

    if not latest:
        return
    if editing:
        st.caption("Saving shares the revised schedule with Finance under the existing cap.")
        st.button("Save revision", key="save_revision", type="primary", disabled=preview == plan,
                  on_click=save_revision, args=(store, preview))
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
