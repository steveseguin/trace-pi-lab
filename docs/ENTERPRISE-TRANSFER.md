# Trace enterprise transfer plan and acceptance criteria

**Status — Development kit available. Enterprise qualification remains INCONCLUSIVE.**
See the [operator guide](ENTERPRISE-OPERATIONS.md) for the implemented commands and current limitations.

## Acceptance at a glance

| Objective | Minimum evidence |
| --- | --- |
| Deploy without the developers | Three independent installations on three unfamiliar systems |
| Understand a large estate | 100 repositories, 2 million production lines, ≥95% precision and ≥90% recall on active links |
| Diagnose cross-service failures | ≥32/40 actionable cross-repository hits on the locked benchmark |
| Discover faults without pointers | Recover ≥50% of known cross-repository P1/P2 causes within the all-in budget |
| Justify initialization | Outperform the same engine without setup by 5M tokens on ≥80% of unseen systems |
| Transfer across model families | Primary Nemotron profile plus at least two of three additional profiles qualify |
| Preserve independence | Separate curators, witnesses, blinded graders and fresh holdouts |
| Hand off safely | Operator can qualify the private estate without sending data back |

These are headline targets. The detailed gates below govern the decision.

## 1. Mission

Ship a Pi-based investigator that an enterprise team can install on a large,
unfamiliar, predominantly Java system. After a bounded initialization, a
DeepSeek, GLM Flash, Nemotron or Qwen model should be able to find consequential
functional defects across independently deployed repositories, explain a legal
trigger and show the user-visible failure with evidence that engineers can check.

**The framework developers will never have access to the target enterprise.**
Design the installer, knowledge acquisition, evaluation and maintenance process
around that constraint. Assume no developer involvement after delivery, no
target-specific tuning, no telemetry back to the lab and no access to a stronger
model at deployment. The operator may run the entire system privately.

The primary outcome is **unique, independently confirmed, actionable P1/P2
root causes per million total model tokens**. Cross-repository discovery,
false alarms, coverage, operator effort and total cost are separate gates.
Finding easier local defects cannot offset a missed cross-service threshold.

The decisive exercise is a cold installation by an independent operator on
unseen systems. Give Trace an approved collection of repositories and a budget.
Withhold the faulty service, PR, method, expected bug count and incident history.
Measure what it discovers before anyone tells it where to look.

### Three questions to answer separately

| Question | Starting information | Evidence required |
| --- | --- | --- |
| Can Trace diagnose a change? | Ordinary PR and repository access | Locked four-arm comparison |
| Can Trace discover where to investigate? | Whole-system inventory only | Blinded autonomous search at equal total budgets |
| Can someone else deploy and maintain it? | Release bundle, operator guide and approved local inputs | Independent installation, updates, recovery and private validation |

A pass on one question cannot substitute for another. The current pilot has
eleven development assignments and no locked evaluation. It establishes
feasibility for a narrow example.

## 2. What the operator receives

Deliver a versioned bundle containing Pi, pinned language analyzers, model
profiles, index and migration tools, a read-only investigation runner, local
dashboard, offline evaluator, example configuration, resource estimator and
reproduction guide. Include a small, redistributable self-check system with
known outcomes. No TrainTicket checkout, lab account or lab filesystem paths
may be required.

Provide equivalent CLI and dashboard operations for initialization, inspecting
coverage, refreshing changed snapshots, reviewing a PR, autonomous exploration,
validating findings, exporting results, pausing, resuming and rolling back.
The following is the **proposed operator interface**, not a list of commands
available in the current prototype.

```sh
trace doctor --config enterprise.yaml
trace init --config enterprise.yaml --budget setup.yaml
trace coverage --show-unknowns
trace explore --budget weekly.yaml --seed 40721
trace review --change change.json
trace refresh --manifest revisions.json
trace verify --bundle local-evidence
trace report --local
```

The configuration declares approved repository roots and revisions, permitted
metadata, model endpoint, resource limits, storage, retention and optional
deployment bindings. Support an offline import of exported snapshots. Never
assume all default branches run together. Use a local endpoint by default.
Require explicit operator authorization before any source is sent to a hosted
provider. Keep source, prompts, embeddings, evidence and findings inside the
operator's approved boundary. No automatic uploads or remote support channel.

