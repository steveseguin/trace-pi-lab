# Install Trace and run your first review

Trace reviews committed source across one or more Git repositories. You can try it without Codex, an API key, a model server or access to your work code. **Start with the demo** to check the installation. Use Terminal on macOS or a shell on Linux. Run commands on the machine that holds the code.

**Fast path for a work computer.** Get the matching kit below. In the extracted folder, run `./setup.sh --direct "/path/to/approved-checkout"`. Open [Setup & Pi](http://127.0.0.1:8732/#setup) on that computer. You can inspect files, build the index, read the application guide and audit coverage before the model server is available. Only Git and native Python 3.12 with venv are required for this route.

Using a coding agent? Read [what each worker can see](AGENT-WORKFLOW.md). An agent’s terminal output may reach a different provider from the one you configure in Trace.

## 1. Pick a machine and get Trace

Run `uname -sm`, `git --version` and `python3.12 --version`. Use Python 3.12 with venv. Trace creates its own virtual environment. You do not need to activate it. Keep the installation in a private directory outside the projects you will review. The Trace repository is public. Keep inventories, review databases, credentials and exports out of Git. For a source checkout, use a real Git clone so the installer links are preserved.

For an offline kit, run `python3.12 -c 'import platform; print(platform.machine())'`. This should match the architecture in `uname -sm`. An Apple silicon Mac can have an Intel Python installed alongside a native one. Put the native Python first on PATH before continuing.

| Output of `uname -sm` | Machine | Additional requirements for automated Pi reviews |
| --- | --- | --- |
| `Darwin arm64` | Apple silicon Mac | Node 22.19 or newer on PATH |
| `Darwin x86_64` | Intel Mac | Node 22.19 or newer on PATH |
| `Linux x86_64` | Linux workstation or server | Node 22.19 or newer at `/usr/bin/node`, Bubblewrap with user namespaces |

**Mac.** Use a native Terminal session. On Apple silicon, open Terminal without Rosetta and check that `uname -m` prints `arm64`. If you use Homebrew, `brew install git python@3.12` provides the basic prerequisites. The demo, direct worker and manual reviews need only these tools.

For optional Pi reviews, run `./install.sh --check` from the Trace directory. Trace prints the first compatible Node it finds in the absolute directories on PATH. An older version chosen by a version manager can stay first. If no compatible version appears, the following commands install one with Homebrew and enable it for the current terminal.

```sh
brew install node@22
export PATH="$(brew --prefix node@22)/bin:$PATH"
./install.sh --check
```

Use the same PATH when starting `./trace serve`. **Setup & Pi → Pi runtime** shows the selected executable and version. Pi runs under your account with temporary settings, an empty working directory, no model tools and only the bundled timing extension. It does not have a filesystem sandbox. Use a Linux host if you require Bubblewrap.

**Linux.** On Ubuntu 24.04 the basic packages include `git`, `python3.12`, `python3.12-venv` and `coreutils`. Pi reviews also need `bubblewrap` and a compatible Node. Check `/usr/bin/node --version`. The Git installation also needs npm and `fd` or `fdfind` from `fd-find` if installing Pi. For a remote server, see the tunnel instructions below. You can use direct or manual mode without Node, Pi, fd or Bubblewrap.

Choose **one** installation route.

### A. From GitHub

Use this route when you have approved access to GitHub and the Python package registry. Pi setup also uses npm to install Pi 1.10.0 when needed. A Mac clone installs Pi inside the project. Linux can reuse the expected Pi and fd in your home directory. Trace uses a temporary npm cache for installation, so you can leave the permissions on an existing `~/.npm` alone. Allow space for the download and unpacked runtime at the same time. Check `df -h . "${TMPDIR:-/tmp}"` if installation reports `ENOSPC`.

```sh
umask 077
git clone https://github.com/steveseguin/trace-pi-lab.git
cd trace-pi-lab
```

### B. From an offline kit

Already inside an extracted kit? Skip to step 2. Otherwise, get the uploaded `.tar.gz` and matching `.tar.gz.sha256` for your system from the [releases page](https://github.com/steveseguin/trace-pi-lab/releases/latest). Look for `macos-arm64`, `macos-x86_64` or `linux-x86_64`. If your platform is absent, use route A. GitHub's automatically generated source archives lack the runtime. Keep exactly one pair in an empty directory. Compare the checksum against the approved transfer record.

```sh
umask 077
if [ "$(uname -s)" = Darwin ]; then
  shasum -a 256 -c trace-enterprise-*.tar.gz.sha256
else
  sha256sum -c trace-enterprise-*.tar.gz.sha256
fi
```

Continue only after you see `OK`. The archive provides Python wheels, Pi and the guides. It uses no package registry during installation. It contains no model weights or company data.

```sh
tar -xzf trace-enterprise-*.tar.gz
cd trace-enterprise-*/
```

## 2. Try the demo

Run from the clone or extracted kit directory. The first command checks prerequisites. The second installs the basic software and starts the dashboard.

```sh
./install.sh --manual --check
./setup.sh --demo
```

Open [http://127.0.0.1:8732/](http://127.0.0.1:8732/). Keep the terminal open. If the port is busy, use `./setup.sh --demo --port 8733` and open the URL printed by that command.

1. Check for the practice banner, **2 repositories**, **9 assignments** and initially **0 attempts**. The sample includes a Java sender and a JavaScript receiver. No model was contacted.
2. Select **Coverage → Audit coverage**. After a few seconds, **Processing** should report six passing queues. Zero checked prompt hashes is expected before any review.
3. Open **Manual review** to see a real prompt with the sample source. You can read it without submitting anything. The example sends grams to a receiver that expects kilograms. Planning alone produces no finding.
4. Stop with Ctrl+C in the terminal. Reopen the example with `./trace demo`. Its database lives under `private/trace-demo/`. The real workspace uses a different database.

### Viewing a Linux server from a MacBook

Keep the server terminal running. From a **second Terminal on your Mac**, replace `USER@SERVER` with your approved SSH login. Use the same port on both ends.

```sh
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8732:127.0.0.1:8732 USER@SERVER
```

Open [Trace on the Mac](http://127.0.0.1:8732/). Leave both sessions open. If the Mac already uses this port, start Trace with `--port 8733`, replace both instances of 8732 in the tunnel command and open port 8733. Trace checks the exact browser address. Use `127.0.0.1` in the URL. Keep the server on loopback. The model endpoint also runs on the review host. The dashboard tunnel does not forward a Mac model to Linux. Close the tunnel with Ctrl+C when finished.

### Optional Linux dashboard service

On a dedicated Linux x86-64 host with systemd, run the dashboard as the same unprivileged account that owns the kit and the checkouts. Anyone on that computer can reach the loopback port. Use a trusted host and keep the port off the public network. Use the packaged `trace-dashboard.service` below. The root `trace.service` in a source clone is for the legacy TrainTicket dashboard. The user service starts the dashboard only. It never schedules reviews or resumes interrupted workers.

From the installation directory, draft an inventory with `./setup.sh --manual "/work/apps/orders"` if you have not already done so. Stop any foreground Trace dashboard on 8732. Inspect `private/site.json`. Keep the installation at its current path. Run this once as the review user, with the link and unit paths unused.

```sh
(
  set -eu
  mkdir -p "$HOME/.local/opt" "$HOME/.config/systemd/user"
  ln -sT "$PWD" "$HOME/.local/opt/trace"
  test ! -e "$HOME/.config/systemd/user/trace-dashboard.service"
  install -m 600 packaging/enterprise/trace-dashboard.service "$HOME/.config/systemd/user/trace-dashboard.service"
  systemctl --user daemon-reload
  systemctl --user enable --now trace-dashboard.service
  systemctl --user status --no-pager trace-dashboard.service
)
```

Use the [SSH tunnel above](#viewing-a-linux-server-from-a-macbook) from the Mac. The default user service starts at login. For startup at boot and operation after logout, an administrator can enable lingering for this account with `loginctl enable-linger USER` on hosts where this is appropriate. Check `loginctl show-user "$USER" -p Linger`. Any model tunnel must also remain available on the Linux host for live work.

- Inspect recent logs with `journalctl --user -u trace-dashboard.service -n 40 --no-pager`. Keep logs private.
- Pause reviews and let active work finish before stopping. Use `systemctl --user stop trace-dashboard.service` and `systemctl --user start trace-dashboard.service` for maintenance.
- To retire the service, use `systemctl --user disable --now trace-dashboard.service`. Keep the installation and its private data for replay. For an upgrade, point the link at the approved new installation, review and update the unit file, then reload the user manager before starting.

## 3. Install and draft the inventory

Pass a single Git checkout or the **parent** of several approved Git repositories. For example, if the checkouts are `/work/apps/orders` and `/work/apps/payments`, pass `/work/apps`. Run one of the following from the installation directory.

Quote paths that contain spaces, for example `"/work/My projects/orders"`. The checkout name itself must start with a letter or digit and can contain letters, digits, periods, underscores and hyphens. Each checkout needs at least one commit. To check prerequisites for Pi reviews before installing, use `./install.sh --check`. On Linux this also tries starting Node inside Bubblewrap.

**Direct local review or offline preparation** (recommended for the first checkout)

```sh
./setup.sh --direct "/work/apps/orders"
```

This runs the basic installer, drafts the inventory and starts the dashboard with **Direct** as the initial worker. A previously saved choice for that inventory in the same tab takes precedence. Check the selector before launching. Leave the model blank until the endpoint is available. To specify its loopback port, append `--port 18001` (default 8000). To set the dashboard port on first launch, append `--dashboard-port 8733`. Open the address printed by Trace. Keep the terminal open. After Ctrl+C, resume with `./trace serve --direct`. Use `./trace serve --direct --port 8733` if the dashboard port is busy.

**Draft only, without starting a dashboard**

```sh
./setup.sh --manual /work/apps/orders
```

**Optional streaming Pi worker** — replace MODEL_ID and 8000 with the identifier and port served by your approved endpoint.

```sh
./setup.sh /work/apps/orders --model MODEL_ID --port 8000
```

When supplying the parent, add `--repo orders --repo payments` to select those two checkouts only. These commands install dependencies, test the runtime and draft `private/site.json`. They never send your source to a model. A successful Pi loopback test checks the harness and synthetic usage accounting. It cannot confirm an actual endpoint, its routing or model quality.

**Inspect the inventory before proceeding.** Verify repository names, revision pins, file lists and skipped repositories. Remove unapproved files and data, especially sensitive configurations. Trace uses files committed at HEAD. Changes in your working tree, submodules, symlinks, unsupported names, Markdown and files over 1 MB can be absent. The broader `--all-source` mode includes supported tests, scripts, generated code, dependencies and configuration. The default narrower selection excludes most tests. Add `--contracts` only if approved Java test examples should inform assisted reviews.

Review deployment assumptions. Active means included in this source snapshot. It does not prove that two services run together. Record known revisions, deployment context and active bindings, or leave unknown bindings as `null`. The top-level deployment description informs targeted investigations. For connected, behavioral and Findings Lab packets use [approved file facts](FINDINGS.md#add-file-context). Supplemental facts and cross-file retrieval require explicitly active files. With `active: null`, Trace omits those supplements. See the [inventory format](ENTERPRISE-OPERATIONS.md#prepare-an-approved-inventory).

## 4. Prepare the data and open the dashboard

**Use the dashboard.** Direct setup already started it. For a draft-only or Pi setup, run `./trace serve --config private/site.json` after approving the inventory. Open [Trace](http://127.0.0.1:8732/), select **Setup & Pi** and choose **Build index & queues**. Watch **Processing** until the build finishes. Open **Coverage**, then choose **Audit coverage**. See [dashboard controls](DASHBOARD.md) for the live workflow.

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

**Automatic mode.** Use a local Chat Completions server that reports token usage. In **Setup & Pi**, enter the **Loopback port**, select **List models** and choose the exact ID. A proxy can forward requests elsewhere, so check routing before sharing source. **Direct** sends a single non-streaming request without credentials and works after `./install.sh --manual`. **Pi** uses streaming and a dummy credential. Run `./install.sh` to install Pi. Choose **Save settings** and **Build index & queues** after changing the model or port. [Test the endpoint on generated examples](WORKER-POOL.md#local-open-models-and-the-b70-lab) before the first review.

For approved hosted inference, follow the [OpenAI CLI guide](WORKER-POOL.md#optional-openai-reviews-from-the-cli). The dashboard accepts local settings only. Keep API keys out of the inventory.

On **Processing**, keep the one-assignment defaults, choose **Review launch settings** and confirm with **Start local review**. Alternatively, run the command below from the second terminal. Omit `--direct` for the streaming Pi worker. Choose only one coordinator per database. **This sends indexed excerpts to the configured model.**

```sh
./trace campaign --direct --live --workers 1 --count 1 --seconds 180 --tokens 64000
```

Inspect the queue, assigned target, verdict, elapsed time and metering. A failed, incomplete or uncertain result still needs work. A finding needs independent reproduction before escalation. Inspect missing usage before retrying. Budgets govern admissions, with 64,000 tokens reserved per start. Enforce hard spending limits at your endpoint. Increase parallelism only after confirming model capacity and local memory headroom.

**Manual chat, counted in the dashboard.** After building the index, open **Manual review**. Select **Copy prompt**. Use a fresh approved chat and paste the response into **JSON reply**. Select **Save answer**, then **View results** and choose **Attempted assignments**. Trace checks the response format and records an unmetered attempt. An uncertain response remains outstanding. For a terminal batch use `./trace sweep export --count 1 --folder private/review1`, save a matching numbered JSON reply beside the text file, then run `./trace sweep collect --folder private/review1`.

**Separate optional pilot.** Run `./trace onsite --mapped --count 1`. Use a fresh approved chat to review `private/pilot/00001.txt`, then save its JSON response in `private/pilot/00001.json` and run `./trace batch`. Read `private/pilot/manual-report.json`. Manual responses are a separate pilot and do not advance the six campaign queues. If you have no model access, stop at the preview.

## 6. Resume, update and troubleshoot

- **Next session.** From the same directory run `./trace serve --direct` for Direct or `./trace serve` for Pi. Both load `private/site.json`. If you used a different inventory, supply its path on every restart, for example `./trace serve --direct --config private/site-next.json`. Check the revisions in Setup before rebuilding. The dashboard reopens existing data. Repeat the campaign command to admit more pending work. Never copy site data or reports to the development repository.
- **New code.** Stop active work. Use `./trace prepare /work/apps/orders --config private/site-next.json` with the original scope and model options. A new draft does not inherit manual exclusions or context. Compare both inventories locally. Review new paths, restore exclusions and recheck facts, pins and model settings before indexing. Run `./trace refresh --config private/site-next.json`, repeat both audits and the campaign plan, then serve with that same config. Retain previous inventories with their evidence. For the Linux user service, follow the restart procedure below.
- **New Trace build.** Stop workers and the server. Retain the original installation and its complete private directory for replay. Install in a fresh directory. Review the inventory and reindex into a fresh database, especially after an analyzer change. Keep databases, prompts, exports and logs within the approved environment.
- **Adding the application guide to an existing checkout.** Rerun `./install.sh` or `./install.sh --manual` to install the TypeScript parser, then restart Trace. For an existing compatible database, open **Guide → Build index offline** or run `./trace docs build`. This reads the stored snapshot and makes no provider calls. [Check the guide and export Markdown](DASHBOARD.md#review-the-application-guide).
- **Dashboard reports a missing Python module.** Rerun `./install.sh` (or `./install.sh --manual` for manual review). Earlier installers could count a dependency from another Python environment as installed. Setup now ignores inherited `PYTHONHOME` and `PYTHONPATH` and checks that Flask loads from the virtual environment. This repair keeps your private database.
- **Setup finds no checkouts.** Check the parent directory, child names, committed files, selected repositories and Git availability. A non-Git source export needs explicit hashes in the inventory.
- **Pi loopback test fails.** Check Node and loopback access. On Linux also check `/usr/bin/node --version`, Bubblewrap availability and user namespace policy. Use manual mode if isolation is unavailable. An administrator can help with machine policy.
- **No results.** Check the selected database, current generation and whether you started a live batch. Planning, a manual pilot, the demo and the legacy TrainTicket queue are separate activities.

### Restart the service on a new snapshot

The user service always opens `private/site.json`. After a review finishes, stop the service, prepare and inspect `private/site-next.json` as above, then run the following from the installation directory. Keep a distinct backup of the previous inventory. The commands replace the default inventory only after the new snapshot indexes successfully.

```sh
(
  set -eu
  systemctl --user stop trace-dashboard.service
  cp -p private/site.json "private/site-$(date -u +%Y%m%dT%H%M%SZ).json"
  ./trace refresh --config private/site-next.json
  mv private/site-next.json private/site.json
  ./trace campaign
  systemctl --user start trace-dashboard.service
)
```

Verify the displayed revisions and run **Audit coverage**. If a step fails, leave the service stopped until the inventory and active generation agree. A restart with an older default inventory can lead to rebuilding the previous revision.

See [dashboard controls](DASHBOARD.md), [workflows and CLI reference](WORK-COMPUTER.md), [worker limits and cost controls](WORKER-POOL.md) and the [enterprise transfer criteria](ENTERPRISE-TRANSFER.md). Independent enterprise qualification remains inconclusive.
