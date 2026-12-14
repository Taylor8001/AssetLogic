"""P5 fresh host, live register decisions and isolated T2 submission."""

import os
import sqlite3
import unittest
from contextlib import closing
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from lifecycle import evaluate_lifecycle
from planning import PRIORITIES, summarize_plan
from sample_data.p0 import p0_fixture
from storage import Storage


APP = Path(__file__).resolve().parents[1] / "app.py"


class DemoTests(unittest.TestCase):
    """Check that fresh installs preserve the T2 baseline and restarts keep edits."""

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "demo.sqlite3"
        env = patch.dict(os.environ, {"ASSETLOGIC_DB_PATH": str(self.path)})
        env.start()
        self.addCleanup(env.stop)

    def start(self):
        """Launch a new Streamlit test session on this test's existing database path."""
        app = AppTest.from_file(str(APP), default_timeout=60).run()
        self.assertFalse(app.exception)
        return app

    def test_fresh_queue_and_dated_decisions(self):
        app = self.start()
        queue = app.table[0].value.set_index("ID")
        self.assertEqual(list(queue["Priority"]), list(PRIORITIES))
        self.assertIn("Missing replacement price", queue.loc["SW-001", "Flags"])
        self.assertIn("Notice", queue.loc["LIC-210", "Due"])
        store = Storage()
        self.assertFalse(store.list_items(record_type="request"))
        self.assertIsNone(store.get_item("CAM-1"))
        reviews = [r for key in queue.index for r in store.list_reviews(key)]
        weeks = {date.fromisoformat(r.reviewed_on).isocalendar()[:2] for r in reviews}
        self.assertGreaterEqual(len(weeks), 6)
        self.assertTrue(all(r.owner and r.next_action and r.deadline for r in reviews))
        self.assertEqual([r.priority for r in store.list_reviews("RTR-001")], ["High", "Severe", "Critical"])
        history = store.item_history("LAP-001")
        self.assertEqual([c.item.planned_replacement_date for c in history], ["2027-02-28", "2028-06-01"])
        lifecycle = evaluate_lifecycle(history[-1].item, date(2026, 12, 13))
        self.assertEqual((lifecycle.policy_date, lifecycle.forecast_date), ("2027-02-28", "2028-06-01"))
        self.assertIsNone(store.get_subscription("LIC-210", 1))
        terms = store.get_subscription("LIC-210")
        self.assertEqual((terms.purchased_seats, terms.active_seats, terms.proposed_seats,
                          terms.usage_days, terms.savings_cents), (50, 18, 25, 90, 300_000))
        self.assertFalse(terms.confirmed)

    def test_t2_stays_isolated_after_license_confirmation(self):
        app = self.start()
        app.segmented_control(key="it_view").set_value("Subscriptions").run()
        self.assertEqual([m.value for m in app.metric], ["$6,000.00", "$3,000.00", "$3,000.00"])
        next(c for c in app.checkbox if c.key.endswith("_consent")).check().run()
        app.button(key="confirm_terms").click().run()
        self.assertEqual(Storage().get_subscription("LIC-210").scheduled_cents(2027), 300_000)
        app.segmented_control(key="it_view").set_value("Annual plan").run()
        app.toggle(key="revise_1").set_value(True).run()
        self.assertFalse(app.exception)
        self.assertFalse(app.checkbox[0].value)
        self.assertTrue(app.button(key="save_revision").disabled)
        self.assertEqual([m.value for m in app.metric], ["$2,000.00", "$2,000.00", "$3,200.00"])
        app.toggle(key="revise_1").set_value(False).run()
        app.button(key="submit").click().run()
        self.assertFalse(app.exception)
        store = Storage()
        original = store.get_plan("PLAN-2027", 1)
        self.assertEqual((original.state, original.cap_cents), ("returned", 250_000))
        self.assertLess(original.submitted_at, original.returned_at)
        self.assertTrue(original.cap_reason)
        self.assertEqual(original.lines, p0_fixture()[2].lines)
        totals = summarize_plan(original.lines, original.year, original.cap_cents)
        self.assertEqual((totals.balance_cents, totals.upper_gap_cents, totals.unpriced_count),
                         (50_000, 70_000, 0))
        self.assertEqual(store.get_plan("PLAN-2027", 2).lines, original.lines)

    def test_two_more_startups_keep_live_quote_and_all_rows(self):
        app = self.start()
        app.button(key="show_Severe").click().run()
        app.button(key="open_record").click().run()
        app.text_input(key="device_SW-001_1_replacement_cost_cents").set_value("935.25")
        app.button(key="save_device").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(Storage().get_item("SW-001").replacement_cost_cents, 93_525)
        saved = self.path.read_bytes()
        for _ in range(2):
            reopened = self.start()
            queue = reopened.table[0].value.set_index("ID")
            self.assertNotIn("Missing", queue.loc["SW-001", "Flags"])
            self.assertEqual(Storage().get_item("SW-001").replacement_cost_cents, 93_525)
            self.assertEqual(self.path.read_bytes(), saved)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
            counts = db.execute("""
                SELECT (SELECT count(*) FROM items), (SELECT count(*) FROM item_history),
                       (SELECT count(*) FROM reviews), (SELECT count(*) FROM subscription_terms),
                       (SELECT count(*) FROM plan_revisions), (SELECT count(*) FROM plan_lines)
            """).fetchone()
            self.assertEqual(counts, (5, 8, 11, 1, 1, 3))
