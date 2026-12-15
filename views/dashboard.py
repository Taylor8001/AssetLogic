"""Opening screen for IT. Only filters and navigation live in session state."""

from collections import Counter
from datetime import date

import streamlit as st

from dashboard import LEVELS, UNREVIEWED, build_queue, filter_queue
from inventory import equipment_groups
from lifecycle import WARNING_DAYS
from planning import PRIORITIES
from storage import Storage
from views.navigation import jump, open_record


TYPES = {"Equipment": "equipment", "Subscription": "subscription", "Purchase request": "request"}
TYPE_LABELS = {kind: label for label, kind in TYPES.items()}
CARDS = {
    "active": ("Active devices", "devices"),
    "replacement": ("Replacement due", "event_repeat"),
    "warranty": ("Warranty expiring", "calendar_month"),
    "support": ("Support expired", "support_agent"),
    "quote": ("Missing quotes", "request_quote"),
}


def _clear_filters():
    st.session_state.queue_search = ""
    for field in ("queue_type", "queue_department", "queue_status", "queue_priority"):
        st.session_state[field] = None


def _choose_priority(level):
    """Toggle a count button and the priority dropdown together."""
    st.session_state.queue_priority = None if st.session_state.queue_priority == level else level


def _priority_chart(counts, selected):
    with st.grid(len(PRIORITIES), min_column_width=116, gap="xsmall"):
        for level in PRIORITIES:
            st.button(f"{level} · {counts[level]}", key=f"show_{level}", width="stretch",
                      type="primary" if selected == level else "secondary",
                      on_click=_choose_priority, args=(level,))
    st.vega_lite_chart(spec={
        "height": 112,
        "data": {"values": [{"Priority": p, "Records": counts[p]} for p in PRIORITIES]},
        "mark": {"type": "bar", "cornerRadiusEnd": 5, "width": {"band": 0.72}},
        "encoding": {
            # Vega-Lite adds a sort index to each row for the custom priority order.
            "tooltip": [
                {"field": "Priority", "type": "nominal"},
                {"field": "Records", "type": "quantitative", "format": ",d"},
            ],
            "x": {"field": "Priority", "type": "nominal", "sort": list(PRIORITIES),
                  "axis": {"title": None, "labelAngle": 0}},
            "y": {"field": "Records", "type": "quantitative",
                  "axis": {"title": None, "tickMinStep": 1},
                  "scale": {"domain": [0, max(1, *(counts[p] for p in PRIORITIES))]}},
            "color": {"field": "Priority", "legend": None, "type": "nominal",
                      "scale": {"domain": list(PRIORITIES),
                                "range": ["#C8334D", "#CC580B", "#B58105", "#2677AC", "#248275"]}},
        },
    }, width="stretch", alt="Matching records by priority. " +
       ", ".join(f"{level} {counts[level]}" for level in PRIORITIES))


def _table_row(entry):
    item, review = entry.item, entry.review
    due = entry.due or "Undated"
    if entry.notice:
        due += " · Notice"
    flags = []
    if entry.overdue:
        flags.append("Overdue")
    if entry.missing_price:
        flags.append("Missing replacement price" if item.record_type == "equipment" else "Missing price")
    return {
        "Priority": entry.priority, "Due": due, "ID": item.item_id, "Name": item.name,
        "Type": TYPE_LABELS[item.record_type], "Status": item.lifecycle_status,
        "Flags": " · ".join(flags) or "—",
        "Owner": (review.owner if review else "") or item.responsible_person or "Unassigned",
        "Next step": (review.next_action or "—") if review else "Add IT review",
        "IT reason": review.reason if review else "—", "Department": entry.department,
    }


def _filters(entries):
    """Keep the same five filters visible as the available width changes."""
    # Preserve the search across visits, but always rebuild matches from live data.
    with st.grid(5, min_column_width=160, gap="xsmall"):
        query = st.text_input("Search", placeholder="ID or name", key="queue_search",
                              icon=":material/search:", persist_state="session")
        kind_label = st.selectbox("Type", list(TYPES), index=None, placeholder="All types",
                                  key="queue_type", persist_state="session")
        team = st.selectbox("Department", sorted({e.department for e in entries}),
                            index=None, placeholder="All departments", key="queue_department",
                            persist_state="session")
        state = st.selectbox("Status", sorted({e.item.lifecycle_status for e in entries}),
                             index=None, placeholder="All statuses", key="queue_status",
                             persist_state="session")
        level = st.selectbox("Priority", LEVELS, index=None, placeholder="All levels",
                             key="queue_priority", persist_state="session")

    scoped = filter_queue(entries, search=query, record_type=TYPES.get(kind_label),
                          department=team, status=state)
    # Apply priority only to the results so the other counts stay available
    # when the user switches between levels.
    counts = Counter(entry.priority for entry in scoped)
    st.caption("Select a count to filter by priority. Select it again to show all levels.")
    _priority_chart(counts, level)
    return scoped, counts, level


