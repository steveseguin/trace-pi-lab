# Pi review decision

**Keep the dashboard unchanged. Try source packets as an opt-in aid.** On small held-out Java contracts, the compact source map and checklist yielded substantially more correctly localized, reproducible reports. They also failed to clear as many correct versions. Performance on the larger, stateful checkout was poor. The results do not establish an improvement across projects.

## What changed

The original experiment held Pi 1.10.0, NVIDIA-hosted Nemotron 3.5 Lightning, the assignment, output requirements, source isolation and budgets constant. The intervention added line-numbered source from up to three class-reference hops and a short checklist. Pi could still use read, grep, find and ls. [Exact prompt components](https://github.com/steveseguin/trace-pi-lab/blob/158c8dd/lab/engine.py) and the [selection rule](PROTOCOL.md) are versioned. The existing two-stage dashboard reviewer and earlier DSF, GLM, Codex and Luna experiences have no matched scores here.

| Separate confirmation metric | Vanilla | Map + checklist |
| --- | ---: | ---: |
| Faults with verified example, location and required fields | 2/12 | 9/12 |
| Faults with correct numeric example regardless of report quality | 8/12 | 11/12 |
| Clean versions correctly cleared | 10/12 | 8/12 |
| False alarms on clean versions | 0/12 | 0/12 |
| Incomplete assignments | 4/24 | 4/24 |
| Reported tokens | 857,967 | 419,887 |
| Total model seconds | 921.4 | 1,082.5 |

[Paired confirmation](../results/confirm01/) had seven wins, zero losses and five ties for the guided approach. Two-sided exact sign p = 0.015625 for the faulty sample. Fewer correct controls failed the separate predeclared condition. Zero false alarms in a dozen controls cannot establish a low production false alarm rate. Five vanilla misses were one or two lines away in the correct file. A tool that improves localization alone can substantially change the final score.

In a [different checkout test](../results/single01/), the host could detect every seeded disagreement in its sample table. Pi got all 12 source files and the actual outputs but had to derive the expected results. It verified only one of ten faults and raised two false alarms. Increasing the [reasoning allowance](../results/budget01/) yielded two reproducible examples with wrong source locations and zero strict hits. The routed comparisons suffered provider interruptions. Treat their partial results separately.

## Recommended pilot on an approved project

1. **Define the unit of work.** Sample one service, then a method, using a recorded seed. Also retain a distinct sample of known functional regressions with unmodified clean twins. Keep fixes, incident labels, oracle scripts and change history outside the review mount. A uniform service sample intentionally gives small teams more weight per method.
2. **Retrieve evidence before prompting.** Start with the public caller, the relevant service boundary, the state owner, the eventual return value and one comparable consumer. Prefer precise file lines and method bodies over generic architecture commentary. Check whether the owning handler is actually present. Use [the local packet tool](PACKETS.md) to inspect a target. Route matches and inferred type links can be wrong.
3. **Ask for a disprovable claim.** Give a small example of the user's operation, the expected and inferred actual results, a source citation, the first causal statement and a reason tied to user impact. Check guards, later corrections, retries and unit conversions. Permit clean and uncertain decisions. Use [the prompt](FIELD-GUIDE.md#reusable-prompt-for-an-ordinary-review) and [the priority definitions](FIELD-GUIDE.md). A matching quote still requires independent verification.
4. **Set a bounded runtime.** For tool-driven navigation start with 180 seconds, 75 seconds without activity, 14 completed replies, 20 tool starts and 64,000 reported tokens. Use 4,096 output and request 1,024 reasoning per message. Count provider waits within the wall budget. For small, complete packets test 120 seconds and eight replies. In [cutoff replay](../results/limits.md) each limit alone retained all guided confirmation hits. They were not jointly validated in a live comparison.
5. **Interrupt unproductive work.** Stop after three identical cycles of one to three tool calls, three consecutive tool errors, or six calls without a novel success. Compare normalized arguments and observation hashes so paging and changed data count as progress. Kill the process group, mark incomplete and start a fresh case. Keep a separate rate breaker, honor retry delays and stop on explicit exhaustion. See [implementation](../lab/engine.py) and [tests](../tests/test_lab.py).
6. **Verify before triage.** Replay a failing example on both versions in an approved test environment, or get an independent owner to verify the contract. A plausible story cannot establish priority, customer reach or GMV. Track duplicates by root cause. Report verified bugs per attempted faulty case, false alarms, controls correctly cleared, interruptions and cost. Never count an interrupted review as a clean decision.

## Next decision

An approved, representative set of historical functional regressions with blind clean twins would answer more than additional synthetic repetitions. First compare source retrieval independently of model judgment. Then test the actual deployed workflow, stock Pi and packet-assisted Pi on the same frozen sample. Include one human-blinded check of both reported findings and missed cases. Test an MCP connection only if an existing authoritative schema or route registry supplies information the source lacks. The [backlog](BACKLOG.md) records evidence still needed.

The high fault fraction in the lab differs from random production sampling. Thousands of templated background files exercise navigation, while the active implementations remain small. No third-party application was reviewed in this campaign. The tests therefore cannot identify the cause of an earlier one-in-a-thousand result.

## Where a single call may help

The [eight route-only pairs](../results/README.md#route-packet-coverage) fit a complete caller, transport and receiver into one packet. This elicited six verified reports, seven clean decisions, no false alarms and two uncertain decisions. The incomplete tool-enabled controls prevent a relative quality claim. Use this as a narrower pilot when the contract and implementation both fit. If the operation depends on an omitted schema, dynamic dispatch, multiple event histories or hidden compensation, preserve uncertainty and gather more evidence.

## Transfer result

A fresh private clone passed all 73 tests and replayed all 75 numerical examples without the original private workspace. In [six hosted calls with the generic reviewer](../results/README.md#standalone-reviewer-transfer-check), two controls were correctly cleared, three reports were incomplete, and the one candidate matched a real source line but missed the edited statement. The transfer exercise confirms that the software runs. It provides no evidence that the numerical score carries over to general-purpose reporting.
