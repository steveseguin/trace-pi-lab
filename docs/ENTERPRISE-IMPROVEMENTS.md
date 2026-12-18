# Trace enterprise improvement roadmap

**17 December 2026 · Development proposal · Qualification remains INCONCLUSIVE**

The goal is to give Trace an approved inventory of 100 unfamiliar repositories, allow bounded initialization, and have Nemotron independently discover a consequential, previously documented cross-repository defect. Withhold the service, file, method, workflow, expected defect count and incident history. The receiving organization must be able to do this without developer access or a stronger model at deployment.

Optimize for **unique, independently verified, actionable P1/P2 root causes per million total model tokens**. Measure cross-repository discovery separately. Keep precision, false P1 alerts, coverage, setup effort and cost visible even when yield improves.

Start with **benchmark diversity, enterprise knowledge acquisition and counterevidence verification**, in that order. Better testing lets us tell whether an improvement transfers. Better knowledge gives a smaller model the evidence it needs. Verification protects engineers from plausible claims that fail when traced back to legal inputs.

This roadmap adds development objectives to [the enterprise transfer plan](ENTERPRISE-TRANSFER.md), [v2 plan](V2-PLAN.md) and [v2 acceptance criteria](V2-GOAL.md). All existing acceptance criteria remain in force. The additional targets below are proposals to freeze before the corresponding experiments. The [operator guide](ENTERPRISE-OPERATIONS.md) describes what works today.

## Current assessment

| Capability | Evidence or limitation | Priority |
| --- | --- | --- |
| Large-scale indexing | Promising on generated inventories up to 500 repositories and 20 million lines | Medium |
| Incremental updates | Promising across 1,000 controlled refresh checks | Medium |
| Installation and deployment | Functional development kit tested by its developers on one host | Medium |
| Cross-repository dependency resolution | Limited static links and operator-supplied deployment information | Critical |
| Business rule understanding | Rudimentary extraction, limited evidence of intended behavior | Critical |
| Autonomous investigation targeting | Early implementation with seeded starts and fallbacks | Critical |
| False-positive prevention | A repaired event path still produced an unsupported hypothesis | Critical |
| Real-world benchmark diversity | Insufficient independent systems and historical defects | Critical |
| Nemotron reasoning | Encouraging on a small, correlated pilot | High |
| Model portability | Unqualified | High |

In the [enterprise pilot](../results/enterprise-dev/README.md), Trace started at the relay and recovered the Java producer and JavaScript consumer. The revised reviewer found both faulty paths, cleared the repaired HTTP path and withheld a claim on the repaired event path. These variations share one underlying cause. They establish neither generalization nor an independent precision estimate.

## Ten priorities

### 1. Build a harder, more diverse development laboratory

Source independently developed systems with different frameworks, ownership boundaries, domain vocabulary, release practices and architectural conventions. Aim for 20 independently sourced development application families, 500 distinct development defects and 2,000 difficult clean controls. At least 250 defects should cross repository boundaries and at least 150 should reconstruct historical incidents. Report the intersection. Reserve additional untouched families for independent evaluation.

| Domain | Failure classes to exercise |
| --- | --- |
| Banking | Settlement, rounding, duplicate transactions |
| Insurance | Effective dates, eligibility, policy amendments |
| Logistics | Partial deliveries, ordering, inventory reconciliation |
| Retail | Discounts, refunds, tax calculations |
| Healthcare administration | Scheduling, authorization, record consistency |
| Subscriptions | Renewals, cancellations, prorating |
| Manufacturing | Unit conversions, reservations, scheduling |
| Telecommunications | Usage aggregation, billing periods |
| Document processing | Versioning, state transitions, retention |
| Enterprise ERP | Synchronization, reconciliation, ownership |
| Accounting | Currency, ledger balancing, reversals |
| Travel | Reservations, compensation, partial failures |

Count renamed copies, generated variants and multiple symptoms of a root cause once. Preserve the existing requirement for at least 300 distinct fault/control pairs across at least 12 architectural patterns. Include disagreements that preserve field names and types and pass local validation. Make controls difficult by retaining apparently incompatible integrations with valid adapters, defaults, alternate versions or compensations.

For historical defects, reconstruct the pre-fix deployment, remove future evidence and establish expected and observed behavior from independent witnesses. Keep constructed defects and historical incidents separate in reports.

### 2. Develop an enterprise knowledge graph

During initialization, connect repositories, modules, implementations, calls, service contracts, transformations, business entities, rules and customer journeys. Make each relationship inspectable in both directions.