## 3. Initialization is part of the product

Spend compute once to make later investigations smaller and more accurate.
Every setup stage must be resumable, independently measurable and useful when
later stages are unavailable.

| Stage | Work | Inspectable output |
| --- | --- | --- |
| Inventory | Identify services, modules, languages, revisions, build descriptors, shared packages, generated clients and excluded areas. | Versioned map with analyzed and unresolved counts |
| Structural analysis | Resolve Java symbols, overloads, interfaces, injection, callers, persistence and module dependencies. Support at least one non-Java consumer language. | Typed relationships with source locations and alternative bindings |
| Contract linking | Extract HTTP/RPC endpoints, topics, consumer groups, schemas, field aliases, defaults, units, error semantics and gateway transformations. | Directed producer-to-consumer paths with contract versions |
| Deployment resolution | Reconcile manifests, environment overrides, tenant flags and concurrent versions. Preserve contradictions. | Active, inactive, possible and unknown bindings with reasons |
| Business knowledge | Read approved specifications, schemas, tests, documentation and repeated implementation patterns. Identify critical journeys, promises, state transitions and compensation rules. | Searchable invariants with provenance, confidence and open questions |
| Calibration | Run local reference checks, audit a sample of links and estimate indexing cost and remaining coverage. | Readiness report showing what can and cannot be concluded |

### Rules for knowledge acquisition

- Use deterministic extraction first. Ask the selected model to summarize
  unresolved relationships or competing interpretations only where a development
  experiment shows a benefit. Avoid one model call per function or file.
- Store every assertion with its origin, exact revision, source span, applicable
  environment, dependencies and confidence. Distinguish documented requirements,
  observed implementation, operator assertions and inferred rules.
- Never treat majority behavior, a comment, a generated summary or model
  agreement alone as the intended business rule. Retain conflicting evidence.
- Support source-only operation. An optional wizard may ask local maintainers
  factual questions about deployment, terminology and critical journeys.
  Cap this at 20 questions and two hours total. Log time and answers. Never
  ask maintainers where the defects are. Evaluate assisted and unassisted setup
  separately.
- Cache facts by content and dependency fingerprints. Retain revision-specific
  provenance even when identical content is reused. A one-line change should
  trigger analysis of affected facts and dependents. Changes to configuration,
  schemas, shared libraries, model profiles or analyzers can also invalidate work.
- Publish index updates atomically. Preserve the last consistent generation
  for rollback. A reader must never see mixed generations. When evidence is
  stale, block dependent conclusions until it is refreshed.
- Keep the reviewer read-only. Never execute reviewed applications, repository
  build hooks or model-written code. Run trusted, separately maintained checks
  outside Pi. Operator-supplied historical observations can be imported as data
  under an explicit access policy.

### Initialization acceptance targets

Use one declared reference host with 16 CPU cores, 64 GiB RAM and local NVMe.
Report inference hardware and provider latency separately. Freeze hardware,
corpus and concurrency before formal measurement.

| Gate | Required result |
| --- | --- |
| Independent installation | Three operators unfamiliar with Trace each install it on a different unseen system without developer help or code changes. All three succeed with ≤2 hours active effort each. |
| Structural coverage | Inventory every approved repository. Parse ≥98% of eligible first-party Java files. Publish every exclusion, unsupported module and parse failure. |
| Link quality | Across ≥500 independently sampled bindings from ≥10 families, achieve ≥95% precision on asserted active links and ≥90% recall on known active cross-repository links. Include ambiguous and retired routes. |
| Unknown deployment | On ≥100 cases where the correct version cannot be inferred, ≥95 return an explicit missing fact and zero produce a false P1. |
| Cold setup | On ≥100 repositories and ≥2 million first-party production lines, finish deterministic indexing in ≤2 hours and complete optional enrichment within 8 hours. Peak indexer RAM ≤48 GiB. |
| Setup model cost | ≤2 million reported setup tokens on that corpus. No unmetered model preprocessing. Charge actual use to first-run results. |
| Incremental refresh | Across 100 revisions changing ≤1% of files each, p95 refresh ≤5 minutes. Include widely shared contracts. Report worst case separately. |
| Cache correctness | Across ≥1,000 mutation-and-refresh checks, zero stale credited findings and zero changed evidence paths missed relative to a clean rebuild. |
| Retrieval | Warm p95 ≤2 seconds for 1,000 queries at four concurrent investigators, excluding model time. Record p99 and peak memory. |

