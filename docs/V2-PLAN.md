# Trace v2 implementation and evaluation plan

[Copyable assignment and acceptance criteria](V2-GOAL.md) · [Prior decision](DECISION.md) · [Prior results](../results/README.md)

**Decision to make** — Can a team use Pi to find more consequential functional regressions per million tokens across independent projects, while spending fewer total tokens and sending fewer false alarms to engineers?

The targets in this plan are proposed release criteria. They are not results. [The previous comparison](../results/confirm01/) produced 9 versus 2 complete reports but 11 versus 8 reproducible examples. A better citation can change the report score without finding a new failure. The [earlier routing fixture](ROUTES.md) used one Java process. It did not establish cross-repository performance.

## 1. Prove the hard case first

Start with a small, reproducible vertical slice. Use separate Git repositories, independent build manifests and immutable revisions. A Java reservation service changes a success response from `reservationId` to `holdId`. Its local tests and PR pass. An unchanged checkout client still reads `reservationId`. At the deployed versions a valid paid checkout can no longer confirm the reservation.

| Version combination | Expected decision |
| --- | --- |
| Old producer and old client | Clean |
| New producer and old client, with no translation | One finding naming both revisions, the mismatched field and the failed confirmation |
| New producer and old client behind a gateway that restores the old name | Clean |
| New producer and migrated client | Clean |
| New producer and a different client on an unused route | No claim about that client |
| Missing deployment evidence with conflicting plausible versions | Uncertain, with the missing fact recorded |

Give the agent the changed PR and a manifest of available snapshots. Hide the affected neighbor, tests, patch and expected result. Repeat from the unchanged consumer, then with an event producer and a subscriber. Include a mixed-language client. A reference checker outside the review mount must reproduce the broken case and confirm the compatible cases. A route match alone earns no detection credit.

**Exit** — Run the slice from a clean clone. The UI opens both exact revisions, shows the value on each side, and explains how a real operation succeeds or fails. A changed adapter invalidates the old decision. Use this slice for development only.

## 2. Establish the baseline and build the blind test set

Freeze the current Trace reviewer and stock Pi before tuning. Add adapters only for input mounting, logging and output normalization. Preserve each reviewer's search strategy. Test both reviewers against their existing fixtures. A shim that supplies the missing consumer would invalidate a baseline.

Begin development with at least 24 labeled fault/clean pairs outside the final sample. Build the holdout using ten independent application families from different domains, teams or independently implemented systems. Keep every member of a family in the same split. Do not count renamed copies, extra directories, generated filler or the same defect seen from another starting point as independent evidence.

| Per held-out family | Across ten families |
| --- | ---: |
| Two HTTP or RPC regressions across independent repositories | 20 |
| Two event or serialized-message regressions across independent repositories | 20 |
| Four other functional regressions | 40 |
| One correct twin per regression | 80 |
| Six more compatible cross-repo changes and six more difficult local controls | 120 |
| **Assignments per arm** | **280** |

Use four independently labeled P1/P2 faults per family, two cross-repo and two other. This gives 40 high-impact faults. Keep the remaining 40 faults at P3/P4. Cover state transitions, retries, ordering, partial failures, financial calculations, unit conversions, conflicting implementations and business rules. At least two families must cross a language boundary. Use different application structures and vocabulary. All input and output shapes are valid, including non-numeric payloads.

Make each family a connected system of at least three independently versioned repositories, with separate owners or service boundaries and at least two consumers of a shared contract. At least ten cross-repo faults must depend on an intermediate gateway, queue, adapter or state owner. Include multiple versions in use at once and unrelated but plausible matches. Publish actual service counts, production methods, distinct contracts, active call depth and non-generated lines separately from navigation noise. Benchmark a cold index, a one-repo update and a warm lookup. Do not describe a stress corpus as an enterprise deployment.

For cross-repo faults, half the changes originate on each side. Include multiple consumers with different deployed versions, retired routes, schema defaults, aliases, compatible extensions, dead code, tenant flags, optional fields and compensating actions. Use version-pinned contracts and deployment facts, never assume that every repository's default branch runs together. Require a replayable regression or equivalent independent check for each label, including the clean twin. Grade impact from a rubric fixed before model output. Core journey failure, material GMV impact or broad disruption can justify P1. Ordinary clear failures are P2, consequential edge cases P3 and minor unlikely issues P4.

