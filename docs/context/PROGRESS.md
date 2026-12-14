# AssetLogic | Taylor's development handoff

**December 14, 2026 · Independent build on `main` · Due December 15 at 9:30 a.m. Central**

P0–P5 workflows are implemented, including equipment planning and year selection. [Prompt 18](#2026-12-14--taylors-build--prompt-18-verification) passed T1–T6, year switching, equipment planning and SQLite recovery. All 108 tests passed after the [Finance revision change](#2026-12-14--taylors-build--finance-revisions). Older log entries use the previous numbering.

### Working agreements and checkout

- Taylor uses GPT/Codex for all of P0–P5 and Claude Code to polish this same build. Both follow [AGENTS.md](../../AGENTS.md).
- Each partner builds the complete application in a separate repository. Taylor plans to put the partner's project files on a new branch and open both builds in separate Git worktrees in one workspace. Compare them with equivalent inputs and isolated databases. Choose a base together and selectively integrate features for P6.
- Taylor supplies prompts individually and handles all Git operations. Check assumptions against this checkout, [REQUIREMENTS.md](REQUIREMENTS.md) and Taylor's corrections. Check `git status -sb` and preserve local work.

### Next checks

Next is [prompt 19](../prompts/DEVELOPMENT_PROMPTS.md#19-rehearse-on-one-computer), the manual offline T7 rehearsal. Use one computer, one browser and one disposable database. Switch **Demo role** from IT to Finance, back to IT, then Finance for CSV. The [course scope](../reference/AssetLogic_Capstone_Scope.pdf) includes SQLite backup and restore alongside equipment CSV and Finance reports. Skip the archived 18B CSV proposal and network features.

### Implemented workflows and results

| Area | What works on this build |
| --- | --- |
| P0 | Shared fixture, dated IT submission, Finance cap and optional reason. Separate local sessions recovered the same revision and $2,500 cap after a host restart. Stale returns failed. |
| P1 | [Equipment](../../views/equipment.py) entry, edits, retirement, history and [shared dated reviews](../../views/reviews.py). T3 rejected invalid batches without writes. T6 passed leap-day, deferral and coverage boundaries. |
| P2 | [Subscription](../../views/subscription.py) renewal, reduction and cancellation. T4 verified $3,000 annual savings from effective renewal. [Requests](../../views/purchase.py) support hold, approval, decline and explicit acquisition. T1 issued two cameras and one service. Repeating the save kept the increase at $920. |
| P3 | IT opens on the [queue](../../views/dashboard.py). Counts, chart, search, filters, empty results and navigation passed. After another session edited SW-1, Critical fell from 3 to 2 and High rose from 0 to 1. Both reviews persisted. |
| P4 | Both roles see history, comparisons and unresolved Critical work. Finance can [export the selected revision](../../plan_csv.py). T2 and T5 matched both screens, including the $500 balance and $700 upper gap at $2,500. |
| P5 | [Demo history](../../sample_data/demo.py) spans six weeks, all five priorities and a prior Finance return. [Two restarts](../evidence/P5-demo-history.md) preserved an edited quote without duplicating records. |

### Architecture and SQLite relationships

[app.py](../../app.py) serves both roles from one Streamlit host. The selector is demo navigation only. Keep controls in session state and reload shared facts on Refresh. [Storage](../../storage.py) uses `data/assetlogic.sqlite3`, overridable by `ASSETLOGIC_DB_PATH` or an explicit path. Upgrade in place. `_seed_demo` runs only during fresh initialization unless `seed_demo=False`. [p0_store](../../tests/fixtures/p0.py) loads the isolated two-device fixture for tests. Use bound SQL, foreign keys, short transactions, deliberate writes and reload on `StaleRevisionError`.

| Relationship | Interface and invariant |
| --- | --- |
| `items.item_id` → `item_history`, `reviews`, `plan_lines.source_id` | Globally unique IDs. `list_items()` defaults to active equipment. `add_item`, `save_item` and `retire_item` preserve dated JSON snapshots keyed by item and revision. |
| `reviews` keyed by `review_id` | `review_panel` appends with `add_review`. Latest review date wins, then insertion order. Request decisions update status atomically with the review. |
| `subscription_terms` and `purchase_requests` → `item_history(item_id, revision)` | `save_subscription` and `save_request` version details. `get_subscription` and `get_request` accept an item revision. |
| `acquisition_links(request_id, position)` → unique `result_id` | Both IDs reference items. `acquire_request` checks approval and revision before issuing all records and links atomically. Use `acquired_items` and `source_request_id` to navigate. |
| `plan_revisions(plan_id, revision)` → `plan_lines(plan_id, revision, position)` | The existing SQLite `revision` column is the snapshot ID. `get_plan(plan_id, snapshot_id=None)` reads the latest or a specific snapshot. [PlanRevision](../../planning.py) exposes `snapshot_id` separately from `revision`, the cumulative count of returned caps for the year. Each expense has one source and at most one line per year per snapshot. |

[Backup & restore](../../README.md#backup-and-restore) uses `Storage.create_backup`, `preview_backup` and `restore_backup`. [backup.py](../../backup.py) tags snapshots via SQLite `application_id`. The local `user_version` invalidates old forms after a restore. Recheck both file hashes and preserve row IDs when replacing records.

### Rules to preserve

- `Storage.queue_records` reads one snapshot. [build_queue](../../dashboard.py) sorts by IT priority then deadline, undated last. Unreviewed items remain separate. Use the earlier of the review deadline and an outstanding notice deadline. Keep billing and replacement dates independent. Queue flags reflect live prices even when a saved plan has a different quote.
- [evaluate_lifecycle](../../lifecycle.py) keeps the [demo policy](../../README.md#lifecycle-dates), IT forecast override, warranty and support separate. Expiry never sets priority. [Equipment CSV](../../equipment_csv.py) previews add-only batches, rechecks IDs on confirmation and exports active inventory.
- [Equipment planning](../../README.md#plan-equipment-replacements) uses `Storage.equipment_for_planning` and `plan_replacement`. Keep R1/L1 or assign `EQ:<item_id>`. Refreshing a quote or review preserves the schedule. Applying the forecast year is separate. Verify selected device revisions and latest review IDs under the save lock.
- [Plan years](../../README.md#choose-a-year-or-start-a-plan) use `Storage.plan_years` and `create_plan`. One ID per year. IT can save drafts before submission. Finance skips draft revisions. Optional carry-forward reads the latest revision of the nearest prior year once, keeps future purchases and projects previously selected bills. Caps and edits stay local to each year.
- [Subscription](../../subscriptions.py) applies confirmed seat counts by bill date. Use scheduled charges for `SUB:<id>`, keeping potential annual savings separate.
- [PurchaseRequest](../../purchases.py) produces one `REQ:<id>` line per year. Count quantity × unit price once in the purchase year and one service fee per order per due period. Acquisition date replaces target date for new schedules. A linked `OrderSubscription` shares those bills. Never add its charges or issued asset prices again.
- Fresh `PLAN-2027` starts at returned revision 1. `submit_plan` appends a dated submission and clears the cap. `return_cap(displayed, cap_cents, reason=None)` compares the full snapshot under the write lock. Only a successful return advances the revision. A cap never authorizes acquisition. `revise_expense` previews IT choices. Funding L1 counts it once in 2027 and clears the reserve and linked 2028 purchase. Keep unrelated bills in their due years. `save_revision` appends a correction while pending and retains the cap after a return. `select_revision` finds the preceding return for comparison.
- [money.py](../../money.py) uses integer USD cents. `summarize_plan(lines, year, cap_cents=None)` includes Critical required within required, required within planned, and contingencies only in upper. Balance equals cap minus planned. Never sum gaps. Preserve known components, distinct unpriced sources and `incomplete_fields`. Zero is confirmed. A missing cap leaves comparisons unset.

### Remaining work and verification

- Review carried costs if the source plan changes after draft creation. Named-seat subscriptions currently allow one confirmed decision per item.
- Keep T1 cameras for live entry and T2 limited to R1 and L1. T7 still needs a human check of offline startup, layout, switching roles, downloaded files and restart using the same temporary database.
- P6 comparison, integration, final-build evidence, clean install, public link verification, memos and rehearsal remain open. Follow [CAPSTONE.md](CAPSTONE.md).

Verified on Python 3.14.7, Streamlit 1.68.0 and SQLite 3.50.4. The [guide](../setup.md) suggests Python 3.12. After setup, double-click **Launch AssetLogic.bat** for everyday use. For T7, run it from the PowerShell window that sets the temporary database path. Tests use temporary databases.

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
& '.\Launch AssetLogic.bat'
```

## Candidate log

Earlier two-computer plans and pending checks below are historical. The current [T7](REQUIREMENTS.md#p5-demonstration-history-and-tests--each-build-and-final-release) uses one computer. Preserve past results when recording the date, author, task, evidence, human review and next step.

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

### 2026-12-13 | Taylor's repository | main | Codex | P4 Finance CSV

Taylor requested a selected-revision export reconciled to both screens. Added `export_plan_csv(plan)` using the frozen schedule and `summarize_plan`. [T2 and T5 evidence](../evidence/T2-T5-calculations.md) confirms the original and revised files matched their screens, including separate checks for partial quotes and blank versus zero caps. Reopening revision 2 reproduced identical bytes after revision 3. Export left SQLite unchanged. All 70 tests passed. Human review and physical T7 remain pending. Next suggested task is equipment planning.

### 2026-12-13 | Taylor's repository | main | Codex | P5 demo history

Taylor requested weeks of fictional decisions, an isolated T2 plan and repeat startup checks. Added 11 reviews, dated equipment history, an unconfirmed license reduction, a missing switch quote and a dated $2,500 return. [P5 checks](../evidence/P5-demo-history.md) preserved the $935.25 edit across two new processes with identical database hashes. T1 still adds $920 once. All 73 tests passed. Existing databases keep their records. Human review and T7 remain open. Next suggested task is P4 equipment planning.

### 2026-12-13 | Taylor's repository | main | Codex | P4 equipment planning

Taylor requested register integration. Added opt-in replacements, quote and assessment updates, forecast year changes and retired replacement removal. [Seven checks](../../tests/test_equipment_plan.py) verified SW-001 changed the known required amount from $2,000 incomplete to $2,935.25 once. The pending export stayed identical. L1 retained its links, zero stayed priced, and stale edits failed. A 2028 laptop forecast left a $120 bill in 2027. All 80 tests passed. Physical T7 and human review remain pending. Next suggested task is plan year selection.

### 2026-12-13 | Taylor's repository | main | Codex | P4 annual plan years

Taylor requested navigation across past, current and future plans. Added year selection, IT drafts and optional carry-forward. [Seven year tests](../../tests/test_plan_years.py) covered duplicate creation, stale drafts, role visibility, isolated caps and exports. The 2028 example totaled $4,320 including the laptop, renewal and service once each. In 2029 only $3,120 in bills remained. Corrected the request editor to retain a purchase deferred past its original target year. All 87 tests passed. Human review and physical T7 remain pending.

### 2026-12-13 | Taylor's repository | Codex | One-computer rehearsal

Taylor corrected the classroom setup. Updated active guidance and separated the [working prompts](../prompts/DEVELOPMENT_PROMPTS.md) from the original files. No application changes. The localhost launch returned HTTP 200. One simulated Streamlit session submitted PLAN-2027 revision 2, returned $2,500, deferred L1 to 2028 and exported revisions 2 and 3. The original CSV stayed identical. The revised CSV reopened unchanged in a new AppTest session. Two stale-save tests passed. Manual offline T7 remains open.

### 2026-12-13 | Taylor's repository | Codex | Comparison plan

Taylor chose local Git worktrees for comparison. Updated the [comparison prompts](../prompts/DEVELOPMENT_PROMPTS.md#21-compare-both-worktrees) and handoff. Worktree setup and source verification are future steps. Full-dataset transfer remains optional.

### 2026-12-13 | Taylor's repository | Codex | Course scope

Taylor requested a course-only scope. Published the four-page reference PDF and archived the previous version. The earlier 18B proposal remains in the archived prompt draft. Verified all four archived sources against the originals. No application changes.

### 2026-12-13 | Taylor's repository | Codex | SQLite backup and restore

Taylor approved one-file transfer through native SQLite backup. Added the IT screen, validation, explicit replacement and automatic recovery files. [Six tests](../../tests/test_backup.py) covered both installations, all eight tables, repeated restores, recovery, failures and stale tabs. An independent process restored a WAL-backed source, saved an edit and another process reopened the edit and Finance reason. The source was unchanged. Full suite passed. Manual browser testing remains open.

### 2026-12-13 | Taylor's repository | Codex | Documentation cleanup

Consolidated the context index into [AGENTS.md](../../AGENTS.md) and renamed the [development prompt list](../prompts/DEVELOPMENT_PROMPTS.md). The root README remains the starting point for users.

### 2026-12-14 | Taylor's build | Prompt 18 verification

**Automated.** Tested `main` at `cd5ba87` plus local changes (38 source, test and input files, SHA-256 prefix `c009dd5f9d27`). Python 3.14.7, Streamlit 1.68.0, SQLite 3.50.4. The full suite passed **93/93 in 25.684s**. Each scenario used disposable storage. T1 and T2 ran in separate databases. AppTest exercised Streamlit controls. Headless Edge 159 exercised the running app on localhost.

| Case and inputs | Expected | Observed | Evidence |
| --- | --- | --- | --- |
| T1 · Two $400 cameras and one $120 annual service from July 1, 2027 | Add $920 once. Only acquisition creates assets. | $2,000 → $2,920. Cap and approval left inventory unchanged. Acquisition issued two cameras and one service. Repeat save rejected. One $120 bill each July in 2027 and 2028. | [Cap](../../tests/test_purchases.py#L135) and [acquisition](../../tests/test_purchases.py#L169) |
| T2 · 2027 router $2,000 and L1 $1,200 reserved for a 2028 laptop | At $2,500 leave $500 and a $700 upper gap. At $3,200 allow explicit funding. | Range $2,000–$3,200, balance $500, upper gap $700. Funding at $3,200 left $0 and one 2027 laptop with no reserve or 2028 duplicate. Original CSV unchanged. | [Revision and CSV](../../tests/test_app.py#L112) |
| T3 · Valid row plus 2025-02-29, then existing RTR-001 | Reject each entire batch and identify the field. | Row 3 flagged `purchase_date` then `item_id`. Edge blocked import. Database bytes stayed identical through restart (`0d58bfd0d677`). Corrected batch added two devices. Export kept blank and `0.00` distinct. | [CSV UI](../../tests/test_equipment_csv.py#L52) |
| T4 · 50 annual seats at $120, 18 active over 90 days, reduce to 25 | Save $3,000 annually from July 1, 2027 only. | $6,000 through June 30, $3,000 July 1 and after reopening. One 25-seat bill. Rejected 51 active. Monthly $10 case billed $4,500 for 2027. | [Renewal UI](../../tests/test_subscriptions.py#L129) |
| T5 · T2 with $1,800, zero and blank caps, then missing Critical quote | Required gaps $200 and $2,000. Blank stays pending. Count missing prices once. | Required gaps were $200 and $2,000. Blank left comparisons unset. Two partially priced lines for one source counted once and retained $120.34 known. See switch check below. | [Limits](../../tests/test_planning.py#L79) · [CSV](../../tests/test_app.py#L141) |
| T6 · As of 2027-02-28, leap-day purchase in 2024, defer to 2028-06-01 | Independent flags, original policy date and unchanged priority. | All 25 warranty/support combinations passed. Yesterday expired, today and day 60 due soon, day 61 current, blank unknown. UI retained Medium, age 3, policy 2027-02-28 and deferred forecast after reopening. | [Boundaries](../../tests/test_lifecycle.py#L17) · [Register](../../tests/test_equipment.py#L43) |
| Equipment → plan · Review SW-001 as Critical and include as Required, then enter $935.25 | Show one missing quote, update once and preserve prior revision. | AppTest entered the review and price in Equipment. Finance r2 showed $2,000 incomplete. After Update, r3 showed $2,935.25 required, −$435.25 balance and one switch line. Re-exported r2 bytes matched. | [Related regression](../../tests/test_equipment_plan.py#L51) · extra UI trace |
| Year switch · 2027 r2/r3 at $2,500 and 2028 r3/r4 at $1,500 | Preserve both histories, caps and selected CSVs. | Edge switched 2027 → 2028 → 2027 → 2028. All eight downloads matched saved revisions. Planned amounts stayed $2,000 and $1,200 respectively. Database rows unchanged. | [Year tests](../../tests/test_plan_years.py#L54) · download hashes below |
| SQLite · Transfer over a destination with a local-only item, edit, restart and restore the recovery copy | Replace, preserve source, persist edit and undo exactly. | Edge downloaded one file. Restore changed 6 items to 5. A $935.25 destination edit through Storage and Finance reason survived a server restart. Uploading the recovery file restored 6 items and all eight tables including row IDs after a second restart. Source unchanged. | [Transfer tests](../../tests/test_backup.py#L42) · independent process check |

**Edge evidence.** Seeded the year comparison through Storage. SHA-256 prefixes in returned/revised order matched on both visits. 2027 r2 `8948c8868541`, r3 `9b64138559ae`. 2028 r3 `8866f1386152`, r4 `5945ee5e72ae`.

**Defects and pending checks.** No confirmed application defect. One automated undo attempt returned to the queue before preview. Waiting for navigation and checking the confirmation box with a pointer produced a successful repeat. No manual checks were performed during this pass. Prompt 19 still needs an offline rehearsal on the presentation computer. Repeat verification on the final integrated build.

### 2026-12-14 | Taylor's build | T7 rehearsal

- **Automated preflight.** Dependency check passed. On a separate disposable database, Streamlit AppTest opened IT with one item per priority, 5 items and 11 reviews. PLAN-2027 r1 Returned showed R1 required, L1 reserved with one 2028 purchase, $2,000 planned and $3,200 upper.
- **Automated stale saves.** Four [submission tests](../../tests/test_app.py) passed in 3.897s covering a stale Finance return, an older form targeting a newer submission, a stale submit click and a stale IT revision.
- **Manual launch before the offline check.** Taylor reported a successful launch. After a red button click, the screenshot showed IT → Equipment with RTR-001 selected and Router revision 1. Taylor found no obvious way back. The IT view selector includes Priority queue, but there is no dedicated Back button.
- **Manual observation after the navigation update.** Taylor opened Finance and initially saw only Back to top and Download revision 1 CSV as obvious actions. Taylor then submitted the unchanged plan in IT and saw Finance become interactive. The plan ID, revision and cap are still unconfirmed.
- **Navigation feedback.** Taylor found the link icons beside headings redundant when clicked in place and saw a use for Back to top on long pages or small screens.
- **Offline browser observations.** Pending Taylor’s report.
- **Failures and gaps.** No preflight failures. Manual role switching, both CSV comparisons, restart and duplicate checks remain open.

### 2026-12-14 | Taylor's build | Python documentation

Added docstrings and inline comments across the app, demo fixtures and tests. They explain revision history, linked costs, stale forms, CSV validation and recovery. Updated 12 evidence links to the same test methods.

**Automated checks.** All 36 Python files matched the pre-edit syntax trees and tokens after excluding comments and docstrings. All 93 tests passed in 28.270s on disposable data. Local data and evidence files were unchanged. Manual T7 remains pending.

### 2026-12-14 | Taylor's build | Windows launcher

Added [Launch AssetLogic.bat](../../Launch%20AssetLogic.bat) and updated the README and [setup guide](../setup.md). The launcher checks the local environment and lets Streamlit open the browser on localhost. No application or dependency changes.

- **Automated.** Verified missing app, environment and Streamlit messages. The launcher started from another folder and from PowerShell. Captured the browser URL and read the IT queue over a local Streamlit connection. A saved router edit, 5 items, 11 reviews and 1 plan revision survived restart with both the default path in a disposable copy and an explicit temporary path. All 93 tests passed in 28.760s. Local data and evidence stayed unchanged.
- **Pending.** File Explorer double-click and the manual offline T7 rehearsal.

### 2026-12-14 | Taylor's build | Usability and navigation

- [Navigation](../../views/navigation.py) now keeps the IT view, queue filters and valid selection across visits. Register links open the selected record. Each role remembers its year. Finance sees pending caps and gets the new submission on handoff. Confirm final decisions, receipt, retirement and saved renewal terms. Save or discard a changed plan before navigating. Other forms still require explicit saves. No schema or dependency changes. Taylor deferred section 4 until after the course.
- **Automated.** All 100 tests passed in 33.855s using disposable data, including [navigation](../../tests/test_navigation.py) and [purchase links and confirmations](../../tests/test_purchases.py). Type checks passed for the application entry point, views and storage. Streamlit's local test API exercised the $2,500 return, L1 deferral and Finance CSV controls for revisions 3 and 2. Existing data and evidence files stayed unchanged.
- **Automated browser.** Edge restored the filtered queue after opening the laptop, focused the selected record, and returned to the top. At 1366 x 768 and 1024 x 768, the cap form and totals fit together. Leaving an unsaved deferral was blocked until discard. Editing LIC-210 from 25 to 24 seats hid confirmation until save and confirmed 24.
- **Manual.** The earlier navigation observation above predates this change. Taylor's offline T7 run, CSV comparisons and restart remain pending. Restart the launcher from the same PowerShell window with the same temporary path to pick up the new theme.

### 2026-12-14 | Taylor's build | Pending submission corrections

- **Workflow.** [Edit submission](../../README.md#correct-a-pending-submission) previews changes. Only **Resubmit to Finance** sends a new dated revision. Earlier unanswered snapshots display as **Superseded** and keep their original CSV. Finance overview shows pending years, current balances and earlier caps. No schema changes. Taylor deferred accounts and restricted audit logging until after the course.
- **Automated.** 105 tests passed in 31.939s on disposable databases. [UI](../../tests/test_app.py) and [storage](../../tests/test_storage.py) tests cover discard, duplicate submissions, stale saves in both roles and an intervening cap during the IT save. Type checks passed for app, views, planning and storage. Streamlit also verified a $2,000 router quote changed to $2,345 only on resubmission and an empty year required confirmation. Existing data and evidence files stayed unchanged.
- **Automated browser.** Edge hid heading icons and retained record focus, Back to top and Back to priority queue. The cap form fit with totals at 1024 × 768. Deferring L1 before a cap changed the upper total from $3,200 on r2 to $2,000 on r3. Finance downloaded identical r2 CSV bytes before and after resubmission. Only r3 offered a cap form. The local Streamlit API also returned $2,500 on r3 and saved a further revision under that cap.
- **Manual.** [Taylor’s T7 rehearsal](#2026-12-14--taylors-build--t7-rehearsal) remains separate. Confirm the pending 2027 revision and totals in Finance before returning the cap. Skip resubmission on that path to keep the original rehearsal numbering.

### 2026-12-14 | Taylor's build | Finance revisions

- **Correction.** Only Finance returns advance revision numbers. A new year has no revision until its first cap. Existing databases and backups retain their snapshot IDs and rows. [View history](../../README.md#plan-submission-and-finance-return) opens saved plans. A stale **Return cap** saves nothing, refreshes the screen and opens a comparison against the proposed cap. A successful return refreshes automatically.
- **Automated.** All 108 tests passed in 37.945s on disposable data. [Storage](../../tests/test_storage.py) and [UI tests](../../tests/test_app.py) cover changed reasons with unchanged totals, invalid and duplicate attempts, zero caps, independent years and restart. Type checks passed for the app, views, storage, planning, plan CSV and edited tests. The local Streamlit API exercised the return, deferral and history. Existing local data and evidence were unchanged.
- **Automated Edge.** Typing 33 in View history left Latest selected. A stale $2,500 offer showed the upper gap falling from $700 to $0 and required a fresh decision. On a separate fresh T7 run, submission stayed at revision 1. Returning $2,500 advanced it to 2. Both downloaded CSVs kept revision 2, with upper totals of $3,200 returned and $2,000 after deferral, each with one 2028 laptop. Restart preserved all rows and both views.
- **Manual.** Taylor’s offline T7 remains pending. Follow the updated [prompt 19](../prompts/DEVELOPMENT_PROMPTS.md#19-rehearse-on-one-computer) on the same temporary database.

## Integration decisions

At comparison time, record each worktree's folder, branch, commit and local changes. Include the partner's original repository revision if known. Record the chosen base, reasons and integration target here when selected. On resume, verify these against `git worktree list` and each folder's status. Keep candidate evidence separate from release results.

| Feature | Taylor's snapshot | Partner's snapshot | Decision and reason | Integration check |
|---|---|---|---|---|
| Example categories | Test or file reference | Test or file reference | Keep / adapt / repair / defer | Evidence for final build |

For each feature transfer, record the source snapshot, relevant behavior, affected tests, outcome and reviewer's observation. Keep both original snapshots available until submission.

## Verification log

The December 13 suite passed 93 tests in 25.291s, including six backup checks. See the [December 14 verification](#2026-12-14--taylors-build--prompt-18-verification) for the automated browser results and the [usability checks](#2026-12-14--taylors-build--usability-and-navigation) for the latest suite run.

| Check | Actual outcome | Evidence or issue | Fix and retest |
|---|---|---|---|
| P0 local round trip | Passed with automated sessions and a local server restart | [P0 evidence](../evidence/P0-round-trip.md) | Manual rehearsal tracked under T7 |
| P3 opening queue | Passed using all three persisted record types | [P3 evidence](../evidence/P3-priority-queue.md) | Human layout review pending |
| T1 camera request | Passed through acquisition, separate-process reopening, repeat saves and service billing | [T1 results](../evidence/T1-purchases.md) | Human review pending |
| T2 budget revision | Both saved exports matched simulated IT and Finance screens | [T2 results](../evidence/T2-T5-calculations.md) | Original reproduced after revision |
| T3 invalid import | Passed on Taylor's build. Both invalid batches left the database unchanged. | [T3 errors, hashes and export](../evidence/T3-equipment-csv.md) | Corrected template imported and round-tripped successfully. |
| T4 seat savings | Annual and monthly schedules, effective renewal, reruns and invalid counts passed | [T4 results](../evidence/T4-subscriptions.md) | Human review pending |
| T5 cap and quote | Both screens and CSV agreed on low, zero and absent caps and pending quotes | [T5 results](../evidence/T2-T5-calculations.md) | Known recurring amount preserved |
| T6 date boundaries | Passed in automated tests on Taylor's build | [Fixed date and deferral](../evidence/T6-lifecycle.md) | No failure observed |
| P5 demo startup | Saved quote survived two process restarts | [P5 results](../evidence/P5-demo-history.md) | No duplicates or foreign key violations |
| P4 equipment planning | Register, revisions and history passed with temporary databases and Streamlit AppTest | [Equipment plan checks](../../tests/test_equipment_plan.py) | Acquisition-year purchases stayed on their original order |
| P4 annual plans | 2028 cap and export remained separate from 2027 in simulated sessions | [Plan year tests](../../tests/test_plan_years.py) | Deferred kiosk retained its $450 cost when the draft editor opened |
| SQLite transfer | Automated restore, independent edit, restart and undo passed | [Backup tests](../../tests/test_backup.py) | Manual browser download and restore pending |
| T7 local handoff | Simulated role switch, revision, CSV comparison and stale saves passed | [Local checks](../evidence/P0-round-trip.md#one-computer-rehearsal) | Manual offline workflow and restart pending |
| P6 public link and fresh install | Pending | | |

Use a fresh copy of the verification table for the integrated release. Preserve earlier results under their candidate names.
