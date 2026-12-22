# Historical Ninja bug benchmark

[Open the offline comparison](index.html) or choose **Models → Explore the studies → Ninja bug benchmark**. Switch between discovery, checking a visible claim and results on fixed versions. The report includes a CSV download.

**21 December 2026 · 432 direct API calls · 449,455 tokens · estimated $0.34884.** For this workload, use GPT-6 Luna at low effort. Include a short, reviewed description when the file depends on an external protocol or application behavior. Keep an independent test or human review before closing any finding.

## Which reviewers found the actual bug?

The same 10 historical failures and 10 corresponding fixes received a blind review with and without [operator context](../../docs/FINDINGS.md#add-file-context). Reviewers never saw the report, grade, fix diff, other revision or reproducer. Added descriptions were identical on each pair. In each condition the cost includes all 20 calls.

| Reviewer | Bugs found, source only | With context | Other flags on fixed versions, source → context | Tokens with context | Estimated USD with context |
| --- | ---: | ---: | ---: | ---: | ---: |
| GPT-6 Luna low | 2/10 | 9/10 | 1 → 5 | 31,848 | 0.007702 |
| GPT-6.1 Terra low | 2/10 | 6/10 | 3 → 6 | 28,595 | 0.060755 |
| GPT-4.1 mini | 0/10 | 1/10 | 0 → 3 | 23,787 | 0.012562 |
| GPT-4o mini | 0/10 | 0/10 | 1 → 6 | 22,748 | 0.003857 |

Luna's estimated cost per recovered cause fell from $0.003571 to $0.000856, about 76%. It found both original hits again and added seven, including the UTC schedule, viewer count and dial gesture. It missed the legacy relay failure. No model repeated a targeted allegation on a fixed version in this blind subset. Other flags may be genuine or mistaken and add triage work. For example, an issue with non-ASCII digits differs from the documented compact-count failure. A fixed version only serves as a control for the specific behavior tested.

**Important limitation.** The evaluator wrote the ten descriptions after examining first-pass outcomes. Some state precisely the missing protocol rule. This measures the benefit of supplied knowledge under favorable conditions. The cost of preparing and maintaining those facts is excluded. Two TSV cases received no added facts in either run and are separate in the report.

### Four additional pairs

The evaluator selected the new excerpts, tests and descriptions before either model saw them. We reversed the order and ran the context condition first. These cases come from the same application families. The selected excerpts and runtime mocks limit generalization.

| Reviewer | Source only | With context | Other flags on fixed versions with context | Unresolved with context, both revisions | Estimated USD with context |
| --- | ---: | ---: | ---: | ---: | ---: |
| Luna low | 0/4 | 4/4 | 1 | 2/8 | 0.002849 |
| Terra low | 0/4 | 2/4 | 1 | 5/8 | 0.019461 |

Both recovered the capture jitter and restream choice failures with context. Luna also recovered the persistence and callback failures. Terra abstained on all eight source-only requests. No result here estimates whole-project precision or recall. There was one model response per packet and condition.

## Is checking an existing trail cheaper?

The original import combined 12 historical bugs, their 12 fixed controls, and five previously graded Terra reports from the private workspace. Four of those reports were confirmed and one rejected. The scanner reports were deliberately selected and Terra had proposed them previously. This sample includes two TSV faults in one helper and three archived claims in another. The source-only trial used 25 shared blind packets and 29 claim checks per profile.

| Model | Blind detections | Confirmed claims supported | Rejected claims supported | Verification uncertain | Blind USD | Verify USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Luna | 4/16 | 11/16 | 1/13 | 8/29 | 0.008644 | 0.006202 |
| Terra | 4/16 | 7/16 | 1/13 | 11/29 | 0.062335 | 0.045893 |
| GPT-4.1 mini | 0/16 | 2/16 | 0/13 | 26/29 | 0.013854 | 0.013833 |
| GPT-4o mini | 0/16 | 0/16 | 0/13 | 29/29 | 0.004250 | 0.003999 |

Here, Luna triaged more known bugs at lower cost when shown the allegation. It also supported a disproved claim. A checker can only examine the supplied trail. Continue blind scans to find issues outside that selection. The study includes abstentions in every denominator above. Findings Lab also displays the share of false flags among decisive answers only.

## Method and accounting

- [Pinned Node probes](../../scripts/ninja_history.mjs) evaluate Git excerpts from `vdoninja`, `social_stream`, `ssn_app` and `ssn-streamdeck`. Every historical mechanism must produce the specified bad observation on the parent and the expected result on the fix. Some probes wrap partial methods or mock events, browser APIs, clocks, network transport and storage. The evidence applies to those isolated behaviors. Deployment reachability, hardware and severity remain unverified.
- [Preparation and audit](../../scripts/ninja_benchmark.py) create opaque case paths, check source anchors, rebuild prompt digests and reject cross-case excerpts. Fix comments can be visible on the fixed side. Data on the faulty side comes from the earlier revision. Source snippets concentrate attention and can create artificial boundary issues.
- The assistant running the experiment matched shuffled blind replies to the target behavior with model identities removed. Some language can reveal the condition. A correct trigger and mechanism earns a hit even if another part of the reply is imprecise. An unrelated concern earns none. In verification mode the recorded verdict is a vote on the visible claim. Votes never establish ground truth.
- Four profiles alternated within the initial and follow-up batches with up to four workers and 75 starts per minute. The later two-profile comparison allowed three workers and 60 starts per minute. All had a cap of 1,800 output tokens. Two incomplete answers in the follow-up stayed in the results. No calls were retried. [Recorded rates](../../lab/enterprise/pricing.py) estimate the text inference expense.
- [Original 216 calls](source.csv), [184 follow-up calls](facts.csv), [16 later source-only calls](fresh.csv) and [16 later context calls](assisted.csv). **Deduplicate by file and call ID before adding tokens, seconds or nanoUSD.** There are 456 claim outcomes. The download prefixes call IDs with filenames. Worker seconds overlap. For the five private reports, only anonymized identifiers and measurements are published.

## Reproduce

Check the published numbers offline in a checkout with project dependencies.

```sh
.venv/bin/python -m unittest tests.test_ninja_benchmark
```

For new trials use Node 24, the project virtual environment and local Git clones with the historical revisions. Read the probes before running them. They execute specific pinned snippets with Node. No working trees are edited. Use a new private folder per condition.

```sh
.venv/bin/python -m scripts.ninja_benchmark prepare private/history-source --repos "$HOME/Code"
.venv/bin/python -m scripts.ninja_benchmark prepare private/history-facts --repos "$HOME/Code" --facts
.venv/bin/python -m scripts.ninja_benchmark prepare private/history-new --repos "$HOME/Code" --holdout
.venv/bin/python -m scripts.ninja_benchmark prepare private/history-new-facts --repos "$HOME/Code" --holdout --facts
```

The first two inventories each have 24 reports. To add your own archived reports during preparation, supply `--prior private/prior.json` with a JSON array of trusted repo-qualified rows, unique IDs and full Git revisions. It imports the corresponding whole files. Check every file before authorizing hosted use. Grade external claims independently in Findings Lab. The original five private reports are excluded from this checkout. Use [regular import](../../docs/FINDINGS.md) for bulk scanner exports.

Preview one comparison without inference. Use the same database for its verification stage. Change the folder for the next condition.

```sh
p=private/history-source
./trace --db "$p/study.sqlite" leads run --direct --mode blind \
  --config "$p/luna.json" --config "$p/mini.json" --config "$p/mini41.json" --config "$p/terra.json" \
  --count 100 --workers 4 --seconds 480 --tokens 640000 --output-tokens 1800 --starts-per-minute 75 --max-failures 5
```

After [key setup](../../docs/WORKER-POOL.md#optional-openai-reviews-from-the-cli), paid execution requires `--live --allow-hosted`. Inspect the preview's remaining count before setting your limit. Use `--mode verify` after blind collection. With no external reports the four profiles need 88 blind calls and 96 verification calls. The four later pairs use only Luna and Terra, blind mode and 16 calls per condition.

Export private, shuffled blind comparisons. In the grades JSON set only `match` to `same` or `different` for each comparison, or leave it empty until reviewed. Inspect evidence before matching. Scoring saves matches in the private ledger. Export requires resolved labels.

```sh
.venv/bin/python -m scripts.ninja_benchmark audit "$p"
.venv/bin/python -m scripts.ninja_benchmark blind "$p" --grades "$p/grades.json"
.venv/bin/python -m scripts.ninja_benchmark score "$p" --grades "$p/grades.json"
.venv/bin/python -m scripts.ninja_benchmark export "$p" --csv "$p/measurements.csv"
./trace --db "$p/study.sqlite" serve --config "$p/luna.json"
```

### Test a normal review region

For a harder discovery test, prepare a separate database with `--regions`. This option reads the pinned Git revision of each historical fixture, verifies the excerpt used in the Node probe, and copies just the normal sweep partition containing the recorded line. The probe still tests the original behavior. The reviewer sees up to 120 lines and 6,000 characters, with local line numbers. Helper functions outside the partition and the usual unnumbered context are omitted. The private oracle retains the original line ranges. Regions can contain other bugs, so grade the specific trigger and mechanism. This measures discovery near a known failure, with no claim about whole-repository coverage.

```sh
.venv/bin/python -m scripts.ninja_benchmark prepare private/region-study --repos "$HOME/Code" --regions --facts
.venv/bin/python -m scripts.ninja_benchmark audit private/region-study
```

Omit `--facts` to test source alone. Add `--holdout` in another directory for the four later pairs. The optional `--prior` import applies to the original excerpt comparison only. These steps are offline. Check the wider source and local policy before authorizing a hosted run.

The preparer also writes an `inkling.json` profile for Pi. Omit `--direct` for Pi comparisons. Add `--usage` when exporting CSV to include provider, worker, status, metering and the reported token components. An unmetered failure counts as incomplete and has blank usage. Unknown prices stay blank. For totals, count each call ID only once within each file.

### Check unrelated flags independently

The follow-up Inkling and Luna comparison found other symptoms on these revisions. These checks were selected after reading the answers. Exclude them from the original scores and from any estimate of model precision.

- **Reproduced a second dial bug.** Luna flagged the 200 ms suppression window on the revision that already fixed the accidental playback toggle. A held turn adds 60 seconds. Unpressed ticks at 1, 100 and 199 ms should be suppressed, and one at 201 ms should add 10 seconds. Both the tested revision and the parent of the later correction added 90 seconds in total. The [subsequent Stream Deck fix](https://github.com/steveseguin/ssn-streamdeck/commit/c3080d6c4d70898a1e59de0f9d2db44ff6376b8b) added a regression test and restored the expected 70. This was a real, separate historical bug, already fixed upstream.
- **Rejected two disabled-column claims.** The leaderboard review assumed `showRank` and `showScore` could turn off. Both are literal `true` constants at lines 1803–1804 in both pinned revisions. The declarations sit more than a thousand lines outside the reviewed partition.
- **Rejected an absolute selector claim in Chrome.** The reviewer said a missing closing bracket always makes the Facebook fallback selector fail. Chrome 159 resolved the exact historical selector and retrieved the intended text from a minimal matching DOM on both revisions. The live page structure, other browsers and failures caused by missing elements remain untested.

With Node 24 and the same local checkouts, rerun the selected ranges and the mock clock locally. The optional browser check uses Python Playwright and a local Chrome installation. It runs a minimal DOM fixture offline. No model calls or modifications to the Ninja repositories are involved.

```sh
.venv/bin/python -m scripts.ninja_followups "$HOME/Code"
.venv/bin/python -m scripts.ninja_followups "$HOME/Code" --browser
```
