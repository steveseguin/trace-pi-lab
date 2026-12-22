# TrainTicket review with Pi

## Original TrainTicket dashboard

For enterprise installations, [start here](docs/INSTALL.md). The operator dashboard on port 8732 has its own inventory, settings and six queues. This older site uses a separate TrainTicket checkout and one sequential queue.

On a configured host, **Enterprise** opens a read-only snapshot at [/enterprise/](http://127.0.0.1:8080/enterprise/). It contains public Apache source and historical review records. A host administrator can enable this optional example by setting `TRACE_PUBLIC_STUDY` to the absolute path of a separate SQLite copy of the public study before launching this service. Everyone on that LAN can read the study including its source excerpts. Never point it at a private workspace. The LAN example has no settings or model controls.

Open [Trace on this computer](http://127.0.0.1:8080/). For another machine on a trusted LAN, replace `REVIEW_HOST` in `http://REVIEW_HOST:8080/` with the server name. The server listens on `0.0.0.0:8080` and accepts loopback and private network clients. Everyone who can reach it can browse the indexed source, read reports, and control the same queue. Keep it on a trusted LAN. Starting a review sends selected code to NVIDIA and uses the host account's quota.

If a key has been exposed, revoke it at [NVIDIA](https://build.nvidia.com/settings/api-keys). On the host, use your editor to save a key in the single `NVIDIA_API_KEY` entry in `~/.config/nvidia/agent.env` with mode 600. Keep it out of Pi's configuration, the command line and chat. The launcher reads the file directly. Select the model in the top right, then **Test connection** to send a short prompt without any source. A green indicator only means the key file is configured.

1. **Explorer** opens with no selection. Pick a block or use **Random target** to inspect a function. Each cluster is an application or service. The map can show function length, functional area, or review status. Press `/` to find a function by name or path. Use the arrow keys on the map to move and Enter to read the full file.
2. **Queue only** saves a target for later. **Start review** runs the queue, including previously queued work. If the queue is running, **Add to queue** joins that run. If someone starts the queue while your dialog is open, **Queue only** adds nothing. Reopen the dialog to join. Select the current function or request 1, 5, 10 or 25 random targets. Each draw picks a random eligible cluster and then a random eligible function in it. Active and queued functions are excluded, as are completed targets for the selected model. You can explicitly recheck a completed function.
3. **Reviews** shows progress and lets you pause after the current target or cancel individual jobs. Cancellation stops Pi before Trace confirms it. Requests that already reached the provider cannot be recalled. The map highlights files opened during a run. Only the target counts toward coverage. Coverage counts unique completed targets across models. Open **Details** to read the trace, see tool activity and download a JSON report.
4. **Findings** groups issues by priority. In **Review status** a block stays red if any completed review of the current version found a problem. Select the function and click its status to compare reports from different models. Expand a finding to inspect the trigger, behavior and regression test. Select a citation to open its source line.

| Priority | When it applies |
| --- | --- |
| P1 | Likely disruption to a core journey, many systems or GMV |
| P2 | Clear failure during normal use with more limited impact |
| P3 | Plausible edge case that has a concrete impact |
| P4 | Low-impact cleanup or a highly unlikely failure |

Pi traces upstream and downstream state, follows cross-service calls and searches the production tree for comparable implementations. The map's links come from static matching of names, receiver types, routes and shared identifiers. They can miss dynamic calls and suggest incorrect matches. The runner requires successful reads covering every line of the target and at least one unfiltered search from the project root. The separate assessment step receives the full function or must read it again for very large targets. It can return no findings. Trace checks that reported source locations exist. Human review is still needed to confirm the behavior and business impact.

## Host operation

The installed user service starts at login. Review execution is manual after every restart. The SQLite queue in `private/reviews.sqlite3` keeps the history for each indexed snapshot. An interrupted or failed review never counts as completed. A failure pauses the queue. Once the problem is resolved, choose **Start queue** to continue with waiting jobs. Requeue the failed target separately to retry it. Before each dashboard review, Trace copies the allowed source and configuration files into a temporary directory and compares them with the index. A mismatch pauses the queue before Pi starts. Both stages read the same copy, which Trace removes after the run. Restart the service to reindex after changing the checkout. When a tab detects a changed index, it reloads the map and clears its selection.

New downloads include the original Git revision, the code index digest and a separate digest covering all review inputs. Reports from before this change leave missing values as `null`. If the indexed code is unchanged but the configuration differs, older reports remain available in **Reviews**. They do not count toward current coverage. Waiting jobs with different or unknown inputs are marked interrupted.

```bash
systemctl --user status trainticket-trace.service
systemctl --user restart trainticket-trace.service
systemctl --user stop trainticket-trace.service
```

The service definition is in [trace.service](trace.service). The host uses Python 3.12, a virtual environment with [the runtime dependencies](requirements.txt), Pi, Node.js, Bubblewrap, ripgrep and fd. To run offline checks from this workspace, use the following commands. They exercise the installed Pi CLI with scripted HTTP responses and use temporary queues. No NVIDIA quota is consumed.

```bash
./pi-review check
.venv/bin/python -m unittest discover -s tests -v
```

## Command-line review

To enter a replacement from another computer on this LAN, run the command below. The terminal hides your input. Press Enter to save the key in the host's private file and run a short connection test without sending source code. Ctrl+C cancels before saving.

```sh
ssh -t USER@REVIEW_HOST 'cd /path/to/trace-pi-lab && ./pi-review setup'
```

Run these commands from the debugger workspace. The launcher and dashboard default to NVIDIA-hosted Nemotron 3.5 Lightning (`nvidia/nemotron-3.5-lightning-30b-a3b`). A saved browser choice takes precedence while it is available. If both the saved choice and default are unavailable, Trace selects the first configured model. With no models it disables review submission. GLM remains available in the model menu and through `--model z-ai/glm-5.3-flash`. No model runs on this machine.

- `./pi-review check` verifies Pi's model registration and the read-only mounts with the network disabled.
- `./pi-review test` and **Test connection** use the saved key for a single short request through Pi. The test asks for `READY`, disables retries, never mounts the checkout and stops after 45 seconds. It uses a 1,024-token limit and low reasoning effort for GLM-5.3-Flash. These limits apply only to the connection test.
- `./pi-review review` starts a fresh read-only review and writes the result under `reports/`. The model can make multiple API requests per review.

The command-line launcher mounts production source directly from `train-ticket-with-test-suites/`, including the dashboard and service configuration. Local changes in these directories are visible to the model. Keep private files outside them. The wiki, tests, Git metadata, previous reports and the rest of the workspace are omitted. The launcher exposes only Pi's read, grep, find and ls tools. Standalone interactive Pi does not inherit these limits.

To compare another hosted NVIDIA model, add its model ID to the NVIDIA models in `~/.pi/agent/models.json`, then pass `--model vendor/model` to each launcher command. Keep the checkout unchanged across runs.

After the blind review, use the [private scoring guide](private/train-ticket-evaluation.md) to compare the report with 23 source-checked cases across 14 fault types. The guide links to the relevant methods and held-out test cases. Review unmatched findings separately.
