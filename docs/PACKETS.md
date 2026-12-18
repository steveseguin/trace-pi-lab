# Build a local Java review packet

Use a purpose-made, clean Java source snapshot with no credentials, answers or private context outside the intended review scope. This script only emits local text. The resulting packet contains source and must be handled like the source tree. No model call is made. The mounted Pi trial is a separate command.

```bash
.venv/bin/python review_packet.py fixtures/checkout --target orchestrator/CheckoutWorkflow.java:14
.venv/bin/python review_packet.py fixtures/checkout --sample-seed 825 --limit 8000
.venv/bin/python -m scripts.measure_packets
```

The first example selects a method by an original file line. The second uniformly samples a top-level directory containing methods, then a method within it. These probabilities overweight small directories relative to uniform sampling across methods. Save the seed, selected path and snapshot digest. If the root is a monorepo with a common parent directory, choose the root that actually separates the services of interest.

[review_packet.py](../review_packet.py) uses Tree-sitter and the dashboard's Java mapping parser. It indexes class, record, enum and interface names, type uses, literal route strings and Spring path mappings. It follows up to three hops in both directions, putting route matches before types and consumers. Route parameters are normalized. A query can return a producer, consumer or another implementation. The request method, overloads, dependency injection and successful dispatch remain for the reviewer to verify. Names with more than four definitions, use sets over 20 and routes shared by over 12 files are deliberately pruned. A missing edge is not proof of isolation.

By default the source section is capped at 10,000 characters. Long files show excerpts centered near the selected line or matched symbol. A path must point into the selected snapshot. Selected files are checked against their digests when rendered. Recreate the in-memory index when the tree changes. Large files over a million bytes, directory symlinks, Java file symlinks and certain test, build and vendor directories are skipped. This is a navigation tool. Its filters cannot sanitize secrets or guarantee that every file belongs in a prompt.

## Measured on the lab host

A single offline timing run indexed 5,012 Java files containing 15,020 concrete methods and constructors in 1.434 seconds. With the index already built, 100 repetitions of the same checkout query averaged 0.945 ms per packet. Peak process memory was 32,984 KiB on Linux. All 12 relevant files fit in 7,729 characters. The 5,000 background files repeat a template. This timing cannot predict general performance on a heterogeneous codebase or an uncached filesystem.

## Research behind the experiment

[RepoGraph](https://arxiv.org/abs/2410.14684) explores repository graphs for coding agents. [Agentless](https://github.com/OpenAutoCoder/Agentless) narrows localization from files to classes or functions and then edits. The lab separates source discovery, behavioral diagnosis and exact source localization so gains in one stage remain visible. [PIT's notes on equivalent mutations](https://pitest.org/quickstart/basic_concepts/#equivalent-mutations) motivate validating each injected change against observable behavior. A syntactic change alone is inadequate as a fault label.

The first dev02 and confirm01 trials used the simpler [class map](../lab/engine.py), which supplied line-numbered source. The new packet builder adds route lookup, expression-level parsing and file limits. Its retrieval timings are separate from detection quality. Test those additions on the same inputs before attributing any performance change to them.

[Route retrieval audit and study design](ROUTES.md) compare type-only and route-based context across late-bound Java controllers.

## Try the experimental reviewer

[scoped_review.py](../scoped_review.py) wraps the Java index, [Pi runner](../lab/engine.py), timer, loop stops and one finding schema for an ordinary method. It is a separate CLI. The TrainTicket dashboard uses its original reviewer. The [enterprise workspace](DASHBOARD.md) runs separate review queues. Preview locally first. This example selects the enclosing method and prints metadata only.

```bash
.venv/bin/python scoped_review.py fixtures/checkout --target orchestrator/CheckoutWorkflow.java:14
```

A live run consumes hosted model allowance. Use it only on code approved for NVIDIA. Supply a dedicated source snapshot, including neighboring modules if appropriate. Remove secrets, generated answers, test oracles and material outside the approved review scope before calling the harness. The filters operate on paths. They cannot detect private content embedded in Java.

```bash
set +x
.venv/bin/python scoped_review.py fixtures/checkout --sample-seed 281 --mode guided \
  --live --until "$(date -u -d '+3 minutes' +%FT%TZ)"
```

- **guided** supplies the source packet, a checklist and the four read-only tools. The tools can read the entire selected Java snapshot.
- **vanilla** uses the same task and report schema without the packet or checklist. The selection and tools are identical.
- **packet** sends one prompt with the packet and checklist, disables tools and mounts an empty source folder. This mode can miss anything outside the packet. A single request is useful if repeated calls are frequently throttled.

The CLI keeps the 180-second hard limit and the other lab controls. It takes the same host lock as the experiment runner. File contents are never executed. One parsed finding can become a **candidate** only when it includes a concrete example, divergent outcomes, priority, impact, and an exact quote at a known path and line. This is a stricter citation rule than the numerical benchmark. A correct quote cannot establish the stated effect. Confirm with a trusted regression test or independent review before acting. An incomplete response, a clean verdict and an uncertain verdict remain distinct.

The generic prompt and real-world schema differ from the assignments with integer oracles. Do not attach the benchmark's success rate to the generic CLI. The [offline tests](../tests/test_scoped_review.py) cover source mounting, inactive deadlines and rejecting bad evidence.

### Transfer check

If the hosted campaign has time remaining, [scoped_smoke.py](../scripts/scoped_smoke.py) exercises the standalone packet mode on three previously studied workflows and their twins. The order is fixed. These six calls use the general-purpose prompt and the lab's dynamic Java packet, with tools disabled and at least 90 seconds between starts. They do not change the benchmark. The exported rows contain no raw model text. Source match checks the quote against a real line. Causal line checks whether the reported path and line coincide with the mutation. Neither checks the accuracy of a narrative reproduction. This is a smoke test, and there is no independent quality claim.
