# budget01 · single

Recorded 20 of 20 assignments. All planned blocks are complete.

Pi 1.10.0, nvidia/nemotron-3.5-lightning-30b-a3b, seed 25111, 1 pass(es), 5000 generated background files.

Build fingerprint `0ccd18665ebef1992ee8eb98fe3b0dfc49e36812162b6d5058252ddd9e2033a9`. See [protocol](../../docs/PROTOCOL.md), [configuration](settings.json) and [trial metrics](trials.csv).

| Arm | Verified / faulty | Witnesses | Clean / controls | False alarms | Incomplete | Unsure | Turns | Tokens | Median s | Total s | Hits/h |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| observed | 0/10 | 2 | 6/10 | 2 | 4 | 4 | 20 | 123630 | 25.9 | 573.7 | 0.0 |

A witness reproduces the public behavior difference. Verified also requires the exact causal line and structured finding. Hits/h uses model wall time across both classes. Provider usage can undercount interrupted streams.

## Fixed observations

The probes exposed a discrepancy on 10/10 faulty assignments. 0 of the 0 verified observations-arm reports reused a probe. All treatments are variants of a single checkout. Treat differences as descriptive.

## Request pacing

Pi requested at least 10000 ms between model calls within a trial. New trial starts were spaced by at least 90 seconds. The same wall timer ran during waits within each trial. Inter-trial spacing is excluded from model seconds.

| Arm | HTTP responses seen | Rate interruptions | Retry instructions |
|---|---:|---:|---:|
| observed | 20 | 0 | 0 |

## Stop reasons

- **observed** · length 4, ok 16

## Final answer transport

| Arm | Exact or fenced JSON | One wrapped verdict | Other or absent | Verified from strict | Verified from wrapped |
|---|---:|---:|---:|---:|---:|
| observed | 16 | 0 | 4 | 0 | 0 |
