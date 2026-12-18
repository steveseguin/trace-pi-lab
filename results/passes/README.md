# Twelve Luna passes and 88 historical regression pairs

**Enterprise transfer remains INCONCLUSIVE.** [Open the interactive results](index.html) or download the HTML file and open it locally. The dashboard separates first attempts from recovery and shows every nearby historical claim used for the internal assessment.

Across the two studies, 6,820 attempts covered 6,552 scheduled assignments. Pi returned 6,819 complete usage records for 23,721,872 tokens. With the isolated preflight the measured lower bound is 23,722,592 tokens. The two studies overlapped for part of the run. Together they took 19.6 minutes of wall time.

| Work | First attempts | Retries | Final incomplete | Final uncertain | Reported tokens |
|---|---:|---:|---:|---:|---:|
| Twelve repeated passes | 6,024 | 153 | 0 | 120 | 18,172,469 |
| Three historical passes | 528 | 115 | 4 | 0 | 5,549,403 |

## Practical takeaways

Use medium effort as the starting point for another controlled Luna trial. Give a separate high-effort review enough output space to finish. The high-effort configuration found eleven targets missed by medium, while medium found seven missed by high. Together they covered all 38 targets observed across settings. Low added none to that union. This is an exploratory comparison with a project-level sign-flip p-value of 0.5625 for medium versus high after recovery. There is insufficient evidence to rank them reliably.

A higher output allowance recovered many truncated reviews. We did not test a fresh 12,288-token allowance on every assignment. Retrying after a failure also gives the model a second chance. The effect of the larger allowance alone remains unknown. Repeating the same inputs still missed 50 targets. Testing context from actual callers, downstream consumers and configuration against new projects would address a different source of failures.

The twelve proposed cross-repository links received 144 reviews across settings, with 104 clean, 39 uncertain and one candidate. The candidate concerns an inclusive maximum timestamp in Calcite converted into a Joda-Time interval. The reachability of this boundary through an actual query remains unverified. The link results do not measure enterprise cross-service recall.

One provider response had no usage meter. The local median worker used 1.09 CPU seconds per request and the 95th percentile of per-request peak proportional memory was 103.62 MiB. These numbers measure local client overhead only.

## What repeated review recovered

Across the 417 regions of four project inventories, 146 had both a clean and a bug verdict. 223 received a clean verdict in every setting. At least one setting flagged 176 regions. Findings remain candidates until separate verification.

A descriptive check tracks eight already known functional behaviors. Six came from the [previous Java reproductions](../whole/README.md) on two projects and two from historical Commons Lang revisions. The first six were selected from earlier Luna successes, which biases this small panel toward rediscovery. These results are for the same eight behaviors. They cannot estimate recall on unknown code.

| Number of different settings | Mean distinct known behaviors out of 8 | Mean distinct project regions flagged |
|---:|---:|---:|
| 1 | 5.33 | 84.17 |
| 2 | 6.76 | 108.91 |
| 3 | 7.40 | 124.17 |
| 4 | 7.71 | 135.15 |
| 6 | 7.96 | 150.45 |
| 8 | 8.00 | 161.13 |
| 10 | 8.00 | 169.35 |
| 12 | 8.00 | 176.00 |

This averages over all subsets of settings of each size, after incomplete retries. It gives each order the same weight. The counts cover different denominators. A reproducible behavior can span several review regions. The mixed-separator observation is additionally tracked in [the case map](reproduced.json) and excluded from the eight.

| Reproduced behavior | Passes detecting it on first attempt | After recovery |
|---|---:|---:|
| UTF-16 output corruption | 4 | 5 |
| Consecutive carriage returns | 8 | 9 |
| Negative write length | 7 | 8 |
| Missing stream completion after unchecked close failure | 9 | 9 |
| Wrapped listener exception | 12 | 12 |
| Null delegate hashCode | 4 | 4 |
| Time equality across AM and PM | 12 | 12 |
| Minimum integer fraction reduction | 4 | 5 |
| Mixed bulk separators, supplemental | 2 | 2 |

## Historical outcomes

| Effort | Initial hits / 88 | First attempts truncated / 176 | Hits after recovery / 88 | Matching claims on fixes / 88 | Total reported tokens |
|---|---:|---:|---:|---:|---:|
| low | 19 | 0 | 19 | 0 | 1,049,986 |
| medium | 26 | 12 | 27 | 0 | 1,522,992 |
| high | 15 | 94 | 31 | 0 | 2,976,425 |

The union across all three settings found 33 targets before retries and 38 after retries. All three found 16 of the same targets. 50 remained undetected. The [case-by-case scores](historical-scores.csv) show how much each setting adds.

## Generated comparisons

