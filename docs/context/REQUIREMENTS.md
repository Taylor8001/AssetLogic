# AssetLogic | Scope and acceptance criteria

December 13, 2026. IT staff need one place to find important equipment, renewal and purchase decisions. Finance needs a defensible range and a way to return a cap. Both presenters use one computer and one fictional organization.

Each part below is planned work. Check the repository for actual implementation. Follow AGENTS.md for engineering conventions. The student team may adapt suggested paths or defaults and record the reason in PROGRESS.md.

## P0. Shared foundation and first handoff | Each build

- Run Python and Streamlit on localhost with one persistent local SQLite file. After installing dependencies, the classroom workflow must work offline in one browser, without external services or accounts.
- Use a visible IT / Finance selector for the demo. Both views load the same records. A Refresh action rereads committed data. Preserve saved work across reruns, browser reconnects and a server restart.
- Use the same test inputs and expected outcomes across both builds. Submit the isolated 2027 plan for RTR-001 and LAP-001, switch to Finance to return a cap, then switch back to IT to verify it.
- Suggested starting contract for a fresh repository. One stable item ID per record. A plan has an ID, year, revision, state and line items. Each line has a source ID, expense ID, year, bucket, priority, reason, one-time cents and recurring cents due that year. The expense ID connects a deferred purchase across years. Explicit zero means no charge. A missing expected amount means a quote is outstanding.
- Each implementation provides read/write functions for items, dated reviews, submissions, returned caps and revisions. Use a pure `summarize_plan(lines, year, cap_cents=None)` function. See [the runnable P0 example](../../sample_data/p0.py). Within each implementation use one summary for charts, plan review and CSV.
- Suggested defaults are USD, calendar years, ISO dates, a 60-day warning window and category lifespans stored in one mapping. Make the evaluation date controllable for repeatable tests.

- Taylor’s build supports a full offline transfer via one SQLite backup file. Preview an app-created backup, confirm replacement, save the prior database as a recovery file and restore atomically. Verify histories, links, financial decisions and independent edits after reopening. Reject incompatible files, stale previews and stale saves. Use disposable data to test recovery.

**Pass when** IT and Finance show the same plan ID, revision and cap after switching roles, refreshing and restarting the local app. A stale save cannot overwrite newer work. A stale cap attempt automatically reloads the plan for review.

## P1. Equipment, reviews and inventory exchange | Each build

- Add, view, edit and retire a device. Store ID, name, category, vendor, location, department, responsible person, purchase date and price, estimated replacement cost, condition, lifecycle status, end of warranty, recorded software or firmware support end and planned replacement date. Retiring removes it from active inventory while preserving history.
- Record a review with date, reviewer, priority, technical reason, next action, owner and decision deadline. Preserve dated notes and significant changes. Show the latest assessment and earlier decisions on the record.
- Show age in completed years. Add category lifespan to purchase date for the policy recommendation. For February 29 anniversaries in a non-leap year use February 28. Display IT's planned date separately and prefer it for forecasts. Label the fallback when only the recommendation exists. Keep missing dates visible.
- Calculate warranty and support flags independently. Suggested rule: expired if end date precedes evaluation date, due soon from today through day 60 inclusive, otherwise current. Missing dates are unknown. IT determines the response. Warranty expiry alone never promotes the priority or commits a purchase.
- Import an equipment CSV using a sample template with documented headers. Export current inventory. Suggested import policy is add-only with a validated preview. Report the row and field for invalid dates, missing required IDs, duplicate IDs or negative prices. Reject invalid batches without partial writes. Edits to existing IDs use the edit form. Preserve optional blanks and explicit zeros on export.

**Pass when** an IT user can import records, defer a replacement, see the policy date alongside the decision, retire another record and recover the history after reopening. See T3 and T6.

## P2. Subscriptions and new requests | Each build

- Track vendor, product, department, purchased seats, active seats, usage period, proposed seats, unit price, billing period, renewal date and earlier notice deadline. IT enters usage and documents the recommended action. Support renew, reduce and cancel. Confirm terms before applying a change. Reject negative quantities or an active count exceeding purchased seats for this named-seat example.
- Show current annualized cost, proposed cost and potential savings. Monthly per-seat rate times seats times 12 gives the annualized run rate. For the selected plan use actual scheduled charges in that year. Apply a confirmed change from its effective date. Suggested savings remain separate until then.
- A purchase can introduce equipment, software or a service without replacing anything. Track purpose, department, quantity, unit price, target date, service fee per order, billing frequency, priority, reviewer and reason. Keep proposed, on hold, approved, declined and acquired distinct. A spending cap alone does not mark an item acquired.
- On acquisition, link the request to resulting records. Recognize each purchase or service billing occurrence once, including when a requested service becomes a subscription. Show issued IDs on reopening. Pending requests remain separate from owned assets.

**Pass when** the license and camera examples T1 and T4 work, including the distinction between a proposed reduction and realized change.

## P3. IT dashboard and priority queue | Each build

- Open on IT's actionable queue. Combine equipment, subscriptions and requests. Show type, name or ID, priority, reason, owner, due date, next step and status. Surface missing prices and overdue actions. Sort by severity, then earliest due date. Show undated work last within each level.
- Display all five levels with labeled counts and a simple bar chart. A count or adjacent control filters to that priority. Search ID or name and filter by type, department, status and priority. Clear filters, handle no matches and reopen an item from results.
- IT supplies the assessment. Critical means essential action, such as replacing an unsupported router where IT has documented the need. Severe means credible near-term failure risk. High means scheduled intervention. Medium means a pending decision, such as a healthy laptop nearing warranty expiry. Low means routine monitoring.
- Treat the decision deadline, replacement date and billing date independently. A July 1 renewal with a May 31 notice deadline belongs in the May queue.