Measure parsing, linking, storage, Git reads and model enrichment separately.
Report full elapsed time from an empty installation. File parsing timings alone
cannot satisfy the cold setup requirement.

## 4. Make smaller models effective

Move bookkeeping, graph traversal, schema comparison, arithmetic, source
citation and deduplication into ordinary software. Give the model a limited
reasoning task that can be checked against the source.

1. **Select a start.** In PR mode follow a changed public promise in both
   directions. In autonomous mode sample a service, then a method, event or
   state transition. Compare uniform selection against a seeded starting mix
   of 30% contracts, 25% state, 20% inconsistent implementations, 15% historical
   churn and 10% random. Use only history available before the cutoff.
2. **Build a compact evidence packet.** Include the observable promise, input,
   relevant branch, downstream write, active consumer and transformations.
   Start with up to ten ranked excerpts. Preserve complete conditions and
   return paths. Page long methods around the relevant branch. Record why
   every excerpt was selected and which alternatives were omitted.
3. **Form a falsifiable hypothesis.** Route to the smallest relevant check
   for contracts, state, money and units, inconsistent implementations,
   recovery or business invariants. Require a legal input or event sequence
   with concrete expected and actual outcomes.
4. **Attempt to disprove it.** Search for aliases, schema defaults, alternate
   versions, compensations, retries, idempotency and later corrections.
   Expand context for a named missing fact. Permit a second bounded model
   pass only for unresolved evidence or a consequential disputed hypothesis.
5. **Validate and consolidate.** Resolve every citation to the pinned source.
   Group symptoms by causal defect while retaining affected consumers.
   Require independent evidence for verified status. Route ambiguous cases
   to uncertainty and preserve refutations for audit.
6. **Stop economically.** Track cumulative usage across setup, investigation,
   verification, failed requests, retries and caches. Enforce the shared
   limits in the v2 plan. Stop loops and respect provider backoff. Unused
   budget is never a reason to repeat a completed investigation.

Display the complete causal chain to the engineer. For cross-repository
findings show both revisions and source spans, the deployed connection,
what was sent, what was required, the legal trigger, user impact, priority,
counterevidence considered, reproduction and unresolved assumptions.

### Model portability gate

Preselect one exact deployable model from each of DeepSeek, GLM Flash,
Nemotron and Qwen. Record model identifier, provider, version or immutable
artifact digest where available, quantization, context window, Pi version,
tool support, reasoning settings, prices and date. Verify tool calling and
usage reporting with a bounded calibration suite before freezing profiles.

- Retain the original pinned Nemotron four-arm benchmark as the primary
  confirmation. Never choose the primary model after seeing results.
- Freeze common retrieval, prompts and decision logic across profiles.
  Permit documented transport and syntax adapters. Forbid benchmark-specific
  instructions, answer-bearing examples and fallback to a stronger model.
- On the same sealed tasks, run paired vanilla Pi and Trace v2 for each of
  the other three models. Schedule all runs before unblinding any results.
  This adds 1,680 assignments to the original 1,120, or 2,800 in total.
- Require the primary model to satisfy every original gate. Require at least
  two of the three additional models to meet the original absolute actionable
  recall, precision, clean-control, coverage and false-P1 thresholds, plus
  ≥10 percentage points cross-repository behavioral improvement and ≥1.5×
  actionable high-impact yield over their own vanilla baseline. For zero
  baseline yield require positive yield and report absolute gain.
- Publish every model's result, including failures. A portability pass supports
  only the profiles that individually passed. An unmeasured or unavailable
  profile remains unqualified. Never average models to conceal a weak result.

The fixed comparison alone has a nominal ceiling of 179.2 million tokens
at 64,000 per assignment. Budget development, setup and autonomous trials
separately. Start with a measured development pilot. Do not purchase or
consume the full campaign allowance without an approved budget.

## 5. Build a test suite that resists overfitting

