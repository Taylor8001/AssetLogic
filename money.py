"""Exact USD entry and display for forms, CSV exchange and annual plans."""

import re


def dollars(cents: int | None, *, incomplete: bool = False) -> str:
    """Format signed USD cents for display, labeling a missing quote explicitly."""
    if cents is None:
        return "Quote pending"
    whole, fraction = divmod(abs(cents), 100)
    suffix = " (incomplete)" if incomplete else ""
    return f"{'-' if cents < 0 else ''}${whole:,}.{fraction:02d}{suffix}"


def parse_dollars(amount: str) -> int:
    """Convert a nonnegative USD amount to integer cents without rounding.

    Accept an optional dollar sign and grouped thousands. Raise ValueError
    for blanks, invalid grouping or more than two decimal places.
    """
    amount = amount.strip()
    if not re.fullmatch(r"\$?(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]{1,2})?", amount):
        raise ValueError("Use a nonnegative dollar amount with at most two decimal places.")
    whole, _, fraction = amount.removeprefix("$").replace(",", "").partition(".")
    return int(whole) * 100 + int(fraction.ljust(2, "0"))
