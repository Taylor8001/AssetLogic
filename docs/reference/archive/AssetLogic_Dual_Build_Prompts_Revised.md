# AssetLogic | Independent builds and integration

Taylor uses GPT in Codex. The other partner uses Claude Code. Both use steps 01-20 (including 18A and 18B) for their own full build. Each box is one prompt. Review the result before continuing. Use the same scenario inputs and professor requirements. Keep implementation choices independent.

## Revised scope — December 13, 2026

This edition supersedes the two-computer deployment assumptions in the December 12 scope PDF and earlier prompts. AssetLogic is a single-computer, offline Streamlit application with local SQLite persistence and an IT / Finance role selector. Once dependencies are installed, normal operation must not require internet access, a network host, a second computer or a user account. Use loopback-only access (localhost) for the classroom release. Network hosting, individual authenticated accounts, enforced permissions and simultaneous collaboration are future commercial features.

**If a candidate is already underway:** Run 18A immediately, before any further implementation. Resolve actual offline-operation conflicts one at a time using the reusable Repair prompt; do not restart or discard completed work. Run 18B once the required persistent workflows exist, then revised 19. Run or repeat 18 as needed if changes affect T1-T6. Continue at the next unfinished prompt. Do not rerun completed work just to follow the numbering. Both partners use this revised scope.

T7 now means local IT/Finance role switching, persistence, reporting reconciliation and offline portable CSV transfer. The two-computer test is retired, not a failed capstone test. Existing observed tests remain valid for the behavior they actually verified.

## Before starting

For a new shared repo, use VS Code Source Control to commit the setup once. Each partner pulls it and creates a different branch before implementing P0. If code exists already, keep the current branches or repos and preserve both histories. Reconcile any existing PROGRESS.md entries. Use one environment and SQLite file per build. The team controls Git operations.

### 01 · Check this independent checkout

```text
I am building one complete AssetLogic candidate. Taylor uses GPT and the other partner uses Claude Code. Both implement all of P0-P5 independently, including the UI, storage, calculations and testing. This supersedes any feature split.

Read AGENTS.md, CLAUDE.md, REQUIREMENTS.md, CAPSTONE.md and PROGRESS.md. Check the active branch, local edits, ignore rules, README, Python environment, Streamlit and sqlite3. Report what already works, any blockers and the first unfinished task. This is a read-only check. Leave Git operations to me.
```

### 02 · Establish the shared data contract

```text
Implement the P0 data contract in the smallest form that fits this repo. Use the exact RTR-001 and LAP-001 example in PROGRESS.md as a runnable fixture. Give this implementation a stable way to represent an item, review, expense and plan revision. Verify that L1 links the 2027 contingency to the 2028 purchase. Document the agreed field names and interfaces in PROGRESS.md.
```

### 03 · Make the data survive a restart

```text
Implement the P0 SQLite storage interface for the shared contract. Use one configurable local SQLite database, parameterized SQL and short transactions. Preserve existing data and load the starter fixture once for a fresh demo. Test against a temporary database that opening it twice preserves edits and creates no duplicate rows.
```

### 04 · Create a working IT submission

```text
Build the smallest Streamlit path for IT to open the P0 fixture and submit a dated snapshot of the 2027 plan. Include a visible demo role selector and a working Refresh action. Save only on deliberate submission. Verify that rerunning the page cannot duplicate the request and that later edits leave the submitted snapshot intact.
```

### 05 · Return a cap from Finance

```text
Complete the P0 round trip. Finance must open the saved submission, return a nonnegative cap with an optional reason, and let IT see it after refresh. Use the same local SQLite database. Test a $2,500 cap by switching roles on one computer and verify persistence after restart. If stale-edit protection exists, test it using local sessions or automated tests. Show the same plan ID and revision on both sides. Distinguish observed UI checks from automated checks. Do not require a second computer.
```

### 06 · Equipment register

