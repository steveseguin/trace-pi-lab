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

## Follow-up campaign pilot

**Separate from the 666 calls above.** [Download 98 metered calls](campaign.csv) · 83,125 tokens · estimated $0.01548. This pilot tested the [bounded campaign command](../../docs/WORKER-POOL.md#bounded-campaigns-and-second-reviews). Direct discovery used the same 12 faulty and 12 working JavaScript calculations per model. The assistant running the pilot graded shuffled findings against the reference calculations with model names hidden. A detection required the right mechanism. All attempts count here, including missing and uncertain answers. The dashboard's control rates use only answered assignments.

| Direct discovery | Confirmed mechanisms | Working cases flagged | Claims confirmed / dismissed / open | Tokens | Estimated USD |
|---|---:|---:|---:|---:|---:|
| Luna low | 12/12 | 0/12 | 12 / 0 / 0 | 18,654 | 0.003910 |
| GPT-4o mini | 5/12 | 9/12 | 5 / 12 / 2 | 15,796 | 0.003372 |

Both models checked their own flagged assignments through Pi. Each contained one claim. For a paired comparison, we also gave Luna the exact 19 Mini reports through Pi. Source pins, original receipts, check prompt hashes and grades matched across the pair. We counted the 24 Mini discovery calls once. Check prompts excluded the grades.

| Reporter → checker | Calls | Backed confirmed | Backed false alarms on working code | Supported / disputed / uncertain / incomplete | Tokens | Estimated USD |
|---|---:|---:|---:|---:|---:|---:|
| Luna → Luna | 12 | 9/12 | No alarms | 9 / 0 / 3 / 0 | 12,645 | 0.002154 |
| Mini → Mini | 19 | 3/5 | 5/9 | 9 / 0 / 3 / 7 | 17,229 | 0.003053 |
| Mini → Luna | 19 | 3/5 | 0/9 | 6 / 5 / 8 / 0 | 18,801 | 0.002987 |

**Use a second review for triage.** On Mini's nine false alarms on working code, Luna disputed five and was uncertain on four. It also backed one dismissed claim on faulty code and both open claims. Requiring a supporting vote would hide two of Mini's five confirmed findings and three of Luna's twelve. Luna discovery alone cost less than Mini discovery with either set of checks. These are repeated small calculations. The results cannot establish field accuracy or an advantage from switching transports.

**Reproduction.** Use the JavaScript inventory generator above. Initialize a fresh database per profile. Run `campaign --pass connected --direct --check-count 24 --check-worker pi --count 48 --workers 3 --tokens 300000 --output-tokens 1700 --starts-per-minute 90` with the [paid-run flags](../../docs/WORKER-POOL.md#bounded-campaigns-and-second-reviews) only on an approved inventory. For a paired rerun, save a SQLite backup after discovery and before checks. Run the two checks on separate copies with discovery exhausted, setting `--check-model gpt-6-luna --check-effort low` on one copy. The pilot's three completed queues admitted zero calls on resume. In the CSV, `case` is the assignment ID. The same `decision` follows each finding through all checks. For checks, `bug` means support and `clean` means dispute. Verify the published pairs and totals offline with `.venv/bin/python -m unittest tests.test_harness_study.PublishedComparisonTests.test_campaign_pilot_pairs_and_costs`.

**Separate Ninja smoke test.** The connected pass used direct Luna low on nine pinned files and Pi Luna low on both flagged regions. It returned eight clean answers, two flags and one uncertain answer. The source audit verified all 11 review hashes and both check hashes. Accepted reviews covered 812 of 860 lines, leaving 48 unresolved. This measures static review coverage. The checker supported the previously reproduced zero-deletion bug in the circular buffer. The numeric HTML entity claim remained uncertain because the final display contract was unclear. These 13 calls used 30,454 tokens at an estimated $0.00537 and are outside both CSV files.
