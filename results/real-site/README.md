# Packaged Trace on public Java code

**Enterprise transfer remains INCONCLUSIVE.** The application ran on public Java source and completed model-backed functional reviews. The trials found no independently verified new Flink defect. One documented defect was identified after a retrieval change. The model also raised a false alert on the corresponding fixed revision.

[Setup guide](../../docs/WORK-COMPUTER.md) · [Index measurements](index.json) · [Nemotron attempts and usage](nemotron.json) · [Public project pins](../transfer/java-pins.json)

## Three separate questions

1. Can the installed application ingest a large corpus? We used 113 pinned public projects with 60,723 Java files and 95 XML files. The Java files contain 10,663,565 physical lines including blanks, comments, some templates and generated sources. The projects do not represent one known deployment. All deployment bindings for this measurement were unknown.
2. Can the packaged runner choose work and invoke a real model on a large project? We used a separate [Apache Flink checkout](https://github.com/apache/flink/tree/11f4089a796a250746e1e00a8402ddf50a0a8856). Four autonomous starts were selected using the linked policy and seed 40721. No PR, file, issue or method was supplied. Repeating the same starts with focused review tests the effect of a development change. Four starts cover a tiny share of a project this size.
3. Can the model distinguish historical defects from fixed code? The kit separately reviewed two [Defects4J Commons Lang entries](https://github.com/rjust/defects4j/blob/8c16da8230843cdc918eaf4ddb449637f02b83c6/framework/projects/Lang/active-bugs.csv). It received the method location and an empty diff. The original failing input, the patch and the answer stayed outside the packet. The lab compiled each pinned upstream class with OpenJDK 17 and executed an external witness. These are targeted diagnoses of public cases, with possible training exposure.

## Installation and retrieval

The previous package used an overly broad directory filter. It dropped 39 committed Java sources in Flink's runtime package named generated. It also admitted five Maven templates and three documentation scripts. The new default preserves output-like package names inside src/main/java, excludes archetype resources and skips top-level docs. Both setup modes were exercised on Linux x86-64. A repeat setup refused to overwrite an existing inventory. The resulting Flink allowlist contained 9,823 files and 1,593,251 physical lines, including 9,608 Java files and 1,522,053 physical Java lines. The analyzer reported zero parse failures. The offline initialization used zero model tokens.

The old event regex matched the suffix of an exception constructor as a listener. This gave unrelated methods sharing an exception message high retrieval scores. The extractor now requires a complete action name. The optional focused mode prefers complementary calls and event roles and requires a citation in the selected operation. This can discard useful context when binding information is incomplete. Keep it optional.

The 113-project test ran on snapshots from the previous study. The earlier warm run reused an existing local database. The subsequent cold runs started with empty databases and rechecked file hashes. Reuse in a cold database denotes repeated content within that build. Runtime measurements include concurrent work on this host. RSS is process memory and excludes external inference. The 100 packets per run are a retrieval check with no live inference on this corpus.

## Live hosted comparison

Only pinned public excerpts were used in these development calls. The model was NVIDIA Nemotron 3.5 Lightning 30B A3B through Pi. The first development comparison and the historical trials together reported **82,447 tokens** across 16 metered attempts. The subsequent final build runs are counted separately below. One additional call received HTTP 429 with no meter. The unmetered call is preserved separately from its successful retry. Treat total usage as a lower bound.

| Flink mode | Tokens | Clean | Uncertain | Incomplete | Candidate alerts | Verified new causes |
|---|---:|---:|---:|---:|---:|---:|
| Original compact | 20,269 | 0 | 2 | 1 | 1 | 0 |
| Focused compact | 13,809 | 1 | 1 | 2 | 0 | 0 |

The P2 claim said that the temporary operator would fall through to an exception. The [cited branch](https://github.com/apache/flink/blob/11f4089a796a250746e1e00a8402ddf50a0a8856/flink-table/flink-table-planner/src/main/java/org/apache/flink/table/planner/plan/nodes/exec/serde/RexNodeJsonDeserializer.java#L576-L607) returns the operator when the temporary predicate is true. The report did not demonstrate a valid input reaching the claimed failure. This is a static refutation of that specific claim. No full Flink runtime was executed.

The focused run used 31.9% fewer reported tokens across the same four starts. Model calls were stochastic, pacing differed, and the extractor changed at the same time. Two replies contained JSON but failed the application's verdict validation. Neither counts as a clean decision. No conclusion about relative quality or general efficiency follows.

## Historical outcomes

| Upstream defect | Executable result before and after repair | Original compact | Focused compact |
|---|---|---|---|
| [LANG-677](https://github.com/apache/commons-lang/commit/3e5d5dc9c0a5047152eedb802bc008ce78b8de0c) | 04:00 and 16:00 on the same date compare equal before and unequal after | Missed the target and raised unrelated candidates on both versions | Found the 12-hour comparison error. Raised a false P2 on the repaired class after one rate-limited call |
| [LANG-662](https://github.com/apache/commons-lang/commit/2270d830fda743de1ce8a61e33b9542cb39a0f4b) | Reducing the minimum integer over 2 produced −2147483648/2 before and −1073741824/1 after | Invalid format on the defect and output limit on the repair | Incomplete on the defect and clean on the repair |

LANG-677 informed development. Focus reduced ten excerpts to one. A [second Java check](Witness.java) with [recorded results](java-witness.txt) reproduced the model's 01:30 versus 13:30 example on the old version. The fixed version correctly distinguished them, accepted identical leap-day inputs and rejected February 29 versus March 1. The proposed false alarm supplied different dates while claiming they were identical. LANG-662 was selected after implementing focused mode and exposed a remaining boundary arithmetic miss. Both cases are from the same family. Neither counts toward blind acceptance.

## Final kit checks

The final Linux x86-64 kit is `trace-enterprise-40d127c8c99d-linux-x86_64.tar.gz`. Its SHA-256 is `9c59538d7507105f632f77a16d1fc66c8f97159ef44d3b382d091d3f7e3e82d4`. Checksum verification and both setup modes passed. All 137 repository tests passed. The [two-worker loopback test](v4-loopback.json) used synthetic responses on 100 generated repositories. The optional Qwen download timed out repeatedly. No local Qwen quality claim follows from the transport test.

The final kit ingested 10 pinned Jackson repositories, including 1,361 Java files and 340,791 physical Java lines. Four autonomous Nemotron requests used 23,059 tokens. All four included multiple repositories, six distinct repositories across the batch. The result was two incomplete and two uncertain decisions, with zero candidate findings. Two replies failed output formatting, including one that was also marked uncertain by an evidence guard. The model received no runtime binding assumptions. The four attempts replayed against the ledger.

A separate final-build Flink run used seed 40722. All four new starts differed from the first four and all four replayed. Two were incomplete and two uncertain. These calls used 13,380 reported tokens. Across all 25 live Nemotron attempts on public code, 24 had meters, with **118,886 reported tokens** in total. The remaining HTTP 429 has unknown usage. No live site code was used.

The final cold build took **278.58 seconds** through generation of 100 focused prompts. Peak process RSS was 358,004 KiB (about 350 MiB). The SQLite database occupied 1,872,809,984 bytes. Parse failures fell from 179 to 47 on the same 60,818 files. No previously successful file regressed. Of 132 recovered files, 125 contained methods with recovery metadata and seven contained only declaration spans. The remaining failures include templates, malformed samples and unsupported syntax.

The final 100 starts covered 62 starting repositories. **82 packets crossed repository boundaries.** In [34 packets](imports.json) a Java file directly imported a type belonging to the other project as determined from the package and filename. This counts imports between the starting file and any included external file in either direction. The heuristic misses wildcard imports, runtime binding and transitive calls. An import alone cannot establish that a method invokes the adjacent code or that versions are compatible. Packet selection changed after reindexing. These counts are neither dependency precision nor recall. The [offline check](preview-check.json) correctly left all 100 unanswered prompts pending.

The final analyzer preserves type-use annotations in the original source and evidence. When the initial Java parser fails on markers before a varargs ellipsis, the analyzer retries with the marker temporarily blanked in a separate byte buffer. It accepts only an error-free parse with a spread parameter at the original offsets. Parser recovery does not verify the type contract or prove behavioral accuracy. On Flink the final build preserved all four focused prompts byte for byte.

The final package is intended for evaluation. Incomplete responses and missed defects remain material. A complete replay means that the source packet and ledger matched. It does not independently verify the model’s conclusions.

## Reproduce

Use the [work computer guide](../../docs/WORK-COMPUTER.md) and keep each run in its own private directory. The first Flink model run used kit dda3b044d2d1. Focused Nemotron runs and the fraction comparison used kit 18597f3f2d14. See the measurements below for the final kit. A live model can produce different answers.

```sh
git init checkouts/flink
git -C checkouts/flink fetch --depth=1 https://github.com/apache/flink.git 11f4089a796a250746e1e00a8402ddf50a0a8856
git -C checkouts/flink checkout --detach FETCH_HEAD
./setup.sh /absolute/path/to/checkouts --repo flink --model APPROVED_LOCAL_ID --port 8000
./trace onsite --count 4 --seed 40721 --focused
./trace batch --live --workers 1 --tokens 256000 --seconds 720
./trace verify --bundle private/pilot/live-report.json
```

From the research checkout, set KIT to the absolute installed directory. These examples exercise the public corpus and witnesses without model calls. They fetch the pinned public sources. The pair script checks each class digest before compiling. Use separate output directories for additional trials. Passing `--local-model MODEL_ID --port PORT` enables the local model. Only the explicit `--allow-hosted-nemotron` option sends the public pair to NVIDIA.

```sh
.venv/bin/python -m scripts.real_pair "$KIT" private/time-preview --focused
.venv/bin/python -m scripts.real_pair "$KIT" private/fraction-preview --case fraction --focused
.venv/bin/python -m scripts.transfer_inventory private/public --pins results/transfer/java-pins.json
.venv/bin/python - <<'PY'
import json
from pathlib import Path
path = Path("private/public/inventory.json")
data = json.loads(path.read_text())
assert len(data["repos"]) == 113
data["profile"] = {"provider": "local"}
data["deployment"] = "Unrelated public snapshots for retrieval measurement only. All runtime bindings unknown."
path.with_name("offline.json").write_text(json.dumps(data))
PY
"$KIT/trace" --db private/check.sqlite onsite --config private/public/offline.json --folder private/packets --count 100 --focused
.venv/bin/python -m scripts.real_links private/check.sqlite private/packets
```