```text
Implement the P1 equipment register using the shared storage contract. Support adding, viewing, editing and retiring a device with the required fields. Verify a saved edit survives reopening and a retired device leaves active inventory while its history remains available.
```

### 07 · Lifecycle calculations

```text
Implement P1 lifecycle dates and display them on the equipment record. Keep the policy recommendation, IT's planned date, warranty and support flags distinct. Use the agreed date defaults. Run T6 with a fixed date, including a leap-day purchase and a deferral. Confirm that an expired warranty alone leaves IT's priority unchanged.
```

### 08 · IT decision history

```text
Implement a reusable dated IT review for any of the three record types. Capture the reviewer, priority, technical reason, owner, next action and deadline. Show the latest assessment and prior decisions after reopening. Verify that a second review preserves the first and reuse the same review logic for all record types.
```

### 09 · Inventory CSV exchange

```text
Implement P1 equipment CSV import and export with a matching example template. Preview and validate the entire add-only batch before writing. Run T3 for an impossible date in a mixed batch and a duplicate ID. Prove the database is unchanged on failure and that valid exports distinguish blank prices from zero.
```

### 10 · Forecast calculations

```text
Implement the pure P4 summarize_plan calculation against the P0 fixture. Return required and critical subtotals, planned total, upper scenario, balance, distinct gaps and missing-price counts. Run T2 and T5. For the $2,500 cap, assert $500 remaining and a $700 upper gap. Treat blank, zero and unknown amounts distinctly.
```

### 11 · IT plan revisions

```text
Extend the P0 handoff into the P4 revision workflow using the tested calculation function. IT can classify, fund, defer or reserve an expense and compare the revision with the original. Show unresolved critical work. Verify that funding the laptop in 2027 removes its reserve and 2028 replacement exactly once, preserves unrelated recurring charges and leaves the original submission readable by Finance.
```

### 12 · License renewals

```text
Build the P2 subscription review using the shared contract. Support renewal, reduction and cancellation, with usage window, notice deadline, billing period and effective date. Run T4 for 50 seats at $120, 18 active and 25 proposed. Verify $3,000 potential savings, applied once at effective renewal. Check monthly billing and invalid seat counts.
```

### 13 · New purchasing requests

```text
Build the P2 purchase request workflow through approval, hold or decline. Support a new purchase without a replacement. Use T1 to show that two $400 cameras plus a single $120 annual service increase the selected year's plan by $920. Confirm that the request and a returned cap alone create no owned equipment.
```

### 14 · Record an acquisition

```text
Complete P2 acquisition for an approved request. Link the resulting asset or subscription IDs back to the request. Test reopening and repeating the save for T1. The result must include two owned cameras, one service charge per due period and no duplicated purchase cost. Use this build’s storage interface.
```

### 15 · IT dashboard

```text
Build P3 as the opening screen using the shared item contract. Show the five labeled priority counts, a bar chart and a searchable queue with the required filters. Select a priority to open matching records. Test sorting, no matches, clearing filters and an edit that changes the counts. Use persisted records from all three workflows.
```

### 16 · Finance export

```text
Implement the P4 CSV export for a selected plan revision using the exact calculation function used on screen. Include traceable line items, one-time and recurring amounts, missing quotes, cap and gaps. Compare a saved original export with a revised export. Verify both reconcile to the corresponding screen totals.
```

### 17 · Seed the demonstration

```text
Create the P5 fictional demo history using the finished data model. Include weeks of dated IT activity, all five priorities, the router, laptop deferral, license review, prior cap and an unpriced item. Isolate the T2 plan from unrelated costs and leave T1 cameras for live entry. Verify two startups preserve user edits and do not duplicate sample data.
```

### 18 · Verify the release candidate

```text
Run T1 through T6 against an isolated copy using the real application paths wherever available. For each check, record the inputs, expected result, actual result and evidence location in PROGRESS.md. Save concise test output suitable for the professor. Identify any untested UI behavior. Keep this pass focused on finding and documenting failures.
```

