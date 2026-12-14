"""Finance report for one saved annual plan, including its linked schedule."""

import csv
from io import StringIO

from planning import PlanRevision, summarize_plan


HEADERS = (
    "row_type", "plan_id", "revision", "snapshot_id", "state", "plan_year", "year",
    "measure", "amount_usd", "status", "unpriced_items",
    "source_id", "expense_id", "bucket", "priority", "one_time_usd", "recurring_usd",
    "one_time_unknown", "recurring_unknown", "reason",
)


def _usd(cents: int | None) -> str:
    """Format signed cents exactly, leaving an unknown amount blank."""
    if cents is None:
        return ""
    whole, fraction = divmod(abs(cents), 100)
    return f"{'-' if cents < 0 else ''}{whole}.{fraction:02d}"


def _text(value: str) -> str:
    # Keep user-entered text from being interpreted as a spreadsheet formula.
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value


def export_plan_csv(plan: PlanRevision) -> bytes:
    """Return a UTF-8 Finance report computed solely from the supplied revision.

    Summary and quote rows cover the selected plan year. Line rows include
    the full schedule so a reviewer can follow one expense ID from a reserve
    to a later purchase. Filter lines by year to reconcile the annual totals.
    """
    summary = summarize_plan(plan.lines, plan.year, plan.cap_cents)
    output = StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=HEADERS)
    writer.writeheader()
    # Multiple IT saves can share a Finance revision. Before the first cap
    # there is no assigned revision, but the snapshot is still traceable.
    common = dict(plan_id=_text(plan.plan_id), revision=plan.revision or "",
                  snapshot_id=plan.snapshot_id, state=plan.state, plan_year=plan.year, year=plan.year)

    def amount(measure, cents, incomplete=False, reason=""):
        # A missing cap leaves comparisons blank. A missing quote still
        # allows a subtotal of the known charges, marked incomplete.
        status = "awaiting_cap" if cents is None else "incomplete" if incomplete else "complete"
        writer.writerow(dict(common, row_type="summary", measure=measure, amount_usd=_usd(cents),
                             status=status, reason=_text(reason)))

    amount("cap", plan.cap_cents, reason=plan.cap_reason or "")
    incomplete = summary.incomplete_fields
    for measure in ("critical_required", "required", "planned", "upper", "balance",
                    "required_gap", "planned_gap", "upper_gap"):
        field = f"{measure}_cents"
        amount(measure, getattr(summary, field), field in incomplete)

    # One item can lack quotes in multiple buckets. Use the distinct overall count.
    writer.writerow(dict(common, row_type="quotes", measure="all", unpriced_items=summary.unpriced_count))
    for bucket, count in summary.unpriced_by_bucket.items():
        writer.writerow(dict(common, row_type="quotes", bucket=bucket, unpriced_items=count))

    for line in sorted(plan.lines, key=lambda line: line.year):
        writer.writerow(dict(
            common, row_type="line", year=line.year, source_id=_text(line.source_id),
            expense_id=_text(line.expense_id), bucket=line.bucket, priority=line.priority,
            reason=_text(line.reason), one_time_usd=_usd(line.one_time_cents),
            recurring_usd=_usd(line.recurring_cents), one_time_unknown=line.one_time_cents is None,
            recurring_unknown=line.recurring_cents is None,
        ))
    return output.getvalue().encode("utf-8")
