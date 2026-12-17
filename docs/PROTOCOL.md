# Paired Pi experiments

## Question

On the same functional review target, can a short checklist or a compact code map improve Nemotron's ability to produce an executable counterexample at the right line? Model choice, runtime and detection policy are distinct experiments. Prior anecdotes about DSF, GLM, Codex and Luna have no matched denominator and provide no causal evidence.

## Initial campaign on 17 December 2026

Window from approximately 14:18 to 22:18 UTC. Use the first deadline or explicit quota exhaustion, whichever arrives first. Keep one model process running at a time. Never switch providers or accounts to work around rate limits. If all endpoints fail or credentials are rejected, preserve results and diagnose locally.

### Development

Run `dev01` with seed 9601. Eight Java workflows, two versions per workflow, four arms, one randomized block per version. This is a diagnostic sample. Keep the first small pilots out of the score. Fix an experimental bug in a new named run. Never change a score by resubmitting an unfavorable answer.

| Arm | Prompt given to stock Pi |
| --- | --- |
| vanilla | Common review assignment, allowed scope and output schema |
| guide | Common assignment plus a short cross-service reasoning checklist |
| map | Common assignment plus line-numbered source selected by the Java reference graph |
| guided | Both additions |

The baseline uses stock Pi with its normal system prompt, built-in read, grep, find and ls tools. Every arm runs through the same read-only launcher with no session, repo instructions, extensions, skills, MCP or evaluations visible. It is a controlled vanilla baseline for this task. It does not measure unconstrained interactive Pi or the dashboard's existing two-stage runner.

All four arms use NVIDIA-hosted Nemotron 3.5 Lightning. Limit one trial to 180 seconds, 75 seconds without stream activity, 14 assistant turns, 20 tool starts and 64,000 reported tokens. Stop checks happen at event boundaries. The final response may exceed a cumulative token threshold. Set 4,096 maximum output tokens per turn and request a 1,024 reasoning budget per request. Turn and token counts reflect completed messages. An interrupted stream may have consumed additional tokens. No monetary cost is inferred from free-tier claims.

### Data and leakage controls

Each target is a Java order workflow reached through an endpoint, a workflow, a bridge and a policy in four modules. The method under inspection can be correct while a neighbor breaks the public contract. Its partner differs on one line. The generator adds 1,800 unrelated Java classes across 32 directories with similar vocabulary. These classes exercise file navigation. Repetition inflates line count and cannot establish performance on independent enterprise applications. The sample is deliberately balanced and much denser in bugs than routine production work.

Pi gets a path, the contract in the public source and a requirement to choose an input. No example, expected result, triggering test, solution, defect count or case label is placed in the mount. Source packets use only production class names and edges, to a depth of three and a 7,000-character limit. The grader, other versions, logs and answer files live outside the mount. Compile only code authored by the lab. Never execute a model's test code. Pass validated bounded integers to an independently compiled Java observer.

Before calling Pi, check 125 boundary combinations and 64 deterministic pseudorandom inputs per version. The correct version must agree with the independent Python contract on this sample. Each mutant must disagree at least once. This is a fixture check and does not prove equivalence on all inputs.

### Measurement

1. Primary score is strict verified detections divided by **all assigned faulty trials attempted**, including timeouts, invalid JSON and abstentions. One trial can earn at most one hit. Require a legal model-chosen input, exact distinct expected and observed integers, the precise modified file and line, a nonempty explanation and a P1–P4 priority. The grader verifies the counterexample and location. It does not establish prose quality or business severity.
2. Also report executable witnesses regardless of line, correct clean verdicts over all controls, any bug verdict on a control, incomplete responses, abstentions, latency, reported tokens, repeated tools and completion rate. A correct abstention is not inferred from a timeout.
3. A true bug with a bad witness is unverified. A fabricated bug on the paired clean code is a false alarm. Report these separately. Review representative explanations manually. Do not ask the same model to be the sole judge of its own work.
4. Compare arm pairs on identical cases and seeds. Show wins, losses and ties. If the run ends partway through a block, report unmatched rows and keep them out of paired inference. Do not count repeated runs as independent bugs.

### Confirmation and promotion

Choose one candidate by development verified hits, then fewer false alarms, more correct controls, then lower total elapsed time. Compare against vanilla on the twelve separate HOLDOUT workflows and their controls with a new seed. Freeze the candidate beforehand. Do not optimize a prompt on a confirmation miss and reuse that sample as untouched evidence.

For a positive claim on this benchmark require more strict hits, no increase in false alarms, at least as many correct control decisions, and two-sided exact paired sign-test p below 0.05 on discordant faulty workflows. Use one preregistered trial per workflow per arm for this test. With repeated trials, report stability separately. Small samples can be inconclusive. Any general claim still needs a different benchmark of documented real defects, a natural prevalence estimate, human review of false alarms and comparable end-to-end budget.

One intervention may improve time or token use without a quality gain. Keep it labeled as an efficiency result. Leave Trace's live policy unchanged unless independently validated on applicable data.

## Transport checkpoint before development selection

The first two blocks of dev01 returned five format errors. We stopped after eight attempts to investigate the interface. The run stays published and cannot select a winner. No held-out cases have been sent.

The replacement sample, **dev02**, uses the same 16 cases, seed, budgets and four arms with a common final instruction limiting the answer to 120 words in one JSON object. We record answer shape and character count without storing free-form invalid answers. All arms may extract a single JSON verdict wrapped in prose. Multiple verdicts, repeated JSON keys, hidden-channel markers, malformed JSON and missing verdicts are rejected. Report strict and recovered outcomes separately. No correction prompt, retries or code execution by Pi are allowed. Use the same parser and instruction on confirmation data. The original promotion rule stays in force.