### 18A · Correct the persistent project scope

```text
The AssetLogic capstone deployment requirements have changed. This instruction supersedes all previous project-specific requirements concerning two computers, shared network hosting, remote browser access and simultaneous multi-user operation.

The capstone must operate entirely offline on a single computer after dependencies have been installed. Continue using Python, Streamlit and a persistent local SQLite database. IT and Finance must remain distinct application views accessible through the existing role selector. The classroom launch should bind to localhost rather than expose the app to the network.

Preserve the existing IT submission, Finance cap return, plan revision, decision history, lifecycle management and reporting workflows.

Another user must be able to export the working dataset as a CSV file, import it into a separate local AssetLogic installation and continue working without a network connection between installations.

Multi-computer access, centralized hosting, authentication, authorization and live synchronization are future commercial features, not capstone requirements.

Review and update the applicable persistent project context files, including AGENTS.md, CLAUDE.md, REQUIREMENTS.md, CAPSTONE.md and PROGRESS.md where present. Preserve the professor's actual requirements. If CAPSTONE.md contains verbatim professor instructions, leave those intact and distinguish our revised implementation scope from those instructions.

Redefine T7 around local role switching, persistence and offline CSV data transfer rather than network connectivity.

Identify any existing implementation or launch configuration that conflicts with this revised scope. Do not rewrite application code during this task. Preserve all completed functionality and recorded test evidence. Report any necessary code fixes separately so they can be handled one at a time.
```

### 18B · Implement portable CSV data transfer

```text
Implement an offline CSV data transfer feature that allows a user to export their complete AssetLogic working dataset and import it into another local installation of AssetLogic to continue working.

Keep this feature distinct from the existing equipment inventory CSV and Finance reporting CSV.

Preserve equipment, licenses, purchase requests, IT reviews, decision history, expense relationships, budget proposals, Finance responses, plan revisions and other persistent records required to resume the same workflow.

Preserve stable IDs, relationships, dates, statuses, priorities, integer-cent monetary values and the distinction between missing values and explicit zeros.

Use a documented, versioned CSV format compatible with the existing data model. Keep the implementation proportionate to the capstone. Do not introduce network services, synchronization systems or additional third-party dependencies. Support a fresh or empty destination database; do not require merging divergent datasets. Ensure demo seeding does not interfere with importing a complete dataset.

Validate the complete import before modifying the destination database, including format version, record types, identifiers, references and field values. Use a transaction to prevent partial imports. Do not silently overwrite existing records or create duplicate records. Reject a nonempty destination unless an explicitly supported replacement mode requires confirmation and preserves a recovery copy. Reject invalid or incompatible files without changing existing data.

Verify the feature by exporting a populated database and importing it into a separate temporary local database on the same computer. Confirm that the original records, relationships, decision history, Finance responses, plan revisions and calculated totals are preserved. Make a new edit in the imported dataset and verify that it survives restarting the application. Verify that invalid input and repeated imports cannot corrupt or duplicate records. Keep the primary demonstration database intact.

Document the format, import behavior, test results and limitations in PROGRESS.md. Preserve the existing application workflows. Compatibility between independently developed candidate formats is not required; the final integrated app must round-trip its own supported format.
```

### 19 · Single-computer rehearsal (revised T7)

