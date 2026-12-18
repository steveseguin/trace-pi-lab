# Deterministic functional checks for Trace

**Enterprise transfer remains INCONCLUSIVE.** The installed scanner found both previously missed defects among public projects without receiving a starting location. The development team knew those examples and designed support for the underlying operations. This is a regression and scale test. It gives no blind estimate of enterprise discovery rates.

The Linux x86-64 kit was built at `17ff538d645eae3fa70ac8b7bca595d6eb42810e`. Its archive SHA-256 is `74a70624a27774c1ef2190dc2c1832929ad5bbf187515de4e7ccda1f3ca4c2cc`. A fresh extraction passed checksum verification, installation, the [two-process loopback check](smoke.json) and [cross-repository CLI controls](packaged-controls.json). The Python suite passed 157 tests on the lab host. See the [work computer guide](../../docs/WORK-COMPUTER.md#check-java-behavior-before-inference).

## No starting hints

We made an isolated copy of the public source index, rechecked the pinned source digests and treated each selected revision as active for local calculations. Deployment relationships between projects are unknown. The 113 [public pins](pins.json) cover 60,818 files, with 47 parse failures. Of the 556,096 indexed operations, only a small fraction met the automatic checks' requirements.

| Run | Recognized checks | Fully sampled | Unsupported | Input evaluations | Methods with differences |
| --- | ---: | ---: | ---: | ---: | ---: |
| [First development scan](initial-scan.json) | 28 | 3 | 25 | 45 | 0 |
| [Packaged public scan](packaged-scan.json) | 44 | 8 | 36 | 78 | 0 |
| [Public scan with four controls](mixed.json) | 48 | 12 | 36 | 126 | 2 |

The later scanner handles focused windows beginning halfway through JavaDoc, some standard null checks, and literal examples from comments. The additional public checks include BooleanUtils, ArithmeticUtils and AbstractIndex. A zero difference count says nothing about untested code or the correctness of an inferred contract.

For the mixed run we added two historical Apache Commons Lang files and both fixed revisions as four separately pinned source entries. This makes 117 inventory entries covering 60,822 files. Rebuilding the map and refreshing the index took 37.87 seconds with 60,818 files reused. The installed scanner ran in 10.03 seconds on the prepared index, used zero model calls, and reported differences only on the two old revisions. It received no starting location, rule choice, examples or labels. The IDs in the report link back to a separate control manifest. The two historical defects are local to one library.

## Independent execution checks

The [lab comparison](differential.json) matched the compiled Java result for **776 of 776 inputs**. A separate Java process ran only lab-generated classes and isolated pure methods from the four hash-checked public source versions. The installed checker never runs the target repository.

- For LANG-677, the old comparison equated 03:17 and 15:17 on the same leap day. The UTC input pair had matching 12-hour values and era. The fixed method used the hour of day. One of nine pairs differed from the expected result before the fix, zero after.
- For LANG-662, the absolute value of the minimum signed int stays negative in Java. The old divisor routine returned 1 for a pair whose greatest common divisor was 2. Two of 15 pairs differed before the fix, zero after. Additional public API probes confirmed that the old fraction remained unreduced.
- The other 728 inputs cover 12 generated contracts, each with a valid implementation and a broken alternative. Each used three separate source projects plus a misleading same-named class. The checker followed explicit static calls and found at least one difference in every broken variant and none in the valid variants. Expected values came from the lab's existing reference functions. This tests propagation and calculations with supplied inputs. It cannot establish autonomous discovery, independent bug labels or transfer across 12 real application families.

## Live Nemotron comparison

[Four hosted reviews](nemotron.json) of public methods used 20,224 reported tokens in total. The same four pinned locations were used in the [previous comparison](../knowledge/README.md). No private enterprise source or premium model was used in this study.

| Method | Previous mapped verdict | New deterministic result | New model verdict |
| --- | --- | --- | --- |
| Time, old | Clean | Difference | Correct P2 candidate |
| Time, fixed | Uncertain | No difference on 9 pairs | Incomplete, invalid format |
| Divisor, old | Incomplete | Difference | Correct P2 candidate |
| Divisor, fixed | Incomplete | No difference on 15 pairs | Incomplete, ambiguous format |

The new model saw the interpreter's examples. Agreement is not independent confirmation. The Java executions provided the separate behavioral check. Both fixed replies remained incomplete. They cannot count toward precision or a clean-case pass. The model was sampled once per version and the examples influenced development. There is no statistically supported estimate of improvement.

## Reproduction

Run the Python commands in the lab checkout with its dependencies installed. KIT points to the extracted and installed kit. The pair runner downloads and compiles pinned public test fixtures. These lab commands belong outside the enterprise environment. Omit the hosted flag for the default offline model previews.

```sh
python -m unittest discover -s tests
python -m scripts.knowledge_smoke "$KIT"
python -m scripts.real_pair "$KIT" private/pairs/time --case time --mapped
python -m scripts.real_pair "$KIT" private/pairs/fraction --case fraction --mapped
python -m scripts.probe_validation private/pairs
```

To reproduce the mixed test, use a dedicated disposable database and the approved public offline export inventory corresponding to the recorded pins. The export itself is not redistributed. The test creates a temporary source copy, refreshes the database and changes its active generation. A cold database takes additional time to index.

```sh
python -m scripts.probe_mix "$KIT" private/mixed.sqlite public-export.json private/pairs
```

The highest-priority gap is coverage. Only eight public methods were fully sampled without supplied examples. Expand coverage using independently maintained examples and existing approved test vectors. Measure against fresh projects and retain every unsupported case and malformed answer. A wrong comment or an illegal sample can generate a spurious difference, so Trace keeps these as conditional evidence and never promotes them to independently verified findings.
