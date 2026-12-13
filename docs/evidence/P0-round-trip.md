# P0 round trip · Taylor's build · December 13, 2026

## Automated checks on one computer

The command `python -m unittest discover -s tests -v` passed all 16 tests. The [Streamlit tests](../../tests/test_app.py) used independent simulated sessions and temporary SQLite files. They covered a zero cap, missing and invalid input, a blank reason, cents, duplicate returns, stale revisions and preservation of earlier submissions.

## Local server restart

A separate run used independent automated WebSocket clients connected to a local Streamlit server. The server stopped and a new Streamlit process opened the same temporary SQLite file. Both processes were stopped after the check.

| Action | Expected | Observed |
| --- | --- | --- |
| IT submitted the fixture and Finance refreshed | Same ID and revision, awaiting review | Both showed PLAN-2027, revision 2, submitted |
| Finance returned $2,500 with “Fund router first” and IT refreshed | Both roles see the decision on revision 2 | Both showed the same cap and reason, $500 balance and $700 gap with contingencies |
| An older Finance session tried to return $1,800 | Reject the write and prompt a refresh | The warning appeared and the saved revision remained unchanged |
| Restarted the host and opened fresh IT and Finance sessions | Recover the same revision without seeding again | Both showed the full returned decision. Counts remained 2 items, 2 reviews, 2 revisions and 6 lines |

Selected output from the local server check

```text
Host started 7112
IT PLAN-2027 · Revision 2 · Submitted
Finance PLAN-2027 · Revision 2 · Submitted
Finance This submission changed. Nothing was saved. Refresh and review the latest plan.
Stopped 7112
Host started 16044
IT PLAN-2027 · Revision 2 · Returned
Finance PLAN-2027 · Revision 2 · Returned
Reopened counts (2, 2, 2, 6)
Stopped 16044
LOCAL ROUND TRIP, STALE SAVE, SERVER RESTART PASSED
```

## Physical check

Pending. Use the [two-computer setup](../setup.md#demonstrate-it-and-finance-on-two-computers) on the presentation network. Record both displayed IDs, revisions, cap and reason after refresh and after restarting the host. Capture the rejected stale return from an extra Finance tab. The full T7 revision and export workflow remains open.
