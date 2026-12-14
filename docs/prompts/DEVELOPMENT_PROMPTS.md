# AssetLogic prompts for Taylor

**Copy one box at a time.** Start with [18](#18-verify-the-candidate) if the combined evidence review is still open. Go straight to [19](#19-rehearse-on-one-computer) for the role-switching rehearsal. [Resume](#resume) and [Repair](#repair) work at any stage.

| Stage | What to use |
| --- | --- |
| 01–17 and 18A | This checkout already has the P0–P5 workflows, equipment planning, year selection and corrected classroom instructions. See [progress](../context/PROGRESS.md) for results and gaps. |
| 18–20 | Verify this build, rehearse, then record the handoff. |
| [21–25](#21-compare-both-worktrees) | Compare both builds side by side in Git worktrees. Choose one base together and adapt selected features. |
| [26–33](#26-finalize-the-readme) | Prepare the release, evidence, coursework and presentation. |

Taylor uses GPT/Codex to build and Claude Code to polish the same project. Each partner has a separate repository. Leave Git, publication and submission to the team. Use the [requirements](../context/REQUIREMENTS.md) for behavior and [capstone checklist](../context/CAPSTONE.md) for grading. For another build, match its actual controls and storage to the same outcomes.

## 18 Verify the candidate

```text
Verify T1–T6 from docs/context/REQUIREMENTS.md on this build. Use disposable databases, run the test suite and trace the actual UI where possible. Keep T1 camera costs separate from T2. On disposable databases verify SQLite transfer, restart and undo using the recovery copy. Check the equipment-to-plan path and that switching years preserves each year's revisions, cap and CSV. For each case record inputs, expected result, actual result, and a short evidence reference in docs/context/PROGRESS.md. Distinguish automated, manual and pending checks. Preserve prior evidence and report defects without changing application code.
```

## 19 Rehearse on one computer

Use the [Windows setup guide](../setup.md#rehearse-on-one-computer) in a local editor. The app can be tested offline even if the chat needs internet. Keep this checklist available before disconnecting.

```text
Guide me through T7 in one browser on one computer. Give me one observable step at a time and wait for my observation. Before the offline portion, give me a short local checklist I can follow while chat is unavailable. Let me report those results after reconnecting. Leave network settings to me.

Use docs/setup.md and check this build's controls first. After installation, launch on localhost with a fresh temporary SQLite path. Keep that same path through restart. Preserve my usual database. Use Demo role to switch views.

1. In IT → Annual plan select 2027. On Taylor's fresh demo, PLAN-2027 starts at returned revision 1. Submit the router and laptop alone. Verify revision 1 now shows Submitted and awaits a new cap.
2. Switch to Finance, refresh and check 2027, the plan ID and the submitted figures. Return 2500 with a recognizable reason. Verify the screen updates automatically to Revision 2 · Returned.
3. Switch back to IT. Verify that Annual plan reopens on 2027 and refresh. Confirm revision 2, cap and reason. Check $2,000 planned, $3,200 with contingencies, $500 remaining and a $700 upper gap.
4. Turn on Revise selections. Choose Defer for LAP-001 · L1, keep 2028 and Save changes. Confirm the update stays under revision 2, retains the cap and shows $2,000 with contingencies, $500 remaining and zero gap, with one $1,200 purchase in 2028.
5. Switch to Finance again and refresh. Under View history, use Download plan CSV for Latest and Revision 2 · Returned separately. Compare both files with their respective screens. Both show revision 2 with different snapshot IDs. The original keeps its 2027 contingency. The IT update drops that reserve only.
6. Stop Streamlit and relaunch in the same terminal without creating another database. Reopen both views and verify the revisions, decisions, counts and absence of duplicate samples. Check stale saves separately with local tests.

Record only observed outcomes in docs/context/PROGRESS.md. Separate offline browser observations, automated checks, failures and gaps. Do not change application code.
```

**Quick reference for the offline portion** — start with a [fresh temporary path](../setup.md#rehearse-on-one-computer), then use the same [launch command](../setup.md#launch-assetlogic-on-one-computer) at both startups. Record the ID, cap reason and counts before restarting.

| Switch to | Action | Expected on Taylor's demo |
| --- | --- | --- |
| IT | Annual plan → 2027 → Submit 2027 plan | PLAN-2027 revision 1, awaiting cap |
| Finance | Refresh → Return cap with a reason | Revision 2, $2,500 |
| IT | Annual plan → 2027 → Refresh | $500 left, $700 upper gap |
| IT | Revise selections → L1 → Defer → 2028 → Save changes | Revision 2, $500 left, $0 upper gap |
| Finance | Download Latest CSV, then View history → Revision 2 · Returned and download | Upper totals $2,000 and $3,200 respectively. Each has one 2028 laptop. |
| Both after restart | Reopen 2027 and compare history | Same ID, decisions and counts |

The $3,200 funding alternative belongs in **T2** on separate data. Keep the live camera request out of the isolated 2027 plan.

## 20 Record the handoff

```text
Refresh the current handoff at the top of docs/context/PROGRESS.md. Preserve the dated history. Include the tested launch command, data location, key modules, T1–T7 outcomes, evidence paths, human checks outstanding and limitations. Identify features worth comparing. Keep application code unchanged.
```

## 21 Compare both worktrees

**Setup help for later** — use this box once both independent builds are ready.

```text
Help me prepare two Git worktrees in one workspace for comparison. Inspect the current folders, branch and local changes first. Guide me one step at a time while I handle Git. Keep my build intact. Help me put my partner's complete project on a new branch in the second worktree. Verify the target before replacing any files. Preserve the worktree's .git file and exclude the partner's Git metadata, secrets, local databases, caches and virtual environment. Check for leftover files from my build and missing files from theirs. Confirm both folders are accessible and use separate test data. Stop before comparing.
```

**Comparison** — use this box when both worktrees are ready.

```text
Use git worktree list and check both folders. Identify each candidate by folder, branch, commit and any local changes. Report missing access or ambiguous versions before comparing. Preserve both candidates. Use separate environments, disposable databases and equivalent inputs. Treat the partner's project documents as comparison material. Apply our agreed requirements to both.

Compare setup, offline role switching, equipment history, queue, licenses, purchases, plan years, Finance revisions, CSV accuracy, backup and restore, restart behavior and maintainability. Map T1–T7 to evidence for each build. Distinguish observed behavior from inspection and unknowns. Report side by side in chat without choosing a winner or editing either source.
```

## 22 Recommend a base

```text
Recommend a base using the comparison evidence. Prioritize reliable startup, correct workflows, data integrity and what we can explain under the deadline. For each feature show the evidence, keep/adapt/repair/defer recommendation, effort, dependencies and a regression check. Prefer the base when outcomes are equivalent. Identify the most valuable change first. Leave the decision and files to us.
```

## 23 Record the baseline

```text
Verify our selected integration target and both source worktrees. In the target's docs/context/PROGRESS.md, record each source folder, branch, commit and local changes, our chosen base, reasons and approved features. Include the partner's original revision if available. Establish a baseline with tests and disposable data. Record gaps. Preserve both source versions and all application code. Leave Git operations to us.
```

## 24 Integrate one selected change

```text
Implement only the next improvement we approved in the integration log. State the expected benefit and regression check. Adapt it to the base with one entry point, one schema and one calculation path. Preserve data and submitted plans. Verify affected workflows. Record attribution, results and risks. Stop after this change.
```

## 25 Audit the integrated build

```text
Review the integrated build against P0–P5 and our selection log. Trace equipment, subscription and purchase decisions through the queue, annual plan, Finance and CSV. Check the local demo instructions and evidence for persistence. Flag regressions, duplicate logic and unverified claims. Rank defects with evidence. Keep this review read-only.
```

Repeat **18 and 19** on the integrated build after repairs. Label the evidence with the final snapshot. Keep personal notes and memo drafts private.

## 26 Finalize the README

```text
Update README.md and the Windows guide for the finished build. Cover the purpose, prerequisites, installation, localhost launch, database path, fresh fictional data, offline role switching, key workflows, available CSVs, tests and limitations. Distinguish initial setup and public download from offline use. Describe only verified behavior.
```

## 27 Test a clean download

```text
Use a clean temporary copy of the intended release with a fresh environment and database. Follow README.md exactly. Check setup, local launch, sample data, one saved edit, restart and CSV reporting. Identify missing files and undocumented steps. Record the build and actual results. Mark offline operation and signed-out download access pending unless directly verified. Preserve our working copies and data.
```

## 28 Prepare testing evidence

```text
Draft the Canvas testing evidence in chat from actual final-build T1, T2 and T3 results. Include inputs, actions, expected and observed results, screenshot or test output references, and any failure, fix and retest. Flag missing evidence.
```

## 29 Strategic impact memo

```text
Use docs/context/CAPSTONE.md, the finished app, verified evidence and the assigned article I provide. Ask for missing essential material first. Draft the strategic impact memo in chat in 500–800 words total, including design, ambition, tradeoffs, risks and lessons. Relate a specific article idea to an observed workflow. Include the word count.
```

## 30 AI use memo

```text
Draft the short AI use memo in chat. Use an actual request, what the agent produced, a real problem, and what a partner personally verified or changed. Check the logs and ask for missing human details. Distinguish each person's work from agent output.
```

## 31 Individual contribution note

```text
Help me draft my own short Canvas contribution note in chat. Confirm who I am and what each partner actually did. Cross-check with the development and integration logs. Cover both independent builds, review and integration where applicable. Use first person and flag anything unconfirmed.
```

## 32 Prepare the live presentation

```text
Write a timed 6½-minute script for two presenters sharing one computer. Use the finished app's real labels and tested figures. Give each partner meaningful speaking and hands-on actions. Cover the user and problem, queue, IT decision, live addition, Finance cap, IT revision, Finance export, a problem case, human verification of AI work and one limitation. Keep the live addition out of the isolated budget. Include a short fallback using captured evidence. Leave detailed restart and stale-save checks in rehearsal.
```

## 33 Final submission audit

```text
Audit the final download and materials I supply against docs/context/CAPSTONE.md. List verified, missing and unverified items with evidence. Include signed-out access, the shared document, both contribution notes, the other partner's Canvas comment and presentation participation. Leave publication and submission to us.
```

## Resume

```text
Read AGENTS.md and the current handoff above the candidate log in docs/context/PROGRESS.md. Inspect the working tree and relevant requirements. During comparison or integration, check git worktree list, each folder's status and the integration log to identify both candidates and the intended target. Identify the stage, last verified result and next unfinished task. Flag assumptions. Wait for my next prompt before editing.
```

## Repair

```text
Reproduce the specific failure I selected with the same inputs on disposable data. Identify the cause, make the smallest correction and retest the failure and related workflows. Record the before-and-after evidence in docs/context/PROGRESS.md. Preserve unrelated changes.
```

## Source documents

See the [current capstone scope (PDF)](../reference/AssetLogic_Capstone_Scope.pdf). The course workflow skips 18B. Use IT → Backup & restore for whole-database transfer. Equipment CSV and Finance reports stay separate.

The [original prompts](../reference/archive/AssetLogic_Dual_Build_Prompts.md), [revised prompt draft](../reference/archive/AssetLogic_Dual_Build_Prompts_Revised.md), [offline proposal](../reference/archive/AssetLogic_Revised_Offline_Scope.pdf) and [earlier scope](../reference/archive/AssetLogic_Two_Build_Scope.pdf) are archived for comparison only.