**Pass when** selecting Critical shows the actionable records behind the displayed count and an edit updates the count and history after refresh.

## P4. Annual plan, Finance return and export | Each build

1. IT assigns each relevant expense a planning year and classification. Required, other planned and contingency are mutually exclusive in one year. Keep deferred items in their future planned year. Earlier contingency can reference the same expense. Display the critical required subtotal and any unfunded critical work.
2. Submit a dated snapshot of original line items, reasons and prices. Until Finance responds, IT may correct and resubmit. Preserve superseded snapshots as read-only history. Finance can return a nonnegative cap (including zero) and optional explanation only on the latest pending submission. **Return cap** rechecks the reviewed snapshot before saving. If it changed, save nothing, refresh automatically and show a popup for review. Only successful returns advance the plan year's read-only revision, starting at 1. IT saves and submissions keep the existing number.
3. IT reopens, compares against the original and revises selections. Funding a contingency removes its reserve entry and that same future replacement. The original remains available. Finance can refresh to see the revised plan. Preserve technical priority and flag unresolved critical items. Record who acted in the demo and when.
4. Show line items behind each figure. Export a CSV with year, Finance revision, snapshot ID, source IDs, reasons, priority, classifications, one-time and recurring amounts, unknown flags and summary totals or a summary section. Display cap and gaps with their basis. Match the report to the selected snapshot.

### Calculation contract

- Required minimum = sum of required costs. Show the critical portion separately. Planned total = required plus other planned costs. Upper scenario = planned total plus named contingencies. Report a scenario range from planned to upper. Keep optional planned items distinguishable from the essential minimum.
- Balance = cap minus planned total. A negative value is a planned shortfall. Upper gap = max(0, upper scenario minus cap). Required shortfall = max(0, required minus cap). These are alternative measures of the same plan. Never sum the gaps.
- Use known components for partial sums and count distinct unpriced items by bucket. Label affected totals and gaps incomplete. For example, display “$8,400 known plus one critical quote pending.” Avoid declaring that an incomplete plan fits. Distinguish missing prices from confirmed zero.
- Quantity multiplies unit price. An order-wide service fee applies once per due period. Keep recurring charges distinct from acquisition costs. Only include charges scheduled for the selected year. Preserve existing recurring obligations when moving a one-time replacement.

**Pass when** T2, T5 and T7 agree across IT, Finance and export. Reruns cannot duplicate a submission or a cap.

## P5. Demonstration history and tests | Each build and final release

Seed a fresh database once using checked-in fictional data or a deterministic generator. Include several weeks of reviews, a router decision, deferred laptop, license usage review, a prior Finance return and a missing quote. Leave the camera request for live entry. Keep T2 isolated from unrelated costs through a separate test plan or fixture. A restart must retain live records and avoid duplicating samples.

| ID | Action | Expected only |
|---|---|---|
| T1 normal | Add two cameras at $400 each plus one $120 annual service due this year. Include in the plan and reopen. | $800 one-time and $120 recurring. Plan increases $920 once. Equipment count changes on acquisition. |
| T2 alternative | Submit only the $2,000 required router and $1,200 laptop contingency for 2027. Laptop planned for 2028. Return $2,500. | Range $2,000 to $3,200. Balance $500, upper gap $700. At a $3,200 cap, fund both in 2027. Reserve and 2028 replacement clear. Original request survives. |
| T3 problem | Import an impossible date in a batch with one valid row. Then try an existing ID. | Row and field errors, no partial import, existing record intact after restart. |
| T4 license | 50 seats at $120 per year, 18 active over 90 days, proposed 25. | $6,000 current, $3,000 proposed, $3,000 potential annual savings. Apply once upon effective renewal. |
| T5 limits | Use T2 with $1,800, zero and blank caps. Then add a critical item with no quote. | Required gaps $200 and $2,000. Blank awaits review. Known totals carry an incomplete flag and one unknown. |
| T6 dates | Check expired, today, day 60, day 61 and unknown, with an independent support date. | Separate flags and unchanged IT priority. A deferral preserves the policy date. |
| T7 local handoff | Offline on one computer, IT submits T2, Finance returns $2,500, IT refreshes and revises, Finance reopens both versions and exports. Restart with the same file. Test a stale save locally. | Both roles recover the same decisions. Each CSV matches its selected snapshot. No duplicate seed data. Stale writes fail. Record automated and manual results separately. |

## Selection and integration after P5

Compare each candidate against T1-T7 using equivalent fictional inputs and isolated storage. Include inventory, IT review history, dashboard usability, license savings, purchasing, budget accuracy, CSV fidelity, restart behavior, ease of installation and code the team can explain. Check applicable tests, visible behavior, code paths and manual observations. Explicitly label missing evidence.

Recommend a base that reliably runs the complete workflow and minimizes risky integration. A missing critical workflow takes priority over visual polish. For each feature decide to keep, adapt, repair or defer, recording evidence and integration cost. A feature may be reimplemented in the base if direct copying would duplicate storage or calculation rules. Re-run all final checks after integration.

## P6. Integration and release | Final team build

Run a clean install, repeat the one-computer rehearsal, capture actual evidence and complete [CAPSTONE.md](CAPSTONE.md). Document setup, sample inputs, roles, storage path, limitations and public access in the README. Test the public download while signed out. Both partners rehearse the same 5–8 minute demonstration.

## Scope boundary

The course release covers equipment CSV import and export plus Finance CSV reporting. IT backup and restore uses a native SQLite file for a complete transfer. A third CSV format is unnecessary. Network hosting, live synchronization, user accounts, enforced permissions, automatic discovery and vendor integrations are outside the classroom workflow. Editable policy controls, extra charts, repair costs, a manager request view and PDF reports remain stretch ideas.