Maintain separate development, validation, sealed confirmation and autonomous
transfer collections. Reserve additional families for future confirmations.
Before tuning, an independent curator freezes the confirmation inventory,
label commitments and access policy. The developers receive development data
and limited validation summaries only.

| Suite | Minimum | What it establishes |
| --- | ---: | --- |
| Deterministic component checks | 500 distinct assertions across ≥20 capabilities | Parsing, binding, versions, cache invalidation, isolation, accounting and recovery |
| Development laboratory | 300 distinct fault/control pairs across ≥12 architectural patterns | Diagnosis and controlled improvement |
| Transformation suite | 200 independently selected scenarios, ≥5 variants each | Robustness to irrelevant change and sensitivity to meaningful change |
| Scale suite | 5, 25, 100, 250 and 500 repositories at approximately 50k, 500k, 2M, 5M and 20M lines | Scaling curves and failure boundaries |
| Locked diagnostic benchmark | 10 unseen families, ≥3 independent repositories each, 80 faults and 200 clean controls | Paired PR and full-access comparison |
| Autonomous transfer | ≥5 additional unseen systems, ≥100 distinct verified historical or independently constructed faults | Discovery from an unhinted whole-system start |

Include finance, commerce, logistics, subscriptions, fulfillment, document
processing and other unrelated domains. Vary ownership boundaries, vocabulary,
framework age, deployment strategy and data flow. Require synchronous calls,
events, serialized compatibility, partial failures, units, rounding, ordering,
state ownership and business invariants. Include disagreements that preserve
types and field names and pass local validation.

At least half of the autonomous collection's faults must come from independently
documented historical incidents. Require ≥50 cross-repository faults and ≥50
P1/P2 faults, with ≥30 in the intersection. Include a mix of ordinary changes
with no known defects. Keep historical and constructed outcomes separate.

### Prevent accidental shortcuts

- Split by system lineage before splitting by time. Audit Git ancestry, forks,
  normalized syntax trees, method clones, application templates, shared business
  logic and dependency structures. Review suspicious overlap manually.
  Renamed copies and multiple versions of a cause count once.
- Reconstruct the deployed state immediately before the fix, including consumer
  versions and flags. Exclude later commits, issue resolutions, revealing tests,
  incident names and hidden answers from every setup and review component.
  Use exported snapshots without Git history unless approved pre-cutoff history
  is specifically required. Document possible public model-training exposure.
- Separate curator, reference validator, framework developer and blinded grader.
  Isolate their workspaces and data permissions. Independent witnesses must
  establish the legal trigger, business expectation and actual outcome.
  Replaying a developer-authored mutation flag is insufficient.
- Freeze the candidate, model profiles, budgets, prompts, tools, scoring,
  assignment order and allowed sources. No selective retries, dropped misses,
  hand-authored project exceptions or result-driven changes after lock.
- Use separate caches per arm, family and incompatible snapshot. The original
  fixed benchmark retains per-assignment isolation. For the separate deployment
  study, allow a reusable index built before target selection from the same
  eligible snapshot. Never share judgments, fixes or twin-specific facts.
- Require a blinded review of every alert and unexpected cause, plus a
  preregistered random sample of misses and non-alerts. Quarantine invalid
  labels. Preserve all original attempts. Retire a holdout once its results
  guide further development.

### Transformation and scale gates

Rename identifiers, split modules, move repositories, vary comments, introduce
plausible inactive consumers and add unrelated services. Separately restore
compatibility, add compensations, change an active version or remove necessary
deployment evidence.

Require ≥90% correct verdicts on behavior-preserving variants whose original
was correctly diagnosed. Report original accuracy and unconditional variant
accuracy alongside that conditional rate. Require ≥95% withdrawal of findings
after an independently confirmed repair and ≥95% correct uncertainty when
a necessary binding becomes unknowable. No false P1 may be introduced.
Count transformed cases as correlated observations of one cause.

Embed the same ≥100 labeled workflows at increasing scale. From the smallest
to the 2M-line tier, allow ≤5 percentage points of lost behavioral recall
and ≤5 points of lost both-endpoint retrieval. Above 2M lines, publish the
measured capacity boundary, timeouts and unsupported tiers. Report real,
generated, duplicated and irrelevant code separately. Generated volume earns
no independent generalization credit.

## 6. Establish the outcome without moving the goalposts

