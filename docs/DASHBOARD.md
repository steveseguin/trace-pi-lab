# Operate the Trace dashboard

Use this guide to prepare an inventory, run a small batch and decide which results need investigation. You can do this without Codex. Start with the [installation guide](INSTALL.md) if you need the software, a two-file demo or an inventory.

## Open the right workspace

From the installation directory, run the following command and leave the terminal open.

```sh
./trace serve --config private/site.json
```

Open [Trace on this computer](http://127.0.0.1:8732/). The page uses JavaScript. Loading or refreshing the page starts no inference. Use the same working directory each time. The default database is `private/enterprise/trace.sqlite`. To use a different one, put `--db PATH` before `serve` and every related CLI command.

| Where you are | What you can do |
|---|---|
| Local dashboard on port 8732 | Configure Pi's local model, index repositories, run six queues and examine coverage and evidence |
| [Targeted review](http://127.0.0.1:8732/advanced) | Explore a sample or review one change. These runs have separate reports and do not advance campaign coverage. |
| Optional LAN site at `/enterprise/` | Browse a read-only snapshot of two public Apache projects. The TrainTicket site at `/` has its own queue. Neither view monitors your local enterprise database. |

Keep the local server on a trusted machine. Its database, browser downloads and source excerpts can contain proprietary information. Only use a model endpoint whose routing has been approved for that source.

For a MacBook connected to a Linux host, follow [remote setup](INSTALL.md#viewing-a-linux-server-from-a-macbook). The dashboard and database stay on the server.

In **Setup & Pi**, check the operator fact status and expand **What can the reviewer see?** to inspect the saved settings. Build the index after changing settings. [Read the guide for coding agents](AGENT-WORKFLOW.md) before sharing a prompt or export.

## 1. Confirm scope and configure Pi

1. In **Setup & Pi**, check the inventory file and repository root. Choose **Inspect approved files** to search the draft file list and check revisions. Edit the JSON file to change approved paths or deployment assumptions. An active repository in a snapshot does not establish which version runs in production.
2. For a non-streaming server, choose **Direct**. It runs without Pi or API credentials. For streaming, choose **Pi** and check **Pi runtime**. Trace expects Pi 1.10.0 and Node 22.19 or newer. **Test Pi offline** checks the Pi transport using a temporary fixture. The choice of worker is remembered in this tab for the current inventory file and appears in the launch confirmation. The `--direct` flag sets the initial choice. Reloading preserves an explicit selection. Switching workers leaves existing results in place. Use separate inventories in separate databases for controlled full sweeps.
3. Enter the loopback or SSH tunnel port. Choose **List models** to read `/v1/models` without inference, then select a served ID or enter it manually. Reviews use `/v1/chat/completions` and require token usage. Match **Local context window** to the server. When left blank, Pi defaults to 128,000 tokens and Direct has no known limit. Keep credentials out of the inventory. Leave the model blank for offline preparation. [Test a local model](WORKER-POOL.md#local-open-models-and-the-b70-lab) without repository access.
4. Select **Use supported Java test examples** if the inventory includes approved tests. Trace can add cited examples to connected and behavioral reviews. It never executes the application. Inspect unsupported examples and contradictory expectations using [the contract commands](WORK-COMPUTER.md#recover-contracts-from-java-tests).
5. Choose **Save settings**. This edits the inventory file. **Build index & queues** applies the changed settings to the database. A new model, revision or evidence setting can create a new generation, which is a distinct snapshot with its own review history.

## 2. Check preprocessing before spending tokens

Choose **Build index & queues** after approving a new inventory. Use **Prepare queues** if the correct snapshot is already indexed but its plans are missing. Watch **Processing** for the current stage. Both operations use local CPU and disk. Neither calls the model.

In **Coverage**, filter **Pinned repositories** by name and check revisions, exclusions and file counts. If the index reports omissions or parsing problems, choose **Inspect excluded files and parse failures**. Search by path or export the complete list for the current inventory. Excluded paths have no assignments. A parse failure can leave a file in the source queue with incomplete structural information. Investigate unexpected omissions before running.

Run **Audit coverage** to check the partitions and recorded evidence. Open **Processing** to see the **Coverage audit** totals per queue, including checked prompt hashes and reviewer checks. The scheduler creates two queues per pass, one for source regions and one for proposed cross-repository links.

**Source lines reviewed** gives a separate denominator for each pass. A line is reviewed once every chunk covering it has a clean or flagged answer. A single long line can span several chunks. Uncertain, incomplete, interrupted and pending chunks leave a gap. The percentage measures static review coverage. It does not measure runtime execution, demonstrate correctness or combine credit across passes.

| Pass | Question |
|---|---|
| Connected | How do callers, producers and consumers interact? |
| Behavioral | What happens for a concrete input or boundary? |
| General | What does the assigned code do on its own? |

A campaign starts with connected work, then behavioral, then general. Each pass alternates source and link work while both are available. A missing static link can hide a real integration. Auditing partitions cannot establish that every such link was found.

## 3. Run one assignment

**Manual route.** Choose **Manual review**, then **Copy prompt**. Give it to a fresh approved chat and paste the JSON response into **JSON reply**. Choose **Save answer**. If the citation or format is invalid, correct the response and retry. Valid manual replies appear in **Results → Attempted assignments** with unknown token cost. Select **Next assignment** for another prompt. Do not start an automatic batch on the same queue while answering. Trace rejects answers for stale assignments.

**Automatic route.** Use a configured local model.

In **Processing**, leave the initial limits at one assignment, one worker, 180 seconds, 64,000 tokens and 4,096 output tokens. Choose **Review launch settings**, inspect the destination and limits, then choose **Start local review** only if sending those excerpts to this endpoint is appropriate.

- **Assignments** caps attempts in this batch, including recovery. Time and token budgets apply across all six queues.
- **Workers** caps simultaneous calls. Each needs a 64,000-token reservation. Two concurrent starts require at least 128,000 tokens available. Reported usage replaces each reservation when the call finishes.
- **Consecutive failures** stops launches after repeated invalid or incomplete responses from one model. The default is three. Missing usage always stops admissions.
- **Starts / min** spaces starts across the pool. Zero removes pacing. The endpoint controls hard quotas and actual charges.
- **Output / call** includes reasoning. **Retry output limit** of zero disables recovery. A nonzero value must be at least the initial limit. If time, count and budget remain after pending work, eligible metered incomplete first attempts can receive one retry.

### Monitor and pause

**Worker activity** shows work started by this dashboard server. Check each active file, starting line and pass. With the tab visible, the browser polls worker activity roughly every two seconds. Summary counts refresh on job state changes and about every 12 seconds. Use **Refresh** to fetch them immediately. **Completed in this batch** retains the latest 32 completions in memory. Recorded attempts are in queue order. Work started by a separate CLI process can update the database without appearing in the live worker list.

The browser remembers the last launched limits for each generation. Review the confirmation screen before starting again. **Pause after current work** stops new starts and lets active calls finish. Wait until the batch settles. Closing the browser does not stop the server. Choose **Review resume settings** to start another batch on the same generation and continue pending work. Restarting the server clears the live view and last batch summary. Stored attempts remain. Inference never resumes automatically after a server restart.

## 4. Decide what to investigate

### Inspect a chunk in Source

1. Choose **Source** or open **Results → Assignment details → Open source explorer**. Select an inventory and a pass. The explorer starts with a prepared pass with the most answered source chunks. Choosing a saved inventory leaves the active generation and launch settings unchanged.
2. Search by repository or file path. Use **With review gaps** or **With flagged chunks** to narrow the list. Each file shows its answered and total chunks. Empty files have no chunks. Link assignments have their own evidence in Results.
3. Select a colored segment or use the previous and next chunk buttons. For a large file, the strip follows the selected chunk and a number field lets you jump directly. **Wrap lines** changes the layout without changing line numbers. Long-line fragments show the character range in the file.
4. Choose a claim to center its cited line. **Evidence & decisions** opens the full report with attempts, model, usage and counterchecks. If other recent inventories have the same prompt, pass, file contents and chunk boundaries, use their buttons below the code to switch between answers.

Source comes from SQLite at the pinned revision. Editing the working tree cannot change that evidence. The explorer is available on the local review computer. The optional TrainTicket site has a separate function map and data.

### Review and record decisions

Start in **Overview**. Answered assignments include clean responses and flagged responses. Outstanding work includes pending, interrupted, uncertain and incomplete assignments. One region can appear in multiple passes. Even 100% answered cannot guarantee that every defect was found.

In **Results**, select a queue and a record type. **Candidate findings** shows flagged assignments. **Unanswered assignments** exposes gaps. **Attempted assignments** includes unfinished attempts. **All assignments** also includes work waiting to start. Pages remain stable while you read them. Use **Refresh** for new records. Select a queue name in **Overview** or **Coverage** to open its full assignment list.

Filter by inventory, reviewer, file path or decision. The **Open claims**, **Confirmed claims** and **Dismissed claims** filters show assignments containing at least one matching claim. An assignment with several claims can appear in several filters. Its details always include every claim.

For each claim, test the stated trigger and a normal control. Record the evidence under **Operator decision**, select **Confirmed** or **Dismissed** and choose **Save decision**. Both decisions require a note. Select **Open** to reopen a claim or record a question. The local database keeps previous decisions, the original model report and reviewer checks separately. If another tab saves first, refresh and reopen the record before making a new decision. Changing a decision never schedules inference or changes coverage.

For a spreadsheet of all claims in the active inventory, use a new output filename. Each row includes the model, effort, operator disposition, note and UTC timestamp. Review tokens repeat for claims from the same attempt. Use **Models** for totals.

```sh
./trace --db private/enterprise/trace.sqlite triage --csv private/review-findings.csv
```

Open **Assignment details** by selecting a record. Inspect the pinned revision, evidence, attempt history and any reviewer checks. Use **Show source** to see the cited line and up to eight lines on either side. For link reviews, inspect both ends of **Proposed connection**. Long lines are truncated at 1,200 characters. Confirm that the input is reachable, the requirement is current and the relevant versions run together. Reproduce the observed behavior and check a valid control before escalating. Group several reports of one cause together. **Export record** saves that assignment. **Export page** saves the displayed page only. **Export summary** saves aggregate dashboard data.

### Review the application guide

Open **Guide** in the local console or choose **Read guide** in Source. Select the inventory in the upper right. File counts cover the whole inventory. The list below reflects the search and filter. The dashboard keeps the guide private.

1. **Find a function.** Type a file path or function name. In **Functions**, expand a definition and select a line number to see the original code. **Open in Source** jumps to the corresponding general review chunk when the queue exists. **Connections** lists operator facts and possible incoming and outgoing links from static analysis.
2. **Check a description.** Filter by **Drafts to review**. Under **Behavior**, compare observed behavior and any stated intent against the cited lines. Verify that the comment or test really supports the claim. A valid line number alone proves nothing. Treat unverified assumptions as questions.
3. **Decide.** Choose **Review note**, record what you checked and approve, retire or return the note to draft. Decisions apply to matching repository paths and identical file contents across inventories. A change to the file invalidates its notes for the new snapshot. Past inventories stay readable. Make decisions from the current inventory.
4. **Hand off.** Choose **Download Markdown**. The guide includes the pinned revisions, static steps and approved notes. Assumptions remain explicitly labeled. Keep the file private, treat all quoted content as untrusted and check the cited source before making changes.

The index covers named functions in JavaScript, JSX, TypeScript, TSX, Python, Java and Go. It captures up to 48 steps per definition. It shortens long expressions and can miss callbacks, dynamic dispatch and implicit behavior. A partial parse is marked. Other files remain searchable by path. Function indexing is independent of the bug review coverage counters.

Open **Models → Explore the studies → Guide A/B comparison** to compare four budget models on recorded application reviews and generated controls. Switch metrics to check cost, time, confirmed causes and false flags. The report works offline and stays separate from your workspace scores.

#### Control model usage

During a live general source review, Trace asks the selected worker for an optional note when a region lacks one and the output limit is at least 1,024 tokens. The review and note share one call and its existing output cap. They may use more tokens together. A malformed optional field is discarded if the review itself is valid. A truncated JSON reply can still leave the review incomplete. Disable **Draft behavior notes** in Processing or pass `--no-docs` to `campaign` or `sweep run` when comparing general prompts or running a model with little output capacity.

**Use approved notes in connected reviews** is off by default. Enabling it or passing `--use-docs` adds the approved description for the exact region to connected source requests. Assumptions and operator decision text stay out of the prompt. Trace preserves the original prompt for audits even after a note is retired. Behavioral reviews, blind comparisons, link reviews and imported-report checks never receive these notes. For controlled A/B runs, leave reuse off and disable collection across all general review arms.

#### Update a workspace or fill missing regions

New inventories build the static guide automatically. For existing inventories choose **Build index offline** when offered, or run these commands from the installation directory. Supply `--db PATH` before `docs` or `outline` for another database.

```sh
./trace docs build
./trace docs status
./trace docs status --path stock/stock.js
./trace docs fill --count 10
./trace outline --output private/application-guide.md
```

The path example uses the demo. Substitute a repository-qualified path from your inventory. The commands above make no model calls. Choose a fresh filename for each export. The preview shows up to the requested number of eligible regions. It skips inactive repositories, current drafts, approved notes and regions already attempted by a documentation-only job in this inventory. Use `--retry` to include previously attempted regions that still lack a current note.

For an approved model and inventory, try one documentation-only call first. This spends tokens even when the reply cannot be used.

```sh
./trace docs fill --live --count 1 --seconds 180 --tokens 64000 --output-tokens 1100
```

Optionally select a cheaper profile with `--config PATH` for the same inventory. Hosted calls also require explicit `--allow-hosted` and the [hosted CLI setup](WORKER-POOL.md#optional-openai-reviews-from-the-cli). The usual worker, pacing and failure limits apply. No background backfill is scheduled. Open **How this guide is built** or run `./trace docs status` for cumulative backfill attempts, incomplete responses, recorded tokens and available cost estimates for this inventory. These calls earn zero coverage and stay separate from model accuracy scores. Inline drafts share the original review receipt.

### Work with an external bug report

[Findings Lab](FINDINGS.md) imports existing reports and keeps targeted results separate from general discovery. Use **Source → Download outline** for a Markdown map of a pinned inventory.

## 5. Compare models fairly

The **Model scorecard** updates when the six-queue ledger changes. It groups every saved inventory in this database by provider, model ID and effort. Reopening a decision, changing a control label or publishing a generation updates the totals. Earlier attempts remain in the ledger. Changing the active inventory leaves this history intact. Use distinct model IDs when changing the weights behind an endpoint.

If you have direct API results, **This workspace · by worker** separates Pi and direct attempts, costs and timings for the same model. **This workspace** combines them by model. The local `scores` output includes both `workerScorecard` and `scorecard`. Shared score files retain the model totals. The workspace attributes findings to the original reviewer and check usage to the checker.

After a [campaign with checks](WORKER-POOL.md#bounded-campaigns-and-second-reviews), choose **Results** and filter for support, dispute, uncertainty or **Has unchecked claims**. The vote filters use the latest attempt and include the full assignment if any claim matches. Select a checker in the reviewer menu to narrow the results. Read its reason alongside the original finding and record your own evidence before confirming or dismissing it.

| View | How to read it |
| --- | --- |
| Claims | Answered is the share of review attempts that returned a valid clean or flagged result. Retries count. Checks have their own count. Confirmation and dismissal rates use only claims with a final operator decision. See the counts below each rate. |
| Controls | False-positive rate is flagged clean controls divided by all clean controls answered clean or flagged. Flagged faulty is the share of answered faulty controls that received any flag. A flag can concern another issue, so inspect the claim before crediting a detection. Uncertain answers are listed separately. |
| Cost & speed | Token totals, elapsed time and estimates include checks and retries. Tokens per answer divides all reported tokens by answered reviews. It stays blank if any meter is missing. Output per second divides reported output tokens by the corresponding total worker time, including startup, network and reasoning. Parallel attempts can overlap. |
| Tokens | Fresh input, cache reads, cache writes and output for the selected sources. Reasoning is included in output. Unmetered calls may have additional costs. |
| Reliability | Primary attempts that returned uncertain answers or failed to finish. Known causes include idle timeouts, rate limits, rejected output and unrecovered context limits. Interrupted or running work can lack a cause. |
| Context limits | Measured shows the number of attempts that recorded context telemetry. Limit hits include recovered cases. Preflight shortening can prevent hits. Open a record for the exact status, window, peak turn and recovery. See [context limits and recovery](WORKER-POOL.md#context-limits-and-recovery). |
| Second reviews | Shows the [local spot check](WORKER-POOL.md#local-spot-checks) allowance and recorded votes. A spot check votes on a single claim. A full check can vote on several claims. Incomplete counts attempts with no usable votes. False support is dismissed claims among decided claims the checker supported. False rejection is confirmed claims among decided claims it disputed. Open claims and uncertain votes affect neither rate. |

To measure false positives, independently test a representative set of clean and faulty source assignments, including ones where the model reported nothing. In **Results** choose **All assignments**, open the assignment, expand **Independent packet label**, choose **Clean** or **Faulty**, record the evidence and select **Save label**. Use **Unlabeled** to withdraw a label. This reference is shared across matching packet digests, file paths and pinned file content. It does not change the original answer, decision or coverage. A dismissed claim alone cannot establish that its entire assignment was clean. Scoring only flagged work creates selection bias. Repeated passes over one file are correlated.

Use **Export summary** or run the read-only command below. JSON rates range from zero to one. A dash in the UI or a missing value in JSON means the denominator or measurement was unavailable. Manual imports are separate. Targeted runs have their own **Status** and **Report** under **Targeted review**.

```sh
./trace --db private/enterprise/trace.sqlite scores
```

**Reviews by model** groups attempts by inventory and separates manual submissions. **Inspect** opens that inventory in Results. The summary includes the current inventory and the ten most recently created inventories in the same database. Separate database files do not appear together. For a matched comparison, keep the file pins fixed, change only the model profile in a private copy, and refresh the same database. Check the new plan before starting any paid work. A saved model profile is part of its inventory identity.

| Column | Meaning |
|---|---|
| Answered / tries | Clean or flagged answers divided by initial and follow-up review attempts. Checks are separate. |
| Flagged | Reviews with one or more candidate claims |
| Claims | Individual findings, including those later dismissed |
| Confirmed and dismissed | Latest operator decisions per claim. A model countercheck cannot confirm a bug for you. |
| Sites | Distinct confirmed file and line pairs per reviewer and inventory. Repeated claims on one line count once. One underlying cause can affect multiple sites. |
| Tokens | Pi's reported total across review attempts and checks. An asterisk marks a partial total. **Unmetered** means usage is unknown, including manual submissions and timeouts without a meter. A reported zero is shown as 0. |

**Token breakdown** displays the input, cache read, cache write and output fields Pi returned. Reasoning tokens are a subset of output. Do not add them again. The estimate uses the [published OpenAI standard text rates](https://developers.openai.com/api/docs/pricing) captured on December 21, 2026 in [pricing.py](../lab/enterprise/pricing.py). New hosted attempts save the rate date and estimated cost in billionths of a US dollar. Older complete meters are priced on read. The calculation assumes 30-minute writes where priced and applies the long-context multiplier above 272,000 input tokens on the applicable profiles. It omits account credits, custom rates, regional premiums and other service tiers. Verify actual charges with the provider. Unknown prices and incomplete token breakdowns receive no estimate. The **Priced** column shows how many attempts contributed.

**Models** separates current inventory usage, recent generations and a historical benchmark. Attempts include retries and reviewer checks. Candidates measure the volume of claims to inspect. Several claims can come from one assignment. Manual submissions and missing meters can leave token totals incomplete. Mean call duration excludes attempts without timings. Parallel call durations can overlap.

**CPU (s)** adds sampled worker CPU time. **Peak RSS (MiB)** shows the largest resident memory sample for a single worker on macOS or Linux. RSS counts shared pages in full. **Peak PSS (MiB)** is available on Linux and divides shared pages across processes. Short peaks can be missed, and missing samples appear as a dash. Measure the model server and overall machine separately when sizing a pool.

The local **Explore the studies** links open offline snapshots of model settings, worker capacity, repeated passes and connected reviews. The usage shown in these snapshots is historical.

For a comparison, keep source revisions, evidence settings, budgets and completed passes matched. Record the actual model version behind each endpoint. Compare independently verified unique causes, missed defects, false alarms and total tokens. The historical example uses four faulty Java contracts and four valid controls per model with given context. **Detected** counts exact input and output matches on faulty cases. **Controls cleared** counts correct rejections on valid cases. The historical table reports median duration, unlike the current table’s mean. They cannot tell you which model will independently find the most enterprise defects.

### Share results between machines

**This workspace** uses this database alone. **All sources** includes the latest accepted revision from each contributing workspace. Select a single source to inspect its results. The scorecard combines counts before computing rates. It never changes workspace coverage, local evidence or decisions. **Historical studies** keeps generated tasks and transfer experiments separate because their definitions of a hit and a control differ. A recorded timeout with missing usage provides no score or price.

1. In **Models**, choose **Share scores**. Expand **Inspect shared JSON** and check the model IDs and totals before sharing. The preview contains a random source ID, revision, date, model profiles, aggregate counts, estimated cost and timing. No source text, findings, reviewer notes, prompts, file paths or credentials are included. The full **Export summary** file is a different format.
2. Choose **Download scores** to transfer a snapshot yourself. On another machine, choose **Import scores**. Check the sender, model list and revision before accepting. Imports stay in the receiving database. Re-exporting it includes only locally run scores. Use **Sources → Remove import** to remove that copy.
3. For a Git checkout, **Save to checkout** writes `results/scorecards/<source>.json`. Treat these measurements and model IDs as public if you push to the upstream repository. Use **Download scores** and **Import scores** for a private transfer. Commit the file only with permission to publish its contents. Another checkout reads the file after pulling. Select **Refresh** for an immediate update. The dashboard never runs Git or sends a review on its own. Offline kits omit shared score files by default.
4. Repeat the export after new reviews or decision changes. A new revision replaces an older one. A duplicate contributes once. Conflicting files at the same revision are flagged and excluded until resolved. Remove an outdated manual import or republish from the authoritative workspace. A local workspace always uses its own live scores. Copies made before this feature may receive different IDs, so share from just one copy.

The CLI supports both routes. Use the actual database path. The first group writes a shareable checkout file and verifies it locally. It does not commit anything.

```sh
./trace --db private/enterprise/trace.sqlite scores --publish
./trace scores --check
./trace --db private/enterprise/trace.sqlite scores --all
```

For file transfer, export to a new path. Run the import on the receiving installation.

```sh
./trace --db private/enterprise/trace.sqlite scores --export review-scores.json
./trace --db private/other.sqlite scores --import review-scores.json
./trace --db private/other.sqlite scores --all
```

Use `scores --forget SOURCE` with the full imported source ID to remove a manual import. The checkout file, if present, will still be read. The shared scorecard tracks the six automatic review queues. Inspect targeted investigations using **Targeted review → Status**. Keep original ledgers for local auditing and only import snapshots from trusted sources.

## Troubleshooting and CLI alternatives

| Symptom | Action |
|---|---|
| No controls or an Apache banner | Open your own loopback dashboard. Check the port and working directory. |
| Missing Pi or a failed self-check | Check **Setup & Pi → Pi runtime** for missing tools. Run `./install.sh --check`, then `./install.sh` and restart the server. Trace checks the installed worker before reserving live assignments. If Linux user namespaces are unavailable, follow the [manual chat workflow](INSTALL.md#5-run-one-review-and-check-the-outcome). |
| Inventory changed or live review unavailable | Refresh the page, verify model ID and port, then rebuild the approved inventory. Hosted profiles cannot run from the web console. |
| No new assignments | Check remaining work, count, rate, time and token reservations. A finished batch can leave much of the campaign pending. |
| Interrupted or missing usage | Check active workers first. Trace marks a job interrupted while its call is in flight. If it stays interrupted, check server logs and endpoint metering before retrying. An unmetered response stops new admissions in that batch. |
| Need one change reviewed | Use **Targeted review**. Enter the change JSON, keep **Use local inference** off for a preview, then use **Review change**. Its **Run history**, **Status**, **Report**, **Pause** and **Resume** belong to those separate runs. **Roll back** changes the shared active inventory. |

Run these without inference from a second terminal in the same directory. Wait for active work to finish before preparing queues or changing the index.

```sh
./trace doctor --config private/site.json
./trace coverage
./trace sweep exclusions
./trace campaign
./trace sweep compare
./trace sweep compare --links
./trace sweep gaps --pass behavior --links
./trace sweep findings --pass connected
```

For equivalent live commands, offline collection, extra context or counterchecks, see [the six-queue guide](WORK-COMPUTER.md#run-all-three-passes). Use one coordinator per database.
