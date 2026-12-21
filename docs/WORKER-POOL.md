# Operating parallel Trace reviews

For full coverage, use [Processing in the dashboard](DASHBOARD.md#3-run-one-assignment) or [the campaign CLI](WORK-COMPUTER.md#run-all-three-passes). This guide covers separate targeted runs with additional sampling and memory options. Their results do not advance the six campaign queues.

The enterprise runner uses one coordinator for a pinned inventory. It chooses the next start, prepares a bounded evidence packet and launches an isolated, tool-free Pi process for each inference. Workers have separate sessions. Only the coordinator writes the SQLite ledger. Parallelism increases the number of independent reviews in flight. It does not supply additional votes on a finding.

## First run on a new deployment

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

Status reports completed and unresolved positions, reserved and reported tokens, outcomes, sampled CPU and peak worker memory. Look for `sampledCpuSeconds` and `maxWorkerRssMiB` on either platform. Linux also reports `maxWorkerPssMiB` when available. For these examples, launch `./trace --db private/site.sqlite serve --config private/site.json` and open [Targeted review](http://127.0.0.1:8732/advanced) for the worker, rate and memory settings. Select **Coverage**, choose a run under **Run history**, then choose **Status**. The full report contains source excerpts and stays private.

Pause stops new assignments and lets existing workers finish. Resume clears the pause. Repeat the identical command if the coordinator exited. The original wall deadline still applies. An outstanding reservation can mean a running process or an interrupted assignment. A crash, provider rejection or missing usage meter stops new admissions once detected. Other outstanding jobs drain and are recorded. Preserve the ledger and reconcile usage before starting a separate study. There is no automatic retry. Refreshing the inventory archives the old generation. Old packets cannot verify against the new generation. An exact memory hit references the previous result without another call.

## Capacity and model choice

The default is one worker. The runner accepts 1–32 workers. The estimate of 256 MiB per worker limits concurrency to floor(pool MiB / 256) and defaults to a 2,048 MiB pool. It limits admissions using an estimate. Use a cgroup or service limit for enforcement. Leave headroom for the coordinator, source index, file cache, operating system, and any local model. Trace samples about every 75 ms. macOS measures the native Node process. Linux measures the Bubblewrap process tree. Resident set size (RSS) counts shared pages in full, so adding worker peaks can overstate the memory needed. Linux proportional set size (PSS) divides shared memory across processes. Short peaks and CPU spent after the last sample may be missed. On systems without readable process metrics, values may be partial or missing.

On the development machine, four hosted GPT-6 Luna workers gave the highest rate for short numeric prompts. Two runs of eight starts per level cannot establish sustained production capacity. The separate four-worker enterprise smoke test used 20,350 tokens across four larger prompts. Its individual calls took about 16–30 seconds. Use representative packets from the deployment to measure the local distribution before extrapolating.

For a new site, run matched short batches with 1, 2, 4 and 8 workers. Repeat in reverse order. Use fresh ledgers for matched comparisons. Record timeouts and idle limits, peak memory, usage, exact counterexamples, control alarms and duplicate causes. Stop increasing concurrency once completed quality-adjusted work plateaus or the provider starts refusing work. Reassess after model, configuration or architecture changes.

Mac workers support local models only. On Linux, for approved OpenAI inference the pinned profile can contain the following object.

```json
{"provider":"openai","model":"gpt-6-luna","effort":"high"}
```

The CLI requires both `--live` and `--allow-hosted` for any hosted transmission. The web console cannot enable hosted inference. For OpenAI the runner reads one project key from the kit root's .secret file with owner-only permissions and uses the official Responses endpoint. Keep that file private and out of archives. This is optional. Local and NVIDIA configurations do not need an OpenAI credential.

The checked model list is in lab/engine.py under PACKET_MODELS. Pinned GPT-4o mini and GPT-4.1 mini use default effort. GPT-5.4 nano, GPT-5.6 Luna, GPT-6 Luna and GPT-6.1 Terra allow low, medium and high effort. Recheck access at the site. The benchmark used separate concise numeric tasks. Its profile scores do not establish how a model will perform under full enterprise prompts. Retain independent validation and keep candidate findings internal.