### A. Locked diagnostic comparison

All requirements in [V2-GOAL.md](V2-GOAL.md) and the scoring rules in
[V2-PLAN.md](V2-PLAN.md) remain mandatory. The following are the principal
thresholds for the primary profile.

| Metric | Required result |
| --- | ---: |
| Both endpoints in the first ten excerpts | ≥36/40 |
| Actionable overall, cross-repository and other faults | ≥56/80, ≥32/40 and ≥24/40 |
| HTTP/RPC and event findings | ≥14/20 each |
| Correctly routed actionable P1/P2 | ≥32/40 |
| Decisive local PR misses recovered | ≥8 |
| Behavioral gain over each full-access baseline | ≥10 percentage points overall and cross-repository |
| Clean controls flagged, false P1 and finding precision | ≤2/200, zero and ≥95% |
| Correct clean decisions and decisive decisions | ≥190/200 and ≥266/280 |
| Total tokens and high-impact yield | ≤75% of the lower baseline total and ≥1.5× the higher baseline yield |

Retain the original paired family resampling test, coverage comparisons,
parseability, no-leakage and accounting rules. Additionally require better
overall behavioral recall than the stronger full-access baseline in ≥7/10
families, and actionable cross-repository detection of ≥2/4 in every family.
Publish per-family results, worst-family performance and discordant pairs.

### B. Autonomous discovery under a fixed budget

This is the primary new transfer test. Freeze each system before revealing
any starting hints. Start each arm from the approved inventory only. No diff,
faulty file, predetermined method, bug count or incident identifier is available.
Provide equivalent snapshots and evidence permissions.

Compare vanilla Pi, frozen Trace v1, v2 with uniform selection and v2 with
targeted selection. Use a common uniform start generator for arms that require
an assigned function. Preserve each reviewer's investigation behavior.
Allocate **5 million total model tokens per system per arm**, including setup,
and a common 24-hour wall ceiling. Stop at the first ceiling. Use the primary pinned model for this study and three
preregistered seeds. Start cold per replicate and isolate caches across arms.
Report each seed and the median per system. Never pool repeated discoveries
as new defects.

| Autonomous gate for targeted v2 | Required result |
| --- | ---: |
| Known P1/P2 roots recovered | ≥40% |
| Known cross-repository P1/P2 roots recovered | ≥50% |
| Distinct verified actionable P1/P2 per million tokens | ≥1.5× the stronger vanilla/v1 baseline |
| Incremental value of targeted selection | ≥20% higher yield than uniform v2 |
| Transfer across systems | Positive yield improvement over the stronger vanilla/v1 baseline on ≥4/5 systems |
| Precision among all surfaced findings | ≥95% |
| Unsupported P1 alerts | 0 |
| Duplicate alerts reaching engineers | ≤5% |
| Median engineer adjudication time per surfaced finding | ≤15 minutes |

For each metric use the median across seeds within each system, then weight
systems equally. Apply the per-system win rule to at least 80% if more than
five systems are used. Require zero unsupported P1s across all replicates.
Count only distinct, actionable discoveries with correct priority for yield.
A zero comparison rate requires positive yield and an absolute-gain report.
Report recall for historical faults separately and require ≥30% historical
P1/P2 recall. Independently adjudicate novel findings before adding them to
yield. Never expand the frozen recall denominator after seeing results.

At the minimum scale these four arms permit up to 300 million model tokens.
Run budget and power preflights on development systems first. For a statistical
claim require a positive one-sided 95% lower bound on paired yield improvement
over both full-access baselines, resampling whole systems with 10,000 draws
and seed 40721. Publish leave-one-system-out results and an exact paired sign
test. Five systems offer limited resolution. If uncertainty remains too high,
report it and preregister more independent systems for a fresh confirmation.

### C. Cost and engineering burden

Publish both cold and warm results. Charge all model work once, including
initialization, retrieval summaries, tool descriptions, cached input,
reasoning, unsuccessful calls and verification. Track CPU, RAM, storage,
provider cost, wall time and human setup and triage minutes separately.

