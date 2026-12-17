# Enterprise transfer development evidence

**Lab decision — INCONCLUSIVE. Site acceptance — unassessed.** No sealed cases or independent grades were available. All measurements here are development work. No target organization data was accessed.

## Environment and installation

Ubuntu 24.04.3 x86-64, Python 3.12.3, 12 available CPUs, about 31 GiB memory, local NVMe. This is below the specified qualification host. The source for the final operator kit is e03075155527. The initial measurements were taken while developing the index before that commit. The uncommitted first-pass reviewer was subsequently revised. Preserve the prompt hashes and original attempts when comparing them.

The offline archive trace-enterprise-e03075155527-linux-x86_64.tar.gz has SHA-256 `f9ad73676959ef814270dc9dcafaa17df7853cc858ee132be41da3e17c598ff1`. The archive checksum and file manifest passed. In a clean directory with an empty home, the bundled Pi process reached the local test endpoint, a dry run replayed all three starts, and Chrome exercised the packaged console. The endpoint's synthetic 130 tokens measure transport only. The developer performed these checks on one host. They earn zero independent installation credits.

## Autonomous pilot

Hypothesis — following a common route or event from a randomly selected method can surface a mismatched response across a Java producer, Java relay and JavaScript consumer. A translating relay is a clean control. Use only deployment information and the approved inventory, seed 40721, one start, 180 seconds and 64,000 tokens per assignment. No PR target or diff was supplied. Every start selected the relay. Setup consumed zero model tokens. Pi 1.10.0 used NVIDIA Nemotron 3.5 Lightning 30B A3B. Full ID, pinned revisions, excerpts, usage, latency, evidence and local witness outputs are in the individual JSON files.

| Attempt | Expected | Recorded | Reported tokens |
| --- | --- | --- | ---: |
| [Original HTTP fault](pilot.json) | Bug | Bug | 2,517 |
| [Original translating relay](repair.json) | Clean | Bug | 2,497 |
| [Revised HTTP fault](http-fault.json) | Bug | Bug | 2,616 |
| [Revised translating relay](http-adapter.json) | Clean | Clean | 2,562 |
| [Revised event fault](event-fault.json) | Bug | Bug | 2,573 |
| [Revised translating subscriber path](event-adapter.json) | Clean | Uncertain | 2,644 |

All six calls were metered, totaling **15,409 tokens**. The original control failed because the model invented an intermediate message missing a key that the producer always sets. The revised prompt asks for a concrete reachable input and evidence on both sides. Multi-service contract hypotheses citing only one participating repository are withheld. The repaired event example still elicited the same unsupported claim. It remains an abstention and a regression case. This conservative filter may withhold real local defects in a method sharing a service contract. It needs validation outside this family.

These are correlated variations of one cause in a familiar fixture, with a developer-authored witness. They provide no independent recall, precision or yield estimate. The new policy is limited to the enterprise development path. A paired multi-family test is still required before promoting it into the locked reviewer.

## Engineering measurements

Each synthetic tier uses a repeated Java template, unique literal routes, offline exports, 1,000 warm queries and four readers. The timer includes reading snapshots, parsing, inserting terms and preparing the publication transaction. It excludes generating the fixture, installing the kit, the final commit flush and model latency. These are elapsed refresh measurements. They cannot satisfy a production cold-install gate.

| Repositories | Generated lines | Index seconds | Warm p95 | Warm p99 |
| ---: | ---: | ---: | ---: | ---: |
| [5](scale-5.json) | 50,000 | 0.61 | 28 ms | 30 ms |
| [25](scale-25.json) | 500,000 | 5.98 | 30 ms | 33 ms |
| [100](scale-100.json) | 2,000,000 | 24.14 | 34 ms | 38 ms |
| [250](scale-250.json) | 5,000,000 | 60.75 | 46 ms | 50 ms |
| [500](scale-500.json) | 20,000,000 | 244.12 | 102 ms | 114 ms |

Each query retrieved its designated literal peer. The workload deliberately simplifies topology, duplicates some query locations at small scale and includes blank lines. It provides zero independently labeled production workflows. The 100-repository tier also ran 100 one-file updates with 306 ms p95 and 312 ms worst elapsed time. Each update parsed one changed file. The 250-repository run survived a controller restart and completed in the original worker.

[Refresh regression](refresh.json) changed consumer, provider, deployment, schema, environment, profile, operator assertion and retirement status in a rotating sequence. All 1,751 packets agreed with empty rebuilds. The live generation rejected 1,000 stale dry-run exports. No credited model finding was involved.

[Java source smoke test](train.json) used one familiar pinned TrainTicket repository locally. All 544 approved Java files parsed. No deployment evidence was supplied. Both policies returned explicit uncertainty about deployment in all 100 samples each. Repeated samples from this one repository do not count toward the independent unknown-deployment gate.

## Reproduce locally

Use a fresh private workspace and the pinned requirements. Tests include synthetic evaluator ledgers. Their simulated positive results cannot establish model performance.

```sh
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m lab.enterprise.selfcheck
.venv/bin/python -m scripts.enterprise_refresh
.venv/bin/python -m scripts.enterprise_scale --repos 100 --updates 100
.venv/bin/python -m scripts.enterprise_source
.venv/bin/python -m lab.v2 build
.venv/bin/python -m scripts.enterprise_pilot
```

The source smoke test requires the existing pinned checkout. The pilot defaults to packet previews. Its optional hosted mode transmits only approved lab fixtures and incurs provider usage. The experimental run order was HTTP fault, HTTP adapter, event fault, event adapter. The original pilot and repair are preserved as observations from before the prompt change.

## Unresolved qualification work

- Independent curators and witnesses must supply untouched lineages, verified pre-fix deployments and negative controls. No independent holdout was opened here.
- The full structural resolver, conflict analysis, lineage audit, transformation corpus, 300 development pairs, broad component coverage and independent scale workflows remain incomplete.
- Schedule generation and offline scoring are implemented. End-to-end execution across all five autonomous arms, full calibration of the four model families, independent grading, the 2,800 diagnostic assignments and the autonomous study remain outstanding.
- No statistical generalization claim, initialization payoff, operator qualification or private rollout recommendation follows from these measurements. See the [acceptance plan](../../docs/ENTERPRISE-TRANSFER.md).
