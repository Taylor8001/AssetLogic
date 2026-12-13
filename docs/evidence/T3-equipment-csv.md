# T3 · Equipment CSV integrity

Automated checks on Taylor's build, December 13, 2026. All runs used temporary SQLite databases. The [tests](../../tests/test_equipment_csv.py) exercised Streamlit upload, preview, confirmation and storage. A separate run reopened the same file in fresh Python processes and compared its SHA-256 digest after each failure.

## Rejected imports

Both cases used the [example template](../../sample_data/equipment_template.csv) with the valid TAB-101 row first. The expected outcome was a row and field error, no partial import and the original router intact after reopening.

| Change to row 3 | Observed result |
| --- | --- |
| Replace 2025-06-01 with 2025-02-29 | Row 3, purchase_date. Enter a real date in YYYY-MM-DD format. |
| Replace SW-102 with RTR-001 | Row 3, item_id. RTR-001 already exists. Edit the existing record. |

Both previews displayed the two rows and withheld the import button. Direct confirmation also rejected both files. The tests compared the SQLite bytes and the complete SQL dump, including item history, reviews, plans and lines. Neither changed.

Recorded output from the separate process check

```text
Before 3916577947e88e10a689edc488281395857c311239537312509870e7128457d1
date [{'Row': 3, 'Field': 'purchase_date', 'Problem': 'Enter a real date in YYYY-MM-DD format.'}]
After 3916577947e88e10a689edc488281395857c311239537312509870e7128457d1
duplicate [{'Row': 3, 'Field': 'item_id', 'Problem': 'RTR-001 already exists. Edit the existing record.'}]
After 3916577947e88e10a689edc488281395857c311239537312509870e7128457d1
After process restart 3916577947e88e10a689edc488281395857c311239537312509870e7128457d1
Inventory [('LAP-001', 'Laptop'), ('RTR-001', 'Router')]
```

The digest is specific to this run because new databases include creation timestamps. Compare the before and after digests within a run.

## Corrected batch and export

Restoring the original template allowed both devices to pass preview without a write. Confirming once increased active inventory from two to four devices. The exported rows below show the price fields as strings. Reimporting into a fresh empty database reproduced all four device records.

| Device | Purchase price | Estimated replacement cost |
| --- | --- | --- |
| SW-102 | `''` (empty field) | `'0.00'` |
| TAB-101 | `'0.00'` | `'425.50'` |

Additional tests rejected an ID repeated in the file and an ID reserved by another session after preview. A forced SQLite error on the second device's history insert rolled back both devices and their histories.

## Reproduce

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p test_equipment_csv.py -v
```

```text
Ran 6 tests in 1.384s

OK
```
