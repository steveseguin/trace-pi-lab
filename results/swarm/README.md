# Parallel review and model comparison

**17 December 2026 · Enterprise qualification remains INCONCLUSIVE.** Start a hosted development pilot with four workers and GPT-6 Luna at high effort. Keep an on-site provider for restricted code. The study sent only generated examples to OpenAI. No enterprise repository, credential or application source is included in the evidence. Production Nemotron has its own throughput and quality limits. The worker setting needs calibration against that endpoint.

[Offline dashboard](index.html) · [Worker operations](../../docs/WORKER-POOL.md) · [Summary and grades](summary.json) · [Frozen comparison](plan.json) · [Follow-up design](extension/plan.json)

## Review quality

After six transport probes, each model received four calibration contracts under two profiles. Each profile used a distinct instruction. Reasoning models also requested low and high effort respectively. Earlier mini models used default effort for both. The selection rule favored correct answers, then fewer false alarms, then fewer tokens. Calibration grades for profiles 0 and 1 appear below. Profile choice was locked in each model directory before the 20 comparison calls. Actual provider behavior may differ from requested settings.

| Model | Tuning correct / 4 | Effort | Exact defects / 10 | Controls cleared / 10 | False alarms / 10 controls | Incomplete | Tokens | Median seconds |
|---|---|---|---:|---:|---:|---:|---:|---:|
| GPT-6 Luna | 2, 4 | high | 10 | 10 | 0 | 0 | 18,106 | 2.67 |
| GPT-6.1 Terra | 3, 4 | high | 10 | 10 | 0 | 0 | 14,610 | 4.85 |
| GPT-5.6 Luna | 3, 3 | low | 10 | 9 | 1 | 0 | 15,524 | 2.79 |
| GPT-5.4 nano | 2, 3 | high | 10 | 8 | 1 | 1 | 41,240 | 7.01 |
| GPT-4.1 mini | 0, 1 | default | 1 | 3 | 7 | 0 | 13,304 | 1.59 |
| GPT-4o mini | 0, 1 | default | 2 | 0 | 10 | 0 | 13,409 | 1.78 |

Each defect needed one legal input and exact expected and observed final values. A wrong example received zero detection credit even if the model said bug. The false-positive denominator includes all ten valid controls. GPT-5.4 nano hit the 4,096 output limit on the valid shipment case and flagged the valid billing case. GPT-5.6 Luna flagged the valid booking mapping. Both earlier minis found the inventory issue. GPT-4o mini also found the shipment issue. Both struggled with distinguishing legitimate transformations from defects.

The ten primary contracts span unit rounding, inventory bounds, event mapping, retries, version sorting, zero overrides, local business dates, reservation cancellation and cursor pagination. The earlier eight mapping and arithmetic cases were reused from the development study. Six additional JavaScript contract pairs were checked against 6,012 executions of lab-written functions. Models never received the reference implementations. All packets supplied the relevant code, public contract and order of execution. Interpretation, selection and wording can favor particular models. These scores do not measure retrieval or unhinted discovery.

A separate challenge was fixed after observing the main results. It tested fractional fees on split transfers, byte counter rollover, replay after cache eviction and inclusive calendar intervals wrapping at month end. The two Lunas and Terra each produced four valid counterexamples and cleared four controls. The lab ran the generated JavaScript for every legal input to check these references. The extension is reported separately. Terra has shown no incremental detection benefit on these cases. Model choice should be revisited using unseen production-style workflows, equal budgets and independent witnesses.

Ten controls with no alarms still allow a one-sided 95% upper false-positive bound of about 26% under independent sampling. The controls are related, making that illustration optimistic. Even with independent controls and zero errors, 299 would be needed to put the corresponding bound below 1%. Additional evidence of instability came from repeated short scaling runs. Luna gave a wrong booking example at four workers and a false shipment alarm at eight. No causal link to concurrency has been established.

## Worker measurements

The Linux host exposed 12 logical CPUs and about 31 GiB RAM. Both sweeps used 1, 2, 4, 8, 8, 4, 2, 1 workers in that order. Throughput divides total starts by total elapsed time at a given concurrency. It includes Pi launch and response latency. There was no intentional pacing. One worker owns one isolated Pi process tree at a time.

