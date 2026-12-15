"""IT entry and review of a new purchase without a replacement asset."""

from dataclasses import replace
from datetime import date

import streamlit as st

from money import dollars, parse_dollars
from purchases import DECISIONS, FREQUENCIES, KINDS, PurchaseRequest
from views.navigation import form_actions, open_record
from views.summary import amount_cards


def _save_request(store, item, key):
    """Save proposed order details separately from approval and acquisition."""
    def value(field):
        return st.session_state[key + field]

    try:
        item = replace(item, name=value("name").strip(), department=value("department").strip())
        target = value("target")
        price = value("unit").strip()
        fee = value("fee").strip()
        period = value("frequency")
        # With no service a blank fee means zero. For a recurring service
        # it means the quote is still outstanding.
        request = PurchaseRequest(
            item.item_id, value("kind"), value("purpose").strip(), value("quantity"),
            parse_dollars(price) if price else None, target.isoformat() if target else "",
            parse_dollars(fee) if fee else (0 if period == "None" else None), period,
        )
        store.save_request(item, request)
    except ValueError as error:
        st.error(str(error))
    else:
        st.success("Purchase details saved. Open Add IT review to approve, hold or decline this request.")


def _form(store, item, request):
    def money(amount):
        return "" if amount is None else dollars(amount)

    key = f"purchase_{item.item_id}_{item.revision}_"
    with st.form(key + "form", enter_to_submit=False, border=request is None):
        st.caption("Required fields · Purchase name, type, department, purpose, quantity and target date.")
        name, kind, department = st.columns(3)
        name.text_input("Purchase name", item.name, key=key + "name")
        kind.selectbox("Purchase type", KINDS, index=KINDS.index(request.kind) if request else 0,
                       key=key + "kind")
        department.text_input("Department", item.department, key=key + "department")
        st.text_input("Purpose", request.purpose if request else "", key=key + "purpose")
        quantity, unit, target = st.columns(3)
        quantity.number_input("Quantity", 1, value=request.quantity if request else 1,
                              key=key + "quantity")
        unit.text_input("Unit price (USD)", money(request.unit_price_cents) if request else "",
                        key=key + "unit", max_chars=32)
        target.date_input("Target date", date.fromisoformat(request.target_date) if request else None,
                          key=key + "target", format="YYYY-MM-DD")
        fee, frequency = st.columns(2)
        fee.text_input("Service fee per order (USD)", money(request.service_fee_cents) if request else "",
                       key=key + "fee", max_chars=32)
        frequency.selectbox("Service billing", FREQUENCIES, key=key + "frequency",
                            index=FREQUENCIES.index(request.billing_frequency) if request else 0)
        st.caption("Service starts on the target date and bills once per order each period. "
                   "Select None for no service. Leave a pending quote blank or enter 0 for a known zero.")
        form_actions("Save purchase details", "save_request", _save_request,
                     (store, item, key), prefix=key)


def _acquire(store, item, key):
    """Record receipt against the approved revision and issue the linked records."""
    if not st.session_state.get(key + "_confirmed"):
        st.error("Confirm receipt before creating the owned records.")
        return
    day = st.session_state[key]
    try:
        store.acquire_request(item.item_id, item.revision, day.isoformat() if day else "")
    except ValueError as error:
        st.error(str(error))
    else:
        st.success(f"Acquisition recorded for {item.item_id}. Open an issued record below to review it.")


def _acquisition_panel(store, item, request):
    """Offer receipt entry for approved orders and show issued IDs after acquisition."""
    if item.lifecycle_status == "Acquired":
        st.subheader(f"Issued records · {item.purchase_date}")
        for result in store.acquired_items(item.item_id):
            st.text(f"{result.record_type.capitalize()} · {result.item_id} · {result.name}")
            st.button(f"Open {result.item_id}", icon=":material/arrow_forward:",
                      key=f"open_issued_{result.item_id}", on_click=open_record, args=(result,))
        st.caption("The original request carries the order cost in the annual plan.")
    elif item.lifecycle_status == "Approved":
        key = f"acquired_on_{item.item_id}_{item.revision}"
        with st.form(key + "_form", enter_to_submit=False):
            st.subheader("3 · Record acquisition")
            if request.kind == "Equipment":
                st.caption(f"Equipment records to create: {request.quantity}")
            if request.kind != "Equipment" or request.billing_frequency != "None":
                st.caption("One subscription record will cover the order.")
            st.date_input("Acquisition date (required)", date.fromisoformat(request.target_date),
                          key=key, format="YYYY-MM-DD")
            st.caption("Confirm the date received. Service billing starts on this date. "
                       "Existing plan snapshots stay unchanged.")
            st.checkbox(f"I received order {item.item_id} and want to create its records. "
                        "This cannot be undone.", key=key + "_confirmed")
            form_actions("Record acquisition", "acquire_request", _acquire, (store, item, key),
                         fields=(key, key + "_confirmed"))
    else:
        st.caption("Approval and a Finance cap do not create owned equipment.")


def purchase_panel(store, item):
    """Show order costs and return the decisions available to the IT review form.

    Before details are saved, return an empty tuple. Once acquired, the
    receipt date determines the year and service schedule shown here.
    """
    request = store.get_request(item.item_id, item.revision)
    if not request:
        st.subheader("1 · Purchase details")
        st.caption("No replacement is required. Save the details first, then record the IT decision. "
                   "Acquisition becomes available after approval.")
        _form(store, item, None)
        return ()

    st.subheader(f"{item.lifecycle_status} · {request.kind} · {item.department}")
    st.text(f"Purpose: {request.purpose}")
    st.text(f"Target {request.target_date} · {request.quantity} × {dollars(request.unit_price_cents)}"
            f" · Service per order: {dollars(request.service_fee_cents)} ({request.billing_frequency})")
    acquired_on = item.purchase_date if item.lifecycle_status == "Acquired" else None
    year = date.fromisoformat(acquired_on or request.target_date).year
    amount_cards(
        (f"{year} one-time", dollars(request.one_time_cents)),
        (f"{year} recurring", dollars(request.recurring_cents(year, acquired_on))),
    )
    _acquisition_panel(store, item, request)
    decisions = DECISIONS.get(item.lifecycle_status, ())
    if decisions:
        with st.expander("Edit purchase details", icon=":material/edit:"):
            _form(store, item, request)
        st.subheader("2 · Review and decide")
        st.caption("Choose a request decision under Add IT review. Leave it blank for a review only.")
    return decisions
