# Can test evidence improve Nemotron reviews?

**Promising on a narrow Java subset. Enterprise transfer remains INCONCLUSIVE.** The assisted reviewer found the cause and effect of 11 of 12 generated failures. The same model without the new evidence found eight. Only 12 of 11,712 exported source packets in a separate public-code installation received this evidence. The main limitation is the range of contracts Trace can recover and interpret.

[North star](../../NORTH-STAR.md) · [Setup and commands](../../docs/WORK-COMPUTER.md#recover-contracts-from-java-tests) · [Study protocol](protocol.md) · [Grading decisions](grades.json) · [All model findings](findings.csv)

## What the feature does

The local scanner deduplicates direct JUnit and Javadoc examples by class, method and input. It keeps every contributing source location and revision. Conflicting expected values stay unresolved. A bounded interpreter checks the return value of supported static Java operations, including calls through other active repositories, with Java integer semantics. The trace lists only executed returns. Adjacent input examples with different expected results form a [boundary report](boundaries.json). The tool makes no prediction for untested values.

With `--contracts` on prepare, the inventory pins the feature choice. Connected and behavioral reviews and their challenges can include the result and cited evidence. The general pass stays independent. No strong model is required. The scanner never runs application classes. A static difference requires a real reproduction and a check that the expected behavior is current.

## Matched model evaluation

Each workflow spans three production repositories plus a fourth containing two JUnit examples. The tests are identical on both sides of a pair. The [JDK 17 driver](../../scripts/obligation_fixtures.py) ran only the generated production classes, independently of the interpreter and JUnit. [All 48 JVM values](jvm.json) agreed with [static replay](replay.json), including the 24 ordinary controls. All 12 changed transactions produced a discrepancy, and the 12 unchanged counterparts matched.

A fresh Pi session reviewed the same entry region of each snapshot with and without additional evidence. The [frozen plan](plan.json) covers 48 initial calls to NVIDIA Nemotron 3.5 Lightning 30B A3B. The output allowance was 4,096 tokens with a 1,024 reasoning budget and one 8,192-output retry for incomplete answers. All 61 [attempts](attempts.jsonl.gz) were metered and matched the reconstructed prompts. There were nine format errors. Across both arms 13 first attempts needed retries and three remained incomplete.

| Outcome | Connected first | With evidence first | Connected after retry | With evidence after retry |
|---|---:|---:|---:|---:|
| Causal target hits / 12 | 5 | 9 | 8 | 11 |
| Exact outputs plus correct cause / 12 | 1 | 7 | 4 | 9 |
| Control alerts / 12 | 3 | 0 | 3 | 0 |
| Resolved clean controls / 12 | 8 | 6 | 8 | 9 |
| Unresolved controls / 12 | 1 | 6 | 1 | 3 |
| Reported tokens | 61,824 | 72,903 | 77,412 | 94,174 |

The additional evidence cost about 22% more tokens after retries. Total usage for the experiment was 171,586 Nemotron tokens. The assisted reviewer recovered four causes missed by the baseline, but lost the recovery workflow. It quoted the right expected and actual times and attributed the difference to the wrong loop behavior. The actual failure was using remainder instead of a delay cap. That report received no credit. [Review case-level outcomes and resource measurements](summary.json).

A separate internal reviewer graded all 27 claims with shuffled, masked arm identifiers before rejoining the scores. The grader had the target and reference outputs, and model wording could reveal an arm. Multiple claims on one transaction count once. The supplied entry point, small generated sample and deliberately supported arithmetic make this a targeted development comparison. No enterprise precision, autonomous recall or statistically reliable ranking follows from these counts. Zero observed control alerts includes three unresolved controls.

## Public source coverage

| Inventory | Scope | Distinct examples | Matched | Unsupported | Differences |
|---|---|---:|---:|---:|---:|
| [Java and tests](public.json) | 2,477 files, 711,197 lines | 67 | 44 | 23 | 0 |
| [Installed all-source kit](package.json) | 4,233 files, 1,119,319 lines | 67 | 39 | 28 | 0 |
| [Earlier large export](scale.json) | 113 projects, 60,818 files, 10,715,374 lines | 12 | 11 | 1 | 0 |

The first two inventories used the same pinned Commons Lang, Commons Numbers and Guava revisions. The first includes approved Java files outside Guava's separate Android tree. The installed all-source run also included Android, build files and other source. Duplicate Guava owners made five previously resolved IntMath examples ambiguous. Trace withheld those conclusions. The [extractor audit](assertions.md) explains other omissions, including nested classes, long arithmetic, custom fixtures and unresolved owners. All 12 neighboring-input pairs in the first inventory are recorded separately. An unsupported result is different from a test the extractor never recognized.

The scale run reused the earlier source export with each source tree visible for lab inspection. It had few test files. It took 12.22 seconds to scan contracts on an existing index, excluding the original index build and a second audit. The installed kit reproduced the ledger. No live model calls were made on these public inventories in this study. None of the three scans establishes that every operation satisfies its business requirements.

The Linux x86-64 kit at revision `8f1b72afe5c4` passed offline installation, independent ledger replay, partition checks and [Pi loopback resumption](loopback.json). The complete suite passed 230 tests, including 306 checks against compiled Java arithmetic. The installed kit exported all 11,712 connected source prompts. We checked their digests and found contract evidence in 12. The next coverage priorities are nested owners, wider primitive types, fixture data and pre-existing parameterized tests with independently checked conversions.

## Reproduce

From the repository root with the lab environment installed, run these commands. The first requires JDK 17. The second reconstructs the inventory pairs, prompts and metrics from archived receipts and grading decisions. Neither calls a model.

```sh
.venv/bin/python -m scripts.obligation_fixtures | diff -u results/obligations/jvm.json -
.venv/bin/python -m scripts.obligation_report
.venv/bin/python -m unittest tests.test_contracts tests.test_java_semantics tests.test_assertions tests.test_csv_assertions tests.test_obligation_fixtures
```

The public Java inventory used direct child Git checkouts named guava, lang and numbers under private/obligations/repos. Use the revisions in [package.json](package.json) with the [work computer guide](../../docs/WORK-COMPUTER.md). The broader export replay uses [obligation_scale.py](../../scripts/obligation_scale.py) and requires the original pinned public exports. The packaged checks use [obligation_package.py](../../scripts/obligation_package.py). Source trees and local databases are excluded from the archive.
