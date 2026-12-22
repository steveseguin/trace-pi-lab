# Inkling and Luna on historical Ninja bugs

[Explore every comparison offline](index.html) · [Download the anonymized ledger](calls.csv) · **Models → Explore the studies → Inkling vs Luna**

**Use GPT-6 Luna low for discovery on this evidence.** Give it a short, reviewed description when behavior depends on an external contract. For an NVIDIA-backed queue, try direct Inkling 2 Mini low to check existing reports, with a quality gate before acting on any verdict. Both options require approval for hosted source. No production default changed.

The most useful investment in this sample was context. On normal chunks, direct Luna went from 2 to 12 of 14 targets with operator notes. The model cost per recovered target dropped from $0.00777 to $0.00133, about 83%. Preparing and maintaining the notes costs extra. The first ten descriptions were informed by earlier results. The four later descriptions were frozen before testing those examples. All results are single attempts on selected historical cases.

## Blind discovery on normal chunks

Each row covers 14 known bugs and 14 corresponding fixes. The reviewer saw the original sweep partition containing the citation, capped at 120 lines and 6,000 characters. Files were masked and renumbered. The benchmark omits unnumbered neighbors, cross-file retrieval and unrelated files. This measures discovery near a known problem. A full repository scan may perform differently.

| Worker and evidence | Found | Repeated on fix | Other flag on fix | Valid replies | Tokens | Est. USD | Median call |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct Luna, source only | 2/14 | 0/14 | 5/14 | 28/28 | 69,227 | 0.015547 | 5.3 s |
| Direct Luna, notes | 12/14 | 1/14 | 8/14 | 28/28 | 71,381 | 0.015905 | 5.1 s |
| Direct Inkling, notes | 9/14 | 1/14 | 7/14 | 25/28 | 131,602 | Unknown | 28.6 s |
| Pi Inkling, notes | 9/14 | 1/14 | 7/14 | 22/28 | ≥134,698 | Unknown | 27.6 s |

Luna used 1,800 output tokens as its cap. Inkling used 4,096. With notes, Luna recovered 8/10 initial and 4/4 later targets. Each Inkling worker recovered 6/10 and 3/4. Both missed the same two cases Luna missed, the value-only route and RTMP default port. Running both models on every chunk would have added no target hits to Luna in this sample. A better next test is targeted caller and protocol evidence around those misses.

