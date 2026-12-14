"""Independent annual drafts, selection, billing schedules and Finance history."""

import os
import unittest
from dataclasses import replace
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import streamlit as st
from streamlit.testing.v1 import AppTest

from planning import Item, Review, revise_expense, summarize_plan
from purchases import PurchaseRequest
from storage import StaleRevisionError, Storage
from subscriptions import Subscription
from tests.fixtures import require_record


APP = Path(__file__).resolve().parents[1] / "app.py"


class PlanYearTests(unittest.TestCase):
    """Check that year changes keep each plan's revisions, cap and export together."""

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env = patch.dict(os.environ, {"ASSETLOGIC_DB_PATH": str(Path(folder.name) / "host.sqlite3")})
        env.start()
        self.addCleanup(env.stop)
        self.store = Storage()
        self.original = require_record(self.store.get_plan("PLAN-2027"))

    def open(self, finance=False):
        """Start an independent session on the chosen role's plan page."""
        page = AppTest.from_file(str(APP), default_timeout=60).run()
        if finance:
            page.segmented_control(key="demo_role").set_value("Finance").run()
        else:
            page.segmented_control(key="it_view").set_value("Annual plan").run()
        self.assertFalse(page.exception)
        return page

    def select(self, page, year):
        page.selectbox(key="plan_year").select(str(year)).run()
        self.assertFalse(page.exception)

    def new(self, page, year):
        """Fill in the year and leave the create action pending."""
        self.select(page, "Start a new plan…")
        page.number_input(key="new_plan_year").set_value(year).run()
        self.assertFalse(page.exception)

    def test_selected_year_label_updates_on_submit_return_and_refresh(self):
        """Check what Streamlit sends to the browser even when the year ID stays the same."""
        self.store.submit_plan(self.store.create_plan(2028))
        it = self.open()
        self.select(it, 2027)
        label = "2027 · Current year" if date.today().year == 2027 else "2027"

        def check_label(page, expected):
            self.assertFalse(page.exception)
            year = page.selectbox(key="plan_year")
            self.assertEqual(year.value, "2027")
            self.assertTrue(any(option.startswith("2028") and "Awaiting cap" in option
                                for option in year.options))
            # A new options list alone leaves the old text in the closed selectbox.
            self.assertTrue(year.proto.set_value)
            self.assertEqual(year.proto.raw_value, expected)

        it.button(key="submit").click().run()
        check_label(it, label + " · Awaiting cap")
        finance = self.open(finance=True)
        self.select(finance, 2027)
        finance.text_input[0].set_value("2500")
        finance.button(key="return_cap").click().run()
        check_label(finance, label)
        it.button(key="refresh").click().run()
        check_label(it, label)
        self.assertEqual(self.store.awaiting_cap(), (2028,))

    def test_future_draft_and_independent_finance_round_trip(self):
        it, finance = self.open(), self.open(True)
        self.new(it, 2028)
        self.assertIsNone(self.store.get_plan("PLAN-2028"))
        it.button(key="create_plan").click().run()
        self.assertFalse(it.exception)
        self.assertEqual(it.selectbox(key="plan_year").value, "2028")
        self.assertEqual([m.value for m in it.metric], ["$0.00", "$1,200.00", "$1,200.00"])
        it.toggle(key="revise_1").set_value(True).run()
        it.selectbox(key="decision_1_L1").select("Required").run()
        it.button(key="save_revision").click().run()
        self.assertFalse(it.exception)
        self.assertEqual(self.store.plan_history("PLAN-2028"), ((2, "draft", 0), (1, "draft", 0)))
        finance.button(key="refresh").click().run()
        self.assertEqual(finance.selectbox(key="plan_year").options, ["2027"])
        it.button(key="submit").click().run()
        finance.button(key="refresh").click().run()
        self.select(finance, 2028)
        self.assertEqual(finance.caption[0].value, "PLAN-2028 · No revision yet · Submitted")
        self.assertFalse(any(s.key == "plan_history" for s in finance.selectbox))
        finance.text_input[0].set_value("1500")
        finance.button(key="return_cap").click().run()
        self.assertEqual(finance.caption[0].value, "PLAN-2028 · Revision 1 · Returned")
        it.button(key="refresh").click().run()
        self.assertIn("$1,500.00", it.info[0].value)
        it.toggle(key="revise_3").set_value(True).run()
        it.selectbox(key="decision_3_L1").select("Fund as planned").run()
        it.button(key="save_revision").click().run()
        finance.button(key="refresh").click().run()
        self.assertEqual(finance.caption[0].value, "PLAN-2028 · Revision 1 · Revised")
        self.assertEqual(finance.selectbox(key="plan_history").options, ["Latest", "Revision 1 · Returned"])
        with patch("streamlit.download_button", wraps=st.download_button) as download:
            finance.selectbox(key="plan_history").select("Revision 1 · Returned").run()
        self.assertEqual(download.call_args.kwargs["file_name"], "PLAN-2028-r1-returned-s3.csv")
        self.assertIn(b"required,1200.00,", download.call_args.kwargs["data"])
        self.select(finance, 2027)
        self.assertIn("$2,500.00", finance.info[0].value)
        self.select(finance, 2028)
        self.assertEqual(finance.selectbox(key="plan_history").value, "Latest")
        self.assertEqual(Storage().get_plan("PLAN-2027"), self.original)
        self.assertEqual(require_record(Storage().get_plan("PLAN-2028")).cap_cents, 150_000)

    def test_switching_years_requires_discard_and_preserves_saved_selection(self):
        self.store.create_plan(2028)
        it = self.open()
        self.select(it, 2027)
        it.toggle(key="revise_1").set_value(True).run()
        it.selectbox(key="decision_1_L1").select("Fund as planned").run()
        self.assertEqual(it.metric[1].value, "$3,200.00")
        self.select(it, 2028)
        self.assertEqual(it.selectbox(key="plan_year").value, "2027")
        self.assertEqual(it.metric[1].value, "$3,200.00")
        it.button(key="discard_plan").click().run()
        self.select(it, 2028)
        self.assertFalse(it.toggle(key="revise_1").value)
        it.segmented_control(key="it_view").set_value("Equipment").run()
        it.segmented_control(key="it_view").set_value("Annual plan").run()
        self.assertEqual(it.selectbox(key="plan_year").value, "2028")
        self.select(it, 2027)
        self.assertEqual(it.metric[1].value, "$2,000.00")
        self.assertEqual(self.store.get_plan("PLAN-2027"), self.original)

    def test_current_year_older_plans_blank_start_and_duplicate_attempts(self):
        now = date.today().year
        if now != 2027:
            self.store.create_plan(now)
        self.store.create_plan(now - 2)
        it = self.open()
        self.assertEqual(it.selectbox(key="plan_year").value, str(now))
        self.assertIn(f"{now} · Current year", it.selectbox(key="plan_year").options)
        self.select(it, now - 2)
        self.assertEqual(it.header[0].value, f"{now - 2} annual plan")
        self.new(it, 2028)
        it.checkbox[0].uncheck().run()
        it.button(key="create_plan").click().run()
        self.assertEqual(require_record(self.store.get_plan("PLAN-2028")).lines, ())
        self.new(it, 2028)
        self.assertIn("already has a plan", it.info[0].value)
        self.assertFalse(any(b.key == "create_plan" for b in it.button))
        with self.assertRaises(StaleRevisionError):
            Storage().create_plan(2028)
        self.assertEqual(self.store.plan_history("PLAN-2028"), ((1, "draft", 0),))
        for invalid in (True, 0, 10000, 2028.5):
            self.assertRaises(ValueError, self.store.create_plan, invalid)

    def test_carry_forward_deferred_purchase_and_live_recurring_bills_once(self):
        store = self.store
        terms = store.get_subscription("LIC-210")
        assert isinstance(terms, Subscription)
        license_line = terms.expense(2027, store.list_reviews("LIC-210")[-1])
        request = store.add_item(Item("CAM", "Cameras", department="IT", record_type="request"))
        order = PurchaseRequest("CAM", "Equipment", "Entry", 2, 40_000, "2027-07-01", 12_000, "Annual")
        saved = store.save_request(request, order)
        review = Review("cam", "CAM", "2026-12-13", "Lee", "High", "Entry", request_decision="Approved")
        store.add_review(review, expected_revision=saved.revision)
        store.acquire_request("CAM", saved.revision + 1, "2027-07-01")
        previous = store.save_revision(replace(self.original, lines=(
            *self.original.lines, license_line, order.expense(2027, review))))
        store.save_subscription(require_record(store.get_item("LIC-210")), replace(terms, confirmed=True))
        draft = store.create_plan(2028)
        self.assertEqual((draft.state, draft.revision, draft.cap_cents, draft.returned_at),
                         ("draft", 0, None, None))
        self.assertCountEqual([(r.expense_id, r.one_time_cents, r.recurring_cents) for r in draft.lines],
                              [("L1", 120_000, 0), ("SUB:LIC-210", 0, 300_000), ("REQ:CAM", 0, 12_000)])
        self.assertEqual(summarize_plan(draft.lines, 2028).planned_cents, 432_000)
        self.assertEqual(store.get_plan("PLAN-2027"), previous)
        self.assertEqual(store.get_plan("PLAN-2027", 1), self.original)
        self.assertEqual(summarize_plan(store.create_plan(2029).lines, 2029).planned_cents, 312_000)

    def test_latest_previous_revision_and_stale_draft(self):
        self.store.save_revision(revise_expense(self.original, "L1", "planned"))
        draft = self.store.create_plan(2028)
        self.assertEqual(draft.lines, ())
        saved = self.store.save_revision(replace(draft, lines=(self.original.lines[-1],)))
        with self.assertRaises(StaleRevisionError):
            self.store.submit_plan(draft)
        with self.assertRaises(StaleRevisionError):
            self.store.save_plan(replace(saved, snapshot_id=3, year=2029))
        self.assertEqual(self.store.get_plan("PLAN-2028"), saved)

    def test_deferred_request_survives_opening_draft_editor(self):
        device = self.store.add_item(Item("K1", "Kiosk", department="Sales", record_type="request"))
        order = PurchaseRequest("K1", "Equipment", "Order entry", 1, 45_000, "2027-08-01")
        self.store.save_request(device, order)
        review = Review("kiosk", "K1", "2026-12-13", "Lee", "Medium", "Improve order entry")
        self.store.add_review(review)
        preview = replace(self.original, lines=(*self.original.lines, order.expense(2027, review)))
        self.store.save_revision(revise_expense(preview, "REQ:K1", "defer", 2028))
        self.store.create_plan(2028)
        it = self.open()
        self.select(it, 2028)
        self.assertEqual(it.metric[1].value, "$1,650.00")
        it.toggle(key="revise_1").set_value(True).run()
        self.assertEqual(it.metric[1].value, "$1,650.00")
        self.assertTrue(it.button(key="save_revision").disabled)

    def test_concurrent_creation_and_no_existing_plans(self):
        with patch.dict(os.environ, {"ASSETLOGIC_DB_PATH": str(self.store.path.with_name("empty.db"))}):
            store = Storage(seed_demo=False)
            self.assertIn("No submitted plans", self.open(True).info[0].value)
            # Both forms must see the year as available before either saves it.
            first, stale = self.open(), self.open()
            for page in (first, stale):
                page.number_input(key="new_plan_year").set_value(2031).run()
            for page in (first, stale):
                page.button(key="create_plan").click().run()
                self.assertFalse(page.exception)
            self.assertIn("already exists", stale.warning[0].value)
            self.assertEqual(store.plan_years(), {2031: "PLAN-2031"})
            self.assertEqual(store.plan_history("PLAN-2031"), ((1, "draft", 0),))
