"""Exercise dated IT assessments across equipment, subscriptions and requests."""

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

from planning import Item, Review
from storage import StaleRevisionError, Storage


APP = Path(__file__).resolve().parents[1] / "app.py"


class ReviewTests(unittest.TestCase):
    """Verify which review appears as latest and how prior decisions are preserved."""

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "reviews.sqlite3"
        env = patch.dict(os.environ, {"ASSETLOGIC_DB_PATH": str(self.path)})
        env.start()
        self.addCleanup(env.stop)
        self.store = Storage(self.path, seed_demo=False)

    def open_page(self, page):
        app = AppTest.from_file(str(APP), default_timeout=60).run()
        app.segmented_control(key="it_view").set_value(page).run()
        self.assertFalse(app.exception)
        return app

    def submit(self, app, review):
        """Use shared field labels so every register follows the same review steps."""

        def field(widgets, label):
            return next(widget for widget in widgets if widget.label == label)

        field(app.date_input, "Review date").set_value(date.fromisoformat(review.reviewed_on))
        field(app.text_input, "Reviewer").set_value(review.reviewer)
        field(app.selectbox, "Priority").select(review.priority)
        field(app.text_area, "Technical reason").set_value(review.reason)
        field(app.text_input, "Owner").set_value(review.owner)
        field(app.text_input, "Next action").set_value(review.next_action)
        field(app.date_input, "Decision deadline").set_value(date.fromisoformat(review.deadline))
        field(app.button, "Save review").click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)

    def test_two_reviews_survive_reopening_for_every_type(self):
        self.store.add_item(Item("EQ-1", "Tablet"))
        for page, kind, item_id in [
            ("Equipment", "equipment", "EQ-1"),
            ("Subscriptions", "subscription", "SUB-1"),
            ("Purchase requests", "request", "REQ-1"),
        ]:
            with self.subTest(page=page):
                app = self.open_page(page)
                if kind != "equipment":
                    app.text_input(key=kind + "_id").set_value(item_id)
                    app.text_input(key=kind + "_name").set_value("Demo " + kind)
                    app.button(key="add_record").click().run()
                    self.assertFalse(app.exception)
                first = Review("first", item_id, "2026-12-10", "Sam", "Medium",
                               "Awaiting vendor details", "Alex", "Request terms", "2026-12-20")
                second = Review("second", item_id, "2026-12-13", "Jo", "High",
                                "Vendor confirmed a change", "Chris", "Check impact", "2026-12-15")
                self.submit(app, first)
                original, = self.store.list_reviews(item_id)
                self.submit(app, second)
                app.button(key="refresh").click().run()
                reopened = self.open_page(page)
                saved = Storage(self.path).list_reviews(item_id)
                self.assertEqual(len(saved), 2)
                self.assertEqual(saved[0], original)
                self.assertEqual(saved[0], replace(first, review_id=original.review_id))
                self.assertEqual(saved[1], replace(second, review_id=saved[1].review_id))
                self.assertNotEqual(saved[0].review_id, saved[1].review_id)
                self.assertTrue(any("Latest assessment" in block.value for block in reopened.markdown))
                self.assertIn("Previous decisions (1)", [e.label for e in reopened.expander])
                displayed = [block.value for block in reopened.text]
                for review, blocks in [(second, displayed[:3]), (first, displayed[3:])]:
                    for value in (review.reviewed_on, review.reviewer, review.priority, review.reason,
                                  review.owner, review.next_action, review.deadline):
                        self.assertIn(value, " ".join(blocks))
                if kind == "equipment":
                    self.assertEqual(next(m.value for m in reopened.metric if m.label == "IT priority"),
                                     "High")
                self.assertEqual([r.item_id for r in self.store.list_items(record_type=kind)], [item_id])
        self.assertEqual([r.item_id for r in self.store.list_items()], ["EQ-1"])

    def test_same_day_follows_save_order_and_backdating_keeps_latest(self):
        self.store.add_item(Item("S", "Licenses", record_type="subscription"))
        # Reverse alphabetical IDs expose any accidental sorting by ID on a tie.
        first = Review("Z", "S", "2026-12-13", "Jo", "Low", "Stable", "Sam", "Check", "2027-01-01")
        second = replace(first, review_id="A", priority="High", reason="New deadline")
        earlier = replace(first, review_id="B", reviewed_on="2026-12-11")
        self.store.add_review(first)
        self.store.add_review(second)
        self.store.add_review(earlier)
        self.assertEqual(Storage(self.path).list_reviews("S"), (earlier, first, second))
        with self.assertRaises(StaleRevisionError):
            self.store.add_review(replace(first, review_id="C"), expected_count=2)
        self.assertEqual(len(self.store.list_reviews("S")), 3)

    def test_legacy_history_upgrades_without_inventing_new_fields(self):
        self.store.add_item(Item("R", "Router"))
        old = Review("REV", "R", "2026-12-12", "Alex", "High", "Needs inspection")
        self.store.add_review(old)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("ALTER TABLE items DROP COLUMN record_type")
            db.execute("ALTER TABLE reviews DROP COLUMN owner")
            db.execute("ALTER TABLE reviews DROP COLUMN next_action")
            db.execute("ALTER TABLE reviews DROP COLUMN deadline")
        upgraded = Storage(self.path)
        self.assertEqual(upgraded.get_item("R").record_type, "equipment")
        self.assertEqual(upgraded.list_reviews("R"), (old,))
        new = replace(old, review_id="NEW", owner="Sam", next_action="Inspect", deadline="2027-01-01")
        upgraded.add_review(new)
        self.assertEqual(Storage(self.path).list_reviews("R"), (old, new))

    def test_incomplete_input_and_retirement(self):
        device = self.store.add_item(Item("R", "Router"))
        app = self.open_page("Equipment")
        next(b for b in app.button if b.label == "Save review").click().run()
        self.assertTrue(app.error)
        self.assertFalse(self.store.list_reviews("R"))
        self.store.retire_item("R", device.revision)
        with self.assertRaises(ValueError):
            self.store.add_review(Review("x", "R", "2026-12-12", "Sam", "Low", "Check"))
