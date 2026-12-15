"""IT equipment register and read-only retirement history."""

from dataclasses import replace
from datetime import date
from hashlib import sha256
from pathlib import Path
from typing import Any
import sqlite3

import streamlit as st

from equipment_csv import export_equipment_csv
from inventory import SORT_OPTIONS, inventory_rows, sort_inventory
from lifecycle import WARNING_DAYS, evaluate_lifecycle
from planning import MAX_LIFESPAN_YEARS, Item
from storage import Storage
from money import dollars, parse_dollars
from views.navigation import form_actions, jump, origin_link, record_heading
from views.reviews import review_panel


# Text fields fill the three-column rows. Lifespan uses a numeric input.
TEXT_FIELDS = {
    "item_id": "Device ID",
    "name": "Device name",
    "category": "Category",
    "vendor": "Vendor",
    "condition": "Condition",
    "lifecycle_status": "Lifecycle status",
    "location": "Location",
    "department": "Department",
    "responsible_person": "Responsible person",
    "purchase_date": "Purchase date",
    "purchase_price_cents": "Purchase price (USD)",
    "replacement_cost_cents": "Estimated replacement cost (USD)",
    "warranty_end": "Warranty end",
    "support_end": "Software or firmware support end",
    "planned_replacement_date": "Planned replacement date",
}
FIELDS = {**TEXT_FIELDS, "lifespan_years": "Expected lifespan (years)"}
DATES = {"purchase_date", "warranty_end", "support_end", "planned_replacement_date"}


def display_value(item, field):
    """Format a register field, keeping unknown prices blank and zero visible."""
    value = getattr(item, field)
    if value is None:
        return ""
    return dollars(value) if field.endswith("_cents") else str(value)


def save_device(store: Storage, displayed: Item | None, prefix: str):
    """Validate the form and open the saved device in active inventory.

    A missing displayed item means a new device. For edits, preserve the ID
    and revision from the displayed record so storage can detect a stale form.
    """
    # Clearing the numeric field restores the category's policy.
    values: dict[str, Any] = {"lifespan_years": st.session_state[prefix + "lifespan_years"]}
    try:
        for field, label in TEXT_FIELDS.items():
            if displayed and field == "item_id":
                continue
            raw = st.session_state[prefix + field].strip()
            if field.endswith("_cents"):
                try:
                    values[field] = parse_dollars(raw) if raw else None
                except ValueError as error:
                    raise ValueError(f"{label} — {error}") from error
            elif field in DATES:
                values[field] = raw or None
            else:
                values[field] = raw
        if displayed:
            saved = store.save_item(replace(displayed, **values))
        else:
            saved = store.add_item(Item(**values))
    except ValueError as error:
        st.error(str(error))
        return
    st.session_state.inventory = "Active"
    st.session_state.device_id = saved.item_id
    st.success(f"Saved {saved.item_id} · Revision {saved.revision}. Review its lifecycle or add an IT review.")
    jump("current-record")


def retire_device(store, displayed):
    """Retire the displayed revision and select its read-only history."""
    try:
        store.retire_item(displayed.item_id, displayed.revision)
    except ValueError as error:
        st.error(str(error))
        return
    st.session_state.inventory = "Retired"
    st.session_state.device_id = displayed.item_id
    st.success(f"Retired {displayed.item_id}. Its record and history are available below.")


def device_form(store, item=None):
    """Render the add or edit form, or read-only fields for a retired device."""
    # A new revision gets fresh widgets populated from the saved record.
    prefix = f"device_{item.item_id}_{item.revision}_" if item else "new_device_"
    retired = item is not None and item.lifecycle_status == "Retired"
    # Existing records already sit inside a bordered expander.
    panel = st.container() if retired else st.form(prefix + "form", enter_to_submit=False,
                                                   border=item is None)
    with panel:
        if not retired:
            st.caption("Required fields · Device ID, Device name and Lifecycle status. "
                       "Leave unknown dates and costs blank.")
        for i, (field, label) in enumerate(TEXT_FIELDS.items()):
            if field == "purchase_date":
                st.markdown("**Purchase and replacement costs**")
            elif field == "warranty_end":
                st.markdown("**Coverage and replacement dates**")
            if i % 3 == 0:
                columns = st.columns(3)
            value = display_value(item, field) if item else ""
            if item is None and field == "lifecycle_status":
                value = "Active"
            columns[i % 3].text_input(
                label, value=value, key=prefix + field,
                placeholder="YYYY-MM-DD" if field in DATES else None,
                disabled=retired or (item is not None and field == "item_id"),
                max_chars=32 if field.endswith("_cents") else None,
            )
        years, guidance = st.columns([1, 2], vertical_alignment="center")
        # A numeric default makes Streamlit restore it when the user clears the
        # input. Seed the revision's value once and keep the widget clearable.
        lifespan_key = prefix + "lifespan_years"
        st.session_state.setdefault(lifespan_key, item.lifespan_years if item else None)
        years.number_input(
            FIELDS["lifespan_years"], min_value=1, max_value=MAX_LIFESPAN_YEARS, step=1,
            value=None, key=lifespan_key,
            placeholder="Use category default", disabled=retired,
        )
        if not retired:
            guidance.caption(
                "Enter whole years from purchase or leave blank to use the category default. "
                "A planned replacement date still takes precedence."
            )
            form_actions("Save changes" if item else "Add device", "save_device",
                         save_device, (store, item, prefix), prefix=prefix)


