# journey01 · journey

Recorded 6 of 60 assignments. Partial run. Do not select a winner.

Pi 1.10.0, nvidia/nemotron-3.5-lightning-30b-a3b, seed 24007, 1 pass(es), 5000 generated background files.

Build fingerprint `da6258f299db06ce2200d6929a57da403828b2293d057dd8887d6b30aa7d6a7c`. See [protocol](../../docs/PROTOCOL.md), [configuration](settings.json) and [trial metrics](trials.csv).

| Arm | Verified / faulty | Witnesses | Clean / controls | False alarms | Incomplete | Unsure | Turns | Tokens | Median s | Total s | Hits/h |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vanilla | 0/0 | 0 | 0/2 | 0 | 2 | 0 | 10 | 17303 | 40.6 | 81.3 | 0.0 |
| map | 0/0 | 0 | 0/2 | 0 | 2 | 0 | 8 | 52238 | 37.7 | 75.3 | 0.0 |
| observations | 0/0 | 0 | 0/2 | 0 | 2 | 0 | 6 | 23616 | 25.5 | 51.0 | 0.0 |

A witness reproduces the public behavior difference. Verified also requires the exact causal line and structured finding. Hits/h uses model wall time across both classes. Provider usage can undercount interrupted streams.

## Paired faulty workflows

| Candidate vs vanilla | Wins | Losses | Ties | Unmatched | Two-sided sign p |
|---|---:|---:|---:|---:|---:|
| map | 0 | 0 | 0 | 0 | — |
| observations | 0 | 0 | 0 | 0 | — |

## Fixed observations

The probes exposed a discrepancy on 0/0 faulty assignments. 0 of the 0 verified observations-arm reports reused a probe. All treatments are variants of a single checkout. Treat differences as descriptive.

## Request pacing

Pi requested at least 10000 ms between model calls within a trial. New trial starts were spaced by at least 75 seconds. The same wall timer ran during waits within each trial. Inter-trial spacing is excluded from model seconds.

| Arm | HTTP responses seen | Rate interruptions | Retry instructions |
|---|---:|---:|---:|
| vanilla | 10 | 2 | 0 |
| map | 8 | 1 | 0 |
| observations | 6 | 2 | 0 |

## Stop reasons

- **vanilla** · rate 2
- **map** · rate 1, tool_errors 1
- **observations** · rate 2

## Final answer transport

| Arm | Exact or fenced JSON | One wrapped verdict | Other or absent | Verified from strict | Verified from wrapped |
|---|---:|---:|---:|---:|---:|
| vanilla | 0 | 0 | 2 | 0 | 0 |
| map | 0 | 0 | 2 | 0 | 0 |
| observations | 0 | 0 | 2 | 0 | 0 |
