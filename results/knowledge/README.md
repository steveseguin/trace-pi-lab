# Shared knowledge and functional review on public Java projects

**Results on unfamiliar projects remain INCONCLUSIVE.** The map helps Trace choose connected code. There is no evidence yet of an increase in independently verified defects per token. Keep the basic and focused modes available. A clean model answer cannot safely close a review.

## What the installed kit did

The Linux x86-64 archive came from `294f2a965cfd6ee1a42da48e294b3abca8476c04`. SHA-256 was `7b8c287739aa2014817df33d4a1f7e08daba98fdccf601cc0956f6e45a960ad1`. Both installer modes passed in separate extractions on the same host. The full suite passed 147 tests. Neither installation counts as an unaided installation by another operator.

- With a new database and [the pinned Flink checkout](../real-site/README.md), the installed CLI [prepared four mapped prompts](packaged-flink.json) from 9,823 files in 43.85 seconds. It recorded 1,593,251 physical lines, zero parse failures and [80,871 operations](flink-map.json). The elapsed time includes indexing and prompt construction. No model judged these four Flink prompts.
- On the [existing public corpus](../real-site/README.md), the [graph addition](graphs.json) took 26.94 seconds on top of the previous source index, added 152,449,024 bytes and used no model tokens. It found 556,096 operations and proposed 436,538 links including 18,732 across repositories. There were 47 parse failures among 60,818 files. The 113 projects include 10,663,565 physical Java lines. Versions running together are unknown. The narrow unit and nullability checks produced zero questions on this corpus. Their sensitivity in real systems remains unknown.
- The packaged [handoff check](smoke.json) used two successive Pi processes and a loopback fixture with synthetic usage. The second received the first observation and replied about the consumer. After withdrawal, the old batch replayed without another call and a new preview excluded the note. The check tests transport and persistence. The unit suite separately exercises parallel batch snapshots.

## How much comes from selecting the start?

We crossed the two selection policies with both retrieval methods on the same pinned database and seed 40721. Each row uses 100 starts. The [original selection](focused-starts.json) spans 62 starting repositories and the [mapped selection](wide-starts.json) spans 81. An import match requires a direct Java type import between the starting file and a file in another repository included in the prompt, in either direction.

| Start selection | Retrieval | Multiple repositories | Direct import | Total prompt characters |
| --- | --- | ---: | ---: | ---: |
| Original | Focused | 82 | 34 | 1,053,924 |
| Original | Mapped | 28 | 28 | 696,371 |
| Mapped | Focused | 96 | 85 | 1,420,566 |
| Mapped | Mapped | 100 | 99 | 1,014,613 |

[Per-prompt results](crossover.json) show that selecting boundary calls accounts for much of the difference. For those same starts, mapped retrieval increased packets with an import by 14 and cut characters by 28.6%. For original starts it lost six import matches in aggregate. The matcher favors Java imports, which also drive selection. It cannot measure deployed call accuracy, recall, model token savings or behavioral detection. [All 100 mapped prompts replayed](replay.json) with answers pending.

## Shared notes on real code

The [Jackson receipts](jackson.json) cover two live Nemotron batches. The initial four starts on `4ecf0e6` yielded two clean, one uncertain and one incomplete answer and three accepted observations. With updated selection, an offline preview selected four different methods linked to unresolved questions. A live run on `294f2a9` followed the same starts with the same prior note locations. Each received one unverified note. Three replies were clean and one hit its output limit. Two more observations were accepted. Both batches used 31,704 tokens combined. No independently labeled Jackson outcomes were available. The receipts include model usage, revisions and locations. Source excerpts and the local databases remain outside the evidence archive.

## Generated conversion test

The [generator](../../scripts/knowledge_study.py) compiles a lab-authored four-repository example, including an unrelated class with the same name. The Java witness independently checks all 600 legal inputs against the required delay. Case 0 converts seconds inside the adapter and passes all inputs. Case 1 misses the conversion and fails all 600. Neither is a blind holdout. The two cases share a template. The autonomous selector had only a small number of possible starts.

| Treatment | Valid conversion | Missing conversion |
| --- | --- | --- |
| A. Selected method alone | Uncertain | Bug |
| B. Focused retrieval | Uncertain | Bug |
| C. Qualified links | Incomplete | Incomplete |
| D. Operation descriptions | Incomplete | Incomplete |
| E. Prior note | False alert | Incomplete |
| F. Handoff checks | Incomplete | Incomplete |
| G. Specialist and challenge | Incomplete | Incomplete |
| H. Autonomous start | Incomplete | Incomplete |