```mermaid
flowchart TD
    A[Repositories] --> B[Services and modules]
    B --> C[Functions and implementations]
    C --> D[Calls and dependencies]
    D --> E[Service contracts]
    E --> F[Data transformations]
    F --> G[Business entities]
    G --> H[Business rules]
    H --> I[Customer journeys]
    I --> J[Investigation opportunities]
```

For Java, prioritize Spring dependency injection, interfaces and concrete implementations, overloads, inheritance, Maven and Gradle dependencies, DTOs and serialized field aliases, JPA entities and persistence operations, Kafka producers and consumers, REST and gRPC contracts, configuration-dependent implementations, transactions and compensation boundaries. Include non-Java consumers.

Retain the source revision and span, environment, deployed version, dependencies, confidence, alternative bindings and reasons for each relationship. Distinguish active, inactive, possible and unknown links. Ask operators bounded factual questions about unresolved deployment information. Keep assisted and unassisted setup results separate. Retest links after source, configuration, schema, analyzer or model changes.

### 3. Reconstruct business rules

Build a searchable business invariant registry during initialization. The following are illustrative hypotheses for a particular system. Each requires evidence before adoption.

| Candidate rule | Evidence to seek |
| --- | --- |
| Refunds cannot exceed captured payments | Payment implementation, documentation and tests |
| Cancelled reservations release inventory | Cancellation service and inventory consumer |
| Monetary amounts use minor currency units | Schema and calculation implementations |
| Completed shipments cannot return to pending | State transition definitions |
| An operation may be retried without duplicating its effect | Event processing and persistence logic |

Distinguish documented requirements, observed behavior, operator assertions, inferred expectations and unresolved contradictions. Common behavior alone cannot establish the intended rule. Store supporting and conflicting evidence, applicable versions and exceptions. Investigate disagreements by following the actual legal workflow to its final state.

### 4. Give Nemotron smaller, focused reasoning tasks

Use deterministic software for dependency traversal, source selection, schema comparison, arithmetic, field mapping, version resolution, citation validation, deduplication and investigation history. Ask the model to explain the behavioral consequence and disprove its own hypothesis using selected evidence.

For example, consider a producer that returns cents, a transformation that passes the value through unchanged, and a consumer that interprets it as dollars. The documented requirement is to refund the original captured amount. Ask whether a reachable transaction actually takes this path, whether any further conversion or guard applies, and what amount the customer receives. Require a concrete numeric example and source citations.

Compare 2K, 4K, 8K, 16K and 32K token packets within each model's supported context. Hold cases, source permissions, budgets, seeds and grading constant. Record both-endpoint retrieval, behavioral and actionable detection, omitted counterevidence, precision, latency and total usage. Select packet sizes on development data and freeze them before confirmation.

### 5. Implement specialized investigation strategies

Use a deterministic router to choose the smallest relevant investigation. Record routing errors and the cost of any escalation.

| Investigator | Focus |
| --- | --- |
| Contract | Incompatible producers and consumers |
| Data flow | Lost, transformed or misinterpreted values |
| State | Invalid transitions and inconsistent lifecycle states |
| Financial | Rounding, units, precision and reconciliation |
| Temporal | Time zones, expiry, effective dates and ordering |
| Recovery | Retries, compensation and partial failures |
| Consistency | Divergent implementations of equivalent behavior |
| Concurrency | Lost updates and duplicate business operations |
| Migration | Compatibility between deployed versions |
| Journey | End-to-end customer-visible outcomes |

Compare each specialist with a common general reviewer on matched cases. Avoid running every investigator against every function. Retain a specialist only after measuring its incremental value across unrelated development families.

### 6. Attempt to disprove every consequential finding

The pilot assumed a message could lack a field that the active producer always supplied. Preserve the failure as a regression case. Make reachability and counterevidence explicit before surfacing alerts.

```mermaid
flowchart TD
    A[Candidate defect] --> B{Reachable trigger?}
    B -->|No| R[Refuted]
    B -->|Unknown| U[Uncertain]
    B -->|Yes| C{Active dependency?}
    C -->|Unknown| U
    C -->|No| R
    C -->|Yes| D{Transformation or compensation?}
    D -->|Corrects behavior| R
    D -->|Unknown| U
    D -->|No correction| E{Observable incorrect result?}
    E -->|Insufficient evidence| U
    E -->|No| R
    E -->|Supported| F[Candidate for independent verification]
```

Require every consequential finding to establish all eight elements.

1. A legal starting input or event sequence.
2. A reachable execution path from that input.
3. An active deployment relationship when services interact.
4. An expected outcome supported by independent evidence.
5. A demonstrably different actual outcome.
6. A meaningful user or business consequence.
7. Consideration of contradictory evidence, aliases, defaults, retries and later corrections.
8. A reproducible regression scenario with both revisions and causal source spans where applicable.