def show_lifecycle(item, reviews):
    """Preview coverage on the chosen date alongside the latest IT priority."""
    with st.container(border=True):
        with st.container(horizontal=True, vertical_alignment="center"):
            with st.container(gap="xsmall"):
                st.markdown("**Lifecycle · Saved record**")
                st.caption(f"Due soon covers the evaluation date through day {WARNING_DAYS}. Only IT sets priority.")
            as_of = st.date_input("Evaluate as of", format="YYYY-MM-DD", key="as_of", width=208)
        if as_of is None:
            st.info("Choose an evaluation date to see the lifecycle.")
            return
        result = evaluate_lifecycle(item, as_of)
        years = result.lifespan_years
        source = "Device setting" if item.lifespan_years is not None else "Category default"
        with st.grid(4, min_column_width=176):
            _lifecycle_value("Age in completed years", result.age_years if result.age_years is not None else "Unknown",
                             f"Purchased {item.purchase_date or '—'}")
            _lifecycle_value("Policy recommendation", result.policy_date or "Unknown",
                             f"{years}-year lifespan · {source}" if years else "No lifespan set")
            _lifecycle_value("IT planned date", result.planned_date or "Not set",
                             "Set by IT" if result.planned_date else "No date selected")
            _lifecycle_value("Forecast date", result.forecast_date or "Unknown", result.forecast_source)
        with st.grid(3, min_column_width=190):
            _lifecycle_value("Warranty", result.warranty_flag, f"End date · {item.warranty_end or 'Unknown'}")
            _lifecycle_value("Software / firmware support", result.support_flag,
                             f"End date · {item.support_end or 'Unknown'}")
            _lifecycle_value("IT priority", reviews[-1].priority if reviews else "Unassigned",
                             f"Latest review · {reviews[-1].reviewed_on}" if reviews else "No IT review yet")


def _lifecycle_value(label, value, detail):
    """Keep each date or status beside its source as the grid reflows."""
    with st.container(gap=None):
        st.metric(label, value)
        st.caption(detail)


def show_history(store, item):
    """Compare consecutive device snapshots and list changed fields newest first."""
    changes = store.item_history(item.item_id)
    rows = []
    for i, change in enumerate(changes):
        previous = changes[i - 1].item if i else None
        for field, label in FIELDS.items():
            old = display_value(previous, field) if previous else ""
            new = display_value(change.item, field)
            if old != new:
                fallback = "Category default" if field == "lifespan_years" else "—"
                rows.append({"Revision": change.item.revision, "Time (UTC)": change.changed_at,
                             "Action": change.action, "Field": label,
                             "Before": old or (fallback if previous else "—"), "After": new or fallback})
    st.dataframe(list(reversed(rows)), hide_index=True,
                 alt=f"Saved field changes for {item.item_id}, newest first.")


def _confirm_csv(store, content):
    """Recheck the exact previewed bytes and import the whole batch together."""
    try:
        batch = store.equipment_csv(content, confirm=True)
    except ValueError as error:
        st.error(str(error))
        return
    except sqlite3.Error:
        st.error("The database could not save the batch. No devices were added. Refresh and retry.")
        return
    if batch.errors:
        st.error("The batch no longer passes validation. No devices were added. Review the errors below.")
        return
    # Rotate the uploader key only on success so reruns drop the imported file.
    st.session_state.csv_upload_number += 1
    st.success(f"Added {len(batch.items)} devices to active inventory.")


