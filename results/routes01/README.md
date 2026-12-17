# routes01 · routes

Recorded 11 of 64 assignments. Partial run. Do not select a winner.

Pi 1.10.0, nvidia/nemotron-3.5-lightning-30b-a3b, seed 31847, 1 pass(es), 5000 generated background files.

Build fingerprint `a9e0d9156af14af37ff9e5673f42a7eade6eb64cc784163a1ee1fd854f9305d2`. See [protocol](../../docs/PROTOCOL.md), [configuration](settings.json) and [trial metrics](trials.csv).

| Arm | Verified / faulty | Witnesses | Clean / controls | False alarms | Incomplete | Unsure | Turns | Tokens | Median s | Total s | Hits/h |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vanilla | 0/2 | 0 | 0/4 | 0 | 6 | 0 | 30 | 53664 | 7.5 | 42.8 | 0.0 |
| route | 2/2 | 2 | 2/3 | 0 | 1 | 0 | 12 | 45054 | 19.2 | 107.7 | 66.85 |

A witness reproduces the public behavior difference. Verified also requires the exact causal line and structured finding. Hits/h uses model wall time across both classes. Provider usage can undercount interrupted streams.

## Paired faulty workflows

| Candidate vs vanilla | Wins | Losses | Ties | Unmatched | Two-sided sign p |
|---|---:|---:|---:|---:|---:|
| route | 2 | 0 | 0 | 0 | — |

## Packet coverage

Both caller and actual handler appeared in 5/5 prepared route packets. This counts supplied context independently of model completion. See [the shared transport limitations](../../docs/ROUTES.md).

## Stop reasons

- **vanilla** · rate 6
- **route** · ok 4, rate 1

## Final answer transport

| Arm | Exact or fenced JSON | One wrapped verdict | Other or absent | Verified from strict | Verified from wrapped |
|---|---:|---:|---:|---:|---:|
| vanilla | 0 | 0 | 6 | 0 | 0 |
| route | 3 | 1 | 1 | 1 | 1 |
