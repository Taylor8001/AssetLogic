"""Exact USD entry and display for forms, CSV exchange and annual plans."""

import re


def dollars(cents: int | None) -> str:
    if cents is None:
        return "Quote pending"
    whole, fraction = divmod(abs(cents), 100)
    return f"{'-' if cents < 0 else ''}${whole:,}.{fraction:02d}"


def parse_dollars(amount: str) -> int:
    amount = amount.strip()
    if not re.fullmatch(r"\$?(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]{1,2})?", amount):
        raise ValueError("Use a nonnegative dollar amount with at most two decimal places.")
    whole, _, fraction = amount.removeprefix("$").replace(",", "").partition(".")
    return int(whole) * 100 + int(fraction.ljust(2, "0"))
