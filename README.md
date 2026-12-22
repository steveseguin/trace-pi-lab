# Trace Pi Lab

Review a collection of Git repositories for functional bugs with a local model or [Pi](https://github.com/earendil-works/pi). Trace indexes pinned source, follows possible connections between projects and schedules separate general, connected and behavioral reviews. The dashboard shows unfinished work, model usage and the evidence behind each candidate.

**[Install in six steps](docs/INSTALL.md) · [Use the dashboard](docs/DASHBOARD.md) · [Download the latest kit](https://github.com/steveseguin/trace-pi-lab/releases/latest) · [Project goals](NORTH-STAR.md)**

**Working with a coding agent?** Share [the agent guide](AGENTS.md) for CLI setup, approved project context, guarded report imports and private handoffs.

## Start on a work computer

**On macOS or Linux**, start with Git and Python 3.12 with venv. On a Mac with Homebrew you can install both with `brew install git python@3.12`. The demo needs no model, credentials, Node, Java or Codex. See the [platform checklist](docs/INSTALL.md) for offline kits and remote access.

```sh
git clone https://github.com/steveseguin/trace-pi-lab.git
cd trace-pi-lab
./setup.sh --demo
```

Open the [local dashboard](http://127.0.0.1:8732/). Expect two repositories and nine planned assignments. Choose **Coverage → Audit coverage**, then open **Manual review** to see a source prompt. Stop the demo with Ctrl+C.

**Ready for a real project?** From a fresh kit or the clone, run `./setup.sh --direct "/path/to/approved-checkout"`. Open [Setup & Pi](http://127.0.0.1:8732/#setup) and leave the model blank while offline. Inspect the scope, build the index and audit coverage. No Pi installation or inference is required. Resume with `./trace serve --direct`.

For a dedicated Linux host, the [optional systemd service](docs/INSTALL.md#optional-linux-dashboard-service) keeps the dashboard on loopback. Connect from the Mac over SSH. Reviews still require an explicit launch.

### Follow a review from code to evidence

- **[Source](http://127.0.0.1:8732/#source)** shows the pinned files and their chunks. Choose a pass, select a chunk and click a claim to jump to the highlighted line. The demo starts with pending chunks.
- **[Coverage](http://127.0.0.1:8732/#inventory)** counts reviewed lines per pass. A split line stays open until every fragment has a clean or flagged answer.
- **[Results](http://127.0.0.1:8732/#results)** lets you record the evidence for confirming, dismissing or reopening an individual claim. Trace preserves the original answer.
- **[Models](http://127.0.0.1:8732/#models)** shows cumulative confirmation and dismissal rates, false positives on labeled controls, estimated cost, speed and context limits. Run `./trace --db private/enterprise/trace.sqlite scores` for JSON. See [how to read these numbers](docs/DASHBOARD.md#5-compare-models-fairly).

### Check reports from another scanner

Open [Findings Lab](http://127.0.0.1:8732/#leads) and try **Example CSV → Import findings** in the demo. Trace maps reports to the pinned code, reuses exact behavioral reviews and compares blind discovery with informed verification. [The findings guide](docs/FINDINGS.md) covers import formats, low-cost A/B tests, the evidence matrix and bounded worker shifts.

### Follow what the application does

Open **[Guide](http://127.0.0.1:8732/#guide)** and search for a function. Trace extracts line-linked steps from pinned source during indexing, with zero model calls. Live general reviews can also draft short descriptions within the review’s output budget. Check the citations and record evidence before approving a note.

Choose **Download Markdown** for a private map another agent can read. It includes source steps, possible connections and approved descriptions. [The guide workflow](docs/DASHBOARD.md#review-the-application-guide) covers refreshing old inventories, filling gaps, checking cost and keeping comparisons independent.

### Share results across machines

Open **Models → Share scores** to preview a compact file of model measurements. Choose **Save to checkout** and commit the reviewed file under [results/scorecards](results/scorecards/README.md). After a pull, **Models → All sources** includes each workspace once. Use `./trace scores --all` to read the combined totals without starting inference. Earlier GLM, Nemotron, Qwen and Luna experiments are listed separately under **Historical studies**.

### Review a project

Replace the example path with a Git checkout. To include several projects, pass their parent directory and add `--repo name` for each one. Trace reads the committed snapshot at HEAD. Uncommitted edits stay out of the review.

```sh
./setup.sh --direct "$HOME/Code/my-project" --all-source --contracts
```

1. In **Setup & Pi**, inspect the draft file list and revisions. The broad `--all-source` option includes supported tests, scripts and configuration files. Remove anything outside your approved scope from `private/site.json`.
2. Choose **Build index & queues**, then **Coverage → Audit coverage**. Both steps run locally without inference. Use **Manual review** to copy one prompt to an approved chat and save its JSON reply.
3. Reopen the workspace with `./trace serve --direct` or the practice example with `./trace demo`. Each has a separate database. For a new commit, [prepare a new inventory](docs/INSTALL.md#6-resume-update-and-troubleshoot).

### Run local models on Mac or Linux

**Local open models need no hosted account.** In **Setup & Pi**, enter the server or SSH tunnel port, choose **List models** and select the exact ID. Set the active context window in tokens. Choose **Direct** for non-streaming Chat Completions or **Pi** for streaming. Both require token usage. Direct works with `./install.sh --manual` and needs no Node installation. Use [the B70 and local model guide](docs/WORKER-POOL.md#local-open-models-and-the-b70-lab) to compare models on eight generated cases before sharing any project code.

**Optional Pi on Mac.** Use an Apple silicon or Intel Mac with Node 22.19+ and npm. Trace finds a compatible Node on PATH even if your shell defaults to an older version. Run `./install.sh --check`, then `./install.sh` to install Pi in the checkout and test it against a synthetic local service. Restart `./trace serve` after installation.

Try one assignment in **Processing** before adding workers. [Automatic context management](docs/WORKER-POOL.md#context-limits-and-recovery) preserves the complete source packet. The [operator guide](docs/DASHBOARD.md) covers budgets, pause and results. Mac Pi workers run under your account with model tools disabled and no filesystem sandbox.

For occasional second opinions from a larger model on a local server, see [Local spot checks](docs/WORKER-POOL.md#local-spot-checks). Run `./trace spot-check` to inspect the allowance offline. One slot opens per 100 distinct regions reviewed, with a maximum of two spot checks per database per UTC day. Each request carries one claim and up to 15 lines of code.

Use `./trace nvidia-models` to list NVIDIA Build deployments. The [NVIDIA setup guide](docs/WORKER-POOL.md#nvidia-build-on-macos-and-linux) covers Pi and the optional direct worker on macOS and Linux, plus a generated benchmark that sends no project files.

For source approved for external review, the [OpenAI CLI guide](docs/WORKER-POOL.md#optional-openai-reviews-from-the-cli) shows how to run one bounded assignment on macOS or Linux. The dashboard stays local.

![Trace dashboard showing historical Apache results](docs/trace-dashboard.png)

The example shows a measured Apache study. A new installation starts empty. A candidate needs independent reproduction. The percentage measures answered assignments across six queues. It cannot tell you how many bugs remain. **Independent enterprise qualification is still inconclusive.**

## Find the right tool

| Task | Starting point |
| --- | --- |
| Configure Pi, watch workers, pause or continue | [Local dashboard](docs/DASHBOARD.md) |
| Inspect one change or a sample | [Targeted review](http://127.0.0.1:8732/advanced) uses separate run history |
| Understand file selection, review passes and offline exports | [Work computer reference](docs/WORK-COMPUTER.md) |
| Size a worker pool and compare model settings | [Worker guide](docs/WORKER-POOL.md) and [controlled comparisons](results/model-study/README.md) |
| Explore the original TrainTicket function map | [Legacy LAN site](PI-REVIEW.md) on port 8080 |
| Evaluate a large backlog of candidates | [Audit guide](docs/P3-AUDIT.md) |

## Repository map

| Directory | Contents |
| --- | --- |
| `lab/enterprise/` | Local server, web interface, inventory, analysis, six review queues, reporting and CLI |
| `packaging/enterprise/` | Shared installers and launcher exposed at the project root |
| `dashboard/` | Legacy TrainTicket dashboard, single queue and optional read-only public example |
| `lab/`, `lab/v2/`, `scripts/` | Experiment harnesses, replay tools and build scripts |
| `results/`, `studies/` | Published development evidence and study definitions |
| `examples/`, `fixtures/`, `tests/` | Demonstrations, reference inputs and automated checks |
| `private/` | Local configuration, source databases and reports. Keep this directory on the approved computer and outside Git. |

## Evidence and research

- [Inkling vs Luna on historical Ninja bugs](results/inkling-history/README.md) · [Offline comparison](results/inkling-history/index.html) · 396 calls. With operator notes on normal chunks, Luna found 12 of 14 targets and Inkling found 9. On existing claims, direct Inkling supported 13 of 14 true reports.
- [NVIDIA Build comparison](results/nvidia-study/README.md) · 15 chat models screened. Inkling 2 Mini found 11 of 12 seeded bugs in a separate full-queue test.
- [Ninja bug benchmark](results/ninja-history/README.md) · [Offline report](results/ninja-history/index.html) · 432 calls. With short operator descriptions, Luna found 9 of 10 historical bugs, up from 2. The four later cases are reported separately. [Enable operator context](docs/FINDINGS.md#add-file-context).
- [Pi vs direct API and TypeScript evidence](results/harness-study/README.md) · [Interactive report](results/harness-study/index.html) · 666 metered calls. The direct worker saved 15.9% of summed worker time with identical requests. [Try an opt-in direct sweep](docs/WORKER-POOL.md#direct-openai-sweeps-and-javascript-evidence).
- [Bounded campaigns and second reviews](docs/WORKER-POOL.md#bounded-campaigns-and-second-reviews) · [98-call pilot](results/harness-study/README.md#follow-up-campaign-pilot). Compare workers and give flagged assignments a second look under one shared budget.
- [Guide A/B comparison across four affordable models](results/guide-study/README.md) · [Interactive report](results/guide-study/index.html) · 336 matched review calls on application code and generated controls.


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
- [Legacy TrainTicket dashboard operation](PI-REVIEW.md) and [prior fixes](TRACE-CODE-REVIEW-2.md)

## Findings from 17 December 2026

Pi with a compact source map and checklist verified 9 of 12 assigned faults in a separate Java comparison. Vanilla Pi verified 2 of 12. The new approach correctly cleared 8 of 12 clean versions against vanilla’s 10, missing the full deployment rule. The one-call reviewer handled small routed contracts better than the stateful checkout in separate samples. No enterprise-wide improvement has been established.

[309 measured assignments](results/README.md#overall-workload) include interrupted trials and diagnostics. [Replay the 75 executable examples](results/README.md#verify-reported-behavior-offline) with a JDK and no API access. See the [decision memo](docs/DECISION.md) for time limits, loop handling and a proposed next pilot.

## Development lab setup

### Test the dashboard and worker on macOS

From a checkout with `./install.sh` completed, run the following for the browser and loopback tests. No real model endpoint is needed.

```sh
.venv/bin/python -m pip install playwright
.venv/bin/python -m playwright install --only-shell chromium
TRACE_TEST_BROWSER=chromium .venv/bin/python -m unittest discover -s tests -v
```

The suite can also use Chrome in `/Applications`, `~/Applications` or on PATH. Set `TRACE_TEST_CHROME` to an explicit executable path if needed. The Mac suite skips Linux Bubblewrap tests. Java execution tests require a JDK and skip when none is installed. The [Mac qualification workflow](.github/workflows/mac-qualification.yml) also builds and reinstalls a native offline kit on Apple silicon and Intel.

### Reproduce the Linux research runs

These instructions are for reproducing the original research. For operator installation use [the work computer guide](docs/INSTALL.md).

Use Python 3.12, JDK 17, Node 22.19 or newer, the Pi CLI, Bubblewrap, ripgrep and fd. This host used Node 22.21.0 and Pi 1.10.0. The launcher uses `/usr/bin/node`, a Pi installation under `~/.local/lib/node_modules/@earendil-works/pi-coding-agent` and `~/.local/bin/fd`. Review those paths in [pi_harness.py](pi_harness.py) before moving machines.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m unittest -v tests.test_lab
```

The tests use synthetic code and a local scripted endpoint. The full suite runs with `.venv/bin/python -m unittest discover -s tests -v`. Install Playwright and Chrome for the browser cases. This host used Playwright 1.66.0. The lab does not need the TrainTicket checkout. Only the legacy TrainTicket dashboard expects its own separate checkout. Credentials, the downloaded benchmark, private scoring material, runtime databases and raw model answers stay outside Git.

For offline reproduction after installing the Python packages and JDK, use the [replay command](results/README.md#overall-workload). A fresh private clone of [38904d5](https://github.com/steveseguin/trace-pi-lab/tree/38904d5) passed 73 tests and replayed all 75 published behavior differences using this host’s installed dependencies. The working tree stayed clean.

### Optional hosted research runs

For approved research data only, provision a private `~/.config/nvidia/agent.env` file with one NVIDIA_API_KEY assignment and permissions 600. The Pi provider in `~/.pi/agent/models.json` uses an environment reference. Merge this example into the existing configuration.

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
