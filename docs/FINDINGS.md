# Check a backlog and compare models

Keep the regular six queues running for discovery. Use Findings Lab to revisit leads from another scanner or occasionally compare reviewers on the same cases. A backlog selected by one model tells you how others handle that model's reports. To measure bugs the first scanner missed, also audit independently selected code and clean controls. See the [backlog sampling guide](P3-AUDIT.md).

For a scripted import with project context and offline verification, see [Trace for coding agents](../AGENTS.md).

## Try the import with no inference

1. Start `./setup.sh --demo` or open an indexed workspace with `./trace serve`. Select [Findings Lab](http://127.0.0.1:8732/#leads).
2. Choose **Example CSV**, then **Import findings** and select the saved file. The example targets the demo's stock subscriber. For your projects, use a report from the revision you indexed.
3. Inspect the preview. Confirm the locations and select **Save report**. Click a case to inspect the original rows, highlighted code and available answers. Once the behavior queue exists, **Open source** highlights the first reported line. The sidebar shows the saved decision and latest answer from each reviewer per mode, followed by the separate sweep review. A targeted check does not add to sweep coverage. Choose **Return to finding** on that chunk to resume the form with unsaved edits intact. Save before browsing other chunks.
4. Choose **Sample size** to limit work to a repeatable set of mapped cases. Select 0 for the entire report. **Fresh review per model** compares the number of distinct regions for blind discovery with the number of individual claims for verification. These counts cover the selection before search, display filters, reuse and batch limits. Run the CLI preview to check remaining work. **Export cases** downloads the selected set with original report rows, decisions and comparison data. Keep this file private.
5. To make a local call, configure the local endpoint and model in **Setup & Pi**, rebuild the matching index, set **Processing** limits and choose **Plan a review**. Verify mode, destination and limits, then select **Run local review**. Pause from **Processing**. The CLI also supports multiple configurations and explicitly authorized hosted runs.

## Report formats

Exports can use CSV, TSV, a single Markdown table with outer pipes, JSON, JSONL or SARIF. SARIF uses the first physical location per result. For JSON, use an array or an object containing a `findings` or `issues` array. Each entry represents a report occurrence. For example,

```json
[
  {
    "id": "shipment-1",
    "repo": "stock",
    "file": "stock.js",
    "startLine": 3,
    "endLine": 3,
    "priority": "P3",
    "description": "Shipping weight in grams is subtracted as kilograms.",
    "model": "original-scanner"
  }
]
```

- Provide a description or title. Optional fields include `trigger`, `expected`, `actual` and `impact`. Trace retains the original row. The informed prompt includes the normalized claim and line span. Remove sensitive material before importing, especially before any hosted run.
- Supply `repo` plus a relative filename, or a repo-qualified path. A path without the repository must resolve uniquely. Use 1-based inclusive `line` or `startLine` and optional `endLine`. A line suffix such as `stock/stock.js:3` also works. Repeated external IDs stay distinct by row.
- Include `revision` with at least seven commit characters, or an exact `snippet` of complete source lines. Trace reads indexed blobs only. The **pinned** state means the revision or snippet matched. **Relocated** means the complete snippet matched at a unique position after trimming line edges. **Location** relies on a line number alone. Verify these weaker anchors carefully.
- Missing files, mismatched revisions without matching code, ambiguous snippets, inactive sources and ranges crossing chunk boundaries stay outside the model queue. Use **Check location** to investigate. Correct the file, anchor or range and reimport. The old report remains available.
- The CLI accepts up to 20,000 rows and 24 MB UTF-8. Use the CLI for larger browser uploads. An unchanged import reopens the existing report. Identical normalized claims at the same mapped span share one case. Similar descriptions remain separate. Assign a common cause ID after verification to connect related cases.

## Investigate incomplete reviews

Select **Incomplete calls** in the case filter or click the count above the table. Open a case to check the reviewer, failure reason, output budget and elapsed time. **Model comparison → Call reliability** groups failed attempts by reason. A valid uncertain answer counts as an abstention. A successful retry clears the case from this filter when no other reviewer or mode has a pending failure. Both attempts remain in the cost and reliability totals. A single blind call may cover several cases.

An **Output cap** means the model ran out of generation space. Try a higher `--output-tokens` on a small, separate comparison and check whether the extra cost recovers more confirmed issues. A **Context limit** concerns the combined request and reply window. Check the context and compaction counts separately. **Usage missing or inconsistent** means the worker could not establish a complete meter. The batch pauses and the answer earns no credit. Inspect the provider and budget before resuming. Use the same selection without `--retry` to continue untouched cases. Add `--retry` only when you intend to pay for another attempt on unfinished work.

## Run a controlled comparison

These examples use the default database. If you use another one, put `--db path/to/review.sqlite` before `leads` in every command. The CLI defaults to the last saved batch for the indexed snapshot. Pin a specific report with `--batch` and the ID printed on import. To prevent a stale preview from saving changed rows, pass `--expect-batch ID` on the save command using the full batch ID from `--preview`.

```sh
./trace leads import private/findings.csv --preview
./trace leads import private/findings.csv
./trace leads run --mode blind --sample 100 --reuse-only
./trace leads status --sample 100
```

**Blind** uses the standard behavioral packet with surrounding code and available static links. The claim, scanner, reviewer notes, reported priority and target line stay hidden. One answer can cover multiple claims in the same region. Trace can reuse an automated behavioral answer with the same snapshot, model profile and exact prompt hash. Reuse costs zero new calls. Compare the reported cause with each flagged answer before marking it **Same failure** or **Different issue**. A nearby defect alone earns no credit.

**Verify** shows the allegation. **Challenge** uses wider context to try to refute it. Pi starts a fresh session per request. The optional direct worker sends a single request to the configured local, OpenAI or NVIDIA endpoint. Both run with tools disabled. An informed check never receives another model's conclusion. For a quick triage job, start with verification. For a discovery comparison, collect blind answers first. On a local server you can add `--direct` to both preview and live commands below. [Check the loaded model](WORKER-POOL.md#local-open-models-and-the-b70-lab) before starting.

For A/B testing, copy the indexed inventory twice and change only the model profile. Use separate model IDs or ports for different local servers. Each configuration must match the same snapshot and evidence settings. Replace the example filenames with your approved profiles. The first command previews the remaining calls. The second explicitly starts bounded inference.

```sh
./trace leads run --mode blind --sample 100 --config private/a.json --config private/b.json
./trace leads run --mode blind --sample 100 --config private/a.json --config private/b.json \
  --live --count 200 --workers 2 --seconds 1800 --tokens 500000 --starts-per-minute 10
```

**Pair samples across project context.** Sample v2 orders mapped cases by seed, repository path, lines and normalized allegation. Adding operator context or switching model profiles leaves the draw unchanged when the same cases still map. Each context retains its own labels and results. Compare `selection.id` in `leads status` or the run preview across databases before spending tokens. The dashboard shows its first 12 characters for a sample. The full ID covers the ordered cases and their pinned revisions. If it differs, reconcile the report, pins and unmapped cases. Use the same worker and explicit output cap for both arms.

Version 2 changes which cases a previous seed selects. To replay a v1 run, add `--legacy-sample` to both `leads status` and `leads run` with the original sample size, seed and inventory. The browser uses v2. Full reports are unaffected.

Profiles alternate per task under one shared budget. The count caps new requests across all profiles. Run again with the same selection to continue pending work. Keep the default seed `pilot` to see the same sample in the browser. For a separate evaluation, use a held-out report or repository. Changing the seed alone can overlap an earlier draw.

For a lower-cost second stage, verify the same sample and send only conflicting or uncertain verifications to a wider check. Choose the challenger based on independently graded results.

```sh
./trace leads run --mode verify --sample 100 --config private/a.json --config private/b.json \
  --live --count 200 --workers 2 --seconds 1800 --tokens 500000
./trace leads run --mode challenge --disputed --sample 100 --config private/b.json \
  --live --count 25 --seconds 600 --tokens 160000
./trace leads status --sample 100 --export private/comparison.json
```

Hosted calls also require `--allow-hosted`. See [approved OpenAI use](WORKER-POOL.md#optional-openai-reviews-from-the-cli) or [NVIDIA setup](WORKER-POOL.md#nvidia-build-on-macos-and-linux). Confirm that both the code and the imported claims can go to that provider. Give the endpoint a hard spending limit. A missing meter stops further launches. Previously interrupted or invalid calls require `--retry` to be eligible again. This can repeat a billable request. Use `./trace leads show CASE_ID` to inspect the prior receipts first.

## Add file context

The [Ninja benchmark](../results/ninja-history/index.html) tested a common failure mode. A review can follow the branches correctly and still miss the bug because it lacks the protocol or the intended behavior. In a pinned inventory you can explicitly enable selected operator facts for model review.

Add these fields beside `repos` and `profile`. Update the path and line for your approved source.

```json
{
  "factEvidence": 1,
  "facts": [
    {
      "kind": "journey",
      "path": "stock/stock.js",
      "line": 2,
      "minutes": 1,
      "statement": "The warehouse reports stock in kilograms. Shipment events carry a weight in grams."
    }
  ]
}
```

Use one of `journey`, `deployment` or `terminology`. Each statement is limited to 500 characters. The inventory allows up to 20 assertions and 120 minutes of operator assistance. A valid line ties the fact to the indexed file. The reviewer receives the kind and statement without the anchor or time. Only assertions for the assigned active file are eligible. They share 1,500 serialized characters within the existing supplementary source budget.

**Review the statements before enabling hosted work.** Enabling this setting sends the eligible facts with connected and behavioral packets and Findings Lab reviews, including blind reviews. Leave out tickets, outcomes, suspected lines and fixes. Use the same description on working and failing versions. An assertion can be wrong. Verify it against the deployed application. Existing inventories retain their previous behavior unless the flag is present.

Changing these settings creates a new inventory. Initialize it, then import the report for that inventory. Keep separate databases for comparisons. Reuse is limited to identical prompts from the same worker and profile. The following command previews a direct review on an approved, indexed OpenAI inventory with a saved report. The paid version also requires `--live --allow-hosted` and the [owner-only key setup](WORKER-POOL.md#optional-openai-reviews-from-the-cli).

```sh
./trace --db private/direct.sqlite leads run --direct --mode blind --sample 25 \
  --workers 2 --count 25 --seconds 300 --tokens 256000 --output-tokens 1800
```

## Interpret the evidence

**Cost per confirmed cause** appears once reviewed claims have independent confirmation and a cause ID. Assign one shared ID to duplicate reports of the same mechanism. Each reviewer earns credit once per named cause and mode. A correct verification can support a lead while blind discovery missed it. The denominator includes all new attempts in the selected sample, including retries, controls and unresolved cases. Mixed reuse or missing meters suppress efficiency figures. A missing price or zero recovered causes also hides cost per cause. Operator time is excluded. Search and decision filters affect the visible case list only.

Record a reproduction, counterexample or missing fact under **Independent decision**. The decision and cause matches have a version history. A majority vote never closes a case. Use the original revision, supported inputs and production contract. A P3 can be real. Assign the actual severity separately.

- **Hits on confirmed** counts matched discoveries or supported claims over every independently confirmed case attempted. Uncertain answers and unresolved cause matches receive no hit.
- **Flags on rejected** uses decisive answers on rejected reports. This measures agreement with a known false claim. It cannot estimate the false-positive rate on arbitrary clean code.
- **Matched cases** compares profiles on identical prompts within the same mode. If either answer is unresolved, that pair is listed separately. Remaining unattempted cases have no score.
- **Reused**, **new calls**, time, tokens and estimated cost describe the selected workload. A shared packet is counted once. Do not sum overlapping selections. Imported reports and targeted replays stay separate from whole-project coverage and the shared Models scorecard.

## Run the discovery workers

For a long local campaign, first test one request against the approved endpoint. Inspect the first result and metering. Then set a bounded shift suited to the server. These examples use Direct. For a streaming server with Pi installed, omit `--direct`. The second example allows up to 24 hours. It stops earlier if the inventory changes, the queue empties, a limit is reached or usage is missing.

```sh
./trace campaign --direct --live --count 1 --workers 1 --tokens 64000 --seconds 180
./trace campaign --direct --live --workers 2 --count 5000 --seconds 86400 \
  --tokens 2000000 --starts-per-minute 8 --max-failures 3 --output-tokens 1600
```

The campaign runs the standard six queues, independent of imported reports. Each active request reserves 64,000 tokens. Three consecutive incomplete or invalid answers from one profile stop new launches by default. Already running calls drain. A valid uncertain response resets the failure count. Zero disables the consecutive failure limit. Use one coordinator per database. Inspect errors and usage before starting another shift. Each invocation gets a fresh budget. Trace never starts a new paid shift or follows new Git commits automatically.

## Give another agent a map

Use **Guide → Download Markdown** or **Source → Download outline** for the selected inventory or run the command below. Add `--repo NAME` to narrow the outline. Prepare the review queues first to include proposed handoffs.

```sh
./trace outline --output private/application-outline.md
```

The Markdown identifies revisions, file and function locations, grouped calls, routes, topics and possible handoffs. It also includes line-linked pseudocode and [operator-approved behavior notes](DASHBOARD.md#review-the-application-guide). The steps summarize selected branches, calls and returns. Check the actual source for precise execution order and side effects. Files without indexed definitions are listed for direct inspection. Imported reports, review verdicts and unapproved drafts stay out of the document. Keep it private.

## Add same-file boolean evidence

For active JavaScript or TypeScript files, or inline scripts in HTML, try the top-level inventory setting `"booleanEvidence": 1`. Use a separate inventory and reimport the same reports for a comparison. The setting supplies line numbers, names and literal `true` or `false` values of earlier `const` declarations used in the assigned region. It makes no additional inference request. The extra prompt text is capped at 420 characters inside the existing supplementary source budget. Only the assigned region earns coverage.

The parser looks for a single preceding binding in the enclosing syntax tree. It skips unsupported patterns, detected competing bindings, syntax errors, inline scripts with an external source, and files over one million characters. Dynamic execution and runtime wiring still need independent checks. The source context is untrusted and subject to the same hosted-source approval as the rest of the file.

In a [small generated verification comparison](../results/boolean-context/README.md) the scope check changed twelve abstentions into ten correct decisions and two abstentions, adding about 14% more tokens. The examples were designed around the problem. Evaluate the setting on representative cases before enabling it broadly.
