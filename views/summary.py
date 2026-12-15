"""Shared presentation for amounts already calculated by the business rules."""

import streamlit as st


def amount_cards(*figures: tuple[str, str]) -> None:
    """Keep amounts aligned and give long values such as incomplete totals room to wrap."""
    wide = any(len(value) > 12 for _, value in figures)
    with st.grid(len(figures), min_column_width=310 if wide else 182, gap="xsmall"):
        for label, value in figures:
            st.metric(label, value, border=True, height="stretch")
