# Pi field guide for functional bug discovery

## Trace v2 development observations

The [booking pilot](../results/v2-pilot/README.md) exposed a speculative alert about an inactive consumer, malformed outputs and an HTTP 429. Inspect deployment bindings and transformations before escalating. Treat a PR abstention as uncertainty. Log category fallbacks and use a distinct reproducible random stream per task to avoid repeatedly selecting the same start.

This is a working record. **Observed** means we reproduced the behavior under the stated conditions. **Supported elsewhere** means a linked source motivates the technique. **Proposed** means it still needs a matched trial here. The focus is business correctness across application boundaries. This guide excludes security analysis.

## Practices worth keeping

| Practice and evidence | How to use it in Trace |
| --- | --- |
| **Observed.** A runnable discrepancy rejects wrong explanations that still name the right method. [Defects4J](https://github.com/rjust/defects4j#the-bugs) also ties real Java bugs to a test that distinguishes two versions. | Ask for a concrete input, expected and observed public results, cause, file and line. Check an independently authored oracle and run the clean twin. Never compile a model response. |
| **Supported elsewhere.** [Anthropic's agent evaluation guide](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents) separates tasks, trials, outcomes and grading. The [golden review comments project](https://github.com/ai-code-review-evaluations/golden_comments) illustrates collecting expectations outside the reviewer. | Keep labels out of Pi's workspace, track attempts independently and measure misses, false alarms and incompletes. Compare the same model, files and prompt schema. |
| **Supported elsewhere.** [Aider's repository map](https://aider.chat/docs/repomap.html) ranks related symbols under a limited context budget. | Give Pi a small caller/callee neighborhood with source paths and line numbers. Retain search so Pi can correct the map. The first lab implementation uses breadth-first class references. |
| **Supported elsewhere.** [Microservice testing guidance](https://martinfowler.com/articles/microservice-testing/) distinguishes service interactions and contracts. | Compare the producer's guarantees with each consumer's interpretation. Look at units, field defaults, valid states, return envelopes, retry effects, date boundaries and whether an operation completes twice. Trace back to the user's visible result. |
| **Observed.** [Pi's JSON event stream](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/json.md) exposes tool outcomes and message completion. Our [scripted transport test](../tests/test_lab.py) catches an actual repeating read in Pi. [OpenHands](https://github.com/OpenHands/software-agent-sdk/blob/main/openhands-sdk/openhands/sdk/conversation/stuck_detector.py) independently implements repeated and alternating action checks. | Measure tool plus normalized arguments plus the returned result. Let a read advance to another chunk. Interrupt a repeated cycle and label the attempt incomplete. |
| **Proposed.** [Pi skills](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/skills.md) can load focused instructions on demand. [SkillsBench](https://arxiv.org/abs/2602.12670) reports benefits for curated skills in a different mix of tasks and agents. | Test one workflow-specific skill against the same short text in the prompt. Record whether Pi loaded the skill. A missed invocation and an ineffective skill require different interventions. |
| **Proposed.** [Pi extensions](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/extensions.md) and [tool design guidance](https://www.anthropic.com/engineering/writing-tools-for-agents) suggest ways to expose small, task-specific operations. | Try one read-only lookup that returns a route and candidate request/response types with line citations. Start with a local script. Move it to MCP only when another client or shared data source needs it. |

## What has failed or can cause harm

| Risk | Evidence and response |
| --- | --- |
| Treating contact with a model as a successful review | **Observed.** A successful READY probe does not test tools. Our first live minimal pricing prompt returned JSON but failed the expected tuple. Test a real tool call and a verified counterexample separately. |
| Counting a timeout, malformed report or empty stream as clean | **Observed.** In an unscored Checkout pilot vanilla reached 10 turns in 27.405 seconds. The map plus guide arm hit its 4,096 output limit on its first turn in 76.414 seconds. Both were incomplete. They cannot establish which arm finds more bugs. |
| Letting reasoning consume the whole response | **Observed.** Nemotron can exhaust the output allowance before producing a report. [NVIDIA's API reference](https://build.nvidia.com/nvidia/nemotron-3.5-lightning-30b-a3b/apireference) documents reasoning_budget. We verified the outgoing parameter with a loopback endpoint. Its effect on detection must be measured on the hosted model. |
| Flooding the context with every file, generated instruction or MCP schema | **Supported elsewhere.** [SWE-PRBench](https://arxiv.org/abs/2603.26130) found that richer context hurt detection in one PR experiment. [Evaluating AGENTS.md](https://arxiv.org/abs/2602.11988) found additional costs and mixed task outcomes. [Anthropic on MCP](https://www.anthropic.com/research/code-execution-with-mcp) describes the overhead of eager tool descriptions. These are different workloads. Test one small artifact at a time. |
| Equating activity with evidence | **Observed in Trace.** A root search filtered to one file missed a peer. A one-line read hid the final calculation. The [previous reviews](../TRACE-CODE-REVIEW-2.md) document those cases. A tool count or nonempty report cannot verify that a judgment is correct. |
| Running indefinitely until the model says it found a bug | **Proposed safeguard.** This selectively rewards false positives and repeated guesses. Stop on budget, track abstentions and evaluate a second attempt as additional cost. Do not replace the first outcome. |
| Using the same model to grade its own work | **Proposed safeguard.** Prefer regression tests, invariant checks, independent source citations and blinded adjudication. A second model may triage disputes. Agreement is not an executable oracle. |
| Promoting a change on aggregate hits per 1,000 random starts | **Proposed safeguard.** Separate target prevalence, access to relevant code, tool reliability, diagnosis, reporting and verification. With unknown prevalence a low hit rate cannot identify the failing stage. |

## Runtime and loop handling

For the initial comparison, stop at 180 seconds per target, 75 seconds without stream activity, 14 assistant messages, 20 tool starts or 64,000 reported cumulative tokens. A fresh process owns each target. The limits are hypotheses, not universal optimums. See [the protocol](PROTOCOL.md) for precise counting. A wall timer still applies while reasoning tokens stream.

1. Fingerprint each completed action by tool, canonical path, sorted arguments, success flag and SHA-256 of the observation. Do not save raw thinking. A different offset or changed result is new evidence.
2. Stop at three identical consecutive cycles of length one, two or three. Also stop after three consecutive tool failures or six actions without a novel successful result. Report the exact stop reason. Verify that different pages of a file continue.
3. In the first comparison, terminate the process group and continue with the next scheduled assignment. A new process avoids carrying a loop forward. An operator stop, exhausted quota or access failure stops further work. Repeated 429s get bounded cooldowns and a distinct rate-limit status.
4. For a future recovery arm, allow one redirection using the missing evidence, then give a fresh context only the cited observations and unfinished question. Charge both attempts to the original budget. Test recovery against the hard-stop control before enabling it.
5. Tune the budget with **extra verified findings per extra minute**, the change in false alarms, and completions lost to caps. A fast invalid answer is not a speed win. Keep an independent holdout when changing these limits.

## Reusable prompt for an ordinary review

This template is a candidate for larger repositories. The exact lab arms are versioned in [engine.py](../lab/engine.py).

> Begin at the assigned function. Identify the user's operation and the observable promise made by its caller. Read both sides of the nearest service boundary. Follow state changes through the downstream write and the response seen by the caller. Find another implementation or consumer of the same state. For any suspected mismatch, construct a small legal input and calculate the expected and actual result. Try to refute it using validation, retry behavior, guards and later transformations. Report the causal code lines, reproduction, reach and priority. State missing evidence explicitly. A clean result is valid. Do not invent frequency, revenue or customer harm.

P1 needs a plausible failure in a core journey, broad service impact or material GMV exposure. P2 is an ordinary functional failure. P3 needs an unusual but credible trigger with consequences. P4 covers low-impact cleanup. Severity calibration needs a separate business review.

## Development evidence

In [dev02](../results/dev02/), the guide alone verified 2 of 8 faulty tasks, tied with vanilla, despite producing five correct numeric examples. A graph-selected packet plus guide verified six. A packet alone verified five, finished every task and used 78.4% fewer reported tokens than vanilla. The sample is small. These are leads for replication.

- For the packet arms, all 11 verified reports arrived within five assistant messages. Three took more than a minute. Time and message limits constrain different behavior. A blanket 60-second cap would have lost those three reports if elapsed times had stayed the same.
- A strict JSON-only reader would have counted neither of vanilla's two verified findings. Preserve safe single-object extraction as its own measurement. Never interpret guessed fragments or multiple verdicts as confirmed results.
- The packet arm found seven reproducible differences. Two named the wrong line. Separate diagnosis from source localization. Measure an exact quote-based resolver and retain its original score.
- No live cycle stop fired in this run. The loop detector is tested with controlled tool events. Its benefit in live reviews remains unknown.

### Held-out result

[Confirmation](../results/confirm01/) supports a gain in producing complete, correctly localized findings on small Java contracts. It also showed a cost in clean-case handling. Both arms completed the same number of assignments. Guided lost four controls and vanilla lost two. The overall decision rule was missed. Never deploy on faulty cases alone.

The [replay](../results/limits.md) favors an initial 120 seconds and eight replies for a complete small packet if latency matters. The original 180 seconds and 14 replies remain a safer comparison budget for navigation-heavy work. Measure the impact again on multi-file state transitions. Preserve the 75-second idle timeout, token and tool limits in either case. No automatic retries on already completed cases.

## Operational failures in larger studies

- [Skill trial](../results/skills01/) · Pi fetched a mounted workflow skill on only 2 of 16 discovery assignments and 8 of 16 prompted assignments. An installed skill is not evidence of active use. Record actual successful reads. A short inline instruction avoids an extra tool round. Its net effect here remains unresolved because provider interruptions varied across arms.
- [Route study](../docs/ROUTES.md) · A class-name map can spend the whole context on irrelevant implementations. Matching request paths retrieved the correct receiving file in every authored version. Always benchmark retrieval independently. Hosted detection quality remained unmeasurable in that run.
- [Checkout](../results/journey01/) · A rate limiter between reviews cannot control the number of calls made *during* a review. Even a ten-second interval between requests sometimes got HTTP 429 here. Keep one process at a time, obey positive retry delays, pause after repeated throttling and report the incomplete workload. A rate interruption is neither a finding nor a clean verdict.
- [Quote arm](../results/skills01/) · Only one full-line quote resolved unambiguously and it gained zero verified findings. A suggestion to quote a line did not fix the score by itself. Keep the strict causal location check. Try stable IDs or a selectable citation tool as separate experiments.

### A complete packet can still fail

The [single-call checkout trial](../results/single01/) had no HTTP 429s. Even with all production code supplied, 24/40 attempts returned uncertainty. Supplying 13 real output examples produced one verified detection and two false alarms in that arm. The host knew all ten faulty versions had an observable discrepancy in the samples. Pi had to derive the expected values. Measure whether a tool can align one state transition at a time, explicitly associating an input and a returned value with a contract clause. Keep a clean negative control for every such experiment.

### Do not automatically increase thinking time after a miss

The [budget replay](../results/budget01/) raised requested reasoning from 1,024 to 3,072 with the same 4,096 per-message ceiling. The 20 matched checkout tasks produced more correct control decisions, twice the model time and zero fully verified reports. There were two executable counterexamples. Both cited the wrong location. Improve the missing step before adding another pass. For example, let a deterministic checker select among quoted statements from the retrieved source, and preserve the original report as well as any correction.

### Loop observations

The numerical runs recorded 22 previously seen tool outcomes across 309 assignments. No live run reached the identical-cycle cutoff or six stale actions. One hit three consecutive tool failures. The scripted loop tests establish that the controller interrupts the tested cycles, while the live sample gives no estimate of the time saved by this policy. Throttling was far more frequent. Distinguish repeated evidence, tool failures and provider errors in the dashboard.
