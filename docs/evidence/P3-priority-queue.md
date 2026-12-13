# P3 · IT priority queue

December 13, 2026 · Taylor's build. [Dashboard tests](../../tests/test_dashboard.py) used temporary SQLite databases and Streamlit AppTest sessions. The queue read the saved equipment, subscription, purchase details and dated reviews. The date checks used June 1, 2027.

| Check | Observed |
| --- | --- |
| Open IT and select Critical | The five counts were Critical 3, Severe 1, High 0, Medium 0 and Low 1. One new device was unreviewed. The chart used the same five levels in severity order. |
| Sort dates | LIC-1 came first with notice due May 31 ahead of its July 1 renewal. RTR-1 was due June 1 and SW-1 was undated. Severe REQ-1 followed all three Critical items despite an earlier deadline. |
| Check flags | The May 31 notice was overdue. June 1 was still on time. A blank unit quote was flagged and an explicit zero replacement price was preserved. |
| Search and filter | Name and ID searches ignored case. Combining type, department, status and priority narrowed the results. A conflicting department showed no matches. Clear filters restored six rows. |
| Open and edit | The queue opened the selected record in each register. After a second session saved a High review for SW-1, Refresh changed Critical from 3 to 2 and High from 0 to 1. Reopening showed both decisions. |
| Empty or completed work | An empty database showed five zero counts. Retired equipment, closed requests and effective cancellations were excluded. Newly acquired devices appeared under Unreviewed. |

The automated checks inspected Streamlit controls, table contents and chart configuration. Browser layout and physical two-computer rehearsal remain for human review.

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

```text
Ran 68 tests in 17.387s

OK
```
