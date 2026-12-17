# skills01 · skills

Recorded 80 of 80 assignments. All planned blocks are complete.

Pi 1.10.0, nvidia/nemotron-3.5-lightning-30b-a3b, seed 22003, 1 pass(es), 1800 generated background files.

Build fingerprint `ccb46e3cb05c83b626b4d1d16740a1a8849a6ec6f11b81bc39ff6f75fc1cf08f`. See [protocol](../../docs/PROTOCOL.md), [configuration](settings.json) and [trial metrics](trials.csv).

| Arm | Verified / faulty | Witnesses | Clean / controls | False alarms | Incomplete | Unsure | Turns | Tokens | Median s | Total s | Hits/h |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| map | 4/8 | 4 | 8/8 | 0 | 1 | 0 | 28 | 105978 | 16.5 | 385.5 | 37.35 |
| inline | 6/8 | 6 | 3/8 | 0 | 7 | 0 | 43 | 163819 | 21.2 | 575.7 | 37.52 |
| discover | 3/8 | 4 | 5/8 | 0 | 6 | 0 | 34 | 122815 | 18.0 | 338.3 | 31.92 |
| skill | 4/8 | 4 | 5/8 | 0 | 7 | 0 | 62 | 274266 | 31.1 | 565.0 | 25.48 |
| quote | 3/8 | 3 | 3/8 | 0 | 8 | 0 | 40 | 188181 | 22.7 | 586.5 | 18.41 |

A witness reproduces the public behavior difference. Verified also requires the exact causal line and structured finding. Hits/h uses model wall time across both classes. Provider usage can undercount interrupted streams.

## Paired faulty workflows

| Candidate vs map | Wins | Losses | Ties | Unmatched | Two-sided sign p |
|---|---:|---:|---:|---:|---:|
| inline | 2 | 0 | 6 | 0 | — |
| discover | 1 | 2 | 5 | 0 | — |
| skill | 1 | 1 | 6 | 0 | — |
| quote | 2 | 3 | 3 | 0 | — |

## Skill and quote checks

| Arm | Skill reads / trials | Exact quotes | Hits with quote resolver | Gained | Lost |
|---|---:|---:|---:|---:|---:|
| map | 0/16 | 0 | 4 | 0 | 0 |
| inline | 0/16 | 0 | 6 | 0 | 0 |
| discover | 2/16 | 0 | 3 | 0 | 0 |
| skill | 8/16 | 0 | 4 | 0 | 0 |
| quote | 0/16 | 1 | 3 | 0 | 0 |

## Stop reasons

- **map** · ok 15, rate 1
- **inline** · ok 9, rate 7
- **discover** · ok 10, rate 6
- **skill** · format 2, ok 9, rate 5
- **quote** · format 1, ok 8, rate 6, token_cap 1

## Final answer transport

| Arm | Exact or fenced JSON | One wrapped verdict | Other or absent | Verified from strict | Verified from wrapped |
|---|---:|---:|---:|---:|---:|
| map | 11 | 4 | 1 | 4 | 0 |
| inline | 1 | 8 | 7 | 0 | 6 |
| discover | 8 | 2 | 6 | 1 | 2 |
| skill | 7 | 2 | 7 | 3 | 1 |
| quote | 5 | 3 | 8 | 2 | 1 |
