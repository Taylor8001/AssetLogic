# AssetLogic

AssetLogic is a Streamlit app for IT asset lifecycle management. IT reviews equipment, subscriptions and purchase requests in one priority queue. Finance returns a spending cap so IT can revise the annual plan. Both roles use one host database.

## Start here

Follow the [Windows setup guide](docs/setup.md) to create and verify your virtual environment in VS Code or PowerShell.

Run `.\.venv\Scripts\python.exe -m streamlit run app.py` from the repository root. Open the same URL in two sessions. The demo role selector provides navigation only.

### IT priority queue

IT opens on **Priority queue**. Select **Critical** to see the records behind that count. In the fresh demo, choose **Open record** to inspect RTR-001. Add an IT review to change its priority, then return to the queue. In a second session, choose **Refresh** to see the new counts. Prior decisions remain on the record.

Search by ID or name and filter by type, department, status or priority. The five counts and bar chart reflect all filters except priority. Select a count again to remove that priority filter or choose **Clear filters** to start over. Records awaiting an IT assessment appear under **Unreviewed**.

The queue sorts by priority and then earliest deadline, with undated work last at each level. An earlier outstanding subscription notice takes precedence over a later IT deadline. The price flag uses current register values, including the equipment replacement estimate. Retired devices, declined or acquired requests and effective cancellations leave the queue.

### Plan submission and Finance return

1. In **IT → Annual plan**, choose **Submit 2027 plan**. The fresh demo starts with returned revision 1. The first submission creates revision 2 with no cap.
2. In **Finance**, select **Refresh** and confirm the plan ID and revision match IT. Enter `2500` and an optional reason, then select **Return cap**. Zero is a valid cap. Leaving the amount blank keeps the request pending.
3. In **IT**, select **Refresh**. Verify the same revision shows the returned cap, reason, $500 balance and $700 gap with contingencies.

### Revise a returned plan

For the fully funded example, use a $3,200 cap in step 2. If Finance already returned $2,500, IT can submit the unchanged plan again for a new cap. A larger cap alone leaves the laptop deferred.

1. In **IT → Annual plan**, refresh and turn on **Revise selections**. For LAP-001 / L1 choose **Fund as planned**. The preview should show $3,200 planned, $0 remaining and no 2028 laptop purchase.
2. Review the comparison and any unresolved Critical work. **Required** includes a purchase in the minimum. **Defer** schedules it in a later year. **Reserve** also includes it in this year's upper scenario. These choices leave IT priority and scheduled billing dates intact.
3. Choose **Save revision** to share the selection under the existing cap. **Submit 2027 plan** starts a separate review for a new cap. Neither action acquires equipment.
4. In **Finance**, refresh to see the comparison. Use **Plan revision** to read the original submission and its returned cap. Choose **Latest** to return to the current plan.

For development, see the [shared agent guide](AGENTS.md), [project context](docs/context/README.md) and [progress log](docs/context/PROGRESS.md).

## Equipment register

Choose **IT → Equipment → Add device**. Enter a unique device ID and name. The lifecycle status starts at Active. Use YYYY-MM-DD dates and USD amounts. Unknown dates and costs can stay blank. Enter zero for a confirmed zero price.

Under **Active**, select the device ID, edit its details and choose **Save changes**. The ID stays fixed. To retire the saved record, expand **Retire device** and confirm. Open **Retired** to inspect the read-only details, dated changes and existing IT reviews. Retirement keeps the ID reserved and preserves previous plan submissions.

### Equipment CSV

Open **IT → Equipment → CSV import & export**. Download the [example template](sample_data/equipment_template.csv) or export active equipment. Both use the same 15 column names. Save as comma-separated UTF-8 with a header row. Include every column once, in any order.

| Columns | Values |
| --- | --- |
| `item_id`, `name`, `lifecycle_status` | Required. Each ID must be new across all record types, including retired devices. Use a status such as Active or In use. |
| `category`, `vendor`, `location`, `department`, `responsible_person`, `condition` | Optional text. Quote fields containing commas. |
| `purchase_date`, `warranty_end`, `support_end`, `planned_replacement_date` | YYYY-MM-DD or blank |
| `purchase_price_usd`, `replacement_cost_usd` | Nonnegative USD amounts with up to two decimals. Blank means unknown. A confirmed zero exports as `0.00`. |

Upload a file to preview the rows. Row 1 is the header. Correct all flagged rows and upload again. **Import all devices** saves the whole batch together. An error leaves the inventory unchanged. To edit existing IDs, use **Active**. The export contains active equipment only and omits reviews and history.

### Lifecycle dates

The saved record shows age in completed years, the policy recommendation, IT's planned date and the date used for forecasting. IT's date takes precedence. If it is blank, the forecast labels the policy date as a fallback. A missing purchase date or unmapped category leaves the recommendation unknown.

The [demo policy](lifecycle.py) uses three years for Laptop and Tablet and five for Desktop, Router, Switch and Server. Category names ignore capitalization. February 29 anniversaries fall on February 28 in non-leap years.

