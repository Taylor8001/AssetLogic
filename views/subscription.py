"""IT's subscription usage review, renewal terms and dated billing preview."""

from dataclasses import replace
from datetime import date

import streamlit as st

from money import dollars, parse_dollars
from planning import Item
from purchases import OrderSubscription
from storage import Storage
from subscriptions import Subscription
from views.navigation import form_actions, origin_link
from views.summary import amount_cards


def _save_proposal(store, item, key):
    """Save proposed terms, defaulting the effective date to renewal."""
    def value(field):
        return st.session_state[key + field]

    def iso(field):
        day = value(field)
        return day.isoformat() if day else ""

    try:
        price = value("price").strip()
        item = replace(item, name=value("product").strip(), vendor=value("vendor").strip(),
                       department=value("department").strip())
        proposed = value("proposed")
        if proposed is None:
            if value("action") == "Reduce":
                raise ValueError("Enter the proposed seat count for the reduction.")
            proposed = value("purchased") if value("action") == "Renew" else 0
        terms = Subscription(
            item.item_id, value("purchased"), value("active"), iso("start"), iso("end"),
            value("action"), proposed, parse_dollars(price) if price else None,
            value("period"), iso("renewal"), iso("notice"), iso("effective") or iso("renewal"),
        )
        store.save_subscription(item, terms)
    except ValueError as error:
        st.error(str(error))
    else:
        st.success("Proposal saved. Review the seat count, price and effective date before confirming.")


def _confirm(store, item, terms):
    """Confirm the saved proposal independently of any unsaved form edits."""
    try:
        store.save_subscription(item, replace(terms, confirmed=True))
    except ValueError as error:
        st.error(str(error))
    else:
        st.success(f"Terms confirmed for {terms.effective_date}.")


def _proposal_form(store, item, terms):
    """Reuse the saved price and billing period, but collect fresh usage for a new cycle."""
    key = f"terms_{item.item_id}_{item.revision}_"
    new_cycle = terms is not None and terms.confirmed
    proposal = None if new_cycle else terms
    previous = terms if new_cycle else (terms.history[-1] if terms and terms.history else None)
    fixed_seats = previous.proposed_seats if previous else 0

    def day(field):
        return date.fromisoformat(getattr(proposal, field)) if proposal else None

    with st.form(key + "form", enter_to_submit=False):
        st.caption("Required · Product, vendor, department, purchased and active seats, usage dates, "
                   "action, billing period, renewal and notice dates. Reductions also need proposed seats.")
        product, vendor, department = st.columns(3)
        product.text_input("Product", item.name, key=key + "product")
        vendor.text_input("Vendor", item.vendor, key=key + "vendor")
        department.text_input("Department", item.department, key=key + "department")
        purchased, active, first, last = st.columns(4)
        purchased.number_input("Purchased seats", 0, disabled=bool(fixed_seats),
                               value=fixed_seats or (proposal.purchased_seats if proposal else None),
                               key=key + "purchased")
        active.number_input("Active seats", 0, value=proposal.active_seats if proposal else None,
                            key=key + "active")
        first.date_input("Usage start", day("usage_start"), key=key + "start", format="YYYY-MM-DD")
        last.date_input("Usage end", day("usage_end"), key=key + "end", format="YYYY-MM-DD")
        action, proposed, period, rate = st.columns(4)
        actions = ("Renew", "Reduce", "Cancel")
        action.selectbox("Recommended action", actions,
                         index=actions.index(proposal.action) if proposal else 0, key=key + "action")
        proposed.number_input("Proposed seats", 0, value=proposal.proposed_seats if proposal else None,
                              key=key + "proposed")
        period.selectbox("Billing period", ("Annual", "Monthly"),
                         index=1 if terms and terms.billing_period == "Monthly" else 0, key=key + "period")
        price = "" if not terms or terms.unit_price_cents is None else dollars(terms.unit_price_cents)
        rate.text_input("USD per seat per period", price, key=key + "price", max_chars=32)
        notice, renewal, effective = st.columns(3)
        notice.date_input("Notice deadline", day("notice_deadline"), key=key + "notice", format="YYYY-MM-DD")
        renewal.date_input("Renewal date", day("renewal_date"), key=key + "renewal", format="YYYY-MM-DD")
        effective.date_input("Effective date", day("effective_date"), key=key + "effective", format="YYYY-MM-DD")
        if previous:
            st.caption(f"Choose dates after the last renewal ({previous.renewal_date}) and "
                       f"effective date ({previous.effective_date}).")
        if previous and not fixed_seats:
            st.caption("To restart service, enter the new seat count and choose Renew.")
        else:
            st.caption("Renew keeps the purchased count. Cancel uses zero. Enter a smaller count for Reduce.")
        st.caption("A blank effective date uses renewal. A blank price means a quote is pending.")
        form_actions("Save proposal", "save_proposal", _save_proposal, (store, item, key),
                     prefix=key, close_key=key + "editing" if terms else None)


def _billing_year(item: Item, terms: Subscription | OrderSubscription) -> int:
    """Show the selected year beside its total for both kinds of service."""
    start = terms.acquired_on if isinstance(terms, OrderSubscription) else terms.renewal_date
    with st.container(horizontal=True, vertical_alignment="center"):
        year = st.number_input("Billing year", min_value=1, max_value=9999, width=208,
                               value=int(start[:4]), key=f"billing_{item.item_id}")
        if isinstance(terms, Subscription):
            amount, partial = terms.scheduled_cost(year)
        else:
            amount, partial = terms.scheduled_cents(year), False
        st.text(f"Scheduled charges in {year}: {dollars(amount, incomplete=partial)}")
    return year


