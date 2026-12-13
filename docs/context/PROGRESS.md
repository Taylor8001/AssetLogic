# AssetLogic | Taylor's development handoff

**December 13, 2026 · Independent build on `main` · Due December 15 at 9:30 a.m. Central**

P0 works locally, P1–P3 are implemented and P4 is partial. **68 tests passed in 15.076s** on this checkout. The [candidate log](#candidate-log) preserves all 14 development prompts. Earlier next steps are historical. See [verification](#verification-log) for evidence.

### Working agreements and checkout

- Taylor uses GPT/Codex for all of P0–P5 and Claude Code to polish this same build. This supersedes the feature split and tool assignments in earlier guidance, including [AGENTS.md](../../AGENTS.md) and [CLAUDE.md](../../CLAUDE.md).
- Each partner builds the complete application in a separate repository. Compare two downloaded ZIPs with equivalent inputs and isolated databases. Choose a base and selectively integrate features for P6. No shared branch or repository merge is required.
- Taylor supplies prompts individually and handles all Git operations. Check assumptions against this checkout, [REQUIREMENTS.md](REQUIREMENTS.md) and Taylor's corrections. **The working tree contains modified and untracked files**, including the P2/P3 modules, annual plan view, tests and evidence. A repository ZIP from the current commit would omit them. Check `git status -sb` and preserve local work.

### Suggested next prompt · P4 financial CSV

> Add Finance CSV download for the saved `PlanRevision` selected in [views/annual_plan.py](../../views/annual_plan.py). Use its frozen lines and `summarize_plan` for P4 section 4. Compare the CSV with IT and Finance for T2 and T5, including the original after revision, unknown quotes and absent versus zero caps. Verify export leaves SQLite unchanged.

### Implemented workflows and results

| Area | What works on this build |
| --- | --- |
| P0 | Shared fixture, dated IT submission, Finance cap and optional reason. Separate local sessions recovered the same revision and $2,500 cap after a host restart. Stale returns failed. |
| P1 | [Equipment](../../views/equipment.py) entry, edits, retirement, history and [shared dated reviews](../../views/reviews.py). T3 rejected invalid batches without writes. T6 passed leap-day, deferral and coverage boundaries. |
| P2 | [Subscription](../../views/subscription.py) renewal, reduction and cancellation. T4 verified $3,000 annual savings from effective renewal. [Requests](../../views/purchase.py) support hold, approval, decline and explicit acquisition. T1 issued two cameras and one service. Repeating the save kept the increase at $920. |
| P3 | IT opens on the [queue](../../views/dashboard.py). Counts, chart, search, filters, empty results and navigation passed. After another session edited SW-1, Critical fell from 3 to 2 and High rose from 0 to 1. Both reviews persisted. |
| P4 | Finance opens the plan. Both roles see history, comparisons and unresolved Critical work. T2 showed $500 remaining and a $700 upper gap at $2,500. T5 calculations passed for low, zero and absent caps and a missing Critical quote. |

### Architecture and SQLite relationships

[app.py](../../app.py) serves both roles from one Streamlit host. The selector is demo navigation only. Keep controls in session state and reload shared facts on Refresh. [Storage](../../storage.py) uses `data/assetlogic.sqlite3`, overridable by `ASSETLOGIC_DB_PATH` or an explicit path. Upgrade in place. Seed [p0_fixture](../../sample_data/p0.py) only on fresh initialization unless `seed_demo=False`. Use bound SQL, foreign keys, short transactions, deliberate writes and reload on `StaleRevisionError`.

| Relationship | Interface and invariant |
| --- | --- |
| `items.item_id` → `item_history`, `reviews`, `plan_lines.source_id` | Globally unique IDs. `list_items()` defaults to active equipment. `add_item`, `save_item` and `retire_item` preserve dated JSON snapshots keyed by item and revision. |
| `reviews` keyed by `review_id` | `review_panel` appends with `add_review`. Latest review date wins, then insertion order. Request decisions update status atomically with the review. |
| `subscription_terms` and `purchase_requests` → `item_history(item_id, revision)` | `save_subscription` and `save_request` version details. `get_subscription` and `get_request` accept an item revision. |
| `acquisition_links(request_id, position)` → unique `result_id` | Both IDs reference items. `acquire_request` checks approval and revision before issuing all records and links atomically. Use `acquired_items` and `source_request_id` to navigate. |
| `plan_revisions(plan_id, revision)` → `plan_lines(plan_id, revision, position)` | `save_plan` appends the next snapshot. `get_plan` accepts an optional revision. [PlanRevision](../../planning.py) freezes prices, reasons and priorities. Each expense ID has one source and at most one line per year within a revision. |

### Rules to preserve

- `Storage.queue_records` reads one snapshot. [build_queue](../../dashboard.py) sorts by IT priority then deadline, undated last. Unreviewed items remain separate. Use the earlier of the review deadline and an outstanding notice deadline. Keep billing and replacement dates independent. Queue flags reflect live prices even when a saved plan has a different quote.
- [evaluate_lifecycle](../../lifecycle.py) keeps the [demo policy](../../README.md#lifecycle-dates), IT forecast override, warranty and support separate. Expiry never sets priority. [Equipment CSV](../../equipment_csv.py) previews add-only batches, rechecks IDs on confirmation and exports active inventory.
- [Subscription](../../subscriptions.py) applies confirmed seat counts by bill date. Use scheduled charges for `SUB:<id>`, keeping potential annual savings separate.
- [PurchaseRequest](../../purchases.py) produces one `REQ:<id>` line per year. Count quantity × unit price once in the purchase year and one service fee per order per due period. Acquisition date replaces target date for new schedules. A linked `OrderSubscription` shares those bills. Never add its charges or issued asset prices again.
- Fresh `PLAN-2027` starts at returned revision 1. `submit_plan` appends a UTC-dated submission and clears the cap. `return_cap` answers the latest submission once at the same revision. A cap never authorizes acquisition. `revise_expense` previews IT choices. Funding L1 counts it once in 2027 and clears the reserve and linked 2028 purchase. Keep unrelated bills in their due years. `save_revision` retains the cap. `select_revision` finds the preceding return for comparison.
- [money.py](../../money.py) uses integer USD cents. `summarize_plan(lines, year, cap_cents=None)` includes Critical required within required, required within planned, and contingencies only in upper. Balance equals cap minus planned. Never sum gaps. Preserve known components, distinct unpriced sources and `incomplete_fields`. Zero is confirmed. A missing cap leaves comparisons unset.

### Remaining work and verification

- P4 is limited to `PLAN-2027`. Reviewed requests and subscriptions can be included. General equipment-to-plan generation, other plan years, financial CSV and end-to-end T2/T5 export checks remain open. Named-seat subscriptions currently allow one confirmed decision per item.
- P5 needs expanded fictional history beyond the two-device seed. Keep cameras for live entry and isolate T2. T7 still needs the complete revision, export, restart and stale-save check on two physical computers. Browser layout and human review remain pending.
- P6 comparison, integration, final-build evidence, clean install, public link verification, memos and rehearsal remain open. Follow [CAPSTONE.md](CAPSTONE.md).

Verified on Python 3.14.7, Streamlit 1.68.0 and SQLite 3.50.4. The [guide](../setup.md) suggests Python 3.12. Run from the root. Tests use temporary databases.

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

### 2026-12-13 | Taylor's repository | main | Codex | P4 returned-plan revisions

Taylor requested IT classification, funding, deferral, reserves, comparison and unresolved Critical work. [Streamlit tests](../../tests/test_app.py) confirmed the $3,200 cap alone left L1 deferred. IT funded it once in 2027, Finance refreshed to revision 3 and reopened revision 2 with the reserve and 2028 purchase intact. Stale saves failed. A separate case retained a $120 service charge and flagged the Critical shortfall and missing quote. All 46 tests passed. [Evidence](../evidence/T2-T5-calculations.md). Human review, financial CSV and physical T7 remain open.

### 2026-12-13 | Taylor's repository | main | Codex | P2 subscriptions

Taylor requested renew, reduce and cancel decisions with usage, notice, billing and effective dates. [T4](../evidence/T4-subscriptions.md) passed. The 50-to-25 reduction saved $3,000 annually from July 1. Monthly billing at $10 yielded $4,500 for the transition year. Invalid seats and stale confirmations were rejected. All seven [subscription tests](../../tests/test_subscriptions.py) and all 53 suite tests passed. Human review is pending. Next suggested task is T1.

### 2026-12-13 | Taylor's repository | main | Codex | P2 purchase decisions

Taylor requested new purchase entry through approval, hold or decline. [T1](../evidence/T1-purchases.md) increased the plan by $920 once. A $3,200 Finance return left CAM-1 proposed. Inventory stayed at two devices through approval. A stale submission after a hold failed. Fixed an undefined ID in the shared review confirmation and reran all 58 tests successfully. Human review and acquisition remain open.

### 2026-12-13 | Taylor's repository | main | Codex | P2 acquisition

Taylor requested acquisition, issued IDs and T1 replay protection. [T1 evidence](../evidence/T1-purchases.md) confirms two owned cameras and one order-wide subscription survived reopening and duplicate attempts. The 2027 plan stayed at $2,920. A forced link failure rolled back the entire acquisition. All 62 tests passed. Human review is pending. Next suggested task is the P3 queue.

### 2026-12-13 | Taylor's repository | main | Codex | P3 dashboard

Taylor requested the combined opening queue. [Six dashboard tests](../../tests/test_dashboard.py) covered ordering, dates, empty results, clearing filters, register navigation and a two-session review edit. After refresh, Critical fell from three to two and High rose from zero to one. Both SW-1 reviews persisted. Existing plan tests now explicitly open Annual plan. All 68 tests passed. Human layout review and P4 export remain open.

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
| P3 opening queue | Passed using all three persisted record types | [P3 evidence](../evidence/P3-priority-queue.md) | Human layout review pending |
| T1 camera request | Passed through acquisition, separate-process reopening, repeat saves and service billing | [T1 results](../evidence/T1-purchases.md) | Human review pending |
| T2 budget revision | Calculation and interactive revision passed in simulated IT and Finance sessions | [T2 results](../evidence/T2-T5-calculations.md) | Export pending |
| T3 invalid import | Passed on Taylor's build. Both invalid batches left the database unchanged. | [T3 errors, hashes and export](../evidence/T3-equipment-csv.md) | Corrected template imported and round-tripped successfully. |
| T4 seat savings | Annual and monthly schedules, effective renewal, reruns and invalid counts passed | [T4 results](../evidence/T4-subscriptions.md) | Human review pending |
| T5 cap and quote | Calculation passed for low, zero and absent caps and the missing quote | [T5 results](../evidence/T2-T5-calculations.md) | Full UI and export comparison pending |
| T6 date boundaries | Passed in automated tests on Taylor's build | [Fixed date and deferral](../evidence/T6-lifecycle.md) | No failure observed |
| T7 two devices and restart | Pending | | |
| P6 public link and fresh install | Pending | | |

Use a fresh copy of the verification table for the integrated release. Preserve earlier results under their candidate names.
