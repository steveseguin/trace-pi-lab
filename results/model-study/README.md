# Model selection for functional contract review

**Development decision, 17 December 2026.** Use Luna with medium effort as the reference for fast experiments. Keep Nemotron as the production candidate under development. For Qwen, test disabled thinking as a low-latency first pass and retain a second check for missed defects. No production model has qualified. The model ranking remains **INCONCLUSIVE** for autonomous enterprise discovery.

[Open the downloaded dashboard](index.html) · [Numerical summary](summary.json) · [Frozen design](design.json) · [Study guide](../../docs/TRANSFER-STUDY.md)

## What the models actually did

Each direct comparison contains four generated faulty contracts and their four working controls. A positive requires a legal integer input, the correct promised result and the correct observed final result for that input. Case selection and full causal reconstruction were outside this test. We supplied the relevant code and execution order. A clean verdict on a control is one correct answer, regardless of reasoning quality.

| Model and requested setting | Exact counterexamples | Valid controls cleared | Correct | Reported tokens | Median seconds |
|---|---:|---:|---:|---:|---:|
| gpt-6-luna · medium | 4/4 | 4/4 | 8/8 | 6,910 | 2.075 |
| qwen/qwen4-35b-a3b · thinking off, temperature 0.2 | 1/4 | 4/4 | 5/8 | 6,222 | 1.041 |
| nvidia/nemotron-3.5-lightning-30b-a3b · 2,048 reasoning budget | 2/4 | 2/4 | 4/8 | 18,836 | 15.974 |
| z-ai/glm-5.3-flash | unavailable | unavailable | — | unknown | — |
| DeepSeek | absent from the configured NVIDIA catalog | — | — | — | — |

Nemotron's row combines six metered responses from the paced comparison with two metered follow-ups. Its initial block stopped on HTTP 429. The paced block stopped at assignment seven on another 429. The supplement covered only the unmetered and unattempted assignments with the same selection. Both original blocks remain visible. The table excludes interrupted attempts and timing between jobs. It cannot support a formal head-to-head claim. GLM had two 70-second idle stops, one under each profile. No alternative model was substituted.

**Failure details.** Qwen missed both state-mapping defects and the billing defect. Nemotron missed billing, gave an incorrect example for the booking defect and raised two false alarms on valid mappings. The four paired families are related and tiny. The same developer generated the fixtures and checked the scoring logic. Public and generated tasks may be familiar to providers. No confidence or enterprise readiness claim is warranted.

## Profile selection

The first comparison was fixed in commit 679ca35. Calibration used settlement, returns, rebate and tariff. The comparison used billing, inventory, shipment and booking. Every Pi process received one generated packet, no tools and no previous session. The run allowed 6,144 output tokens, 90 seconds and a 70-second idle window. Source and operator databases stayed local. Two profiles alternated order. The selected profile maximized correct responses on four metered calibration assignments, then minimized false alarms and tokens. The script records the selection before sending comparison cases. Each direct profile changes prompt and inference settings together. It measures a bundle of settings. Isolating individual effects requires a crossed design.

| Family | Profile 0, concise prompt | Profile 1, trace and check boundaries | Selection |
|---|---|---|---|
| Luna | Low effort, 3/4, 3,530 tokens | Medium effort, 3/4, 3,524 tokens | Profile 1 by only six tokens |
| Nemotron | Budget 1,024, 1/4, 7,299 tokens | Budget 2,048, 2/4, 9,553 tokens | Profile 1 |
| Qwen | Provider defaults, 2/4, 10,219 tokens, one length stop | Thinking off, 2/4, 3,406 tokens | Profile 1 |
| GLM Flash | Low effort with cleared thinking | Thinking off | Neither eligible |

These are the best observed eligible settings within a small search. The requested provider fields, actual usage and prompt hashes are recorded. Providers may ignore individual fields. Qwen's disabled-thinking comparison reported zero reasoning tokens. The low and medium Luna scores tied on calibration. Additional effort has no established general benefit here.

## Test the contract separately from the code

