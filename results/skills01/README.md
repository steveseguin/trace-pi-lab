# skills01 · skills

Recorded 40 of 80 assignments. Partial run. Do not select a winner.

Pi 1.10.0, nvidia/nemotron-3.5-lightning-30b-a3b, seed 22003, 1 pass(es), 1800 generated background files.

Build fingerprint `ccb46e3cb05c83b626b4d1d16740a1a8849a6ec6f11b81bc39ff6f75fc1cf08f`. See [protocol](../../docs/PROTOCOL.md), [configuration](settings.json) and [trial metrics](trials.csv).

| Arm | Verified / faulty | Witnesses | Clean / controls | False alarms | Incomplete | Unsure | Turns | Tokens | Median s | Total s | Hits/h |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| map | 1/4 | 1 | 4/4 | 0 | 1 | 0 | 20 | 81626 | 35.1 | 288.2 | 12.49 |
| inline | 2/4 | 2 | 3/4 | 0 | 3 | 0 | 27 | 113532 | 25.6 | 356.4 | 20.2 |
| discover | 2/4 | 3 | 4/4 | 0 | 0 | 0 | 20 | 93197 | 25.5 | 230.9 | 31.18 |
| skill | 2/4 | 2 | 4/4 | 0 | 2 | 0 | 33 | 155747 | 34.2 | 321.1 | 22.42 |
| quote | 3/4 | 3 | 2/4 | 0 | 2 | 0 | 23 | 134385 | 25.7 | 421.1 | 25.65 |

A witness reproduces the public behavior difference. Verified also requires the exact causal line and structured finding. Hits/h uses model wall time across both classes. Provider usage can undercount interrupted streams.

## Paired faulty workflows

| Candidate vs map | Wins | Losses | Ties | Unmatched | Two-sided sign p |
|---|---:|---:|---:|---:|---:|
| inline | 1 | 0 | 3 | 0 | — |
| discover | 1 | 0 | 3 | 0 | — |
| skill | 1 | 0 | 3 | 0 | — |
| quote | 2 | 0 | 2 | 0 | — |

## Skill and quote checks

| Arm | Skill reads / trials | Exact quotes | Hits with quote resolver | Gained | Lost |
|---|---:|---:|---:|---:|---:|
| map | 0/8 | 0 | 1 | 0 | 0 |
| inline | 0/8 | 0 | 2 | 0 | 0 |
| discover | 2/8 | 0 | 2 | 0 | 0 |
| skill | 4/8 | 0 | 2 | 0 | 0 |
| quote | 0/8 | 1 | 3 | 0 | 0 |

## Stop reasons

- **map** · ok 7, rate 1
- **inline** · ok 5, rate 3
- **discover** · ok 8
- **skill** · ok 6, rate 2
- **quote** · ok 6, rate 1, token_cap 1

## Final answer transport

| Arm | Exact or fenced JSON | One wrapped verdict | Other or absent | Verified from strict | Verified from wrapped |
|---|---:|---:|---:|---:|---:|
| map | 3 | 4 | 1 | 1 | 0 |
| inline | 1 | 4 | 3 | 0 | 2 |
| discover | 7 | 1 | 0 | 1 | 1 |
| skill | 6 | 0 | 2 | 2 | 0 |
| quote | 4 | 2 | 2 | 2 | 1 |
