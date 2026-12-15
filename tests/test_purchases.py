"""Follow T1 purchase decisions and plan snapshots through acquisition."""

import csv
import os
import sqlite3
import unittest
from contextlib import closing
from dataclasses import replace
from datetime import date
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from plan_csv import export_plan_csv
from planning import Item, Review, revise_expense, summarize_plan
from purchases import OrderSubscription, PurchaseRequest
from sample_data.p0 import p0_fixture
from storage import StaleRevisionError, Storage


APP = Path(__file__).resolve().parents[1] / "app.py"
CAMERAS = PurchaseRequest("CAM-1", "Equipment", "Cover two entrances", 2, 40_000,
                          "2027-07-01", 12_000, "Annual")
REVIEW = Review("R-CAM", "CAM-1", "2026-12-13", "Jo", "High", "No cameras at these entrances",
                "Sam", "Check availability", "2027-05-31")


class PurchaseRules(unittest.TestCase):
    """Check unit costs and service fees billed once per order each period."""

    def test_target_year_and_one_service_per_order(self):
        self.assertIsNone(CAMERAS.expense(2026, REVIEW))
        line = CAMERAS.expense(2027, REVIEW)
        self.assertEqual((line.one_time_cents, line.recurring_cents), (80_000, 12_000))
        self.assertEqual((line.priority, line.reason), ("High", REVIEW.reason))
        later = CAMERAS.expense(2028, REVIEW)
        self.assertEqual((later.one_time_cents, later.recurring_cents), (0, 12_000))
        monthly = replace(CAMERAS, billing_frequency="Monthly", service_fee_cents=1_000)
        self.assertEqual(monthly.recurring_cents(2027), 6_000)
        self.assertEqual(monthly.recurring_cents(2028), 12_000)
        software = replace(CAMERAS, kind="Software", billing_frequency="None", service_fee_cents=0)
        self.assertIsNone(software.expense(2028, REVIEW))
        service = replace(CAMERAS, kind="Service", unit_price_cents=0)
        self.assertEqual(service.expense(2027, REVIEW).one_time_cents, 0)
        unknown = replace(CAMERAS, unit_price_cents=None).expense(2027, REVIEW)
        summary = summarize_plan([unknown], 2027)
        self.assertEqual((summary.planned_cents, summary.unpriced_count), (12_000, 1))

    def test_refresh_keeps_reserve_and_future_purchase_linked(self):
        order = replace(CAMERAS, billing_frequency="None", service_fee_cents=0)
        plan = replace(p0_fixture()[2], lines=(order.expense(2027, REVIEW),))
        reserved = revise_expense(plan, "REQ:CAM-1", "reserve", 2029)
        changed = replace(order, unit_price_cents=None)
        update = changed.refresh_purchase(reserved, replace(REVIEW, priority="Critical"))
        self.assertEqual([(line.year, line.bucket, line.one_time_cents, line.priority)
                          for line in update.lines],
                         [(2027, "contingency", None, "Critical"), (2029, "planned", None, "Critical")])
        deferred = revise_expense(update, "REQ:CAM-1", "defer", 2029)
        priced = order.refresh_purchase(deferred, REVIEW)
        self.assertEqual([(line.year, line.one_time_cents) for line in priced.lines], [(2029, 80_000)])
        with_fee = CAMERAS.refresh_purchase(priced, REVIEW)
        self.assertEqual(sum(line.recurring_cents for line in with_fee.lines), 12_000)
        self.assertEqual(order.refresh_purchase(with_fee, REVIEW), priced)
        required = revise_expense(with_fee, "REQ:CAM-1", "required")
        self.assertEqual(required.lines, (replace(CAMERAS.expense(2027, REVIEW), bucket="required"),))

    def test_invalid_details(self):
        for changes in (dict(quantity=0), dict(quantity=1.5), dict(quantity=-1),
                        dict(unit_price_cents=-1), dict(service_fee_cents=-1),
                        dict(billing_frequency="None"), dict(target_date="2027-02-29"),
                        dict(purpose=" "), dict(unit_price_cents=2**62)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replace(CAMERAS, **changes)


class PurchaseWorkflow(unittest.TestCase):
    """Track the camera request, owned devices and linked service across sessions."""

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "host.sqlite3"
        env = patch.dict(os.environ, {"ASSETLOGIC_DB_PATH": str(self.path)})
        env.start()
        self.addCleanup(env.stop)
        self.store = Storage(self.path)
        self.inventory = self.store.list_items()
        self.subscriptions = self.store.list_items(record_type="subscription")

    def open_app(self):
        app = AppTest.from_file(str(APP), default_timeout=60).run()
        app.segmented_control(key="it_view").set_value("Annual plan").run()
        self.assertFalse(app.exception)
        return app

    def create_request(self, app):
        """Enter the T1 order and check that inventory still matches the baseline."""
        app.segmented_control(key="it_view").set_value("Purchase requests").run()
        app.text_input(key="request_id").set_value("CAM-1")
        app.text_input(key="request_name").set_value("Entrance cameras")
        app.button(key="add_record").click().run()
        prefix = "purchase_CAM-1_1_"
        for field, value in (("purpose", CAMERAS.purpose), ("department", "Facilities"),
                             ("unit", "400"), ("fee", "120")):
            app.text_input(key=prefix + field).set_value(value)
        app.number_input(key=prefix + "quantity").set_value(2)
        app.date_input(key=prefix + "target").set_value(date(2027, 7, 1))
        app.selectbox(key=prefix + "frequency").select("Annual")
        app.button(key="save_request").click().run()
        self.assertFalse(app.exception)
        self.assertEqual([m.value for m in app.metric], ["$800.00", "$120.00"])
        self.assertEqual(self.store.get_request("CAM-1"), CAMERAS)
        self.assertEqual(self.store.list_items(), self.inventory)

    def review(self, app, decision=None):
        """Submit the standard assessment with an optional purchase decision."""
        def field(group, label):
            return next(widget for widget in group if widget.label == label)

        if decision:
            field(app.selectbox, "Request decision").select(decision)
        field(app.date_input, "Review date").set_value(date(2026, 12, 13))
        field(app.text_input, "Reviewer").set_value(REVIEW.reviewer)
        field(app.selectbox, "Priority").select(REVIEW.priority)
        field(app.text_area, "Technical reason").set_value(REVIEW.reason)
        field(app.text_input, "Owner").set_value(REVIEW.owner)
        field(app.text_input, "Next action").set_value(REVIEW.next_action)
        field(app.date_input, "Decision deadline").set_value(date(2027, 5, 31))
        if decision in ("Approved", "Declined"):
            next(c for c in app.checkbox if c.label.startswith("I confirm")).check()
        field(app.button, "Save review").click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertEqual(self.store.get_item("CAM-1").lifecycle_status, decision or "Proposed")
        self.assertEqual(self.store.list_items(), self.inventory)

    def camera_choices(self, app):
        """Find plan options for the request and its eventual service subscription."""
        return [box for box in app.checkbox if "(CAM-1)" in box.label or "(CAM-1-SUB)" in box.label]

    def include(self, app):
        """Preview the $920 increase, then save it as a new 2027 revision."""
        app.segmented_control(key="it_view").set_value("Annual plan").run()
        app.toggle(key="revise_1").set_value(True).run()
        camera, = self.camera_choices(app)
        camera.check().run()
        self.assertEqual(app.metric[1].value, "$2,920.00")
        self.assertEqual(self.store.get_plan("PLAN-2027").revision, 1)
        app.button(key="save_revision").click().run()
        app.button(key="refresh").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[1].value, "$2,920.00")

    def deferred_cameras(self):
        """Defer the order, then raise both prices and the technical priority."""
        item = self.store.add_item(Item("CAM-1", "Cameras", department="IT", record_type="request"))
        item = self.store.save_request(item, CAMERAS)
        self.store.add_review(REVIEW)
        app = self.open_app()
        app.toggle(key="revise_1").set_value(True).run()
        self.camera_choices(app)[0].check().run()
        app.selectbox(key="decision_1_REQ:CAM-1").select("Defer").run()
        app.button(key="save_revision").click().run()
        saved = self.store.get_plan("PLAN-2027")
        self.assertEqual([(line.year, line.one_time_cents, line.recurring_cents)
                          for line in saved.lines if line.source_id == "CAM-1"],
                         [(2027, 0, 12_000), (2028, 80_000, 0)])
        self.store.save_request(item, replace(CAMERAS, unit_price_cents=70_000, service_fee_cents=20_000))
        self.store.add_review(replace(REVIEW, review_id="critical", priority="Critical", reason="New need"))
        app.toggle(key="revise_2").set_value(True).run()
        return app, saved

    def test_update_deferred_quote_and_review_preserves_service_and_history(self):
        app, saved = self.deferred_cameras()
        choice, = self.camera_choices(app)
        self.assertIn("Update Cameras", choice.label)
        self.assertTrue(app.button(key="save_revision").disabled)
        choice.check().run()
        self.assertEqual(app.metric[1].value, "$2,200.00")
        app.button(key="save_revision").click().run()
        reopened = Storage(self.path)
        self.assertEqual(reopened.get_plan(saved.plan_id, saved.snapshot_id), saved)
        updated = reopened.get_plan(saved.plan_id)
        self.assertEqual([(line.year, line.one_time_cents, line.recurring_cents, line.priority, line.reason)
                          for line in updated.lines if line.source_id == "CAM-1"],
                         [(2027, 0, 20_000, "Critical", "New need"),
                          (2028, 140_000, 0, "Critical", "New need")])
        app.toggle(key="revise_3").set_value(True).run()
        self.assertFalse(self.camera_choices(app))
        self.assertTrue(app.button(key="save_revision").disabled)

    def test_fund_deferred_order_directly_uses_current_terms_once(self):
        app, saved = self.deferred_cameras()
        app.selectbox(key="decision_2_REQ:CAM-1").select("Fund as planned").run()
        self.assertEqual(app.metric[1].value, "$3,600.00")
        app.button(key="save_revision").click().run()
        app.segmented_control(key="demo_role").set_value("Finance").run()
        self.assertEqual(app.metric[1].value, "$3,600.00")
        plan = Storage(self.path).get_plan(saved.plan_id)
        rows = csv.DictReader(StringIO(export_plan_csv(plan).decode()))
        line, = [row for row in rows if row["source_id"] == "CAM-1"]
        self.assertEqual((line["year"], line["one_time_usd"], line["recurring_usd"],
                          line["priority"], line["reason"]),
                         ("2027", "1400.00", "200.00", "Critical", "New need"))
        self.assertEqual(self.store.get_plan(saved.plan_id, saved.snapshot_id), saved)

    def test_stale_price_and_review_only_change_each_block_save(self):
        item = self.store.add_item(Item("CAM-1", "Cameras", department="IT", record_type="request"))
        item = self.store.save_request(item, CAMERAS)
        self.store.add_review(REVIEW)
        original = self.store.get_plan("PLAN-2027")
        app = self.open_app()
        app.toggle(key="revise_1").set_value(True).run()
        other = Storage(self.path)
        for change in ("price", "review"):
            self.camera_choices(app)[0].check().run()
            if change == "price":
                item = other.save_request(item, replace(CAMERAS, unit_price_cents=70_000))
            else:
                other.add_review(replace(REVIEW, review_id="later", priority="Critical"))
                self.assertEqual(other.get_item(item.item_id).revision, item.revision)
            app.button(key="save_revision").click().run()
            self.assertTrue(any("Nothing was saved" in msg.value for msg in app.warning))
            self.assertEqual(self.store.get_plan(original.plan_id), original)

    def test_t1_cap_and_approval_do_not_acquire(self):
        it = self.open_app()
        before = self.store.get_plan("PLAN-2027")
        self.create_request(it)
        self.review(it)
        self.include(it)
        it.toggle(key="revise_2").set_value(True).run()
        self.assertFalse(self.camera_choices(it))
        self.assertTrue(it.button(key="save_revision").disabled)
        it.toggle(key="revise_2").set_value(False).run()
        it.button(key="submit").click().run()
        finance = self.open_app()
        finance.segmented_control(key="demo_role").set_value("Finance").run()
        finance.text_input[0].set_value("3200")
        finance.button(key="return_cap").click().run()
        self.assertFalse(finance.exception)
        reopened = Storage(self.path)
        plan = reopened.get_plan("PLAN-2027")
        self.assertEqual((plan.state, plan.cap_cents), ("returned", 320_000))
        self.assertEqual(plan.lines, (*before.lines, CAMERAS.expense(2027, REVIEW)))
        delta = (summarize_plan(plan.lines, plan.year).planned_cents
                 - summarize_plan(before.lines, before.year).planned_cents)
        self.assertEqual(delta, 92_000)
        self.assertEqual(reopened.get_item("CAM-1").lifecycle_status, "Proposed")
        self.assertEqual(reopened.list_items(), self.inventory)
        it = self.open_app()
        self.assertEqual(it.metric[1].value, "$2,920.00")
        it.segmented_control(key="it_view").set_value("Purchase requests").run()
        self.review(it, "Approved")
        self.assertEqual(reopened.get_plan(plan.plan_id), plan)
        self.assertEqual(reopened.get_request("CAM-1"), CAMERAS)
        self.assertEqual(reopened.list_reviews("CAM-1")[-1].request_decision, "Approved")
        self.assertEqual(reopened.list_items(), self.inventory)

    def test_t1_acquire_reopen_and_repeat_save(self):
        it = self.open_app()
        self.create_request(it)
        self.review(it, "Approved")
        self.include(it)
        original = self.store.get_plan("PLAN-2027")
        it.segmented_control(key="it_view").set_value("Purchase requests").run()
        # Keep a second copy of the approved form open to replay the acquisition.
        stale = self.open_app()
        stale.segmented_control(key="it_view").set_value("Purchase requests").run()
        approved = self.store.get_item("CAM-1")
        next(c for c in it.checkbox if c.label.startswith("I received")).check()
        it.button(key="acquire_request").click().run()
        self.assertFalse(it.exception)
        self.assertFalse(it.error)
        it.button(key="refresh").click().run()
        reopened = Storage(self.path)
        request = reopened.get_item("CAM-1")
        self.assertEqual((request.lifecycle_status, request.purchase_date), ("Acquired", "2027-07-01"))
        first, second, service = issued = reopened.acquired_items("CAM-1")
        self.assertEqual(len({i.item_id for i in issued}), 3)
        self.assertCountEqual(reopened.list_items(), (*self.inventory, first, second))
        self.assertCountEqual(reopened.list_items(record_type="subscription"), (*self.subscriptions, service))
        for camera in (first, second):
            self.assertEqual((camera.purchase_price_cents, camera.department), (40_000, "Facilities"))
            self.assertEqual(camera.purchase_date, "2027-07-01")
        self.assertEqual(service.purchase_price_cents, 0)
        for result in issued:
            self.assertEqual(reopened.source_request_id(result.item_id), "CAM-1")
        terms = reopened.get_subscription(service.item_id)
        self.assertIsInstance(terms, OrderSubscription)
        self.assertFalse(terms.bills(2026))
        for year in (2027, 2028):
            self.assertEqual(terms.bills(year), ((date(year, 7, 1), 12_000),))
            self.assertEqual(terms.scheduled_cents(year), 12_000)
        next(c for c in stale.checkbox if c.label.startswith("I received")).check()
        stale.button(key="acquire_request").click().run()
        self.assertIn("Already acquired", stale.error[0].value)
        with self.assertRaises(StaleRevisionError):
            reopened.acquire_request("CAM-1", approved.revision, CAMERAS.target_date)
        with self.assertRaises(StaleRevisionError):
            reopened.acquire_request("CAM-1", request.revision, CAMERAS.target_date)
        self.assertEqual(Storage(self.path).acquired_items("CAM-1"), issued)
        self.assertEqual(reopened.get_item("CAM-1"), request)
        self.assertCountEqual(reopened.list_items(), (*self.inventory, first, second))
        self.assertCountEqual(reopened.list_items(record_type="subscription"), (*self.subscriptions, service))
        self.assertEqual(reopened.get_plan("PLAN-2027"), original)
        self.assertEqual(summarize_plan(original.lines, 2027).planned_cents, 292_000)
        self.assertEqual([line for line in original.lines if line.source_id == "CAM-1"],
                         [CAMERAS.expense(2027, REVIEW)])
        for result in issued:
            duplicate = replace(original.lines[-1], source_id=result.item_id, expense_id=result.item_id,
                                one_time_cents=result.purchase_price_cents,
                                recurring_cents=12_000 if result == service else 0)
            with self.assertRaises(StaleRevisionError):
                reopened.save_revision(replace(original, lines=(*original.lines, duplicate)))
        self.assertEqual(reopened.get_plan("PLAN-2027"), original)

        app = self.open_app()
        app.segmented_control(key="it_view").set_value("Purchase requests").run()
        self.assertFalse(app.exception)
        for result in issued:
            self.assertTrue(any(result.item_id in t.value for t in app.text))
        self.assertNotIn("acquire_request", [b.key for b in app.button])
        # Follow actual issue links in both directions instead of finding each ID manually.
        for device in (first, second):
            app.button(key="open_issued_" + device.item_id).click().run()
            self.assertEqual(app.selectbox(key="device_id").value, device.item_id)
            app.button(key="open_origin").click().run()
            self.assertEqual(app.selectbox(key="request_selected").value, "CAM-1")
        app.button(key="open_issued_" + service.item_id).click().run()
        self.assertEqual(app.selectbox(key="subscription_selected").value, service.item_id)
        self.assertFalse(app.exception)
        self.assertIn("CAM-1", app.text[0].value)
        self.assertEqual(list(app.table[0].value["Charge"]), ["$120.00"])
        app.button(key="open_origin").click().run()
        self.assertEqual(app.selectbox(key="request_selected").value, "CAM-1")
        reopened.add_review(replace(REVIEW, item_id=service.item_id, review_id="SVC"))
        app.segmented_control(key="it_view").set_value("Annual plan").run()
        app.toggle(key="revise_2").set_value(True).run()
        self.assertFalse(app.exception)
        self.assertFalse(self.camera_choices(app))
        self.assertTrue(app.button(key="save_revision").disabled)
        self.assertEqual(app.metric[1].value, "$2,920.00")

    def test_final_decisions_and_receipt_require_confirmation(self):
        app = self.open_app()
        self.create_request(app)
        for decision in ("Approved", "Declined"):
            next(s for s in app.selectbox if s.label == "Request decision").select(decision)
            next(b for b in app.button if b.label == "Save review").click().run()
            self.assertIn("Confirm the final", app.error[0].value)
            self.assertEqual(self.store.get_item("CAM-1").lifecycle_status, "Proposed")
            self.assertFalse(self.store.list_reviews("CAM-1"))
        self.review(app, "Approved")
        app.button(key="acquire_request").click().run()
        self.assertIn("Confirm receipt", app.error[0].value)
        self.assertEqual(self.store.get_item("CAM-1").lifecycle_status, "Approved")
        self.assertFalse(self.store.acquired_items("CAM-1"))

    def test_acquisition_requires_current_approval_and_rolls_back_partial_failure(self):
        item = self.store.add_item(Item("CAM-1", "Cameras", department="Facilities", record_type="request"))
        saved = self.store.save_request(item, CAMERAS)
        with self.assertRaises(ValueError):
            self.store.acquire_request(item.item_id, saved.revision, CAMERAS.target_date)
        self.store.add_review(replace(REVIEW, request_decision="Approved"), expected_revision=saved.revision)
        with self.assertRaises(StaleRevisionError):
            self.store.acquire_request(item.item_id, saved.revision, CAMERAS.target_date)
        approved = self.store.get_item("CAM-1")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""CREATE TRIGGER fail_service BEFORE INSERT ON acquisition_links
                          WHEN NEW.position = 2 BEGIN SELECT RAISE(ABORT, 'test failure'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.acquire_request("CAM-1", approved.revision, CAMERAS.target_date)
        self.assertEqual(self.store.get_item("CAM-1"), approved)
        self.assertEqual(self.store.acquired_items("CAM-1"), ())
        self.assertEqual(self.store.list_items(), self.inventory)
        self.assertEqual(self.store.list_items(record_type="subscription"), self.subscriptions)

    def test_order_subscription_monthly_billing_and_collision(self):
        self.store.add_item(Item("CAM-1-SUB", "Existing ID"))
        request = replace(CAMERAS, kind="Service", billing_frequency="Monthly", service_fee_cents=1_000)
        item = self.store.add_item(Item("CAM-1", "Hosting", department="IT", record_type="request"))
        saved = self.store.save_request(item, request)
        self.store.add_review(replace(REVIEW, request_decision="Approved"), expected_revision=saved.revision)
        approved = self.store.get_item("CAM-1")
        original = self.store.get_plan("PLAN-2027")
        planned = self.store.save_revision(replace(original, lines=(
            *original.lines, request.expense(2027, REVIEW),
        )))
        issued, = self.store.acquire_request("CAM-1", approved.revision, "2027-10-31")
        self.assertNotEqual(issued.item_id, "CAM-1-SUB")
        self.assertEqual(self.store.get_item("CAM-1-SUB").name, "Existing ID")
        service = self.store.get_subscription(issued.item_id)
        self.assertEqual(service.bills(2027), ((date(2027, 10, 31), 1_000),
                                               (date(2027, 11, 30), 1_000),
                                               (date(2027, 12, 31), 1_000)))
        self.assertEqual(service.scheduled_cents(2028), 12_000)
        line = request.expense(2027, REVIEW, acquired_on=service.acquired_on)
        self.assertEqual((line.one_time_cents, line.recurring_cents), (80_000, 3_000))
        self.assertEqual(request.expense(2028, REVIEW, acquired_on=service.acquired_on).one_time_cents, 0)
        with self.assertRaises(StaleRevisionError):
            self.store.submit_plan(planned)
        page = self.open_app()
        page.toggle(key="revise_2").set_value(True).run()
        self.assertFalse(page.exception)
        self.assertNotIn("Defer", page.selectbox(key="decision_2_REQ:CAM-1").options)
        page.button(key="save_revision").click().run()
        self.assertFalse(page.exception)
        self.assertEqual(self.store.get_plan("PLAN-2027").lines, (*original.lines, line))
        self.assertEqual(self.store.get_plan("PLAN-2027", 2), planned)

    def test_equipment_only_upgrade_preserves_approval_and_link_after_retirement(self):
        item = self.store.add_item(Item("CAM-1", "Camera", department="IT", record_type="request"))
        details = replace(CAMERAS, quantity=1, billing_frequency="None", service_fee_cents=0)
        saved = self.store.save_request(item, details)
        self.store.add_review(replace(REVIEW, request_decision="Approved"), expected_revision=saved.revision)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("DROP TABLE acquisition_links")
        reopened = Storage(self.path)
        approved = reopened.get_item(item.item_id)
        device, = reopened.acquire_request(item.item_id, approved.revision, details.target_date)
        self.assertEqual(reopened.list_items(record_type="subscription"), self.subscriptions)
        retired = reopened.retire_item(device.item_id, device.revision)
        self.assertEqual(Storage(self.path).acquired_items(item.item_id), (retired,))

    def test_hold_and_decline_preserve_history_and_exclude_from_new_revision(self):
        app = self.open_app()
        self.create_request(app)
        self.review(app)
        self.include(app)
        original = self.store.get_plan("PLAN-2027")
        stale = self.open_app()
        app.segmented_control(key="it_view").set_value("Purchase requests").run()
        self.review(app, "On hold")
        stale.button(key="submit").click().run()
        self.assertIn("held or declined", stale.warning[0].value)
        self.assertEqual(self.store.get_plan(original.plan_id), original)
        stale.toggle(key="revise_2").set_value(True).run()
        self.assertFalse(self.camera_choices(stale))
        self.assertEqual(stale.metric[1].value, "$2,000.00")
        self.review(app, "Declined")
        reopened = self.open_app()
        reopened.toggle(key="revise_2").set_value(True).run()
        self.assertFalse(self.camera_choices(reopened))
        self.assertEqual(reopened.metric[1].value, "$2,000.00")
        reopened.button(key="save_revision").click().run()
        self.assertEqual(self.store.get_plan(original.plan_id, 2), original)
        self.assertEqual(self.store.get_plan(original.plan_id).lines, original.lines[:-1])
        reopened.segmented_control(key="it_view").set_value("Purchase requests").run()
        self.assertFalse(reopened.exception)
        self.assertIn("Request decision: On hold", [t.value for t in reopened.text])
        self.assertIn("Request decision: Declined", [t.value for t in reopened.text])

    def test_legacy_request_upgrade_and_stale_decision(self):
        item = self.store.add_item(Item("CAM-1", "Cameras", department="Facilities", record_type="request"))
        self.store.add_review(REVIEW)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("DROP TABLE purchase_requests")
            db.execute("ALTER TABLE reviews DROP COLUMN request_decision")
            db.execute("UPDATE items SET lifecycle_status='Active' WHERE item_id='CAM-1'")
        store = Storage(self.path)
        saved = store.save_request(item, CAMERAS)
        self.assertEqual(saved.lifecycle_status, "Proposed")
        decision = replace(REVIEW, review_id="D1", request_decision="Approved")
        with self.assertRaises(StaleRevisionError):
            store.add_review(decision, expected_revision=item.revision)
        with self.assertRaises(ValueError):
            store.add_review(replace(decision, request_decision="Acquired"), expected_revision=saved.revision)
        self.assertEqual(store.list_reviews("CAM-1"), (REVIEW,))
        self.assertEqual(store.get_item("CAM-1"), saved)
        store.add_review(replace(decision, request_decision="On hold"), expected_revision=saved.revision)
        store.add_review(replace(decision, review_id="D2"), expected_revision=saved.revision + 1)
        self.assertEqual(store.get_item("CAM-1").lifecycle_status, "Approved")
        self.assertEqual(store.list_items(), self.inventory)
