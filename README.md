# AssetLogic: IT Asset Lifecycle Manager

AssetLogic helps small and medium-sized businesses without a full IT department answer four questions about their computers and equipment:

1. **What is past its useful life?** It calculates each asset's age and recommended replacement date from category lifespan policies.
2. **Which warranties are about to run out?** Use them for repairs before they lapse.
3. **What is running without security updates?** This is based on the end-of-support dates you record.
4. **What will replacements cost, and when?** It produces a year-by-year replacement budget forecast.

It works **alongside your existing spreadsheet**: import a CSV, review the findings, and export the results. There is no cloud account or subscription. Everything runs and is stored on your own computer, and you use it in your web browser.

> Findings are indicators for human review, not proof that equipment is defective or must be replaced.

![Dashboard](docs/screenshots/dashboard.png)

## Quick start

Requires **Python 3.10 or newer**.

```bash
# 1. Get the code
git clone <your-repo-url> AssetLogic
cd AssetLogic

# 2. (Recommended) create a virtual environment
python -m venv .venv
# Windows:     .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate

# 3. Install the one dependency (Flask)
pip install -r requirements.txt

# 4. Run it. Your browser opens to http://127.0.0.1:5000
python run.py
```

To explore right away, open **Settings → Load sample data**. This loads 49 assets for *Riverbend Dental Group*, a fictional company. Press **Ctrl+C** in the terminal to stop the app. Your data is saved in `data/assetlogic.db` and is still there next time.

Options: `python run.py --port 8080`, `--no-browser`, `--db path/to/other.db`.

## Using AssetLogic

| Page | What you can do |
|---|---|
| **Dashboard** | Key counts (replacement due, warranties expiring, support expired), total acquisition cost, this year's replacement budget, the assets needing attention, and a 5-year cost chart |
| **Asset Inventory** | Search; filter by department, category, status and priority; sort; add, edit and delete assets; import and export CSV. Click a tag to see lifecycle details and **maintenance history** |
| **Lifecycle Planning** | Budget forecast by year, with the assets behind each figure, and every finding sorted by priority |
| **Reports** | A printable **management summary** (save as PDF), plus CSV exports of the inventory with analysis, the findings, and the forecast |
| **Settings** | Warning windows, annual price increase, forecast horizon, and **lifespan policies** per category |

### Importing your spreadsheet
In Excel or Google Sheets, choose *Save as / Download → CSV*, then use **Asset Inventory → Import CSV**.

- **Required columns:** `asset_tag`, `category`, `purchase_date`, `purchase_cost`
- **Optional columns:** `name`, `department`, `status`, `warranty_end`, `support_end`, `assigned_to`, `notes`
- Common header names are recognized automatically ("Asset Tag", "Asset ID", "Type", "Cost", "Date Purchased", "Warranty Expiration", "End of Support"…).
- Dates can be `YYYY-MM-DD` or `MM/DD/YYYY`. Costs can include `$` and commas.
- Rows with problems are skipped and listed by row number; valid rows are still imported. You choose whether existing tags are **skipped** or **updated**.
- A blank template is linked on the import page, and `sample_data/messy_inventory_example.csv` shows how errors are reported.

## Business rules

| # | Rule |
|---|---|
| 1 | **Replacement date** = purchase date + lifespan for the category (defaults: Desktop 5 yrs, Laptop 4, Server 6, Network 7, Printer 5, Monitor 6, Phone 3, Tablet 3, Other 5). Past that date → *Replacement overdue*; within 180 days → *Replacement due soon*. |
| 2 | **Warranty:** end date passed → *Warranty expired*; within 90 days → *Warranty expiring soon*. |
| 3 | **Security support:** flagged **only** from a recorded end-of-support date. Passed → *Support expired*; within 180 days → *Support ending soon*. |
| 4 | **Priority** = the most serious finding: **Critical** (support expired) > **High** (replacement overdue) > **Medium** (warranty expiring, replacement or support end approaching) > **Low** (warranty already expired). |
| 5 | **Retired** and **Disposed** assets are excluded from findings and forecasts. |
| 6 | **Forecast cost** = purchase cost × (1 + annual price increase)^(years from purchase to replacement). Overdue replacements are budgeted in the current year. |

All windows, the price increase, the forecast horizon, and every lifespan can be changed in **Settings**.

## Project structure

```
AssetLogic/
├── run.py                    # start the app and open the browser
├── requirements.txt          # Flask
├── assetlogic/
│   ├── lifecycle.py          # business rules (pure functions, no I/O)
│   ├── validation.py         # input cleaning shared by forms and imports
│   ├── db.py                 # SQLite storage (assets, maintenance, policies, settings)
│   ├── csv_io.py             # CSV import/export
│   ├── web.py                # Flask routes (pages, forms, downloads)
│   ├── templates/            # HTML pages (Jinja)
│   └── static/               # CSS, blank import template
├── sample_data/              # fictional sample inventory + messy example
├── tests/                    # 56 unittest tests
├── tools/make_sample_data.py # regenerates the sample CSV
├── docs/                     # screenshots, test output
└── TESTING.md                # testing evidence
```

## Running the tests

```bash
python -m unittest discover -s tests -v
```

See [TESTING.md](TESTING.md) for normal, alternative, and problem-case results.

## Technology choices
- **Python + Flask:** a browser-based interface that runs locally now and could later be hosted on a company's internal network.
- **SQLite (built into Python):** a single-file database. Nothing extra to install or administer.
- **CSV (built-in `csv` module):** works with any spreadsheet program.
- **Charts:** drawn as inline SVG. No charting library, no JavaScript framework, and no internet connection needed.
- **unittest:** the standard-library test framework.

The planning brief proposed Pandas and Matplotlib. They were left out because the standard library covers the needs here. The brief encourages reducing dependencies when it improves deployment and reliability, and Flask is now the only package to install.

## Future development
- Login and roles, plus a production server (e.g. waitress), for hosting on a company network
- Automated device discovery from networked computers
- Multi-client support for managed service providers (MSPs)
- Email reminders before warranties expire

## Data notice
All sample data is fictional. Device model names are used only as realistic examples. The only real-world date used is Windows 10's public end-of-support date (Oct 14, 2025).

## AI use
This project was developed with an AI coding assistant (Claude) as required by the course. See the AI use memo for details of how it was used and how the team verified its output.
