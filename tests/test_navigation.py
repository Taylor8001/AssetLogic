"""Exercise navigation and destructive actions with a fresh disposable demo."""

import os
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from storage import Storage
from subscriptions import Subscription
from tests.fixtures import require_record


class NavigationTests(unittest.TestCase):
    """Follow the user across reruns and check the actual saved state."""

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = patch.dict(os.environ, {"ASSETLOGIC_DB_PATH": str(Path(temp.name) / "demo.sqlite3")})
        env.start()
        self.addCleanup(env.stop)
        self.store = Storage()
        self.app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"),
                                     default_timeout=30).run()
        self.assertFalse(self.app.exception)

    def switch(self, name, key="it_view"):
        self.app.segmented_control(key=key).set_value(name).run()
        self.assertFalse(self.app.exception)

    def test_queue_restores_filters_and_valid_selection_across_roles(self):
        app = self.app
        app.text_input(key="queue_search").set_value("LAP").run()
        for field, value in (("type", "Equipment"), ("department", "Design"), ("status", "Active")):
            app.selectbox(key="queue_" + field).select(value).run()
        app.button(key="show_Medium").click().run()
        app.button(key="open_record").click().run()
        self.switch("Finance", "demo_role")
        self.switch("IT", "demo_role")
        self.assertEqual(app.segmented_control(key="it_view").value, "Equipment")
        self.assertEqual(app.selectbox(key="device_id").value, "LAP-001")
        self.assertIn("LAP-001 · Laptop", app.selectbox(key="device_id").options)
        app.button(key="back_to_queue").click().run()
        self.assertEqual(app.text_input(key="queue_search").value, "LAP")
        self.assertEqual([box.value for box in app.selectbox],
                         ["Equipment", "Design", "Active", "Medium", "LAP-001"])
        laptop = require_record(self.store.get_item("LAP-001"))
        self.store.retire_item("LAP-001", laptop.revision)
        app.button(key="refresh").click().run()
        self.assertFalse(app.exception)
        self.assertNotIn("open_record", [b.key for b in app.button])
        app.button(key="clear_queue").click().run()
        self.assertEqual(app.selectbox(key="queue_record").value, "RTR-001")

    def test_unsaved_preview_blocks_every_exit_until_discarded(self):
        app = self.app
        original = require_record(self.store.get_plan("PLAN-2027"))
        pending = self.store.submit_plan(original)
        self.store.return_cap(pending, 250_000)
        saved = self.store.get_plan("PLAN-2027")
        self.switch("Annual plan")
        app.toggle(key="revise_2").set_value(True).run()
        app.selectbox(key="decision_2_L1").select("Defer").run()
        for group, key, value in (
            ("segmented_control", "it_view", "Equipment"),
            ("segmented_control", "demo_role", "Finance"),
            ("selectbox", "plan_history", "Revision 1 · Returned"),
            ("toggle", "revise_2", False),
        ):
            getattr(app, group)(key=key).set_value(value).run()
            self.assertFalse(app.exception)
            self.assertIn("unsaved", app.warning[0].value)
            self.assertEqual(app.metric[2].value, "$2,000.00")
            self.assertEqual(self.store.get_plan("PLAN-2027"), saved)
        app.button(key="discard_plan").click().run()
        self.assertEqual(app.metric[2].value, "$3,200.00")
        self.switch("Equipment")
        self.assertEqual(app.segmented_control(key="it_view").value, "Equipment")

    def test_draft_fallback_empty_submission_and_pending_years(self):
        app = self.app
        self.store.create_plan(2028, carry_forward=False)
        self.switch("Annual plan")
        app.selectbox(key="plan_year").select("2028").run()
        self.assertNotIn("submit", [b.key for b in app.button])
        self.switch("Finance", "demo_role")
        self.assertEqual(app.selectbox(key="plan_year").value, "2027")
        self.assertTrue(any("2028 plan is an IT draft" in b.value for b in app.markdown))
        self.switch("IT", "demo_role")
        self.assertEqual(app.selectbox(key="plan_year").value, "2028")
        app.checkbox(key="empty_PLAN-2028_1").check().run()
        app.button(key="submit").click().run()
        self.switch("Finance", "demo_role")
        self.assertEqual(app.selectbox(key="plan_year").value, "2028")
        app.selectbox(key="plan_year").select("2027").run()
        self.assertIn("2028 · Awaiting cap", app.selectbox(key="plan_year").options)
        self.assertEqual(self.store.awaiting_cap(), (2028,))
        self.store.return_cap(require_record(self.store.get_plan("PLAN-2028")), 0)
        app.button(key="refresh").click().run()
        self.assertFalse(self.store.awaiting_cap())
        self.assertIn("2028", app.selectbox(key="plan_year").options)

    def test_subscription_never_confirms_a_hidden_previous_seat_count(self):
        self.switch("Subscriptions")
        app = self.app
        key = "terms_LIC-210_2_"
        app.checkbox(key=key + "consent").check().run()
        app.toggle(key=key + "editing").set_value(True).run()
        app.number_input(key=key + "proposed").set_value(24)
        self.assertNotIn("confirm_terms", [b.key for b in app.button])
        app.button(key="cancel_save_proposal").click().run()
        original = self.store.get_subscription("LIC-210")
        assert isinstance(original, Subscription)
        self.assertEqual(original.proposed_seats, 25)
        self.assertFalse(app.checkbox(key=key + "consent").value)
        app.toggle(key=key + "editing").set_value(True).run()
        app.number_input(key=key + "proposed").set_value(24)
        app.button(key="save_proposal").click().run()
        consent = app.checkbox(key="terms_LIC-210_3_consent")
        self.assertIn("24 seats", consent.label)
        self.assertIn("$2,880.00", consent.label)
        self.assertFalse(consent.value)
        consent.check().run()
        app.button(key="confirm_terms").click().run()
        terms = self.store.get_subscription("LIC-210")
        assert isinstance(terms, Subscription)
        self.assertEqual((terms.confirmed, terms.proposed_seats), (True, 24))

    def test_cancel_device_resets_fields_and_retirement_needs_confirmation(self):
        self.switch("Equipment")
        app = self.app
        device_id = app.selectbox(key="device_id").value
        assert isinstance(device_id, str)
        item = require_record(self.store.get_item(device_id))
        key = f"device_{item.item_id}_{item.revision}_location"
        app.text_input(key=key).set_value("Changed")
        app.button(key="cancel_save_device").click().run()
        self.assertEqual(app.text_input(key=key).value, item.location)
        self.assertNotIn("retire_device", [b.key for b in app.button])
        self.assertEqual(self.store.get_item(item.item_id), item)

    def test_comparison_identifies_changed_priority_and_reason_at_same_cost(self):
        original = require_record(self.store.get_plan("PLAN-2027"))
        router, *rest = original.lines
        changed = replace(router, priority="High", reason="Fallback link available")
        self.store.save_revision(replace(original, lines=(changed, *rest)))
        self.switch("Finance", "demo_role")
        row = self.app.table[1].value.iloc[0]
        self.assertIn(router.reason, row["Original · Revision 1"])
        self.assertIn(changed.reason, row["IT update"])
        self.assertIn("High", row["IT update"])