Direct review missed the returns defect across both Luna and Nemotron profiles. We then gave Pi only a written requirement and eight inputs and asked it to predict required outputs. A bounded local calculator evaluated the same inputs through both implementations. This removes implementation values from the model's interpretation of the rule. A wrong rule can still trigger a false alarm. Preserve the table and have an independent reviewer check it before promotion.

Both models predicted 77 cents for two returned items. The adapter returned 74. The correct control returned 77. See [Nemotron's rule table](rules-nemotron-fixed/diagnostic-returns.json) and [Luna's rule table](rules-luna/tune-4-returns.json). This is a diagnostic on a previously exposed failure.

For Luna we crossed two prompts with low, medium and high effort. All six profiles matched all four calibration tables. The concise high-effort profile used the fewest calibration tokens at 2,196. It then got all 48 sampled outputs correct across archive, freight, packing, renewal, schedule and voucher. Comparing those six predicted tables with both versions found six exact differences and no control alarms using 3,176 reported tokens. Both versions shared a prediction, so these six calls cannot be equated with twelve independent reviews. They do not prove that high effort is optimal.

Nemotron's initial rule calibration was rate-limited. A separate run fixed the reasoning budget to its direct winner, reproduced the refund example and stopped at the first new rule on another rate limit. No estimate of rule transfer for Nemotron is available. Direct Luna review with the calculation table removed got the same four arithmetic comparison cases correct with 3,004 tokens. Adding calculated observations to a direct prompt has no demonstrated detection benefit here.

The local enterprise reviewer supports conditional numeric evidence for operator-declared paths. The separate prediction experiment uses generated rules and stays in the lab. It has no automatic authority to declare business requirements.

## Unhinted starting locations

The optional linked policy looks for complementary sender and reader or caller and implementation roles across repositories. It found 3,386 possible starts in the pinned historical inventory. On seeds 40721–40725, the first 100 packets per policy overlapped the four reference locations in 3/20 seed-location combinations for linked, 2/20 for targeted, 2/20 for uniform and 1/20 for imports. Across the first 1,000 starts per seed only targeted selected one reference directly. [Full replay](retrieval.json) includes the individual plans. These were known development references. Packet overlap cannot establish verified yield. Keep targeted as the default.

## Usage

Across 90 calls including one Luna probe, the local counters reported 91,713 tokens. Four Nemotron 429s and two GLM timeouts lacked usage counters. The total is a lower bound.

| Model | Attempts | Reported tokens |
|---|---:|---:|
| Luna | 51 | 34,884 |
| Nemotron | 21 | 36,982 |
| Qwen | 16 | 19,847 |
| GLM Flash | 2 | unknown |

Luna reported 27,734 input, 7,150 output and zero cache-read tokens. At assumed rates of $0.10 per million input and $0.50 per million output, that is about $0.00635. The supplied rates did not include column names. Actual billing was not checked. Reasoning tokens are already included in output. Adding this study to the [previous ledger](../transfer/README.md) gives a documented Nemotron lower bound of **4,986,106 tokens**.

## Reproduce offline

```sh
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m scripts.model_report | cmp - results/model-study/summary.json
.venv/bin/python -m scripts.model_dashboard | cmp - results/model-study/index.html
```

For historical replay, rebuild the pinned history database as described in the [previous results](../transfer/README.md) under private/transfer/history, then run `.venv/bin/python -m scripts.model_retrieval` in a disposable checkout. This writes a new retrieval report. All reports in this directory are development evidence.

New inference consumes quota. Use a fresh experiment directory by setting OUT in a separate research checkout and preserve the design and every previous attempt. Run `.venv/bin/python -m scripts.model_study luna --live --delay 1` for the direct study and `.venv/bin/python -m scripts.model_rules luna --live` for the independent table study. The Luna adapter expects a local, ignored, owner-only .secret file containing a single OpenAI project key. It sends only the configured packet to the official Responses endpoint through Pi. Other profiles use the existing NVIDIA configuration. Avoid overlapping NVIDIA blocks and record provider interruptions. Keep all credentials, real site inputs and account information out of Git.

The updated offline Linux kit was built from 5eb6ccd. The packaged loopback check and three dry linked starts replayed successfully. The kit excludes all research receipts and secrets.
