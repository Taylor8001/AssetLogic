"""Independent annual drafts, selection, billing schedules and Finance history."""

import os
import sqlite3
import unittest
from contextlib import closing
from dataclasses import replace
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import streamlit as st
from streamlit.testing.v1 import AppTest

from plan_csv import export_plan_csv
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

    def test_it_reviews_removal_before_saving_under_existing_cap(self):
        """Funding L1 in 2027 must not silently change the 2028 Finance decision."""
        store = self.store
        submitted = store.submit_plan(store.create_plan(2028))
        store.return_cap(submitted, 150_000, "2028 limit")
        returned = require_record(store.get_plan("PLAN-2028"))
        exported = export_plan_csv(returned)
        it = self.open()
        self.select(it, 2028)
        store.save_revision(revise_expense(self.original, "L1", "planned"))
        it.button(key="refresh").click().run()
        self.assertTrue(any("carried from 2027" in info.value for info in it.info))
        self.assertEqual(it.metric[1].value, "$1,200.00")
        it.toggle(key="revise_2").set_value(True).run()
        remove = next(c for c in it.checkbox if c.key.startswith("carry_change_"))
        self.assertIn("Remove LAP-001", remove.label)
        self.assertFalse(remove.value)
        remove.check().run()
        self.assertEqual(it.metric[1].value, "$0.00")
        self.assertEqual(store.get_plan("PLAN-2028"), returned)
        it.button(key="save_revision").click().run()
        self.assertFalse(it.exception)
        reopened = Storage()
        current = require_record(reopened.get_plan("PLAN-2028"))
        self.assertEqual((current.revision, current.state, current.cap_cents, current.cap_reason),
                         (1, "revised", 150_000, "2028 limit"))
        self.assertEqual(current.lines, ())
        self.assertEqual(export_plan_csv(reopened.get_plan("PLAN-2028", 2)), exported)
        self.assertNotEqual(export_plan_csv(current), exported)
        self.assertFalse(list(reopened.carry_review(current).changes(current.lines)))
        finance = self.open(finance=True)
        self.select(finance, 2028)
        self.assertEqual(finance.metric[1].value, "$0.00")
        self.assertFalse(any(c.key.startswith("carry_change_") for c in finance.checkbox))

    def test_partial_carry_conflict_and_stale_source(self):
        store = self.store
        draft = store.create_plan(2028)
        local = store.save_revision(revise_expense(draft, "L1", "required"))
        revised = revise_expense(self.original, "R1", "defer", 2028)
        upstream = store.save_revision(revise_expense(revised, "L1", "defer", 2029))
        review = store.carry_review(local)
        self.assertEqual([(key, conflict) for key, _, _, conflict in review.changes(local.lines)],
                         [("L1", True), ("R1", False)])
        selected = replace(review, selected=frozenset({"R1"}))
        preview = replace(local, lines=selected.apply(local.lines))
        store.save_revision(revise_expense(upstream, "L1", "defer", 2030))
        with self.assertRaises(StaleRevisionError):
            store.save_revision(preview, carry=selected)
        self.assertEqual(store.get_plan("PLAN-2028"), local)
        latest = replace(store.carry_review(local), selected=frozenset({"R1"}))
        saved = store.save_revision(replace(local, lines=latest.apply(local.lines)), carry=latest)
        self.assertEqual(saved.lines[0], local.lines[0])
        self.assertEqual([line.expense_id for line in saved.lines], ["L1", "R1"])
        remaining = list(Storage().carry_review(saved).changes(saved.lines))
        self.assertEqual([(key, new[0].year, conflict) for key, _, new, conflict in remaining],
                         [("L1", 2030, True)])

    def test_changed_subscription_bill_without_source_plan_edit(self):
        store = self.store
        terms = store.get_subscription("LIC-210")
        bill = terms.expense(2027, store.list_reviews("LIC-210")[-1])
        source = store.save_revision(replace(self.original, lines=(*self.original.lines, bill)))
        draft = store.create_plan(2028)
        store.save_subscription(store.get_item("LIC-210"), replace(terms, confirmed=True))
        review = store.carry_review(draft)
        [(key, old, new, conflict)] = list(review.changes(draft.lines))
        self.assertEqual((key, old[0].recurring_cents, new[0].recurring_cents, conflict),
                         ("SUB:LIC-210", 600_000, 300_000, False))
        it = self.open()
        self.select(it, 2028)
        it.toggle(key="revise_1").set_value(True).run()
        [update] = [c for c in it.checkbox if "LIC-210" in c.label]
        self.assertTrue(update.key.startswith("carry_change_"))
        update.check().run()
        self.assertEqual(it.metric[1].value, "$4,200.00")
        it.button(key="save_revision").click().run()
        self.assertFalse(it.exception)
        saved = require_record(store.get_plan(draft.plan_id))
        self.assertEqual(summarize_plan(saved.lines, 2028).planned_cents, 420_000)
        self.assertEqual(store.get_plan("PLAN-2027"), source)
        self.assertFalse(list(store.carry_review(saved).changes(saved.lines)))

    def test_empty_linked_draft_keeps_source_and_independent_year_stays_empty(self):
        draft = self.store.create_plan(2030)
        self.assertFalse(draft.lines)
        separate = self.store.create_plan(2028, carry_forward=False)
        self.store.save_revision(revise_expense(self.original, "L1", "defer", 2030))
        self.assertIsNone(self.store.carry_review(separate))
        review = self.store.carry_review(draft)
        self.assertEqual(review.source_year, 2027)
        self.assertEqual([key for key, *_ in review.changes(draft.lines)], ["L1"])

    def test_register_replacement_and_carried_purchase_cannot_double_count(self):
        source = self.store.save_revision(revise_expense(self.original, "L1", "planned"))
        draft = self.store.create_plan(2028)
        laptop = replace(self.original.lines[-1], expense_id="EQ:LAP-001", one_time_cents=110_000)
        current = self.store.save_revision(replace(draft, lines=(laptop,)))
        self.store.save_revision(revise_expense(source, "L1", "defer", 2028))
        review = self.store.carry_review(current)
        [(key, old, new, conflict)] = list(review.changes(current.lines))
        self.assertTrue(conflict)
        self.assertEqual((old[0].one_time_cents, new[0].one_time_cents), (110_000, 120_000))
        selected = replace(review, selected=frozenset({key}))
        saved = self.store.save_revision(replace(current, lines=selected.apply(current.lines)),
                                         carry=selected)
        self.assertEqual(len(saved.lines), 1)
        self.assertEqual(saved.lines[0].expense_id, "EQ:LAP-001")
        self.assertFalse(list(self.store.carry_review(saved).changes(saved.lines)))

    def test_older_backup_and_database_preserve_existing_drafts(self):
        draft = self.store.create_plan(2028)
        empty = self.store.create_plan(2029, carry_forward=False)
        old_path = self.store.path.with_name("earlier.sqlite3")
        old_path.write_bytes(self.store.create_backup())
        with closing(sqlite3.connect(old_path)) as db, db:
            db.execute("ALTER TABLE plan_revisions DROP COLUMN carry_baseline")
            db.execute("ALTER TABLE plan_lines DROP COLUMN partial_recurring")
        upload = old_path.read_bytes()
        self.store.restore_backup(upload, self.store.preview_backup(upload))
        for store in (self.store, Storage(old_path)):
            self.assertEqual(store.get_plan(draft.plan_id), draft)
            self.assertIsNone(store.carry_review(empty))
            store.save_revision(revise_expense(self.original, "L1", "planned"))
            self.assertEqual([key for key, *_ in store.carry_review(draft).changes(draft.lines)],
                             ["L1"])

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
