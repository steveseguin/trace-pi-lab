# packet01 · remainder

Recorded 12 of 12 assignments. All planned blocks are complete.

Pi 1.10.0, nvidia/nemotron-3.5-lightning-30b-a3b, seed 28711, 1 pass(es), 5000 generated background files.

Build fingerprint `0ccd18665ebef1992ee8eb98fe3b0dfc49e36812162b6d5058252ddd9e2033a9`. See [protocol](../../docs/PROTOCOL.md), [configuration](settings.json) and [trial metrics](trials.csv).

| Arm | Verified / faulty | Witnesses | Clean / controls | False alarms | Incomplete | Unsure | Turns | Tokens | Median s | Total s | Hits/h |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| packet | 3/5 | 4 | 6/7 | 0 | 0 | 2 | 12 | 27861 | 8.8 | 109.5 | 98.59 |

A witness reproduces the public behavior difference. Verified also requires the exact causal line and structured finding. Hits/h uses model wall time across both classes. Provider usage can undercount interrupted streams.

## Packet coverage

Both caller and actual handler appeared in 12/12 prepared route packets. This counts supplied context independently of model completion. See [the shared transport limitations](../../docs/ROUTES.md).

## Request pacing

Pi requested at least 10000 ms between model calls within a trial. New trial starts were spaced by at least 90 seconds. The same wall timer ran during waits within each trial. Inter-trial spacing is excluded from model seconds.

| Arm | HTTP responses seen | Rate interruptions | Retry instructions |
|---|---:|---:|---:|
| packet | 12 | 0 | 0 |

## Stop reasons

- **packet** · ok 12

## Final answer transport

| Arm | Exact or fenced JSON | One wrapped verdict | Other or absent | Verified from strict | Verified from wrapped |
|---|---:|---:|---:|---:|---:|
| packet | 12 | 0 | 0 | 3 | 0 |