| Hosted workers | Starts per minute | Completed per minute | Relative start rate | Peak pool PSS MiB | Worker peak PSS p95 MiB | CPU seconds per start | Mean cores incl. coordinator | Exact grades / 16 |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 15.44 | 14.47 | 1.00× | 133 | 134 | 0.67 | 0.26 | 15 |
| 2 | 24.72 | 24.72 | 1.60× | 236 | 124 | 0.68 | 0.44 | 16 |
| 4 | 56.82 | 56.82 | 3.68× | 437 | 125 | 0.71 | 0.86 | 15 |
| 8 | 46.91 | 46.91 | 3.04× | 765 | 115 | 0.89 | 0.95 | 15 |

Hosted measurements used a fixed eight-case batch and the selected GPT-6 Luna prompt through Pi. The final single-worker block recorded one timeout with no meter. All 64 scheduled calls were attempted. The original runner marked that block incomplete, and the report retains it with separate completion and start counts. Speedup refers to starts. Timing is exploratory. The batches are short, repeated and sensitive to provider latency.

The loopback sweep exercised the enterprise coordinator, a fresh ledger per batch and the same 16 start locations across 100 generated repositories with a simulated 750 ms endpoint. All 128 reviews replayed. At one, two, four and eight workers the measured rates were 46.67, 92.36, 180.15 and 307.99 starts per minute. Eight workers reached 6.60× and 756 MiB peak pool PSS. This isolates local overhead and queue behavior. It says nothing about model intelligence.

A separate [enterprise smoke run](smoke.json) performed four simultaneous hosted reviews of generated sources using the full enterprise prompt and ledger. All four replayed, using 20,350 total reported tokens, with individual times of 16.4–29.7 seconds. The result was two candidates and two uncertain verdicts with zero independently verified causes. The dashboard's smaller prompts are inappropriate for projecting full-site cost or delivery dates.

Worker PSS shares the memory of common pages proportionally. Worker peaks use 75 ms sampling. Simultaneous pool peaks use 90 ms sampling. CPU is sampled from Pi and its Bubblewrap ancestors via Linux process statistics. Coordinator CPU includes measurement overhead. The raw childCpuSeconds field from Python resource accounting can cover only the outer launcher in this sandbox. The report uses process-tree samples instead. Hardware used for remote inference is excluded.

## Retrieval and management

The generated inventory has 50 sender and consumer pairs sharing method names across repositories. Replaying the old weighting found the matching peer in 50/100 packets. Requiring complementary Java invocation and declaration roles for member bonuses put the correct peer first in all 100. This measures retrieval in an intentionally repetitive fixture. It does not imply 100% production linkage accuracy.

The new runner keeps SQLite access on one coordinator, reserves the combined budget before admission and preserves output order. Each worker receives an isolated source map. Failures and unmetered attempts stay in the ledger. See [worker controls and limitations](../../docs/WORKER-POOL.md) for pacing, memory, admission, pause, resume and model choice.

## Reproduction and accounting

The hosted ledger covers 6 probes, 48 calibration calls, 120 primary comparisons, 24 difficulty follow-ups, 64 scaling requests and 4 enterprise integration checks. **266 calls reported at least 267,793 tokens in aggregate.** One timeout has unknown usage. The four enterprise calls have 9,200 tokens included in provider totals but absent from the original component breakdown. Future receipts also collect the separate cache-write field. No bill or model-specific dollar amount was inferred. Local synthetic usage is excluded.

The main design is pinned at 999afde. The extension was frozen at e6f2f12. Keep the original directories immutable and use a separate checkout and output locations for new calls. These verification commands use the installed development dependencies and do not send model requests.

```sh
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m scripts.swarm_report | cmp - results/swarm/summary.json
.venv/bin/python -m scripts.swarm_view | cmp - results/swarm/index.html
.venv/bin/python -m scripts.swarm_scale private/new-loopback
```

The offline Linux x86-64 kit is built from decfb63adbf5. SHA-256 is `317642c1e32d664f189e349ddb1d44d2d0725f5312084b87f4d30ec754cdae97`. A fresh installation passed the local Pi check and ledger replay. This was one developer host.
