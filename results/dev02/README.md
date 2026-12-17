# dev02 · dev

Recorded 64 of 64 assignments. All planned blocks are complete.

Pi 1.10.0, nvidia/nemotron-3.5-lightning-30b-a3b, seed 9601, 1 pass(es), 1800 generated background files.

Build fingerprint `e04a4fdfa0a14515473b49e6a7b51126adb446e55f789ec2e2171c9dc918224d`. See [protocol](../../docs/PROTOCOL.md), [configuration](settings.json) and [trial metrics](trials.csv).

| Arm | Verified / faulty | Witnesses | Clean / controls | False alarms | Incomplete | Unsure | Turns | Tokens | Median s | Total s | Hits/h |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vanilla | 2/8 | 3 | 8/8 | 0 | 3 | 0 | 181 | 568915 | 30.7 | 493.7 | 14.58 |
| guide | 2/8 | 5 | 5/8 | 0 | 5 | 0 | 203 | 637190 | 30.4 | 529.9 | 13.59 |
| map | 5/8 | 7 | 8/8 | 0 | 0 | 0 | 30 | 123007 | 13.9 | 392.3 | 45.88 |
| guided | 6/8 | 6 | 6/8 | 0 | 3 | 0 | 54 | 328000 | 28.9 | 612.7 | 35.25 |

A witness reproduces the public behavior difference. Verified also requires the exact causal line and structured finding. Hits/h uses model wall time across both classes. Provider usage can undercount interrupted streams.

## Paired faulty workflows

| Candidate vs vanilla | Wins | Losses | Ties | Unmatched | Two-sided sign p |
|---|---:|---:|---:|---:|---:|
| guide | 2 | 2 | 4 | 0 | 1.00000 |
| map | 3 | 0 | 5 | 0 | 0.25000 |
| guided | 4 | 0 | 4 | 0 | 0.12500 |

Development selection under the frozen rule is **guided**. Confirmation requires independent cases.

## Stop reasons

- **vanilla** · format 2, ok 13, turn_cap 1
- **guide** · length 1, ok 11, turn_cap 4
- **map** · ok 16
- **guided** · ok 13, token_cap 1, unexpected_tool 2

## Final answer transport

| Arm | Exact or fenced JSON | One wrapped verdict | Other or absent | Verified from strict | Verified from wrapped |
|---|---:|---:|---:|---:|---:|
| vanilla | 8 | 5 | 3 | 0 | 2 |
| guide | 5 | 6 | 5 | 1 | 1 |
| map | 13 | 3 | 0 | 4 | 1 |
| guided | 8 | 5 | 3 | 5 | 1 |
