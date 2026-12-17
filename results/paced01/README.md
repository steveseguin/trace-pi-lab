# paced01 · paced

Recorded 13 of 48 assignments. Partial run. Do not select a winner.

Pi 1.10.0, nvidia/nemotron-3.5-lightning-30b-a3b, seed 28711, 1 pass(es), 5000 generated background files.

Build fingerprint `71b79cf11e155784f7ee5401d47f9e686fc8c479089a209d143d89ddaae580fa`. See [protocol](../../docs/PROTOCOL.md), [configuration](settings.json) and [trial metrics](trials.csv).

| Arm | Verified / faulty | Witnesses | Clean / controls | False alarms | Incomplete | Unsure | Turns | Tokens | Median s | Total s | Hits/h |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vanilla | 0/3 | 0 | 0/2 | 0 | 5 | 0 | 21 | 34391 | 30.6 | 163.2 | 0.0 |
| route | 1/3 | 1 | 1/1 | 0 | 2 | 0 | 7 | 17505 | 10.6 | 53.8 | 66.88 |
| packet | 3/3 | 3 | 1/1 | 0 | 0 | 0 | 4 | 9762 | 11.9 | 50.1 | 215.62 |

A witness reproduces the public behavior difference. Verified also requires the exact causal line and structured finding. Hits/h uses model wall time across both classes. Provider usage can undercount interrupted streams.

## Paired faulty workflows

| Candidate vs vanilla | Wins | Losses | Ties | Unmatched | Two-sided sign p |
|---|---:|---:|---:|---:|---:|
| route | 1 | 0 | 2 | 0 | — |
| packet | 3 | 0 | 0 | 0 | — |

## Packet coverage

Both caller and actual handler appeared in 8/8 prepared route packets. This counts supplied context independently of model completion. See [the shared transport limitations](../../docs/ROUTES.md).

## Request pacing

Pi requested at least 10000 ms between model calls within a trial. New trial starts were spaced by at least 75 seconds. The same wall timer ran during waits within each trial. Inter-trial spacing is excluded from model seconds.

| Arm | HTTP responses seen | Rate interruptions | Retry instructions |
|---|---:|---:|---:|
| vanilla | 21 | 5 | 0 |
| route | 7 | 2 | 0 |
| packet | 4 | 0 | 0 |

## Stop reasons

- **vanilla** · rate 5
- **route** · ok 2, rate 2
- **packet** · ok 4

## Final answer transport

| Arm | Exact or fenced JSON | One wrapped verdict | Other or absent | Verified from strict | Verified from wrapped |
|---|---:|---:|---:|---:|---:|
| vanilla | 0 | 0 | 5 | 0 | 0 |
| route | 2 | 0 | 2 | 1 | 0 |
| packet | 4 | 0 | 0 | 3 | 0 |
