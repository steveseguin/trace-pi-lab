# Retrieval at a service boundary

## Hypothesis

A Java class map can miss the actual recipient of a request when services communicate through route strings. A caller and controller selected by their shared path may let Pi reproduce more functional defects while controlling false positives. This is a separate follow-up benchmark. It cannot change the earlier confirmation result.

## Dataset

[Sixteen additional Java workflows](../studies/routes.py) include amount units, different field names, swapped values, rounding order, conditional promotions, capacity, elapsed time and distribution rules. The sender calls an in-process transport that selects the receiving controller by annotation through a Java service registry. The controller is one of 25 possible consumers. These are real compiled Java calls using a lab-authored transport. There are no Spring dependencies or networked services. Each control has a single-statement faulty twin. The host provides registration metadata to Java and keeps its driver away from the reviewer.

Independently execute 125 boundary combinations and 64 fixed random inputs on each of the 32 versions. Each control must agree with the reference for every sampled input. Every seeded change must give at least one observable discrepancy. For offline verification from the project root run `.venv/bin/python -m studies.check_routes`.

## Offline result

At the same 7,000-character allowance the [class-only map](../lab/engine.py) included the public caller in 32/32 and the actual consumer in 0/32 generated versions. The [route-aware map](../review_packet.py) included both in 32/32. The [per-version audit](../results/route-retrieval.csv) uses the 28 Java files per fixture. It counts file inclusion. It gives no evidence of correct model diagnosis or the frequency of this pattern on other projects. The competing handlers sort before the intended handler, an intentionally difficult case for alphabetical traversal. The sample shares a transport and template. Treat correlated mistakes as a limitation.

## Hosted comparison plan

Randomize 16 pairs of inputs in blocks with seed 31847. Add 5,000 background files to the 28 files in each version. Compare vanilla Pi to the same Pi task with the route-aware, line-numbered source packet. Keep the output schema, read-only tools, absence of skills, 180 seconds, 14 replies, 1,024 reasoning budget, 20 tool starts, 64,000 cumulative tokens and 75-second idle cutoff fixed. Keep the short output instruction common to both arms. Use only the case snapshot to select source. No source quotes, execution samples or extra checklist in either arm. Record the prepared packet's coverage separately from the verdict and do not give the coverage metric to the model.

Use the same strict outcome as the initial study. Report all attempts, hits, false alarms, correct clean verdicts, interruptions, and exact paired wins and losses. Report a two-sided sign test on discordant faults only if the sample completes. Require more verified hits, p below 0.05, no additional false alarms and at least as many correct clean verdicts before a narrow positive claim. Shared transport makes inference conditional on this fixture family. Keep this separate from the first study. A claim of superiority on enterprise software needs independent real projects.

Use `--stage routes --seed 31847 --spacing 75` for this comparison. The 75-second minimum interval applies between assignment start times. A single Pi assignment can send multiple model messages. The host still backs off on 429 responses. Once the breaker fires again, wait at least 30 minutes before a single restart at the next assignment. No provider change or repeat of a scored trial.

### First interruption

The [first checkpoint](../results/routes01/) after 11 assignments contained seven rate-limited attempts. At 17:37 UTC the runner paused after three consecutive rate classifications. The 75-second spacing applied to new Pi processes. It did not space out individual model calls made as tools returned. All six vanilla attempts in this checkpoint were interrupted. No quality comparison is warranted under that imbalance. Continue this run under the unchanged settings only once after at least 30 minutes, without repeating any rows. Keep changes to per-call pacing in a separate study.

### Final stop and unused workflows

After the one allowed restart, the breaker fired at 18:17 UTC. We closed routes01 with 18 attempts out of the planned 64. All nine vanilla assignments and three of nine route assignments were throttled. None of these assignments will be retried. The [report](../results/routes01/) cannot identify better diagnostic quality.

Exactly eight workflows have neither version attempted in routes01. A [test](../tests/test_lab_routes.py) checks this against the published rows. Reserve these for a separately named exploratory comparison with pacing. Use seed 28711, the same 5,000 background files, and the original 180-second limit. Compare vanilla, route with tools, and the route packet alone using Pi's no-tools option. The latter uses one reply and must report uncertainty when evidence is incomplete. The host must not pass any expected values or fault labels. Restrict claims to descriptive counts. A late switch to paced trial delivery and the small sample preclude treating this as the original preregistered confirmation. Report provider stops in full.

For the exploratory unused-workflow comparison use `--stage paced --seed 28711 --spacing 75 --interval-ms 10000`. The request hook is active in all three arms. Assignment start spacing and pauses within assignments count separately. Retain any 429 or other noncompletion as a failure. The one-shot arm receives the same retrieved source as route and has no tools. The model can abstain. Stop on three successive rate responses or the original deadline.

### Pacing checkpoint and packet coverage

After 13 of 48 attempts, paced01 stopped on three consecutive 429s. Seven attempts were rate interrupted. All five vanilla attempts were among them. The four packet-only assignments completed, verifying three faulty versions and clearing one control. Keep the paired study closed as inconclusive.

If time remains after the larger reasoning trial, complete descriptive coverage of the same eight workflows under the single-request condition only. Use `--stage remainder --seed 28711 --spacing 90 --interval-ms 10000`. The 12 remaining packet assignments exclude all four inputs already attempted in the packet arm. This does not complete the other arms. Do not compare the expanded packet denominator with the interrupted vanilla sample. The fixed set is defined by scheduling and rate interruptions, with no case-level score filtering. No changes to budget or prompts relative to the packet arm.
