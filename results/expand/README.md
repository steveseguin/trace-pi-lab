# Connected review at scale

**Enterprise transfer remains INCONCLUSIVE.** The connected pass found more of the generated targets than general review. Its advantage on unfamiliar historical files was small, and Nemotron produced too many unsupported alerts to make it an autonomous adjudicator. Keep the six queues for coverage, investigate every claim, and require independent evidence before escalating a finding.

[Open the offline explorer](index.html) · [Run the kit](../../docs/WORK-COMPUTER.md#run-all-three-passes) · [Machine-readable scores](summary.json) · [Review all Apache claims](public-findings.csv)

## What changed

One command schedules independent general, connected and behavioral passes over every approved region and every proposed external link. Earlier answers stay out of later prompts. The connected and behavioral passes can supply nearby source, possible callers, callees, adapters and test or schema references from pinned files. Coverage survives parse failures. The shared scheduler limits admissions across queues and resumes from SQLite. Optional recovery retries a metered incomplete first attempt once after initial coverage. A separate countercheck questions each reported trigger. A CSV export preserves every claim, per-claim challenge outcome, revision and link destination.

The installed Linux x86-64 kit at commit `59dc73e98718` [ran Pi against a local synthetic streaming endpoint](kit.json). Four calls, eleven on resume, then zero. All 15 uncertain replies remained outstanding, with 15 prompt hashes audited. The [scale run](scale.json) created **423,156 pending assignments** on the existing [113-project index](../whole/large-audit.json), covering 10,715,374 lines in 60,818 files. The final test suite passed 202 tests. Each pass has 122,320 regions and 18,732 proposed links. This measures scheduling. Model inference on that entire inventory and independent enterprise installations remain untested.

## Which model worked better on these integrations?

Sixteen generated Java transactions each have one failing and one valid variant. All 32 were [compiled and executed](java.json). Each variant was presented in five independent views, three files and two links. Reviewers received source without the variant label, executed results, target or patch. A workflow counts once if any response identified the cause and observable effect. Exact credit also requires the two literal JVM outcomes. Internal grading was performed by the fixture author. These short, related cases favor methods that can see a whole transaction. They cannot establish cross-enterprise transfer.

| Review after retries | Target found / 16 | Exact / 16 | Valid controls alerted / 16 | Valid controls cleared / 16 | Tokens |
|---|---:|---:|---:|---:|---:|
| Luna general | 7 | 4 | 7 | 0 | 189,372 |
| Luna connected | 16 | 16 | 2 | 10 | 260,014 |
| Luna connected with countercheck | 16 | 16 | 1 | 10 | 388,072 |
| Luna behavior | 16 | 16 | 4 | 10 | 267,240 |
| Nemotron connected | 16 | 12 | 15 | 0 | 497,176 |
| Nemotron connected with countercheck | 15 | 11 | 7 | 0 | 792,777 |

Counting reports instead of workflows shows why reaching all 16 targets is insufficient. Of 81 Luna connected claims, 79 described the designated failure. Nemotron did so in 60 of 103 claims. Among the claims supported by the second review, the corresponding counts were 71 of 72 and 51 of 66. Repeated views of each failure are correlated, and other findings were not verified exhaustively. These ratios cannot establish production precision. Nemotron labeled 27 claims on valid variants P2 and still supported eight of them after counterchecking.

Controls count any alert, even about another input. Only controls with every assignment resolved and no surviving alerts count as cleared. After counterchecks Luna left five controls unresolved without alerts and Nemotron left nine. Counterchecks were exploratory follow-ups after seeing initial results. They used the same model as discovery, kept the source claim and withheld grades and oracle data. A fixed variant is a control for one transaction and may have other problems.

- Luna medium used the same 160 connected prompts as NVIDIA Nemotron 3.5 Lightning 30B A3B. Luna's source-only and link-only reviews each found all 16. Nemotron's source-only reviews found 15 and links found 14. General Luna found two with source alone and five with links alone.
- Nemotron used a 1,024-token reasoning budget and 4,096 output allowance, then 8,192 on incomplete discovery attempts. Of 199 attempts, 40 had format failures. Twelve of 160 assignments remained incomplete after retry, and another 30 were uncertain. Even valid JSON contained wrong assumptions about library semantics. Check the [Nemotron findings](nemotron-findings.csv) against the [JVM results](java.json). Luna also had unsupported claims in the [same exercise](contracts-findings.csv).
- If restricted to a basic model, use it to gather candidates. Validate library behavior, caller reachability and the final output independently. Keeping only supported claims dropped the real fallback failure. All original claims remain available. No stronger model is needed to run the kit.

## Historical transfer

| Evaluation | General or repeat | Connected | Behavior | Relations | Union |
|---|---:|---:|---:|---:|---:|
| New 28 pairs, first attempts | 5 | 6 | 5 | — | 7 |
| New 28 pairs, after recovery | 5 | 6 | 6 | — | 8 |
| Previous 88 pairs, new matched comparison | 24 | — | — | 20 | 27 |

The 28 pairs exclude previously reviewed filenames in each project. Every region of both versions of the affected file was reviewed. The changed line was never identified in the prompt. The scorer required causal agreement and a citation within three lines of the change. A separate reviewer derived the targets from the original patches and tests without seeing Luna's responses. The grading remains internal. These are isolated-file historical cases from familiar projects, with no executable reproduction in this study.

Of 20 misses, seven had useful local evidence, four lacked a decisive expectation, eight lacked an important dependency or integration step and one had a correct description outside the citation window. All 20 had the change anchor in the input. [Read the evidence for each miss](history-misses.md). The 24 of 28 repaired files with at least one alert highlight the triage burden. None of the nearby repaired-file reports matched its designated regression. This does not establish that the files were clean.

The [matched replay](relations.md) repeated the previous medium prompt and tried an alternative emphasizing equivalent operations, inverses and convergent state changes. Both had 12,288 output tokens from the start. All 352 assignments returned usable answers. A reviewer graded the 104 nearby claims under masked identifiers. Repeat added Cli1 beyond the [earlier 38 of 88](../passes/README.md). Relations added Cli1 and Jsoup27, bringing the combined result across old and new studies to **40 of 88**. The new instruction cost about the same and found fewer targets than a repeat. It remains a research comparison. These tests do not justify a general ranking across providers.

## Public Java source review

The reviewers attempted all **1,271 source regions and 144 links** in each pass. Of 4,245 assignments, 3,822 received a clean or bug verdict after retries, 420 were uncertain and three remained incomplete. The [campaign ledger](campaign.json) keeps uncertainty and accounting gaps visible.

| Queue | Assignments | Answered by any pass | Answered by all three | Flagged by any | Both bug and clean |
|---|---:|---:|---:|---:|---:|
| Source | 1,271 | 1,268 | 1,178 | 402 | 224 |
| Links | 144 | 70 | 10 | 16 | 7 |

Answered means the review gave a valid clean or bug verdict. The source totals count regions. A model can return a valid answer while overlooking behavior. The queues are audited separately for [source](compare-source.json) and [links](compare-links.json).

| Pass | Source lines answered / 128,476 | Source uncertain | Links uncertain | Other unresolved assignments | Claims |
|---|---:|---:|---:|---:|---:|
| General | 125,705 | 25 | 106 | 0 | 332 |
| Connected | 124,032 | 39 | 114 | 2 | 316 |
| Behavior | 123,892 | 40 | 96 | 1 | 306 |

The installed kit exported 954 candidate claims at 596 distinct file and line locations. Multiple claims can concern the same failure. General-pass counterchecks supported 257, rejected 50, and left 25 uncertain. The other passes retain their unchecked claims.

### More evidence on uncertain links

All 114 uncertain connected links received two follow-ups in shuffled order. We repeated the same prompt and separately added two to six excerpts from both endpoints and downstream methods, bounded at 12,000 additional characters. The deterministic walk used available static edges and favored later hops over the first hop that already appeared in many packets. Twenty-five assignments had only the two endpoints. The previous answer, grades and verdict were withheld. This follow-up was designed after reading sample uncertainty reports and is excluded from the main comparison.

| Follow-up | Clean | Flagged | Uncertain | Incomplete | Reported tokens |
|---|---:|---:|---:|---:|---:|
| Repeat | 17 | 4 | 93 | 0 | 521,647 |
| More context | 20 | 4 | 90 | 0 | 733,809 |

Inspect the [paired outcomes](depth.csv), [receipts and transition counts](depth.json) and [separate input verification](depth-verification.json). Only three flagged links overlapped. The longer packets cost 41% more tokens. They changed 17 uncertain responses to clean and 14 clean responses to uncertain, comparing the two follow-ups. An answer becoming more definite does not establish correctness. No default context budget or review verdict was changed based on this comparison.

The [source inventory](source.json) covers pinned Apache Commons Numbers and Statistics exports including examples. Both were marked active for this lab snapshot. This assumption supplies visibility and does not establish a deployed combination. The study ran each pass on a separate database with up to 32 Pi clients per pass. The merged ledger was checked against each partition and prompt digest. The packaged campaign was exercised separately with a loopback fixture.

The [context replay](context.md) found supporting text for 1,182 regions, cross-repository text for 141, and both caller and callee hints for 428. Three possible test references were production statistical methods ending in Test. All 63 schema/config references were build metadata. These were lexical hints. Retrieval precision and dependency recall still need independent labels.

The [executable probes](probes/README.md) reproduced six selected numerical discrepancies on the pinned Commons Numbers code, disproved a sorting example, and left one array-aliasing contract unresolved. General counterchecks retained the six, rejected the disproved claim and retained the unresolved aliasing report. These probes were selected after reading findings. Their success rate cannot estimate overall precision. Nothing here establishes affected deployed versions or severity.

## Cost and reproduction

| Study | Attempts | Metered | Reported tokens |
|---|---:|---:|---:|
| Apache inventory | 4,607 | 4,607 | 20,271,987 |
| Uncertain link follow-up | 228 | 228 | 1,255,456 |
| Generated Java on Luna | 562 | 562 | 844,684 |
| New historical pairs | 552 | 552 | 2,049,845 |
| Matched historical replay | 352 | 352 | 2,720,660 |
| Generated Java on Nemotron | 328 | 328 | 792,777 |
| Total | 6,629 | 6,629 | 27,935,409 |

Luna accounted for 27,142,632 tokens and Nemotron for 792,777. The [input audit](verified-inputs.json) and [follow-up audit](depth-verification.json) matched all 6,629 calls against the SHA-256 recorded by Pi with tools disabled. It used the pinned local inputs and merged ledger. Each Nemotron discovery worker used a median 1.35 CPU seconds and 103.97 MiB at the 95th percentile of peak proportional memory per call.

The offline explorer includes a worker capacity calculator. Its initial rate, token and client memory estimates use the public Apache discovery queues including retries, with no counterchecks. Replace them with local measurements before allocating a budget.

These are provider-reported tokens, including cached tokens and retries. Reasoning tokens are already included in output. Local CPU and proportional memory describe client processes only. The public index used zero model tokens and took about 2.2 seconds on this machine. The work machine's service hardware, throughput and usable context window remain unknown.

Recompute tables and rebuild the offline dashboard from the committed receipts without calling providers.

```sh
.venv/bin/python -m scripts.expand_report
.venv/bin/python -m scripts.expand_depth_report
.venv/bin/python -m scripts.expand_view
.venv/bin/python -m scripts.contract_holdout | diff -u results/expand/java.json -
bash results/expand/probes/run.sh /path/to/pinned/commons-numbers | diff -u results/expand/probes/observed.txt -
```

The Java checks require JDK 17 and the last command needs the pinned checkout. Offline replay validates receipt structure, frozen prompt IDs, response citations, challenge correspondence, grade coverage and token arithmetic. It depends on the recorded human-readable internal grades. Full prompt reconstruction additionally requires the corresponding pinned exports and historical snapshots. Private source trees, provider keys, reasoning transcripts and local databases are excluded. See the [frozen protocol](protocol.md), [first study scripts](../../scripts/expand_cases.py), [public runner](../../scripts/expand_public.py) and [countercheck runner](../../scripts/expand_check.py).

Next, evaluate a locked unseen set with complete adjacent repositories, ordinary pre-existing tests and build metadata from the same revision. Exclude future regression tests and patch hints. Compare isolated files against that environment, measuring contract retrieval and correctly rejected controls separately. Retain the existing thresholds for precision, autonomous discovery, verified high-impact yield and independent installation.