**Exit** — Publish a hashed manifest of case IDs, input snapshots, splits, dependency versions, grader version and budgets. Store labels and checks separately. No fixes, future commits, benchmark names, expected answers or sibling snapshots in agent context. Freeze the holdout before tuning and do not look at its results until the candidate is locked.

## 3. Retrieve only the evidence needed for a decision

Build a persistent, incremental index keyed by repository, revision, symbol, source span and contract version. Use Java first and a second consumer language such as TypeScript. Separate language adapters from the common representation of calls, serialized fields, events and state transitions.

- Link callers, producers, consumers, route templates, HTTP methods, schema versions, event topics, serializers, generated clients, deployment configuration, tests permitted for review and similar implementations.
- Record source and confidence for each link. Distinguish static possibility from an active route. Retain alternative consumers when resolution is ambiguous. Include gateway transformations and configuration conditions.
- Reuse the existing parsers and [packet builder](PACKETS.md). Start with the smallest connected path from public promise through write and final result. Assign stable statement IDs. Expand only for a named missing fact.
- Cache verified facts and prior outcomes with their dependencies. Invalidate affected links, packets and decisions when a producer, consumer, contract, adapter or deployment changes. Isolate each benchmark assignment and arm. Never reuse judgments across twins.
- Use deterministic code for joins, schema comparisons and arithmetic where possible. Add a skill, knowledge source or read-only MCP lookup only after an ablation demonstrates useful evidence unavailable more cheaply. Account for all model-generated indexing and tool descriptions.

**Exit** — On development fixtures, show how the relevant pair was found, how a similarly named inactive consumer was excluded and how a source change invalidated downstream results. Measure both-endpoint retrieval in the first ten excerpts, context tokens, indexing time and stale hits separately from diagnosis.

## 4. Discover, disprove and verify

Offer two modes. PR mode starts from a diff and follows affected uses into other projects. Exploration mode samples a service, then a method or state transition. Compare uniform sampling with an initial mix of 30% contract changes, 25% state changes, 20% inconsistent implementations, 15% change history and 10% random exploration. Apply the percentages to distinct starts. Record the seed and selection reason. Keep selection out of the fixed-target quality comparison.

Route each target to the smallest relevant check from six specialties — service contracts, state transitions, money and units, inconsistent implementations, failure handling and business invariants. A specialty can be a deterministic check or a short prompt. Avoid six model calls per target.

1. Collect the public promise, applicable producer and consumer, state owner and relevant transformations. Identify the smallest legal example that distinguishes the suspected behavior.
2. Ask Pi to derive the expected and actual outcome. Let it return clean or uncertain. A second bounded pass is justified only by missing evidence or a concrete unresolved high-impact claim.
3. Search for counterevidence, including aliases, defaults, guards, retries, compensation and later corrections. Reject contradicted claims. If the active version is unknowable, say what is missing.
4. Resolve statement IDs against the indexed revision. For cross-repo findings show both sides, values, direction, versions, user impact, priority and reproduction. Group duplicate symptoms under one causal defect while retaining the affected consumers.
5. Keep candidate, independently verified, refuted, clean, uncertain and incomplete states separate. Run only trusted lab-owned validators outside Pi. In static reviews, require independent evidence before changing a candidate to verified. Model agreement and matching quotes alone are insufficient.

Use these initial limits for the **entire assignment**, including any second pass. Allow 180 seconds, 75 seconds idle, 14 assistant messages, 20 tool starts and 64,000 cumulative reported tokens. Start with 4,096 output and 1,024 requested reasoning per call. Count model requests and wait time. Stop three repeated cycles of length one to three, three consecutive tool errors or six calls without new successful evidence. Test that paging and changed observations remain possible. Honor retry delays, pause after three successive rate limits and stop on explicit quota exhaustion. Never relabel a timeout as clean.

**Exit** — The same harness handles an unfamiliar API, a non-numeric event, a stateful sequence and a local calculation without benchmark-specific prompts. A replay demonstrates a deduplicated failure and a rejected lookalike. Each decision includes its evidence and resource use.

## 5. Compare the four review conditions fairly

| Condition | Materials |
| --- | --- |
| PR-only reference | The normal diff, changed repository and its local documentation. No neighboring repository. This models the information available in a local review. |
| Vanilla Pi | The same starting task plus read-only access to all applicable repositories. No custom context or skills. |
| Frozen Trace v1 | Existing review process with the same available snapshots and starting task. |
| Trace v2 | Same snapshots and task, with the proposed retrieval and review changes. |

