# Does a distant boolean declaration help verify a claim?

A historical leaderboard review suggested stale columns if rank or score display were disabled. Both flags were constants set to true outside the reviewed region. This experiment tests a narrow remedy for missing source context. It does not estimate the frequency of these false alarms in a project.

## Paired experiment

Six tiny JavaScript functions cover unit conversion, fees, visibility, percentages, rounding and stock. Each has two versions. A boolean on line 1 determines how line 123 handles the same input. Node independently measured the return values. The verifier saw the allegation in every case. A preparation check compared the rendered prompts and rejected changes outside the supplemental evidence.

| Context | True claims supported | Controls correctly cleared | False flags | Abstentions | Tokens | Estimated USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Baseline | 0/6 | 0/6 | 0/6 | 12/12 | 11,675 | 0.001985 |
| Initial hint | 0/6 | 2/6 | 1/6 | 8/12 | 12,834 | 0.002427 |
| Scope checked | 4/6 | 6/6 | 0/6 | 2/12 | 13,258 | 0.002510 |

[All 36 votes and meters](trials.csv) use low-effort GPT-6 Luna through the direct worker, with a 1,000-token output cap and one call per case per condition. The initial hint named a possible declaration and asked the reviewer to check its scope. One verdict supported a disproved claim even though the explanation rejected it. The table scores the structured verdict, which illustrates the need for independent checks.

After seeing the first two conditions, we tested a stricter extractor. It checks lexical scope and competing bindings, then cites both the declaration and a use. On this deliberately constructed set, the additional 1,583 tokens across twelve calls yielded ten correct decisions. The final checks still abstained on a conversion and a fee. This is a small follow-up on the same examples, with no independent holdout. The feature is opt-in. See [configuration and limitations](../../docs/FINDINGS.md#add-same-file-boolean-evidence).

## Repeat the baseline and current version

Generate two private databases. This step uses Node and local Python only. The experimental initial hint is retained in the measurements only.

```sh
.venv/bin/python -m scripts.boolean_study prepare private/boolean-test
```

The next commands make up to 24 hosted calls on generated cases and require the [OpenAI CLI setup](../../docs/WORKER-POOL.md#optional-openai-reviews-from-the-cli). Remove `--live --allow-hosted` for a preview.

```sh
for variant in baseline flags; do
  ./trace --db "private/boolean-test/$variant/study.sqlite" leads run --mode verify \
    --direct --count 12 --tokens 180000 --seconds 240 --output-tokens 1000 \
    --workers 1 --starts-per-minute 15 --max-failures 2 --live --allow-hosted
done
.venv/bin/python -m scripts.boolean_study report private/boolean-test
```
