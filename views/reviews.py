"""Shared dated IT reviews for equipment, subscriptions and purchase requests."""

from uuid import uuid4

import streamlit as st

from planning import PRIORITIES, Item, Review
from storage import Storage
from views.purchase import purchase_panel
from views.subscription import subscription_panel


def _save_review(store, item, count, prefix):
    """Append an IT review and apply any purchase decision in the same transaction."""
    state = st.session_state
    reviewed_on = state[prefix + "date"]
    deadline = state[prefix + "deadline"]
    priority = state[prefix + "priority"]
    if not reviewed_on or not deadline or not priority:
        st.error("Select a review date, priority and decision deadline.")
        return
    details = {name: state[prefix + name].strip()
               for name in ("reviewer", "reason", "owner", "next_action")}
    if not all(details.values()):
        st.error("Enter the reviewer, technical reason, owner and next action.")
        return
    try:
        review = Review(
            review_id=uuid4().hex, item_id=item.item_id, reviewed_on=reviewed_on.isoformat(),
            priority=priority, deadline=deadline.isoformat(), **details,
            request_decision=state.get(prefix + "decision"),
        )
        # The count guards against intervening reviews. A purchase decision
        # also depends on the version of the order the reviewer saw.
        store.add_review(review, expected_count=count, expected_revision=item.revision)
    except ValueError as error:
        st.error(str(error))
        return
    st.success(f"Saved the {review.reviewed_on} review for {item.item_id}.")


def _assessment(review: Review):
    if review.request_decision:
        st.text(f"Request decision: {review.request_decision}")
    st.text(f"{review.reviewed_on} · {review.reviewer} · {review.priority} — {review.reason}")
    st.text(f"Owner: {review.owner or 'Not recorded'}     Deadline: {review.deadline or 'Not recorded'}")
    st.text(f"Next action: {review.next_action or 'Not recorded'}")


def review_panel(store: Storage, item: Item, reviews: tuple[Review, ...], decisions=()):
    """Display the latest assessment first and offer a new review unless retired.

    Supply reviews oldest first, with ties in insertion order. The purchase
    register supplies the allowed status changes through decisions.
    """
    st.subheader("IT reviews")
    if reviews:
        with st.container(border=True):
            st.markdown("**Latest assessment**")
            _assessment(reviews[-1])
        if len(reviews) > 1:
            with st.expander(f"Previous decisions ({len(reviews) - 1})"):
                for review in reversed(reviews[:-1]):
                    with st.container(border=True):
                        _assessment(review)
    else:
        st.caption("No reviews recorded.")

    if item.lifecycle_status == "Retired":
        return
    # New keys after an append clear the form without clearing invalid inputs.
    prefix = f"review_{item.item_id}_{len(reviews)}_"
    if item.record_type == "request":
        prefix += f"{item.revision}_"
    with st.expander("Add IT review", expanded=not reviews):
        with st.form(prefix + "form", enter_to_submit=False):
            if decisions:
                st.selectbox("Request decision", decisions, index=None, placeholder="Keep current status",
                             key=prefix + "decision")
            when, reviewer, priority = st.columns(3)
            when.date_input("Review date", key=prefix + "date", format="YYYY-MM-DD")
            reviewer.text_input("Reviewer", key=prefix + "reviewer")
            priority.selectbox("Priority", PRIORITIES, index=None, key=prefix + "priority")
            st.text_area("Technical reason", key=prefix + "reason")
            owner, action, deadline = st.columns([1, 2, 1])
            owner.text_input("Owner", key=prefix + "owner")
            action.text_input("Next action", key=prefix + "next_action")
            deadline.date_input("Decision deadline", value=None, key=prefix + "deadline",
                                format="YYYY-MM-DD")
            st.form_submit_button("Save review", type="primary", key=prefix + "save",
                                  on_click=_save_review,
                                  args=(store, item, len(reviews), prefix))


def _add_record(store, record_type):
    """Create and select the item before collecting its type-specific details."""
    record_id = st.session_state[record_type + "_id"].strip()
    name = st.session_state[record_type + "_name"].strip()
    try:
        store.add_item(Item(record_id, name, record_type=record_type))
    except ValueError as error:
        st.error(str(error))
        return
    st.session_state[record_type + "_selected"] = record_id
    st.success(f"Added {record_id}. You can now record an IT review.")


def review_register(store: Storage, record_type: str):
    """Keep record identity and IT review history shared across registers."""
    label = {"subscription": "subscription", "request": "purchase request"}[record_type]
    st.header(f"{label.capitalize()} reviews")
    items = {item.item_id: item for item in store.list_items(record_type=record_type)}
    with st.expander(f"Add {label}", expanded=not items):
        with st.form(record_type + "_record", enter_to_submit=False, clear_on_submit=True):
            st.caption("Create a record for IT review. This does not authorize spending.")
            record_id, name = st.columns(2)
            record_id.text_input("Record ID", key=record_type + "_id")
            name.text_input("Name", key=record_type + "_name")
            st.form_submit_button("Add record", key="add_record", on_click=_add_record,
                                  args=(store, record_type))
    if items:
        selected = st.selectbox(f"Open {label}", list(items), key=record_type + "_selected")
        st.subheader(items[selected].name)
        decisions = ()
        if record_type == "subscription":
            subscription_panel(store, items[selected])
        else:
            decisions = purchase_panel(store, items[selected])
        review_panel(store, items[selected], store.list_reviews(selected), decisions)
