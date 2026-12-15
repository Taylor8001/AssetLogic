# AssetLogic

AssetLogic is a Streamlit app for IT asset lifecycle management. IT reviews equipment, subscriptions and purchase requests in one priority queue. Finance returns a spending cap so IT can revise the annual plan. Both views use one local SQLite database.

## Start here

**First use on Windows** — Follow the [setup guide](docs/setup.md) to install the dependencies once in the project's `.venv`. You can use PowerShell for the entire setup.

**Everyday use** — Double-click **Launch AssetLogic.bat** in the extracted project folder. The app opens in your default browser. Keep the launcher window open while you work. Press **Ctrl+C** in that window to stop the app. Your data stays in `data/assetlogic.sqlite3` by default.

Switch **Demo role** between **IT** and **Finance** in the same browser. The selector provides navigation only. Returning to IT reopens the previous IT screen. The blue tab marks your current view. Use **Back to top** at the bottom of a page to reach the tabs again.

Save forms before changing records or views. **Cancel** clears the current form's edits. For annual plan changes, use **Save draft**, **Resubmit to Finance**, **Save changes** or **Discard changes** before switching views. Closing or reloading the browser can lose unsaved work.

For a separate practice database, follow [Rehearse on one computer](docs/setup.md#rehearse-on-one-computer). For development, [choose one prompt](docs/prompts/DEVELOPMENT_PROMPTS.md) or [jump to prompt 19](docs/prompts/DEVELOPMENT_PROMPTS.md#19-rehearse-on-one-computer).

### Backup and restore

1. Open **IT → Backup & restore**, choose **Refresh** and **Download backup**. Keep the dated `.sqlite3` file somewhere private and separate from the computer you are backing up. It contains all saved IT and Finance records, including previous decisions and costs, without encryption. Unsaved forms are excluded.
2. To transfer, install the same AssetLogic version on the destination and start it normally. In **IT → Backup & restore**, upload that one trusted file. Review the item, review and plan snapshot counts and check the destination path.
3. **Restore replaces every local record**, including demo records and later edits. Check the confirmation box and choose **Restore backup**. If anything changed after the preview, review the new preview before retrying.
4. Verify the restored records. To undo, upload the recovery file shown after success using the same steps. Recovery files stay in the `backups` folder beside the destination database (normally `data/backups/`). Keep those files private too.

The two installations can now work independently. There is no automatic synchronization or merging. Use files created by this backup tool. The equipment and Finance CSVs serve separate reporting and inventory workflows.

### Fictional demo history

A fresh database opens with 11 IT reviews from November 2 through December 12, 2026 at North Bend Printing. Each priority has one active example.

| Priority | Record | What to inspect |
| --- | --- | --- |
| Critical | RTR-001 | Support ended after IT checked extension options. The router needs $2,000. |
| Severe | SW-001 | The press room switch lost three ports. Its replacement quote is still missing. |
| High | LIC-210 | 18 of 50 seats were active in 90 days. Reducing to 25 would save $3,000 annually. The proposal awaits confirmation. |
| Medium | LAP-001 | Device history shows IT moved replacement from February 28, 2027 to June 1, 2028. |
| Low | TAB-008 | Dispatch scans passed. The next routine check is in March. |

For T2, open **Annual plan**. The December 12 Finance return covers only the router and laptop. Leave additional equipment and the license unchecked when revising. Revision 1 stays available if you later add costs. Enter the T1 cameras live under **Purchase requests**.

Existing databases keep their data. Reuse the same database path when restarting.

### IT priority queue

IT opens on **Priority queue**. Select **Critical** to see the records behind that count. In the fresh demo, choose **Open Router** to inspect RTR-001. **Back to priority queue** restores your search, filters and selected record if it still matches. If a new review moves it to another priority, use **Clear filters** to see it again. Choose **Refresh** for the latest saved counts.

Search by ID or name and filter by type, department, status or priority. The five counts and bar chart reflect all filters except priority. Select a count again to remove that priority filter or choose **Clear filters** to start over. Records awaiting an IT assessment appear under **Unreviewed**.

The queue sorts by priority and then earliest deadline, with undated work last at each level. An earlier outstanding subscription notice takes precedence over a later IT deadline. The price flag uses current register values, including the equipment replacement estimate. Retired devices, declined or acquired requests and effective cancellations leave the queue.

Scroll below the queue to **Equipment overview**. Its five cards cover all active equipment, even when the queue is filtered. Choose a card to list matching devices, then **Open device** to inspect one. **Back to equipment overview** returns to the same group. Select the card again to close it.

**Replacement due** includes overdue replacements and those due through day 60. **Warranty expiring** covers today through day 60. **Support expired** counts support that ended before today. **Missing quotes** counts blank replacement estimates. A device can appear on multiple cards.

### Choose a year or start a plan

Use **Plan year** in **IT → Annual plan** or **Finance**. IT starts with the current or nearest available year. Finance sees submitted plans only. Each role remembers its last year in this session. A new IT submission directs Finance to the submitted year. Look for **Awaiting cap** to find pending requests. Switching years opens the latest saved plan.

1. In **IT**, choose **Start a new plan…** in **Plan year**. Enter a four-digit year. Each year has one plan and its own revision history.
2. Choose whether to carry forward scheduled costs from the latest saved plan of the nearest earlier year. Uncheck the option to start empty. Select **Create [year] draft**.
3. Turn on **Edit draft** to include reviewed expenses or change the schedule. Choose **Save draft**. When ready, submit the saved plan. Finance can then refresh, select the year and return a new cap. Drafts are visible only in the IT view.

For example, starting 2028 from the untouched 2027 demo brings over the $1,200 laptop once. The $2,000 router, 2027 contingency and Finance cap stay in 2027. Previously selected subscriptions and order services use their scheduled bills for the new year.

If IT later funds the laptop in 2027, open 2028 and select **Refresh**. Open **Edit draft**, **Edit submission** or **Revise selections**, depending on the plan's status. Under **Review changes from 2027**, compare the schedules and check **Remove LAP-001 · L1**. Verify the new total before saving. Each checked expense includes all its linked years. The editor flags expenses also changed in 2028. Unchecked changes remain available for review. A plan created with carry-forward off stays independent.

### Plan submission and Finance return

The revision counts successful Finance returns for that plan year. It starts at **No revision yet**, becomes **Revision 1** at the first return and advances once per later return. IT saves preserve the number. Both roles can view it, and neither role types it.

1. In **IT → Annual plan**, select **2027** and choose **Submit 2027 plan**. The demo already has one returned cap, so the new submission shows revision 1 while awaiting a new cap.
2. Switch **Demo role** to **Finance**, select **2027** and **Refresh**. Confirm the plan ID and figures. Enter `2500` and an optional reason, then select **Return cap**. Zero is valid. A blank keeps the request pending.
3. On success, Finance immediately shows **Revision 2 · Returned**. Switch back to **IT → Annual plan**, choose **Refresh** and verify revision 2, the cap, reason, $500 balance and $700 gap with contingencies.

**Refresh** checks for changes without sending a decision. **Return cap** checks the submission again before saving. If it changed, a popup compares the figures against your proposed cap. Nothing is saved. Choose **Review latest plan**, check the new expenses and enter your decision again. If a cap was already returned, the earlier decision stands.

**Finance overview** lists pending years, current balances and earlier caps. When nothing is pending, Finance can review saved decisions and download reports. The cap form appears on the latest pending submission after IT submits.

### Correct a pending submission

In **IT → Annual plan**, open **Latest** and turn on **Edit submission**. Update the selections and compare the preview with the submitted figures. Finance continues to see the saved version until you choose **Resubmit to Finance**. **Discard changes** leaves the request as it was.

Only the latest submission can receive a cap. **View history** opens read-only snapshots, including **Superseded** submissions. Finance can download their original figures. If Finance has already returned a cap, refresh and use **Revise selections**. The demo keeps plan history without authenticating users or keeping a separate audit log.

### Revise a returned plan

For the $2,500 rehearsal, choose **Revise selections → LAP-001 · L1 → Defer**, keep 2028 and **Save changes**. The upper gap falls to zero and the $1,200 purchase remains in 2028. Both the returned plan and the IT update remain under revision 2.

For a separate fully funded example, use a $3,200 cap in step 2 on a fresh demo. A larger cap alone leaves the laptop deferred.

1. In **IT → Annual plan**, refresh and turn on **Revise selections**. For LAP-001 / L1 choose **Fund as planned**. The preview should show $3,200 planned, $0 remaining and no 2028 laptop purchase.
2. Review the comparison and any unresolved Critical work. **Required** includes a purchase in the minimum. **Defer** schedules it in a later year. **Reserve** also includes it in this year's upper scenario. These choices leave IT priority and scheduled billing dates intact.
3. Choose **Save changes** to share the selection under the existing cap. Use **Request a new 2027 cap** only to start a separate Finance review. Neither action acquires equipment.
4. In **Finance**, refresh to see the comparison. Use **View history** to read the original submission and its returned cap. Choose **Latest** to return to the current plan.

### Plan equipment replacements

1. In **IT → Equipment**, save a device and add an IT review. Enter an estimated replacement cost or leave it blank for a pending quote. A confirmed zero is valid.
2. Open **Annual plan → Revise selections → Equipment replacements**. Check **Include** for the device. The preview uses the latest review, replacement estimate and IT planned date. Without an IT date, it labels the lifespan-based recommendation as **Policy fallback**. If neither date exists, the register needs more detail.
3. New replacements start as planned in the forecast year. An overdue forecast is offered in the current plan year. Future costs stay outside the annual totals unless IT explicitly funds or reserves them. Choose a classification or schedule, check the preview, then **Save changes**.
4. For a changed estimate or review, choose **Update** to refresh the existing expense. To follow a changed register year, select **Use IT plan** or **Use Policy fallback** in the schedule. IT can also remove a retired device's replacement. Earlier snapshots stay available.

Try **SW-001** in the fictional demo. Mark it **Required** and save. The required figure is $2,000 known with a pending quote. Enter `935.25` as its replacement estimate in Equipment, then update it in the plan. The required figure becomes $2,935.25.

### Finance CSV

In **Finance**, choose **Latest** or an earlier entry under **View history**, then **Download plan CSV**. Each file includes the plan ID, Finance revision, state and snapshot ID. The `revision` column stays blank until Finance first responds. A unique `snapshot_id` distinguishes multiple saves with the same revision. Download each separately to compare them.

- `summary` rows use the displayed plan year. Balance is cap minus planned. Required, planned and upper gaps are separate shortfalls. A blank cap and its comparisons show `awaiting_cap`. A zero cap exports as `0.00`.
- `quotes` rows count distinct items awaiting prices overall and within each bucket. Totals marked `incomplete` include known amounts only.
- `line` rows include all scheduled years. Match `year` to `plan_year` for the annual figures. Use `expense_id` to trace linked charges across years. Blank amounts with an unknown flag need a quote. Formula-like text gets a leading apostrophe for spreadsheet safety.

For development, see the [shared agent guide](AGENTS.md), [product requirements](docs/context/REQUIREMENTS.md) and [progress log](docs/context/PROGRESS.md).

## Equipment register

Choose **IT → Equipment → Add device**. Enter a unique device ID and name. The lifecycle status starts at Active. Use YYYY-MM-DD dates and USD amounts. Unknown dates and costs can stay blank. Enter zero for a confirmed zero price.

Set **Expected lifespan (years)** to 1–100 whole years from purchase, or leave it blank for the category default. You can change or clear it later. An explicit IT replacement date still takes priority. A change to the register leaves saved plans intact.

In **Active** or **Retired**, **Sort inventory by** orders both the device picker and the inventory table by ID, name, age, purchase price or replacement date. Your open device stays selected. Unknown values sort last.

Under **Active**, choose a device by ID or name, expand **Edit device** and choose **Save changes**. The ID stays fixed. To retire the saved record, expand **Retire device**, check the named device and confirm. Open **Retired** to inspect its saved details, **Device history** and existing IT reviews. Retirement keeps the ID reserved and preserves previous plan submissions.

### Equipment CSV

Open **IT → Equipment → CSV import & export**. Download the [example template](sample_data/equipment_template.csv) or export active equipment. Both use the same 16 column names. Save as comma-separated UTF-8 with a header row. Include every column once, in any order. Older 15-column files without `lifespan_years` still import.

| Columns | Values |
| --- | --- |
| `item_id`, `name`, `lifecycle_status` | Required. Each ID must be new across all record types, including retired devices. Use a status such as Active or In use. |
| `category`, `vendor`, `location`, `department`, `responsible_person`, `condition` | Optional text. Quote fields containing commas. |
| `purchase_date`, `warranty_end`, `support_end`, `planned_replacement_date` | YYYY-MM-DD or blank |
| `purchase_price_usd`, `replacement_cost_usd` | Nonnegative USD amounts with up to two decimals. Blank means unknown. A confirmed zero exports as `0.00`. |
| `lifespan_years` | Whole years from 1 to 100, or blank for the category default. |

Upload a file to preview the rows. Row 1 is the header. Correct all flagged rows and upload again. **Import all devices** saves the whole batch together. An error leaves the inventory unchanged. To edit existing IDs, use **Active**. The export contains active equipment only and omits reviews and history.

### Lifecycle dates

The saved record shows age in completed years, the policy recommendation, IT's planned date and the replacement date used in planning. The recommendation adds the device lifespan to the purchase date. It stays unknown if the purchase date is missing or if neither the device nor its category has a lifespan.

The [demo policy](lifecycle.py) uses three years for Laptop and Tablet and five for Desktop, Router, Switch and Server. Category names ignore capitalization. February 29 anniversaries fall on February 28 in non-leap years.

**Evaluate as of** defaults to today. Changing it previews age and coverage without editing the record. Warranty and support each show Expired before the selected date, Due soon from that date through day 60, Current after day 60, or Unknown for a missing date. The latest IT review supplies the priority.

## Dated IT reviews

In **IT**, choose **Equipment**, **Subscriptions** or **Purchase requests**. Open a record and choose **Add IT review**. Enter the review date, reviewer, priority, technical reason, owner, next action and decision deadline. Select **Save review** to append a decision. Retired equipment retains read-only review history.

**Latest assessment** shows the most recent review by date. If dates match, the last saved review wins. Expand **Previous decisions** for earlier assessments. A backdated entry stays in history. The decision deadline is separate from billing and replacement dates.

Use a unique ID across all three record types.

## New purchase requests

1. Open **IT → Purchase requests**. Add an ID and name. Enter the type, department, purpose, quantity, unit price and target date. A new purchase requires no replacement asset.
2. For [T1](docs/evidence/T1-purchases.md), enter two cameras at $400 each, a July 1, 2027 target date and a $120 **Annual** service fee. Choose **Save purchase details**. The fee applies once per order, starting on the target date.
3. Under **Add IT review**, document the priority, reviewer, reason and next steps. Leave **Request decision** blank to keep the proposal open, or select **On hold**, **Approved** or **Declined**. Confirm final approval or decline before saving. A held request can be reconsidered in another dated review.
4. In **Annual plan → Revise selections**, include the reviewed proposal or approved purchase. Check the preview and choose **Save changes**. The demo plan rises from $2,000 to $2,920. Holding or declining an included request excludes it from the next preview. Save the changes to update the plan.

5. After approval, reopen **IT → Purchase requests**, confirm the actual receipt date, check the receipt confirmation and choose **Record acquisition**. Only this action creates owned records. Use the issued ID buttons to open each device or subscription and **Open purchase request** to return to the order.

For T1, the two cameras appear under **Equipment** with their individual $400 prices. Open **Subscriptions** for the single order-wide $120 annual service. It starts on the acquisition date. The plan keeps both components under the request ID, so adding IT reviews to the linked records incurs no extra charge. If the actual date changes scheduled charges, open **Revise selections** and save the updated preview. Earlier snapshots remain available.

Software and service orders issue one linked record in **Subscriptions**. Orders without recurring fees show a one-time purchase there. Order billing follows the approved request. The named-seat workflow below applies to independent subscriptions.

## Subscription renewals

1. Open **IT → Subscriptions** and add an ID and product name. Enter vendor, department, purchased and active seats, the inclusive usage window, and the per-seat rate for annual or monthly billing.
2. Select **Renew** to keep the seat count, **Reduce** to propose fewer seats, or **Cancel** for zero. Enter the notice deadline before renewal. A blank effective date uses the renewal date. Choose **Save proposal** to review the savings.
3. Use **Edit proposal** to make changes, then save or cancel your edits. Check the saved seat count, effective date and annualized cost. Tick the confirmation box and choose **Confirm saved terms**. **Evaluate as of** previews the effective seat count. **Billing schedule** shows due dates. Monthly bills use the renewal day or the last day of shorter months. Changes affect bills due on or after the effective date, with no partial-period credits.
4. Add a dated IT review for the priority and technical reason. In **Annual plan → Revise selections**, check **Include** or **Update** for the subscription and save the changes. Only scheduled charges enter the plan. The [T4 example](docs/evidence/T4-subscriptions.md) shows the difference between annual savings and the transition year's bills.
5. At the next decision, choose **Start next renewal** on the same subscription. The last confirmed seat count carries over. Enter fresh usage, review the rate and billing period, and enter later renewal and effective dates. Save, then confirm when ready. After cancellation, use **Restart subscription** with **Renew** and a positive seat count. **Previous agreements** keeps confirmed terms available. Earlier bills retain their original rates.

## Two independent builds

Taylor builds P0–P5 with Codex and uses Claude Code for polishing. Each partner develops in a separate repository. The two candidates are available in separate [Git worktrees](docs/prompts/DEVELOPMENT_PROMPTS.md#21-compare-both-worktrees) for comparison with isolated data. The team will choose a base and integrate selected features for one P6 release.

## Project layout

| Path | Purpose |
| --- | --- |
| `AGENTS.md`, `CLAUDE.md` | Shared guidance and Claude's entry point |
| `docs/context/` | Current product requirements, grading checklist and progress |
| `docs/prompts/` | [Working prompt list](docs/prompts/DEVELOPMENT_PROMPTS.md) for the team |
| `docs/reference/` | [Current capstone scope (PDF)](docs/reference/AssetLogic_Capstone_Scope.pdf) and archived drafts |
| `requirements.txt` | Python dependencies for installation from the repository root |
| `app.py`, `storage.py`, `planning.py` | Streamlit entry point, SQLite access and budget calculations |
| `backup.py`, `views/backup.py` | SQLite snapshots, validation, recovery files and IT controls |
| `views/` | Streamlit screens for IT and Finance |
| `sample_data/` | [Fictional demo history](sample_data/demo.py), [isolated T2 fixture](sample_data/p0.py) and equipment CSV template |
| `data/` | Local database and runtime files, excluded from Git |
| `output/` | Local exports for this checkout, excluded from Git |
| `tests/`, `tests/fixtures/` | Automated checks and isolated inputs for T1–T7 |
| `docs/evidence/` | Saved screenshots and test output grouped by build and revision |
| `docs/submission/` | Capstone memos, presentation and shared submission materials |

## Local storage

The app uses `data/assetlogic.sqlite3` by default. To change it, set `ASSETLOGIC_DB_PATH` to an absolute file path before starting the app. Keep a separate file for each build. Only the first initialization loads the [demo history](#fictional-demo-history).

Run `python -m unittest discover -s tests -v` in the project environment. Storage tests use temporary databases.
