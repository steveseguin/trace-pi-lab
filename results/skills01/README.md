# skills01 · skills

Recorded 59 of 80 assignments. Partial run. Do not select a winner.

Pi 1.10.0, nvidia/nemotron-3.5-lightning-30b-a3b, seed 22003, 1 pass(es), 1800 generated background files.

Build fingerprint `ccb46e3cb05c83b626b4d1d16740a1a8849a6ec6f11b81bc39ff6f75fc1cf08f`. See [protocol](../../docs/PROTOCOL.md), [configuration](settings.json) and [trial metrics](trials.csv).

| Arm | Verified / faulty | Witnesses | Clean / controls | False alarms | Incomplete | Unsure | Turns | Tokens | Median s | Total s | Hits/h |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| map | 2/5 | 2 | 6/6 | 0 | 1 | 0 | 23 | 90627 | 20.0 | 323.1 | 22.28 |
| inline | 3/5 | 3 | 3/7 | 0 | 6 | 0 | 37 | 145140 | 25.6 | 464.4 | 23.25 |
| discover | 3/5 | 4 | 4/7 | 0 | 3 | 0 | 28 | 112120 | 19.3 | 311.0 | 34.72 |
| skill | 2/5 | 2 | 5/7 | 0 | 5 | 0 | 47 | 219407 | 31.1 | 442.7 | 16.26 |
| quote | 3/5 | 3 | 3/7 | 0 | 5 | 0 | 29 | 151292 | 22.7 | 485.3 | 22.25 |

A witness reproduces the public behavior difference. Verified also requires the exact causal line and structured finding. Hits/h uses model wall time across both classes. Provider usage can undercount interrupted streams.

## Paired faulty workflows

| Candidate vs map | Wins | Losses | Ties | Unmatched | Two-sided sign p |
|---|---:|---:|---:|---:|---:|
| inline | 1 | 0 | 4 | 0 | — |
| discover | 1 | 0 | 4 | 0 | — |
| skill | 1 | 1 | 3 | 0 | — |
| quote | 2 | 1 | 2 | 0 | — |

## Skill and quote checks

| Arm | Skill reads / trials | Exact quotes | Hits with quote resolver | Gained | Lost |
|---|---:|---:|---:|---:|---:|
| map | 0/11 | 0 | 2 | 0 | 0 |
| inline | 0/12 | 0 | 3 | 0 | 0 |
| discover | 2/12 | 0 | 3 | 0 | 0 |
| skill | 6/12 | 0 | 2 | 0 | 0 |
| quote | 0/12 | 1 | 3 | 0 | 0 |

## Stop reasons

- **map** · ok 10, rate 1
- **inline** · ok 6, rate 6
- **discover** · ok 9, rate 3
- **skill** · format 2, ok 7, rate 3
- **quote** · format 1, ok 7, rate 3, token_cap 1

## Final answer transport

| Arm | Exact or fenced JSON | One wrapped verdict | Other or absent | Verified from strict | Verified from wrapped |
|---|---:|---:|---:|---:|---:|
| map | 6 | 4 | 1 | 2 | 0 |
| inline | 1 | 5 | 6 | 0 | 3 |
| discover | 7 | 2 | 3 | 1 | 2 |
| skill | 6 | 1 | 5 | 2 | 0 |
| quote | 4 | 3 | 5 | 2 | 1 |
