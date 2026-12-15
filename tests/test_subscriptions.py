"""T4 named-seat review, billing and handoff through the shared plan contract."""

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
from planning import Item, Review, summarize_plan, unresolved_critical
from storage import StaleRevisionError, Storage
from subscriptions import Subscription
from tests.fixtures.p0 import p0_store


APP = Path(__file__).resolve().parents[1] / "app.py"
ITEM = Item("LIC-1", "Editor", vendor="Paper Co", department="Design", record_type="subscription")
REVIEW = Review("REV-1", ITEM.item_id, "2027-04-01", "Sam", "Medium", "Unused licenses",
                "Jo", "Confirm renewal", "2027-05-31")
T4 = Subscription(ITEM.item_id, 50, 18, "2027-01-01", "2027-03-31", "Reduce", 25,
                  12_000, "Annual", "2027-07-01", "2027-05-31", "2027-07-01")


class SubscriptionRules(unittest.TestCase):
    """Distinguish potential annual savings from charges due on each billing date."""

    def test_t4_proposal_confirmation_and_effective_renewal(self):
        self.assertEqual(T4.usage_days, 90)
        self.assertEqual(T4.annual_cost(T4.purchased_seats), 600_000)
        self.assertEqual(T4.annual_cost(T4.proposed_seats), 300_000)
        self.assertEqual(T4.savings_cents, 300_000)
        self.assertEqual(T4.seats_on(date(2028, 1, 1)), 50)
        self.assertEqual(T4.scheduled_cents(2027), 600_000)
        confirmed = replace(T4, confirmed=True)
        self.assertEqual(confirmed.seats_on(date(2027, 6, 30)), 50)
        self.assertEqual(confirmed.seats_on(date(2027, 7, 1)), 25)
        self.assertEqual(confirmed.seats_on(date(2028, 7, 1)), 25)
        self.assertEqual(confirmed.bills(2027), ((date(2027, 7, 1), 25, 300_000),))
        self.assertEqual(confirmed.scheduled_cents(2028), 300_000)
        self.assertEqual(replace(confirmed, effective_date="2027-07-02").scheduled_cents(2027), 600_000)

    def test_monthly_charges_split_at_effective_date(self):
        monthly = replace(T4, billing_period="Monthly", unit_price_cents=1_000)
        self.assertEqual(monthly.savings_cents, 300_000)
        self.assertEqual(monthly.scheduled_cents(2027), 600_000)
        confirmed = replace(monthly, confirmed=True)
        self.assertEqual([seats for _, seats, _ in confirmed.bills(2027)], [50]*6 + [25]*6)
        line = confirmed.expense(2027, REVIEW)
        self.assertEqual((line.source_id, line.priority, line.reason), ("LIC-1", "Medium", REVIEW.reason))
        self.assertEqual((line.one_time_cents, line.recurring_cents), (0, 450_000))
        self.assertEqual(summarize_plan([line], 2027).planned_cents, 450_000)
        self.assertEqual(confirmed.scheduled_cents(2028), 300_000)
        # February's shorter month must leave the March billing day at the 31st.
        month_end = replace(monthly, renewal_date="2027-07-31")
        self.assertEqual([day.day for day, _, _ in month_end.bills(2028)][:3], [31, 29, 31])

    def test_renew_cancel_and_missing_price(self):
        renewed = replace(T4, action="Renew", proposed_seats=50, confirmed=True)
        self.assertEqual((renewed.savings_cents, renewed.scheduled_cents(2027)), (0, 600_000))
        cancel = replace(T4, action="Cancel", proposed_seats=0)
        self.assertEqual(cancel.scheduled_cents(2027), 600_000)
        cancelled = replace(cancel, confirmed=True)
        self.assertEqual(cancelled.bills(2027), ())
        self.assertFalse(cancelled.expense(2027, REVIEW).has_purchase)
        monthly = replace(cancelled, billing_period="Monthly", unit_price_cents=1_000)
        self.assertEqual(monthly.scheduled_cents(2027), 300_000)
        self.assertEqual(monthly.scheduled_cents(2028), 0)
        self.assertIsNone(replace(T4, unit_price_cents=None).scheduled_cents(2027))
        self.assertEqual(replace(T4, unit_price_cents=0).scheduled_cents(2027), 0)

    def test_partial_zero_is_distinct_from_all_unknown_or_free(self):
        first = replace(T4, billing_period="Monthly", unit_price_cents=0, confirmed=True)
        later = replace(first, action="Renew", purchased_seats=25, renewal_date="2027-10-01",
                        effective_date="2027-10-01", unit_price_cents=None, history=(first,))
        self.assertEqual(first.scheduled_cost(2027), (0, False))
        self.assertEqual(later.scheduled_cost(2027), (0, True))
        self.assertEqual(later.scheduled_cost(2028), (None, False))
        self.assertFalse(later.expense(2027, REVIEW).has_purchase)

    def test_invalid_seats_and_dates(self):
        for changes in (dict(active_seats=51), dict(active_seats=-1), dict(purchased_seats=-1),
                        dict(proposed_seats=-1), dict(proposed_seats=0), dict(proposed_seats=50),
                        dict(active_seats=18.5), dict(action="Cancel"), dict(action="Renew"),
                        dict(notice_deadline=T4.renewal_date), dict(usage_end="2026-12-31"),
                        dict(effective_date="2027-02-29"), dict(unit_price_cents=-1)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replace(T4, **changes)


class SubscriptionWorkflow(unittest.TestCase):
    """Follow proposals through confirmation and inclusion in saved plan revisions."""

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "host.sqlite3"
        env = patch.dict(os.environ, {"ASSETLOGIC_DB_PATH": str(self.path)})
        env.start()
        self.addCleanup(env.stop)
        self.store = p0_store(self.path)
        self.store.add_item(ITEM)
        self.store.add_review(REVIEW)

    def open_page(self):
        page = AppTest.from_file(str(APP), default_timeout=60).run()
        page.segmented_control(key="it_view").set_value("Subscriptions").run()
        self.assertFalse(page.exception)
        return page

    def test_upgrade_stale_terms_and_duplicate_confirmation(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("DROP TABLE subscription_terms")
        store = Storage(self.path)
        self.assertIsNone(store.get_subscription(ITEM.item_id))
        self.assertEqual(store.list_reviews(ITEM.item_id), (REVIEW,))
        confirmed = replace(T4, confirmed=True)
        with self.assertRaises(ValueError):
            store.save_subscription(ITEM, confirmed)
        saved = store.save_subscription(ITEM, T4)
        with self.assertRaises(StaleRevisionError):
            store.save_subscription(ITEM, replace(T4, active_seats=20))
        with self.assertRaises(ValueError):
            store.save_subscription(saved, replace(confirmed, proposed_seats=24))
        final = store.save_subscription(saved, confirmed)
        with self.assertRaises(StaleRevisionError):
            store.save_subscription(saved, confirmed)
        with self.assertRaises(ValueError):
            store.save_subscription(final, confirmed)
        self.assertEqual(store.get_subscription(ITEM.item_id, saved.revision), T4)
        self.assertEqual(Storage(self.path).get_subscription(ITEM.item_id), confirmed)
        self.assertEqual(len(store.item_history(ITEM.item_id)), 3)

    def test_t4_streamlit_save_confirm_and_reopen(self):
        page = self.open_page()
        key = "terms_LIC-1_1_"
        for name, count in (("purchased", 50), ("active", 51), ("proposed", 25)):
            page.number_input(key=key + name).set_value(count)
        page.text_input(key=key + "price").set_value("120")
        page.selectbox(key=key + "action").select("Reduce")
        for name, day in (("start", T4.usage_start), ("end", T4.usage_end),
                          ("renewal", T4.renewal_date), ("notice", T4.notice_deadline)):
            page.date_input(key=key + name).set_value(date.fromisoformat(day))
        page.button(key="save_proposal").click().run()
        self.assertIn("Active seats", page.error[0].value)
        self.assertIsNone(self.store.get_subscription(ITEM.item_id))
        page.number_input(key=key + "active").set_value(18)
        page.button(key="save_proposal").click().run()
        self.assertFalse(page.exception)
        self.assertEqual(self.store.get_subscription(ITEM.item_id), T4)
        self.assertIn("18 active over 90 days", page.text[0].value)
        self.assertEqual([m.value for m in page.metric], ["$6,000.00", "$3,000.00", "$3,000.00"])
        self.assertEqual(page.metric[2].label, "Potential annual savings")
        page.date_input(key="asof_LIC-1").set_value(date(2027, 6, 30)).run()
        next(c for c in page.checkbox if c.key.endswith("_consent")).check().run()
        page.button(key="confirm_terms").click().run()
        self.assertFalse(page.exception)
        self.assertEqual(page.metric[0].value, "$6,000.00")
        for app in (page, self.open_page()):
            app.date_input(key="asof_LIC-1").set_value(date(2027, 7, 1)).run()
            app.button(key="refresh").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.metric[0].value, "$3,000.00")
            self.assertEqual(app.metric[2].label, "Applied annual savings")
            self.assertEqual(app.metric[2].value, "$3,000.00")
            self.assertEqual(list(app.table[0].value["Seats"]), [25])
        self.assertEqual(len(self.store.item_history(ITEM.item_id)), 3)
        self.assertEqual(self.store.list_reviews(ITEM.item_id), (REVIEW,))

    def test_second_renewal_preserves_first_rate_and_seats_until_confirmed(self):
        first = self.store.save_subscription(ITEM, T4)
        locked = self.store.save_subscription(first, replace(T4, confirmed=True))
        page = self.open_page()
        prefix = f"terms_LIC-1_{locked.revision}_"
        page.toggle(key=prefix + "editing").set_value(True).run()
        self.assertTrue(page.number_input(key=prefix + "purchased").disabled)
        self.assertEqual(page.number_input(key=prefix + "purchased").value, 25)
        self.assertIsNone(page.number_input(key=prefix + "active").value)
        page.number_input(key=prefix + "active").set_value(17)
        page.number_input(key=prefix + "proposed").set_value(20)
        page.selectbox(key=prefix + "action").select("Reduce")
        page.text_input(key=prefix + "price").set_value("125")
        for key, day in (("start", "2028-01-01"), ("end", "2028-03-31"),
                         ("notice", "2028-05-31"), ("renewal", "2028-07-01")):
            page.date_input(key=prefix + key).set_value(date.fromisoformat(day))
        page.button(key="save_proposal").click().run()
        self.assertFalse(page.exception)
        pending = self.store.get_subscription(ITEM.item_id)
        self.assertEqual(pending.scheduled_cents(2028), 300_000)
        self.assertEqual(pending.savings_cents, 50_000)
        current = self.store.get_item(ITEM.item_id)
        with self.assertRaises(ValueError):
            self.store.save_subscription(current, replace(pending, effective_date=T4.effective_date))
        with self.assertRaises(ValueError):
            self.store.save_subscription(current, replace(pending, purchased_seats=50))
        next(c for c in page.checkbox if c.key.endswith("_consent")).check().run()
        page.button(key="confirm_terms").click().run()
        self.assertFalse(page.exception)
        reopened = Storage(self.path)
        terms = reopened.get_subscription(ITEM.item_id)
        self.assertEqual(terms.history, (reopened.get_subscription(ITEM.item_id, locked.revision),))
        self.assertEqual([terms.scheduled_cents(y) for y in (2026, 2027, 2028, 2029)],
                         [600_000, 300_000, 250_000, 250_000])
        self.assertEqual(terms.annual_cost_on(date(2028, 6, 30)), 300_000)
        self.assertEqual(terms.annual_cost_on(date(2028, 7, 1)), 250_000)
        with self.assertRaises(StaleRevisionError):
            reopened.save_subscription(current, replace(pending, confirmed=True))
        self.assertIn("Previous agreements", [e.label for e in self.open_page().expander])

    def test_monthly_cancellation_and_restart_have_disjoint_bills(self):
        item = ITEM
        monthly = replace(T4, billing_period="Monthly", unit_price_cents=1000)
        cancel = replace(monthly, action="Cancel", purchased_seats=25, proposed_seats=0,
                         renewal_date="2027-09-01", effective_date="2027-09-01")
        restart = replace(monthly, action="Renew", purchased_seats=20, proposed_seats=20,
                          renewal_date="2027-12-01", effective_date="2027-12-01", unit_price_cents=1100)
        for decision in (monthly, cancel, restart):
            proposed = self.store.save_subscription(item, decision)
            if decision == restart:
                self.assertEqual(self.store.get_subscription(item.item_id).scheduled_cents(2028), 0)
            item = self.store.save_subscription(proposed, replace(decision, confirmed=True))
        terms = Storage(self.path).get_subscription(item.item_id)
        self.assertEqual([day.month for day, _, _ in terms.bills(2027)], [*range(1, 9), 12])
        self.assertEqual(terms.scheduled_cents(2027), 6 * 50_000 + 2 * 25_000 + 22_000)
        self.assertEqual(terms.scheduled_cents(2028), 12 * 22_000)
        self.assertEqual(terms.seats_on(date(2027, 10, 1)), 0)

    def test_partial_monthly_quote_survives_plan_finance_csv_and_restore(self):
        monthly = replace(T4, billing_period="Monthly", unit_price_cents=1_000)
        october = replace(monthly, action="Renew", purchased_seats=25, unit_price_cents=None,
                          renewal_date="2027-10-01", effective_date="2027-10-01")
        item = ITEM
        for decision in (monthly, october):
            proposed = self.store.save_subscription(item, decision)
            item = self.store.save_subscription(proposed, replace(decision, confirmed=True))
        self.store.add_review(replace(REVIEW, review_id="urgent", priority="Critical"))
        app = self.open_page()
        self.assertTrue(any("$3,750.00 (incomplete)" in t.value for t in app.text))
        app.segmented_control(key="it_view").set_value("Annual plan").run()
        app.toggle(key="revise_1").set_value(True).run()
        app.checkbox[0].check().run()
        expected = ["$5,750.00 (incomplete)"] * 2 + ["$6,950.00 (incomplete)"]
        self.assertEqual([m.value for m in app.metric], expected)
        app.button(key="save_revision").click().run()
        app.segmented_control(key="demo_role").set_value("Finance").run()
        self.assertEqual([m.value for m in app.metric], expected)
        saved = Storage(self.path).get_plan("PLAN-2027")
        summary = summarize_plan(saved.lines, saved.year, saved.cap_cents)
        self.assertEqual((summary.unpriced_count, summary.unpriced_critical_required_count), (1, 1))
        self.assertTrue(any("LIC-1" in issue and "pending quote" in issue
                            for issue in unresolved_critical(saved, summary)))
        rows = list(csv.DictReader(StringIO(export_plan_csv(saved).decode())))
        line, = [row for row in rows if row["source_id"] == ITEM.item_id]
        self.assertEqual((line["recurring_usd"], line["recurring_unknown"]), ("3750.00", "True"))
        totals = {row["measure"]: row for row in rows if row["row_type"] == "summary"}
        for key, value in (("planned", "5750.00"), ("upper", "6950.00"),
                           ("balance", "-3250.00"), ("upper_gap", "4450.00")):
            self.assertEqual((totals[key]["amount_usd"], totals[key]["status"]), (value, "incomplete"))
        backup = self.store.create_backup()
        other = Storage(self.path.with_name("restore.sqlite3"))
        other.restore_backup(backup, other.preview_backup(backup))
        self.assertEqual(other.get_plan(saved.plan_id), saved)
        self.assertEqual(len(other.get_plan(saved.plan_id, 1).lines), 3)

    def test_carry_recalculates_partial_bills_for_each_year(self):
        monthly = replace(T4, billing_period="Monthly", unit_price_cents=1_000)
        july = replace(monthly, action="Renew", purchased_seats=25, unit_price_cents=None,
                       renewal_date="2028-07-01", effective_date="2028-07-01")
        item = ITEM
        for decision in (monthly, july):
            proposed = self.store.save_subscription(item, decision)
            item = self.store.save_subscription(proposed, replace(decision, confirmed=True))
        terms = self.store.get_subscription(ITEM.item_id)
        plan = self.store.get_plan("PLAN-2027")
        self.store.save_revision(replace(plan, lines=(*plan.lines, terms.expense(2027, REVIEW))))
        for year, amount, partial in ((2028, 150_000, True), (2029, None, False)):
            draft = self.store.create_plan(year)
            line, = [entry for entry in draft.lines if entry.source_id == ITEM.item_id]
            self.assertEqual((line.recurring_cents, line.partial_recurring), (amount, partial))
            self.assertEqual(summarize_plan(draft.lines, year).unpriced_count, 1)
            self.assertFalse(list(self.store.carry_review(draft).changes(draft.lines)))

    def test_confirmation_in_another_session_invalidates_preview(self):
        item = self.store.save_subscription(ITEM, T4)
        original = self.store.get_plan("PLAN-2027")
        app = self.open_page()
        app.segmented_control(key="it_view").set_value("Annual plan").run()
        app.toggle(key="revise_1").set_value(True).run()
        app.checkbox[0].check().run()
        self.assertEqual(app.metric[1].value, "$8,000.00")
        Storage(self.path).save_subscription(item, replace(T4, confirmed=True))
        app.button(key="save_revision").click().run()
        self.assertIn("Nothing was saved", app.warning[0].value)
        self.assertEqual(self.store.get_plan(original.plan_id), original)
        app.checkbox[0].check().run()
        self.assertEqual(app.metric[1].value, "$5,000.00")
        app.button(key="save_revision").click().run()
        self.assertEqual(self.store.get_plan(original.plan_id).lines[-1].recurring_cents, 300_000)

    def test_plan_uses_bills_once_and_keeps_previous_revision(self):
        monthly = replace(T4, billing_period="Monthly", unit_price_cents=1_000)
        item = self.store.save_subscription(ITEM, monthly)
        app = AppTest.from_file(str(APP), default_timeout=60).run()
        app.segmented_control(key="it_view").set_value("Annual plan").run()
        # Confirm between saves. Only the second preview uses 25 seats from July on.
        for revision, amount in ((1, 600_000), (2, 450_000)):
            app.toggle(key=f"revise_{revision}").set_value(True).run()
            app.checkbox[0].check().run()
            app.button(key="save_revision").click().run()
            self.assertFalse(app.exception)
            plan = self.store.get_plan("PLAN-2027")
            self.assertEqual([line.recurring_cents for line in plan.lines if line.source_id == ITEM.item_id],
                             [amount])
            if revision == 1:
                self.store.save_subscription(item, replace(monthly, confirmed=True))
        self.assertEqual(self.store.get_plan("PLAN-2027", 2).lines[-1].recurring_cents, 600_000)
        app.toggle(key="revise_3").set_value(True).run()
        self.assertFalse(app.checkbox)
        self.assertTrue(app.button(key="save_revision").disabled)
