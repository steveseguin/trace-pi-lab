# Install Trace on a work computer

**You can set up and operate Trace without Codex.** An ordinary user can inventory approved Git checkouts, build the index and explore the dashboard without a model. Only live reviews require a model service. The kit contains no model weights, enterprise source or hosted credentials.

## 1. Choose where and how to install

Use a private directory on **Linux x86-64**. Keep the Trace installation separate from the directory of checkouts you want to review. The dashboard opens only on this computer at [127.0.0.1:8732](http://127.0.0.1:8732/). The older TrainTicket site on port 8080 has a different queue.

| Mode | You need | What gets tested |
|---|---|---|
| Inventory, dashboard or manual chat | Git, Python 3.12 with venv, coreutils | Trace generates a prompt from two bundled example files |
| Automatic reviews | The above, Node 22.19+ at `/usr/bin/node`, Bubblewrap with user namespaces, an approved local model endpoint | A real Pi process sends a synthetic prompt to a temporary loopback fixture |
| Offline archive | Also tar and gzip | The installer verifies the internal checksum list and uses bundled Python wheels, Pi and fd |
| Git clone | Access to approved package registries for pip and, for automatic reviews, npm plus fd or fdfind on PATH | The installer uses pinned Python requirements and Pi 1.10.0 |

On Ubuntu, the relevant packages include `python3.12-venv`, `git`, `bubblewrap` and `fd-find`. Confirm the Node version with `/usr/bin/node --version`. No application build, JDK, GPU or IDE extension is required for indexing. A separate model server can have its own hardware requirements.

**Offline transfer.** Place one approved archive and its checksum in an empty directory. Verify the digest against the transfer record. Stop if any check fails.

```sh
umask 077
sha256sum -c trace-enterprise-*.tar.gz.sha256
tar -xzf trace-enterprise-*.tar.gz
cd trace-enterprise-*-linux-x86_64
```

**From the private repository.** Use your normal approved Git authentication. Install from the clone root.

```sh
umask 077
git clone https://github.com/steveseguin/trace-pi-lab.git
cd trace-pi-lab
```

The clone creates a project-local `.venv`. For automatic mode, Trace reuses Pi 1.10.0 under `~/.local/lib/node_modules/@earendil-works/pi-coding-agent` with `~/.local/bin/fd` if both are installed. Otherwise setup installs Pi and copies fd under `runtime/` inside the clone. It leaves global Pi settings alone. Use the offline kit on a machine without package registry access.

## 2. Check prerequisites and pick a starting point

Run `./install.sh --check` for automatic mode or `./install.sh --manual --check` to skip Pi. This only checks prerequisites. The installer tests the runtime during installation.

**Optional two-file demo.** To learn the interface before selecting any real source, run the following once. Use the demo database only for the example. The commands copy the example into a private directory so **Save settings** leaves the distributed files untouched.

```sh
./install.sh --manual
mkdir -p private
[ -d private/demo ] || cp -R examples/enterprise private/demo
./trace --db private/demo.sqlite init --config private/demo/inventory.json
./trace --db private/demo.sqlite campaign
./trace --db private/demo.sqlite serve --config private/demo/inventory.json
```

Open [the dashboard](http://127.0.0.1:8732/). Expect the dispatch and stock repositories, planned work and zero inference. The bundled example describes a grams versus kilograms mismatch. Planning alone will produce no model findings. Stop the demo with Ctrl+C in the terminal.

## 3. Install and draft the inventory

Pass the **parent** of the approved Git repositories. For example, if the checkouts are `/work/apps/orders` and `/work/apps/payments`, pass `/work/apps`. Run one of the following from the installation directory.

**No model yet or chat only**

```sh
./setup.sh --manual /work/apps --all-source --contracts
```

**Local model** — replace MODEL_ID and 8000 with the identifier and port served by your approved endpoint.

```sh
./setup.sh /work/apps --all-source --contracts --model MODEL_ID --port 8000
```

Add `--repo orders --repo payments` to select those two checkouts only. These commands install dependencies, test the runtime and draft `private/site.json`. They never send your source to a model. A successful Pi loopback test checks the harness and synthetic usage accounting. It cannot confirm an actual endpoint, its routing or model quality.

**Inspect the inventory before proceeding.** Verify repository names, revision pins, file lists and skipped repositories. Remove unapproved files and data, especially sensitive configurations. Trace uses files committed at HEAD. Changes in your working tree, submodules, symlinks, unsupported names, Markdown and files over 1 MB can be absent. The broader `--all-source` mode includes supported tests, scripts, generated code, dependencies and configuration. The default narrower selection excludes most tests.

Review deployment assumptions. Active means included in this source snapshot. It does not prove that two services run together. Record known revisions, deployment context and active bindings, or leave unknown bindings as `null`. See the [inventory format](ENTERPRISE-OPERATIONS.md#prepare-an-approved-inventory).

## 4. Prepare the data and open the dashboard

**Use the dashboard.** After approving the inventory run `./trace serve --config private/site.json`. Open [Trace](http://127.0.0.1:8732/), select **Setup & Pi** and choose **Build index & queues**. Watch **Processing** until the build finishes. Open **Coverage**, then choose **Audit coverage**. See [dashboard controls](DASHBOARD.md) for the live workflow.

**Or use the terminal.** The following alternative prepares all six queues and checks each partition without inference.

```sh
./trace init --config private/site.json
./trace campaign
for pass in general connected behavior; do
    ./trace sweep audit --pass "$pass"
    ./trace sweep audit --pass "$pass" --links
done
./trace serve --config private/site.json
```

| Step | What to check |
|---|---|
| Index | Check file counts, parse failures and exclusions. Source text and analysis persist in `private/enterprise/trace.sqlite`. |
| Campaign plan | Trace schedules general, connected and behavioral passes over both source regions and proposed links. Pending work has not been reviewed. |
| Source audit | Check the partition of approved files into review regions. A region can have a review obligation even when the parser failed. |
| Link audit | Review proposed cross-repository connections. Static links can be missed or incorrect. |
| Dashboard | Open [http://127.0.0.1:8732/](http://127.0.0.1:8732/) and keep the server terminal open. Use a second terminal in the same directory for CLI commands. |

Use `./trace serve --config private/site.json --port 8733` if 8732 is occupied and open that port instead. Keep the dashboard on loopback. Use a trusted computer since other users on the same host can reach a loopback service.

Optional local checks include `./trace sweep exclusions`, `./trace map --limit 20` and `./trace contracts --audit`. The last one replays supported Java examples without executing application code. The `--contracts` inventory setting adds relevant examples to assisted reviews. Unsupported examples and conflicting expectations need human attention. A matching example covers only that input.

## 5. Run one review and check the outcome

**Automatic mode.** Verify that the endpoint at `http://127.0.0.1:8000/v1/chat/completions` (or your configured port) accepts OpenAI-compatible streaming requests, reports token usage and keeps data in the approved environment. Trace supplies a dummy credential. A local proxy can still forward data elsewhere, so confirm its routing before sending any source. If upgrading from manual mode, run `./install.sh` to install and test Pi. In **Setup & Pi**, enter the exact **Model ID** and **Loopback port**. Choose **Save settings** and **Build index & queues** after changing configuration.

On **Processing**, keep the one-assignment defaults, choose **Review launch settings** and confirm with **Start local review**. Alternatively, run the command below from the second terminal. Choose only one coordinator per database. **This sends indexed excerpts to the configured model.**

```sh
./trace campaign --live --workers 1 --count 1 --seconds 180 --tokens 64000
```

Inspect the queue, assigned target, verdict, elapsed time and metering. A failed, incomplete or uncertain result still needs work. A finding needs independent reproduction before escalation. Inspect missing usage before retrying. Budgets govern admissions, with 64,000 tokens reserved per start. Enforce hard spending limits at your endpoint. Increase parallelism only after confirming model capacity and local memory headroom.

**Chat only.** Run `./trace onsite --mapped --count 1`. Use a fresh approved chat to review `private/pilot/00001.txt`, then save its JSON response in `private/pilot/00001.json` and run `./trace batch`. Read `private/pilot/manual-report.json`. Manual responses are a separate pilot and do not advance the six campaign queues. If you have no model access, stop at the preview.

## 6. Resume, update and troubleshoot

- **Next session.** From the same directory run `./trace serve --config private/site.json`. The dashboard reopens existing data. Repeat the campaign command to admit more pending work. Never copy site data or reports to the development repository.
- **New code.** Stop active work. Use `./trace prepare /work/apps --all-source --contracts --config private/site-next.json` with the same repository and model options as before. Restore any approved exclusions, deployment facts and profile changes. Review the new file. Run `./trace refresh --config private/site-next.json`, repeat both audits and the campaign plan, then serve with that same config. Retain previous inventories with their evidence.
- **New Trace build.** Stop workers and the server. Retain the original installation and its complete private directory for replay. Install in a fresh directory. Review the inventory and reindex into a fresh database, especially after an analyzer change. Keep databases, prompts, exports and logs within the approved environment.
- **Setup finds no checkouts.** Check the parent directory, child names, committed files, selected repositories and Git availability. A non-Git source export needs explicit hashes in the inventory.
- **Pi loopback test fails.** Check `/usr/bin/node --version`, Bubblewrap availability, user namespace policy and loopback access. Use manual mode if isolation is unavailable. An administrator can help with machine policy.
- **No results.** Check the selected database, current generation and whether you started a live batch. Planning, a manual pilot, the demo and the legacy TrainTicket queue are separate activities.

See [dashboard controls](DASHBOARD.md), [workflows and CLI reference](WORK-COMPUTER.md), [worker limits and cost controls](WORKER-POOL.md) and the [enterprise transfer criteria](ENTERPRISE-TRANSFER.md). Independent enterprise qualification remains inconclusive.
