"""Exercise IT submissions, Finance decisions and CSV downloads through Streamlit."""

import csv
import os
import sqlite3
import unittest
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import streamlit as st
from streamlit.testing.v1 import AppTest

from money import dollars
from planning import revise_expense
from sample_data.p0 import p0_fixture
from storage import Storage
from tests.fixtures import require_record
from tests.fixtures.p0 import p0_store


APP = Path(__file__).resolve().parents[1] / "app.py"


class SubmissionTests(unittest.TestCase):
    """Run independent Streamlit sessions against the same two-device SQLite file."""

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "host.sqlite3"
        env = patch.dict(os.environ, {"ASSETLOGIC_DB_PATH": str(self.path)})
        env.start()
        self.addCleanup(env.stop)
        self.items, self.reviews, self.seed = p0_fixture()
        self.store = p0_store(self.path)

    def open_app(self):
        """Open IT's annual plan in a new session with fresh widget state."""
        # Allow for the first cold Streamlit/table import on Windows.
        app = AppTest.from_file(str(APP), default_timeout=60).run()
        app.segmented_control(key="it_view").set_value("Annual plan").run()
        self.assertFalse(app.exception)
        return app

    def open_finance(self):
        """Switch a separate session to Finance so the IT form stays open."""
        finance = self.open_app()
        finance.segmented_control(key="demo_role").set_value("Finance").run()
        self.assertFalse(finance.exception)
        return finance

    def send_cap(self, finance, amount, reason=""):
        """Submit raw text through the form so validation runs for every cap."""
        finance.text_input[0].set_value(amount)
        finance.text_input[1].set_value(reason)
        finance.button(key="return_cap").click().run()
        self.assertFalse(finance.exception)

    def check_export(self, it, finance, plan):
        """Read the bytes supplied to the real download widget and compare both screens."""
        before = self.path.read_bytes()
        it.button(key="refresh").click().run()
        with patch("streamlit.download_button", wraps=st.download_button) as download:
            finance.button(key="refresh").click().run()
        self.assertFalse(finance.exception)
        download.assert_called_once()
        args = download.call_args.kwargs
        self.assertEqual(args["file_name"],
                         f"{plan.plan_id}-r{plan.revision}-{plan.state}-s{plan.snapshot_id}.csv")
        self.assertEqual(args["mime"], "text/csv")
        rows = list(csv.DictReader(StringIO(args["data"].decode("utf-8"), newline="")))
        self.assertEqual({r["snapshot_id"] for r in rows}, {str(plan.snapshot_id)})
        self.assertEqual({(r["plan_id"], r["revision"], r["state"], r["plan_year"]) for r in rows},
                         {(plan.plan_id, str(plan.revision), plan.state, str(plan.year))})
        totals = {r["measure"]: r for r in rows if r["row_type"] == "summary"}
        quotes = {r["bucket"] or "all": r["unpriced_items"] for r in rows if r["row_type"] == "quotes"}
        lines = [r for r in rows if r["row_type"] == "line"]

        def displayed(measure):
            row = totals[measure]
            value = dollars(int(Decimal(row["amount_usd"]) * 100))
            return value + (" (incomplete)" if row["status"] == "incomplete" else "")

        for page in (it, finance):
            self.assertFalse(page.exception)
            self.assertEqual(page.caption[0].value,
                             f"{plan.plan_id} · Revision {plan.revision} · {plan.state.capitalize()}")
            self.assertEqual([m.value for m in page.metric],
                             [displayed(k) for k in ("required", "planned", "upper")])
            self.assertEqual(page.text[-1].value, f"Critical required: {displayed('critical_required')}")
            if plan.cap_cents is None:
                self.assertIn("Awaiting", page.success[0].value)
                for key in ("cap", "balance", "required_gap", "planned_gap", "upper_gap"):
                    self.assertEqual((totals[key]["amount_usd"], totals[key]["status"]), ("", "awaiting_cap"))
            else:
                self.assertIn(displayed("cap"), page.info[0].value)
                self.assertEqual(page.text[-3].value,
                                 f"Balance after planned costs: {displayed('balance')}"
                                 f"    |    Gap with contingencies: {displayed('upper_gap')}")
                self.assertEqual(page.text[-2].value, f"Required gap: {displayed('required_gap')}"
                                 f"    |    Planned gap: {displayed('planned_gap')}")
            if quotes["all"] != "0":
                self.assertIn(f"Items with pending quotes: {quotes['all']}.", page.warning[0].value)
        finance.download_button[0].click().run()
        self.assertFalse(finance.exception)
        self.assertEqual(self.path.read_bytes(), before)
        return args["data"], totals, quotes, lines

    def test_t2_finance_csv_reconciles_original_revision_and_history(self):
        it, finance = self.open_app(), self.open_finance()
        _, totals, _, _ = self.check_export(it, finance, self.seed)
        self.assertEqual((totals["balance"]["amount_usd"], totals["upper_gap"]["amount_usd"]),
                         ("500.00", "700.00"))
        submitted = self.store.submit_plan(self.seed)
        self.store.return_cap(submitted, 320_000, "Fund both, if needed")
        original = self.store.get_plan(submitted.plan_id)
        first, totals, _, lines = self.check_export(it, finance, original)
        self.assertEqual(totals["cap"]["reason"], original.cap_reason)
        self.assertEqual(totals["planned"]["amount_usd"], "2000.00")
        self.assertEqual(totals["balance"]["amount_usd"], "1200.00")
        self.assertEqual([(r["source_id"], r["expense_id"], r["year"], r["bucket"], r["one_time_usd"])
                          for r in lines], [
            ("RTR-001", "R1", "2027", "required", "2000.00"),
            ("LAP-001", "L1", "2027", "contingency", "1200.00"),
            ("LAP-001", "L1", "2028", "planned", "1200.00"),
        ])
        revised = self.store.save_revision(revise_expense(original, "L1", "planned"))
        second, totals, _, lines = self.check_export(it, finance, revised)
        self.assertNotEqual(first, second)
        self.assertEqual(totals["planned"]["amount_usd"], "3200.00")
        self.assertEqual(totals["balance"]["amount_usd"], "0.00")
        self.assertEqual([(r["expense_id"], r["year"], r["bucket"]) for r in lines],
                         [("R1", "2027", "required"), ("L1", "2027", "planned")])
        for page in (it, finance):
            page.selectbox(key="plan_history").select("Revision 2 · Returned").run()
        self.assertEqual(self.check_export(it, finance, original)[0], first)

    def test_t5_finance_csv_caps_and_partial_quotes(self):
        it, finance = self.open_app(), self.open_finance()
        plan = self.seed
        for cap, gap in ((0, "2000.00"), (180_000, "200.00")):
            pending = self.store.submit_plan(plan)
            self.check_export(it, finance, pending)
            self.store.return_cap(pending, cap)
            plan = self.store.get_plan(pending.plan_id)
            _, totals, _, _ = self.check_export(it, finance, plan)
            self.assertEqual(totals["required_gap"]["amount_usd"], gap)

        reason = 'Support, "urgent"\nNew quote needed'
        # Q1 and Q2 have different missing amounts but count as one unpriced source.
        quote = replace(plan.lines[0], expense_id="Q1", one_time_cents=None,
                        recurring_cents=12_034, reason=reason)
        other = replace(quote, expense_id="Q2", one_time_cents=0, recurring_cents=None)
        revised = self.store.save_revision(replace(plan, lines=(*plan.lines, quote, other)))
        _, totals, quotes, lines = self.check_export(it, finance, revised)
        self.assertEqual(quotes, {"all": "1", "required": "1", "planned": "0", "contingency": "0"})
        self.assertEqual(totals["required"]["amount_usd"], "2120.34")
        self.assertEqual(totals["balance"]["amount_usd"], "-320.34")
        self.assertEqual({r["status"] for k, r in totals.items() if k != "cap"}, {"incomplete"})
        self.assertEqual([(r["reason"], r["priority"], r["one_time_usd"], r["one_time_unknown"],
                           r["recurring_usd"], r["recurring_unknown"]) for r in lines
                          if r["expense_id"].startswith("Q")], [
            (reason, "Critical", "", "True", "120.34", "False"),
            (reason, "Critical", "0.00", "False", "", "True"),
        ])

    def test_finance_round_trip_and_stale_return(self):
        it = self.open_app()
        finance = self.open_finance()
        it.button(key="submit").click().run()
        submitted = self.store.get_plan(self.seed.plan_id)
        finance.button(key="refresh").click().run()
        self.assertEqual(it.caption[0].value, finance.caption[0].value)
        self.assertEqual(finance.caption[0].value, "PLAN-2027 · Revision 1 · Submitted")
        stale = self.open_finance()
        reason = "Fund the router. Hold the laptop's replacement until 2028."
        self.send_cap(finance, "$2,500.00", reason)
        returned = self.store.get_plan(self.seed.plan_id)
        self.assertEqual(returned, replace(submitted, state="returned", revision=2, cap_cents=250_000,
                                           cap_reason=reason, returned_at=returned.returned_at))
        self.assertIsNotNone(returned.returned_at)
        self.assertIn("Awaiting", it.success[0].value)
        it.button(key="refresh").click().run()
        for page in (it, finance, self.open_app(), self.open_finance()):
            self.assertFalse(page.exception)
            self.assertEqual(page.caption[0].value, "PLAN-2027 · Revision 2 · Returned")
            self.assertIn("$2,500.00", page.info[0].value)
            self.assertIn(reason, page.text[0].value)
            self.assertIn("$500.00", page.text[1].value)
            self.assertIn("$700.00", page.text[1].value)
        self.send_cap(stale, "999", "Stale edit")
        self.assertTrue(stale.get("dialog"))
        self.assertIn("already has a Finance response", stale.warning[-1].value)
        self.assertEqual(self.store.get_plan(self.seed.plan_id), returned)
        self.assertEqual(self.store.get_plan(self.seed.plan_id, 1), self.seed)

        it.button(key="submit").click().run()
        next_plan = self.store.get_plan(self.seed.plan_id)
        self.assertEqual((next_plan.revision, next_plan.snapshot_id), (2, 3))
        self.assertIsNone(next_plan.cap_cents)
        self.assertIsNone(next_plan.cap_reason)
        self.assertIsNone(next_plan.returned_at)
        self.assertEqual(self.store.get_plan(self.seed.plan_id, 2), returned)

    def test_invalid_caps_leave_submission_pending_and_zero_is_valid(self):
        submitted = self.store.submit_plan(self.seed)
        finance = self.open_finance()
        for value in ("", "-1", "1.019", "1,2", "NaN", "99999999999999999999"):
            with self.subTest(value=value):
                self.send_cap(finance, value, "Do not save")
                self.assertTrue(finance.error)
                self.assertEqual(self.store.get_plan(submitted.plan_id), submitted)
        self.send_cap(finance, "0", "   ")
        result = self.store.get_plan(submitted.plan_id)
        self.assertEqual(result.cap_cents, 0)
        self.assertIsNone(result.cap_reason)
        self.assertIn("$0.00", finance.info[0].value)

    def test_old_form_cannot_return_cap_to_newer_submission(self):
        original = self.store.submit_plan(self.seed)
        stale = self.open_finance()
        # Advance the plan behind the open form to simulate a late Finance click.
        self.store.return_cap(original, 100_025, "First")
        latest = self.store.submit_plan(self.store.get_plan(original.plan_id))
        self.send_cap(stale, "4000", "Old form")
        self.assertTrue(stale.get("dialog"))
        self.assertIn("Nothing was saved", stale.warning[-1].value)
        self.assertEqual(self.store.get_plan(original.plan_id), latest)
        stale.button(key="review_changes").click().run()
        self.assertFalse(stale.get("dialog"))
        self.assertEqual(stale.text_input[0].value, "")
        self.assertEqual(stale.text_input[1].value, "")
        self.send_cap(stale, "2500.01")
        self.assertEqual(self.store.get_plan(original.plan_id).cap_cents, 250_001)

    def test_only_submit_writes_and_reruns_do_not_duplicate(self):
        it = self.open_app()
        self.assertEqual(it.segmented_control(key="demo_role").value, "IT")
        self.assertEqual([m.value for m in it.metric], ["$2,000.00", "$2,000.00", "$3,200.00"])
        self.assertEqual(list(it.table[0].value["Item"]), ["RTR-001", "LAP-001"])
        it.button(key="refresh").click().run()
        it.run()
        self.assertEqual(self.store.get_plan(self.seed.plan_id), self.seed)

        before = datetime.now(UTC).replace(microsecond=0)
        it.button(key="submit").click().run()
        self.assertFalse(it.exception)
        saved = self.store.get_plan(self.seed.plan_id)
        submitted = datetime.fromisoformat(saved.submitted_at)
        self.assertLessEqual(before, submitted)
        self.assertLessEqual(submitted, datetime.now(UTC))
        self.assertEqual(saved, replace(self.seed, snapshot_id=2, state="submitted",
                                        cap_cents=None, submitted_at=saved.submitted_at))
        self.assertIn(submitted.date().isoformat(), it.caption[1].value)
        it.run()
        it.button(key="refresh").click().run()
        it.segmented_control(key="demo_role").set_value("Finance").run()
        it.segmented_control(key="demo_role").set_value("IT").run()
        it.segmented_control(key="it_view").set_value("Annual plan").run()
        self.assertFalse(it.exception)
        self.assertEqual([b.key for b in it.button], ["refresh"])
        self.open_app()
        self.assertEqual(self.store.get_plan(self.seed.plan_id, 1), self.seed)
        self.assertEqual(self.store.get_plan(self.seed.plan_id), saved)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM plan_revisions").fetchone(), (2,))
            self.assertEqual(db.execute("SELECT count(*) FROM plan_lines").fetchone(), (6,))

    def test_refresh_reads_another_session_and_stale_click_is_rejected(self):
        finance = self.open_app()
        finance.segmented_control(key="demo_role").set_value("Finance").run()
        self.assertEqual([b.key for b in finance.button], ["refresh"])
        self.assertEqual(self.store.get_plan(self.seed.plan_id), self.seed)
        it = self.open_app()
        saved = self.store.submit_plan(self.seed)
        finance.button(key="refresh").click().run()
        self.assertFalse(finance.exception)
        self.assertIn("Revision 1", finance.caption[0].value)
        self.assertIn("Awaiting", finance.success[0].value)
        # Even if Finance has already returned the newer revision, an old
        # button click must not submit that unseen version.
        self.store.return_cap(saved, 0)
        it.button(key="submit").click().run()
        self.assertFalse(it.exception)
        self.assertIn("Nothing was submitted", it.warning[0].value)
        self.assertEqual(self.store.get_plan(saved.plan_id).revision, 2)

    def test_later_edits_leave_dated_snapshot_intact(self):
        it = self.open_app()
        it.button(key="submit").click().run()
        self.assertFalse(it.exception)
        saved = self.store.get_plan(self.seed.plan_id, 2)
        self.store.save_item(replace(self.items[0], name="New router name"))
        self.store.add_review(replace(self.reviews[0], review_id="new", reason="New quote"))
        changed = replace(saved.lines[0], reason="New quote", one_time_cents=189_900)
        self.store.save_plan(replace(saved, snapshot_id=3, state="draft", submitted_at=None,
                                     lines=(changed, *saved.lines[1:])))
        it.button(key="refresh").click().run()
        self.assertFalse(it.exception)
        self.assertEqual(it.metric[0].value, "$1,899.00")
        self.assertEqual(Storage(self.path).get_plan(saved.plan_id, 2), saved)

    def test_t2_it_revises_finance_reads_both_and_stale_save_fails(self):
        it, finance = self.open_app(), self.open_finance()
        it.button(key="submit").click().run()
        finance.button(key="refresh").click().run()
        self.send_cap(finance, "3200", "Allow an earlier replacement")
        original = self.store.get_plan(self.seed.plan_id)
        self.assertEqual(original.lines, self.seed.lines)
        it.button(key="refresh").click().run()
        self.assertEqual(it.metric[1].value, "$2,000.00")
        stale = self.open_app()
        for page in (it, stale):
            page.toggle(key="revise_2").set_value(True).run()
            self.assertTrue(page.button(key="save_revision").disabled)
            page.selectbox(key="decision_2_L1").select("Fund as planned").run()
            self.assertFalse(page.exception)
            self.assertEqual(page.metric[1].value, "$3,200.00")
            self.assertEqual(page.metric[2].value, "$3,200.00")
            self.assertEqual(list(page.table[1].value["Year"]), ["2027", "2028"])
            self.assertEqual(list(page.table[1].value["Preview"])[1], "—")
        self.assertEqual(self.store.get_plan(self.seed.plan_id), original)
        it.button(key="save_revision").click().run()
        self.assertFalse(it.exception)
        it.run()
        stale.button(key="save_revision").click().run()
        self.assertIn("Nothing was saved", stale.warning[0].value)

        reopened = Storage(self.path)
        saved = require_record(reopened.get_plan(original.plan_id))
        self.assertEqual((saved.revision, saved.snapshot_id, saved.state, saved.cap_cents),
                         (2, 3, "revised", 320_000))
        self.assertEqual(saved.lines, (original.lines[0], replace(original.lines[2], year=2027)))
        self.assertEqual(reopened.get_plan(original.plan_id, 2), original)
        finance.button(key="refresh").click().run()
        for page in (finance, self.open_finance()):
            self.assertFalse(page.exception)
            self.assertIn("Revision 2 · Revised", page.caption[0].value)
            self.assertIn("Revised by IT", page.caption[1].value)
            self.assertIn("revision 2", page.info[0].value)
            self.assertIn("$0.00", page.text[1].value)
            totals = page.table[0].value.set_index("Measure")
            self.assertEqual(totals.loc["Planned", "Original · Revision 2"], "$2,000.00")
            self.assertEqual(totals.loc["Planned", "IT update"], "$3,200.00")
            page.selectbox(key="plan_history").select("Revision 2 · Returned").run()
            self.assertFalse(page.exception)
            self.assertIn("Submitted by IT", page.caption[1].value)
            self.assertIn(original.cap_reason, page.text[0].value)
            self.assertEqual(list(page.table[0].value["Category"]), ["Required", "Contingency"])
            self.assertEqual(list(page.table[1].value["Expense"]), ["L1"])
            self.assertEqual([button.key for button in page.button], ["refresh"])
            self.assertFalse(page.toggle)

    def test_defer_reserve_and_reclassify_critical_across_revisions(self):
        it = self.open_app()
        for revision, choice in enumerate(("Defer", "Reserve", "Fund as planned", "Required"), 1):
            it.toggle(key=f"revise_{revision}").set_value(True).run()
            it.selectbox(key=f"decision_{revision}_R1").select(choice).run()
            if choice in ("Defer", "Reserve"):
                it.number_input[0].set_value(2029).run()
                self.assertIn("RTR-001 (R1) is deferred to 2029", it.warning[0].value)
                if choice == "Reserve":
                    self.assertIn("only reserved", it.warning[0].value)
            else:
                self.assertFalse(it.warning)
            it.button(key="save_revision").click().run()
            self.assertFalse(it.exception)
            self.assertIn("revision 1", it.info[0].value)
            current = self.store.get_plan(self.seed.plan_id)
            self.assertEqual((current.revision, current.snapshot_id), (1, revision + 1))
            router = [line for line in current.lines if line.expense_id == "R1"]
            self.assertTrue(all(line.priority == "Critical" for line in router))
            self.assertEqual(sorted((line.year, line.bucket) for line in router), {
                "Defer": [(2029, "planned")],
                "Reserve": [(2027, "contingency"), (2029, "planned")],
                "Fund as planned": [(2027, "planned")],
                "Required": [(2027, "required")],
            }[choice])
        it.selectbox(key="plan_history").select("Revision 1 · Returned").run()
        self.assertFalse(it.toggle)
        self.assertEqual([button.key for button in it.button], ["refresh"])

    def test_revision_keeps_recurring_charges_and_flags_critical_shortfall_and_quote(self):
        router, reserve, purchase = self.seed.lines
        service = replace(purchase, expense_id="S1", one_time_cents=0, recurring_cents=12_000)
        quote = replace(router, expense_id="Q1", one_time_cents=None)
        submitted = self.store.submit_plan(replace(self.seed, lines=(router, reserve, purchase, service, quote)))
        self.store.return_cap(submitted, 180_000)
        original = self.store.get_plan(self.seed.plan_id)
        it = self.open_app()
        it.toggle(key="revise_2").set_value(True).run()
        it.selectbox(key="decision_2_L1").select("Fund as planned").run()
        it.button(key="save_revision").click().run()
        self.assertFalse(it.exception)
        saved = require_record(Storage(self.path).get_plan(original.plan_id))
        self.assertEqual(saved.lines, (router, replace(purchase, year=2027), service, quote))
        self.assertEqual(self.store.get_plan(original.plan_id, 2), original)
        for page in (it, self.open_finance()):
            self.assertFalse(page.exception)
            self.assertIn("RTR-001 (R1) needs review", page.warning[-1].value)
            self.assertIn("RTR-001 (Q1) has a pending quote", page.warning[-1].value)
            self.assertIn("Required gap: $200.00 (incomplete)", page.text[1].value)
            self.assertIn("Critical required: $2,000.00 (incomplete)", page.text[2].value)
            self.assertEqual(list(page.table[-1].value["Expense"]), ["S1"])
            self.assertEqual(list(page.table[-1].value["Recurring"]), ["$120.00"])

    def test_pending_edit_requires_resubmission_and_keeps_the_original_csv(self):
        it = self.open_app()
        it.button(key="submit").click().run()
        original = self.store.get_plan(self.seed.plan_id)
        with patch("streamlit.download_button", wraps=st.download_button) as download:
            finance = self.open_finance()
            first_csv = download.call_args.kwargs["data"]
        self.assertEqual(it.toggle(key="amend_2").label, "Edit submission")
        it.toggle(key="amend_2").set_value(True).run()
        self.assertTrue(it.button(key="save_revision").disabled)
        it.selectbox(key="decision_2_L1").select("Defer").run()
        it.segmented_control(key="demo_role").set_value("Finance").run()
        self.assertEqual(it.segmented_control(key="demo_role").value, "IT")
        self.assertEqual(it.metric[2].value, "$2,000.00")
        finance.button(key="refresh").click().run()
        self.assertEqual(finance.metric[2].value, "$3,200.00")
        it.button(key="discard_plan").click().run()
        self.assertEqual(self.store.get_plan(original.plan_id), original)
        it.toggle(key="amend_2").set_value(True).run()
        self.assertTrue(it.button(key="save_revision").disabled)
        it.selectbox(key="decision_2_L1").select("Defer").run()
        self.assertEqual(it.button(key="save_revision").label, "Resubmit to Finance")
        it.button(key="save_revision").click().run()
        it.button(key="refresh").click().run()
        self.assertFalse(it.exception)
        reopened = Storage(self.path)
        correction = require_record(reopened.get_plan(original.plan_id))
        self.assertEqual(correction, replace(original, snapshot_id=3, submitted_at=correction.submitted_at,
                                             lines=(original.lines[0], original.lines[2])))
        self.assertIsNotNone(correction.submitted_at)
        self.assertEqual(reopened.awaiting_cap(), (2027,))
        self.assertEqual(reopened.get_plan(original.plan_id, 2), original)

        # An open Finance form must not apply the old decision to the new figures.
        self.send_cap(finance, "999", "Stale")
        self.assertTrue(finance.get("dialog"))
        self.assertIn("Nothing was saved", finance.warning[-1].value)
        self.assertEqual([box.value for box in finance.text_input], ["", ""])
        comparison = finance.table[-1].value.set_index("Measure")
        self.assertEqual(list(comparison.loc["With contingencies"]), ["$3,200.00", "$2,000.00"])
        self.assertEqual(list(comparison.loc["Upper gap"]), ["$2,201.00", "$1,001.00"])
        self.assertEqual(reopened.get_plan(original.plan_id), correction)
        finance.button(key="review_changes").click().run()
        self.assertFalse(finance.get("dialog"))
        self.assertEqual(finance.caption[0].value, "PLAN-2027 · Revision 1 · Submitted")
        self.assertEqual(finance.metric[2].value, "$2,000.00")
        self.assertEqual(list(finance.dataframe[0].value["Revision"]), ["1", "1"])
        for page in (it, finance):
            with patch("streamlit.download_button", wraps=st.download_button) as download:
                page.selectbox(key="plan_history").select("Snapshot 2 · Superseded").run()
            self.assertFalse(page.exception)
            self.assertFalse(page.toggle)
            self.assertNotIn("return_cap", [button.key for button in page.button])
            self.assertFalse(page.success)
            self.assertFalse(page.warning)
            self.assertEqual(page.metric[2].value, "$3,200.00")
            if page is finance:
                self.assertEqual(download.call_args.kwargs["data"], first_csv)
        finance.selectbox(key="plan_history").select("Latest").run()
        self.send_cap(finance, "2500", "Use corrected figures")
        self.assertEqual(finance.caption[0].value, "PLAN-2027 · Revision 2 · Returned")
        self.assertFalse(finance.get("dialog"))
        self.assertFalse(reopened.awaiting_cap())
        returned = require_record(reopened.get_plan(original.plan_id, 3))
        self.assertEqual(returned.cap_cents, 250_000)
        self.assertEqual(reopened.get_plan(original.plan_id, 2), original)

    def test_incoming_cap_closes_the_pending_editor_and_blocks_a_late_save(self):
        pending = self.store.submit_plan(self.seed)
        it = self.open_app()
        it.toggle(key="amend_2").set_value(True).run()
        it.selectbox(key="decision_2_L1").select("Defer").run()
        self.store.return_cap(pending, 0, "Pause purchases")
        it.button(key="save_revision").click().run()
        self.assertFalse(it.exception)
        self.assertIn("Nothing was saved", it.warning[0].value)
        self.assertFalse(it.toggle(key="revise_2").value)
        self.assertIn("Pause purchases", it.text[0].value)
        returned = self.store.get_plan(pending.plan_id)
        self.assertEqual((returned.revision, returned.lines, returned.cap_cents), (2, pending.lines, 0))
        it.toggle(key="revise_2").set_value(True).run()
        self.assertTrue(it.button(key="save_revision").disabled)

    def test_changed_reason_without_a_price_change_requires_a_new_review(self):
        submitted = self.store.submit_plan(self.seed)
        finance = self.open_finance()
        blank = self.open_finance()
        manual = self.open_finance()
        router = replace(submitted.lines[0], reason="New support deadline")
        current = self.store.save_revision(replace(submitted, lines=(router, *submitted.lines[1:])))
        self.assertEqual((submitted.revision, current.revision), (1, 1))

        for page, amount in ((finance, "2500"), (blank, "")):
            self.send_cap(page, amount, "Old decision")
            self.assertTrue(page.get("dialog"))
            self.assertTrue(any("totals match" in caption.value for caption in page.caption))
            self.assertEqual(self.store.get_plan(current.plan_id), current)
            page.button(key="review_changes").click().run()
            self.assertFalse(page.get("dialog"))
            self.assertIn(router.reason, list(page.table[0].value["IT reason"]))
            self.assertEqual([box.value for box in page.text_input], ["", ""])

        # Refresh alone loads the changed reason without recording any decision.
        manual.button(key="refresh").click().run()
        self.assertIn(router.reason, list(manual.table[0].value["IT reason"]))
        self.assertEqual(self.store.get_plan(current.plan_id), current)
        self.send_cap(manual, "0", "No funds")
        self.assertFalse(manual.get("dialog"))
        self.assertEqual(manual.caption[0].value, "PLAN-2027 · Revision 2 · Returned")

    def test_finance_overview_separates_pending_years_revisions_and_previous_caps(self):
        self.store.create_plan(2029, carry_forward=False)
        draft = self.store.create_plan(2028)
        self.store.submit_plan(draft)
        submitted = self.store.submit_plan(self.seed)
        self.store.return_cap(submitted, 0)
        returned = self.store.get_plan(submitted.plan_id)
        self.store.save_revision(revise_expense(returned, "L1", "planned"))
        finance = self.open_finance()
        rows = finance.dataframe[0].value
        self.assertEqual(list(rows["Year"]), ["2028", "2027", "2027", "2027"])
        self.assertEqual(list(rows["Status"]), ["Awaiting cap", "Revised by IT",
                                                "Previous cap", "Previous cap"])
        self.assertEqual(list(rows["Balance"]), ["Awaiting cap", "-$3,200.00", "-$2,000.00", "$500.00"])
        self.send_cap(finance, "1200", "Cover the laptop")
        self.assertIn("No requests awaiting a cap", finance.expander[0].label)
        self.assertEqual(finance.dataframe[0].value.iloc[0]["Balance"], "$0.00")
