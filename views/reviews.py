"""Shared dated IT reviews for equipment, subscriptions and purchase requests."""

from uuid import uuid4

import streamlit as st

from planning import PRIORITIES, Item, Review
from storage import Storage
from views.navigation import form_actions, jump, record_heading
from views.purchase import purchase_panel
from views.subscription import subscription_panel


def _save_review(store, item, count, prefix):
    """Append an IT review and apply any purchase decision in the same transaction."""
    state = st.session_state
    decision = state.get(prefix + "decision")
    if decision in ("Approved", "Declined") and not state.get(prefix + "confirmed"):
        st.error("Confirm the final request decision or leave the decision blank for a review only.")
        return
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
            request_decision=decision,
        )
        # The count guards against intervening reviews. A purchase decision
        # also depends on the version of the order the reviewer saw.
        store.add_review(review, expected_count=count, expected_revision=item.revision)
    except ValueError as error:
        st.error(str(error))
        return
    next_step = " Record acquisition when the order arrives." if decision == "Approved" else ""
    st.success(f"Saved the {review.reviewed_on} review for {item.item_id}.{next_step}")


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
    st.subheader("IT reviews", icon=":material/fact_check:")
    if reviews:
        with st.container(border=True, gap="xsmall"):
            st.markdown("**Latest assessment**")
            _assessment(reviews[-1])
        if len(reviews) > 1:
            with st.expander(f"Previous decisions ({len(reviews) - 1})", icon=":material/history:"):
                for review in reversed(reviews[:-1]):
                    with st.container(border=True, gap="xsmall"):
                        _assessment(review)
    else:
        st.caption("No reviews recorded.")

    if item.lifecycle_status == "Retired":
        return
    # New keys after an append clear the form without clearing invalid inputs.
    prefix = f"review_{item.item_id}_{len(reviews)}_"
    # Keep unfinished assessment fields when the first order details are saved.
    # The decision itself only exists once the request is ready for review.
    awaiting_details = item.record_type == "request" and not store.get_request(item.item_id, item.revision)
    title = "Optional assessment before purchase details" if awaiting_details else "Add IT review"
    with st.expander(title, expanded=not reviews and not awaiting_details, icon=":material/add:"):
        with st.form(prefix + "form", enter_to_submit=False, border=False):
            st.caption("All assessment fields are required. Save this review before leaving the record.")
            if decisions:
                st.selectbox("Request decision", decisions, index=None, placeholder="Optional · Keep current status",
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
            if decisions:
                st.checkbox("I confirm that approval or decline is final. Leave unchecked for a hold or review only.",
                            key=prefix + "confirmed")
            form_actions("Save review", prefix + "save", _save_review,
                         (store, item, len(reviews), prefix), prefix=prefix)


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
    st.session_state[record_type + "_id"] = ""
    st.session_state[record_type + "_name"] = ""
    step = ("Save purchase details before making a decision." if record_type == "request"
            else "Enter usage and billing details to save a proposal.")
    st.success(f"Added {record_id}. {step}")
    jump("current-record")


def review_register(store: Storage, record_type: str):
    """Keep record identity and IT review history shared across registers."""
    label = {"subscription": "subscription", "request": "purchase request"}[record_type]
    icon = ":material/subscriptions:" if record_type == "subscription" else ":material/shopping_cart:"
    st.header(f"{label.capitalize()} reviews", icon=icon)
    items = {item.item_id: item for item in store.list_items(record_type=record_type)}
    with st.expander(f"Add {label}", expanded=not items, icon=":material/add:"):
        with st.form(record_type + "_record", enter_to_submit=False, border=False):
            st.caption("Both fields are required. Adding a record does not authorize spending.")
            record_id, name = st.columns(2)
            record_id.text_input("Record ID", key=record_type + "_id")
            name.text_input("Name", key=record_type + "_name")
            form_actions(f"Add {label}", "add_record", _add_record, (store, record_type),
                         fields=(record_type + "_id", record_type + "_name"))
    if items:
        selected = st.selectbox(f"Open {label}", list(items), key=record_type + "_selected",
                                format_func=lambda key: f"{key} · {items[key].name}",
                                persist_state="session")
        record_heading(items[selected])
        decisions = ()
        if record_type == "subscription":
            subscription_panel(store, items[selected])
        else:
            decisions = purchase_panel(store, items[selected])
        review_panel(store, items[selected], store.list_reviews(selected), decisions)
