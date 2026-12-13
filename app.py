"""AssetLogic equipment register and annual planning demo."""

from datetime import datetime

import streamlit as st

from planning import PlanRevision, summarize_plan
from storage import StaleRevisionError, Storage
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
    except StaleRevisionError:
        st.warning("The plan changed. Nothing was submitted. Review the latest revision below.")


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
        page = st.radio("IT view", ["Annual plan", "Equipment", *registers],
                        horizontal=True, key="it_view")
        if page == "Equipment":
            equipment_register(store)
            return
        if page in registers:
            review_register(store, registers[page])
            return

    plan = store.get_plan("PLAN-2027")
    if plan is None:
        st.info("PLAN-2027 is missing. Check the host database. No demo records were added.")
        return

    st.header(f"{plan.year} equipment plan")
    st.caption(f"{plan.plan_id} · Revision {plan.revision} · {plan.state.capitalize()}")
    if plan.submitted_at:
        stamp = datetime.fromisoformat(plan.submitted_at)
        st.caption(f"Submitted by IT on {stamp:%Y-%m-%d at %H:%M:%S} UTC")
    if plan.state == "submitted":
        st.success("Submitted to Finance. Awaiting a spending cap.")
    elif plan.cap_cents is not None:
        st.info(f"Finance returned a cap of {dollars(plan.cap_cents)} for this revision.")
        if plan.returned_at:
            stamp = datetime.fromisoformat(plan.returned_at)
            st.caption(f"Returned by Finance on {stamp:%Y-%m-%d at %H:%M:%S} UTC")
        if plan.cap_reason:
            st.text(f"Finance reason: {plan.cap_reason}")

    summary = summarize_plan(plan.lines, plan.year, plan.cap_cents)
    if summary.unpriced_count:
        st.warning("Some quotes are pending. Totals include known amounts only.")
    required, planned, upper = st.columns(3)
    required.metric("Required", dollars(summary.required_cents))
    planned.metric("Planned", dollars(summary.planned_cents))
    upper.metric("With contingencies", dollars(summary.upper_cents))
    if plan.cap_cents is not None:
        st.text(f"Balance after planned costs: {dollars(summary.balance_cents)}"
                f"    |    Gap with contingencies: {dollars(summary.upper_gap_cents)}")
    st.table([
        {
            "Item": line.source_id,
            "Expense": line.expense_id,
            "Category": line.bucket.capitalize(),
            "Priority": line.priority,
            "IT reason": line.reason,
            "One-time": dollars(line.one_time_cents),
            "Recurring": dollars(line.recurring_cents),
        }
        for line in plan.lines if line.year == plan.year
    ], hide_index=True, border="horizontal")

    if role == "Finance":
        if plan.state == "submitted":
            finance_form(store, plan)
        else:
            st.caption("Waiting for IT to submit a new revision. Select Refresh to check again.")
    elif plan.state in ("draft", "returned"):
        st.caption("Submit these figures as a new dated revision. Finance will set a new cap.")
        st.button(f"Submit {plan.year} plan", key="submit", type="primary",
                  on_click=submit, args=(store, plan))


if __name__ == "__main__":
    main()
