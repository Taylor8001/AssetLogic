"""Define the fictional North Bend Printing history for a fresh database.

Storage inserts the initial items before recording the license proposal and
laptop deferral as later revisions. Timestamps are UTC. The camera request
is left for live entry during the demonstration.
"""

from dataclasses import replace

from planning import Item, Review
from sample_data.p0 import p0_fixture
from subscriptions import Subscription


# Keep the original T2 expense IDs, prices and final technical decisions together.
(_router, _laptop), _decisions, _plan = p0_fixture()
INITIAL_AT = "2026-11-02T14:00:00+00:00"
ROUTER = replace(
    _router, category="Router", vendor="Oakline Networks", location="Main office",
    department="IT", responsible_person="Maya Chen", condition="Working",
    purchase_date="2021-09-15", purchase_price_cents=165_000,
    replacement_cost_cents=_plan.lines[0].one_time_cents, warranty_end="2024-09-15",
    support_end="2026-11-30", planned_replacement_date="2027-01-22",
)
LAPTOP = replace(
    _laptop, category="Laptop", vendor="Beacon Computing", location="Studio",
    department="Design", responsible_person="Eli Park", condition="Good",
    purchase_date="2024-02-29", purchase_price_cents=110_000,
    replacement_cost_cents=_plan.lines[1].one_time_cents, warranty_end="2027-01-31",
    support_end="2028-12-31", planned_replacement_date="2027-02-28",
)
SWITCH = Item(
    "SW-001", "Press room switch", category="Switch", vendor="Oakline Networks",
    location="Press room", department="Production", responsible_person="Maya Chen",
    condition="Intermittent port failures", purchase_date="2022-01-05",
    purchase_price_cents=82_000, replacement_cost_cents=None, warranty_end="2025-01-05",
    support_end="2027-06-30", planned_replacement_date="2027-01-05",
)
TABLET = Item(
    "TAB-008", "Dispatch tablet", category="Tablet", vendor="Beacon Computing",
    location="Loading dock", department="Shipping", responsible_person="Jo Bell",
    condition="Good", purchase_date="2026-03-02", purchase_price_cents=45_000,
    replacement_cost_cents=48_000, warranty_end="2028-03-02", support_end="2030-03-02",
)
LICENSE = Item("LIC-210", "Proofing Studio", vendor="Inkstone Software",
               department="Design", record_type="subscription")
ITEMS = (ROUTER, LAPTOP, SWITCH, TABLET, LICENSE)

PROPOSED_AT = "2026-12-03T16:00:00+00:00"
TERMS = Subscription(
    LICENSE.item_id, purchased_seats=50, active_seats=18, usage_start="2026-09-03",
    usage_end="2026-12-01", action="Reduce", proposed_seats=25, unit_price_cents=12_000,
    billing_period="Annual", renewal_date="2027-07-01", notice_deadline="2027-05-31",
    effective_date="2027-07-01",
)
DEFERRED_AT = "2026-12-12T15:30:00+00:00"
DEFERRED = replace(LAPTOP, planned_replacement_date="2028-06-01")

REVIEWS = (
    Review("NET-01", ROUTER.item_id, "2026-11-02", "Maya Chen", "High",
           "Firmware support ends this month. All print jobs cross this router.",
           "Network team", "Check extension options", "2026-11-18"),
    Review("DES-01", LAPTOP.item_id, "2026-11-09", "Eli Park", "Medium",
           "The February replacement is approaching. No recent service tickets.",
           "Service desk", "Test battery and design workloads", "2026-12-02"),
    Review("LIC-01", LICENSE.item_id, "2026-11-16", "Jo Bell", "Medium",
           "Several former contractors still have assigned seats.",
           "Design lead", "Audit the last 90 days of sign-ins", "2026-12-02"),
    Review("NET-02", ROUTER.item_id, "2026-11-18", "Maya Chen", "Severe",
           "The vendor declined an extension. No supported spare is available.",
           "Network team", "Price a supported replacement", "2026-12-11"),
    Review("NET-03", SWITCH.item_id, "2026-11-23", "Maya Chen", "High",
           "Two press room ports dropped during a production run.",
           "Network team", "Swap cables and review port logs", "2026-12-07"),
    Review("DES-02", LAPTOP.item_id, "2026-12-02", "Eli Park", "Medium",
           "Battery health is 91%. The largest proof rendered without errors.",
           "Service desk", "Verify support through the proposed deferral", "2026-12-12"),
    Review("LIC-02", LICENSE.item_id, "2026-12-03", "Jo Bell", "High",
           "18 of 50 seats were active in 90 days. Keep seven spare seats for contractors.",
           "Design lead", "Confirm the 25-seat renewal with the vendor", "2027-05-31"),
    Review("NET-04", SWITCH.item_id, "2026-12-07", "Maya Chen", "Severe",
           "A third port failed after recabling. Only one spare port remains.",
           "Network team", "Obtain a replacement quote", "2026-12-11"),
    Review("DOCK-01", TABLET.item_id, "2026-12-09", "Jo Bell", "Low",
           "Barcode scans passed after the routine software update.",
           "Shipping lead", "Repeat scan checks next quarter", "2027-03-09"),
    *_decisions,
)

# The wider register fills the queue. Only the original router and laptop
# belong in this submission so the isolated budget example stays reproducible.
PLAN = replace(_plan, submitted_at="2026-12-12T16:00:00+00:00",
               returned_at="2026-12-12T19:00:00+00:00",
               cap_reason="Fund the router. Keep the laptop scheduled for 2028.")
