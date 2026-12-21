# Pi, direct API and cross-file evidence

[Open the interactive comparison](index.html) or choose **Models → Explore the studies → Pi vs direct API**. [Download the per-call measurements](measurements.csv). Recalculate the tables and paired timing intervals offline with `.venv/bin/python -m scripts.harness_report`.

**21 December 2026 · 666 metered calls · 798,566 tokens · estimated $0.1284–$0.1301.** Use GPT-6 Luna at low effort for the next pilot. For short independent packets, the direct worker saved time with nearly the same detection count. Keep Pi available for repeat reviews. The strongest accuracy improvement came from supplying a missing caller and test to Luna.

## Worker comparison

Each worker got the same 174 assignments. The first run used both models on six pinned Ninja regions three times and 24 generated JavaScript calculations once. The follow-up repeated both sets three more times for Luna after its first direct result was weaker. All calls had a 1,700-token output cap, including reasoning where applicable. We rotated the order of admissions across three workers. All reported times include networking and inference. The sum of concurrent worker times is larger than the elapsed batch time.

| Worker | Worker seconds | Median seconds | Tokens | Estimated USD | Incomplete |
|---|---:|---:|---:|---:|---:|
| Stock Pi 1.10.0 | 387.94 | 2.085 | 246,188 | 0.04219 | 3 |
| Fixed-prompt Pi | 418.27 | 2.101 | 181,506 | 0.02946 | 5 |
| Direct API | 351.84 | 1.776 | 182,111 | 0.03002–0.03059 | 0 |

**Holding the request fixed**, direct took 15.9% less worker time than Pi and won 141/174 pairs. The descriptive 95% bootstrap interval for the reduction was 11.5–20.1%. Both arms used the same short system prompt, removed Pi's session cache identifier and sent identical request bodies as checked by SHA-256. Pi's extension records a digest before the request. The direct worker hashes the bytes passed to the HTTPS client. Neither logs the request body. The direct worker used slightly more tokens in this comparison.

**Compared with stock Pi**, direct took 9.3% less worker time and used 26.0% fewer tokens. This comparison also changes the system instructions, per-session cache key and working-directory metadata. Most of the token savings were already present with fixed-prompt Pi. Cache state and model output length varied across requests. Resampling used 10,000 draws of the six Ninja regions and 24 calculations separately, keeping models and repetitions of each region together. The resulting intervals describe this workload. The two implementations of each calculation share a contract, and consecutive requests can share cache state.

### Faulty and working calculations

A detection requires a finding that identifies the planted mechanism. Any bug verdict on an exhaustively checked working calculation is a false flag. All attempts stay in the denominator, including uncertain or incomplete responses. These 12 related faults and 12 working counterparts cover 1,430 input evaluations in each set. Repetition measures consistency on the same inputs.

| Model | Worker | Detections | Working cases flagged | Working cases cleared |
|---|---|---:|---:|---:|
| Luna low | Stock Pi | 39/48 | 1/48 | 47/48 |
| Luna low | Fixed Pi | 36/48 | 0/48 | 47/48 |
| Luna low | Direct | 38/48 | 0/48 | 47/48 |
| GPT-4o mini | Stock Pi | 8/12 | 10/12 | 0/12 |
| GPT-4o mini | Fixed Pi | 6/12 | 8/12 | 2/12 |
| GPT-4o mini | Direct | 6/12 | 9/12 | 3/12 |

The initial Luna results in stock, fixed and direct order were 11, 11 and 8 detections out of 12. The repeat yielded 28, 25 and 30 out of 36. Differences changed direction. Even identical requests produced different answers. There is insufficient evidence of an accuracy advantage for either transport.

### Pinned Ninja code

We used the same five files and six connected regions as the [guide study](../guide-study/README.md). Repeated findings were grouped by mechanism. Grading used a shuffled export with model and worker hidden. A confirmed finding required a matching failure in the pinned code and a supported expected result. Dismissal required counterevidence. Unresolved assumptions remained open. The grading was performed by the same assistant running this study.

| Luna low, 36 calls per worker | Confirmed claims | Distinct causes | Previously known causes recovered | Estimated USD |
|---|---:|---:|---:|---:|
| Stock Pi | 8 | 3 | 1/4 | 0.01425 |
| Fixed Pi | 9 | 2 | 2/4 | 0.00825 |
| Direct | 9 | 2 | 2/4 | 0.00874–0.00898 |

All three workers identified the zero deletion count problem. Fixed Pi and direct also detected the listener removal issue when capture options change. Stock Pi surfaced two additional HTML conversion problems, one each in the first and repeat runs. None of Mini's claims were confirmed. The four known cases were the two above plus inline tag spacing and double entity decoding. This small set was studied previously. It cannot establish production recall.

**Helper-level reproductions** used Node on the pinned Stream Deck helper at `6578e86` and Chrome as a control. For an anchor with `title="1 > 0"` around the text `hello`, the helper produced `0">hello` while Chrome yielded `hello`. Replacing the greater-than sign with an equals sign made the outputs agree. For an image with unquoted `alt=Wave`, Chrome read `Wave`, while the helper returned empty text and rejected the message for display. Quoting the attribute preserved the label. The literal-text path preserved all inputs. Deployment frequency and device behaviour remain unknown.

