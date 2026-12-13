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

**T2.** The test supplied a separate revised input with L1 planned in 2027 and no reserve or future replacement. The 2028 total was zero for that input and $1,200 for the untouched original. This verifies the arithmetic. Creating the revision through the application and checking the export remain separate checks.

**T5.** Added Critical required item SW-001 with a pending one-time quote and a confirmed zero recurring charge. The summary reported one unpriced source. The $2,000 known planned total, $3,200 known upper amount, $500 balance and $700 upper gap were all marked incomplete, as were the affected subtotals and remaining comparisons. Replacing the missing price with zero cleared the incomplete flags without changing the amounts.

## Reproduce

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p test_planning.py -v
```

```text
Ran 6 tests in 0.001s

OK
```
