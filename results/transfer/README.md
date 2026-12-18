# Transfer development results · 17 December 2026

**INCONCLUSIVE for enterprise transfer.** No pilot configuration produced a correct final bug verdict on either generated fault. Selection exposed one of four historical locations in nearby context. No autonomous discovery has been independently confirmed in these experiments. Keep the development switches optional. No production recommendation follows from these runs.

Open [the standalone dashboard](index.html) locally to inspect all 26 attempts, or see [the numerical ledger](summary.json). The [study guide](../../docs/TRANSFER-STUDY.md) describes the protocol. The original acceptance targets and the twelve additional engineering targets still apply.

## What ran

| Work | Observed result | Limitation |
|---|---|---|
| Public Java scale | 113 repositories, 60,723 Java files, 10,663,565 physical Java lines. Cold build 252.59 seconds, peak RSS 546,884 KiB, SQLite 1,814,650,880 bytes. | Includes blanks, comments, templates and possible generated code. No verified count of production lines or common deployment. |
| Retrieval | 1,000 warm queries across four workers. Median 171 ms, p95 635 ms, p99 1.196 s. 613 packets spanned repositories and 741 contained possible calls. | All 1,000 had unknown bindings. No dependency precision or recall labels. |
| Knowledge | The optional local index found 135,277 candidate statements. No model calls. | Extraction only. There is no independent business-rule validation. |
| Historical retrieval | Separate snapshots of Flink, Hive, Kafka and Hadoop. 11,058 Java files and 1,846,077 physical lines. | No claim these four pins represent one deployment. |
| Historical candidate inventory | [Defects4J at the pinned revision](https://github.com/rjust/defects4j/tree/8c16da8230843cdc918eaf4ddb449637f02b83c6) supplied 854 active entries across 17 projects with trigger and source patch fingerprints. | Zero independently graded. Public projects may overlap training data or other splits. |
| Generated controls | 12 arithmetic rules, faulty and corrected versions, six variants each, 144 snapshots and 8,580 bounded reference inputs. All 432 sampled packets included the three participants. All 432 exact repeated mock investigations were skipped. | Correlated transformations. No evidence that the model reconstructed a chain, preserved detection or saved equivalent tokens in deployment. |
| Local kit | SHA-256 verified. Fresh home directory, offline install, Pi loopback, catalog, knowledge query, three replayed starts and three dry starts per study arm. | Same developer machine. No independent installation credit. |

Scale ran on Ubuntu 24.04, 12 logical CPUs and about 31 GiB RAM. Cold time begins with local exports present and includes source checks. It excludes downloads, installation, optional knowledge indexing and operator effort. The separate parse error counts were 179 and 12. Preserve these exclusions in coverage results. Two initial repositories had no eligible main-source files. See [pins](java-pins.json), [scale timing](java-scale.json), [historical pins](history-pins.json), [historical timing](history-scale.json), [candidate fingerprints](history.json) and [generated checks](checks.json).

The evaluator built all starts and packets before reading the four historical spans. Seed 40721 produced **zero direct starts in 1,000 draws per policy** for uniform, targeted and explicit imports. Of the first 100 packets per policy, only targeted packet 69 touched [the FLINK-13758 method](https://github.com/apache/flink/blob/65fbb3d0bb1a9cd8468e3fe6dbf2b2b952c421df/flink-clients/src/main/java/org/apache/flink/client/program/rest/RestClusterClient.java#L290-L292). Compare [original](exposure.json) and [imports](exposure-imports.json). No inference was performed on these sources. Reusing these locations to select the next policy would compromise future claims about transfer. Freeze a new holdout before comparing alternatives.

## Pi experiments

The generated pilot order was fixed before inference. Settlement and rebate were valid. Returns and tariff were faulty. The table shows model verdicts and transport outcomes before adjudication. A control flagged as a bug is a false alarm at the hypothesis stage. Blank attempts were never sent. These are repeated development controls, so pooling them as independent cases would exaggerate sample size.

| Block | Revision | Settlement | Rebate | Returns | Tariff | Known tokens |
|---|---|---|---|---|---|---:|
| Nemotron baseline | a6b3376 | clean | bug | HTTP 429 | — | 4,337 |
| Paced baseline | 57a2c3a | bug | bug | clean | uncertain | 10,212 |
| Nemotron with structural hints | 64b6f04 | clean | bug | format | HTTP 429 | 8,357 |
| Qwen initial | 64b6f04 | HTTP 400 | — | — | — | unknown |
| Qwen compatible | de8a5bb | clean | clean | length | length | 17,396 |
| GLM | 64b6f04 | idle | — | — | — | unknown |
| GLM lower effort | fb7dcce | idle | — | — | — | unknown |
| Nemotron with challenge | 6088607 | clean | clean | clean | format | 16,771 |
| Nemotron compact | 2851630 | clean | bug | format | uncertain | 8,479 |

Qwen rejected the reasoning budget parameter. Omitting it restored responses. Both faulty cases exhausted the 4,096 output limit. A separate request-format diagnostic returned HTTP 400 without a usage meter and is outside the 26 assignments. GLM did not complete within the 75 or 135 second idle windows. DeepSeek was absent from the configured provider catalog. No substitute was scored. Retain the interruptions and incomplete outputs.

The challenge corrected a rebate false alarm but incorrectly cleared a refund. For two returned items, the promise is 80 cents minus one 3-cent fee, or 77 cents. The adapter deducted the fee twice and returned 74. Both the hypothesis and the rebuttal contained arithmetic mistakes. The revised rule leaves both disputed cases uncertain on offline replay. It does not turn either into a verified finding. Original results remain unchanged. The shorter prompt saved 1,733 tokens relative to the paced baseline with no correct positive verdict. There is no demonstrated efficiency win.

Nemotron reported **48,156** tokens in 19 new attempts, with two missing meters. Added to [4,900,968 previously recorded](../../docs/ENTERPRISE-IMPROVEMENTS.md), the cumulative lower bound is **4,949,124**. Qwen reported 17,396 separately. Across all models the pilot recorded 65,552 tokens and five missing meters. Cached and reasoning subtotals are included once. No Luna calls were used. Provider billing totals remain unknown.

## Reproduction

These commands run locally in the research checkout. The replay of model disputes uses saved answers. It cannot reproduce stochastic inference.

```sh
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m scripts.transfer_checks | cmp - results/transfer/checks.json
.venv/bin/python -m scripts.transfer_report | cmp - results/transfer/summary.json
.venv/bin/python -m scripts.transfer_dashboard | cmp - results/transfer/index.html
```

To rebuild the public measurements from pinned GitHub sources, choose unused local paths with adequate disk space. The commands download source and never execute upstream projects.

```sh
mkdir -p private/replay
for name in history java
do
  .venv/bin/python -m scripts.transfer_inventory "private/replay/$name" --pins "results/transfer/$name-pins.json"
done
.venv/bin/python -m scripts.transfer_scale private/replay/history private/replay/history.json --count 100
.venv/bin/python -m scripts.transfer_scale private/replay/java private/replay/java.json
.venv/bin/python -m scripts.transfer_replay private/replay/history results/transfer/exposure.json | cmp - results/transfer/exposure-imports.json
.venv/bin/python -m lab.enterprise --db private/replay/java/catalog.sqlite knowledge --limit 1
git clone https://github.com/rjust/defects4j.git private/replay/d4j
git -C private/replay/d4j checkout --detach 8c16da8230843cdc918eaf4ddb449637f02b83c6
.venv/bin/python -m scripts.transfer_history private/replay/d4j private/replay/candidates.json
cmp private/replay/candidates.json results/transfer/history.json
```

The packaged kit is built from fc28b640a4e81b30a3067b11e103dae17f5e24a6. The archive SHA-256 is `0e6ee020941ad69ca300f1e610ea84601595e7b5413d2437785766633d27c28e`. The reviewer kit excludes the development grades and dashboard.

## Remaining acceptance work

The 2,800 fixed assignments and at least 75 autonomous replicates require independently curated families, witnesses, matched corrected controls, untouched transfer systems and four working model profiles. They have not run. Three unaided installations and an authorized enterprise shadow evaluation also remain open. The development work cannot establish the requested blind discovery rate, portability, initialization payoff, causal precision or production readiness. The most consequential observed failures are sparse historical coverage, incorrect model calculations and incomplete outputs.
