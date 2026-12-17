# routes01 · routes

Recorded 18 of 64 assignments. Partial run. Do not select a winner.

Pi 1.10.0, nvidia/nemotron-3.5-lightning-30b-a3b, seed 31847, 1 pass(es), 5000 generated background files.

Build fingerprint `a9e0d9156af14af37ff9e5673f42a7eade6eb64cc784163a1ee1fd854f9305d2`. See [protocol](../../docs/PROTOCOL.md), [configuration](settings.json) and [trial metrics](trials.csv).

| Arm | Verified / faulty | Witnesses | Clean / controls | False alarms | Incomplete | Unsure | Turns | Tokens | Median s | Total s | Hits/h |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vanilla | 0/3 | 0 | 0/6 | 0 | 9 | 0 | 47 | 89667 | 7.3 | 96.2 | 0.0 |
| route | 2/3 | 2 | 4/6 | 0 | 3 | 0 | 18 | 58849 | 15.2 | 154.7 | 46.54 |

A witness reproduces the public behavior difference. Verified also requires the exact causal line and structured finding. Hits/h uses model wall time across both classes. Provider usage can undercount interrupted streams.

## Paired faulty workflows

| Candidate vs vanilla | Wins | Losses | Ties | Unmatched | Two-sided sign p |
|---|---:|---:|---:|---:|---:|
| route | 2 | 0 | 1 | 0 | — |

## Packet coverage

Both caller and actual handler appeared in 9/9 prepared route packets. This counts supplied context independently of model completion. See [the shared transport limitations](../../docs/ROUTES.md).

## Stop reasons

- **vanilla** · rate 9
- **route** · ok 6, rate 3

## Final answer transport

| Arm | Exact or fenced JSON | One wrapped verdict | Other or absent | Verified from strict | Verified from wrapped |
|---|---:|---:|---:|---:|---:|
| vanilla | 0 | 0 | 9 | 0 | 0 |
| route | 4 | 2 | 3 | 1 | 1 |
