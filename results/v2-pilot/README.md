# Trace v2 development pilot · 17 December 2026

**INCONCLUSIVE. Zero locked assignments issued.** The eleven development
assignments include repeat observations of the same field rename. They
cannot establish recall, precision, cost improvement or enterprise readiness.

## What happened

The lab checked a Java booking producer, a Java relay, a JavaScript checkout
and an inactive archive in independent Git histories. A paid order with
reference `B-123` still returns one durable string after the producer changes
the key. The local shape check passes. The unchanged checkout reads
`reservationId`, receives only `holdId` and cannot confirm the booking.
The translating relay restores the expected key. This is a trusted wire
simulation over pinned source. No reviewed application was executed.

| Development run | Result | Reported tokens |
| --- | --- | ---: |
| Initial v2, HTTP | Cited the two causal lines and raised an unsupported archive claim | 2,529 |
| Initial v2, gateway | Invalid response format | 3,552 |
| Initial v2, event | Invalid response format | 2,974 |
| Initial PR | Parsed JSON failed verdict normalization | 3,095 |
| Initial vanilla | Invalid response format | 10,220 |
| Initial v1 | HTTP 429 during navigation, accounting incomplete | 7,441 |
| Revised single-pass v2, HTTP | Cited the producer and consumer | 2,927 |
| Revised single-pass v2, gateway | Correctly cleared the translation | 2,879 |
| Revised single-pass v2, event | Cited the producer and subscriber | 2,944 |
| CLI campaign v2, HTTP | Cited the producer and consumer | 2,943 |
| CLI campaign PR, HTTP | Uncertain about downstream consumers | 2,886 |

Pi reported **44,390 tokens** in total. Missing usage on the rate-limited
attempt prevents a valid cost comparison. The PR abstention earns zero
decisive-miss credit. Priorities varied between P1 and P2 on the same
development case. Independent severity accuracy is unknown.

The HTTP candidate cited `booking/Booking.java:6` at
`522ee0d9210df165e2b35863beb7268c8f27c9e5` and `checkout/checkout.js:4`
at `cb53ac771e4f80701c1a94c8304b4882d92fc66d`. The wire check confirms
the field mismatch. The event example exercises the same contract pattern
on a named topic. Neither constitutes an independently labeled holdout fault.

The first prompt gave an abstract JSON description. The revision supplied
concrete JSON shapes, deployment guidance, compact findings and an explicit
one-pass configuration. Packet construction changed as well. The three
revised responses matched the reference outcomes. Several factors changed
together, so no individual improvement can be attributed to a single change.

## Offline evidence

Run `python -m scripts.v2_evidence` from the repository root. The audit
recreates the immutable snapshots, compares the fixture reference with a
separate source-driven wire simulation and checks the sanitized ledger's
citations and reported totals. It does not regenerate model answers.

[Measurements](measurements.json) include all attempts, prompt hashes,
stage budgets, provider counts, reported usage and citation coordinates.
Private raw prompts, provider messages and hidden labels are excluded.
The initial code was `ac11720`, the revised pilot used `ea9c861` and the
matched CLI run used `128c9d8`. Both hosted development variants used the
same pinned model as the proposed confirmation.

The [selection ledger](selection.csv) covers 60 earlier Java cases and
24 booking scenarios. An initial fixed seed restarted the same draw on
every task. Both selectors chose identical first starts on 84/84 tasks.
Deriving a deterministic stream from 40721 and the task ID produced
identical first starts on 31/84. The weighted selector picked the
designated method first on 33/84, uniform on 17/84. The changed path
itself is an input to the history category. This diagnostic cannot measure
unprompted discovery or prove a higher yield. Many small tasks lacked the
requested category, leading to 253 uniform choices across 328 weighted starts.

Cold parsing of 488 unique file revisions took about 346 ms in aggregate.
Warm lookup took about 23 ms with no reparsing. Packet construction took
594 ms cold and 6 ms warm. Timings exclude Git materialization, database
setup and hosted inference. Cold and warm paths and selections agreed.
Run the [operator commands](../../docs/V2-OPERATIONS.md) to repeat.

The clean-clone suite at `b41eda1` passed 79 tests. The simulated 1,120-row
scoring test checks the arithmetic and rejection rules only. No independent
ten-family dataset, adjudications or funded confirmation run are present.
The separately authorized enterprise shadow study has not started.
