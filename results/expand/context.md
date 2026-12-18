# What the connected reviewer sees

The pinned Commons Numbers and Commons Statistics deployment contains 367 files and 128,476 lines. We replayed every first-attempt prompt on a SQLite backup. At this snapshot all 666 available source receipts matched the replayed prompt hashes, including 639 with metered usage. The link queue had no first-attempt receipts yet. The table covers all **rendered assignments** and makes no claim about completed reviews, runtime wiring or detection accuracy.

| Supplemental evidence per assignment | Source | Proposed link |
|---|---:|---:|
| Assignments | 1,271 | 144 |
| Any extra excerpts | 1,182 | 144 |
| Only adjacent lines | 223 | 0 |
| No extra excerpts | 89 | 0 |
| Possible caller | 618 | 143 |
| Possible callee | 759 | 136 |
| Both directions | 428 | 135 |
| File outside the assigned file(s) | 624 | 134 |
| Repository other than the first file's | 141 | 126 |
| Median extra characters including headers | 4,804 | 6,975 |
| At least 95% of 7,000-character allowance | 310 | 144 |

Counts come from the emitted evidence block headers and overlap. The link prompt already contains both endpoints. An extra excerpt from the second repository may just add lines from the second endpoint file. Only 134 link prompts drew on a third file. The two queues together added 6,772,848 characters.

## Where to improve

1. Classify evidence by source root and build configuration. These exports contain 365 Java files, no `src/test` tree and two root Maven POMs. All three possible test excerpts came from production statistical methods in `FisherExactTest` or `UnconditionedExactTest`. All 63 schema/config matches referenced POMs. Tag build metadata separately and qualify test and contract retrieval on other exports with actual tests and interface schemas.
2. Measure why 312 source jobs gained only adjacent lines or nothing. Record distinct reasons such as no graph root, no resolved call and a complete file already visible. Keep reviewing every region. An absent excerpt alone says little about whether the reviewer needs more evidence.
3. Compare compact and full context under the same task and model budgets. Across supplemental blocks in the same prompt, 4,330 of 110,998 source lines and 212 of 19,443 link lines repeated a file and line number. Merge those overlaps first. All link jobs used at least 95% of the allowance, so also test ranking direct uses above benchmark examples. `InterpolationPerformance.java` alone contributed 95 link blocks. Evaluate by verified findings, missed obligations and tokens on held-out projects before changing selection.

## Reproduce

From the repository root with the local public study database and pinned [source receipt](source.json), run the following command.

```sh
.venv/bin/python -m scripts.expand_neighbors > /tmp/context.json
```

The script opens `private/expand/connected.sqlite` read-only and prepares the two queues on a temporary backup. It makes no provider calls. Compare the two `promptDigest` values with [the recorded replay](context.json). They matched across two runs while new receipts arrived. Metering, receipt counts and timings can vary.

One sequential Linux process rendered 1,415 prompts in 2.6339 wall seconds, about 537 prompts/s, using 2.3742 CPU seconds. The process reached 27.38 MiB peak RSS through setup and 31.99 MiB through replay. Timing sums only `sweep.render` calls, excluding backup, setup, analysis and inference. Peak RSS includes Python, SQLite and measurement bookkeeping. This measures local rendering on one deployment. It cannot estimate per-agent memory or end-to-end model throughput.
