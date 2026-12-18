# Whole-project Luna study

**Enterprise transfer remains INCONCLUSIVE.** This development study tests whether Trace can put every approved source region in front of a model, track gaps and make findings reproducible. An accepted review requires a response citing a line in the assigned region. It cannot establish which statements the model understood or which runtime paths it exercised.

## Measured scope

| Public snapshot | Approved files | Lines | Regions with accepted answers | Candidate reports | Metered calls | Tokens |
|---|---:|---:|---:|---:|---:|---:|
| [Commons Exec](exec-final.json) | 125 | 11,894 | 174/174 | 61 | 271 | 632,050 |
| [Maven Clean Plugin](second-final.json) | 75 | 4,206 | 86/86 | 16 | 102 | 193,875 |
| [Calcite and Joda-Time](links-final.json) | 2,410 | 605,002 | 12/12 proposed links only | 0 | 22 | 38,925 |
| [Paired Java experiment](measured.json) including four pilot calls | | | 48 measured responses | | 52 | 34,914 |
| **Total** | | | | | **447** | **899,764** |

[Usage by stage](usage.json) includes follow-ups, malformed responses, wider-context checks and the pilot. Pi reported 142,243 input, 497,983 cache-write, zero cache-read and 259,538 output tokens. The 224,778 reasoning tokens are part of output. These are runner measurements for this study with gpt-6-luna at medium effort. Actual invoice charges were unavailable.

Trace partitioned the two full inventories into 260 regions. After retries, 256 had answers without operator-selected context. Four received additional evidence. The audit recomputes the partition against the indexed snapshot and checks prompt hashes for all attempts. Standalone Markdown and several other path types were outside scope. Inspect the lists of [25 Exec exclusions](ingest.json) and [75 plugin exclusions](second-init.json), including test data, binaries and some hidden configuration. Comments and documentation inside approved files can still produce reports.

- [Commons Exec at 87c5a19](https://github.com/apache/commons-exec/tree/87c5a1900454c7dbb6774041d0c12f9cf52da9ae) used four workers. [Round one](round1.json) produced 132 accepted answers, 40 incomplete and two uncertain. Making response fields explicit and retrying all 42 gaps brought the count to [167](round2.json). Adding an explicit example for clean answers and retrying seven brought it to [172](round3.json). The final two received [selected build and test context](followups.json). Current automatic retry leaves uncertainty for evidence-based follow-up. These prompt changes make this a development run.
- [Maven Clean Plugin at bcf9f68](https://github.com/apache/maven-clean-plugin/tree/bcf9f682eeacff7ae9e2b25cd6514c2a2267c3c1) used six workers and the revised prompt. [Six offline starts](second-offline.json) stopped before hosted inference because the installed kit contained no lab credential. The lab runner [reviewed all 86 regions](second-run.json) and obtained 84 accepted answers. Two uncertain version placeholders received [parent POM ranges](second-context.json). Both then received clean answers. The Maven integration harness itself was not run. Differences between projects prevent attributing the improved initial completion rate entirely to the prompt.
- The [Calcite and Joda-Time pins](../probes/pins.json) were selected as the first alphabetical pair with 12 to 24 proposed links. [First pass](links-run.json) gave five clean, five incomplete and two uncertain. [Retry](links-retry.json) left five uncertain. With [operator-selected call context](link-context.json) all 12 received clean answers. There are no independent labels for these links. Other runtime dependencies may be missing from the graph.

The larger [source audit](large-audit.json) scheduled 122,320 regions over 60,818 files, 10,715,374 lines and 395,479,250 characters from 113 public Java project exports. All 47 parser failures stayed in scope. The [link audit](large-links.json) accounted for 18,732 proposed links. **Zero jobs in those two large queues received model review in this study.** Coverage applies to the exported inventory only.

## What reproduced

[Candidate CSV](candidates.csv) preserves 77 reports, including duplicates. A second Luna pass over 60 regions supported 71 reports, disputed one and left five uncertain. This same-model check cannot estimate precision. The executions below are a selected subset and have no independent severity adjudication.

| Pinned code | Behavior observed with Java 17 | Source of claim |
|---|---|---|
| LogOutputStream | UTF-16LE input produced corrupted log lines | Exec 45 |
| LogOutputStream | Consecutive carriage returns lost a blank line relative to BufferedReader | Exec 45 |
| LogOutputStream | A negative write length was silently accepted | Exec 45 |
| StreamPumper | An unchecked close failure left isFinished false after run exited | Exec 56 and 57, counted once |
| Cleaner listener proxy | A delegated runtime exception became an UndeclaredThrowableException | Plugin 63 |
| Cleaner listener proxy | With a null delegate, hashCode threw while a void callback succeeded | Plugin 63 |

The [stream controls](stream-checks.txt) also exposed a mixed-separator discrepancy between bulk and single-byte writes, excluded from model credit. The [listener controls](listener-checks.txt) confirm a Fileset formatting discrepancy against its comments, classified separately as documentation. The tests exercise the classes directly. They do not establish how often a deployment encounters these conditions.

To rerun from the repository root with Git, Java 17, Bash, curl, sha256sum and access to Maven Central, supply Git checkouts containing the two pinned commits.

```sh
bash results/whole/reproduce.sh /path/to/commons-exec /path/to/maven-clean-plugin
```

The script reads only the specified blobs, checks library digests, disables annotation processing and compares both outputs with the recorded observations. No model calls are needed.

## Paired experiment

[The frozen plan](plan.json) predates inference. The plan fixes ordering and prompt hashes across 12 generated Java contracts, each with a valid and broken implementation, each seen with and without its dependencies. There are no answer labels in the prompts. The [four-call pilot](comparison.json) lacked HTTP event counts and was excluded from grading. After enabling event sampling, the full 48 calls ran again. [Scoring](../../scripts/whole_receipts.py) checks legal inputs, executes the Java example and compares both proposed outputs with the JVM and an independent calculation.

| Context | Exact defect examples | Correct clean verdicts | Uncertain | False alarms | Missed as clean |
|---|---:|---:|---:|---:|---:|
| Caller only | 0/12 | 0/12 | 24 | 0 | 0 |
| Connected code | 11/12 | 11/12 | 0 | 1 | 1 |

The caller-only prompts omit the distinguishing implementation, making uncertainty reasonable. Both connected errors involve the returns fee. These generated cases were known during development. They test the value of supplying evidence, with no claim of blind transfer, retrieval accuracy or comparison against normal PR review.

## Worker sizing and limits

Per metered source review including retries, excluding challenges, the runner sampled local worker processes. Each worker used a median 0.69 CPU seconds in both projects. Median wall time was 5.75 seconds for Exec and 2.88 for the plugin. The 95th percentile of per-request peak proportional memory was 116.56 MiB and 113.45 MiB respectively. See the [Exec](exec-sweep_results.json) and [plugin](second-sweep_results.json) receipts. These figures exclude hosted model compute, local model weights, server context caches and the shared index. Size local concurrency by measuring those separately.

Use the [work computer guide](../../docs/WORK-COMPUTER.md) to inspect exclusions, schedule both queues and track unresolved work. The production model still needs its own blind test on new families, independent labels and installations. Neither broad scheduling nor repeated model agreement qualifies that model.
