# Trace Pi Lab

Trace is a LAN dashboard and a separate, reproducible test runner for functional code review with [Pi](https://github.com/earendil-works/pi). The lab measures whether a change finds more real behavior differences under a fixed budget. The dashboard still uses the existing implementation. The experimental reviewer is opt-in.

- [Project north star](NORTH-STAR.md) · [Recover Java contracts and verify examples](docs/WORK-COMPUTER.md#recover-contracts-from-java-tests) · [Nemotron comparison and real-code coverage](results/obligations/README.md)
- [Connected reviews on two Apache exports, executable Java pairs and historical comparisons](results/expand/README.md) · [Offline explorer](results/expand/index.html) · [Run all six queues](docs/WORK-COMPUTER.md#run-all-three-passes)
- [Twelve full Luna passes and 88 historical regression pairs](results/passes/README.md) · [Offline comparison dashboard](results/passes/index.html)
- [Review the whole approved codebase](docs/WORK-COMPUTER.md#review-the-whole-approved-codebase) · [Full-project Luna tests, coverage and reproduced cases](results/whole/README.md)
- [Check Java behavior without inference](docs/WORK-COMPUTER.md#check-java-behavior-before-inference) · [Compiled Java comparisons, historical controls and limitations](results/probes/README.md)
- [Map connected services and share cited observations](docs/WORK-COMPUTER.md#inspect-the-map-and-shared-notes) · [Graph measurements and Nemotron comparisons](results/knowledge/README.md)
- [Work computer quick start](docs/WORK-COMPUTER.md) · [Packaged tests on 113 public projects, Flink, Jackson and historical Java defects](results/real-site/README.md)
- [Audit P3 backlogs and missed defects locally](docs/P3-AUDIT.md) · independent sample review, duplicate causes, severity and engineering time
- [Parallel worker guide](docs/WORKER-POOL.md) · [Model and scaling results](results/swarm/README.md) · [Interactive capacity dashboard](results/swarm/index.html)
- [Model selection and effort comparisons](results/model-study/README.md) · [Offline model dashboard](results/model-study/index.html)
- [Transfer study guide](docs/TRANSFER-STUDY.md) · [Scale, historical retrieval and model results](results/transfer/README.md) · INCONCLUSIVE
- [Enterprise improvement roadmap and Nemotron usage](docs/ENTERPRISE-IMPROVEMENTS.md) · proposed experiments, transfer targets and budget
- [Enterprise kit and installation](docs/ENTERPRISE-OPERATIONS.md) · [Development results](results/enterprise-dev/README.md) · [Enterprise transfer plan and acceptance criteria](docs/ENTERPRISE-TRANSFER.md) · independent installation, model portability and autonomous discovery
- [Trace v2 operator guide](docs/V2-OPERATIONS.md) and [development pilot](results/v2-pilot/README.md) · INCONCLUSIVE, no locked evaluation yet
- [Trace v2 plan](docs/V2-PLAN.md) and [copyable build prompt with acceptance criteria](docs/V2-GOAL.md)
- [Decision, evidence and recommended pilot](docs/DECISION.md)
- [Research notes, practices and failure modes](docs/FIELD-GUIDE.md)
- [Experiment plan and decision rules](docs/PROTOCOL.md)
- [Preview a Java target or run the standalone Pi reviewer](docs/PACKETS.md#try-the-experimental-reviewer)
- [Next experiments](docs/BACKLOG.md)
- [Measurements](results/README.md)
- [Dashboard operation](PI-REVIEW.md) and [prior fixes](TRACE-CODE-REVIEW-2.md)

## Findings from 17 December 2026

Pi with a compact source map and checklist verified 9 of 12 assigned faults in a separate Java comparison. Vanilla Pi verified 2 of 12. The new approach correctly cleared 8 of 12 clean versions against vanilla’s 10, missing the full deployment rule. The one-call reviewer handled small routed contracts better than the stateful checkout in separate samples. No enterprise-wide improvement has been established.

[309 measured assignments](results/README.md#overall-workload) include interrupted trials and diagnostics. [Replay the 75 executable examples](results/README.md#verify-reported-behavior-offline) with a JDK and no API access. See the [decision memo](docs/DECISION.md) for time limits, loop handling and a proposed next pilot.

## Transfer to a second Linux host

Use Python 3.12, JDK 17, Node 22.19 or newer, the Pi CLI, Bubblewrap, ripgrep and fd. This host used Node 22.21.0 and Pi 1.10.0. The launcher uses `/usr/bin/node`, a Pi installation under `~/.local/lib/node_modules/@earendil-works/pi-coding-agent` and `~/.local/bin/fd`. Review those paths in [pi_harness.py](pi_harness.py) before moving machines.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m unittest -v tests.test_lab
```

The tests use synthetic code and a local scripted endpoint. The full suite runs with `.venv/bin/python -m unittest discover -s tests -v`. Install Playwright and Chrome for the browser cases. This host used Playwright 1.66.0. The lab does not need the TrainTicket checkout. The dashboard expects its own separate checkout. Credentials, the downloaded benchmark, private scoring material, runtime databases and raw model answers stay outside Git.

For offline reproduction after installing the Python packages and JDK, use the [replay command](results/README.md#overall-workload). A fresh private clone of [38904d5](https://github.com/steveseguin/trace-pi-lab/tree/38904d5) passed 73 tests and replayed all 75 published behavior differences using this host’s installed dependencies. The working tree stayed clean.

For hosted runs, provision a private `~/.config/nvidia/agent.env` file with one NVIDIA_API_KEY assignment and permissions 600. The Pi provider in `~/.pi/agent/models.json` uses an environment reference. Merge this example into the existing configuration.

```json
{
  "providers": {
    "nvidia": {
      "api": "openai-completions",
      "baseUrl": "https://integrate.api.nvidia.com/v1",
      "apiKey": "${NVIDIA_API_KEY}",
      "models": [{
        "id": "nvidia/nemotron-3.5-lightning-30b-a3b",
        "compat": {"maxTokensField": "max_tokens", "supportsStore": false, "supportsReasoningEffort": false}
      }]
    }
  }
}
```

The commands below send live requests. The first runs one health check. The second sends generated Java to NVIDIA and uses account quota. Set a short absolute deadline for a pilot and a new run name for each change.

```bash
set +x
./pi-review test
.venv/bin/python -m lab.run --live --run my-pilot --stage dev --profiles vanilla guided \
    --turns 14 --until "$(date -u -d '+10 minutes' +%FT%TZ)"
```

The runner takes a local lock. For account throttling, add `--spacing 90` to space trial starts and `--interval-ms 10000` to space individual Pi requests. These settings were tested but cannot guarantee availability. Create `private/lab/STOP` to stop before the next assignment. Remove it intentionally before a new campaign. To interrupt an active systemd run immediately, stop its user service. Use the same settings and run name to resume an interrupted run. Completed attempts, including failures, are preserved. A changed code fingerprint requires a new run name.

[lab/cases.py](lab/cases.py) defines the public contracts, implementations and hidden reference functions. [lab/engine.py](lab/engine.py) contains the exact prompt components, class-reference map, bounded Pi execution and loop checks. [lab/run.py](lab/run.py) owns matched task order, lifecycle and scoring. Private trial artifacts are in `private/lab/<run>/`. No part of this repo is a production training dataset.

- [Follow-up study plans](docs/FOLLOWUPS.md) include an exhaustive Java checkout benchmark and a controlled comparison of skill delivery.
