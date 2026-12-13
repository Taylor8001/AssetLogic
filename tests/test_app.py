import os
import sqlite3
import unittest
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from sample_data.p0 import p0_fixture
from storage import Storage


APP = Path(__file__).resolve().parents[1] / "app.py"


class SubmissionTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "host.sqlite3"
        env = patch.dict(os.environ, {"ASSETLOGIC_DB_PATH": str(self.path)})
        env.start()
        self.addCleanup(env.stop)
        self.items, self.reviews, self.seed = p0_fixture()
        self.store = Storage(self.path)

    def open_app(self):
        # Allow for the first cold Streamlit/table import on Windows.
        app = AppTest.from_file(str(APP), default_timeout=60).run()
        app.radio(key="it_view").set_value("Annual plan").run()
        self.assertFalse(app.exception)
        return app

    def open_finance(self):
        finance = self.open_app()
        finance.radio[0].set_value("Finance").run()
        self.assertFalse(finance.exception)
        return finance

    def send_cap(self, finance, amount, reason=""):
        finance.text_input[0].set_value(amount)
        finance.text_input[1].set_value(reason)
        finance.button(key="return_cap").click().run()
        self.assertFalse(finance.exception)

    def test_finance_round_trip_and_stale_return(self):
        it = self.open_app()
        finance = self.open_finance()
        it.button(key="submit").click().run()
        submitted = self.store.get_plan(self.seed.plan_id)
        finance.button(key="refresh").click().run()
        self.assertEqual(it.caption[0].value, finance.caption[0].value)
        self.assertEqual(finance.caption[0].value, "PLAN-2027 · Revision 2 · Submitted")
        stale = self.open_finance()
        reason = "Fund the router. Hold the laptop's replacement until 2028."
        self.send_cap(finance, "$2,500.00", reason)
        returned = self.store.get_plan(self.seed.plan_id)
        self.assertEqual(returned, replace(submitted, state="returned", cap_cents=250_000,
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
        self.assertIn("Nothing was saved", stale.warning[0].value)
        self.assertEqual(self.store.get_plan(self.seed.plan_id), returned)
        self.assertEqual(self.store.get_plan(self.seed.plan_id, 1), self.seed)

        it.button(key="submit").click().run()
        next_plan = self.store.get_plan(self.seed.plan_id)
        self.assertEqual(next_plan.revision, 3)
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
        self.store.return_cap(original.plan_id, original.revision, 100_025, "First")
        latest = self.store.submit_plan(self.store.get_plan(original.plan_id))
        self.send_cap(stale, "4000", "Old form")
        self.assertIn("Refresh", stale.warning[0].value)
        self.assertEqual(self.store.get_plan(original.plan_id), latest)
        self.assertEqual(stale.text_input[0].value, "")
        self.assertEqual(stale.text_input[1].value, "")
        self.send_cap(stale, "2500.01")
        self.assertEqual(self.store.get_plan(original.plan_id).cap_cents, 250_001)

    def test_only_submit_writes_and_reruns_do_not_duplicate(self):
        it = self.open_app()
        self.assertEqual(it.radio[0].value, "IT")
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
        self.assertEqual(saved, replace(self.seed, revision=2, state="submitted",
                                        cap_cents=None, submitted_at=saved.submitted_at))
        self.assertIn(submitted.date().isoformat(), it.caption[1].value)
        it.run()
        it.button(key="refresh").click().run()
        it.radio[0].set_value("Finance").run()
        it.radio[0].set_value("IT").run()
        it.radio(key="it_view").set_value("Annual plan").run()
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
        finance.radio[0].set_value("Finance").run()
        self.assertEqual([b.key for b in finance.button], ["refresh"])
        self.assertEqual(self.store.get_plan(self.seed.plan_id), self.seed)
        it = self.open_app()
        saved = self.store.submit_plan(self.seed)
        finance.button(key="refresh").click().run()
        self.assertFalse(finance.exception)
        self.assertIn("Revision 2", finance.caption[0].value)
        self.assertIn("Awaiting", finance.success[0].value)
        # Even if Finance has already returned the newer revision, an old
        # button click must not submit that unseen version.
        self.store.return_cap(saved.plan_id, saved.revision, 0)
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
        self.store.save_plan(replace(saved, revision=3, state="draft", submitted_at=None,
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
        saved = reopened.get_plan(original.plan_id)
        self.assertEqual((saved.revision, saved.state, saved.cap_cents), (3, "revised", 320_000))
        self.assertEqual(saved.lines, (original.lines[0], replace(original.lines[2], year=2027)))
        self.assertEqual(reopened.get_plan(original.plan_id, 2), original)
        finance.button(key="refresh").click().run()
        for page in (finance, self.open_finance()):
            self.assertFalse(page.exception)
            self.assertIn("Revision 3 · Revised", page.caption[0].value)
            self.assertIn("Revised by IT", page.caption[1].value)
            self.assertIn("revision 2", page.info[0].value)
            self.assertIn("$0.00", page.text[1].value)
            totals = page.table[0].value.set_index("Measure")
            self.assertEqual(totals.loc["Planned", "Original · Revision 2"], "$2,000.00")
            self.assertEqual(totals.loc["Planned", "Revision 3"], "$3,200.00")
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
            self.assertEqual(current.revision, revision + 1)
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
        original = replace(self.seed, revision=2, cap_cents=180_000,
                           lines=(router, reserve, purchase, service, quote))
        self.store.save_plan(original)
        it = self.open_app()
        it.toggle(key="revise_2").set_value(True).run()
        it.selectbox(key="decision_2_L1").select("Fund as planned").run()
        it.button(key="save_revision").click().run()
        self.assertFalse(it.exception)
        saved = Storage(self.path).get_plan(original.plan_id)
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
