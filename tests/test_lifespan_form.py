"""Exercise IT's per-device lifespan choice through the equipment register."""

import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from storage import Storage


APP = Path(__file__).resolve().parents[1] / "app.py"


class LifespanFormTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "inventory.sqlite3"
        env = patch.dict(os.environ, {"ASSETLOGIC_DB_PATH": str(path)})
        env.start()
        self.addCleanup(env.stop)
        self.store = Storage(path, seed_demo=False)

    def open_register(self):
        app = AppTest.from_file(str(APP), default_timeout=60).run()
        app.segmented_control(key="it_view").set_value("Equipment").run()
        self.assertFalse(app.exception)
        return app

    def test_save_override_clear_and_preserve_planned_date(self):
        app = self.open_register()
        app.segmented_control(key="inventory").set_value("Add device").run()
        for field, value in {
            "item_id": "LT-1", "name": "Test laptop", "category": "Laptop",
            "purchase_date": "2024-02-29", "planned_replacement_date": "2030-06-01",
        }.items():
            app.text_input(key="new_device_" + field).set_value(value)
        app.number_input(key="new_device_lifespan_years").set_value(4)
        app.button(key="save_device").click().run()
        self.assertFalse(app.exception)
        reopened = self.open_register()
        metrics = {m.label: m.value for m in reopened.metric}
        self.assertEqual(metrics["Policy recommendation"], "2028-02-29")
        self.assertEqual(metrics["Forecast date"], "2030-06-01")
        self.assertIn("4-year lifespan · Device setting", [c.value for c in reopened.caption])

        editor = reopened.number_input(key="device_LT-1_1_lifespan_years")
        self.assertEqual(editor.value, 4)
        editor.set_value(None)
        reopened.button(key="save_device").click().run()
        self.assertFalse(reopened.exception)
        metrics = {m.label: m.value for m in reopened.metric}
        self.assertEqual(metrics["Policy recommendation"], "2027-02-28")
        self.assertEqual(metrics["Forecast date"], "2030-06-01")
        self.assertIn("3-year lifespan · Category default", [c.value for c in reopened.caption])
        changes = self.store.item_history("LT-1")
        self.assertEqual([change.item.lifespan_years for change in changes], [4, None])
        history = reopened.dataframe[-1].value
        self.assertEqual(history.loc[0, "Before"], "4")
        self.assertEqual(history.loc[0, "After"], "Category default")

        reopened.checkbox(key="retire_LT-1_2").check().run()
        reopened.button(key="retire_device").click().run()
        self.assertFalse(reopened.exception)
        self.assertTrue(reopened.number_input(key="device_LT-1_3_lifespan_years").disabled)
