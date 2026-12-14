"""Isolated two-device scenario for legacy upgrades and exact P0/T2 checks."""

from sample_data.p0 import p0_fixture
from storage import Storage


def p0_store(path):
    """Seed a fresh test file with only the P0 router, laptop and returned plan."""
    store = Storage(path, seed_demo=False)
    items, reviews, plan = p0_fixture()
    for item in items:
        store.add_item(item)
    for review in reviews:
        store.add_review(review)
    store.save_plan(plan)
    return store