Add a fifth autonomous arm using targeted v2 with optional initialization
disabled. Allow only on-demand source reads and analysis, charging those
operations in full. Keep the same selector policy, using its documented
fallbacks for missing evidence. This adds up to 75 million tokens at the
minimum scale. Compare setup enabled versus disabled at equal total budgets. Report cumulative
yield at 100k, 500k, 1M and 5M tokens, including periods spent building the
index. Require setup to recover its cost in verified high-impact yield by
5M tokens on ≥80% of systems, with no regression in precision. If the setup
cannot finish within the budget, count that outcome. Do not subtract the cost
or prewarm only one arm.

### D. Private site acceptance after handoff

The lab can qualify transfer on unseen authorized proxies. Only the receiving
organization can establish performance on its own estate. Supply a local
acceptance wizard and evaluator that work without contacting the developers.

The operator should run a read-only shadow study of at least 1,000
representative starts across two unrelated systems, separately from historical
replay. Compare targeted and uniform selection at equal total budgets.
Blindly grade all alerts and a random sample of non-alerts. Measure actual
prevalence, false alerts per thousand starts, unique confirmed P1/P2 yield,
time to first useful finding, review burden and unresolved cases.

For a site recommendation require ≥90% independently confirmed engineer-facing
precision, zero false P1 alerts, ≤1 false alert per 1,000 starts and a positive
high-impact yield advantage over uniform sampling. Require the one-sided 95%
lower bound for precision to exceed 80% and the upper bound for false alerts
to be ≤1 per 1,000. Use independent units or cluster-aware bounds for repeated
workflows. With zero false alerts, roughly 3,000 independent clean starts are
needed for that upper bound. A 1,000-start pilot alone cannot establish it.
If alerts are too sparse or adjudication is unavailable, keep rollout undecided.

For perspective, at a hypothetical prevalence of one real defect per thousand
starts, 80% recall and a 1% clean-case false-positive rate imply only about 7.4%
precision. Keep internal hypotheses separate from engineer-facing alerts.
Report both queues, abstentions, uninvestigated areas and all review time.

## 7. Development sequence and stopping rules

1. **Protect evaluation integrity.** Build lineage checks, independent witness
   import, holdout isolation, provider accounting and replay first. Confirm that
   deliberate leakage, accounting gaps and tampered evidence block a pass.
2. **Establish a cold baseline.** Measure existing Trace and vanilla Pi at
   several scales. Classify failures as selection, retrieval, binding, reasoning,
   counterevidence, localization, validation, delivery or provider interruption.
3. **Build initialization incrementally.** Add one capability at a time.
   Measure both-endpoint recall and retrieval pollution before spending model
   tokens. Exercise updates, rollback and missing metadata.
4. **Run development ablations.** Separately remove or add type resolution,
   deployment links, lexical versus semantic retrieval, summaries, specialist
   routing, counterevidence, memory and adaptive stopping. Promote a change
   only after it improves its preregistered metric on multiple development
   families without material regression in precision, cost or coverage.
5. **Diagnose the ceiling.** On development misses, progressively reveal the
   right repository, file, method, causal statements and business requirement.
   Record which assistance changes the outcome. Exclude all assisted runs from
   autonomous scores.
6. **Lock and hand off.** An independent operator installs the frozen bundle.
   Run every scheduled arm, publish negative results and regenerate the report
   from a clean clone plus the protected evaluator bundle. Supply known limits,
   incident procedures and a local process for upgrading and requalifying models.

Maintain an experiment ledger with hypothesis, exact commit, model profile,
family split, random seeds, resource ceilings, setup costs, attempted work,
results, regressions and retention decision. Compare only matched cohorts.
Keep useful failures as permanent development regressions.

### Final decision

- **PASS** requires every mandatory lab gate in Sections 3–6C, including the
  original v2 benchmark, independent installation, model portability and
  autonomous transfer, with reproducible evidence and no compromised splits.
- **FAIL** applies when a valid evaluation misses any mandatory threshold.
  Preserve the results, identify the limiting stage and revise on development data.
- **INCONCLUSIVE** applies when evidence is insufficient, contaminated, interrupted
  or unmetered. Never relabel a missing result as clean. Do not retune thresholds
  after seeing confirmation results.

Report **site acceptance separately** as passed, failed, inconclusive or
unassessed. A lab pass authorizes a transfer claim for the tested profiles and
capacity range. It cannot certify the inaccessible enterprise.