Use one pinned hosted model, Pi version, common per-case ceilings and randomized order within each matched case. Compare additional models separately. Test changes one at a time on development data. Freeze one candidate, its prompts, tools, allowed inputs, cache policy, scoring and run order. Use identical IDs and revisions across conditions. Run 280 assignments per arm, 1,120 scheduled in all. Estimate required quota in a small preflight and checkpoint progress. Do not assume the prior eight-hour budget covers a new campaign.

Score behavioral discovery before source formatting. A blinded independent grader must match a distinct cause, a legal trigger and an externally observable failure confirmed by the checker. A PR-only reviewer can earn that credit without naming a path it could not see. Separately score actionable evidence, which requires precise source references, both sides when applicable and a causal explanation. Show misses at retrieval, reasoning, localization, validation and delivery individually. Have a blinded reviewer adjudicate unmatched claims and a sample of misses. Preserve every attempt, including errors. No favorable resubmissions.

Count all input, output, cache and reasoning tokens once, including discovery, model-based preprocessing, verification, failures and retries. Charge cold-start work to its own arm. Report warm-cache performance separately. Count deterministic indexing time, storage and wall latency separately. Unbounded missing usage prevents a token-efficiency claim. Do not let the candidate skip tasks the baselines had to review.

### Scoring rules

- Count a decisive verdict only for an explicit clean or defect decision. Uncertain is a valid parsed verdict. A transport error, invalid report, missing result or loop stop is incomplete. Neither uncertainty nor incompleteness earns a clean decision. A clean control is flagged if any defect is surfaced against it.
- Match findings to labels one to one. Precision is independently confirmed distinct findings divided by all distinct findings shown to an engineer, including unsupported claims about faulty cases. Record the number of duplicate reports separately. A claim shown as a candidate still counts. An unexpected reproducible defect goes to blinded adjudication. If it invalidates a label, quarantine the sample and mark the evaluation inconclusive.
- Score high-impact yield using the independent P1/P2 labels. Require the system to route those credited high-impact hits to P1 or P2. Count a P1 claim contradicted by the grade as a false P1 escalation. Report both class confusion and affected journeys. The model cannot increase its score by predicting high severity more often.
- Define recall as distinct confirmed causes divided by all assigned faults in the stratum. Compare the same denominator for every arm. For the paired resampling check, draw ten families per replicate with all their cases, retaining the pairing across arms. Use the nearest-rank fifth percentile and require it to be strictly above zero.
- Publish cold-start total tokens and the number of distinct actionable high-impact hits times one million divided by that total. Use provider totals when complete and include any uncaptured model work through reconciled metering. If usage is missing or cannot be reconciled for any arm, label efficiency inconclusive.

**Exit** — Apply the [release gates](V2-GOAL.md) to the locked sample. For uncertainty estimates, resample complete application families with replacement 10,000 times using seed 40721. On each draw compute the minimum paired recall improvement over both full-access baselines across overall and cross-repo recall. Report the fifth percentile of those minima as a conservative decision check. Publish per-family results and discordant pairs. Never aggregate repeated runs as independent bugs.

## 6. Ship an auditable experiment, then assess production use

Add an opt-in experiment view to Trace. Preserve the existing LAN UI and queue defaults. Show assignment coverage, linked repositories and revisions, retrieved evidence, cause, user impact, disposition, token usage by stage, provider failures and paired comparisons. Let an operator pause, resume, cancel and export a run. Provide plain-language tooltips. Test the CLI, browser, stop/restart, stale data, model selection and offline replay from a clean clone. Update the field guide, failures and backlog in the project repository. Exclude credentials, raw provider messages, customer source, restricted snapshots and hidden labels from published artifacts.

The balanced lab cannot establish production precision. At a hypothetical one defect per thousand starts, even a 1% false-alarm rate would produce about ten false alarms per thousand. Before recommending deployment, run a separately authorized, read-only shadow evaluation on at least 1,000 representative starts across two unrelated real multi-repo systems. Replay historical functional regressions separately. Compare the targeted selector and uniform sampling at equal *total* token budgets. Blindly adjudicate every alert and a random sample of non-alerts. Report unique verified P1/P2 defects per million tokens, false alerts per thousand starts, review minutes and coverage. If the evidence is sparse, report the uncertainty and leave rollout undecided.
