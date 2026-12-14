# AssetLogic: Testing Evidence

Everything below was recorded from actual runs on **December 8, 2026**, using Python 3.13.18 and Flask 3.1.3.
The automated tests use a fixed "today" of 2026-12-08 so the results can be repeated.
The full test output is in [`docs/unittest_output.txt`](docs/unittest_output.txt).

> **Before submitting:** each partner should rerun `python -m unittest discover -s tests -v` on their own computer.
> Then do the manual checklist at the bottom in your own browser and fill in your results.
> The brief asks for actual results, not assumed ones.

## 1. Automated tests (unittest)

```
python -m unittest discover -s tests -v
...
Ran 56 tests in 0.261s
OK
```

**Result: 56 of 56 passed, 0 failed.**

| Area | File | Tests | What is covered |
|---|---|---|---|
| Business rules | `tests/test_lifecycle.py` | 22 | Replacement dates, warranty and support windows, priority ranking, Feb 29 leap-day dates, exact-boundary days, one-row-per-asset attention list, custom policies and thresholds, retired assets excluded, forecast math, empty inventory |
| Data layer | `tests/test_data.py` | 21 | Validation, date and money parsing, create/read/update/delete, duplicate tags, maintenance cascade delete, settings saved between sessions, CSV import (normal, spreadsheet-style headers, semicolons, bad rows, duplicates, missing columns, empty file, Excel encodings), export round-trip |
| Browser interface | `tests/test_web.py` | 13 | Every page loads, add/edit/delete through forms, form errors keep the user's input, filtering, maintenance records, CSV upload and wrong file type, CSV downloads, settings and policy validation, the "type DELETE" confirmation, 404 for unknown assets |

## 2. Normal, alternative, and problem cases

| # | Type | Scenario | Expected | Actual result |
|---|---|---|---|---|
| N1 | Normal | Load the 49-row fictional sample dataset | All rows imported | 49 added (`test_all_pages_load_with_sample_data`) |
| N2 | Normal | Laptop bought 2021-01-10 with a 4-year policy | Replacement overdue, priority High | High (`test_overdue_is_high`) |
| N3 | Normal | Warranty ends 2027-01-20 with a 90-day window | Warranty expiring soon, Medium | Medium (`test_expiring_within_window`) |
| N4 | Normal | Recorded end of support 2025-10-14 | Critical, listed before the other findings | Critical, with 3 findings in order (`test_support_expired_is_critical_and_outranks_others`) |
| N5 | Normal | Forecast with overdue, future, and out-of-range assets | Overdue counted in 2026, future one in its own year, out-of-range one excluded | As expected (`test_overdue_goes_in_current_year_and_future_in_its_year`) |
| A1 | Alternative | Spreadsheet headers such as "Asset Tag", "Type", "Date Purchased", "Cost" with $ and commas | Columns mapped, values cleaned | Imported; unknown column "Color" ignored with a warning |
| A2 | Alternative | Semicolon-delimited CSV | Imported | 1 added |
| A3 | Alternative | Re-import an existing tag with "Skip", then with "Update" | Skip keeps the old cost; Update overwrites it | Cost stayed 900, then changed to 999 |
| A4 | Alternative | Category with no policy (e.g. "Projector") | Saved with a warning; uses the "Other" lifespan | Warning shown, asset saved |
| A5 | Alternative | Purchase date of Feb 29, 2024 plus 3 years | 2027-02-28 | 2027-02-28 |
| A6 | Alternative | Asset marked Retired | No findings, not in the forecast | Inactive, 0 forecast items |
| A7 | Alternative | Exported inventory CSV imported again, including a note containing a comma | Round-trip works | 1 added, note kept intact |
| P1 | Problem | CSV with a blank tag, the date "13/45/2022", and a cost of -20 (checked on the live server) | Bad rows rejected with row numbers; good rows kept | "2 added, 3 rejected"; Row 3: tag required; Row 4: not a recognized date; Row 5: cost cannot be negative |
| P2 | Problem | CSV missing required columns | Whole import refused, with the missing columns named | "Missing required column(s): purchase_date, purchase_cost" |
| P3 | Problem | Upload a `.xlsx` file | Refused with instructions | "Only .csv files can be imported. In Excel use File > Save As > CSV." |
| P4 | Problem | Upload a 6 MB file | Refused before processing | HTTP 413 "File too large" page |
| P5 | Problem | Add form with cost "abc" and no purchase date | Errors shown; input kept; nothing saved | Both errors shown, fields kept (see `docs/screenshots/form_errors.png`) |
| P6 | Problem | Add a duplicate asset tag (case-insensitive) | Refused | "Asset tag 'LAP-100' already exists." |
| P7 | Problem | Purchase date in the future; warranty ending before purchase | Refused | Both rejected (`test_problem_values_rejected`, `test_warranty_before_purchase_rejected`) |
| P8 | Problem | Forecast horizon set to 99 years; lifespan set to "abc" | Refused; previous value kept | "must be between 1 and 10"; "must be a whole number" |
| P9 | Problem | "Remove all assets" confirmed with "yes" instead of DELETE | Nothing deleted | Asset count unchanged |
| P10 | Problem | Open `/assets/12345` | Friendly 404 page | 404 "That page or asset does not exist." |
| P11 | Problem | Try to delete the "Other" policy | Refused | ValueError with an explanation |

## 3. Manual browser checklist (fill in on your own machine)

| # | Step | Expected | Actual (fill in) | Pass? |
|---|---|---|---|---|
| M1 | `python run.py`; browser opens | Empty dashboard with Import / Add / Load sample buttons | | |
| M2 | Settings → Load sample data | Dashboard shows 49 assets and the chart | | |
| M3 | Asset Inventory → filter Department = Billing, Priority = Critical | Only matching rows shown | | |
| M4 | Open an asset → add a maintenance record | Record listed; maintenance spend updated | | |
| M5 | Settings → change the Laptop lifespan to 6 → back to the Dashboard | Fewer replacement findings | | |
| M6 | Reports → Management summary → Print / save as PDF | Clean one-document printout | | |
| M7 | Stop the app (Ctrl+C), restart it | All data still present | | |
| M8 | Import `sample_data/messy_inventory_example.csv` | Valid rows added, bad rows listed by row number | | |

## 4. Known limitations
- The app is built for **one local user**. It binds to 127.0.0.1 by default and has no login. Hosting it on a shared network would need authentication and a production web server (e.g. waitress) first.
- Findings depend on dates the business records. A missing warranty or support date shows as "Not recorded" and never raises a finding.
- Replacement cost estimates assume like-for-like replacement at a flat annual price increase. They are planning figures, not quotes.
