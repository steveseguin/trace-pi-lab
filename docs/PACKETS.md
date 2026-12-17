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
