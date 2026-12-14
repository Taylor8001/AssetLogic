"""P3 queue ordering, filtering and navigation using the real SQLite registers."""

import json
import os
import unittest
from dataclasses import replace
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from dashboard import build_queue
from planning import PRIORITIES, Item, Review
from purchases import PurchaseRequest
from storage import Storage
from subscriptions import Subscription


APP = Path(__file__).resolve().parents[1] / "app.py"


class DashboardTests(unittest.TestCase):
    """Check that counts, filters and navigation agree across all three registers."""

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "queue.sqlite3"
        env = patch.dict(os.environ, {"ASSETLOGIC_DB_PATH": str(self.path)})
        env.start()
        self.addCleanup(env.stop)
        store = self.store = Storage(self.path, seed_demo=False)
        for key, name in (("SW-1", "Switch"), ("RTR-1", "Router"), ("TAB-1", "Tablet"),
                          ("NEW-1", "New device"), ("OLD-1", "Retired laptop")):
            store.add_item(Item(key, name, department="IT", replacement_cost_cents=0,
                                planned_replacement_date="2027-01-01"))
        store.retire_item("OLD-1", 1)
        item = store.add_item(Item("LIC-1", "Editor", vendor="Example", department="Design",
                                   record_type="subscription"))
        self.terms = Subscription("LIC-1", 50, 18, "2027-01-01", "2027-03-31", "Reduce", 25,
                                  12_000, "Annual", "2027-07-01", "2027-05-31", "2027-07-01")
        self.license = store.save_subscription(item, self.terms)
        request = store.add_item(Item("REQ-1", "Entrance cameras", department="Facilities",
                                      record_type="request"))
        order = PurchaseRequest("REQ-1", "Equipment", "Monitor entrances", 2, None, "2027-07-01")
        self.request = store.save_request(request, order)
        # Among Critical items, the May notice deadline puts LIC-1 ahead of
        # RTR-1 despite its later review deadline. The undated switch comes last.
        for key, priority, deadline in (
            ("SW-1", "Critical", None), ("RTR-1", "Critical", "2027-06-01"),
            ("LIC-1", "Critical", "2027-06-20"), ("REQ-1", "Severe", "2027-04-30"),
            ("TAB-1", "Low", "2027-05-20"),
        ):
            store.add_review(Review("review-" + key, key, "2027-04-01", "Sam", priority,
                                    "Reason for " + key, "Jo", "Contact vendor", deadline))

    def open_queue(self):
        app = AppTest.from_file(str(APP), default_timeout=60).run()
        self.assertFalse(app.exception)
        self.assertEqual(app.segmented_control(key="it_view").value, "Priority queue")
        return app

    def test_snapshot_sorting_prices_and_dates(self):
        store = Storage(self.path)
        earlier = replace(store.list_reviews("RTR-1")[0], reviewed_on="2027-03-01",
                          priority="Low", review_id="backdated")
        store.add_review(earlier)
        rows = build_queue(store.queue_records(), date(2027, 6, 1))
        self.assertEqual([r.item.item_id for r in rows],
                         ["LIC-1", "RTR-1", "SW-1", "REQ-1", "TAB-1", "NEW-1"])
        self.assertEqual([r.priority for r in rows],
                         ["Critical", "Critical", "Critical", "Severe", "Low", "Unreviewed"])
        self.assertEqual([r.due for r in rows[:3]], ["2027-05-31", "2027-06-01", None])
        self.assertTrue(rows[0].notice)
        self.assertEqual([r.overdue for r in rows[:4]], [True, False, False, True])
        self.assertFalse(rows[1].missing_price)
        self.assertTrue(rows[3].missing_price)
        self.assertEqual(rows[3].due, "2027-04-30")

    def test_closed_work_and_effective_cancellation(self):
        cancelled = replace(self.terms, action="Cancel", proposed_seats=0)
        saved = self.store.save_subscription(self.license, cancelled)
        self.store.save_subscription(saved, replace(cancelled, confirmed=True))
        self.store.add_review(Review("close", "REQ-1", "2027-04-02", "Jo", "Critical",
                                     "Closed", request_decision="Declined"),
                              expected_revision=self.request.revision)
        snapshot = self.store.queue_records()
        before = {r.item.item_id: r for r in build_queue(snapshot, date(2027, 6, 30))}
        self.assertNotIn("REQ-1", before)
        self.assertEqual(before["LIC-1"].due, "2027-06-20")
        self.assertNotIn("LIC-1", [r.item.item_id for r in build_queue(snapshot, date(2027, 7, 1))])

    def test_counts_chart_filters_no_matches_and_clear(self):
        app = self.open_queue()
        chart = json.loads(app.get("vega_lite_chart")[0].proto.spec)
        self.assertEqual(chart["mark"]["type"], "bar")
        self.assertEqual(chart["encoding"]["x"]["sort"], list(PRIORITIES))
        self.assertEqual([item["field"] for item in chart["encoding"].get("tooltip", [])],
                         ["Priority", "Records"])
        for level, count in zip(PRIORITIES, (3, 1, 0, 0, 1)):
            self.assertEqual(app.button(key="show_" + level).label, f"{level} · {count}")
        app.button(key="show_Critical").click().run()
        self.assertEqual(list(app.table[0].value["ID"]), ["LIC-1", "RTR-1", "SW-1"])
        self.assertIn("Notice", app.table[0].value["Due"].iloc[0])
        app.button(key="show_Critical").click().run()
        self.assertEqual(len(app.table[0].value), 6)
        app.text_input(key="queue_search").set_value(" CAMera ").run()
        self.assertEqual(list(app.table[0].value["ID"]), ["REQ-1"])
        app.selectbox(key="queue_type").select("Purchase request")
        app.selectbox(key="queue_department").select("Facilities")
        app.selectbox(key="queue_status").select("Proposed")
        app.selectbox(key="queue_priority").select("Severe").run()
        self.assertEqual(app.button(key="show_Critical").label, "Critical · 0")
        row = app.table[0].value.iloc[0]
        self.assertEqual((row["ID"], row["IT reason"], row["Owner"], row["Next step"]),
                         ("REQ-1", "Reason for REQ-1", "Jo", "Contact vendor"))
        self.assertIn("Missing price", row["Flags"])
        app.selectbox(key="queue_department").select("IT").run()
        self.assertIn("No matching records", app.info[0].value)
        self.assertFalse(app.table)
        self.assertNotIn("open_record", [button.key for button in app.button])
        app.button(key="clear_queue").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.text_input(key="queue_search").value, "")
        for key in ("type", "department", "status", "priority"):
            self.assertIsNone(app.selectbox(key="queue_" + key).value)
        self.assertEqual(len(app.table[0].value), 6)
        app.text_input(key="queue_search").set_value("rTr-1").run()
        self.assertEqual(list(app.table[0].value["ID"]), ["RTR-1"])

    def test_empty_queue_and_zero_priority(self):
        app = self.open_queue()
        app.button(key="show_High").click().run()
        self.assertFalse(app.table)
        self.assertIn("No matching records", app.info[0].value)
        empty_path = self.path.with_name("empty.sqlite3")
        Storage(empty_path, seed_demo=False)
        with patch.dict(os.environ, {"ASSETLOGIC_DB_PATH": str(empty_path)}):
            empty = self.open_queue()
            self.assertIn("No active work", empty.info[0].value)
            self.assertFalse(empty.table)
            for level in PRIORITIES:
                self.assertEqual(empty.button(key="show_" + level).label, f"{level} · 0")

    def test_acquisition_replaces_closed_request_with_active_records(self):
        self.store.add_review(Review("approve", "REQ-1", "2027-04-02", "Jo", "High",
                                     "Approved", request_decision="Approved"),
                              expected_revision=self.request.revision)
        issued = self.store.acquire_request("REQ-1", self.request.revision + 1, "2027-07-01")
        app = self.open_queue()
        app.selectbox(key="queue_priority").select("Unreviewed").run()
        self.assertCountEqual(list(app.table[0].value["ID"]), ["NEW-1", *(i.item_id for i in issued)])
        app.button(key="clear_queue").click().run()
        self.assertNotIn("REQ-1", list(app.table[0].value["ID"]))

    def test_open_each_register_and_edit_priority_across_sessions(self):
        self.store.add_item(Item("A-1", "Other license", record_type="subscription"))
        self.store.add_item(Item("A-2", "Other purchase", record_type="request"))
        observer = self.open_queue()
        observer.button(key="show_Critical").click().run()
        editor = self.open_queue()
        for key, page, selector in (("LIC-1", "Subscriptions", "subscription_selected"),
                                    ("REQ-1", "Purchase requests", "request_selected")):
            editor.text_input(key="queue_search").set_value(key).run()
            editor.button(key="open_record").click().run()
            self.assertFalse(editor.exception)
            self.assertEqual(editor.segmented_control(key="it_view").value, page)
            self.assertEqual(editor.selectbox(key=selector).value, key)
            editor.segmented_control(key="it_view").set_value("Priority queue").run()
        editor.button(key="clear_queue").click().run()
        editor.button(key="show_Critical").click().run()
        editor.selectbox(key="queue_record").select("SW-1").run()
        editor.button(key="open_record").click().run()
        self.assertEqual(editor.selectbox(key="device_id").value, "SW-1")
        prefix = "review_SW-1_1_"
        editor.date_input(key=prefix + "date").set_value(date(2027, 4, 1))
        editor.selectbox(key=prefix + "priority").select("High")
        editor.text_area(key=prefix + "reason").set_value("Temporary fix verified")
        editor.text_input(key=prefix + "reviewer").set_value("Alex")
        editor.text_input(key=prefix + "owner").set_value("Jo")
        editor.text_input(key=prefix + "next_action").set_value("Monitor")
        editor.date_input(key=prefix + "deadline").set_value(date(2027, 6, 1))
        editor.button(key=prefix + "save").click().run()
        self.assertFalse(editor.exception)
        self.assertFalse(editor.error)
        observer.button(key="refresh").click().run()
        self.assertEqual(observer.button(key="show_Critical").label, "Critical · 2")
        self.assertEqual(observer.button(key="show_High").label, "High · 1")
        self.assertEqual(list(observer.table[0].value["ID"]), ["LIC-1", "RTR-1"])
        observer.button(key="show_High").click().run()
        self.assertEqual(list(observer.table[0].value["IT reason"]), ["Temporary fix verified"])
        self.assertEqual([r.priority for r in Storage(self.path).list_reviews("SW-1")], ["Critical", "High"])
