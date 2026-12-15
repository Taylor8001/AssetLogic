"""Shared navigation and form actions. No action here writes to SQLite."""

import streamlit as st

from planning import Item


REGISTERS = {"Subscriptions": "subscription", "Purchase requests": "request"}
IT_VIEWS = ("Priority queue", "Annual plan", "Equipment", *REGISTERS, "Backup & restore")


def navigation_style() -> None:
    """Highlight the current tab and keep jump targets without the heading icons."""
    # The default selected tab uses the primary color as text on a faint tint,
    # which loses contrast in dark mode. Scope color overrides to our widget keys.
    # Hide only Streamlit's permalink inside a heading. Other links and the
    # heading IDs used for keyboard focus and Back to top stay intact.
    st.html("""
        <style>
        :is(h1, h2, h3, h4, h5, h6) a[aria-label="Link to heading"] {
            display: none;
        }
        :is(.st-key-it_view, .st-key-inventory, .st-key-demo_role) button[aria-checked="true"] {
            color: white !important;
            background-color: #165fa8 !important;
            box-shadow: inset 0 -3px 0 #99d7ff;
        }
        .st-key-equipment_counts button {
            min-height: 5rem;
            padding-inline: 0.4rem;
        }
        .st-key-equipment_counts button strong {
            font-size: 1.65rem;
            line-height: 1.25;
        }
        :is(.st-key-retire_device, .st-key-restore_backup) button:enabled {
            color: white !important;
            border-color: #ad253a !important;
            background-color: #ad253a !important;
        }
        </style>
    """)


def guard_plan(key: str) -> None:
    """Keep the current editor mounted until IT saves or discards a changed preview."""
    state = st.session_state
    editing = state.get("unsaved_plan")
    if editing and key in editing:
        state[key] = editing[key]
        st.warning("You have unsaved selections. Save or discard them before leaving this plan.")
        state.scroll_target = "plan-actions"


def jump(target: str) -> None:
    """Request a one-time jump after the destination has been rendered."""
    st.session_state.scroll_target = target


def finish_page() -> None:
    """Keep native anchor links for manual jumps and focus a newly opened record."""
    st.markdown("[↑ Back to top](#assetlogic)")
    target = st.session_state.pop("scroll_target", None)
    # A Streamlit rerun retains the old scroll position. Only fixed, local
    # anchors can enter this script. No form data or record text is interpolated.
    if target in ("current-record", "priority-queue", "equipment-overview", "plan-actions", "assetlogic"):
        st.html(f"""
            <script>
            requestAnimationFrame(() => {{
                const section = document.getElementById("{target}");
                if (section) {{
                    section.tabIndex = -1;
                    section.focus({{preventScroll: true}});
                    section.scrollIntoView({{block: "start"}});
                }}
            }});
            </script>
        """, unsafe_allow_javascript=True)


def open_record(item: Item, *, from_overview: bool = False) -> None:
    """Open an item from the queue or an acquisition link, including retired devices."""
    state = st.session_state
    state.overview_origin = item.item_id if from_overview else None
    if item.record_type == "equipment":
        state.it_view = "Equipment"
        state.requested_device = item.item_id
    else:
        state.it_view = next(page for page, kind in REGISTERS.items() if kind == item.record_type)
        state[item.record_type + "_selected"] = item.item_id
    jump("current-record")


def _back_to_queue(overview: bool):
    st.session_state.it_view = "Priority queue"
    st.session_state.pop("overview_origin", None)
    jump("equipment-overview" if overview else "priority-queue")


def record_heading(item: Item) -> None:
    """Keep a route back to the filtered results beside each opened record."""
    overview = st.session_state.get("overview_origin") == item.item_id
    with st.container(horizontal=True, vertical_alignment="center"):
        st.subheader(f"{item.name} · Revision {item.revision}", anchor="current-record")
        st.button("Back to equipment overview" if overview else "Back to priority queue",
                  icon=":material/arrow_back:", key="back_to_queue",
                  on_click=_back_to_queue, args=(overview,))


def origin_link(store, request_id: str) -> None:
    """Link an issued record back to the purchase that owns its costs."""
    request = store.get_item(request_id)
    if request:
        st.button(f"Open purchase request {request_id} · {request.name}", key="open_origin",
                  icon=":material/receipt_long:", on_click=open_record, args=(request,))


def _cancel(prefix, close_key, fields):
    """Reset only the fields belonging to the cancelled form."""
    state = st.session_state
    for key in list(state):
        if key in fields or (prefix and key.startswith(prefix)):
            state.pop(key, None)
    if close_key:
        state[close_key] = False


def form_actions(label, key, callback, args, *, prefix="", close_key=None, fields=()):
    """Place the deliberate save first and a local Cancel beside it inside a form."""
    with st.container(horizontal=True, gap="xsmall"):
        st.form_submit_button(label, key=key, type="primary", icon=":material/check:",
                              on_click=callback, args=args)
        st.form_submit_button("Cancel", key=f"cancel_{key}", on_click=_cancel,
                              args=(prefix, close_key, fields))
