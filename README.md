# Trace Pi Lab

Trace reviews committed code for functional bugs. Use a local model to review one Git project or follow calls and data across several repositories. The dashboard links each finding to its source lines, shows which chunks still need review and compares models on confirmed bugs, false alarms, tokens, cost and time.

**[Download a kit](https://github.com/steveseguin/trace-pi-lab/releases/latest) · [Install and troubleshoot](docs/INSTALL.md) · [Dashboard](docs/DASHBOARD.md) · [Coding agents](AGENTS.md) · [MIT license](LICENSE)**

**Using Codex, Claude Code or Pi?** Read [what the reviewer sees](docs/AGENT-WORKFLOW.md) before giving an agent access. Trace workers receive selected evidence without inheriting your agent’s tools, plugins, MCP connections or skills. Your coding agent may send terminal output to its own provider.

## Start on a work computer

You need **Git and native Python 3.12 with venv**. On macOS with Homebrew, run `brew install git python@3.12`. On Ubuntu 24.04, use `sudo apt install git python3.12 python3.12-venv`. The demo and direct worker run without Node, [Pi](https://github.com/earendil-works/pi) or a hosted API key.

Keep Trace in its own directory outside the projects you review. Choose **one** installation route.

### From GitHub

Use this route if you can reach GitHub and the Python package registry. Run the commands in Terminal or a Linux shell.

```sh
git clone https://github.com/steveseguin/trace-pi-lab.git
cd trace-pi-lab
./install.sh --manual --check
```

### From an offline kit

Download the archive and matching `.tar.gz.sha256` from [Releases](https://github.com/steveseguin/trace-pi-lab/releases/latest). The named kits contain Python wheels, the optional Pi runtime and guides. GitHub's automatic source archives omit the dependencies. You can also download `Trace-Operator-Guide.html` to read offline.

| Output of `uname -sm` | Choose the archive ending in | Verify in an empty folder containing one pair |
| --- | --- | --- |
| `Darwin arm64` | `macos-arm64.tar.gz` | `shasum -a 256 -c *.tar.gz.sha256` |
| `Darwin x86_64` | `macos-x86_64.tar.gz` | `shasum -a 256 -c *.tar.gz.sha256` |
| `Linux x86_64` | `linux-x86_64.tar.gz` | `sha256sum -c *.tar.gz.sha256` |

Use a native terminal on Apple silicon. After the checksum prints **OK**, extract the archive and check prerequisites.

```sh
umask 077
tar -xzf trace-enterprise-*.tar.gz
cd trace-enterprise-*/
./install.sh --manual --check
```

### Try the demo

From either installation directory, run `./setup.sh --demo` (or `./setup.sh --demo --port 8733` if 8732 is busy). It installs the dependencies and starts a local server. Open the printed address, normally [http://127.0.0.1:8732/](http://127.0.0.1:8732/), and keep the terminal open.

1. Look for the practice banner, two repositories, nine pending assignments and zero model attempts.
2. Choose **Coverage → Audit coverage**. Check all six queues in **Processing**. This verifies the review plan. Open **Source** to inspect a pending chunk.
3. Stop the demo with Ctrl+C. Resume with `./trace demo`. The demo has a separate database under `private/trace-demo/`.

### Review a project

Start with one approved Git checkout that has at least one commit. Replace the example path. Trace reads the commit at HEAD and leaves uncommitted changes out of the snapshot.

```sh
./setup.sh --direct "/path/to/approved-checkout"
```

If 8732 is busy, append `--dashboard-port 8733` to the setup command. Here `--port` alone sets the **model server** port. Use the dashboard address printed in your terminal.

1. Open **Setup & Pi** and choose **Inspect approved files**. Check revisions and paths. Remove anything outside your scope from `private/site.json` and reload the page.
2. Leave **Model ID** blank to work offline. Select **Build index & queues**, then **Coverage → Audit coverage**. Review exclusions and parse failures. **Guide** shows a source-linked application outline even before inference.
3. To launch a model review, follow [local model setup](#run-local-models-on-mac-or-linux). For an approved chat-only workflow, choose **Manual review** to copy one prompt and save the JSON response.

**Resume** with `./trace serve --direct` in the same directory. Use `./trace serve --direct --port 8733` if the dashboard port is busy. Setup preserves an existing inventory. [Follow the update procedure](docs/INSTALL.md#6-resume-update-and-troubleshoot) to review a new commit, switch inventory files or upgrade Trace.

For several repositories, pass their parent directory and repeat `--repo name` for the projects you want. Add `--all-source` for broader coverage including tests, scripts and configuration, or `--contracts` for supported Java test examples. Inspect the expanded scope before indexing.

For a dedicated Linux host, the [optional systemd service](docs/INSTALL.md#optional-linux-dashboard-service) keeps the dashboard on loopback. Connect from a Mac over SSH. Reviews still require an explicit launch.

### Keep work data private

The default inventory and review database live in `private/site.json` and `private/enterprise/trace.sqlite`. The database contains source text. Keep inventories, reports, exports, provider replies and keys out of commits, issues, screenshots and support requests. Use a trusted machine. Local users on the same host can reach the dashboard.

A local proxy can forward requests off-site. Confirm routing before sending code. Store optional [provider credentials](docs/WORKER-POOL.md) outside the repository. The public project does not need your credentials or private workspace.

### Follow a review from code to evidence

- **[Source](http://127.0.0.1:8732/#source)** shows the pinned files and their chunks. Choose a pass, select a chunk and click a claim to jump to the highlighted line. The demo starts with pending chunks.
- **[Coverage](http://127.0.0.1:8732/#inventory)** counts reviewed lines per pass. A split line stays open until every fragment has a clean or flagged answer.
- **[Results](http://127.0.0.1:8732/#results)** lets you record the evidence for confirming, dismissing or reopening an individual claim. Trace preserves the original answer.
- **[Models](http://127.0.0.1:8732/#models)** shows cumulative confirmation and dismissal rates, false positives on labeled controls, estimated cost, speed and context limits. Run `./trace --db private/enterprise/trace.sqlite scores` for JSON. See [how to read these numbers](docs/DASHBOARD.md#5-compare-models-fairly).

### Check reports from another scanner

Open [Findings Lab](http://127.0.0.1:8732/#leads) and try **Example CSV → Import findings** in the demo. Trace maps reports to the pinned code, reuses exact behavioral reviews and compares blind discovery with informed verification. [The findings guide](docs/FINDINGS.md) covers import formats, low-cost A/B tests, the evidence matrix and bounded worker shifts.

For a project, first match the indexed revision. Preview a UTF-8 CSV, TSV, JSON, JSONL, Markdown table or SARIF report. Inspect the mapping and use the returned batch ID to guard the save. These commands make no model requests.

```sh
./trace leads import private/findings.csv --preview
./trace leads import private/findings.csv --expect-batch "PREVIEW_BATCH_ID"
```

For a comparison, match the sample size, seed and **Sample v2** ID across runs. Blind reviews hide the report. Verification shows the allegation. See [the agent guide](AGENTS.md) for input examples, project knowledge, earlier sample versions and handoffs.

### Follow what the application does

Open **[Guide](http://127.0.0.1:8732/#guide)** and search for a function. Trace extracts line-linked steps from pinned source during indexing, with zero model calls. Live general reviews can also draft short descriptions within the review’s output budget. Check the citations and record evidence before approving a note.

Choose **Download Markdown** for a private map. Share it only with an agent and provider approved for the source. It includes source steps, possible connections and approved descriptions. [The guide workflow](docs/DASHBOARD.md#review-the-application-guide) covers refreshing old inventories, filling gaps, checking cost and keeping comparisons independent.

### Share results across machines

Use **Models → Share scores → Download scores** and transfer the reviewed file privately. On the other machine, choose **Import scores**. **Save to checkout** writes a local file under [results/scorecards](results/scorecards/README.md). Only commit model names and measurements approved for publication. **Models → All sources** includes each workspace once. Use `./trace scores --all` to read the combined totals without starting inference. Earlier GLM, Nemotron, Qwen and Luna experiments are listed separately under **Historical studies**.

### Run local models on Mac or Linux

**Local open models need no hosted account.** In **Setup & Pi**, enter the server or SSH tunnel port, choose **List models** and select the exact ID. Set the active context window in tokens. Configure the server to reject oversized prompts. Trace cannot reliably detect silent truncation. Choose **Direct** for non-streaming Chat Completions or **Pi** for streaming. Both require token usage. Direct works with `./install.sh --manual` and needs no Node installation. Use [the B70 and local model guide](docs/WORKER-POOL.md#local-open-models-and-the-b70-lab) to compare models on eight generated cases before sharing any project code.

**Optional Pi on Mac.** Use an Apple silicon or Intel Mac with Node 22.19+ and npm. Trace finds a compatible Node on PATH even if your shell defaults to an older version. Run `./install.sh --check`, then `./install.sh` to install Pi in the checkout and test it against a synthetic local service. Restart `./trace serve` after installation.

To check an approved local server on port 8000, open a second terminal in the same directory. The first command lists served model IDs. The optional second command sends up to eight generated examples, with no project source. Replace the placeholder with the exact served ID.

```sh
./trace local-screen --port 8000
./trace local-screen --port 8000 --model "EXACT_MODEL_ID" --live
```

In **Setup & Pi**, choose **Save settings**, then **Build index & queues** and repeat the audit. In **Processing**, keep one assignment and one worker. Choose **Review launch settings**, check the destination and confirm **Start local review**. This sends source excerpts to the model. Inspect the receipt and reported tokens before adding workers.

[Automatic context management](docs/WORKER-POOL.md#context-limits-and-recovery) preserves the complete source packet. The [operator guide](docs/DASHBOARD.md) covers budgets, pause and results. Mac Pi workers run under your account with model tools disabled and no filesystem sandbox.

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

- [Inkling vs Luna on historical Ninja bugs](results/inkling-history/README.md) · [Offline comparison](results/inkling-history/index.html) · 396 calls. With notes, Luna found 12/14 targets and Inkling found 9/14. Each repeated one target on a fix. They raised other flags on 8 and 7 fixes respectively. The first ten notes used earlier results.
- [NVIDIA Build comparison](results/nvidia-study/README.md) · 15 chat models screened. Inkling 2 Mini found 11 of 12 seeded bugs in a separate full-queue test.
- [Ninja bug benchmark](results/ninja-history/README.md) · [Offline report](results/ninja-history/index.html) · 432 calls. Operator descriptions informed by earlier outcomes raised Luna from 2/10 to 9/10 on the initial sample. Other flags on fixed versions rose from 1 to 5. [Enable operator context](docs/FINDINGS.md#add-file-context).
- [Pi vs direct API and TypeScript evidence](results/harness-study/README.md) · [Interactive report](results/harness-study/index.html) · 666 metered calls. On short hosted requests, Direct used 9.3% less worker time than stock Pi and 15.9% less than Pi with identical request bodies. Local speed and accuracy need separate testing. [Try an opt-in direct sweep](docs/WORKER-POOL.md#direct-openai-sweeps-and-javascript-evidence).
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

For offline reproduction after installing the Python packages and JDK, use the [replay command](results/README.md#overall-workload). A fresh clone of [38904d5](https://github.com/steveseguin/trace-pi-lab/tree/38904d5) passed 73 tests and replayed all 75 published behavior differences using this host’s installed dependencies. The working tree stayed clean.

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

- [Historical study plans](docs/FOLLOWUPS.md) cover the Java checkout benchmark and skill delivery. See the [skill trial results](results/README.md#skills-and-citations) for outcomes and limits.

## License

Trace Pi Lab is available under the [MIT License](LICENSE). Bundled dependencies and third-party assets retain their own licenses. See the [Pi notice](packaging/enterprise/PI-LICENSE), [dashboard notices](dashboard/static/vendor/) and the license files in the packaged runtimes and Python wheels.