def csv_exchange(store: Storage):
    """Export active inventory and preview new devices before a separate import."""
    template = Path(__file__).resolve().parents[1] / "sample_data" / "equipment_template.csv"
    with st.container(horizontal=True):
        st.download_button("Download example template", template.read_bytes(), icon=":material/download:",
                           file_name=template.name, mime="text/csv", on_click="ignore")
        st.download_button("Export active inventory", export_equipment_csv(store.list_items()),
                           icon=":material/download:", file_name="active_equipment.csv",
                           mime="text/csv", on_click="ignore")
    st.subheader("Import new devices")
    st.write("Keep the template headers. Each device needs a new ID, name and lifecycle status. "
             "Use YYYY-MM-DD dates and USD prices. Leave unknown prices blank and enter 0 for no cost.")
    st.caption("Optional lifespan_years uses whole years. Leave it blank for the category default. "
               "To update an existing device, edit it in Active. Retired IDs remain reserved.")
    number = st.session_state.setdefault("csv_upload_number", 0)
    upload = st.file_uploader("Equipment CSV (UTF-8)", type="csv", key=f"equipment_csv_{number}")
    if upload is None:
        return
    content = upload.getvalue()
    batch = store.equipment_csv(content)
    if batch.errors:
        st.error("No devices added. Correct all errors and upload the entire file again.")
        st.dataframe(batch.errors, hide_index=True, alt="CSV rows and fields that need correction.")
    if batch.rows:
        st.markdown("**Preview**")
        st.dataframe(batch.rows, hide_index=True, alt="Equipment rows in the uploaded file before import.")
    if not batch.errors:
        # Tie the button to the file contents, even for uploads with the same name.
        st.caption(f"All {len(batch.items)} rows passed validation. Nothing has been saved yet.")
        st.button("Import all devices", type="primary", key="import_" + sha256(content).hexdigest(),
                  on_click=_confirm_csv, args=(store, content))


def equipment_register(store: Storage):
    """Route inventory tasks and show lifecycle, reviews and history for one device."""
    st.header("Equipment register", icon=":material/devices:")
    # The device could have been retired since the user saw the queue or card.
    requested = st.session_state.pop("requested_device", None)
    if requested:
        current = store.get_item(requested)
        if current is None or current.record_type != "equipment":
            st.info("This device is no longer available. Refresh the priority queue.")
            return
        st.session_state.inventory = "Retired" if current.lifecycle_status == "Retired" else "Active"
        st.session_state.device_id = requested
    st.session_state.setdefault("inventory", "Active")
    inventory = st.segmented_control("Inventory", ["Active", "Retired", "Add device", "CSV import & export"],
                                     key="inventory", required=True, persist_state="session", wrap=True) or "Active"
    if inventory == "CSV import & export":
        csv_exchange(store)
        return
    if inventory == "Add device":
        device_form(store)
        return

    items = store.list_items(retired=inventory == "Retired")
    if not items:
        st.info(f"No {inventory.lower()} devices.")
        return
    picker, ordering = st.columns([2, 1])
    order = ordering.selectbox("Sort inventory by", list(SORT_OPTIONS), key="inventory_sort",
                               persist_state="session", help="The list and device picker use the same "
                               "order. Unknown values appear last. Age is measured as of today.")
    rows = sort_inventory(inventory_rows(items, date.today()), order)
    devices = {row.item.item_id: row.item for row in rows}
    if st.session_state.get("device_id") not in devices:
        st.session_state.device_id = next(iter(devices))
    selected = picker.selectbox("Open device", list(devices), key="device_id", persist_state="session",
                                format_func=lambda key: f"{key} · {devices[key].name}")
    with st.expander(f"{inventory} inventory · {len(devices)} devices", icon=":material/table_rows:"):
        data = []
        for row in rows:
            device = row.item
            price = device.purchase_price_cents
            data.append({
                "Device ID": device.item_id, "Name": device.name, "Category": device.category,
                "Age (years)": row.lifecycle.age_years, "Purchased": device.purchase_date,
                "Purchase price": price / 100 if price is not None else None,
                "Replacement date": row.lifecycle.forecast_date, "Date source": row.lifecycle.forecast_source,
                "Department": device.department, "Location": device.location,
                "Responsible person": device.responsible_person, "Status": device.lifecycle_status,
            })
        st.dataframe(data, hide_index=True, placeholder="Unknown",
                     column_config={"Purchase price": st.column_config.NumberColumn(format="dollar")},
                     alt=f"{inventory} devices with age, purchase price, replacement dates and assignments.")
    item = devices[selected]
    record_heading(item)
    request_id = store.source_request_id(selected)
    if request_id:
        origin_link(store, request_id)
    reviews = store.list_reviews(item.item_id)
    show_lifecycle(item, reviews)
    with st.expander("Edit device" if inventory == "Active" else "Saved device details",
                     icon=":material/edit:" if inventory == "Active" else ":material/description:"):
        device_form(store, item)
    review_panel(store, item, reviews)
    with st.expander("Device history", icon=":material/history:"):
        show_history(store, item)
    if inventory == "Active":
        with st.expander("Retire device", icon=":material/archive:"):
            st.warning("Retirement removes the device from active inventory. Its saved history remains "
                       "available in Retired. You cannot undo this here.")
            if st.checkbox(f"I want to retire {selected} · {item.name}",
                           key=f"retire_{selected}_{item.revision}"):
                st.button(f"Confirm retirement of {selected}", key="retire_device",
                          on_click=retire_device, args=(store, item))
