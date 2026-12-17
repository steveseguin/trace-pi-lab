# Trace code review, second pass

17 December 2026

All ten findings are fixed. The offline suite grew from 30 to 43 tests and all passed, including the [previous five regression cases](TRACE-CODE-REVIEW.md). The new cases use temporary projects, isolated databases, Chrome and the installed Pi CLI with a scripted local HTTP server. I made no requests to NVIDIA and did not review TrainTicket.

The examples below describe the original failures. Each section ends with the verified fix. See the [browser](tests/test_browser_sync.py), [Pi](tests/test_pi.py), [queue](tests/test_dashboard.py) and [Spring](tests/test_indexer.py) regression tests.

## P2 · Normal use

### 1. A one-file search can count as a project-wide search

[Search validation](dashboard/reviewer.py#L250)

Two services in the fixture defined `deleteOrder`. Pi read the target in full, then searched from `/review` with the file filter `**/Booking.java`. Only the first service appeared in the tool response. Trace logged “All projects” and accepted a clean review. Removing the filter returned the second implementation.

**Fixed.** Only an unfiltered search from the root satisfies the requirement. Trace labels filtered searches separately. The one-file test now stops before assessment.

### 2. A second model can hide an earlier finding on the map

[Review aggregation](dashboard/static/app.js#L172) · [Function history](dashboard/static/app.js#L389)

Model A reported a simulated P1. Model B then completed the same function with no findings. The block changed from red to green, the tooltip said “Reviewed” and the function opened only B's clean result. The Findings tab still listed A's issue. Both results were saved.

**Fixed.** Trace aggregates findings across completed reviews of the current version. The map stays red for both possible run orders. Selecting the status opens both reports.

### 3. The code preview removes real characters

[Preview indentation](dashboard/static/app.js#L475)

Chrome displayed `tion ticket() { return 42; }` for `function ticket() { return 42; }`. The indentation calculation excludes the first line. On one-line functions it produces an empty set, so the preview strips four characters. On multiline functions the first line can also be less indented than the body.

**Fixed.** Trace measures indentation across all nonblank lines, including the first. Both the single-line and multiline tests preserve every token.

## P3 · Specific timing, configuration or source conditions

### 4. Another request can start after cancellation is confirmed

[Queue cancellation](dashboard/jobs.py#L163) · [Pi launch and cancellation](dashboard/reviewer.py#L75)

I held the assessment during command preparation, cancelled the job and confirmed the queue showed “Cancelled” before releasing the launch. The local server received a new assessment request about 0.36 seconds after cancellation. The result was discarded. A real provider could still receive source and charge quota.

**Fixed.** The queue serializes process startup and cancellation. It waits for an active process to exit before reporting cancellation. The delayed assessment test now records zero requests after cancellation.

### 5. A review can combine code from two versions

[Input fingerprint](dashboard/indexer.py#L271) · [Temporary copy](pi_harness.py#L200) · [Verification](dashboard/reviewer.py#L317)

After indexing, I changed only a neighboring service. The dashboard showed `return 1;` while Pi read `return 22222;` at the same path and line. Trace accepted the result under the original index. Full-line validation covers the target function only.

**Fixed.** Trace checks a temporary copy of all review inputs before launch. A changed callee or configuration stops the job before Pi runs. Both stages use the same read-only copy if the working tree changes later.

### 6. Downloaded reports can name the wrong commit

[Job storage](dashboard/jobs.py#L23) · [Export](dashboard/static/app.js#L928)

I completed a job at revision A, changed only the mounted deployment configuration and reopened the same database at revision B. The indexed source digest stayed the same. Downloading A's report now labeled it B. Trace takes the revision from the current browser session. The job has no stored revision.

**Fixed.** New jobs record the index revision and input digest. Downloads use these saved values. Older jobs retain unknown values. After a configuration change and restart, the original report still identifies revision A.

### 7. A failed selection leaves the wrong function visible

[Function selection](dashboard/static/app.js#L447) · [Review target](dashboard/static/app.js#L660)

I selected `ticket()`, then simulated a failed request for `cancel()`. The details panel still showed `ticket()`. Its **View source** button opened `cancel()`, and **New review** targeted `cancel()`. The selection changes before the server replies.

**Fixed.** Trace updates the panel, selected block and actions together after a successful response. Following a failed load, both View source and Queue only still use the visible function.

### 8. A finished review can display a summary with no findings

[Detail response](dashboard/jobs.py#L75) · [Dialog](dashboard/static/app.js#L876) · [Status refresh](dashboard/static/app.js#L211)

I opened a review after it finished on the server but before the next browser poll. Its new summary reported one issue. The dialog still said “Reviewing” and displayed zero findings. A background refresh left the dialog unchanged. **Refresh activity** then revealed the finding.

**Fixed.** The detail response contains the complete job. The dialog displays a consistent result even before the next poll and updates when an open review finishes. The browser test follows the resulting citation.

### 9. An unavailable default can disagree with the model menu

[Model selection](dashboard/static/app.js#L945) · [Settings](dashboard/static/app.js#L616)

I configured the temporary host with only GLM and opened a fresh browser. The header showed Nemotron, the menu showed GLM and **Random target** failed because the app submitted Nemotron. This is separate from the old saved preference bug.

**Fixed.** Trace checks the saved choice and default against the available models. It falls back to the first available model and disables submission if none remain. Tests cover startup, removal during a session and restoration.

### 10. Spring route aliases are dropped

[Annotation parsing](dashboard/indexer.py#L127) · [Route combinations](dashboard/indexer.py#L158)

I gave one controller two path prefixes and its method two paths, then added a caller for each combination. Trace linked only `/api/v1/orders/list`. Both `/api/v2` calls and the `/api/v1/orders/all` call were missing. The parser keeps only the first item of each path array.

**Fixed.** The indexer combines the literal paths from each declaration. All four paths now have both forward and reverse links. The method-only regression test still passes.
