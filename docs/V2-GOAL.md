# Build prompt for Trace v2

Copy the assignment below into the implementation session. The numbers are proposed targets for a new evaluation.

---

Build and validate **Trace v2**, a general-purpose Pi reviewer for functional bugs in large, Java-heavy systems spanning independently versioned repositories. The goal is to find more distinct, consequential defects with fewer false alarms and fewer total model tokens than both vanilla Pi and the existing Trace reviewer. Prove that Trace finds contract failures a reviewer limited to the changed repository misses.

Work in the private Trace Pi Lab repository. Follow `docs/V2-PLAN.md`. Read the prior decision and results first. Implement, test, document and push the work in reviewable commits. Keep the existing dashboard and reviewer available. Make v2 opt-in. Use approved source snapshots only. Use Pi with the same pinned NVIDIA-hosted Nemotron model across comparison arms. Respect provider limits, credentials, authorized scope and run budgets. Never execute the reviewed application or model-written code. Trusted lab-owned checks run separately from the reviewer.

## Build

1. Index multiple repositories at exact revisions. Trace callers, APIs, events, fields, units, versions, adapters and state transitions. Include Java and at least one other language. Cache evidence with provenance and invalidate it after dependent changes.
2. Support PR review and seeded exploration. Test targeted sampling against uniform sampling. Select the relevant specialty from contracts, state, financial calculations, inconsistent implementations, failure handling and business invariants. Retrieve compact evidence before model calls. Test added skills, knowledge sources and connectors individually.
3. Generate a falsifiable hypothesis, seek counterevidence, verify independently, deduplicate by root cause and rank by business impact. Every cross-repository finding must show both revisions and source locations, what one side sends, what the other requires, a legal trigger, expected and actual user outcome, priority and evidence. Distinguish clean, uncertain, incomplete, candidate, refuted and verified outcomes.
4. Enforce shared time, tool and token ceilings across all passes. Detect loops and throttle retries. Add a dashboard comparison view, evidence drill-down, pause/resume, exports, offline replay, operator documentation, negative results and a prioritized backlog.

## Prove it

First demonstrate an independently versioned producer breaking an unchanged consumer despite a locally passing PR. Include a compatible adapter that prevents the failure, a migrated consumer, a safely unused route and an event-driven example. Then freeze one candidate on development data and a separate blind evaluation with ten unseen application families. Each must connect at least three independent repositories. At least two families must cross a language boundary.

Schedule **280 assignments per arm**. Use 80 distinct faults, including 40 genuine cross-repository faults split evenly between HTTP/RPC and events, plus 200 clean controls including every correct twin. Exactly 40 faults must be independently labeled P1/P2. Use the same starting tasks and limits for PR-only review, vanilla Pi, frozen Trace v1 and Trace v2. All except PR-only get access to the same applicable snapshots. Hide labels, future fixes and test oracles. Never hint which neighbor is affected.

A **behavioral hit** requires an independently reproduced user-visible failure, valid trigger and correct root cause. An **actionable hit** additionally requires accurate source evidence, including both sides of a cross-repo contract. Count each root cause once. Grade these separately so citation improvements cannot masquerade as new discoveries. Classify unsupported alerts as false positives. Preserve errors and abstentions in the denominators.

## Definition of complete

Declare **PASS** only when every condition below holds on the locked evaluation.

| Test | Required result |
| --- | --- |
| Cross-repo retrieval | The first ten excerpts include both relevant endpoints for at least 36 of 40 cross-repo faults. |
| Actionable findings | At least 56/80 overall, 32/40 cross-repo, 24/40 other and 32/40 independently labeled P1/P2 faults correctly routed to P1 or P2. At least 14/20 each for HTTP/RPC and events. |
| Added value over local PR review | At least eight actionable cross-repo hits where PR-only reached a decisive verdict but missed the behavior. Exclude timeouts and abstentions from that credit. |
| Genuine improvement | Behavioral recall improves by at least 10 percentage points both overall and on cross-repo faults versus **each** full-access baseline. The paired family resampling check in the plan must be positive. No drop in high-impact behavioral hits versus either baseline. |
| False alarms | At most 2/200 clean controls flagged, zero false P1 alerts and at least 95% precision across all surfaced, deduplicated findings. Flag fewer clean controls than each full-access baseline, allowing a tie only at zero. Report any tie as parity. |
| Coverage | At least 190/200 correct clean decisions, no fewer than either full-access baseline, and at least 266/280 decisive v2 decisions. A clean decision on a faulty case is a miss. |
| Token efficiency | Use at most 75% of the lower full-access baseline token total. Deliver at least 1.5 times the higher baseline rate of distinct actionable P1/P2 bugs per million tokens. Count all model work, including preprocessing, context, cached tokens, reasoning, verification, retries and failed calls, without double-counting. If both baseline rates are zero, require positive yield and report the absolute gain. |
| Valid comparison | Issue every scheduled assignment. Require at least 275/280 parseable verdicts per arm, complete usage accounting and no label leakage. Show provider failures separately. Do not retry selectively, exclude misses or tune on the holdout. |
| Reproducibility | From a clean private clone, automated tests pass, offline replay reproduces every credited finding and clean label, and the published ledger regenerates all scores. Supply commit IDs, per-family results, resource use, known limitations and the exact reproduction commands. |

If the evidence is invalid or insufficient, report **INCONCLUSIVE**. If the evaluation is valid and any quality or efficiency gate fails, report **FAIL**. In either case preserve the results, identify the limiting stage and leave the existing reviewer as default. Revise on development data and use a fresh holdout for a new confirmation. Do not declare success simply because implementation or testing ended.

A PASS establishes the lab goal only. Before claiming production readiness, complete the separately authorized real-project shadow study in the plan. Report that status separately. Never infer real-world performance from generated line counts.
