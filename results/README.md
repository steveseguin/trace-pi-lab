# Measurements

## Historical discovery and triage

- [Inkling and Luna on historical Ninja bugs](inkling-history/README.md) · 396 calls across selected excerpts, normal review regions and visible claims. The [interactive comparison](inkling-history/index.html) includes individual meters, paired controls and a CSV download.
- [Same-file boolean evidence](boolean-context/README.md) · 36 verifications on generated cases, including the failed initial experiment.

## Trace v2 development

The [Trace v2 pilot](v2-pilot/README.md) is a separate series with eleven hosted assignments and 24 development wire replays. Its repeated cases and incomplete metering are excluded from the earlier study and the locked v2 benchmark.

The tables count the whole assigned workload, including failures. Read the [decision rule](../docs/PROTOCOL.md) before interpreting rates. Instrumentation pilots are excluded from the selection sample.

| Run | Scope and interpretation |
| --- | --- |
| [dev01](dev01/) | Stopped for diagnosis after two complete matched sets. Eight trials produced one valid clean answer, five format failures, a turn limit and a token limit. The case mix was one clean and one faulty workflow. Insufficient to select a candidate. The original failures remain recorded. |

To regenerate a table on the host, use `.venv/bin/python -m lab.report dev01`. Each CSV contains measured fields only. Digests identify the target code and prompt. Background files are deterministic for the recorded build and count. The input code for dev01 is [commit 4e6f12d](https://github.com/steveseguin/trace-pi-lab/tree/4e6f12d).

[Six transport diagnostics](transport.md) separated report formatting from correctness.

[dev02](dev02/) repeats the four-arm development comparison with common output instructions and separate accounting for wrapped answers. Each checkpoint lists the number of attempted assignments. Use final data only for selection.

### Development selection

All 64 [dev02](dev02/) trials finished. The [frozen selection](dev02/selection.json) went to the map plus checklist. It verified 6/8 faults against 2/8 for vanilla and returned 6/8 correct clean decisions against 8/8. Zero false alarms for every arm does not offset incomplete controls. The map alone verified 5/8, gave correct clean decisions on 8/8, finished all 16 assignments and used 123,007 reported tokens against 568,915 for vanilla. It produced seven valid counterexamples. Two of those named a wrong line.

This sample chose an approach. It cannot validate that choice. The separate confirmation sample uses only the selected approach and vanilla. The measured development configuration and scoring code are in [commit 53aa046](https://github.com/steveseguin/trace-pi-lab/tree/53aa046).

### Held-out comparison

The [48 confirmation assignments](confirm01/) used 12 previously untouched pairs. Guided Pi verified 9/12 faults and vanilla verified 2/12. On the paired faulty versions there were seven guided wins, no vanilla wins and five ties. The exact two-sided sign test gives p = 0.015625. Each approach completed 20/24 assignments with zero observed false alarms. **The overall promotion rule failed.** Guided Pi correctly cleared 8/12 controls to vanilla's 10/12. All four guided interruptions occurred on controls, including a provider error. None were removed or rerun.

The gap in *diagnosis* was smaller than the gap in complete reports. Guided produced 11 executable examples to vanilla's eight. Six vanilla examples missed the precise causal location. Five were off by one or two lines in the correct file. One guided example missed the line by one and another had a priority outside the required schema. A localization aid might improve a report without changing diagnostic ability.

Guided used 419,887 reported tokens versus 857,967 for vanilla, about 51% fewer, yet took 1,082.5 seconds versus 921.4 seconds across both classes. A drop in messages did not guarantee a faster run. The [cutoff replay](limits.md) retains all guided confirmation hits at 120 seconds and eight turns when varying the limits separately. A 90-second or five-turn cap would have lost one each. These numbers are conditional on this sample, endpoint and instrumented build.

Recreate the frozen baseline with [commit 158c8dd](https://github.com/steveseguin/trace-pi-lab/tree/158c8dd). The order seed does not fix the provider's responses. The later runner adds instrumentation and separately named experiments.

### Skills and citations

The [80 exploratory assignments](skills01/) finished after one rate-limit breaker and a 15-minute cooldown, retaining every attempt. The instructions were read in 2/16 automatic discovery assignments and 8/16 explicit skill assignments. This measures successful reads of the mounted skill. It cannot establish that instructions were followed. The inline version verified six faulty cases but correctly cleared only three clean controls. The map alone verified four faulty cases and cleared all eight controls. Explicit skill use verified four and cleared five.

Throttling interrupted 25/80 assignments, ranging from one in the map arm to seven in the inline arm. More messages can expose an approach to more provider interruptions. Do not estimate a skill's reasoning benefit by deleting interrupted assignments or attributing every interruption to the skill. The quotation arm supplied a uniquely resolvable full line just once and recovered no additional verified hits. Keep the raw line metric. Next try source IDs chosen from displayed lines.

The implementation for this run is [commit 422d75f](https://github.com/steveseguin/trace-pi-lab/tree/422d75f).

### Routing and provider reliability

[Offline retrieval](route-retrieval.csv) found the operating controller in all 32 route-aware packets and none of the class-only packets on this deliberately crowded transport. [Hosted comparison](routes01/) stopped after two rate-limit breaks. We attempted 18 assignments. All nine vanilla attempts were interrupted. Do not compare diagnostic quality on these rows. The [design and stop record](../docs/ROUTES.md) preserve the 46 unattempted assignments and reserve only wholly untouched workflows for a future paced experiment. The runner is at [commit ed37f57](https://github.com/steveseguin/trace-pi-lab/tree/ed37f57).

## Verify reported behavior offline

Each scored run folder includes a `witnesses.csv` file of bounded integers, a fixture file name if recognized, line, allowed priority and an indicator of nonempty explanation. No narrative or model transcript is needed. From the repository root, run the following with the project's Python environment and a JDK.

```bash
.venv/bin/python -m scripts.evidence dev01 dev02 confirm01 skills01 routes01
```

The [replay script](../scripts/evidence.py) checks that every published witness appears once, recompiles both versions, compares the observed integer to the recorded value and the clean result to an independent Python formula, checks the source hash, and recomputes the causal line and qualification. On the first five runs, 63/63 reported witnesses replayed and 48 met the strict grade. Repeated assignments overlap and do not represent distinct bugs. Replay cannot authenticate model provenance, subjective explanation quality or severity. It uses only the code and CSVs in this repository. The optional host-only export mode needs the private records.

### Checkout under request pacing

[journey01](journey01/) reached six assignments and zero verdicts before a rate-limit break. Only clean versions were reached. We measured 24 HTTP responses across the six trials, including five HTTP 429s. One assignment stopped on repeated tool errors. A 10-second interval between model calls did not keep the service available throughout these reviews. The [follow-up plan](../docs/FOLLOWUPS.md) switches to one request per task and verifies complete source packets. Code for journey01 is at [commit 1794aaf](https://github.com/steveseguin/trace-pi-lab/tree/1794aaf).

### One call per checkout

[single01](single01/) finished all 40 assignments without rate interruptions, using 90-second spacing, no tools and one reply. Pi got the complete 12-class source in every packet. A second condition also supplied a table of 13 observed outputs. Each faulty version had at least one observation that contradicted the contract, a coverage check performed by the grader. The reviewer saw no expected values.

| Material supplied | Verified faults | Executable examples | Correct clean controls | False alarms | Uncertain | Incomplete |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Source | 0/10 | 1 | 0/10 | 1 | 13 | 2 |
| Source and actual outputs | 1/10 | 1 | 1/10 | 2 | 11 | 3 |

[The two reproducible examples](single01/witnesses.csv) are instructive. A 500-cent order should waive the fee, but the faulty comparison charged 535. Pi cited the exact changed line when shown observations. This defect affected only 64 of 160,320 inputs. It also recognized a 35-cent residual charge after cancellation from source alone but did not supply a valid causal location. Neither method is reliable on this application.

All 40 responses reported 1,023 reasoning tokens with a 1,024 budget request. Four exhausted the overall output allowance. The runner used [commit 0fe1ecc](https://github.com/steveseguin/trace-pi-lab/tree/0fe1ecc). Offline replay uses `.venv/bin/python -m scripts.evidence single01`.

### Eight untouched routed workflows

The [paced study](paced01/) ended on its rate breaker with 13/48 assignments attempted. All five vanilla attempts ended in HTTP 429s, as did two of four route-with-tools attempts. No-tools received four decisions in four calls, including three verified findings and one correct control. Those few completed cases cannot establish an advantage over a baseline with no completed cases. Check the [packet-only continuation plan](../docs/ROUTES.md) for the missing assignments. Both the paired runner and pacing extension were at [commit 0fe1ecc](https://github.com/steveseguin/trace-pi-lab/tree/0fe1ecc).

### Reasoning budget diagnostic

[budget01](budget01/) repeated the observed condition of [single01](single01/) after raising requested reasoning from 1,024 to 3,072. All 20 source and prompt hashes matched. All runs used their requested reasoning allowance to within a token. The comparison is time-separated and reuses cases.

| Requested reasoning | Verified / faulty | Reproducible | Correct clean / controls | False alarms | Unsure | Length stops | Reported tokens | Model seconds |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,024 | 1/10 | 1 | 1/10 | 2 | 11 | 2 | 84,520 | 275.9 |
| 3,072 | 0/10 | 2 | 6/10 | 2 | 4 | 4 | 123,630 | 573.7 |

Longer reasoning made more decisions. It missed both causal locations despite computing two real discrepancies. The same 4,096 output ceiling left less space for the answer. Keep 1,024 as a starting configuration. A tighter intermediate state trace remains worth testing. The code and schedule are at [commit c3f5751](https://github.com/steveseguin/trace-pi-lab/tree/c3f5751).

### Route packet coverage

The 4 packet trials in [paced01](paced01/) and 12 remaining packet trials in [packet01](packet01/) cover the eight workflows and their clean versions exactly once. All 16 used the same packet prompt, model and single-request policy. The minimum time between assignment starts changed from 75 to 90 seconds. The [disjointness test](../tests/test_lab_routes.py) verifies no packet target was repeated. The continuation used [commit c3f5751](https://github.com/steveseguin/trace-pi-lab/tree/c3f5751).

| Packet coverage | Result |
| --- | ---: |
| Strict hits | 6/8 |
| Executable examples | 7/8 |
| Correct clean decisions | 7/8 |
| False alarms | 0/8 |
| Uncertain verdicts | 2/16 |
| Interrupted | 0/16 |
| Total reported tokens | 37,623 |
| Total model seconds | 159.6 |

This supports feasibility of a single-request review on compact routed operations. The missing head-to-head data prohibit ranking this against vanilla. Do not extrapolate to checkout, where the active behavior spans many related state transitions. The continuation alone has no comparator.

### Overall workload

Ten numerical runs recorded 309 assignments. The total includes diagnostics, incomplete experiments and repeated cases across arms. Provider usage counters reported 4,691,857 tokens over 1,285 assistant messages. Interrupted streams can undercount usage. These measures exclude health checks, early transport probes and the separate general-purpose smoke test. Of 309 assignments, 220 produced parsed verdicts and 49 ended in rate limiting. The remaining 40 stopped for other reasons. Across the numerical runs, all 75 published numeric witnesses reproduced and 56 also satisfied the strict grade. These are reports across repeated versions. They cannot be read as 56 distinct bugs.

Check study order, frozen selection, paired scores, workload and matched prompt digests, then recompile the two versions for each published numerical witness.

```bash
.venv/bin/python -m scripts.ledger
.venv/bin/python -m scripts.evidence dev01 dev02 confirm01 skills01 routes01 journey01 single01 paced01 budget01 packet01
```

### Standalone reviewer transfer check

All six [general-purpose Pi calls](scoped-smoke.csv) reached NVIDIA successfully. The [fixed smoke test](../scripts/scoped_smoke.py) reused three known workflows, each with a clean and a faulty version. It tested the packet mode of the standalone reviewer. Its schema differs from the numerical trial, so these six rows are outside the 309 assignments.

| Workflow | Clean version | Faulty version |
| --- | --- | --- |
| Loyalty | Clean | Incomplete after report validation |
| Checkout fee waiver | Incomplete due to answer format | Incomplete after report validation |
| First month billing | Clean | Candidate cited a real line but missed the edited statement |

The transport worked. Two clean decisions, three incomplete reports and one candidate without the seeded location provide no fully localized finding in this smoke test. The runner did not independently validate the natural-language reproduction. The candidate is unverified. The generic reviewer remains experimental. A next improvement would be to use a short list of source identifiers and a separately checked example, then repeat a blinded comparison against the production app's current reviewer.
