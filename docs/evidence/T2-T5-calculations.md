# T2 and T5 · Annual plan calculations

Taylor's build, December 13, 2026. These checks exercised [summarize_plan](../../planning.py) directly against the [P0 fixture](../../sample_data/p0.py). The router contributes $2,000 of required spending, all Critical. The $1,200 laptop is a 2027 contingency with a linked 2028 purchase.

## Expected and observed

Each row matched the [test assertions](../../tests/test_planning.py). A dash means Finance has yet to supply a cap. Gaps are alternative comparisons.

| Scenario | Cap | Planned | Upper | Balance | Required gap | Planned gap | Upper gap |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| T2 original | $2,500 | $2,000 | $3,200 | $500 | $0 | $0 | $700 |
| T2 higher cap alone | $3,200 | $2,000 | $3,200 | $1,200 | $0 | $0 | $0 |
| T2 funded input | $3,200 | $3,200 | $3,200 | $0 | $0 | $0 | $0 |
| T5 low cap | $1,800 | $2,000 | $3,200 | −$200 | $200 | $200 | $1,400 |
| T5 zero cap | $0 | $2,000 | $3,200 | −$2,000 | $2,000 | $2,000 | $3,200 |
| T5 blank cap | — | $2,000 | $3,200 | — | — | — | — |

**T2.** The initial calculation check supplied a separate revised input. It now uses `revise_expense` to fund L1. The 2028 total was zero for the revised plan and $1,200 for the untouched original.

**T5.** Added Critical required item SW-001 with a pending one-time quote and a confirmed zero recurring charge. The summary reported one unpriced source. The $2,000 known planned total, $3,200 known upper amount, $500 balance and $700 upper gap were all marked incomplete, as were the affected subtotals and remaining comparisons. Replacing the missing price with zero cleared the incomplete flags without changing the amounts.

## Follow-up · IT revisions on December 13

[Streamlit tests](../../tests/test_app.py) used separate simulated sessions with temporary SQLite files. Both roles used the same database in each case.

| Check | Expected and observed |
| --- | --- |
| Finance returned $3,200 on revision 2 | Planned stayed at $2,000 until IT explicitly funded L1. Preview left SQLite unchanged. |
| IT saved revision 3 | One $1,200 planned L1 in 2027. No reserve or 2028 purchase. Planned and upper both $3,200. Balance and upper gap both zero. Rerunning and a stale save left revision 3 intact. |
| Finance refreshed and reopened | The comparison showed both totals. Revision 2 still showed the reason, submission date and time, contingency and linked future purchase. |
| Separate billing and quote case | A $120 service bill stayed in 2028. Both roles saw a $200 known required shortfall at a $1,800 cap and an incomplete Critical amount. |

The [rule tests](../../tests/test_planning.py) also kept a $50 recurring component in 2028 on the same expense ID when the purchase moved.

## December 13 · Finance CSV reconciliation

The [Streamlit checks](../../tests/test_app.py) captured the bytes supplied to the download button in simulated Finance sessions and compared them with both roles' screens. A separate run submitted the demo plan, returned $3,200 and funded L1 through the IT controls. Both files saved under local `output/` matched all eight measures in the comparison table.

| File | Critical required | Required | Planned | Upper | Balance | Required / planned / upper gaps |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `PLAN-2027-r2-returned.csv` | $2,000 | $2,000 | $2,000 | $3,200 | $1,200 | $0 / $0 / $0 |
| `PLAN-2027-r3-revised.csv` | $2,000 | $2,000 | $3,200 | $3,200 | $0 | $0 / $0 / $0 |

Revision 2 retained the 2027 reserve and 2028 purchase. Revision 3 had one planned 2027 laptop. Downloading revision 2 again produced identical bytes. The temporary SQLite file stayed byte-for-byte unchanged across export checks.

The $2,500, $1,800, zero and absent cap cases above also reconciled. With a $1,800 cap, two additional Critical lines for one source had missing prices and a known $120.34 recurring component. Each screen and the CSV showed one unpriced item, $2,120.34 known required and a −$320.34 balance marked incomplete. The CSV distinguished the blank components from a confirmed `0.00`. Manual offline T7 remains pending.

## Reproduce

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

```text
Ran 70 tests in 21.015s

OK
```