```text
Guide me through the revised T7 acceptance test and single-computer AssetLogic demonstration, one observable step at a time. Wait for my observation before each subsequent manual step.

Derive the local launch command from this checkout. The application must run entirely offline after dependencies have been installed, using Streamlit on localhost and a persistent local SQLite database. Verify that the app does not need external services or assets during normal operation.

Demonstrate the following workflow:

1. Open the application in the IT role.
2. Submit the isolated 2027 budget proposal.
3. Switch to the Finance role on the same computer.
4. Review the original submission and return a $2,500 budget cap.
5. Switch back to IT and verify the returned cap.
6. Confirm the $500 remaining balance and $700 upper scenario funding gap.
7. Revise the plan and verify that the original submission remains accessible.
8. Export the selected Finance plan and verify that its figures match the application.
9. Export the complete working dataset using the portable CSV transfer feature.
10. Import that CSV into a separate temporary local database and verify that work can continue from the transferred state.
11. Restart the application and verify that saved changes, decisions and plan revisions persist without duplicate records or sample data.

Use isolated test data where appropriate. Preserve the primary demonstration database.

If stale-edit protection already exists, verify it using local browser sessions or automated tests. Do not require another physical computer.

Record actual observations, test evidence, failures and limitations in PROGRESS.md. Do not claim that unperformed checks passed. Multi-computer connectivity is outside the capstone scope.
```

### 20 · Document this candidate

```text
Prepare a concise handoff in PROGRESS.md for this candidate. Record the launch command, data location, main modules, observed T1-T7 outcomes, missing checks, known limitations and useful evidence. Identify features worth comparing and where a reviewer can inspect them. Keep application code unchanged.
```

## Compare the two finished candidates

Each partner saves a working commit with VS Code Source Control. Record the two commit IDs. Open the two saved copies as separate folders in one VS Code workspace or make both Git references available to the reviewer. Use distinct temporary databases, environments and ports for side-by-side tests. Label candidates X and Y if you want a blind review.

### 21 · Inspect the two candidates

```text
Compare the two AssetLogic candidates available in this workspace. First identify the two exact branch tips, commits or snapshot folders. If only one is available, tell me what is missing and pause. Preserve both originals. Use separate temporary copies and fresh databases for testing.

Produce a side-by-side assessment against REQUIREMENTS.md and CAPSTONE.md. Cover equipment, lifecycle and history, dashboard, licenses, purchasing, Finance revisions, reporting exports, portable CSV round-trip, offline operation, persistence, setup and maintainability. Cite specific files, tests and observed behavior. Separate actual results from code inspection and unverified claims. Flag anything requiring human testing. Do not edit, merge or choose a winner yet.
```

### 22 · Recommend a base and feature choices

```text
Use the comparison evidence to recommend one working base for the final app. Prioritize correct T1-T7 behavior, reliable startup, persistent data and a workflow both partners can explain. Then consider usability and how much adaptation remains before the deadline.

Give a feature-by-feature table with the better behavior, supporting evidence, proposed action (keep, adapt, repair or defer), dependencies, likely effort and regression check. If the two candidates are equivalent, keep the base implementation. Identify the highest-value change to make first. Return the plan in chat. Leave the source untouched.
```

## Integrate only the selected changes

Choose the base together. In VS Code, start a new integration branch from that exact saved revision. Keep both candidate branches. Verify which files or snapshots the agent can access. Use one editor at a time.

### 23 · Record the baseline

```text
On the integration branch, record both source revisions, our chosen base and the selected feature list in PROGRESS.md. Run the existing suite against a disposable database to establish the baseline and label prior test gaps. Keep both source snapshots and the application code unchanged.
```

### 24 · Repeat for one selected improvement

```text
Implement only the next team-selected improvement from the integration log. Identify its observable benefit and a regression check first. Adapt the behavior to the base architecture, preserving existing data, one schema, one entry point and one calculation path. Avoid copying the entire second app or its database. Verify the changed workflow and affected tests. Record the source, result and remaining risks. Stop after this improvement.
```

### 25 · Check the final app

```text
Audit the integrated application against the selection log and P0-P5. Trace an equipment change, license decision and purchase request through the queue, Finance and export. Verify offline operation and portable CSV data transfer against revised T7. Identify regressions, duplicate calculations, missing work or stale instructions. Report evidence and rank unresolved defects. Keep this review read-only.
```

## Final release and coursework

Repair one issue at a time. Repeat prompts 18 and 19 on the integrated build and label the evidence with its revision. Keep draft memos and personal notes outside the public repo. Each person runs 31 separately.

### 26 · Finalize the README

