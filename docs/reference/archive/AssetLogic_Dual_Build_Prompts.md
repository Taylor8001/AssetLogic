# AssetLogic | Independent builds and integration

Taylor uses GPT in Codex. The other partner uses Claude Code. Both use steps 01-20 for their own full build. Each box is one prompt. Review the result before continuing. Use the same scenario inputs and professor requirements. Keep implementation choices independent.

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
Implement the P0 SQLite storage interface for the shared contract. Use one configurable host database, parameterized SQL and short transactions. Preserve existing data and load the starter fixture once for a fresh demo. Test against a temporary database that opening it twice preserves edits and creates no duplicate rows.
```

### 04 · Create a working IT submission

```text
Build the smallest Streamlit path for IT to open the P0 fixture and submit a dated snapshot of the 2027 plan. Include a visible demo role selector and a working Refresh action. Save only on deliberate submission. Verify that rerunning the page cannot duplicate the request and that later edits leave the submitted snapshot intact.
```

### 05 · Return a cap from Finance

```text
Complete the P0 round trip. Finance must open the saved submission, return a nonnegative cap with an optional reason, and let IT see it after refresh. Use the shared database. Test a $2,500 cap from a second session, a restart and a stale save. Show the same plan ID and revision on both sides. Report simulated and physical checks separately.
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

### 19 · Two-computer rehearsal

```text
Guide us through T7 on our actual host and second computer, one observable step at a time. Derive the launch command from this checkout. Start with the host and wait for our observation before each subsequent step. Cover submission, cap return, refresh, revision, export, restart and stale edits. Record only observed results and distinguish any single-machine fallback.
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

Produce a side-by-side assessment against REQUIREMENTS.md and CAPSTONE.md. Cover equipment, lifecycle and history, dashboard, licenses, purchasing, Finance revisions, exports, persistence, setup and maintainability. Cite specific files, tests and observed behavior. Separate actual results from code inspection and unverified claims. Flag anything requiring human testing. Do not edit, merge or choose a winner yet.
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
Audit the integrated application against the selection log and P0-P5. Trace an equipment change, license decision and purchase request through the queue, Finance and export. Identify regressions, duplicate calculations, missing work or stale instructions. Report evidence and rank unresolved defects. Keep this review read-only.
```

## Final release and coursework

Repair one issue at a time. Repeat prompts 18 and 19 on the integrated build and label the evidence with its revision. Keep draft memos and personal notes outside the public repo. Each person runs 31 separately.

### 26 · Finalize the README

```text
Update README.md from the finished code. Preserve the Windows setup instructions where accurate. Document the real launch command, prerequisites, demo data, database path, single-host and two-computer use, primary workflows, tests and limitations. Use VS Code's Source Control UI for routine Git steps. Describe only implemented features.
```

### 27 · Test the professor's download

```text
Verify the downloadable project from a clean temporary copy of the intended release files with a fresh virtual environment and no existing database. Follow README.md exactly. Check launch, sample data, one saved change and restart. Report the tested revision, missing files, undocumented steps and actual evidence. Keep the working checkout and demo data intact.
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
Prepare a 6½-minute two-person demo script based on the finished app. Use the actual screen labels, sample records and expected values. Include the problem, intended users, motivation, a live IT decision, the Finance return, evidence of a problem case and a coding-agent lesson. Assign speaking turns and include a short fallback if the second computer cannot connect.
```

### 33 · Final submission audit

```text
Audit the final release and the submission materials I provide against CAPSTONE.md. Return a short checklist of verified, missing and unverified items with evidence. Check the public download link signed out if possible. Include both contribution notes, the non-submitting partner's Canvas comment and the presentation. Leave publication and submission to us.
```

## Reusable prompts

### Resume · Start a fresh conversation

```text
Read the current instructions, scope and progress log. Inspect my branch and changes. Identify whether this is an independent full build, a comparison or an integration checkout. Report the last verified result and next unfinished task. Wait for my next prompt before editing.
```

### Repair · Fix one failure

```text
Reproduce the specific failure from the preceding result using the same inputs. Identify its cause and make the smallest correction that preserves the documented behavior. Rerun the failing check and relevant regression tests. Record the before-and-after evidence in PROGRESS.md. Keep unrelated changes out.
```
