# AssetLogic | Start here and update as work happens

December 12, 2026 · Due December 15 at 9:30 a.m. Central

Taylor confirmed professor approval of Streamlit. Use Python, Streamlit and SQLite. The agreed target is one hosted app accessible from two computers. The host, actual repository state, implementation, test results and public link still require verification. Git, a local clone, VS Code, Codex and Claude Code were reported set up. Reconcile any newer work in your checkout before taking a task.

## Current workflow

Taylor builds a complete GPT/Codex version. The other partner builds a complete Claude Code version. Both complete P0-P5 independently, compare the outcomes and assemble one P6 release. Record the actual stage and branch here as work occurs.

| Stage | Suggested branch | Responsibility |
|---|---|---|
| Independent GPT build | build/gpt | Taylor, entire application |
| Independent Claude build | build/claude | Partner, entire application |
| Comparison | Both saved revisions | Review using the same examples |
| Integration | integration/assetlogic | One editor at a time, second partner verifies |
| Final release | Team-selected release branch | Both partners test and present |

Use existing branch names or separate repositories if work has started. For a new shared repo, commit the scope and setup first, then create independent branches before coding P0. Keep each candidate's files, history, virtual environment and database separate. Ensure .gitignore excludes .venv/, __pycache__/, local databases and journals and .streamlit/secrets.toml. Keep sample-generation code or sample CSV files tracked.

## Complete build checklist

- [ ] P0. Persist an IT submission and return a Finance cap.
- [ ] P1. Manage equipment, dated reviews, lifecycle dates and inventory CSV.
- [ ] P2. Review licenses and fulfill new purchase requests.
- [ ] P3. Verify the IT dashboard and filters across all three types.
- [ ] P4. Reconcile annual amounts, revisions, returned limits and exports.
- [ ] P5. Create fictional history and record test evidence.
- [ ] Compare both snapshots and agree on a base.
- [ ] Adapt selected features in a dedicated checkout and recheck the final build.
- [ ] P6. Test the download, assemble evidence and prepare the joint presentation.

Proposed P0 fixture for a fresh repo. Use a single plan filtered to 2027. RTR-001 has expense R1, required, Critical, 200000 one-time cents. LAP-001 has expense L1, contingency, Medium, 120000 one-time cents and a separate 2028 planned entry for L1. All recurring charges here are explicit zero. At 250000 cents approved, expect 50000 remaining and 70000 upper gap. Record agreed field names and any deviations below.

## Windows setup in each VS Code checkout

See the [Windows setup guide](../setup.md) for environment setup, verification and launch commands. Keep SQLite on the host's persistent disk. Both browsers in the demo must connect to the same build. Document final commands and data location in the README.

## Candidate log

Record the build, branch, author, date, agent prompt, change, actual observation, evidence location, human review and next step. Keep any existing logs. Each partner maintains their own history.

## Integration decisions

Record the two starting commit IDs or snapshot names, the chosen base and why. Copy relevant attribution from the other build into this log. Keep prototype results separate from release results.

| Feature | Evidence from GPT | Evidence from Claude | Decision and reason | Integration check |
|---|---|---|---|---|
| Example categories | Test or file reference | Test or file reference | Keep / adapt / repair / defer | Evidence for final build |

For each feature transfer, record the source snapshot, relevant behavior, affected tests, outcome and reviewer's observation. Keep both original snapshots available until submission.

## Verification log

| Check | Actual outcome | Evidence or issue | Fix and retest |
|---|---|---|---|
| T1 camera request | Pending | | |
| T2 budget revision | Pending | | |
| T3 invalid import | Pending | | |
| T4 seat savings | Pending | | |
| T5 cap and quote | Pending | | |
| T6 date boundaries | Pending | | |
| T7 two devices and restart | Pending | | |
| P6 public link and fresh install | Pending | | |

Use a fresh copy of the verification table for the integrated release. Preserve earlier results under their candidate names.
