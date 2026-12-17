# dev02 · dev

Recorded 32 of 64 assignments. Partial run. Do not select a winner.

Pi 1.10.0, nvidia/nemotron-3.5-lightning-30b-a3b, seed 9601, 1 pass(es), 1800 generated background files.

Build fingerprint `e04a4fdfa0a14515473b49e6a7b51126adb446e55f789ec2e2171c9dc918224d`. See [protocol](../../docs/PROTOCOL.md), [configuration](settings.json) and [trial metrics](trials.csv).

| Arm | Verified / faulty | Witnesses | Clean / controls | False alarms | Incomplete | Unsure | Turns | Tokens | Median s | Total s | Hits/h |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vanilla | 1/4 | 1 | 4/4 | 0 | 1 | 0 | 88 | 278738 | 30.3 | 240.9 | 14.94 |
| guide | 0/4 | 2 | 2/4 | 0 | 3 | 0 | 101 | 318299 | 30.2 | 274.8 | 0.0 |
| map | 2/4 | 3 | 4/4 | 0 | 0 | 0 | 18 | 80856 | 15.4 | 231.0 | 31.17 |
| guided | 2/4 | 2 | 3/4 | 0 | 2 | 0 | 29 | 192058 | 29.6 | 337.5 | 21.33 |

A witness reproduces the public behavior difference. Verified also requires the exact causal line and structured finding. Hits/h uses model wall time across both classes. Provider usage can undercount interrupted streams.

## Paired faulty workflows

| Candidate vs vanilla | Wins | Losses | Ties | Unmatched | Two-sided sign p |
|---|---:|---:|---:|---:|---:|
| guide | 0 | 1 | 3 | 0 | — |
| map | 1 | 0 | 3 | 0 | — |
| guided | 1 | 0 | 3 | 0 | — |

## Stop reasons

- **vanilla** · format 1, ok 7
- **guide** · length 1, ok 5, turn_cap 2
- **map** · ok 8
- **guided** · ok 6, token_cap 1, unexpected_tool 1

## Final answer transport

| Arm | Exact or fenced JSON | One wrapped verdict | Other or absent | Verified from strict | Verified from wrapped |
|---|---:|---:|---:|---:|---:|
| vanilla | 4 | 3 | 1 | 0 | 1 |
| guide | 2 | 3 | 3 | 0 | 0 |
| map | 5 | 3 | 0 | 1 | 1 |
| guided | 2 | 4 | 2 | 1 | 1 |
