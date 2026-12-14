"""Shared checks for the records that a test fixture must contain."""

from typing import TypeVar


T = TypeVar("T")


def require_record(record: T | None) -> T:
    """Fail at the lookup if a test's expected record is missing."""
    if record is None:
        raise AssertionError("Expected a saved record in the test database.")
    return record