## Separate context comparison

The direct worker received identical source assignments with and without additional JS/TS evidence. The inventory was identical within each pair. The extra excerpts came from explicitly pinned active files. No past claims, labels or generated notes were included.

| Model and workload | Without excerpts | With excerpts |
|---|---:|---:|
| Luna, seeded TypeScript detections | 0/12 | **10/12** |
| Luna, working controls flagged | 0/12 | 0/12 |
| Luna, working controls cleared | 5/12 | 12/12 |
| Luna, distinct Stream Deck causes | 0 | **2** |
| GPT-4o mini, seeded TypeScript detections | 0/12 | 1/12 |
| GPT-4o mini, working controls flagged | 2/12 | 7/12 |
| GPT-4o mini, working controls cleared | 10/12 | 2/12 |
| GPT-4o mini, distinct Stream Deck causes | 0 | 0 |

**96 generated calls.** The promise was deliberately placed in another file. Each paired assignment reviewed the calculation alone or with its caller and a midpoint test picked independently of the label. This tests retrieval under a known information gap. The example can expose a mismatch directly. Luna's uncertain answers fell from 15 to 2 across 24 calls per arm. Mini returned eight incomplete answers with excerpts. The failure guard stopped the study at 59 admissions after repeated copies of the example reply. We verified the receipts, raised the consecutive failure limit from three to six for the remaining 37 assignments and retained every failed attempt. No billed case was replaced.

**48 Stream Deck calls.** Both arms pinned three TypeScript source files, three related tests and the plugin manifest. Each model reviewed four affected regions three times per arm. With context, Luna recovered double entity decoding and the unquoted image label problem. A connection-state claim stayed open because the required behaviour within a continuing session was unclear. These are two distinct confirmed causes from 12 attempts. The same unquoted label issue also surfaced in the separate stock Pi comparison. For Luna the excerpts increased token use from 25,759 to 37,911. Use them selectively where another module defines the behaviour.

## Accounting and reproduction

The [CSV](measurements.csv) omits source, paths, answers, credentials and operator notes. Cause IDs group repeated confirmed reports. `mini` means `gpt-4o-mini-2024-07-18` at default effort, and `luna` means `gpt-6-luna` at low effort. `nanoUsd` uses the [recorded text rates](../../lab/enterprise/pricing.py). Early direct Luna receipts counted cache writes as fresh input. The lower estimate uses those values. The upper estimate charges every affected fresh input token at the write rate. The direct meter now reads `cache_write_tokens` separately, verified in a standalone live sweep. Total tokens were unaffected. The 666 calls exclude that additional 2,055-token smoke test.

To generate the control inventories offline, run from the checkout with Node and the project virtual environment installed.

```sh
.venv/bin/python -m scripts.guide_controls private/js-cases
.venv/bin/python -m scripts.module_controls private/ts-cases
.venv/bin/python -m scripts.harness_study run --db private/js-cases/study.sqlite \
  --config private/js-cases/luna.json --config private/js-cases/4o.json --limit 24
.venv/bin/python -m scripts.harness_study run --db private/ts-cases/study.sqlite \
  --config private/ts-cases/luna.json --config private/ts-cases/4o.json --limit 24 \
  --module-targets private/ts-cases/targets.json
```

The commands above only plan work. **Paid execution** requires the [approved key setup](../../docs/WORKER-POOL.md#optional-openai-reviews-from-the-cli). Append `--live --allow-hosted --output private/js-run --workers 3 --tokens 650000 --max-calls 144` to the JavaScript plan. For TypeScript use a new output folder, `--max-calls 96` and `--max-failures 6`. Plans use seed 9127, at most 90 starts per minute and 1,700 output tokens by default. The Luna-only repeat used `--seed 17291 --repeats 3 --max-calls 216` on the JavaScript set. Use a fresh output directory for each run. For application reviews use only an approved inventory and a database already pinned to those source revisions.

Audit and export the private claims offline. Review the trigger, actual and expected output against the independent reference. Fill in `state`, `evidence` and the same `cause` for each occurrence of a confirmed mechanism. Leave ambiguous claims open. Keep the output private.

```sh
.venv/bin/python -m scripts.harness_study audit --db private/js-cases/study.sqlite --output private/js-run
.venv/bin/python -m scripts.harness_study blind --db private/js-cases/study.sqlite \
  --output private/js-run --grades private/js-grades.json
.venv/bin/python -m scripts.harness_study score --db private/js-cases/study.sqlite \
  --output private/js-run --grades private/js-grades.json --truth private/js-cases/truth.json
```

Use `--truth` only for generated controls. The audit rebuilds assignments from the pinned snapshot and checks complete metering, order, limits and hashes. It does not independently re-grade decisions. The working database and coverage history remain unchanged.