def subscription_panel(store: Storage, item: Item):
    """Show billing for a linked order or manage an independent seat agreement."""
    terms = store.get_subscription(item.item_id, item.revision)
    if isinstance(terms, OrderSubscription):
        # The request owns this schedule. A second seat proposal would allow
        # the same service to enter planning through two different records.
        request = terms.request
        st.text(f"Acquired {terms.acquired_on} through purchase request {request.item_id}")
        origin_link(store, request.item_id)
        if request.billing_frequency == "None":
            st.caption("One-time order with no recurring service.")
            return
        st.caption("The annual plan counts these bills once under the original request.")
        st.text(f"{request.billing_frequency} service · {dollars(request.service_fee_cents)} per order")
        year = _billing_year(item, terms)
        bills = terms.bills(year)
        if bills:
            st.table([{"Due": day.isoformat(), "Charge": dollars(cost)} for day, cost in bills],
                     hide_index=True, alt=f"Service charges for the order in {year}.")
        return
    if not terms:
        _proposal_form(store, item, None)
        return

    with st.container(horizontal=True, vertical_alignment="center"):
        with st.container(gap="xsmall"):
            st.subheader(f"{terms.action} · {terms.purchased_seats} → {terms.proposed_seats} seats")
            st.caption(f"{item.vendor} · {item.department} · {terms.billing_period} · "
                       f"{dollars(terms.unit_price_cents)} per seat")
        today = st.date_input("Evaluate as of", date.today(), key=f"asof_{item.item_id}",
                              width=208, format="YYYY-MM-DD") or date.today()
    st.text(f"{terms.active_seats} active over {terms.usage_days} days "
            f"({terms.usage_start} to {terms.usage_end})")
    st.text(f"Notice by {terms.notice_deadline}   |   Renewal {terms.renewal_date}"
            f"   |   Effective {terms.effective_date}")
    # The evaluation date controls the annualized comparison. The billing
    # schedule below evaluates the confirmed terms on each actual due date.
    applied = terms.confirmed and today.isoformat() >= terms.effective_date
    difference = terms.savings_cents
    change = "increase" if difference is not None and difference < 0 else "savings"
    amount_cards(
        ("Current annualized cost", dollars(terms.annual_cost_on(today))),
        ("Original annualized cost" if applied else "Proposed annualized cost",
         dollars(terms.previous_cost_cents if applied else terms.annual_cost(terms.proposed_seats))),
        (f"{'Applied' if applied else 'Potential'} annual {change}",
         dollars(abs(difference) if difference is not None else None)),
    )
    if not terms.confirmed:
        st.info("Proposal only. Current terms remain in force until confirmation and the effective date.")
        if today.isoformat() >= terms.notice_deadline:
            st.warning("The notice deadline has arrived or passed. Check the vendor's terms.")
        if terms.action == "Reduce" and terms.proposed_seats < terms.active_seats:
            st.warning("The proposed count is below observed usage. Review seat assignments.")
        # Form edits stay in the browser until Save. Never offer a confirmation
        # bound to the old proposal while different values can be on screen.
        key = f"terms_{item.item_id}_{item.revision}_"
        if st.toggle("Edit proposal", key=key + "editing"):
            st.caption("Save the proposal to review new terms. Cancel discards these edits.")
            _proposal_form(store, item, terms)
        else:
            cost = dollars(terms.annual_cost(terms.proposed_seats))
            consent = st.checkbox(
                f"I have reviewed the {terms.proposed_seats} seats effective {terms.effective_date} "
                f"· {cost} annualized. Confirmation locks these terms.",
                key=key + "consent",
            )
            if consent:
                st.button("Confirm saved terms", key="confirm_terms", type="primary",
                          on_click=_confirm, args=(store, item, terms))
    else:
        status = "Effective" if applied else "Confirmed, awaiting effective date"
        st.info(f"{status} · {terms.seats_on(today)} seats as of {today}")
        label = "Start next renewal" if terms.proposed_seats else "Restart subscription"
        if st.toggle(label, key=f"terms_{item.item_id}_{item.revision}_editing"):
            _proposal_form(store, item, terms)

    if terms.history:
        with st.expander("Previous agreements", icon=":material/history:"):
            st.table([{
                "Renewal": prior.renewal_date, "Effective": prior.effective_date,
                "Decision": prior.action, "Seats": prior.proposed_seats,
                "Billing": prior.billing_period, "Per seat": dollars(prior.unit_price_cents),
                "Usage": f"{prior.active_seats} active · {prior.usage_start} to {prior.usage_end}",
            } for prior in reversed(terms.history)], hide_index=True,
                alt="Earlier confirmed agreements, newest first.")

    year = _billing_year(item, terms)
    with st.expander("Billing schedule", icon=":material/calendar_month:"):
        st.caption("Uses confirmed terms on each bill date. Changing the evaluation date only previews the run rate.")
        bills = terms.bills(year)
        if bills:
            st.table([{"Due": day.isoformat(), "Seats": seats, "Charge": dollars(cost)}
                      for day, seats, cost in bills], hide_index=True,
                     alt=f"Seats billed and cost on each due date in {year}.")
        else:
            st.caption("No charges scheduled.")
