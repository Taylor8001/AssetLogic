# AssetLogic | Taylor's development handoff

**December 13, 2026 · Independent build · Deadline December 15 at 9:30 a.m. Central**

P0 works locally, P1 is implemented and the P4 calculation engine is tested. **40 automated tests passed** on this checkout. The [candidate log](#candidate-log) preserves all nine completed development prompts and outcomes in order. Earlier “next” notes describe the state at that time. See the [verification log](#verification-log) for current test coverage.

### Working agreements that supersede earlier documents

- Taylor uses GPT/Codex to build all of P0–P5, then Claude Code to polish this same application. Disregard the older feature split and the assignment of Claude exclusively to the partner in [AGENTS.md](../../AGENTS.md) and [CLAUDE.md](../../CLAUDE.md).
- The partner builds independently in a separate repository. Compare two downloaded ZIP snapshots using equivalent inputs and separate databases. Select a base and adapt individual features for P6. No shared feature branches or repository merge are required.
- Taylor manages staging, commits, pushes, pulls and branches. At handoff the branch is `main`. README and this log are modified. Application code, tests, sample files and evidence are **untracked**. Preserve them and check the working tree before editing. A ZIP from the current committed tree would omit the application.
- Taylor supplies prompts one at a time. Check generated assumptions against the checkout and Taylor's corrections. Use [REQUIREMENTS.md](REQUIREMENTS.md) for acceptance criteria and [CAPSTONE.md](CAPSTONE.md) for grading.

### Suggested next prompt · P4 returned-plan revision

Taylor has not supplied the next exact prompt. The immediate gap after the calculation work is that [T2](../../tests/test_planning.py) constructs the funded lines directly in the test.

> Let IT reopen a returned plan, compare it with the original and deliberately save a revised selection. In T2, show that a $3,200 cap alone leaves L1 deferred. When IT funds it, count L1 once in 2027, clear its contingency and linked 2028 purchase, and preserve other recurring obligations and the original snapshot. Verify Finance sees the new revision after refresh, reopening preserves both revisions, and stale saves fail.

### Build status and remaining work

| Part | Current state |
| --- | --- |
| P0 | Fixture, storage, dated IT submission, Finance cap, optional reason and refresh work. Local restart passed. Two physical computers on the presentation network remain unverified. |
| P1 | Equipment register, retirement and history, dated reviews, lifecycle dates and add-only CSV are implemented. T3 and T6 passed. |
| P2 | Subscription and request screens save IDs, names and reviews only. Reuse those IDs for seat and billing logic, renewal decisions, request states, acquisition links and charge deduplication. T1 and T4 pending. |
| P3 | No combined priority queue, counts, chart, search or filters. IT currently opens Annual plan. |
| P4 | The screen reads the latest `PLAN-2027` and submits a copy. There is no line editor, live register-to-plan calculation, year/revision picker, comparison or financial CSV. The screen shows only part of the summary and a general quote warning. Expose Critical and gap details and mark affected figures incomplete. |
| P5–P6 | Only the two-device starter history is seeded. Expand fictional history per P5, keep cameras for live entry and isolate T2. Comparison, integration, final evidence, clean install, public link, memos and rehearsal remain open. |

### Architecture and persistence

[app.py](../../app.py) runs Streamlit on one host. IT and Finance use the same URL. The role selector is demo navigation only. Refresh reruns the page and reads SQLite. Keep shared facts out of session state. [Equipment](../../views/equipment.py) and [reviews](../../views/reviews.py) share [frozen records](../../planning.py) and [Storage](../../storage.py).

`Storage()` uses `data/assetlogic.sqlite3`, configurable via `ASSETLOGIC_DB_PATH` or an explicit test path. Initialization upgrades old schemas and seeds [p0_fixture()](../../sample_data/p0.py) only when creating tables unless `seed_demo=False`. Preserve existing data. Use bound SQL, foreign keys and short transactions. Write on explicit actions and handle `StaleRevisionError` by reloading.

| SQLite relationship | Important behavior |
| --- | --- |
| `items.item_id` → `item_history`, `reviews`, `plan_lines.source_id` | IDs are unique across equipment, subscription and request. `list_items()` defaults to active equipment. Specify `record_type` for other types. |
| `item_history(item_id, revision)` | `add_item`, `save_item` and `retire_item` preserve dated JSON snapshots. Retiring reserves the ID and retains reviews and plan links. |
| `reviews.review_id` | `review_panel` uses `add_review(expected_count=...)` for all types. `list_reviews` sorts by review date then insertion order. The last entry sets IT priority. |
| `plan_revisions(plan_id, revision)` → `plan_lines(plan_id, revision, position)` | `save_plan` appends a revision and its lines atomically. `get_plan` accepts an optional revision. Lines freeze prices, reasons and priorities. Each expense ID belongs to one source and occurs at most once per year in a revision. |

### Rules to preserve

- The fixture starts at returned revision 1. `submit_plan` creates revision 2 on the first click, timestamps it in UTC and clears prior return fields on the new revision. `return_cap` accepts a response once on the latest submitted revision without changing its number. A cap never authorizes acquisition.
- [evaluate_lifecycle](../../lifecycle.py) uses ISO dates, completed years, February 28 for non-leap anniversaries and independent coverage flags through day 60 inclusive. IT's date overrides the policy fallback for forecasts. Expiry never sets priority. [Category lifespans](../../README.md#lifecycle-dates) are demo choices because the scope did not set them.
- [Equipment CSV](../../equipment_csv.py) uses the [template](../../sample_data/equipment_template.csv). `Storage.equipment_csv` previews first and rechecks IDs on confirmation. All rows and history commit together. Export active equipment only.
- [money.py](../../money.py) converts USD to integer cents. `summarize_plan(lines, year, cap_cents=None)` sums only selected-year charges. Critical required is a subset of required. Planned includes required. Upper adds contingencies. Balance is cap minus planned. Never add the three gaps together.
- Zero is confirmed. A missing cap leaves comparisons unset. Missing prices retain known components. Count distinct source IDs per bucket and overall. Use `incomplete_fields` before drawing funding conclusions. Keep decision, billing and replacement dates independent.

### Local verification

The [setup guide](../setup.md) suggests Python 3.12. The verified Windows `.venv` uses Python 3.14.7, Streamlit 1.68.0 and SQLite 3.50.4. Run from the repository root. Tests use temporary databases.

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m streamlit run app.py
```

## Candidate log

Record the build, branch, author, date, agent prompt, change, actual observation, evidence location, human review and next step. Keep any existing logs. Each partner maintains their own history.

### 2026-12-13 | Taylor's repository | main | Codex

Taylor requested the smallest P0 contract and runnable router/laptop example with verified L1 linkage. Added the records, annual summary and fixture above. All four [contract tests](../../tests/test_p0.py) passed. The fixture printed the expected 50000-cent balance and 70000-cent upper gap. Human review is pending. Next, persist the submission and returned cap in SQLite. P0 and the full T2 and T7 checks remain open.

### 2026-12-13 | Taylor's repository | main | Codex | SQLite

Taylor requested configurable SQLite storage and a temporary database reopen test. Implemented the interface above. All nine tests passed, including five [storage checks](../../tests/test_storage.py). Reopening preserved the edited name and added review with exactly two items, three reviews, one revision and three lines. Separate connections verified a zero cap and revision history. Human review is pending. Next, connect Streamlit and verify the handoff on two computers after a host restart.

### 2026-12-13 | Taylor's repository | main | Codex | IT submission

Taylor requested a dated 2027 submission, role selector, Refresh and protection against duplicate or changed snapshots. Added [app.py](../../app.py), submission timestamps and an upgrade for existing SQLite files. The first Streamlit test exceeded 10 seconds. Increased the test timeout to 60 seconds and reran the suite. All 13 tests passed. [Streamlit tests](../../tests/test_app.py) confirmed one new revision after reruns, a stale click rejected, a Finance refresh showing the submission and revision 2 unchanged after a later price and reason edit. Human review and a physical two-computer test remain pending. Next, enable Finance to return a cap from the screen.

### 2026-12-13 | Taylor's repository | main | Codex | Finance return

Taylor requested the shared P0 round trip, second-session cap, restart and stale save. Added Finance entry and IT refresh display, including the optional reason and return time. All 16 automated tests passed. The [local server check](../evidence/P0-round-trip.md) recovered PLAN-2027 revision 2 and the $2,500 cap in both roles after restarting Streamlit. An older $1,800 response was rejected. Physical two-computer verification and human review remain pending.

### 2026-12-13 | Taylor's repository | main | Codex | Equipment register

Taylor requested device entry, viewing, editing and retirement with persistent history. Implemented the [IT register](../../views/equipment.py) and upgraded the shared SQLite item records. The original rename test expected revision 1 after an edit. Updated it to verify revision 2 and the retained original. [Equipment tests](../../tests/test_equipment.py) reopened TAB-001 at Dock B, retired it and reopened the register again. Active inventory omitted TAB-001. Retired showed all three snapshots, the earlier Dock A location and the IT review. Human verification is pending. Review entry, lifecycle calculations and CSV exchange remain open.

### 2026-12-13 | Taylor's repository | main | Codex | T6

Taylor requested lifecycle dates and fixed-date verification including warranty expiry, leap day and a deferral. Added the read-only lifecycle summary to active and retired records. All 24 tests passed. [T6 evidence](../evidence/T6-lifecycle.md) records the 2027-02-28 run and the unchanged Medium review priority. Human review remains pending. Review entry and CSV exchange remain open in P1.

### 2026-12-13 | Taylor's repository | main | Codex | Shared IT reviews

Taylor requested a reusable dated review and verification that later decisions preserve earlier ones. Added typed records and one SQLite review path and form. The [review tests](../../tests/test_reviews.py) saved Medium and High assessments on equipment, a subscription and a purchase request. After reopening, each displayed High as latest and retained the complete Medium decision. Tests also covered same-day ordering, backdating, stale and incomplete input, retirement and legacy migration. Human review is pending. P1 CSV exchange remains open.

### 2026-12-13 | Taylor's repository | main | Codex | Equipment CSV

Taylor requested a matching import template and export, validated add-only preview and T3 proof. Added the CSV screen and atomic batch save. All 34 tests passed. [T3 evidence](../evidence/T3-equipment-csv.md) shows matching database hashes after both failures and a process restart. The valid export preserved empty prices and explicit zeros through reimport. Human review is pending. P2 subscription and request workflows remain open.

### 2026-12-13 | Taylor's repository | main | Codex | P4 calculations

Taylor requested the pure annual summary against P0, including T2 and T5. Extended the summary and verified the $500 balance and $700 upper gap, distinct shortfalls, absent and zero caps, and a missing Critical quote. All six [calculation tests](../../tests/test_planning.py) and all 40 suite tests passed. [Recorded results](../evidence/T2-T5-calculations.md) use a separate funded input for T2. Interactive revision, export verification and human review remain pending.

## Integration decisions

Record the two starting commit IDs or snapshot names, the chosen base and why. Copy relevant attribution from the other build into this log. Keep prototype results separate from release results.

| Feature | Evidence from GPT | Evidence from Claude | Decision and reason | Integration check |
|---|---|---|---|---|
| Example categories | Test or file reference | Test or file reference | Keep / adapt / repair / defer | Evidence for final build |

For each feature transfer, record the source snapshot, relevant behavior, affected tests, outcome and reviewer's observation. Keep both original snapshots available until submission.

## Verification log

| Check | Actual outcome | Evidence or issue | Fix and retest |
|---|---|---|---|
| P0 local round trip | Passed with automated sessions and a local server restart | [P0 evidence](../evidence/P0-round-trip.md) | Physical two-computer check pending |
| T1 camera request | Pending | | |
| T2 budget revision | Calculation passed for original and funded inputs | [T2 results](../evidence/T2-T5-calculations.md) | Interactive revision and export pending |
| T3 invalid import | Passed on Taylor's build. Both invalid batches left the database unchanged. | [T3 errors, hashes and export](../evidence/T3-equipment-csv.md) | Corrected template imported and round-tripped successfully. |
| T4 seat savings | Pending | | |
| T5 cap and quote | Calculation passed for low, zero and absent caps and the missing quote | [T5 results](../evidence/T2-T5-calculations.md) | Full UI and export comparison pending |
| T6 date boundaries | Passed in automated tests on Taylor's build | [Fixed date and deferral](../evidence/T6-lifecycle.md) | No failure observed |
| T7 two devices and restart | Pending | | |
| P6 public link and fresh install | Pending | | |

Use a fresh copy of the verification table for the integrated release. Preserve earlier results under their candidate names.