def _queue(entries):
    """Show the current IT workload and let users open a matching record."""
    with st.container(horizontal=True, vertical_alignment="center"):
        st.header("IT priority queue", anchor="priority-queue", icon=":material/checklist:")
        st.button("Clear filters", key="clear_queue", on_click=_clear_filters,
                  icon=":material/filter_alt_off:")
    with st.container(border=True, gap="xsmall"):
        scoped, counts, level = _filters(entries)
    matches = filter_queue(scoped, priority=level)
    st.caption(f"Showing {len(matches)} of {len(scoped)} records · {counts[UNREVIEWED]} unreviewed "
               "in this group · Sorted by priority, then deadline")
    if not matches:
        st.info("No matching records. Change a filter or select Clear filters." if entries
                else "No active work yet. Add a record in one of the IT registers.")
        return
    choices = {e.item.item_id: e.item for e in matches}
    if st.session_state.get("queue_record") not in choices:
        st.session_state.queue_record = next(iter(choices))
    with st.container(horizontal=True, vertical_alignment="bottom"):
        selected = st.selectbox("Matching record", list(choices), key="queue_record",
                                persist_state="session",
                                format_func=lambda key: f"{key} · {choices[key].name}")
        st.button(f"Open {choices[selected].name}", key="open_record", type="primary",
                  icon=":material/arrow_forward:", icon_position="right",
                  on_click=open_record, args=(choices[selected],))
    st.table([_table_row(entry) for entry in matches], hide_index=True, border="horizontal",
             alt="Matching IT work ordered by priority, then deadline, with owners and next actions.")


def _toggle_card(group: str):
    """Switch or close the equipment list without disturbing the priority filters."""
    state = st.session_state
    state.overview_group = None if state.get("overview_group") == group else group
    if state.overview_group:
        jump("equipment-overview")


def _equipment_overview(entries, today: date):
    """Show all active equipment and open only the devices behind a selected count."""
    groups = equipment_groups((entry.item for entry in entries), today)
    st.subheader("Equipment overview", anchor="equipment-overview", icon=":material/devices:")
    st.caption(f"All active equipment as of {today.isoformat()}, regardless of queue filters. "
               f"Replacements and warranties cover today through day {WARNING_DAYS}. "
               "Replacements also include overdue devices.")
    selected = st.session_state.get("overview_group")
    with st.grid(len(CARDS), min_column_width=155, gap="xsmall", key="equipment_counts"):
        for key, (label, icon) in CARDS.items():
            st.button(f"**{len(groups[key])}**  \n{label}", key=f"overview_{key}",
                      icon=f":material/{icon}:", width="stretch",
                      type="primary" if selected == key else "secondary",
                      on_click=_toggle_card, args=(key,))
    if not selected:
        st.caption("Select a count to see devices. A device can appear in more than one group.")
        return

    matches = groups[selected]
    label = CARDS[selected][0]
    st.markdown(f"**{label} · {len(matches)}**")
    if not matches:
        st.caption("No devices in this group. Select another count or click the same one to close.")
        return
    devices = {row.item.item_id: row.item for row in matches}
    if st.session_state.get("overview_device") not in devices:
        st.session_state.overview_device = next(iter(devices))
    with st.container(horizontal=True, vertical_alignment="bottom"):
        choice = st.selectbox("Matching device", list(devices), key="overview_device",
                              persist_state="session", format_func=lambda key: f"{key} · {devices[key].name}")
        st.button("Open device", key="open_overview_device", icon=":material/arrow_forward:",
                  icon_position="right", on_click=open_record, args=(devices[choice],),
                  kwargs={"from_overview": True})
    st.dataframe([{
        "Device ID": row.item.item_id, "Name": row.item.name,
        "Replacement date": row.lifecycle.forecast_date, "Date source": row.lifecycle.forecast_source,
        "Warranty end": row.item.warranty_end, "Support end": row.item.support_end,
        "Replacement estimate": (row.item.replacement_cost_cents / 100
                                 if row.item.replacement_cost_cents is not None else None),
        "Responsible person": row.item.responsible_person,
    } for row in matches], hide_index=True, placeholder="Unknown",
        column_config={"Replacement estimate": st.column_config.NumberColumn(format="dollar")},
        alt=f"{label}. Matching equipment with replacement dates, coverage and quotes.")


def priority_queue(store: Storage):
    """Read one snapshot for both sections, even when a search finds no queue rows."""
    st.session_state.pop("overview_origin", None)
    today = date.today()
    entries = build_queue(store.queue_records(), today)
    _queue(entries)
    _equipment_overview(entries, today)
