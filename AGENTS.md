# AssetLogic | Shared instructions for coding agents

Build an IT lifecycle manager for equipment, software subscriptions and new technology. IT decides what needs attention and why. Finance reviews the cost and returns a spending limit. Due Tuesday, December 15, 2026 at 9:30 a.m. Central.

[CLAUDE.md](CLAUDE.md) imports this guide so both tools share the same project instructions.

## Start each session

1. Read the handoff above `## Candidate log` in [PROGRESS.md](docs/context/PROGRESS.md) for current work and ownership. Check [REQUIREMENTS.md](docs/context/REQUIREMENTS.md) for behavior, calculations and tests or [CAPSTONE.md](docs/context/CAPSTONE.md) for grading, evidence, memos and presentation. Inspect the working tree and relevant code and tests. Preserve existing work.
2. Work only on the task Taylor supplied. Keep `docs/context/` for current guidance and progress. Taylor selects one task from the [prompt list](docs/prompts/DEVELOPMENT_PROMPTS.md). Consult the [scope PDF](docs/reference/AssetLogic_Capstone_Scope.pdf), older logs or `docs/reference/archive/` only when needed.
3. For changes, verify the affected path, report actual results and remaining gaps, and add a short entry to PROGRESS.md. Keep read-only requests read-only. Separate automated checks from human observations. Never infer approvals or contributions.
4. Leave Git operations and publication to Taylor. Avoid unrelated rewrites and new dependencies.

## Decisions in force as of December 13, 2026

- Python, professor-approved Streamlit for the browser UI, SQLite through Python's sqlite3 for durable storage. The framework approval is settled. Check [requirements.txt](requirements.txt) for the Streamlit version. Use standard-library csv, datetime and unittest where appropriate. pandas and seaborn are also permitted. Ask the professor before requiring another outside module. Declare direct dependencies if imported.
- Demonstrate offline on one computer after installation. Use the localhost launch in docs/setup.md, one persistent local SQLite file and fictional data. Switch IT and Finance with Demo role in one browser. The selector provides navigation only. Keep transient controls in session state and reload records on Refresh.
- The submission target is a public download with setup instructions and seed data. Check the signed-out download separately from the offline rehearsal. See docs/context/CAPSTONE.md for submission options.
- Prefer a small set of modules. Use app.py as the suggested entry point for a new repo. Keep UI, storage and rule calculations separate. All views and exports call the same calculation functions. Use integer cents, ISO dates, stable IDs and explicit null values for unknown amounts.
- Write only on deliberate saves. Use parameterized SQL and short transactions. Detect outdated edits by revision and offer reload. Keep prior submissions intact. Initialize and seed a fresh database once. Never silently clear or reseed an existing database. Exclude local databases, virtual environments, secrets and caches from commits.
- Build the full P0-P5 candidate independently. P6 is for the final integrated release. The product must show a useful IT decision even before anyone opens Finance. Real accounts, automatic discovery, live vendor feeds and production deployment are outside the class build.

## Two complete builds, one release

Taylor uses GPT/Codex to build P0–P5 and Claude Code to polish this same checkout. Each partner builds the entire app in a separate repository. Share behavioral requirements and test inputs. Internal structures may differ.

- Development stage. Work only on the current candidate. Use a separate environment, database and output folder per build. When testing on one host, use different ports. Never connect one candidate to the other's live database. Keep human contributions and agent results in that candidate's log.
- Comparison stage. Taylor will prepare two Git worktrees in one workspace, one for Taylor's build and one on a new branch containing the partner's project files. Check `git worktree list`, paths, branches, commits and local changes before comparing or resuming. Preserve both candidates. Use isolated test data and the same criteria. Cite evidence and distinguish observations from inspection and unknowns.
- Integration stage. Keep both source versions accessible. Confirm the team's integration target before editing. Record the source branches, revisions, worktree folders and selected changes in PROGRESS.md. Adapt one agreed behavior at a time. Keep one entry point, schema and calculation path. Preserve existing data, prior submissions and useful tests.
- Release stage. Record actual contributions. Repeat T1–T7 on the final build, including the one-computer rehearsal. Mark unverified checks pending. Use final-build evidence for submission.