Reserve a bounded second pass for disputed or particularly consequential findings. Preserve refutations and uncertainty. Withholding an unsupported alert is an abstention. Only independent verification can establish a confirmed defect.

### 7. Improve autonomous investigation targeting

Prioritize frequently changed service contracts, shared business entities, multiple implementations of the same operation, complex transformations, recently changed dependencies, inconsistent handling of equivalent events, high fan-in or fan-out, partial failure and recovery paths, documentation disagreements and critical workflows spanning repositories.

Compare uniform service-first sampling with the proposed starting mix of 30% contracts, 25% state, 20% inconsistent implementations, 15% historical churn and 10% random. Use only authorized pre-cutoff history. Log fallbacks and uninvestigated services. Test each signal independently at the same total budget.

Set a stretch objective of at least twice the independently verified high-impact yield of uniform investigation. Retain the existing minimum gate and publish absolute counts when baseline yield is zero.

### 8. Give Trace persistent investigation memory

Retain previously investigated workflows, confirmed and rejected hypotheses, known valid exceptions, established business rules, examined dependency paths, unresolved questions and changes that invalidate earlier conclusions.

Fingerprint the source and dependencies behind each conclusion. Revisit affected investigations after an update, block stale findings, and compare incremental results against clean rebuilds. Keep a random audit sample of skipped work to detect harmful suppression. Isolate memory across evaluation arms, families, incompatible snapshots and replicates. Never let a repaired twin's result reach its faulty counterpart.

### 9. Build a stronger experimental dashboard

The dashboard should show which strategies discover consequential defects, which models produce false positives, where tokens are spent, which services remain unexplored, which specialists perform poorly and why particular defects were missed. Compare setup enabled and disabled, cold and warm operation, and performance before and after a change on unrelated families.

| Failure category | Engineering response |
| --- | --- |
| Selection | Improve investigation targeting |
| Retrieval | Improve indexing and context selection |
| Binding | Improve dependency resolution |
| Reasoning | Improve decomposition and model instructions |
| Counterevidence | Improve verification |
| Localization | Improve source attribution |
| Delivery | Improve output formatting and recovery |
| Accounting | Improve metering and budget enforcement |

For every experiment retain the hypothesis, commit, exact model profile, split, seeds, resource ceilings, setup cost, assignments, usage gaps, outcomes, regressions and retention decision. Compare matched cohorts. Show internal hypotheses separately from alerts reaching engineers. Include review burden and worst-family outcomes.

### 10. Establish blind evaluation

| Collection | Purpose |
| --- | --- |
| Development | Frequent experimentation, debugging and regression checks |
| Validation | Selecting promising improvements using limited summaries |
| Confirmation | Independent evaluation of a frozen candidate |
| Transfer | Unfamiliar systems installed by independent operators without developer support |

Split by system lineage before time. Audit Git ancestry where authorized, normalized syntax, method clones, templates, shared business logic and dependency structure. Separate curator, witness, developer and blinded grader responsibilities. Retire confirmation systems once their results guide development. Publish failures and preserve every attempt.

Test identifier renames, repository moves, framework changes, unrelated services, synchronous calls replaced by events, legitimate adapters, missing deployment information and plausible inactive implementations. Have an independent evaluator classify which transformations preserve behavior, repair a defect or make the outcome unknowable. Count correlated variants as one cause. Report original accuracy, conditional and unconditional transformation accuracy, repair withdrawal and correct uncertainty separately.

## Model strategy and proposed Luna budget

| Model | Responsibility |
| --- | --- |
| Nemotron | Primary investigator, production target and optimization baseline |
| GLM Flash | Independent model comparison |
| Qwen | Generalization and portability testing |
| DeepSeek | Generalization and portability testing |
| GPT Luna | Development assistance, difficult test construction and independent critique |

| Proposed Luna allocation | Ceiling |
| --- | ---: |
| Diverse development scenario construction | $45 |
| Independent counterexample generation | $35 |
| Analysis of failed Nemotron investigations | $40 |
| Alternative knowledge extraction experiments | $30 |
| Experimental design and implementation assistance | $25 |
| Reserve for unexpected limitations | $25 |
| **Total** | **$200** |

This is a proposed spending ceiling. It does not document any purchase or usage. Require independent witnesses for Luna-generated judgments and keep stronger-model assistance out of production investigations. Count all setup, investigation, verification, retry and failed-request usage. Record missing usage explicitly. Freeze the model identifiers, configuration, pricing and tool capabilities before formal comparison.

## Additional engineering objectives