**One false flag per model and worker** means one repeated allegation out of 14 fixed controls in each assisted row. Luna repeated the stale-save allegation. Both Inkling workers repeated the acknowledgement allegation. A different issue on a fixed version is additional triage work. Its truth is unknown until separately checked. Some replies flagged a cut-off function as a parse error. Others raised genuine concerns. [Three follow-up checks](../ninja-history/README.md#check-unrelated-flags-independently) reproduced an additional timer problem, rejected disabled-column claims and checked a browser selector. These checks were chosen after seeing the flags.

## Short excerpts and output limits

These are deliberately selected functions or ranges used by the regression probes. Only the last two rows have the same model, user prompts and increased output cap. Pi uses its own system prompt and a streaming transport. The direct worker uses a shorter system prompt and a non-streaming NVIDIA endpoint. This comparison cannot attribute the change to one of those factors.

| Reviewer | Notes | Output cap | Found | Repeated on fix | Other flag on fix | Valid replies | Tokens | Est. USD | Median call |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Pi Luna | Off | 1,800 | 2/14 | 0/14 | 5/14 | 28/28 | 50,231 | 0.010963 | 4.3 s |
| Pi Inkling | Off | 1,800 | 0/14 | 0/14 | 3/14 | 13/28 | ≥76,761 | Unknown | 13.7 s |
| Pi Luna | On | 1,800 | 14/14 | 0/14 | 5/14 | 28/28 | 51,992 | 0.011145 | 3.8 s |
| Pi Inkling | On | 1,800 | 8/14 | 0/14 | 4/14 | 18/28 | ≥80,059 | Unknown | 12.1 s |
| Pi Inkling | On | 4,096 | 10/14 | 1/14 | 7/14 | 24/28 | ≥87,198 | Unknown | 15.4 s |
| Direct Inkling | On | 4,096 | 13/14 | 1/14 | 6/14 | 27/28 | 82,647 | Unknown | 20.0 s |

Direct Inkling identified the general local-time parsing mechanism in both excerpt and chunk trials. One example lacked the date and the other omitted the AM/PM marker from the original probe. A stricter requirement for a full matching example would drop those results to 12/14 and 8/14 respectively. Explicitly different triggers such as a bug confined to labels without AM/PM received no credit. Causes were graded for identification. Sample arithmetic, other claims and proposed fixes still require review.

## Checking a report with the claim visible

Each reviewer saw the same short excerpts, allegation and operator notes with an output cap of 1,800. Each eligible case and revision received one independent call.

| Reviewer | True supported | Fixed refuted | False flags | Uncertain | Failed | Tokens | Est. USD | Median call |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Pi Luna | 13/14 | 9/14 | 0/14 | 6/28 | 0/28 | 39,339 | 0.007598 | 2.9 s |
| Direct Inkling | 13/14 | 12/14 | 0/14 | 3/28 | 0/28 | 46,338 | Unknown | 8.0 s |
| Pi Inkling | 7/14 | 7/14 | 0/14 | 3/28 | 11/28 | 53,224 | Unknown | 6.0 s |

Direct Inkling and Pi Luna both abstained on the same true stale-save claim. Direct Inkling also abstained on the fixed stale-save and acknowledgement examples. Agreement alone is insufficient evidence to close a report. Require reproduction or independent review. A backlog comparison measures only the supplied claims and cannot detect omissions in that backlog.

## Accounting and interpretation

- **21 December 2026, macOS arm64.** 396 calls, 345 valid replies including abstentions, 51 failed attempts. 390 calls reported 1,039,002 tokens. Six unmetered attempts remain in the denominator. All 152 OpenAI calls together cost an estimated $0.064940 using the recorded rates. All 244 NVIDIA prices are unknown. The operational cost of hosted credits, maintenance and human review is excluded.
- On 92 matched Inkling calls per worker, direct returned 88 valid answers and Pi returned 70. Direct used 277,092 tokens. Pi reported at least 294,866 across 88 metered calls. The matched set includes the 4,096-cap discovery runs and the 1,800-cap verifications, including the TSV controls. It excludes the first lower-cap Pi-only Inkling discovery trials. Direct improved completion here and had a slightly higher median latency, 15.7 s versus 14.5 s. Rates and queue conditions can vary.
- The 396 calls recorded zero context overflows or compactions. Of 47 Pi Inkling failures across all settings, 24 hit the output cap, 14 returned an empty final answer, three had invalid format and six lacked complete usage. Three direct Inkling answers hit the cap and one failed validation. Output truncation is separate from context exhaustion. No failure was replaced. After a batch stopped, untouched cases were continued in a separate bounded batch.
- The two TSV causes share one blind request per revision. They received no operator notes and appear under **2 TSV controls**. The ledger has 416 grades. Count a shared `call` value once for usage, timing and cost. Blank amounts mean unknown. Reasoning is part of output. Excluding these controls gives the 14 paired targets in the tables. Across all 96 verifications, including TSV, 36 supported votes and 33 refutations matched the independent labels. The rest abstained or failed.
- The original [historical fixtures](../ninja-history/README.md) use four Ninja projects. Pinned Node probes verified both versions. No private archived scanner reports were included. The same operator note accompanied both versions. A location hint about where the leaderboard excerpt ends was removed for full chunks. Blind runs excluded claims, reproducers, named causes, labels and the partner revision. User-prompt digests matched within each condition. An AI evaluator graded shuffled flags without reviewer labels. Wording and source length can reveal the setting. These are model-assisted classifications, with no independent human grading.
- The [boolean evidence trial](../boolean-context/README.md) and a tiny NVIDIA connectivity probe are separate from these 396 reviews. No larger-model validation was used.

## Recheck the results

Run `.venv/bin/python -m scripts.inkling_report` from the repository root to audit the public CSV and its embedded copy. The HTML runs offline. It has no external assets or inference requests.

To reconstruct a panel locally, follow the [preparation and grading steps](../ninja-history/README.md#method-and-accounting). Use a new directory for every preparation. Omit `--prior`. Each second directory below adds `--holdout`. Use the same directory for its listed blind and verification passes. Pi is the default, while direct calls require `--direct`.

| Directories | Preparation flags | Work |
| --- | --- | --- |
| `source`, `fresh` | None | Blind Pi Luna and Inkling, 1,800 |
| `facts`, `assisted` | `--facts` | Blind and verify Pi Luna and Inkling, 1,800 |
| `extended`, `extended4` | `--facts` | Blind Pi Inkling, 4,096 |
| `plain`, `plain4` | `--facts` | Direct Inkling, blind 4,096 and verify 1,800 |
| `regions`, `regions4` | `--regions` | Blind direct Luna, 1,800 |
| `noted`, `noted4` | `--regions --facts` | Blind direct Luna 1,800, Pi and direct Inkling 4,096 |

Run the offline preview first. See the [hosted worker guide](../../docs/WORKER-POOL.md#nvidia-build-on-macos-and-linux) for credentials and approval, and [Findings Lab](../../docs/FINDINGS.md#run-a-controlled-comparison) for bounded comparisons. Use only source cleared for each provider. Provider availability and stochastic answers can change. Once every case has a grade, `.venv/bin/python -m scripts.inkling_report --from-private PATH` checks the completed databases against this published snapshot. Add `--write` only to intentionally replace the public CSV and offline copy in a new study checkout.
