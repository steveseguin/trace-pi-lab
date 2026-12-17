# Trace Pi Lab

Trace is a LAN dashboard and a separate, reproducible test runner for functional code review with [Pi](https://github.com/earendil-works/pi). The lab measures whether a change finds more real behavior differences under a fixed budget. The dashboard still uses the existing implementation. The experimental reviewer is opt-in.

- [Decision, evidence and recommended pilot](docs/DECISION.md)
- [Research notes, practices and failure modes](docs/FIELD-GUIDE.md)
- [Experiment plan and decision rules](docs/PROTOCOL.md)
- [Preview a Java target or run the standalone Pi reviewer](docs/PACKETS.md#try-the-experimental-reviewer)
- [Next experiments](docs/BACKLOG.md)
- [Measurements](results/README.md)
- [Dashboard operation](PI-REVIEW.md) and [prior fixes](TRACE-CODE-REVIEW-2.md)

## Transfer to a second Linux host

Use Python 3.12, a JDK with Java 17 compatibility, Node, the Pi CLI, Bubblewrap, ripgrep and fd. The launcher uses `/usr/bin/node`, a Pi installation under `~/.local/lib/node_modules/@earendil-works/pi-coding-agent` and `~/.local/bin/fd`. The first trial used Pi 1.10.0. Review those paths in [pi_harness.py](pi_harness.py) before moving machines.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m unittest -v tests.test_lab
```

The tests use synthetic code and a local scripted endpoint. The full suite runs with `.venv/bin/python -m unittest discover -s tests -v`. Install Playwright and Chrome for the browser cases. The lab does not need the TrainTicket checkout. The dashboard expects its own separate checkout. Credentials, the downloaded benchmark, private scoring material, runtime databases and raw model answers stay outside Git.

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

The runner takes a local lock. Create `private/lab/STOP` to stop before the next assignment. Remove it intentionally before a new campaign. To interrupt an active systemd run immediately, stop its user service. Use the same settings and run name to resume an interrupted run. Completed attempts, including failures, are preserved. A changed code fingerprint requires a new run name.

[lab/cases.py](lab/cases.py) defines the public contracts, implementations and hidden reference functions. [lab/engine.py](lab/engine.py) contains the exact prompt components, class-reference map, bounded Pi execution and loop checks. [lab/run.py](lab/run.py) owns matched task order, lifecycle and scoring. Private trial artifacts are in `private/lab/<run>/`. No part of this repo is a production training dataset.

- [Follow-up study plans](docs/FOLLOWUPS.md) include an exhaustive Java checkout benchmark and a controlled comparison of skill delivery.

The [first independent comparison](results/confirm01/) verified 9 of 12 assigned faults with a compact source map and checklist, compared with 2 of 12 with vanilla Pi. The new approach cleared fewer correct versions, so it failed the full promotion rule. See the [interpretation](results/README.md) before drawing conclusions about production use.
