# single01 · single

Recorded 40 of 40 assignments. All planned blocks are complete.

Pi 1.10.0, nvidia/nemotron-3.5-lightning-30b-a3b, seed 25111, 1 pass(es), 5000 generated background files.

Build fingerprint `71b79cf11e155784f7ee5401d47f9e686fc8c479089a209d143d89ddaae580fa`. See [protocol](../../docs/PROTOCOL.md), [configuration](settings.json) and [trial metrics](trials.csv).

| Arm | Verified / faulty | Witnesses | Clean / controls | False alarms | Incomplete | Unsure | Turns | Tokens | Median s | Total s | Hits/h |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| packet | 0/10 | 1 | 0/10 | 1 | 2 | 13 | 20 | 80228 | 11.6 | 345.4 | 0.0 |
| observed | 1/10 | 1 | 1/10 | 2 | 3 | 11 | 20 | 84520 | 10.6 | 275.9 | 13.05 |

A witness reproduces the public behavior difference. Verified also requires the exact causal line and structured finding. Hits/h uses model wall time across both classes. Provider usage can undercount interrupted streams.

## Paired faulty workflows

| Candidate vs packet | Wins | Losses | Ties | Unmatched | Two-sided sign p |
|---|---:|---:|---:|---:|---:|
| observed | 1 | 0 | 9 | 0 | — |

## Fixed observations

The probes exposed a discrepancy on 10/10 faulty assignments. 1 of the 1 verified observations-arm reports reused a probe. All treatments are variants of a single checkout. Treat differences as descriptive.

## Request pacing

Pi requested at least 10000 ms between model calls within a trial. New trial starts were spaced by at least 90 seconds. The same wall timer ran during waits within each trial. Inter-trial spacing is excluded from model seconds.

| Arm | HTTP responses seen | Rate interruptions | Retry instructions |
|---|---:|---:|---:|
| packet | 20 | 0 | 0 |
| observed | 20 | 0 | 0 |

## Stop reasons

- **packet** · length 2, ok 18
- **observed** · format 1, length 2, ok 17

## Final answer transport

| Arm | Exact or fenced JSON | One wrapped verdict | Other or absent | Verified from strict | Verified from wrapped |
|---|---:|---:|---:|---:|---:|
| packet | 18 | 0 | 2 | 0 | 0 |
| observed | 17 | 0 | 3 | 1 | 0 |
