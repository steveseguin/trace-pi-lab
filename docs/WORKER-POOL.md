# Operating parallel Trace reviews

For full coverage, use [Processing in the dashboard](DASHBOARD.md#3-run-one-assignment) or [the campaign CLI](WORK-COMPUTER.md#run-all-three-passes). The first examples below cover separate targeted runs with sampling and memory options. Their results do not advance the six campaign queues. [Bounded campaigns](#bounded-campaigns-and-second-reviews) use those queues directly.

The enterprise runner uses one coordinator for a pinned inventory. It chooses the next start, prepares a bounded evidence packet and launches an isolated, tool-free Pi process for each inference. Workers have separate sessions. Only the coordinator writes the SQLite ledger. Parallelism increases the number of independent reviews in flight. It does not supply additional votes on a finding.

For a first campaign, start with [one local request](#start-a-small-local-review). See [worker access and measured tradeoffs](AGENT-WORKFLOW.md) before adding tools or context. The dashboard worker selector is per tab. CLI campaign and Findings Lab runs default to Pi unless you add `--direct`.

## First run on a new deployment

The following example uses the separate **targeted investigation** workflow. It requires Pi for live work. Its packets can contain the deployment description and matching assertions even when `factEvidence` is absent.

Use the [installation and inventory guide](INSTALL.md). Establish a private database on local storage, confirm active revisions, and inspect ten representative packets before enabling inference. The default provider uses loopback. A local model server has its own memory, GPU, context and request limits. Measure them separately.

```sh
./trace --db private/site.sqlite init --config private/site.json
./trace --db private/site.sqlite explore --policy linked --count 10 > private/preview.json
./trace --db private/site.sqlite verify --bundle private/preview.json
```

For an approved loopback endpoint, start with a token budget that can admit all intended workers. This example limits the initial rate to 12 new investigations per minute. Use the endpoint's measured capacity to set this value. Remove the rate limit with zero.

```sh
./trace --db private/site.sqlite explore --live --policy linked --seed 40721 \
  --count 24 --workers 4 --pool-mib 1024 --starts-per-minute 12 \
  --tokens 512000 --seconds 900 --memory > private/review.json
./trace --db private/site.sqlite verify --bundle private/review.json
```

Each new review reserves 64,000 tokens while active. The coordinator subtracts actual reported usage when it settles. A 64,000 token budget can admit only one initial worker. Four workers require at least 256,000 tokens to launch together. A reservation is capacity accounting. It does not charge 64,000 tokens. Set independent hard limits at the inference endpoint. An optional challenge can use a second call under the same reservation. Starts per minute limits launches per coordinator process. It does not rate-limit every HTTP request across multiple machines.

Use one live coordinator per database. Separate machines and databases need separate budgets and disjoint assigned inventories to avoid duplicates. Keep related systems together and retain the approved dependencies needed to examine each integration. Do not run the same seed repeatedly in fresh replicas and treat repeat answers as independent discoveries.

Check progress from another terminal. Coverage lists run IDs, including the most recent first. Replace RUN_ID with the selected identifier.

```sh
./trace --db private/site.sqlite coverage
./trace --db private/site.sqlite status RUN_ID
./trace --db private/site.sqlite pause RUN_ID
./trace --db private/site.sqlite resume RUN_ID
```

Status reports the model, stage timing, estimated cost where priced, context hits, compactions, completed and unresolved positions, reserved and reported tokens, outcomes, sampled CPU and peak worker memory. Look for `sampledCpuSeconds` and `maxWorkerRssMiB` on either platform. Linux also reports `maxWorkerPssMiB` when available. For these examples, launch `./trace --db private/site.sqlite serve --config private/site.json` and open [Targeted review](http://127.0.0.1:8732/advanced) for the worker, rate and memory settings. Select **Coverage**, choose a run under **Run history**, then choose **Status**. The full report contains source excerpts and stays private.

### Context limits and recovery

Pi uses a model's configured context window. Set **Local context window** in **Setup & Pi** or supply `profile.contextWindow` in tokens for a local endpoint. Match the running server, especially when it serves a smaller window than the model supports. Leave the field empty for Pi's 128,000-token custom-provider default. Save and rebuild after a change. Hosted OpenAI profiles use the published model limits.

- Tool sessions summarize earlier history automatically. Pi reserves one quarter of the window up to 16,384 tokens and tries to retain the most recent quarter up to 20,000 tokens. On overflow Pi can summarize and continue once if enough history exists. Summary generation uses the same model and adds to recorded token usage. Pi's HTTP hooks count assistant requests separately from internal summaries.
- Single-packet reviews start with no earlier turns. Near the limit, Trace replaces the generic coding-agent system prompt with short review instructions. A conservative byte estimate triggers this early, without counting a hit. After an explicit HTTP 400, 413 or 422 context rejection with no generated tokens, a normal packet can retry once with those shorter instructions under the original deadline. Every byte of assigned source and evidence stays in the packet. A second rejection or an already compact packet ends incomplete.
- `contextLimitHits` counts detected overflows, including ones recovered in the same attempt. `compactPacket` distinguishes a shortened system prompt from a generated summary. Check `compactions`, `compactionFailures`, `compactionTokens` and the before/after estimates in the record. A terminal `context_limit` calls for a larger window or smaller assignment. A plain `length` is output truncation. Provider-side silent truncation without an error or usage signal may be undetectable.

Pause stops new assignments and lets existing workers finish. Resume clears the pause. Repeat the identical command if the coordinator exited. The original wall deadline still applies. An outstanding reservation can mean a running process or an interrupted assignment. A crash, provider rejection or missing usage meter stops new admissions once detected. Other outstanding jobs drain and are recorded. Preserve the ledger and reconcile usage before starting a separate study. Interrupted and unmetered jobs are never automatically replayed. The oversized-input exception is described above. Refreshing the inventory archives the old generation. Old packets cannot verify against the new generation. An exact memory hit references the previous result without another call.

## Capacity and model choice

The default is one worker. The runner accepts 1–32 workers. The estimate of 256 MiB per worker limits concurrency to floor(pool MiB / 256) and defaults to a 2,048 MiB pool. It limits admissions using an estimate. Use a cgroup or service limit for enforcement. Leave headroom for the coordinator, source index, file cache, operating system, and any local model. Trace samples about every 75 ms. macOS measures the native Node process. Linux measures the Bubblewrap process tree. Resident set size (RSS) counts shared pages in full, so adding worker peaks can overstate the memory needed. Linux proportional set size (PSS) divides shared memory across processes. Short peaks and CPU spent after the last sample may be missed. On systems without readable process metrics, values may be partial or missing.

On the development machine, four hosted GPT-6 Luna workers gave the highest rate for short numeric prompts. Two runs of eight starts per level cannot establish sustained production capacity. The separate four-worker enterprise smoke test used 20,350 tokens across four larger prompts. Its individual calls took about 16–30 seconds. Use representative packets from the deployment to measure the local distribution before extrapolating.

For a new site, run matched short batches with 1, 2, 4 and 8 workers. Repeat in reverse order. Use fresh ledgers for matched comparisons. Record timeouts and idle limits, peak memory, usage, exact counterexamples, control alarms and duplicate causes. Stop increasing concurrency once completed quality-adjusted work plateaus or the provider starts refusing work. Reassess after model, configuration or architecture changes.

## Local open models and the B70 lab

Trace can run the discovery queues, Findings Lab comparisons and spot checks entirely on local servers. No hosted credentials or automatic provider fallback are involved. Use the exact ID returned by the server. A model family name cannot identify its quantization, serving settings or revision.

The [B70 lab API examples](https://github.com/steveseguin/b70-optimization-lab#try-the-apis) use port 8001. For a server on the same computer, use 8001 directly. For a remote server, forward its approved port. For example, replace `user@model-host` with your SSH destination and leave this process running.

```sh
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:18001:127.0.0.1:8001 user@model-host
```

### Check a model without project data

Run these commands from a checkout or offline kit. The first reads only `GET /v1/models`. If the server lists a model you want to test, substitute its exact ID in the second command.

```sh
./trace local-screen --port 18001
MODEL='replace-with-the-exact-served-id'
./trace local-screen --port 18001 --model "$MODEL" --live
```

The live screen runs up to eight generated JavaScript cases sequentially. It uses four known defects and four working controls from the [NVIDIA comparison](../results/nvidia-study/README.md). A hit requires a legal failing input and exact expected and actual outputs. Inspect `exactWitnesses`, `falseAlarms`, `correctClean`, abstentions, incomplete calls, reported tokens and median seconds. A partial run has fewer opportunities to fail. Compare complete results with matching `screen` hashes and output caps. The output is JSON. Save it privately alongside the serving revision, quality mode, quantization and context limit. These measurements stay separate from production scores.

Direct is the default **for the screen**. Add `--pi` to compare the streaming worker. The default screen cap is 4,096 output tokens per call with a 480-second overall deadline. Adjust `--output-tokens`, `--seconds` or `--context-window` to match the deployment. A missing meter, a detected model mismatch or two incomplete replies stop the screen. The worker's per-call deadline still applies. An unavailable endpoint provides no evidence about model quality.

### Start a small local review

1. In **Setup & Pi**, enter the forwarded port and choose **List models**. Choose the same model you tested. Set the active context limit and select the worker. Save and rebuild the index for the approved source.
2. **Direct** uses one non-streaming Chat Completions request with a short system message and no tools, credentials, redirects or retries. It requires the same model ID in the response and consistent token counts. An explicit context rejection leaves the assignment incomplete. A model mismatch stops further admissions. Already running calls drain. **Pi** uses streaming. Keep the server on the selected model during either run.
3. Start one assignment in **Processing** or use the command below with a local inventory. Pi is the default for CLI production reviews. The `--direct` flag also works with `sweep run`, `sweep challenge` and `leads run`. Direct allows a non-streaming local reply to use the full 180-second assignment deadline, bounded by the remaining batch time.

```sh
./trace campaign --direct --pass behavior --live --count 1 --workers 1 --seconds 180 --tokens 64000
```

For Qwen, DeepSeek Flash, GLM or Gemma, use the same held-out cases, fixed controls and approved context before choosing a worker. Test one model at a time if the host swaps weights. Compare named confirmed causes per million tokens, false flags on independently rejected claims, unresolved cases and wall time. Local dollar cost remains unknown. A small generated screen cannot measure production recall. Use [Findings Lab](FINDINGS.md) for matched comparisons and [local spot checks](#local-spot-checks) for rare follow-up on a larger endpoint.

## NVIDIA Build on macOS and Linux

Trace supports the [NVIDIA Build catalog](https://build.nvidia.com/models) through Pi and an optional direct worker. For Pi the enterprise CLI generates an isolated configuration for the exact vendor/model ID. No global Pi model file is needed for these packet reviews. The legacy Linux harness still uses its own configuration. The dashboard and local spot checks stay on loopback.

1. Install Pi with `./install.sh`. Run `./trace nvidia-models` to query the public catalog without an API key, source or inference. Some IDs belong to specialized services and some chat deployments may be unavailable.
2. Save one `NVIDIA_API_KEY` entry in `~/.secrets` with a private editor. Run `chmod 600 "$HOME/.secrets"`. Trace reads only that entry without executing shell commands. An explicit `TRACE_NVIDIA_KEY_FILE` takes precedence, followed by `~/.config/nvidia/agent.env` when present, then `~/.secrets`. Use a regular file owned by your user. Keep keys out of inventories, commands and Git.
3. From a source checkout, preview the synthetic screen. Add `--live` to send only generated examples to NVIDIA. The default tests Inkling 2 Mini on up to eight requests. Review the account terms and quota before enabling inference.

```sh
.venv/bin/python -m scripts.nvidia_study
.venv/bin/python -m scripts.nvidia_study --live --output private/inkling-run
.venv/bin/python -m scripts.nvidia_study --report private/inkling-run
```

Repeat `--model vendor/id` to choose several supported profiles. Use `--all` for the 15-model screen (up to 120 calls) or `--no-thinking` for a separate three-model comparison (up to 24 calls). Use a fresh output directory each time. In **Models → Historical studies → NVIDIA Build** inspect the recorded trial separately from your project scores. A missing usage meter does not imply zero cost.

### Run one approved hosted review

Only use source approved for external processing. The CLI sends the review prompt, including source excerpts, paths and any enabled context, to `https://integrate.api.nvidia.com/v1/chat/completions`. It does not fall back to a different provider. Make a separate copy of the inventory in the same directory to preserve relative paths and replace the entire profile with this object.

```json
{"provider":"nvidia","model":"thinkingmachines/inkling-2-mini","effort":"low"}
```

Inkling accepts low, medium or high effort here. Trace defaults to low for Inkling. For other NVIDIA models omit `effort`. Use the exact ID from the catalog. The [Inkling reference](https://build.nvidia.com/thinkingmachines/inkling-2-mini/apireference) describes the reasoning hint and streaming usage. A high effort setting can consume the output budget before the answer arrives.

```sh
./trace --db private/nvidia.sqlite init --config private/nvidia.json
./trace --db private/nvidia.sqlite campaign --pass connected
./trace --db private/nvidia.sqlite campaign --pass connected --live --allow-hosted \
  --workers 1 --count 1 --seconds 90 --tokens 64000 --output-tokens 3072
./trace --db private/nvidia.sqlite scores
```

Pi is the default. To test the direct worker, add `--direct` to `campaign`, `sweep run`, `sweep challenge` or `leads run`. Use a fresh database for a campaign comparison. Findings Lab keeps Pi and direct calls separate on the same imported cases. For example, this **offline preview** assumes you have already imported a report in this database.

```sh
./trace --db private/nvidia.sqlite leads run --direct --mode blind \
  --sample 10 --count 1 --workers 1 --seconds 120 --tokens 64000 --output-tokens 4096
```

A live request requires both `--live` and `--allow-hosted`. The direct NVIDIA worker makes one non-streaming chat request with a short system message and the configured sampling settings. It has no tools, redirects, automatic retries or provider fallback. It needs Python and the NVIDIA key. Pi, Node and the OpenAI key are unnecessary for direct NVIDIA inference. The generated answer must have one assistant message, the requested model ID and a consistent usage meter. Some deployments may lack these fields or support only streaming. An incomplete answer earns no coverage. A missing usage meter pauses new calls. The ledger records reasoning as part of output when the provider supplies the breakdown. NVIDIA prices remain unknown.

Inspect the status, elapsed time and usage on one request before increasing the count. The direct API can be idle while an entire reply is generated. A timeout can still incur provider charges. Review findings independently. Cross-provider campaign checks are disabled.

## Optional OpenAI reviews from the CLI

On macOS and Linux, the CLI can send a tool-free packet to the OpenAI Responses endpoint with `store` set to `false`. This uses your account quota. Sweep requests include source, paths and assignment metadata. Assisted passes can include related code, operator facts and examples. The top-level deployment description is used in targeted investigations. Do not assume a sweep sends that description or revision IDs. Use only approved data. The dashboard cannot enable hosted inference.

Install Pi with `./install.sh`. Copy a reviewed inventory to `private/approved-openai.json` and replace its `profile` value with the following object. Keep the original inventory and use a separate database for the hosted run.

```json
{"provider":"openai","model":"gpt-4.1-mini-2025-04-14","effort":"default"}
```

Point `TRACE_OPENAI_KEY_FILE` at a regular file that you own, with owner-only permissions. The example uses an existing `$HOME/.secrets` file. Trace accepts a single raw project key or one `OPENAI_API_KEY=` or `OPEN_API_KEY=` assignment. Quotes around the value are optional. Trace does not execute the file. If the variable is unset, Trace looks for `.secret` in the kit root. Keep credentials out of Git, inventories and archives.

First pin the inventory and check the plan offline.

```sh
./trace --db private/hosted.sqlite init --config private/approved-openai.json
./trace --db private/hosted.sqlite sweep plan --pass behavior
```

The next command starts **one paid review**. Both `--live` and `--allow-hosted` are required. The output limit includes reasoning tokens. Use the same database and pass to inspect the result.

```sh
chmod 600 "$HOME/.secrets"
TRACE_OPENAI_KEY_FILE="$HOME/.secrets" ./trace --db private/hosted.sqlite sweep run \
  --pass behavior --live --allow-hosted --workers 1 --count 1 \
  --seconds 90 --tokens 64000 --output-tokens 1200
./trace --db private/hosted.sqlite sweep ledger --pass behavior --count 1
./trace --db private/hosted.sqlite sweep audit --pass behavior
```

The checked model list is in lab/engine.py under PACKET_MODELS. Pinned GPT-4o mini and GPT-4.1 mini use default effort. GPT-5.4 nano, GPT-5.6 Luna, GPT-6 Luna and GPT-6.1 Terra allow low, medium and high effort. Recheck access at the site. The benchmark used separate concise numeric tasks. Its profile scores do not establish how a model will perform under full enterprise prompts. Retain independent validation and keep candidate findings internal.

## Direct OpenAI sweeps and JavaScript evidence

For an explicitly approved OpenAI inventory, add `--direct` to a `sweep run`, `sweep challenge` or `campaign` command. The default remains Pi. This flag applies only to that command. The direct worker uses a single Responses API request, a short functional review prompt, `store: false`, no tools and no automatic retries. It needs the Python environment and key setup above. It can run from a manual installation without a local Pi runtime. The [NVIDIA worker](#nvidia-build-on-macos-and-linux) uses a separate endpoint and key. Direct requests do not use a local model or MCP. Model limits and the hosted allowlist are shared with Pi.

Use a **separate database** for comparisons. Resuming an existing pass with another worker continues pending regions and mixes workers in the model totals. The per-attempt ledger records `metrics.worker` as `direct` for direct requests. A missing meter stops admissions. Rejected, truncated or invalid answers stay incomplete. A direct packet already uses the short prompt, so it has no earlier conversation to compact and never drops source on overflow. The [paired worker and evidence study](../results/harness-study/README.md) includes timing, token counts, detection rates and false flags.

**Optional cross-file evidence.** For JavaScript and TypeScript projects, include the relevant implementation, caller, tests and runtime manifests in the inventory's explicit paths. Set top-level `"moduleEvidence": 1` next to `"repos"` and `"profile"`. This creates a distinct inventory generation. Existing inventories retain their original prompts. For example, an approved inventory can include these settings alongside its existing root and repository pins.

```json
{
  "moduleEvidence": 1,
  "profile": {"provider": "openai", "model": "gpt-6-luna", "effort": "low"}
}
```

The connected and behavior passes can include matching named relative imports, callers, definitions from the function outline, nearby `.test` and `.spec` examples and a Node runtime declaration. Only explicitly active files from the pinned revision can supply context. Trace skips ambiguous module paths. Shadowed names, dynamic imports, re-exports, compiler aliases and deployment wiring can still leave missing or misleading links. The 7,000-character supplementary source budget applies across all retrieved neighbors. These excerpts never earn coverage on the other files. Review the full inventory before enabling hosted inference, including tests and manifest content.

After preparing `private/approved-openai.json`, inspect the plan offline.

```sh
./trace --db private/direct.sqlite init --config private/approved-openai.json
./trace --db private/direct.sqlite sweep plan --pass connected
```

This command starts **one paid review** and then checks the ledger. Use the same owner-only key file as above.

```sh
TRACE_OPENAI_KEY_FILE="$HOME/.secrets" ./trace --db private/direct.sqlite sweep run \
  --pass connected --direct --live --allow-hosted --workers 1 --count 1 \
  --seconds 90 --tokens 64000 --output-tokens 1700
./trace --db private/direct.sqlite sweep ledger --pass connected --count 1
./trace --db private/direct.sqlite sweep audit --pass connected
```

For a paired test, use `scripts.harness_study` from the source checkout. It copies the database into memory and stores results in a separate private folder. A dry run prints the planned workload. The script compares stock Pi, Pi using fixed instructions, and the direct worker. With `--module-target repo/src/file.ts` it instead compares direct reviews with and without additional evidence for that file.

## Bounded campaigns and second reviews

For a low-cost first pass, try direct GPT-6 Luna at low effort on the approved inventory above. Start with `--pass connected` to include both source and link assignments. Leave off `--pass` for all three passes. Without `--direct`, discovery uses Pi. Second reviews are off by default.

**Preview without spending.** This prepares the queues and shows the count of eligible unchecked assignments. It assumes you initialized `private/direct.sqlite` above.

```sh
./trace --db private/direct.sqlite campaign --direct --pass connected \
  --count 20 --check-count 4 --check-worker pi --workers 2 \
  --seconds 300 --tokens 256000 --output-tokens 1700 --starts-per-minute 45
```

**Run one paid batch.** The example allows at most 20 attempts in total, including at most four advisory checks. It needs both Pi and the owner-only key file. Remove both `--check-count` and `--check-worker` for discovery alone.

```sh
TRACE_OPENAI_KEY_FILE="$HOME/.secrets" ./trace --db private/direct.sqlite campaign \
  --direct --pass connected --live --allow-hosted \
  --count 20 --check-count 4 --check-worker pi --workers 2 \
  --seconds 300 --tokens 256000 --output-tokens 1700 --starts-per-minute 45
./trace --db private/direct.sqlite scores
./trace --db private/direct.sqlite sweep audit --pass connected
./trace --db private/direct.sqlite sweep audit --pass connected --links
```

- Checks default to the discovery model and worker. For a Mini inventory, add `--check-model gpt-6-luna --check-effort low` to have Luna examine Mini's findings. Model overrides and the direct worker require an approved OpenAI inventory.
- Each check reviews one previously metered automatic assignment with at least one open finding. It receives all findings in order and wider context. Operator labels stay private. Manual submissions, fully decided assignments and previously attempted checks are skipped, including interrupted checks.
- The coordinator checks eligible backlog first, then runs discovery, optional `--recover-output` retries and any remaining checks. All stages share the start rate, token reservations, count, failure limit and deadline. If discovery fills the batch, the next invocation picks up unchecked flags first. Keep the check cap below the total count to leave room for discovery.
- Inspect `batch.rounds`, `batch.checks`, `batch.stop` and `unchecked` before resuming. Each invocation gets a new budget. A missing meter stops new admissions. Resolve accounting gaps before spending more. No background schedule is installed.
- In **Models → Second reviews**, compare the checker with later operator decisions. In **Results**, filter by the latest vote and open the evidence. Checks cannot close findings or increase coverage. The [campaign pilot](../results/harness-study/README.md#follow-up-campaign-pilot) shows why automatically hiding uncertain claims can lose real defects.

## Local spot checks

Use this queue when a larger model runs on a second machine and should see very little code. Keep discovery on the inexpensive worker. Run the spot checker **after** a campaign batch against the same database. Omit `--check-count` in that campaign. Full checks have separate limits and send much more context. No scheduler or hosted fallback is enabled.

### Connect a server

On macOS or Linux, use the port of a trusted local OpenAI-compatible server. If it runs on another computer, forward its port over SSH. This example maps port 8000 on the model host to port 18000 on the Trace machine. Replace `user@model-host` with your SSH destination. Keep the tunnel open while checking.

```sh
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:18000:127.0.0.1:8000 user@model-host
```

In another terminal, list available IDs. This sends a GET to `/v1/models` with no source. If your server omits this route, copy the ID from its configuration. Each server can name its DeepSeek or GLM deployment differently.

```sh
./trace spot-check --port 18000 --list-models
```

The checker sends one non-streaming `POST /v1/chat/completions` to `127.0.0.1` with no credentials, tools, redirects or retries. Use an endpoint that runs on site and accepts requests over this connection. Check its routing and retention. Trace expects the response to echo the requested model ID, return one assistant message with `finish_reason=stop`, and supply consistent `prompt_tokens`, `completion_tokens` and `total_tokens` in `usage`. A mismatched model or incomplete answer earns no vote. A model that spends the response on hidden reasoning may need a server profile with thinking disabled.

### Preview and run

Set `DB` to the campaign database. The first two commands read local data only. The preview can show a candidate before a slot is available. It contains source and must stay private. The live command rechecks eligibility and sends at most one request.

```sh
DB=private/enterprise/trace.sqlite
MODEL='replace-with-exact-server-id'
./trace --db "$DB" spot-check
./trace --db "$DB" spot-check --model "$MODEL" --preview
./trace --db "$DB" spot-check --model "$MODEL" --port 18000 --live
```

| Limit | What counts |
| --- | --- |
| 1 per 100 reviewed regions | Each distinct source chunk in the current inventory counts once across all passes. Only metered automatic clean or flagged answers count. Prior full source checks also use this allowance. |
| 2 per UTC day | Spot checks share a daily limit across all inventories and checker models in this database. Separate databases have separate budgets. |
| 1 claim per request | Open P1 claims come first. A P2 needs another open P1 or P2 on the same line in a different pass. Agreement on a line helps prioritize investigation and does not prove a bug. Link reviews, manual submissions, imported reports and closed claims are excluded. |
| 15 lines and 3,072 UTF-8 bytes | The entire serialized JSON body, including model ID and instructions, must fit. Trace trims surrounding lines inside the assigned chunk, then skips claims that still cannot fit intact with the cited line. No additional file names, neighboring files, sibling claims, operator notes or grades are attached. |
| 512 output tokens and 90 seconds | The checker requests a short verdict and reason. The server controls its own chat template, tokenization and enforcement of the output limit. |

A refused connection uses no slot. Trace records the reservation before sending source. An interruption spends the slot and the same path, file content and region will be skipped on later spot checks, even after a model change. Missing usage pauses this queue for the rest of the UTC day. Failures never trigger a wider retry. Check `stop`, `available`, `attempted` and the returned metrics before the next shift. A budgeted slot can stay unused when there are no qualifying claims.

Open **Models → Second reviews** for usage and operator agreement. In **Results**, inspect the cited claim, reason, bytes and line count. The first reviewer keeps discovery credit. Only the operator can confirm or dismiss a claim. Spot checks add no coverage. Use `./trace --db "$DB" sweep audit --pass connected` for connected checks and substitute the original pass for other checks. The audit rebuilds the limited packet from pinned source.

**Size comparison.** In a local replay of 47 previously flagged source assignments across six pilot databases, wide checks used 173,480 bytes and single-claim checks used 61,531 bytes (64.5% less). Both used the same Chat Completions envelope and placeholder model ID. The comparison selected the first highest-priority P1/P2 per assignment before quota and eligibility filters. It measures request size only. Test actual usage and accuracy on the deployed model with independent operator decisions.
