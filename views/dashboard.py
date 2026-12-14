"""Opening screen for IT. Only filters and navigation live in session state."""

from collections import Counter
from datetime import date

import streamlit as st

from dashboard import LEVELS, UNREVIEWED, build_queue, filter_queue
from planning import PRIORITIES
from storage import Storage
from views.navigation import open_record


TYPES = {"Equipment": "equipment", "Subscription": "subscription", "Purchase request": "request"}
TYPE_LABELS = {kind: label for label, kind in TYPES.items()}


def _clear_filters():
    st.session_state.queue_search = ""
    for field in ("queue_type", "queue_department", "queue_status", "queue_priority"):
        st.session_state[field] = None


def _choose_priority(level):
    """Toggle a count button and the priority dropdown together."""
    st.session_state.queue_priority = None if st.session_state.queue_priority == level else level


def _priority_chart(counts, selected):
    columns = st.columns(len(PRIORITIES))
    for column, level in zip(columns, PRIORITIES):
        column.button(f"{level} · {counts[level]}", key=f"show_{level}", width="stretch",
                      type="primary" if selected == level else "secondary",
                      on_click=_choose_priority, args=(level,))
    st.vega_lite_chart(spec={
        "height": 125,
        "data": {"values": [{"Priority": p, "Records": counts[p]} for p in PRIORITIES]},
        "mark": {"type": "bar", "cornerRadiusEnd": 4},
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
                                "range": ["#B4233A", "#CC580B", "#B58105", "#2677AC", "#248275"]}},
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


def priority_queue(store: Storage):
    """Show the current IT workload and let users open a matching record."""
    entries = build_queue(store.queue_records(), date.today())
    heading, clear = st.columns([5, 1], vertical_alignment="center")
    heading.header("IT priority queue", anchor="priority-queue")
    clear.button("Clear filters", key="clear_queue", on_click=_clear_filters, width="stretch")
    search, kind, department, status, priority = st.columns([2, 1.4, 1.3, 1, 1])
    # Preserve the search across visits, but always rebuild matches from live data.
    query = search.text_input("Search", placeholder="ID or name", key="queue_search",
                              persist_state="session")
    kind_label = kind.selectbox("Type", list(TYPES), index=None, placeholder="All types",
                                key="queue_type", persist_state="session")
    team = department.selectbox("Department", sorted({e.department for e in entries}),
                                index=None, placeholder="All departments", key="queue_department",
                                persist_state="session")
    state = status.selectbox("Status", sorted({e.item.lifecycle_status for e in entries}),
                             index=None, placeholder="All statuses", key="queue_status",
                             persist_state="session")
    level = priority.selectbox("Priority", LEVELS, index=None, placeholder="All levels",
                               key="queue_priority", persist_state="session")

    scoped = filter_queue(entries, search=query, record_type=TYPES.get(kind_label),
                          department=team, status=state)
    # Apply priority only to the results so the other counts stay available
    # when the user switches between levels.
    counts = Counter(entry.priority for entry in scoped)
    st.caption("Select a count to filter by priority. Counts reflect the search, type, department and status.")
    _priority_chart(counts, level)
    matches = filter_queue(scoped, priority=level)
    st.caption(f"Showing {len(matches)} of {len(scoped)} records · {counts[UNREVIEWED]} unreviewed "
               "in this group · Earliest deadlines first within each priority")
    if not matches:
        st.info("No matching records. Change a filter or select Clear filters." if entries
                else "No active work yet. Add a record in one of the IT registers.")
        return
    choices = {e.item.item_id: e.item for e in matches}
    picker, action = st.columns([3, 1], vertical_alignment="bottom")
    if st.session_state.get("queue_record") not in choices:
        st.session_state.queue_record = next(iter(choices))
    selected = picker.selectbox("Matching record", list(choices), key="queue_record",
                                persist_state="session",
                                format_func=lambda key: f"{key} · {choices[key].name}")
    action.button(f"Open {choices[selected].name}", key="open_record", type="primary", width="stretch",
                  on_click=open_record, args=(choices[selected],))
    st.table([_table_row(entry) for entry in matches], hide_index=True, border="horizontal",
             alt="Matching IT work ordered by priority, then deadline, with owners and next actions.")
