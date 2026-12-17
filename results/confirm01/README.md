# confirm01 · confirm

Recorded 48 of 48 assignments. All planned blocks are complete.

Pi 1.10.0, nvidia/nemotron-3.5-lightning-30b-a3b, seed 17041, 1 pass(es), 1800 generated background files.

Build fingerprint `e04a4fdfa0a14515473b49e6a7b51126adb446e55f789ec2e2171c9dc918224d`. See [protocol](../../docs/PROTOCOL.md), [configuration](settings.json) and [trial metrics](trials.csv).

| Arm | Verified / faulty | Witnesses | Clean / controls | False alarms | Incomplete | Unsure | Turns | Tokens | Median s | Total s | Hits/h |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vanilla | 2/12 | 8 | 10/12 | 0 | 4 | 0 | 279 | 857967 | 32.1 | 921.4 | 7.81 |
| guided | 9/12 | 11 | 8/12 | 0 | 4 | 0 | 76 | 419887 | 39.5 | 1082.5 | 29.93 |

A witness reproduces the public behavior difference. Verified also requires the exact causal line and structured finding. Hits/h uses model wall time across both classes. Provider usage can undercount interrupted streams.

## Paired faulty workflows

| Candidate vs vanilla | Wins | Losses | Ties | Unmatched | Two-sided sign p |
|---|---:|---:|---:|---:|---:|
| guided | 7 | 0 | 5 | 0 | 0.01562 |

## Stop reasons

- **vanilla** · format 1, ok 20, turn_cap 3
- **guided** · length 1, ok 20, server 1, token_cap 1, unexpected_tool 1

## Final answer transport

| Arm | Exact or fenced JSON | One wrapped verdict | Other or absent | Verified from strict | Verified from wrapped |
|---|---:|---:|---:|---:|---:|
| vanilla | 11 | 9 | 4 | 2 | 0 |
| guided | 14 | 6 | 4 | 7 | 2 |
