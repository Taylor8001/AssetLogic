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

## One-computer rehearsal

On December 13, the [documented launch](../setup.md#launch-assetlogic-on-one-computer) with a temporary database and test port responded `200 ok` at `127.0.0.1` on `/_stcore/health`.

A separate Streamlit AppTest used a fresh temporary database and one session for IT → Finance → IT → Finance. Switching back to IT opened **Priority queue**. Reopening **Annual plan** and refreshing showed Finance's $2,500 return on PLAN-2027 revision 2. IT chose **Defer** for L1 and saved revision 3. Screen figures and CSV download data agreed.

| 2027 revision | Planned | With contingencies | Balance | Upper gap | L1 |
| --- | ---: | ---: | ---: | ---: | --- |
| 2 returned | $2,000 | $3,200 | $500 | $700 | 2027 reserve and one 2028 purchase |
| 3 revised | $2,000 | $2,000 | $500 | $0 | One 2028 purchase |

Revision 2 exported identical bytes before and after the edit. A fresh AppTest session reproduced revision 3's export. [Two tests](../../tests/test_app.py) passed in 3.204s, `test_finance_round_trip_and_stale_return` and `test_t2_it_revises_finance_reads_both_and_stale_save_fails`.

**Pending** — [manual offline T7](../prompts/DEVELOPMENT_PROMPTS.md#19-rehearse-on-one-computer), including real browser downloads and a full restart with these revisions. The earlier server restart above covered P0.
