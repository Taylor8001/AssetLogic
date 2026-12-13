# T4 · Subscription review

December 13, 2026 · Taylor's build. [Automated tests](../../tests/test_subscriptions.py) used fixed dates, Streamlit AppTest and temporary SQLite databases.

The Editor subscription had 50 purchased seats, 18 active from January 1 through March 31, 2027 (90 days), and a recommendation to reduce to 25. Notice was due May 31. The effective date defaulted to the July 1 renewal.

| Test | Expected | Observed |
| --- | --- | --- |
| Annual price of $120 per seat | $6,000 current, $3,000 proposed, $3,000 potential savings | All three amounts matched. Without confirmation, the bill remained $6,000. |
| Confirm and preview June 30, then July 1 | 50 seats before renewal, 25 from renewal | $6,000 annualized before renewal. One $3,000 bill on July 1. Refresh and reopening kept 25 seats. Duplicate confirmation was rejected. |
| Monthly price of $10 per seat | Six $500 bills and six $250 bills | One $4,500 recurring plan line in 2027. The prior revision retained $6,000. The 2028 schedule totaled $3,000. |
| Renew or cancel | Renew keeps 50, cancellation stops bills from July 1 | Annual renewal stayed $6,000. Monthly cancellation retained $3,000 for January through June only. |
| Invalid seats | Reject invalid counts before saving | The form rejected 51 active out of 50 and left no terms row. Rule tests also rejected negative and fractional counts and invalid proposals. |

Run from the repository root.

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p test_subscriptions.py -v
```

```text
Ran 7 tests in 1.830s

OK
```