```text
Update README.md from the finished application. Preserve the Windows setup instructions where accurate.

Document the actual installation prerequisites, virtual environment setup, dependency installation, local launch command, database path, fictional demonstration data, IT and Finance role switching, primary workflows, CSV reporting, portable CSV data transfer, tests and known limitations.

Explain how another person can install AssetLogic, import an exported working dataset into an empty or otherwise explicitly supported destination and continue working independently.

Clarify that the application operates offline after initial setup and does not require a second computer, external server, internet connection or user account. Document the localhost-only launch configuration.

Identify network hosting, simultaneous collaboration, authentication and centralized data management as potential future commercial features rather than implemented functionality.

Use VS Code's Source Control UI for routine Git steps. Describe only implemented and verified features.
```

### 27 · Test the professor's download

```text
Verify the downloadable project from a clean temporary copy of the intended release files with a fresh virtual environment and no existing database. Follow README.md exactly. After installing dependencies, check offline localhost launch, sample data, one saved change, restart and the documented CSV transfer into a fresh local database. Report the tested revision, missing files, undocumented steps and actual evidence. Keep the working checkout and demo data intact.
```

### 28 · Prepare submission evidence

```text
Compile the Evidence of Testing section for Canvas from actual T1, T2 and T3 results. For each, give inputs, expected and observed outcomes, evidence references and any fix and retest. Flag missing screenshots or results. Return the section in chat and keep unsupported claims out.
```

### 29 · Strategic impact memo

```text
Draft the 500–800 word strategic impact memo in chat using CAPSTONE.md, the finished implementation, actual test evidence and the assigned article I provide. Include design and ambition within the same word count. Tie one specific article idea to an observed IT workflow. If the article or essential evidence is missing, ask me for it before drafting. Give the word count.
```

### 30 · AI use memo

```text
Draft the short AI use memo in chat using the actual prompts, progress logs, changes and test evidence. Distinguish agent work from what each partner personally checked or changed. Include a real difficulty and how we handled it. Ask for missing human details rather than inferring them from commits.
```

### 31 · Individual contribution note

```text
Help me write my own short contribution note for Canvas. Ask which partner I am and what each of us actually contributed. Use the logs to cross-check my account. Return a first-person draft in chat for my review. Treat the proposed branch split only as a plan.
```

### 32 · Live presentation

```text
Prepare a 6½-minute two-person demonstration script based on the finished AssetLogic application.

Both presenters will use one computer. Use the actual screen labels, sample records, workflows and verified calculation results.

Include the business problem, intended users, motivation, a live IT decision, switching to the Finance role, returning a budget cap, switching back to IT, revising the plan, CSV reporting, offline data transfer, evidence of a problem case and a lesson from using coding agents.

Assign meaningful speaking and demonstration responsibilities to both partners.

Prioritize demonstrating practical business value over technical complexity. Include a short fallback using previously captured test evidence if a live demonstration fails.

Do not require network connectivity or a second computer. Briefly identify centralized hosting, authenticated user roles and simultaneous collaboration as potential future commercial enhancements.
```

### 33 · Final submission audit

```text
Audit the final release and the submission materials I provide against CAPSTONE.md. Return a short checklist of verified, missing and unverified items with evidence. Check the public download link signed out if possible. Include both contribution notes, the non-submitting partner's Canvas comment and the presentation. Leave publication and submission to us.
```

## Reusable prompts

### Resume · Start a fresh conversation

```text
Read the current instructions, revised offline scope and progress log. Inspect my branch and changes. Identify whether this is an independent full build, a comparison or an integration checkout. Report the last verified result and next unfinished task. Wait for my next prompt before editing.
```

### Repair · Fix one failure

```text
Reproduce the specific failure from the preceding result using the same inputs. Identify its cause and make the smallest correction that preserves the documented behavior. Rerun the failing check and relevant regression tests. Record the before-and-after evidence in PROGRESS.md. Keep unrelated changes out.
```
