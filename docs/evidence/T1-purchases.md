# T1 · Purchase request through acquisition

December 13, 2026 · Taylor's build. [Automated tests](../../tests/test_purchases.py) used Streamlit AppTest sessions and temporary SQLite databases. The cameras remain unseeded for live entry.

IT requested two new entrance cameras for Facilities on July 1, 2027 at $400 each. One annual service costs $120 per order. The expected increase was $800 one-time plus $120 recurring.

| Action | Observed |
| --- | --- |
| Save CAM-1 without a replacement and add an IT review | Proposed. The existing router and laptop remained the only equipment. |
| Select the request, save and reopen | PLAN-2027 increased from $2,000 to $2,920. One request line held $800 and $120. A rerun offered no duplicate selection. |
| Submit and return a $3,200 cap from Finance | After reopening, the request was still Proposed and inventory was unchanged. |
| Record Approved in a new IT review | Approval persisted. The returned plan and both original equipment records remained unchanged. |
| Separate case with On hold, then Declined | A stale submission was rejected. The next saved selection returned to $2,000. The earlier $2,920 snapshot and both decisions remained readable. |

An initial regression run found an undefined item ID in the review confirmation message. The callback now reads the displayed item's ID. The full suite passed after the fix.

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

```text
Ran 58 tests in 12.051s

OK
```

## Acquisition follow-up

IT recorded acquisition on July 1, 2027. The Streamlit test reopened the request, checked the issued IDs and tried the original save again from a stale session. SQLite rejected the duplicate. Inventory changed from two devices to four exactly once, with one linked subscription. Adding a review to the service produced no second plan selection.

| Check | Observed |
| --- | --- |
| New owned records | CAM-1-EQ-001 and CAM-1-EQ-002 at $400 each. Both link back to CAM-1. |
| Service schedule | CAM-1-SUB carried no additional purchase cost. One $120 bill fell due each July 1 in 2027 and 2028. |
| Reopened plan | One $800 purchase and $120 service on the original request line. Planned total stayed $2,920. Attempts to save extra lines from the issued IDs failed. |
| Failure during the third link | Both cameras and the subscription rolled back. The request stayed Approved. |
| Monthly service with a later acquisition | An October 31 acquisition produced one bill each on October 31, November 30 and December 31. A new revision updated the schedule and preserved the original July projection. |

A separate Python process opened the same temporary database and retried the save through `Storage.acquire_request`. Amounts below are cents.

```text
Issued: ['CAM-1-EQ-001', 'CAM-1-EQ-002', 'CAM-1-SUB']
Already acquired. Refresh to see the issued IDs.
Reopened: [('CAM-1-EQ-001', 'equipment', 40000), ('CAM-1-EQ-002', 'equipment', 40000), ('CAM-1-SUB', 'subscription', 0)]
2027 ((datetime.date(2027, 7, 1), 12000),)
2028 ((datetime.date(2028, 7, 1), 12000),)
2027 planned cents: 292000
```

The full suite was rerun with the command above.

```text
Ran 62 tests in 13.094s

OK
```
