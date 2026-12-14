"""T4 named-seat review, billing and handoff through the shared plan contract."""

import os
import sqlite3
import unittest
from contextlib import closing
from dataclasses import replace
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from planning import Item, Review, summarize_plan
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
