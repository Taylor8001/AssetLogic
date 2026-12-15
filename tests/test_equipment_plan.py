"""P4 equipment selections on the populated demo, including existing R1/L1 schedules."""

import os
import unittest
from dataclasses import replace
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from lifecycle import plan_replacement
from plan_csv import export_plan_csv
from planning import Item, Review, summarize_plan
from purchases import PurchaseRequest
from storage import Storage


APP = Path(__file__).resolve().parents[1] / "app.py"


class EquipmentPlanningTests(unittest.TestCase):
    """Check when register changes enter a revision and what prior plans retain."""

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env = patch.dict(os.environ, {"ASSETLOGIC_DB_PATH": str(Path(folder.name) / "host.sqlite3")})
        env.start()
        self.addCleanup(env.stop)
        self.store = Storage()
        self.original = self.store.get_plan("PLAN-2027")

    def edit(self, revision=1):
        """Open the 2027 editor using the expected revision's widget key."""
        app = AppTest.from_file(str(APP), default_timeout=60).run()
        app.segmented_control(key="it_view").set_value("Annual plan").run()
        app.toggle(key=f"revise_{revision}").set_value(True).run()
        self.assertFalse(app.exception)
        return app

    def save(self, app):
        """Save the preview and read the result through a fresh Storage instance."""
        self.assertFalse(app.button(key="save_revision").disabled)
        app.button(key="save_revision").click().run()
        self.assertFalse(app.exception)
        self.assertTrue(app.success)
        return Storage().get_plan("PLAN-2027")

    def test_pending_quote_update_and_retirement_preserve_snapshots(self):
        app = self.edit()
        choice = app.checkbox(key="include_1_SW-001_1_NET-04")
        self.assertIn("IT plan 2027-01-05", choice.label)
        self.assertIn("Quote pending", choice.label)
        choice.check().run()
        app.selectbox(key="decision_1_EQ:SW-001").select("Required").run()
        self.assertEqual(app.metric[0].value, "$2,000.00 (incomplete)")
        self.assertEqual(self.store.get_plan("PLAN-2027"), self.original)
        pending = self.save(app)
        line = pending.lines[-1]
        self.assertEqual((line.expense_id, line.bucket, line.one_time_cents, line.recurring_cents),
                         ("EQ:SW-001", "required", None, 0))
        self.assertEqual(line.priority, "Severe")
        before = export_plan_csv(pending)

        switch = self.store.get_item("SW-001")
        priced = self.store.save_item(replace(switch, replacement_cost_cents=93_525))
        review = Review("new", switch.item_id, "2026-12-13", "Ari", "Critical", "No spare ports")
        self.store.add_review(review)
        app = self.edit(2)
        app.checkbox(key="include_2_SW-001_2_new").check().run()
        self.assertEqual(app.metric[0].value, "$2,935.25")
        updated = self.save(app)
        self.assertEqual(updated.lines, (*self.original.lines, replace(
            line, priority=review.priority, reason=review.reason, one_time_cents=93_525)))
        app.toggle(key="revise_3").set_value(True).run()
        self.assertFalse(any("SW-001" in box.label for box in app.checkbox))
        self.assertTrue(app.button(key="save_revision").disabled)
        self.store.retire_item(switch.item_id, priced.revision)
        app.button(key="refresh").click().run()
        app.checkbox(key="remove_3_SW-001").check().run()
        self.assertEqual(self.save(app).lines, self.original.lines)
        self.assertEqual(self.store.get_plan("PLAN-2027", 3), updated)
        self.assertEqual(export_plan_csv(self.store.get_plan("PLAN-2027", 2)), before)

    def test_policy_fallback_override_and_explicit_schedule_changes(self):
        app = self.edit()
        tablet = app.checkbox(key="include_1_TAB-008_1_DOCK-01")
        self.assertIn("Policy fallback 2029-03-02", tablet.label)
        tablet.check().run()
        self.assertEqual(app.metric[1].value, "$2,000.00")
        future = self.save(app)
        self.assertEqual((future.lines[-1].year, future.lines[-1].one_time_cents), (2029, 48_000))
        item = self.store.get_item("TAB-008")
        self.store.save_item(replace(item, planned_replacement_date="2027-12-01"))
        app.toggle(key="revise_2").set_value(True).run()
        self.assertTrue(app.button(key="save_revision").disabled)
        app.selectbox(key="decision_2_EQ:TAB-008").select("Use IT plan 2027-12-01 → 2027").run()
        self.assertEqual(app.metric[1].value, "$2,480.00")
        updated = self.save(app)
        self.assertEqual(updated.lines, (*self.original.lines, replace(future.lines[-1], year=2027)))
        self.assertEqual(self.store.get_plan("PLAN-2027", 2), future)

    def test_custom_lifespan_changes_the_suggestion_only_until_it_saves(self):
        tablet = self.store.get_item("TAB-008")
        self.store.save_item(replace(tablet, lifespan_years=4))
        app = self.edit()
        choice = app.checkbox(key="include_1_TAB-008_2_DOCK-01")
        self.assertIn("Policy fallback 2030-03-02", choice.label)
        choice.check().run()
        self.assertEqual(self.store.get_plan("PLAN-2027"), self.original)
        updated = self.save(app)
        self.assertEqual((updated.lines[-1].year, updated.lines[-1].one_time_cents), (2030, 48_000))
        self.assertEqual(self.store.get_plan("PLAN-2027", 1), self.original)

    def test_linked_laptop_and_confirmed_zero(self):
        laptop = self.store.get_item("LAP-001")
        self.store.save_item(replace(laptop, replacement_cost_cents=0))
        app = self.edit()
        app.checkbox(key="include_1_LAP-001_3_REV-L1").check().run()
        self.assertEqual(app.metric[2].value, "$2,000.00")
        saved = self.save(app)
        self.assertEqual([(line.expense_id, line.year, line.bucket, line.one_time_cents)
                          for line in saved.lines], [("R1", 2027, "required", 200_000),
                                                     ("L1", 2027, "contingency", 0),
                                                     ("L1", 2028, "planned", 0)])
        app.toggle(key="revise_2").set_value(True).run()
        app.selectbox(key="decision_2_L1").select("Fund as planned").run()
        funded = self.save(app)
        self.assertEqual(funded.lines, (saved.lines[0], replace(saved.lines[-1], year=2027)))
        self.assertFalse(summarize_plan(funded.lines, funded.year).incomplete)
        self.assertEqual(self.store.get_plan("PLAN-2027", 1), self.original)

    def test_stale_selection_after_review_or_price_edit(self):
        app = self.edit()
        # The choice depends on both the device revision and the latest review ID.
        # Changing either in a second session should invalidate the preview.
        app.checkbox(key="include_1_SW-001_1_NET-04").check().run()
        other = Storage()
        other.add_review(Review("later", "SW-001", "2026-12-13", "Ari", "Critical", "No spare"))
        app.button(key="save_revision").click().run()
        self.assertIn("Nothing was saved", app.warning[0].value)
        app.checkbox(key="include_1_SW-001_1_later").check().run()
        other.save_item(replace(other.get_item("SW-001"), replacement_cost_cents=85_000))
        app.button(key="save_revision").click().run()
        self.assertIn("Nothing was saved", app.warning[0].value)
        self.assertEqual(other.get_plan("PLAN-2027"), self.original)

    def test_eligibility_and_past_forecasts(self):
        device = Item("D1", "Desktop", purchase_price_cents=99_999)
        review = Review("r", "D1", "2026-12-10", "Ari", "High", "Slow startup")
        day = date(2026, 12, 13)
        with self.assertRaisesRegex(ValueError, "planned date"):
            plan_replacement(self.original, device, review, day)
        device = replace(device, planned_replacement_date="2026-12-01")
        for invalid, assessment in ((device, None), (replace(device, lifecycle_status="Retired"), review),
                                    (device, replace(review, item_id="different"))):
            with self.assertRaises(ValueError):
                plan_replacement(self.original, invalid, assessment, day)
        offer = plan_replacement(self.original, device, review, day)
        self.assertEqual(offer.lines[0].year, 2027)
        self.assertIsNone(offer.lines[0].one_time_cents)

    def test_register_override_and_repeated_refresh_with_service(self):
        laptop = self.store.get_item("LAP-001")
        review = self.store.list_reviews(laptop.item_id)[-1]
        day = date(2026, 12, 13)
        router, reserve, purchase = self.original.lines
        service = replace(reserve, expense_id="S1", bucket="required", one_time_cents=0,
                          recurring_cents=12_000)
        plan = replace(self.original, lines=(router, service))
        offer = plan_replacement(plan, laptop, review, day)
        self.assertEqual((offer.date_source, offer.year), ("IT plan", 2028))
        self.assertEqual(offer.lines, (replace(purchase, expense_id="EQ:LAP-001"),))
        saved = self.store.save_revision(replace(plan, lines=(*plan.lines, *offer.lines)))
        for _ in range(2):
            same = plan_replacement(saved, laptop, review, day)
            self.assertEqual(same.lines, offer.lines)
        self.assertEqual(summarize_plan(saved.lines, 2027).planned_cents, 212_000)
        self.assertEqual(summarize_plan(saved.lines, 2028).planned_cents, 120_000)

    def test_acquisition_is_not_a_replacement(self):
        request = self.store.add_item(Item("D", "Desktop", department="IT", record_type="request"))
        terms = PurchaseRequest("D", "Equipment", "New hire", 1, 90_000, "2027-06-01")
        saved = self.store.save_request(request, terms)
        review = Review("approve", "D", "2026-12-10", "Ari", "High", "New hire", request_decision="Approved")
        self.store.add_review(review, expected_revision=saved.revision)
        device, = self.store.acquire_request("D", saved.revision + 1, "2027-06-01")
        self.store.add_review(replace(review, review_id="device", item_id=device.item_id, request_decision=None))
        device = self.store.save_item(replace(device, planned_replacement_date="2027-08-01",
                                              replacement_cost_cents=108_000))
        app = self.edit()
        self.assertFalse(any(device.item_id in box.label for box in app.checkbox))
        self.store.save_item(replace(device, planned_replacement_date="2032-08-01"))
        app.button(key="refresh").click().run()
        next(box for box in app.checkbox if device.item_id in box.label).check().run()
        actions = app.selectbox(key=f"decision_1_EQ:{device.item_id}").options
        self.assertNotIn("Fund as planned", actions)
        self.assertNotIn("Reserve", actions)
        future = self.save(app)
        self.assertEqual(future.lines[-1].year, 2032)
        self.assertEqual(summarize_plan(future.lines, 2027).planned_cents, 200_000)