| Effort | Exact faulty examples / 48 | Correct controls / 48 | False alarms | Wrong examples |
|---|---:|---:|---:|---:|
| low | 40 | 45 | 3 | 2 |
| medium | 43 | 45 | 3 | 2 |
| high | 43 | 45 | 3 | 1 |

Each denominator of 48 repeats the same twelve underlying cases four times. It provides a check of consistency under varying instructions and repeats. A wrong example lacks an exact counterexample even though the model called the faulty variant buggy.

## How to read the numbers

The study measures end-to-end performance under a constrained output budget. Every assignment ran in a fresh Pi process with one turn and no agent tools. All hosted calls used public or generated code. Protected enterprise source was unavailable. The [protocol](protocol.md) and two plans predate their respective study calls. The retry amendment was made during collection after observing truncated responses. We did not replace failed first attempts or discard inconvenient results.

The [matrix](plan.json) crosses three effort levels, two context sizes and two instruction sets. Each of twelve passes contains all 502 assignments. The runner shuffled assignment order across passes. A pass is a complete configuration over the same inventory. Asking the same model again is a repeated measurement on the same code.

| Source | Regions or cases per pass | Scope |
|---|---:|---|
| Commons Exec | 174 | 125 approved files and 11,894 lines |
| Maven Clean Plugin | 86 | 75 approved files and 4,206 lines |
| Joda-Money | 78 | 25 exported Java files and 7,970 lines |
| Commons CSV | 79 | 14 exported Java files and 8,635 lines |
| Calcite to Joda-Time | 12 | Every previously proposed link in the pair |
| Commons Lang | 49 | All regions in faulty and corrected DateUtils and Fraction files |
| Generated Java | 24 | Twelve contracts with faulty and valid variants |

For the first two projects use the [previous inventory and exclusion lists](../whole/README.md). The next two projects are [pinned Java exports](../probes/pins.json). The 417 regions across the four inventories cover 239 files and 32,705 lines. Repeating the inventory cannot increase the unique line count. The larger 10.7M-line index has only partial inference coverage.

The generated comparisons use a separate arithmetic reference and actual Java results for all 1,430 valid inputs across 24 variants. Only an exact legal example can earn positive credit. We kept both repeats for the context factor because the full generated sources already fit the standard prompt. The test suite has one ambiguous wording about a fee per return. We retained the original calculation and did not remove the case.

### Historical assessment

The [historical plan](history-plan.json) contains 88 pairs across 11 projects. Each of three effort settings saw the full file for both versions, in separate sessions. Defects4J provides the [pinned regression catalog](../transfer/history.json), tests and source patches. We verified both Git blob prefixes from each patch, and stored SHA-256 digests of the actual inputs. No fix, failure description or target location was supplied with the source. Selecting the affected file makes this an easier task than autonomous discovery across an unfamiliar enterprise.

For these pairs we checked [target descriptions](targets.tsv) against the historical triggers and changes. The internal evaluator compared cited reports within three lines of a change against the target mechanism and effect. This can miss good reports anchored further away. The evaluator had access to the outputs while writing target summaries. The [review ledger](review.json) preserves every nearby report ID and the credited subset. For example, integer overflow on large distances does not reproduce Math57's loss of small fractional distances. The dashboard exposes the nearby findings for manual regrading.

The original Defects4J tests were not executed in this run. The corrected file is a control only for its associated regression, and unrelated flags on it do not establish a false positive. The labels are public and may appear in training data. There is no independent assessment of overall precision, severity or novel discoveries. The paired comparisons in [comparison.json](comparison.json) use exploratory two-sided sign flips grouped by project. They involve only eleven projects and multiple comparisons. They cannot establish model superiority in enterprise deployment.

### Replaying the results

Use the research checkout with its Python requirements installed. These commands perform no hosted inference.

```sh
.venv/bin/python -m scripts.pass_report --replay
.venv/bin/python -m scripts.pass_analysis
.venv/bin/python -m scripts.pass_view
.venv/bin/python -m unittest tests.test_pass_study
```

The compressed ledgers retain validated responses, prompt hashes, retry numbers, elapsed time, memory samples and usage. They omit raw prompts and model reasoning. Use the original lab's pinned SQLite snapshots and downloaded Java blobs with `scripts.pass_analysis --verify-prompts` to recompute every prompt and check Pi's observed hash. Historical source reconstruction uses the pinned Defects4J checkout in `private/transfer/d4j` and `python -m scripts.pass_history --fetch`. A new live study requires explicit hosted opt-in and fresh local ledgers. The historical build verifies the frozen input manifest before sending prompts.

The first study used up to 64 concurrent workers and the historical test used up to 16 alongside it. The recovery launcher requested 40 workers per study. Resource samples measure local Pi clients and exclude hosted inference, model weights and local serving overhead. Metered usage includes input, output and cache tokens. Reasoning tokens are included in output. We cannot read provider invoices. The [preflight](preflight.json) is accounted for separately.