**Evaluate as of** defaults to today. Changing it previews age and coverage without editing the record. Warranty and support each show Expired before the selected date, Due soon from that date through day 60, Current after day 60, or Unknown for a missing date. The latest IT review supplies the priority.

## Dated IT reviews

In **IT**, choose **Equipment**, **Subscriptions** or **Purchase requests**. Open a record and choose **Add IT review**. Enter the review date, reviewer, priority, technical reason, owner, next action and decision deadline. Select **Save review** to append a decision. Retired equipment retains read-only review history.

**Latest assessment** shows the most recent review by date. If dates match, the last saved review wins. Expand **Previous decisions** for earlier assessments. A backdated entry stays in history. The decision deadline is separate from billing and replacement dates.

Use a unique ID across all three record types.

## New purchase requests

1. Open **IT → Purchase requests**. Add an ID and name. Enter the type, department, purpose, quantity, unit price and target date. A new purchase requires no replacement asset.
2. For [T1](docs/evidence/T1-purchases.md), enter two cameras at $400 each, a July 1, 2027 target date and a $120 **Annual** service fee. Choose **Save purchase details**. The fee applies once per order, starting on the target date.
3. Under **Add IT review**, document the priority, reviewer, reason and next steps. Leave **Request decision** blank to keep the proposal open, or select **On hold**, **Approved** or **Declined**. A held request can later be approved or declined in another dated review.
4. In **Annual plan → Revise selections**, include the reviewed proposal or approved purchase. Check the preview and choose **Save revision**. The demo plan rises from $2,000 to $2,920. Holding or declining an included request excludes it from the next preview. Save that revision to update the plan.

5. After approval, reopen **IT → Purchase requests**, confirm the actual date received and choose **Record acquisition**. The form defaults to the target date. Only this action creates owned records. Refresh or reopen the request to see the issued IDs.

For T1, the two cameras appear under **Equipment** with their individual $400 prices. Open **Subscriptions** for the single order-wide $120 annual service. It starts on the acquisition date. The plan keeps both components under the request ID, so adding IT reviews to the linked records incurs no extra charge. If the actual date changes scheduled charges, open **Revise selections** and save the updated preview. Earlier snapshots remain available.

Software and service orders issue one linked record in **Subscriptions**. Orders without recurring fees show a one-time purchase there. Order billing follows the approved request. The named-seat workflow below applies to independent subscriptions.

## Subscription renewals

1. Open **IT → Subscriptions** and add an ID and product name. Enter vendor, department, purchased and active seats, the inclusive usage window, and the per-seat rate for annual or monthly billing.
2. Select **Renew** to keep the seat count, **Reduce** to propose fewer seats, or **Cancel** for zero. Enter the notice deadline before renewal. A blank effective date uses the renewal date. Choose **Save proposal** to review the savings.
3. Check the saved proposal before choosing **Confirm saved terms**. This demo models one confirmed change per subscription. **Evaluate as of** previews the effective seat count without writing another change. **Billing schedule** shows actual due dates for the chosen year. Monthly bills use the renewal day or the last day of shorter months. Changes affect bills due on or after the effective date, with no partial-period credits.
4. Add a dated IT review for the priority and technical reason. In **Annual plan → Revise selections**, check **Include** or **Update** for the subscription and save the revision. Only scheduled charges enter the plan. The [T4 example](docs/evidence/T4-subscriptions.md) shows the difference between annual savings and the transition year's bills.

## Two independent builds

Taylor builds P0–P5 with Codex and uses Claude Code for polishing. Each partner uses a separate repository, environment, database and exports. The team will compare ZIP snapshots using T1–T7, choose a base and integrate selected features for one P6 release.

## Project layout

| Path | Purpose |
| --- | --- |
| `AGENTS.md`, `CLAUDE.md` | Shared guidance and Claude's entry point |
| `docs/context/` | Team scope, product requirements, grading checklist and progress log |
| `requirements.txt` | Python dependencies for installation from the repository root |
| `app.py`, `storage.py`, `planning.py` | Streamlit entry point, SQLite access and budget calculations |
| `views/` | Streamlit screens for IT and Finance |
| `sample_data/` | Fictional demo records and the equipment CSV template |
| `data/` | Local host database and runtime files, excluded from Git |
| `output/` | Local exports for this checkout, excluded from Git |
| `tests/`, `tests/fixtures/` | Automated checks and isolated inputs for T1–T7 |
| `docs/evidence/` | Saved screenshots and test output grouped by build and revision |
| `docs/submission/` | Capstone memos, presentation and shared submission materials |

## Host storage

The host uses `data/assetlogic.sqlite3` by default. To change it, set `ASSETLOGIC_DB_PATH` to an absolute file path on the host before starting the app. Keep a separate file for each build. The first initialization creates the tables and loads the P0 example. Reopening the database preserves edits.

Run `python -m unittest discover -s tests -v` in the project environment. Storage tests use temporary databases.
