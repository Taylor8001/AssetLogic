# AssetLogic | Shared instructions for coding agents

Build an IT lifecycle manager for equipment, software subscriptions and new technology. IT decides what needs attention and why. Finance reviews the cost and returns a spending limit. Due Tuesday, December 15, 2026 at 9:30 a.m. Central.

## Start each session

1. Read docs/context/REQUIREMENTS.md (behavior and checks), docs/context/CAPSTONE.md (course constraints) and docs/context/PROGRESS.md (latest handoff and owner). Inspect the branch, git status, existing code and tests. Preserve both partners' edits. Treat unchecked examples as plans.
2. Follow the human's assignment. Otherwise work on the next unfinished part for this branch. Match existing paths and interfaces where possible. Follow the active build or integration stage below. A read-only prompt takes precedence over logging instructions.
3. Complete one reviewable task at a time. Run the relevant tests and exercise its normal entry point. Report files changed, how to reproduce, observed result, remaining gap and next dependency. Append a short branch-specific entry to docs/context/PROGRESS.md. Never invent results, human checks, contributions or approval.
4. Keep changes local unless the user requests a commit, push, merge or publication. Avoid unrelated rewrites and new dependencies.

## Decisions in force as of December 12

- Python, professor-approved Streamlit for the browser UI, SQLite through Python's sqlite3 for durable storage. The framework approval is settled. Use requirements.txt for the version. Use standard-library csv, datetime and unittest where appropriate. pandas and seaborn are also permitted. Ask the professor before requiring another outside module. Declare direct dependencies if imported.
- One host runs the app and owns one persistent SQLite file. IT and Finance use separate browser sessions at the same URL. Use a demo role selector and fictional data. Treat the selector as navigation only. Session state is for transient controls. Reload shared records from SQLite on refresh.
- The submission target is a downloadable public project with setup instructions and seed data. Also rehearse the two-computer demo. A public running-app submission has different Canvas requirements in docs/context/CAPSTONE.md.
- Prefer a small set of modules. Use app.py as the suggested entry point for a new repo. Keep UI, storage and rule calculations separate. All views and exports call the same calculation functions. Use integer cents, ISO dates, stable IDs and explicit null values for unknown amounts.
- Write only on deliberate saves. Use parameterized SQL and short transactions. Detect outdated edits by revision and offer reload. Keep prior submissions intact. Initialize and seed a fresh database once. Never silently clear or reseed an existing database. Exclude local databases, virtual environments, secrets and caches from commits.
- Build the full P0-P5 candidate independently. P6 is for the final integrated release. The product must show a useful IT decision even before anyone opens Finance. Real accounts, automatic discovery, live vendor feeds and production deployment are outside the class build.

## Two complete builds, one release

Taylor uses GPT in Codex. The other partner uses Claude Code. Each independently implements all of P0-P5 in their own checkout. Supersede any earlier feature split. Respect work already in place. Each candidate owns its UI, entry point, schema, persistence, calculations, tests and demonstration data. Share the behavioral requirements and test inputs. Internal structures may differ.

- Development stage. Work only on the current candidate. Use a separate environment, database and output folder per build. When testing on one host, use different ports. Never connect one candidate to the other's live database. Keep human contributions and agent results in that candidate's log.
- Comparison stage. Review two identified code snapshots without editing either. Use disposable copies with separate fresh data to exercise equivalent cases. Distinguish observed results from inspection, screenshots and unknowns. Use the same criteria for both. Cite evidence for each recommendation. Preserve both originals.
- Integration stage. The team chooses a working base and a separate integration branch or checkout. Keep one app entry point, schema and source of calculations. Adopt one selected behavior at a time. Adapt it to the base, retain useful tests and recheck affected workflows. Avoid wholesale branch merges, parallel databases and duplicate implementations. Preserve current data and prior submitted revisions.
- Release stage. Record any relevant contributions from both development histories. Test T1-T7 on the integrated app, including a real two-computer exchange. Mark unresolved checks as pending. Use final-build evidence for the submission.

Use the VS Code Source Control panel for routine Git instructions. The team chooses what to stage, commit, push and release.
