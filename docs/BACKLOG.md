# Experiments awaiting evidence

## Trace v2 confirmation prerequisites

1. Establish an independent curator and blinded adjudicators. Seal ten unseen families before candidate tuning.
2. Reconcile failed NVIDIA calls and validate pacing on development work before reserving the full budget.
3. Isolate prompt shape, deployment hints, retrieval and second-pass effects. Measure inactive-path claims, severity stability and decisive clean coverage.
4. Complete the [locked comparison](V2-OPERATIONS.md#independent-confirmation) and preserve every unsuccessful result. Keep real-project shadow validation separate.

Do not change more than one component during an ablation. Record the build, paired input IDs, stopping rule, evidence, trade-offs and negative results. Keep the confirmation sample out of tuning.

| Order | Idea | Comparison and decision |
| --- | --- | --- |
| 1 | Distinguish model mistakes from report parsing | Count valid JSON, extra surrounding text, empty answers, truncated streams and ambiguous multiple objects. Replay a deterministic parser against the same final answers. Never silently alter verdicts. |
| 2 | Measure time and reasoning allocation | Compare matched vanilla at the provider default and a limited reasoning budget. Compare short and long runs under the same total workload. Require higher verified yield per hour and stable false alarms. |
| 3 | Focused procedural skill | Compare inline checklist, automatic skill discovery and explicit skill invocation. Track activation and loaded tokens. No access to grading artifacts. |
| 4 | Harder service boundaries | Add independently authored stateful workflows with retries, compensation, serialization, out-of-order events and multiple consumers. Keep clean controls that look suspicious. Measure witness replay and exact location separately. |
| 5 | Target selection | On known labels, compare uniform cluster then function with a mixture of random, high fan-in and changed interface starts. Reserve a random sample for prevalence. Count distinct root causes, not repeated findings across callers. |
| 6 | Small knowledge base | Index only statements grounded in current schemas, endpoint descriptions and call sites. Include revision, owner, source path and freshness. Compare stale, absent and current context on a sandbox. Never index expected answers. |
| 7 | Add a connector only when warranted | Compare a bounded local route lookup with the same query via a read-only MCP server. Measure setup tokens, relevance and latency. Keep it disabled if it merely duplicates local search. |
| 8 | One recovery attempt | Compare a single redirection or a fresh attempt with hard stop on known looping tasks. Reuse the time left, disclose each salvage and count additional false alarms. |
| 9 | Independent replication | Test previously published functional regressions with triggering tests, licensed snapshots and explicit scope. Verify a clean twin. Keep fixes, history and tests hidden from the reviewer. Compare with the current two-stage Trace runner on a common schema before deployment. |
| 10 | Blinded human check | Sample both misses and claimed detections. Hide model and arm. Review business meaning and severity separately from execution. Codex can assist triage when available. Never assume a named CLI model is available. |

## Status after the first experiments

| Item | Progress | Still open |
| --- | --- | --- |
| Report transport | [Measured](../results/dev02/) | Stable, selectable source identifiers. An exact quote prompt recovered zero additional hits. |
| Runtime | [Elapsed-time and turn replay](../results/limits.md) | Replicate smaller live budgets on stateful targets. |
| Procedural skill | [Mounted, activated and measured](../results/skills01/) | Remove rate imbalance before drawing a quality conclusion. |
| Checkout lifecycle | [All 20 versions exhaustively checked](../results/checkout-oracle.csv), [one-call comparison](../results/single01/) | Trace state changes across individual events and quantify whether contradiction detection improves. |
| Local knowledge base | [Route and type index](PACKETS.md), [retrieval audit](ROUTES.md) | Broader real application sample, including misleading and missing schema information. |
| Connector | Deferred | Test only after measuring a concrete gap in local retrieval. Do not send source or reports to an unapproved service. |
| Loop recovery | [Stopped repeated tools in a scripted Pi test](../tests/test_lab.py) | Compare one evidence-based redirection against hard stop on representative live loops. |

## Highest-priority follow-up after transfer

The [standalone smoke check](../results/scoped-smoke.csv) exercised the real CLI review function, including the evidence filter. Add separate counters for incomplete schema, unmatched quote, unrelated but valid source line, missing expected result, and uncertain contract. Test clickable or model-selectable statement IDs in a small retrieved set. Audit the correctness of the selected statement independently. Do not relax report validation to turn a plausible finding into a verified one.
