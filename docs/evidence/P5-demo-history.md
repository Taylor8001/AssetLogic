# P5 · Fresh database and restart checks

Taylor's build on `main`, December 13, 2026. [Demo data](../../sample_data/demo.py) and [Streamlit tests](../../tests/test_demo.py) use the same application entry point and storage as the live demo. Tests used temporary SQLite files.

| Check | Observed result |
| --- | --- |
| First startup | Five queue entries, one per priority. Eleven reviews span six weeks. Switch SW-001 has a missing price. No purchase requests or acquisition links. |
| Decision history | RTR-001 moved from High through Severe to Critical. LAP-001 kept its 2027 policy date and had a 2028 IT forecast. |
| T2 isolation | Confirming the license changed scheduled 2027 billing from $6,000 to $3,000. Leaving it unchecked preserved the original three router/laptop lines on submission. The prior $2,500 cap still showed $500 remaining and a $700 upper gap. |
| T1 live entry | [Purchase tests](../../tests/test_purchases.py) added CAM-1 to the populated demo. The $920 increase and two cameras plus one service survived reopening. The existing license remained separate. |
| Reopen twice | Saved a $935.25 replacement estimate through the switch form. Two new app instances showed the saved price with the missing flag cleared. |

A separate check launched three Python processes running Streamlit AppTest against one temporary file. The first saved the quote. Each of the next two reopened it. All three reads after the edit produced the same SHA-256 digest, `345bda66411e0161618aec916585669254a50f890396a8d7a76b74f33ef45132`. Each had 5 items, 8 history rows including the edit, 11 reviews, 1 subscription proposal, 1 plan revision and 3 lines. SQLite reported no foreign key violations. Manual offline T7 remains pending.

Run `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v` from the repository root. All 73 tests passed in 18.733 seconds.
