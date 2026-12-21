# Should Pi receive the application guide?

[Open the offline comparison](index.html) or use **Models → Explore the studies → Guide A/B comparison** in the local dashboard. The report has an aggregate JSON download. It is separate from workspace accuracy and coverage.

**21 December 2026.** For low-cost continuous discovery, start with GPT-6 Luna at low effort, keep the first pass independent, and reserve guide context for targeted follow-ups. The application sample is too small to establish a general ranking. Neither condition recovered every known issue. These runs tested short approved notes, not a complete Markdown export.

## Pinned application code

Four profiles reviewed six source regions in five files from three repositories. The 144 connected reviews cover three repetitions for each model, region and condition. Each cell below lists **without notes → with notes**. Cost covers 18 requests on each side.

| Model | Distinct confirmed causes | Confirmed claims | Dismissed claims | Open claims | Est. USD | Median seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| GPT-4o mini | 0 → 0 | 0 → 0 | 0 → 4 | 2 → 0 | 0.00537 → 0.00609 | 1.56 → 1.55 |
| GPT-4.1 mini | 0 → 0 | 0 → 0 | 0 → 0 | 0 → 0 | 0.01667 → 0.01822 | 2.58 → 2.72 |
| GPT-5.4 nano, low | 1 → 1 | 1 → 3 | 2 → 2 | 2 → 4 | 0.01781 → 0.02027 | 4.20 → 4.44 |
| GPT-6 Luna, low | 2 → 2 | 4 → 4 | 0 → 0 | 1 → 3 | 0.00741 → 0.00762 | 3.89 → 3.45 |

- **Discovery.** Both conditions recovered the same two causes out of four previously reproduced issues. Nano caught one of them once in three attempts without notes and three times with notes. Luna caught both in each condition. Across the repeated sample, Luna cost about $0.00370 per distinct cause without notes and $0.00381 with notes. These ratios depend heavily on the selected cases and repetition count.
- **Triage.** Without notes, 2 of 7 decided claims were dismissed. With notes, 6 of 13 were dismissed. These shares exclude 5 and 7 unresolved claims respectively. One additional guided GPT-4o mini finding copied the example fields verbatim and was marked invalid. The numbers describe the review queue. A clean-control false flag rate requires independently working cases.
- **Cost and time.** The plain arm used 151,623 tokens ($0.04725545), the guided arm 167,556 ($0.052193325). Guide reuse added 10.4% to the estimated review bill. Median call times were 2.57 and 2.81 seconds. Generating the six drafts earlier cost another estimated $0.00321 including unsuccessful calls. Human checking time is excluded.
- **Limits.** The files were already studied and contain known defects. Repeats are correlated. All 36 GPT-4.1 mini reviews returned clean. Nano abstained 27 times. All five incomplete reviews were from GPT-4o mini. Four of that model’s summaries copied a prompt example, including the invalid finding above. The historical counts preserve the original run. New admissions reject literal example replies.

## Generated controls

Each profile also saw 12 faulty and 12 working JavaScript calculations in each condition. A detection requires a claim that identifies the planted mechanism. A false flag is any bug verdict on a working case. Each denominator includes uncertain and incomplete attempts. This second set uses generated source descriptions and explicit promises. These are related development fixtures, not independent production holdouts.

| Model | Seeded causes detected / 12 | Working cases flagged / 12 | Est. USD per 24 calls |
| --- | ---: | ---: | ---: |
| GPT-4o mini | 6 → 7 | 8 → 12 | 0.00463 → 0.00513 |
| GPT-4.1 mini | 9 → 10 | 3 → 3 | 0.01481 → 0.01581 |
| GPT-5.4 nano, low | 10 → 9 | 1 → 1 | 0.01412 → 0.01462 |
| GPT-6 Luna, low | 9 → 11 | 0 → 0 | 0.00424 → 0.00531 |

Luna recovered two additional causes with notes here. The notes also raised its cost per 24 calls by about 25%. Nano abstained on 10 of 12 working cases per condition, so its low false flag count came with low clean coverage. The generated set used 228,073 tokens ($0.07867755). Across both sets the 336 metered calls used 547,252 tokens ($0.178126325 estimated). No context overflow was recorded.

## Method

The paired runner uses the same fresh connected prompt in each pair. A guided prompt appends the approved description for exactly that source region. Assumptions, other claims, grading decisions and previous conversations stay out. The application notes were six Luna drafts reviewed against the snapshot in a disposable copy. Two were narrowed to avoid promising unverified results. The generated descriptions use the expressions and existing source comment without outcome labels.

Each model started half its pairs in each condition. The scheduler shuffled pairs with seed 20261221 for the application and 27183 for the controls. Each run had three Pi workers, 1,700 output tokens per call, no model tools, a 600,000 token ceiling and no automatic additional shift. Time includes startup. Estimates use the rates recorded by Trace. All 336 worker prompt hashes matched the reconstructed requests. The report includes the precise model snapshots and effort settings in its download.

Application claims were graded with the profile and condition hidden using source, Node and Chromium checks. Only reproduced causes received credit. Unclear input contracts and device-dependent claims remained open. The generated controls use the [existing arithmetic references](../../scripts/transfer_cases.py) in single functions. All 1,430 allowed inputs were run in Node and compared with the references. A claim about a different problem on a faulty case earns no detection credit. The original reported verdicts stay available in the private receipts.

## Repeat the comparison from a checkout

Approve behavior notes in **Guide** first. Use a database with a prepared inventory and a configured model. Run the preview with Python from your Trace environment.

```sh
.venv/bin/python -m scripts.guide_study run --db private/enterprise/trace.sqlite --limit 6
```

One pass across six approved regions costs up to 12 requests per profile. Repeat `--config FILE` for each alternate model profile on the same pinned inventory. Each live run needs a new output directory. Set `--max-calls` to authorize larger batches. For explicitly approved hosted work, follow the [hosted setup](../../docs/WORKER-POOL.md#optional-openai-reviews-from-the-cli) and add `--allow-hosted`. A live run spends tokens.

```sh
.venv/bin/python -m scripts.guide_study run --db private/enterprise/trace.sqlite \
  --limit 6 --repeats 1 --max-calls 12 --workers 1 --tokens 256000 \
  --output private/guide-comparison --live
.venv/bin/python -m scripts.guide_study audit --db private/enterprise/trace.sqlite \
  --folder private/guide-comparison
.venv/bin/python -m scripts.guide_study blind --folder private/guide-comparison \
  --output private/grades.json
```

Keep the inventory and approvals unchanged for the audit. In the blinded JSON, fill in `state` with `confirmed`, `dismissed`, `open` or `invalid`. Record independent checks in `evidence`. Give each confirmed root cause a stable `cause` ID across repeated claims. Preserve the original claim fields. Keep the results private.

```sh
.venv/bin/python -m scripts.guide_study score --folder private/guide-comparison \
  --grades private/grades.json
```

To generate the working and faulty fixtures offline, run `.venv/bin/python -m scripts.guide_controls private/guide-controls` with Node on PATH. This creates an isolated inventory, four model configs, source-derived notes and a separate reference file. Preview the full 192-call comparison without submitting it.

```sh
.venv/bin/python -m scripts.guide_study run --db private/guide-controls/study.sqlite \
  --config private/guide-controls/4o.json --config private/guide-controls/4.1.json \
  --config private/guide-controls/nano.json --config private/guide-controls/luna.json \
  --limit 24 --seed 27183 --max-calls 192 --workers 3 --tokens 600000 --seconds 750
```
