"""Check equipment overview counts, drill-down navigation and register ordering."""

import os
import unittest
from dataclasses import replace
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from inventory import equipment_groups, inventory_rows, sort_inventory
from planning import Item
from storage import Storage


APP = Path(__file__).resolve().parents[1] / "app.py"
TODAY = date(2027, 1, 1)


class InventoryTests(unittest.TestCase):
    def test_cards_include_only_matching_active_equipment(self):
        # March 2 is day 60. The deferred laptop's policy date has already passed.
        items = [
            Item("A", "Scanner", purchase_date="2023-03-02", lifespan_years=4,
                 support_end="2026-12-31", warranty_end="2027-01-01"),
            Item("B", "Laptop", category="Laptop", purchase_date="2022-01-01",
                 planned_replacement_date="2027-03-03", warranty_end="2027-03-02",
                 support_end="2027-01-01", replacement_cost_cents=0),
            Item("C", "Overdue", planned_replacement_date="2026-12-01",
                 warranty_end="2026-12-31", replacement_cost_cents=1),
            Item("D", "Undated", warranty_end="2027-03-03"),
            Item("E", "Old device", lifecycle_status="Retired"),
            Item("F", "Software", record_type="subscription"),
            Item("G", "New order", record_type="request"),
        ]
        groups = equipment_groups(items, TODAY)
        self.assertEqual({key: [r.item.item_id for r in rows] for key, rows in groups.items()}, {
            "active": ["A", "B", "C", "D"], "replacement": ["A", "C"],
            "warranty": ["A", "B"], "support": ["A"], "quote": ["A", "D"],
        })

    def test_ordering_keeps_unknowns_last_and_breaks_ties_by_id(self):
        rows = inventory_rows([
            Item("D", "bravo", purchase_date="2023-01-01", purchase_price_cents=100,
                 planned_replacement_date="2030-01-01"),
            Item("C", "Alpha", purchase_date="2023-06-01", purchase_price_cents=0,
                 planned_replacement_date="2028-01-01"),
            Item("B", "Delta", purchase_date="2023-01-01", purchase_price_cents=100,
                 planned_replacement_date="2030-01-01"),
            Item("A", "Charlie"),
        ], TODAY)
        for order, expected in {
            "Device ID": "ABCD", "Device name": "CDAB",
            "Age · oldest first": "BDCA", "Age · newest first": "CBDA",
            "Purchase price · highest first": "BDCA", "Purchase price · lowest first": "CBDA",
            "Replacement date · earliest first": "CBDA", "Replacement date · latest first": "BDCA",
        }.items():
            with self.subTest(order=order):
                result = sort_inventory(rows, order)
                self.assertEqual([r.item.item_id for r in result], list(expected))


class InventoryScreenTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "overview.sqlite3"
        env = patch.dict(os.environ, ASSETLOGIC_DB_PATH=str(path))
        env.start()
        self.addCleanup(env.stop)
        self.store = Storage(path, seed_demo=False)
        self.store.add_item(Item("A", "Laptop", replacement_cost_cents=0))
        self.device = self.store.add_item(Item("B", "Printer", purchase_price_cents=12500))
        self.app = AppTest.from_file(str(APP), default_timeout=60).run()
        self.assertFalse(self.app.exception)

    def test_cards_work_with_no_queue_matches_and_refresh_after_edit(self):
        app = self.app
        app.text_input(key="queue_search").set_value("no match").run()
        self.assertFalse(app.table)
        app.button(key="overview_active").click().run()
        self.assertEqual(app.dataframe[0].value["Device ID"].tolist(), ["A", "B"])
        app.button(key="overview_quote").click().run()
        self.assertEqual(app.selectbox(key="overview_device").options, ["B · Printer"])
        app.button(key="open_overview_device").click().run()
        self.assertEqual(app.selectbox(key="device_id").value, "B")
        self.assertEqual(app.button(key="back_to_queue").label, "Back to equipment overview")
        app.button(key="back_to_queue").click().run()
        self.assertEqual(app.text_input(key="queue_search").value, "no match")
        self.assertEqual(app.selectbox(key="overview_device").value, "B")
        self.store.save_item(replace(self.device, replacement_cost_cents=0))
        app.button(key="refresh").click().run()
        self.assertFalse(app.exception)
        self.assertIn("**0**", app.button(key="overview_quote").label)
        self.assertFalse(app.dataframe)
        self.assertTrue(any("No devices in this group" in c.value for c in app.caption))
        app.button(key="overview_quote").click().run()
        self.assertIsNone(app.session_state["overview_group"])

    def test_register_sorts_both_lists_without_changing_the_open_device(self):
        app = self.app
        app.segmented_control(key="it_view").set_value("Equipment").run()
        app.selectbox(key="inventory_sort").select("Purchase price · highest first").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.dataframe[0].value["Device ID"].tolist(), ["B", "A"])
        self.assertEqual(app.selectbox(key="device_id").options, ["B · Printer", "A · Laptop"])
        self.assertEqual(app.selectbox(key="device_id").value, "A")

    def test_retired_between_display_and_click_opens_the_intended_history(self):
        app = self.app
        app.button(key="overview_quote").click().run()
        self.store.retire_item("B", self.device.revision)
        app.button(key="open_overview_device").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.segmented_control(key="inventory").value, "Retired")
        self.assertEqual(app.selectbox(key="device_id").value, "B")
        app.button(key="back_to_queue").click().run()
        self.assertIn("**1**", app.button(key="overview_active").label)
        self.assertIn("**0**", app.button(key="overview_quote").label)
