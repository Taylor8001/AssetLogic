# AssetLogic

AssetLogic is a planned Streamlit app for IT asset lifecycle management. IT reviews equipment, subscriptions and purchase requests. Finance returns a spending cap so IT can revise the annual plan.

This checkout contains the project structure and planning documents. The app and tests still need to be written.

## Start here

Follow the [Windows setup guide](docs/setup.md) to create and verify your virtual environment in VS Code or PowerShell.

For development, see the [shared agent guide](AGENTS.md), [project context](docs/context/README.md) and [progress log](docs/context/PROGRESS.md).

## Two independent builds

Taylor (Codex) and the other partner (Claude Code) each build P0–P5 in a separate checkout with its own environment, database and exports. Each checkout uses the layout below. The [team brief](docs/context/AssetLogic_Two_Build_Scope.pdf) describes how to compare both versions using T1–T7, choose a base and integrate selected features for one P6 release.

## Project layout

| Path | Purpose |
| --- | --- |
| `AGENTS.md`, `CLAUDE.md` | Shared guidance and Claude's entry point |
| `docs/context/` | Team scope, product requirements, grading checklist and progress log |
| `requirements.txt` | Python dependencies for installation from the repository root |
| `app.py`, `storage.py`, `planning.py` | Planned entry point, SQLite access and budget calculations |
| `views/` | Streamlit screens for IT and Finance |
| `sample_data/` | Fictional demo records and the equipment CSV template |
| `data/` | Local host database and runtime files, excluded from Git |
| `output/` | Local exports for this checkout, excluded from Git |
| `tests/`, `tests/fixtures/` | Automated checks and isolated inputs for T1–T7 |
| `docs/evidence/` | Saved screenshots and test output grouped by build and revision |
| `docs/submission/` | Capstone memos, presentation and shared submission materials |