The [initial run](comparison/plan.json) at `4ecf0e6` included two paid setup calls. Both setup calls alleged a bug, including the valid adapter. Eleven of 16 comparison attempts were incomplete. A guessed the right value on case 1 without the downstream code needed to establish it. B saw the consumer. E called the correct 5,000 ms result a failure. There is no demonstrated benefit from peer notes on this pair.

The [first revision](followup/plan.json) at `81923e0` added conditional integer traces and changed the output format together. All six replies parsed as JSON and failed further checks. Two separate diagnostic calls are included. One was ambiguous. One [rejected answer](diagnostics/rejected-setup-response.json) lacked impact and reproduction fields, used a different excerpt for its note and miscounted the multiplication.

The [witness format](witness/plan.json) at `294f2a9` asks for input, expected and actual output. Trace builds a reproduction from those fields. The first autonomous pass cleared the valid adapter. It proposed the correct discrepancy on the broken one, but the challenge failed to parse, leaving it incomplete. The two setup replies classified the pair correctly and gave no usable observations. The subsequent H runs therefore had no peer context. A challenge refuted a false positive on the valid case, leaving it uncertain. The broken case was incomplete again. No results were discarded. These give engineering feedback only, with no independent transfer score.


## Historical defects through the packaged application

The [pair runner](../../scripts/real_pair.py) checked pinned SHA-256 digests, compiled the two historical Apache Commons Lang methods with their Java probes and ran each before and after the fix. These are assigned locations from earlier development. The review model received the method location without the witness or label.

| Defect | Java probe on old revision | Old revision verdict | Fixed revision verdict |
| --- | --- | --- | --- |
| [LANG-677](time.json) | 04:00 and 16:00 compare equal | Clean, false negative | Uncertain |
| [LANG-662](fraction.json) | Minimum integer over 2 remains unreduced | Incomplete | Incomplete |

**Zero of two actual defects were reported.** The time comparison rationale confused calendar era with AM/PM. Both fraction answers exhausted the output allowance. The graph cannot resolve these language and library semantics. The previous [focused results](../real-site/README.md) include a success on the time example. With different prompts and few samples this does not establish that one policy consistently wins.

The next comparison should reserve fresh project families and include independent runtime witnesses for library semantics, adapters and boundary values. Randomize note visibility for identical starts and freeze model settings. Keep misses, malformed replies and withheld alerts in the denominator. For work deployment, inspect coverage and collect local test evidence before relying on clean verdicts.

## Reproduction and accounting

[Usage](usage.json) totals 138,879 reported tokens across 44 attempts and 46 model requests in this study. This includes setup reviews, counterchecks, diagnostic calls and incomplete replies. It excludes the synthetic loopback meter and earlier studies. Live calls used hosted Nemotron 3.5 Lightning 30B A3B on generated examples and public code only. A local basic model can use the same workflow. Its effectiveness at the destination remains unmeasured.

Follow the [installation guide](../../docs/CLI.md) and inspect the inventory. In the lab checkout use the following commands with the installed kit path in KIT. The study and real pair scripts default to offline model previews. The historical probes download pinned public Java and execute those specific lab probes. Run those probes in a separate test environment. The graph and review commands do not execute the application.

```sh
python -m unittest discover -s tests
python -m scripts.knowledge_smoke "$KIT"
python -m scripts.knowledge_study private/generated
python -m scripts.knowledge_study private/repeat --followup
python -m scripts.real_pair "$KIT" private/time --mapped --case time
python -m scripts.real_pair "$KIT" private/fraction --mapped --case fraction
```

To reproduce each prompt revision, check the commit listed for that run. The initial plan and two subsequent plans were saved separately. A new local inference run uses `--local-model MODEL_ID --port 8000` on the study or pair command. Allow an empty notebook when repeating the structural comparison. Generate two previews from the same pinned inventory with `--focused` and `--mapped`, each using `--count 100 --seed 40721` and a different folder. Run `python -m scripts.knowledge_crossover DATABASE FOCUSED_FOLDER MAPPED_FOLDER` in the lab checkout. It rechecks hashes and reconstructs each retrieval condition without inference.
