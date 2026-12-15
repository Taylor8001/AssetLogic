# AssetLogic | Taylor's development handoff

**December 15, 2026 · Independent candidate · Due December 15 at 9:30 a.m. Central**

**P0–P5 implemented.** **137 tests passed** on disposable data, including T1–T6. Taylor verified the handoff, downloads and offline restart in stages. A complete offline run is still open.

**Tested worktrees on December 15.** Taylor’s `AssetLogic` worktree was on `Mine` at `701b937` with the [three planning fixes](#2026-12-15--taylors-build--three-planning-fixes) applied locally. The partner’s `AssetLogic.worktrees/origin-Partners` was on `Partners` at `a774b22`. Only Taylor’s working copy was tested in this run.

Taylor confirmed that the team selected `Mine` for submission and presentation. Taylor used ChatGPT and Codex only. Mitchell used Claude and Claude Code. Taylor handled integration and manages Git. Follow [AGENTS.md](../../AGENTS.md) and [REQUIREMENTS.md](REQUIREMENTS.md). Check both worktrees before further comparison and preserve local edits.

### Run and verify on Windows

After [setup](../setup.md), run either command in PowerShell from the project root. Tested with Python 3.14.7, Streamlit 1.68.0 and SQLite 3.50.4.

```powershell
# Launch the app
& '.\Launch AssetLogic.bat'

# Run the automated suite in a separate terminal
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

- **Everyday use.** The launcher uses `.venv` and opens localhost, usually port 8501. SQLite defaults to `data/assetlogic.sqlite3`. [Demo data](../../sample_data/demo.py) loads once on fresh initialization with five items, 11 reviews and a prior 2027 cap. Never reseed an existing file.
- **Rehearsal.** Taylor used `ASSETLOGIC_DB_PATH` pointing to `%TEMP%\assetlogic-t7-44cfef70.sqlite3` and `STREAMLIT_SERVER_PORT=8507`. This was a temporary file. For a [fresh run](../setup.md#rehearse-on-one-computer), set a unique path once. Verify the printed path. After Ctrl+C, repeat only the launch command in the same terminal. Use **Demo role** in one browser on one computer. The selector provides no authentication.

### Results and evidence

[Prompt 18](#2026-12-14--taylors-build--prompt-18-verification) records inputs, expected results and actual outcomes for the automated cases. Keep T1 cameras for live entry in separate data. T2 uses only RTR-001/R1 and LAP-001/L1.

| Check | Observed outcome |
| --- | --- |
| [T1 · Purchases](../evidence/T1-purchases.md) | Two $400 cameras and one $120 annual service added $920. Only acquisition issued the cameras. Repeating the save added nothing. |
| [T2 · Planning](../evidence/T2-T5-calculations.md) | At a $2,500 cap, $2,000 planned left $500. The $3,200 upper total exceeded the cap by $700. Funding L1 at $3,200 removed the reserve and 2028 purchase exactly once. |
| [T3 · Equipment CSV](../evidence/T3-equipment-csv.md) | An impossible date and duplicate ID each blocked the entire batch without writes. Corrected rows imported. Export distinguished blank from zero. |
| [T4 · Licensing](../evidence/T4-subscriptions.md) | 18 of 50 seats active. Reducing to 25 at $120 saved $3,000 annually from effective renewal. Monthly billing and invalid counts passed. |
| [T5 · Limits](../evidence/T2-T5-calculations.md) | Caps of $1,800 and $0 gave required gaps of $200 and $2,000. Blank stayed pending. Missing prices counted once per source and known costs stayed visible as incomplete. |
| [T6 · Lifecycle](../evidence/T6-lifecycle.md) | A leap-day purchase gave a 2027-02-28 policy date. Deferring to 2028-06-01 preserved it. Independent warranty and support flags left IT priority unchanged. |
| [T7 · One computer](#2026-12-14--taylors-build--t7-rehearsal) | Taylor returned $2,500 and deferred L1. Both downloaded CSVs matched their screens. Latest kept one 2028 laptop, $500 remaining and zero gaps. Offline restart recovered five unique queue records and three Finance history choices. [Stale saves](../../tests/test_app.py) failed safely in automation. |

Automated checks also covered [queue navigation](../evidence/P3-priority-queue.md), [startup](../evidence/P5-demo-history.md), [equipment quotes](../../tests/test_equipment_plan.py), [independent plan years and exports](../../tests/test_plan_years.py) and [SQLite transfer, restart and undo](../../tests/test_backup.py). Earlier evidence predates the [revision numbering change](#2026-12-14--taylors-build--finance-revisions).

### Code and data rules

- [app.py](../../app.py) routes IT and Finance. [Navigation](../../views/navigation.py) guards unsaved plan changes. [Annual plan](../../views/annual_plan.py) handles year selection, history, previews and comparisons. Keep controls in session state and reload saved data on Refresh.
- [Storage](../../storage.py) owns SQLite. Use parameterized SQL, short transactions and explicit saves. Reject stale edits with `StaleRevisionError`. Stable item IDs link `items`, `item_history`, dated [reviews](../../views/reviews.py) and expense sources. Latest review date wins, then insertion order. Subscription terms and requests follow item revisions. `acquisition_links` connects each issued record to its approved request.
- [Planning](../../planning.py) defines `Item`, `Review`, `Expense` and `PlanRevision`. **Only a successful Finance return increments the revision for that year.** The SQLite `revision` joining `plan_revisions` to `plan_lines` is the internal `snapshot_id`. For PLAN-2027, returned snapshot 2 and revised snapshot 3 both display revision 2. Preserve prior submissions. IT corrections append snapshots. Finance checks the displayed submission under the write lock.
- Both views and [plan CSV](../../plan_csv.py) use `summarize_plan` with integer cents. Critical required is part of required, which is part of planned. Add contingencies only to the upper total. Keep gaps separate. [Lifecycle](../../lifecycle.py) separates policy, IT dates and coverage. [Queue](../../dashboard.py) orders by IT priority then deadline. [Equipment CSV](../../equipment_csv.py) is add-only.
- [Subscriptions](../../subscriptions.py) use confirmed agreements in effective-date order. A pending renewal leaves the previous terms in force. [Purchases](../../purchases.py) charge once per order plus one service fee per due period. Issued equipment and linked services must never duplicate those costs. A cap does not authorize acquisition.
- `plan_revisions.carry_baseline` stores the source plan and last accepted schedules. IT reviews additions, changes and removals by expense. Saving rechecks the source and live charges and appends a snapshot. Keep linked reserves and purchases together.

### Outstanding checks and limitations

- **Human checks.** Rehearse the entire handoff through both downloads while disconnected, including a nonblank reason. Taylor left it blank in T7. Recheck the corrected year label and chart tooltip. Test File Explorer launch, layout on the presentation screen and restore with a disposable recovery copy. Human walkthroughs of T1–T6 remain separate from automation.
- **Limits.** Carry-forward updates require IT selection and save. For older databases, a populated opening draft uses the nearest earlier year as its inferred source. Empty legacy drafts stay independent because their original selection is unknown. [Backup and restore](../../backup.py) replaces the destination and creates a recovery copy in the adjacent `backups/` folder. Backups are unencrypted. There is no automatic merge or synchronization.
- **Worktrees.** Both candidates are available. Recheck both paths, branches, commits and edits before any further comparison. Keep environments, databases, ports and exports separate. Confirm the team's integration target before starting P6.
- **Worth comparing.** Prioritize reliable offline startup and data integrity. Compare queue navigation and review history, replacement forecasts, seat savings, acquisition links, revision clarity, stale-save handling, CSV reconciliation and recovery. Weigh usability, integration risk and how easily the team can explain the code.
- **P6 and submission.** After integration, repeat T1–T7 on the final build, verify a clean install and signed-out public download, then prepare final evidence, memos, individual contribution notes and the presentation. See [CAPSTONE.md](CAPSTONE.md).

### December 15, 2026 | Public download verified

Taylor merged Mine into main and made the repository public. Signed-out checks returned HTTP 200 for the homepage, Mine and the main ZIP. GitHub confirmed main as default. All 84 archived files matched commit `e1badfa` byte for byte. The local Canvas PDF now links to the homepage. Pages 2–7 rendered identically. This edit followed the download check.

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
- **Manual Finance screenshot after the numbering change.** Taylor opened Finance from IT. Latest showed PLAN-2027 · Revision 1 · Submitted, awaiting a cap. RTR-001 was $2,000 required and planned. LAP-001 added a $1,200 contingency for $3,200 upper, with one $1,200 purchase in 2028. The cap form was visible.
- **Manual Finance return.** Taylor’s screenshot showed PLAN-2027 revision 2 Returned, a $2,500 cap, $2,000 planned, $3,200 with contingencies, $500 remaining and a $700 upper gap. The overview listed revision 1 as the previous cap. No Finance reason was visible.
- **Offline browser observations.** Pending Taylor’s report.
- **Manual Finance refresh.** Taylor’s screenshot after Refresh showed “2027” in Plan year, no requests awaiting a cap and PLAN-2027 revision 2 Returned. The $2,500 cap, $500 balance and $700 upper gap remained. No Finance reason was visible.
- **Manual reason check.** Taylor confirmed leaving the optional Finance reason blank. Its absence was expected. A nonblank reason remains unverified in this manual run.
- **Manual IT handoff.** Taylor’s IT screenshot matched Finance on PLAN-2027 revision 2 Returned, $2,500 cap, $2,000 planned, $3,200 with contingencies, $500 balance and $700 upper gap. Required and planned gaps were zero. L1 showed a $1,200 contingency in 2027 and one $1,200 planned purchase in 2028.
- **Manual IT preview.** Taylor selected Defer for LAP-001 · L1 with purchase year 2028. RTR-001 stayed on Keep schedule and all three optional items remained unchecked. The unsaved preview showed $2,000 required, planned and with contingencies, $500 remaining and all gaps at zero.
- **Manual saved IT update.** The comparison against Original · Revision 2 showed only the $1,200 L1 contingency removed from 2027. Planned costs remained $2,000 and the balance $500. With contingencies fell from $3,200 to $2,000 and the upper gap from $700 to $0. The current plan header and 2028 expense rows were outside the screenshot.
- **Manual saved schedule.** Taylor’s screenshot showed only RTR-001 · R1 in 2027 ($2,000 required) and exactly one LAP-001 · L1 in 2028 ($1,200 planned). Both recurring amounts were $0. The 2027 laptop contingency appeared only in the original comparison.
- **Manual comparison after switching views.** Taylor’s screenshot showed the same IT update against original revision 2. The upper total fell from $3,200 to $2,000, the upper gap fell from $700 to $0 and the balance remained $500. The schedule showed only R1 in 2027 and one L1 in 2028. The role, history selector and Finance overview were outside the screenshot.
- **Manual Finance overview after deferral.** Taylor’s screenshot showed 2027 · Latest, PLAN-2027 revision 2 Revised, no pending requests and the retained $2,500 cap. Planned and upper totals were $2,000, with $500 remaining and all gaps at zero. The overview listed the IT update and Finance return under revision 2.
- **Manual download, automated CSV check.** Taylor supplied `PLAN-2027-r2-revised-s3.csv` from Latest. Revision 2, snapshot 3 matched Finance. Independent decimal calculations verified all nine summary values using the $2,500 cap, $2,000 router in 2027 and one $1,200 laptop in 2028. Upper total $2,000, balance $500, no gaps, missing quotes or recurring charges.
- **Manual returned history.** Taylor opened PLAN-2027 revision 2 Returned as read-only in both IT and Finance. The $2,500 cap, $2,000 planned, $3,200 upper total, $500 balance and $700 upper gap matched the original. L1 retained its $1,200 contingency in 2027 and a single $1,200 planned purchase in 2028. Taylor confirmed the first view was IT. The Finance screenshot showed Download plan CSV beside Revision 2 · Returned.
- **Manual download, automated comparison.** Taylor supplied `PLAN-2027-r2-returned-s2.csv`. Python CSV and Decimal checks passed for both revision 2 exports against their screens. Only the returned snapshot included the $1,200 L1 contingency in 2027 ($3,200 upper total, $700 upper gap). The 2027 router and single 2028 laptop rows matched across snapshots. Both retained the $2,500 cap and $500 balance.
- **Manual before restart.** Taylor’s unfiltered IT queue showed 5 of 5 records and 0 unreviewed. Critical RTR-001, Severe SW-001, High LIC-210, Medium LAP-001 and Low TAB-008 each appeared once. The Medium chart tooltip also exposed an internal `_Priority_sort_index` field.
- **Manual restart evidence.** After stopping Streamlit, PowerShell still showed `assetlogic-t7-44cfef70.sqlite3`. Taylor’s 10:36 screenshots on 127.0.0.1:8507 showed the Windows offline icon, the same five IT queue IDs once each and 0 unreviewed. Finance showed three 2027 history choices and PLAN-2027 revision 2 Revised with a $2,500 cap, $2,000 planned and upper, $500 left and zero gaps. The comparison retained the original $3,200 upper and $700 gap. Only the 2027 L1 reserve was removed. One $2,000 router in 2027 and one $1,200 laptop in 2028 remained.
- **Manual offline launch confirmed.** Taylor confirmed Ethernet was unplugged and Wi-Fi was off when relaunching AssetLogic with the batch file.
- **Manual Finance history after restart.** The 10:39 screenshot showed a connected network icon and read-only PLAN-2027 revision 2 Returned. The original $1,200 L1 reserve remained alongside the $2,000 router. The $2,500 cap, $3,200 upper total, $500 balance and $700 upper gap matched the pre-restart view.
- **Manual IT after restart.** At 10:43, IT → 2027 → Latest showed PLAN-2027 revision 2 Revised with the same IT and Finance timestamps. The $2,500 cap, $2,000 required, planned and upper totals, $500 balance and zero gaps matched Finance. The comparison retained the original $3,200 upper total.
- **Failures and gaps.** Immediately after the return, Plan year still displayed “2027 · Awaiting cap” while Finance overview showed no pending requests. Manual Refresh cleared the stale label. The restart and recovery checks passed. The screenshots establish offline operation during restart and initial recovery only. The full handoff and CSV downloads while disconnected remain unverified. Taylor left the optional reason blank, so this run did not verify a nonblank reason.

#### T7 offline restart checklist

1. Keep this file open locally. Confirm the original launch terminal shows the temporary database ending in `assetlogic-t7-44cfef70.sqlite3` and port 8507. If either differs, pause. When ready, disconnect from the internet yourself.
2. Close only the AssetLogic tab. Press Ctrl+C in the launch terminal and confirm if asked. Keep that PowerShell window open.
3. In that window, run `$env:ASSETLOGIC_DB_PATH`. If blank or different, stop. Otherwise run only `& '.\Launch AssetLogic.bat'`. Check the same path and http://127.0.0.1:8507. Do not generate a new filename.
4. In IT, compare the queue with the five IDs above. Open Annual plan → 2027 → Latest and refresh. Expect revision 2 Revised, $2,500 cap, $2,000 planned and with contingencies, $500 left, no gaps. Check one 2027 router and one $1,200 laptop in 2028.
5. Switch to Finance and refresh. Check the same Latest figures and three history entries in the overview. Select Revision 2 · Returned and verify the original $1,200 laptop reserve, $3,200 upper total and $700 upper gap. No new submission is needed.
6. Save screenshots or note differences. Reconnect and report what worked, what failed and anything skipped.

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

### 2026-12-14 | Taylor's build | T7 display fixes

- **Automated browser.** Headless Edge reproduced the stale Plan year label on IT submission and Finance return. After the fix, 2027 showed “Awaiting cap” immediately on submission and dropped it on the $2,500 return without Refresh. Hovering over Critical showed only Priority and Records. The internal sort index was gone.
- **Regression checks.** [Year selector](../../tests/test_plan_years.py) and [chart](../../tests/test_dashboard.py) checks failed before the fixes and passed afterward. All 109 tests passed in 33.625s on disposable data. Type checks passed for all four edited Python files. The local Streamlit API confirmed the 2028 request stayed pending during the 2027 return, year switching worked and IT saw the nonblank Finance reason.
- **Manual status.** Taylor’s rehearsal above predates these fixes. No additional manual or disconnected run was claimed.

### 2026-12-14 | Taylor's build | Equipment overview and lifespans

- Taylor selected these improvements for `AssetLogic` (`Mine` at `33c86b1`). Codex implemented them locally. The comparison worktree `AssetLogic.worktrees/origin-Partners` (`Partners` at `a774b22`) stayed untouched. No partner code was copied.
- [Inventory](../../inventory.py) groups all active equipment below the existing queue and chart. Five clickable cards open matching devices independently of queue filters. The active and retired registers sort by ID, name, age, purchase price or replacement date. No new notifications, future price projections or departmental spending reports.
- Optional `items.lifespan_years` accepts 1–100 whole years. Blank uses the category default. IT’s planned date takes precedence. Existing databases upgrade in place. Earlier equipment CSVs and backups remain readable.
- **Automated checks.** All 121 tests passed, including [navigation and sorting](../../tests/test_inventory.py), [form and history](../../tests/test_lifespan_form.py), [migration, CSV, restore and undo](../../tests/test_lifespan_storage.py) and [plan snapshots](../../tests/test_equipment_plan.py). Headless Edge on localhost showed all five cards at two window sizes. Missing quotes opened SW-001 and Back restored the group. A desktop bought on 2024-02-29 gave 2030-02-28 at six years and 2029-02-28 after clearing the field.
- **Human review pending.** Check the new section and register on the presentation screen during the offline rehearsal.

### 2026-12-15 | Taylor's build | Renewals and carry-forward

- Codex updated the handoff with verified worktree paths, branches, base commits and local changes. Added **Start next renewal**, **Restart subscription** and **Previous agreements** to named-seat subscriptions. Linked annual plans now show a selective comparison with their source year and flag conflicting local edits. [README](../../README.md) covers both workflows.
- **Automated checks.** 129 tests passed in 47.409 seconds on temporary databases. [Subscription tests](../../tests/test_subscriptions.py) kept the $3,000 annual bill until the confirmed $2,500 renewal took effect and checked monthly cancellation and restart. [Plan tests](../../tests/test_plan_years.py) removed L1 from 2028 after funding it in 2027, preserved the 2028 cap and original CSV, and covered partial updates, conflicting edits, stale saves, live bills, duplicate prevention and legacy data. [Backup checks](../../tests/test_backup.py) rejected a malformed carry-forward schedule.
- **Human review pending.** Exercise both new workflows during the next offline rehearsal. No new manual results were recorded.

### 2026-12-15 | Taylor's build | Visual polish

- Codex refined the [light and dark themes](../../.streamlit/config.toml), navigation, queue, forms and backup panels. Plans, subscriptions and purchases share [amount cards](../../views/summary.py). Workflows, calculations, storage and dependencies stayed unchanged.
- **Automated checks.** All 129 tests passed in 48.910 seconds on disposable data. UI type checks passed. The local Streamlit API opened all six IT views and Finance. IT saw the $2,500 return, reason, $500 balance and $700 upper gap after Refresh. Headless Edge checks covered both themes, the Finance form and a missing-quote preview. Some queue IDs and dates wrap at laptop widths.
- **Human review pending.** Check the final layout on the presentation screen during the full offline rehearsal.

### 2026-12-15 | Taylor's build | Three planning fixes

- **Partial subscription quotes.** Codex added `plan_lines.partial_recurring` with a default of zero for older databases and backups. Prior snapshots retain their saved figures. [Billing tests](../../tests/test_subscriptions.py) cover mixed, free and unpriced periods, carry-forward and restore. Nine priced months contributed $3,750. With the router, IT, Finance and the downloaded CSV showed $5,750 planned and $6,950 upper, both incomplete. The $2,500 cap left a $4,450 upper gap. A localhost restart retained those figures.
- **Deferred purchases.** [Request tests](../../tests/test_purchases.py) cover updating prices and IT reviews while keeping the schedule. The Finance CSV showed one $200 service in 2027 and one $1,400 purchase in 2028. Funding the cameras in 2027 instead produced $3,600 planned including the router. The earlier snapshot stayed readable.
- **Stale previews.** [Storage](../../storage.py) checks selected item revisions and latest review IDs under the write lock. A changed subscription, request price or review alone each blocked the old save. [Legacy database and backup tests](../../tests/test_plan_years.py) passed.
- **Automated evidence.** All 137 tests passed in 47.486 seconds on disposable databases. Type checks passed for the application modules touched. The local Streamlit API exercised both roles, stale saves, CSV downloads and restart. Human offline verification remains pending.

### 2026-12-15 | Taylor's build | Windows setup and T1–T3 retest

Codex updated the [README](../../README.md) and [Windows guide](../setup.md). Automated checks used `Mine` at `701b937` plus the local planning fixes. A disposable copy of the source, sample files and tests installed from `requirements.txt` in a new Python 3.14.7 environment. `pip check` passed, the manual launch command returned HTTP 200 at `/_stcore/health`, and all 137 tests passed in 48.374s. Signed-out download, final team build identification and a complete human offline run remain open.

Focused output from the working copy with separate temporary databases

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v -k test_t1_ -k test_t2_ -k test_t3_ -k test_finance_round_trip_and_stale_return
```

```text
Ran 9 tests in 7.690s

OK
```

- [T1](../../tests/test_purchases.py) added $920 to $2,000. The cap and approval left four devices. Acquisition produced six devices and one new service. A second save was rejected.
- [T2](../../tests/test_app.py) showed $500 remaining and a $700 upper gap at $2,500. With $3,200 and explicit L1 funding, planned and upper were $3,200. The original CSV stayed identical and L1 appeared only in 2027.
- [T3](../../tests/test_equipment_csv.py) rejected row 3 for `purchase_date` and separately for `item_id`. A separate process reopened the unchanged two-device fixture after each rejection. The corrected template added two devices.

### 2026-12-15 | Canvas documents

Taylor confirmed the roles and final build. Codex prepared [submission PDFs](../../submission%20docs/) and corrected only the sentence about Taylor's AI tools in Mitchell's PDF. Nine focused T1–T3 and Finance tests passed in 7.611s. Signed-out checks of the Mine page and ZIP returned 404. Publication and public access verification remain open.

## Integration decisions

Taylor chose the Streamlit build on `Mine` for its IT and Finance workflow. Taylor reviewed the comparison with Mitchell's Flask build on `Partners` and directed Codex to implement selected ideas locally. See the December 14 equipment overview and lifespans entry for the source snapshots, selections and tests. No partner code was copied.

At comparison time, record each worktree's folder, branch, commit and local changes. Include the partner's original repository revision if known. Record the chosen base, reasons and integration target here when selected. On resume, verify these against `git worktree list` and each folder's status. Keep candidate evidence separate from release results.

| Feature | Taylor's snapshot | Partner's snapshot | Decision and reason | Integration check |
|---|---|---|---|---|
| Example categories | Test or file reference | Test or file reference | Keep / adapt / repair / defer | Evidence for final build |

For each feature transfer, record the source snapshot, relevant behavior, affected tests, outcome and reviewer's observation. Keep both original snapshots available until submission.

## Verification log

The December 13 suite passed 93 tests in 25.291s, including six backup checks. See the [December 14 verification](#2026-12-14--taylors-build--prompt-18-verification) for the earlier browser results and the [equipment overview checks](#2026-12-14--taylors-build--equipment-overview-and-lifespans) for the latest suite run.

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
| T7 local handoff | Role switch, revision, CSV comparison, stale saves and offline restart passed | [Rehearsal evidence](#2026-12-14--taylors-build--t7-rehearsal) | Full handoff and export while disconnected remain unverified |
| P6 public link and fresh install | Pending | | |

Use a fresh copy of the verification table for the integrated release. Preserve earlier results under their candidate names.
