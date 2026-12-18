# Running a transfer study

This guide supplements [installation and inventory preparation](ENTERPRISE-OPERATIONS.md). The [acceptance plan](ENTERPRISE-TRANSFER.md) and [twelve additional objectives](ENTERPRISE-IMPROVEMENTS.md) remain in effect. Use a fresh database for each independent study arm. Keep older databases with their original kit.

## Acquire knowledge locally

Run the example from the extracted kit directory after installation. Its own study database keeps the active operator inventory unchanged.

```sh
./trace --db private/study.sqlite init --config examples/enterprise/inventory.json
./trace --db private/study.sqlite knowledge --term stock --limit 50
./trace --db private/study.sqlite query dispatch/Dispatch.java 4
./trace --db private/study.sqlite explore --policy imports --seed 40721 --count 3 > private/starts.json
./trace --db private/study.sqlite verify --bundle private/starts.json
```

A knowledge search builds a local index on first use. Each statement carries a source, revision, line, deployment status and origin. The index searches approved Markdown, comment lines with obligation words and operator statements. It can miss a requirement stated in other language. Empty search results do not establish that no requirement exists. Record operator time and any setup inference. Recheck the deployment manifest on every refresh.

Java method hints match declared receiver types, owners and supertypes with member names and arity. They are possible edges. Resolve overloads, proxies, runtime routing, version selection and business authority separately. Each packet suggests one of ten review questions. A shared string, source quote or model agreement cannot verify a causal chain.

The default policy samples services and then methods within a selected category. Uniform samples services uniformly and methods within them. The optional imports policy tries explicit Java imports of types in other approved repositories for 80% of draws. Inspect fallback counts. It has no demonstrated recall advantage.

The [Targeted review](http://127.0.0.1:8732/advanced) page and the `explore` and `review` commands offer three independent switches. See [dashboard operations](DASHBOARD.md) for the separate six-queue workflow.

- `--challenge` allows one more metered call for a disputed P1 or P2 hypothesis. A rebuttal or incomplete arithmetic leaves uncertainty. Retain the first claim and the response for review.
- `--compact` uses a shorter prompt. Its development results include false positives and incomplete responses.
- `--memory` with live inference references completed matching investigations in the same database. Inspect the original run and position. Count no new discovery for a reference. Match generation, model, endpoint, policy, prompt options, packet and change. Invalid proofs stop replay. Use a new database for each independent arm. Pin the actual model behind the endpoint.

## Protect independent evaluation

Before development, the curator separates complete application families and their forks. Keep fixes, issue IDs, expectations and private grading records outside all reviewer roots. For the overlap audit use a JSON array such as the following, with paths relative to the array file.

```json
[
  {"id":"a","split":"development","family":"one","config":"a/inventory.json"},
  {"id":"b","split":"transfer","family":"two","config":"b/inventory.json"}
]
```

Run `.venv/bin/python -m lab.enterprise.lineage splits.json`. Quarantine reported overlaps until the curator resolves them. The audit compares family IDs, revision pins, file hashes and syntax shapes that survive identifier changes. Shared idioms can collide. A clean report cannot rule out forks, undisclosed reuse or model exposure. Keep the curator's signed inventory and decisions separately.

Freeze the schedule with the evaluator in the operations guide. A supplied PR and an unhinted inventory are different experiments. For each autonomous assignment start a fresh process and output directory. This dry rehearsal needs no endpoint.

```sh
for arm in vanilla v1 uniform targeted on-demand
do
  .venv/bin/python -m lab.enterprise.study examples/enterprise/inventory.json \
    "private/rehearsal-$arm" --arm "$arm" --seed 40721 --count 3
done
```

Only live runs use a model. For authorized primary-model trials set the pinned profile and add `--live`, an explicit token ceiling and wall time. A hosted NVIDIA endpoint additionally requires `--allow-hosted`. Vanilla and v1 share the uniform start sequence. On-demand stages approved files and samples a service, file and method without the persistent search catalog. It approximates a reviewer without initialization. It still incurs staging time and exposes the approved tree to the isolated reviewer. Approve the comparator before a locked run. The other arms charge indexing time from process start. Separately include inventory creation, operator work, verification, missed meters and prior setup costs. Never infer zero cost from a timeout.

Keep result.json and all interrupted slots with their assignments. A dry run measures no behavior. Independent graders must match each candidate to a unique witnessed cause, check legal inputs and the final observable consequence, and record false alerts, omissions, duplicates and budgets. Reproduce with the matching corrected control. Grade retrieved evidence from the saved pre-inference packet. Count abstentions and missing assignments explicitly.

## Score the additional gates

Run `.venv/bin/python -m lab.enterprise.objectives audit.json` in the evaluator workspace. Supply the original plan, labels and rows from transfer scoring plus observations and a seal. Use the canonical digest from lab.v2.index on the array of plan commitment, labels, rows and observations. The adjudicator must hold an independent copy. A digest checks integrity and cannot establish independence.

Each observation has a unique id, family matching a system in labels, grader, distinct witness, artifact reference and nonnegative counts for falseRules, rulesChecked, strongerCalls and investigations. Record applicable booleans for causalChain, evidence, validIntegration, preserved, reproducible and paired familiar and unfamiliar outcomes. For matched memory trials add repeat with sameInputs and unchangedOutcome true, baseline and current tokens, duplicates and avoided counts. Preserve failures. Report missing strata and denominators before interpreting pooled rates. See tests/test_enterprise.py in the research checkout for a synthetic schema example.

The evaluator retains the original score and adds the stricter targeted yield comparison and the other engineering goals. Numerical checks alone cannot certify a site, an untouched holdout or independent operators. Register grade coverage and denominators before opening results. Never use development receipts to fill missing grades.

## Linked starts and conditional calculations

Try `./trace explore --policy linked --count 10`. This policy tries a cross-repository sender or caller on 80% of draws. It checks for a matching active or unknown reader, handler or declaration, skips high-fanout terms and falls back to uniform starts when it runs out. Unknown deployment and name collisions still require investigation. This development option leaves the default policy unchanged.

For a site-approved numeric path, an operator can add a top-level numericFlows array to the inventory. The example assumes two approved files with standalone return statements at the given lines. Change the paths and lines to match the inventory before running init.

```json
{
  "numericFlows": [
    {
      "inputs": [1, 2, 3, 10],
      "steps": [
        {"path":"payments/Amount.java","line":12,"variable":"count"},
        {"path":"bridge/convert.js","line":7,"variable":"value"}
      ]
    }
  ]
}
```

Run query on a participating method and inspect knowledge.calculations. Each row starts with a public input, followed by each intermediate value in order. The same conditional values can enter a review when every step occurs in the packet. No code executes. Changing the flow creates a different generation. Charge the operator's setup effort and keep this assisted experiment separate from unhinted discovery. Do not supply known defect locations to autonomous comparisons.

Only supply pure expressions using one numeric parameter, integer literals, arithmetic and supported Math calls. The Java subset assumes int operands and rejects overflow. JavaScript uses bounded numeric calculations. The calculator omits unsupported steps, inactive or unknown sources, partial excerpts and undefined arithmetic. It cannot establish the path, language types, business intent or deployability. An empty result provides no evidence of correctness. Unsupported paths still receive ordinary review. The offline kit needs no hosted provider, Luna credential or evaluator answers.
