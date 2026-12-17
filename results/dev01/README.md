# dev01 · dev

Recorded 8 of 64 assignments. Partial run. Do not select a winner.

Pi 1.10.0, nvidia/nemotron-3.5-lightning-30b-a3b, seed 9601, 1 pass(es), 1800 generated background files.

Build fingerprint `4a472533c7cfb46aa2765e622da0f79187219710ebffbcbd0bf656f76562b690`. See [protocol](../../docs/PROTOCOL.md), [configuration](settings.json) and [trial metrics](trials.csv).

| Arm | Verified / faulty | Witnesses | Clean / controls | False alarms | Incomplete | Unsure | Turns | Tokens | Median s | Total s | Hits/h |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vanilla | 0/1 | 0 | 0/1 | 0 | 2 | 0 | 21 | 79262 | 49.7 | 99.4 | 0.0 |
| guide | 0/1 | 0 | 0/1 | 0 | 2 | 0 | 26 | 89297 | 38.9 | 77.8 | 0.0 |
| map | 0/1 | 0 | 1/1 | 0 | 1 | 0 | 7 | 41620 | 84.6 | 169.1 | 0.0 |
| guided | 0/1 | 0 | 0/1 | 0 | 2 | 0 | 8 | 72083 | 65.1 | 130.2 | 0.0 |

A witness reproduces the public behavior difference. Verified also requires the exact causal line and structured finding. Hits/h uses model wall time across both classes. Provider usage can undercount interrupted streams.

## Paired faulty workflows

| Candidate vs vanilla | Wins | Losses | Ties | Unmatched | Two-sided sign p |
|---|---:|---:|---:|---:|---:|
| guide | 0 | 0 | 1 | 0 | — |
| map | 0 | 0 | 1 | 0 | — |
| guided | 0 | 0 | 1 | 0 | — |

## Stop reasons

- **vanilla** · format 2
- **guide** · format 1, turn_cap 1
- **map** · format 1, ok 1
- **guided** · format 1, token_cap 1
