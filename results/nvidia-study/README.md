# NVIDIA Build on macOS

The [historical follow-up](../inkling-history/README.md) tests Inkling against Luna on real Ninja fixes and compares the Pi and direct workers. Use those results when choosing a worker for an imported backlog.

Tested 21 December 2026 in Toronto with Pi 1.10.0. All inputs were generated functional examples. No application checkout or imported report went to NVIDIA.

**Inkling 2 Mini at low effort is the first candidate for an independent project pilot.** It returned the exact failing input and outputs on all four screening bugs and cleared all four controls. It also found 11 of 12 seeded causes through the normal review queue. The small, related examples and early stops limit comparisons. The result gives no estimate of production recall.

## Eight-case screen

The public catalog returned 33 entries. We selected 15 potential chat models. Each received up to four pairs of JavaScript examples testing zero-valued overrides, pagination, revision sorting and reservations. Each invocation used a new tool-free Pi worker, a 45-second deadline and 2,048 output tokens. A failure with missing usage or two unusable answers stopped that model. We paced launches two seconds apart with at most three workers. The trial service can change availability.

| Model | Calls | Exact bugs | Clean verdicts on controls | False flags | Reported tokens | Median seconds | Lost answers |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Inkling 2 Mini | 8 | 4/4 | 4/4 | 0 | 13,956 | 5.298 | None |
| Nemotron 3.5 Lightning | 5 | 2/2 | 2/2 | 0 | 7,516 partial | 8.189 | HTTP 502 |
| Nemotron 3.5 Super VL | 4 | 1/1 | 1/1 | 0 | 10,230 | 21.550 | Two output limits |
| Qwen4 35B | 3 | 1/1 | — | — | 7,052 | 18.323 | Two output limits |
| Nemotron 3 Ultra | 3 | 1/1 | — | — | 7,642 | 10.866 | Two output limits |
| Nemotron 3 Nano Omni | 3 | 1/1 | — | — | 8,315 | 21.788 | Two output limits |
| Laguna XS 2.1 | 8 | 0/4 | 0/4 | 4 | 5,742 | 0.910 | None |

Fractions divide by decisive answers for that class. A dash means no usable answer. Wrong counterexamples score zero even when the verdict names a bug. Median times include failed attempts. The other eight models produced no usable answer. Gemma 3 4B and 12B returned HTTP 404. GLM 5.3 Flash, MiniMax M3.1 Flash, Inkling 2 Small, Nemotron 3.5 Bolt, Kimi K3.1 Pro and Step 5 Preview timed out.

In a separate pass requesting thinking off, Qwen finished all eight tasks in a median 0.909 seconds. It marked all eight clean, missing all four defects. GLM timed out again. Lightning returned one malformed answer and one HTTP 502. This option requests a server setting. It cannot establish how each server actually performed inference.

## Full review queue

The strongest complete screen advanced to 24 connected source reviews at 3,072 output tokens each. We used the [existing arithmetic fixture generator](../../scripts/guide_controls.py) and supplied no approved guide notes. Node checked every legal input against independent functions before review, 1,430 executions in total. Grades came from comparing the generated reference and actual results with the mechanism each claim described. The model never received the answer key.

- **11/12 seeded causes detected.** Inkling missed a single handling fee charged once per item. For two items the generated reference requires 77 cents and the implementation pays 74. The wording “per return” permits a competing interpretation.
- **0/12 working examples flagged.** Eleven received clean verdicts. The reviewer abstained on the remaining file, so the dashboard reports 0/11 false flags among answered clean controls.
- **11/12 claims supported.** On one genuinely faulty file the reviewer also requested input validation outside the contract. We dismissed that extra claim. One correct cap finding overstated the failing range by one.
- **38,078 tokens** and 110.659 summed worker seconds. The queue audit reproduced all 24 prompts and the source partition. It counted 161 of 168 lines reviewed, leaving the seven lines with an uncertain answer open.

For context, [GPT-6 Luna in the earlier guide comparison](../guide-study/README.md#generated-controls) found 9/12 without notes and 11/12 with notes. Those were separate runs with different settings. Repeat on blinded, independent examples before changing the default reviewer.

## Reproduce and inspect

The [operator guide](../../docs/WORKER-POOL.md#nvidia-build-on-macos-and-linux) covers credentials, a dry run and bounded inference. The [per-call records](receipts.json) include plans, prompt hashes, outcomes, measured usage, elapsed time and status. They omit provider text and private reasoning. The [summary](summary.json) is recalculated by the offline tests from the recorded grades. The [control results](controls.json) include the 24 separate file and claim grades.

The screen, follow-up and full review used 77 requests with 105,250 reported tokens. Eleven requests lacked usage. Four additional setup probes used 4,144 reported tokens with one missing meter. No dollar rate was assumed. A successful request and a catalog listing do not establish account charges or future quota.
