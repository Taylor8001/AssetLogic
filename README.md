# AssetLogic

AssetLogic is a planned Streamlit app for IT asset lifecycle management. IT reviews equipment, subscriptions and purchase requests. Finance returns a spending cap so IT can revise the annual plan.

The demo supports an equipment register, IT reviews, plan submission and a Finance spending cap with an optional reason. Both roles use one host database.

## Start here

Follow the [Windows setup guide](docs/setup.md) to create and verify your virtual environment in VS Code or PowerShell.

Run `.\.venv\Scripts\python.exe -m streamlit run app.py` from the repository root. Open the same URL in two sessions. The demo role selector provides navigation only.

1. In **IT**, choose **Submit 2027 plan**. The fresh demo starts with returned revision 1. The first submission creates revision 2 with no cap.
2. In **Finance**, select **Refresh** and confirm the plan ID and revision match IT. Enter `2500` and an optional reason, then select **Return cap**. Zero is a valid cap. Leaving the amount blank keeps the request pending.
3. In **IT**, select **Refresh**. Verify the same revision shows the returned cap, reason, $500 balance and $700 gap with contingencies.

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

Subscriptions and purchase requests currently support an ID, name and reviews. Use a unique ID across all three record types. The remaining subscription and purchase workflows are part of P2.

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