| Objective | Proposed target |
| --- | ---: |
| Targeted versus uniform high-impact discovery yield | ≥2× |
| Correct causal chain reconstruction | ≥90% |
| Relevant evidence retrieved before inference | ≥95% |
| Correct rejection of apparently incompatible but valid integrations | ≥98% |
| Duplicate investigations avoided | ≥90% |
| Reduction in repeated investigation token consumption | ≥70% |
| Detection retained after irrelevant architectural changes | ≥90% |
| Performance degradation on unfamiliar frameworks | ≤10 percentage points |
| Incorrectly inferred business rules presented as established facts | Zero |
| Verified findings independently reproducible | ≥95% |
| Initialization investment recovered | Within 5M total tokens |
| Production dependency on stronger models | Zero |

Preregister the denominators, evidence requirements, baseline, treatment of abstentions and statistical tests. Compare repeated work with memory disabled on an identical sequence of changes. Verify that skipping duplicate work preserves detection. Measure initialization payoff against the same engine with optional setup disabled, including the cost of setup and unsuccessful calls.

## Development sequence

| Phase | Work |
| --- | --- |
| 1 | Expand the benchmark and establish independent evaluation safeguards. |
| 2 | Measure current Nemotron performance and classify failures. |
| 3 | Improve structural resolution and enterprise knowledge acquisition. |
| 4 | Implement business invariants and cross-service data-flow tracing. |
| 5 | Introduce specialized investigators and counterevidence verification. |
| 6 | Optimize autonomous targeting, persistent memory and token consumption. |
| 7 | Run controlled comparisons across all four production model families. |
| 8 | Conduct blind transfer testing and independent installation qualification. |

Begin with a frozen baseline, matched difficult controls and independently witnessed examples. Investigate failures by progressively revealing the correct repository, file, method, causal statements and requirement on development cases only. Exclude every assisted run from autonomous scores. Promote changes only after measuring transferable improvement, costs and regressions.

The decisive demonstration starts from the inventory alone and ends with a reproducible explanation of the legal trigger, deployed connection, causal statements and customer-visible outcome. Independent site acceptance remains the receiving organization's decision.

## Appendix — Nemotron usage through 17 December 2026

**4,900,968 reported tokens across 338 recorded attempts** using Nemotron 3.5 Lightning 30B A3B. The latest enterprise work accounts for 15,409 tokens. The preceding Trace v2 pilot accounts for 44,390, giving 59,799 across these two pilots. Both are included in the cumulative figure.

| Experiment | Recorded attempts | Reported tokens | Record |
| --- | ---: | ---: | --- |
| budget01 | 20 | 123,630 | `results/budget01/trials.csv` |
| confirm01 | 48 | 1,277,854 | `results/confirm01/trials.csv` |
| dev01 | 8 | 282,262 | `results/dev01/trials.csv` |
| dev02 | 64 | 1,657,112 | `results/dev02/trials.csv` |
| journey01 | 6 | 93,157 | `results/journey01/trials.csv` |
| paced01 | 13 | 61,658 | `results/paced01/trials.csv` |
| packet01 | 12 | 27,861 | `results/packet01/trials.csv` |
| routes01 | 18 | 148,516 | `results/routes01/trials.csv` |
| single01 | 40 | 164,748 | `results/single01/trials.csv` |
| skills01 | 80 | 855,059 | `results/skills01/trials.csv` |
| Transport diagnostics | 6 | 131,370 | `private/lab/shapes.jsonl` |
| Standalone smoke test | 6 | 17,942 | `results/scoped-smoke.csv` |
| Trace v2 pilot | 11 | 44,390 | `results/v2-pilot/measurements.json` |
| Enterprise pilot | 6 | 15,409 | `results/enterprise-dev/` |
| **Total** | **338** | **4,900,968** | |

The ten numerical studies contributed 4,691,857 tokens. Their CSV totals agree with the private trial logs. The standalone smoke test, v2 pilot and enterprise pilot bring the subtotal reproducible from the repository's results directory to 4,769,598. Six additional transport diagnostics contributed 131,370 from the local metrics log.

These are recorded usage counters, including reported tokens on unsuccessful attempts. Cached and reasoning tokens are not added again. Count each attempt once, even when its metrics appear in multiple logs, SQLite databases, summaries or copies of the checkout. The transport diagnostics and smoke test used the harness default model. The Trace v2 pilot used the pinned Nemotron profile. The local test endpoint's synthetic usage is excluded.

This is a lower bound for documented project usage. Health checks, unlogged probes and usage missing from interrupted responses cannot be recovered from these records. No provider billing statement or account-wide balance was consulted. This is separate from the proposed Luna budget.
