# Follow-up experiments

These studies are exploratory. The first frozen comparison and its promotion rule remain unchanged. No repeated case becomes new confirmation data. Keep the same hosted Nemotron model, Pi sandbox and budget unless a named arm changes a particular limit. All trials have an explicit stop time and a unique ID. Keep failures in the denominators.

## Skills and location errors

Use the eight original development programs and their clean twins, in randomized order with seed 22003. Give each of the five arms the same map, public contract and baseline task. Compare the following additions to the map alone.

| Arm | Change |
| --- | --- |
| map | No extra instructions |
| inline | Paste the exact body of the [skill](../pi/skills/service-contracts/SKILL.md) into the task |
| discover | Advertise that same skill to Pi and leave invocation to the model |
| skill | Advertise it and explicitly request a read before analysis |
| quote | Ask for a verbatim causal statement as well as a line number |

Measure completed skill reads, including failed attempts in the denominator. A successful read is evidence of retrieval. It does not show that the model used the instructions. Measure the skill's overhead from the whole run, including tool responses. Keep all conditions in the same randomized blocks.

For quote, keep the original line number in the primary metric. A separate mechanical resolver can locate a verbatim nonempty source line after trimming surrounding whitespace. It must occur exactly once in the cited file and the file must be unique. Do not search the reference version, consider nearby mutations, use fuzzy matching or correct any other field. Report both gains and losses caused by this resolver.

## Checkout lifecycle

Use 10 pairs of versions of one [original application](../fixtures/checkout/), 12 interacting Java classes in seven directories. They model a storefront, order workflow, billing, returns, delivery, posting and a balance projection running in a single process. The result depends on shared state, signed amounts, field names and retry identity. The 5,000 unrelated generated files add 100,000 physical lines of navigation noise. The core itself has 195 lines. Do not call this ten independent services or use independent-case significance tests on these variants.

Each control is a different equivalent expression. Its treatment differs in one statement. Run the original fixture generator with `.venv/bin/python -m lab.journeys` to enumerate the complete input domain for all variants without contacting any model. [Exhaustive results](../results/checkout-oracle.csv) record the content hashes and disagreement counts. Each of the ten controls agrees on all 160,320 legal inputs. One boundary variant differs on just 64 inputs. Only the product files enter the review mount. The original source, Java test drivers and grading results stay outside.

Use seed 24007. Compare vanilla, map, and observations. Give map and observations a 10,000-character limit to accommodate all reachable code. The observations arm includes a fixed set of input and output pairs produced by a host-owned observer on the assigned version. It never supplies expected values. Choose probes once for the whole workflow, independently of version and grading outcome. This arm requires trusted executable fixtures. It cannot be directly transferred to a static-only review. Track whether a reproducer reuses one of the probes and whether any probe would have exposed the fault.

For both studies, report raw paired differences, errors and elapsed time. Experiments can be curtailed by the overall campaign deadline or a provider stop.

## Reproduction

After provisioning the separate host credentials, each command below consumes hosted inference quota. Set an explicit UTC deadline for the campaign. Run sequentially and inspect each stop before starting the next.

```bash
set +x
.venv/bin/python -m lab.run --live --run my-skills --stage skills --seed 22003 --until "$DEADLINE"
.venv/bin/python -m lab.report my-skills
.venv/bin/python -m lab.run --live --run my-checkout --stage journey --seed 24007 --until "$DEADLINE"
.venv/bin/python -m lab.report my-checkout
.venv/bin/python -m lab.limits my-skills my-checkout
```

### Rate limit checkpoint

At 16:46 UTC the skills01 runner stopped on three consecutive HTTP 429 classifications. Across 59 attempts, 16 were interrupted this way. The hosted model was still responding during the final two assignments. We had no explicit quota-exhaustion signal. [NVIDIA's hosted model troubleshooting guide](https://docs.nvidia.com/rag/latest/troubleshooting.html#rate-limit-issue-for-nvidia-hosted-models) identifies 429 as a rate limit. We cannot infer the account's exact allowance, time window or reset from this status alone.

Pause for at least 15 minutes after the breaker, then resume the same run at the next unattempted case once. Retain every interrupted attempt. If the breaker fires again, pause at least 30 minutes and reduce request frequency for later experiments. Never introduce a fallback provider, parallel model process, second account or new credentials to bypass a limit. Stop on any explicit quota exhaustion or at the original deadline. Provider disruption makes this an exploratory operational measurement.

## Request pacing for checkout and later runs

The [Pi extension hooks](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/extensions.md#before_provider_request) let a host delay a call before sending it. The [lab extension](../pi/extensions/pace.ts) uses this hook without reading the request. It emits a numeric response status and any HTTP 429 retry delay using the response hook. No request payload, headers, provider error text or secrets enter the exported CSV. It is opt-in and intended only for the lab's headless Pi JSON transport. A [loopback test](../tests/test_lab_pace.py) uses installed Pi, two calls, a controlled 429 response with a retry delay, and a third call in an independent no-tools process.

After a second rate-limit stop on routes01, leave at least 30 minutes before starting journey01. Add `--spacing 75 --interval-ms 10000` to the checkout invocation above. Start new assignments at least 75 seconds apart and request at least ten seconds between model calls within an assignment. Keep the 180-second wall timer running. A provider-delivered retry interval takes precedence over any shorter local cooldown. Per-call waiting can reduce time available for reasoning, so keep paced results separate. If the endpoint refuses new work repeatedly, stop the affected study and record the actual reason. There is no model or account fallback.

### Incomplete checkout run

[journey01](../results/journey01/) stopped after the first two blocks, both correct versions. The per-call delay ran inside each trial. There were 24 observed HTTP responses. Five were 429s with no positive retry delay observed. The sixth assignment outcome was a stop after three tool errors. None reached a verdict. Do not infer that the model missed a fault or cleared a control. No faulty versions had been sent. Keep this run closed.

### Single-call checkout study

After at least 30 minutes, compare the same [checkout versions](../fixtures/checkout/) with no tool calls, using only a bounded packet. A host check requires the complete set of 12 production files and no truncation. One Pi request receives the full packet. An independent request receives the same material plus the [fixed input and output observations](../lab/variants.py). Both still need an independent expected value, an executable counterexample, cause and location. No case labels or precomputed differences are supplied. The two controls attempted earlier are included in both new conditions. Do not pool any results with journey01.

Use seed 25111 and 90 seconds between assignments. Each is limited to one response. Count every attempted trial and use descriptive comparisons because there is only one checkout application. The observation arm is a test of information from a trusted fixture. The tool-free packet arm can be used without running application code.

```bash
set +x
.venv/bin/python -m lab.run --live --stage single --seed 25111 --run my-single \
  --spacing 90 --interval-ms 10000 --until "$DEADLINE"
.venv/bin/python -m lab.report my-single
```

### Conditional budget check

At 20/40 single01 assignments no calls were throttled, but six of eight faulty attempts were uncertain. Each of those eight reached 1,023 reported reasoning tokens. Reaching a limit alone does not prove that more reasoning will help. If time and service availability permit after the untouched routed comparison, test a 3,072 reasoning request in the single-call observed arm. Keep the 4,096 total output ceiling. Keep seed 25111, spacing, conditions, all cases and original scores unchanged. The larger reasoning budget may crowd out the report. Treat this as a time-separated matched diagnostic on a reused dataset. Compare verified findings, correct controls, false alarms, truncations, reported usage and uncertainty. A partial run should compare only identical attempted cases.
