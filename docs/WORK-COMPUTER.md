# Trace on a work computer

Keep the framework development and generated tests outside the enterprise. Bring in the approved kit through the organization's software transfer process. Source, excerpts, replies, databases and reports stay at work. No Astra subscription, premium API key, prior Luna results or training on enterprise code is needed.

This kit targets **Linux x86-64**. It contains the framework and dependencies for Pi and Python. It does not include model weights, a model account or a connection to an enterprise provider. Choose the mode that matches the work computer.

| Basic model access | Installation | What runs automatically |
|---|---|---|
| Approved local OpenAI-compatible streaming service | `./install.sh` | Inventory, indexing, selection, prompts, parallel Pi calls, checks and reports |
| Approved chat interface only | `./install.sh --manual` | Inventory, indexing, selection, prompts, response checks and reports. Copy prompts and answers inside the approved work environment |
| No model access yet | `./install.sh --manual` | Through prompt generation. No inference |

Both modes need Git, Python 3.12 with venv, tar and coreutils. Automated Pi inference additionally needs Node 22 at /usr/bin/node and Bubblewrap with working user namespaces. The chat mode skips both runtime checks. Use a private working directory. Installation verifies internal checksums and installs bundled wheels offline.

## First run

Place one archive and its separate checksum in an empty directory. Check the digest against the approved transfer record. Replace BASIC_MODEL_ID with the approved local model name. For chat-only use, substitute `./setup.sh --manual /path/to/approved-checkouts` for the last line.

```sh
sha256sum -c trace-enterprise-*.tar.gz.sha256
tar -xzf trace-enterprise-*.tar.gz
cd trace-enterprise-*-linux-x86_64
./setup.sh /path/to/approved-checkouts --model BASIC_MODEL_ID --port 8000
```

The setup script installs the kit and drafts an inventory of the Git checkouts under that directory. The standard installer sends one synthetic test through Pi to a temporary loopback fixture. The manual installer checks a generated prompt. Neither contacts the configured model. To run the steps separately, use the installer in the table, then `./trace prepare /path/to/approved-checkouts` with the same model and port options as applicable.

Inspect the generated `private/site.json` once before indexing. To include only specific checkouts supply repeated `--repo billing --repo ledger` options to prepare. The command only drafts an inventory. A previous configuration is never overwritten.

- Trace pins local HEAD in each direct child checkout. Uncommitted changes, symlinks, submodules and history are excluded. Use fully available UTF-8 source trees with SHA-1 Git commits. The tool does not fetch dependencies or execute application code.
- The default selects Java, JavaScript, Go and Python files up to 1 MB. Filename filters skip common test, output, Maven archetype, top-level docs and third-party paths. Inside src/main/java, output-like package names such as generated are retained. They cannot reliably identify every test, generated file or sensitive value. Remove any unapproved files or repositories. Add approved contract documents or schemas explicitly using the [inventory guide](ENTERPRISE-OPERATIONS.md).
- Initially active means part of a source snapshot. No actual deployment is inferred. If you know which revisions run together, set their revision pins, deployment description and active flags. Use null for unknown bindings and false for retired versions. Trace withholds conclusions on unknown bindings.

```sh
./trace onsite --mapped --count 10
```

This builds the persistent local index, collects unverified rule statements, prioritizes possible cross-repository calls and message flows, and writes numbered prompts to `private/pilot/`. Check the printed file counts, parse failures and multi-repository packet counts. Inspect the prompts. Selection can fall back to other methods, so ten starts may not traverse ten distinct service boundaries. Each prompt includes functional review instructions and a JSON response format.

## Inspect the map and shared notes

Mapped review is optional. Omit `--mapped` for the original selection policy. The first mapped preview builds a local SQLite graph from the approved inventory with zero inference calls. Trace records operations, signatures, possible callers, consumers and source locations. It prioritizes contract questions, neighbors of unresolved observations and repository boundaries, rotating across repositories. Inspect the map before spending model tokens. Substitute actual names and line numbers from your inventory.

```sh
./trace map --limit 20
./trace map --repo orders
./trace map --repo orders --package com.example.orders
./trace map --path orders/src/main/java/com/example/orders/Order.java --line 42 --hops 3
./trace notes --limit 30
```

Java import, package and argument count checks can resolve some ambiguous names. Event and route matches only suggest a connection. Dynamic dispatch, configuration, overloaded methods and mixed deployments can lead to missing or incorrect links. Unit and null checks ask reviewers to look for adapters and guards. A bounded calculator follows a subset of straight-line Java integer expressions. Check its assumptions and legal input range. Missing checks give no assurance.

Each mapped review can contribute one short description of its first excerpt and an open question. Trace requires a line citation in an active, parsed, unclipped excerpt. It can show these observations to later reviewers of connected operations. A citation locates the claim. Verify it independently before treating it as true. Notes require no separate model call, though they add prompt and response tokens.

Each batch reads a fixed snapshot. Use a new folder after collecting answers to let agents follow up on earlier questions. To withdraw an inaccurate observation, use its sequence number, for example `./trace notes --retire 12 --reason "Adapter handles the conversion"`. Existing batches preserve their original context for replay. New batches skip withdrawn notes. Changing the indexed generation excludes all its observations from future work, including those on unchanged files. Retain the old database for audit.

## Check Java behavior before inference

After indexing, run `./trace probe --limit 1000 > private/checks.json` to sample recognized contracts in active Java sources without a starting hint. The scan uses no model calls and never compiles or executes the application. It checks selected JavaDoc examples and a small vocabulary for comparisons, local times, greatest common divisors and unit conversions. Only a small fraction of methods may qualify. Inspect `truncated`, `evaluated` and `sampleCount` before interpreting results.

Mapped previews also produce `probes.json` in their batch folder. A mapped reviewer sees the same check in its prompt. A clean answer that conflicts with a calculated difference becomes uncertain. The report keeps the original `modelVerdict`. An incomplete answer stays incomplete. A difference never counts as an independently verified bug.

For an operator-supplied contract, replace the path and line below with an indexed method. This example tests a fee in cents against an independently maintained schedule. Keep the case file within the approved environment. Supplied examples are local to the command and never train the reviewer or affect autonomous sampling.

```sh
printf '%s\n' '[{"input":[1],"expected":37},{"input":[2],"expected":77}]' > private/fees.json
./trace probe billing/src/main/java/example/Fee.java 42 --cases private/fees.json
./trace probe --help
```

Use up to 64 input rows, each with one to four Java integers or UTC calendar timestamps like `2025-04-09T14:30:00.000` and an expected integer or Boolean. Use `--rule ordering` to compare integer results by sign. For documented checks, read the cited comment and verify the inputs are legal. A counterexample shows the first difference, the returning excerpts and lines, and selected intermediate values. Verify deployment, standard library bindings and downstream corrections independently.

The interpreter supports a bounded subset of static int and boolean methods, branches, loops, common calendar fields, selected library calls and unambiguous proposed static links. It models Java signed 32-bit arithmetic, including overflow. Calendar checks assume modern Gregorian dates and a shared UTC zone. It skips unresolved calls, unknown or clipped code, exceptions and paths that exceed its budget. A sampled result covers the listed test set only. Partial and unsupported results leave work open. For older saved runs, keep the original kit and database together for replay.

## Run the basic model

**Local API.** The server must accept streaming chat completions at `http://127.0.0.1:PORT/v1/chat/completions` and return token usage. The client uses a dummy credential. Confirm the server's data routing is approved at work. There is no automatic hosted fallback.

```sh
./trace batch --live --workers 2 --tokens 256000 --seconds 900
```

The command uses the pinned profile and saved preview. Results are in `private/pilot/live-report.json`. It starts with a 64,000-token reservation per worker and charges reported use as each review finishes. Enforce hard limits at the endpoint. Start with one worker if capacity is uncertain. Inspect the number processed, stop reason and accounting before scaling up. Repeating an identical completed run reads the saved ledger. A changed inventory or prompt requires a fresh preview. A missing meter prevents automatic retries.

**Chat only.** Open `private/pilot/00001.txt` in a fresh approved chat without tools. Keep the work entirely inside the approved environment. Save the single JSON answer as `private/pilot/00001.json` without Markdown fences. Repeat with separate chats as needed. Then run the following command at any time.

```sh
./trace batch
```

The local file `private/pilot/manual-report.json` shows outcomes. Missing replies stay pending and invalid JSON stays incomplete. Re-run after adding replies. Manual usage is unknown. There is no automatic swarm through a chat-only interface.

Both modes apply the same citation and evidence checks. A candidate still requires independent functional reproduction. A clean verdict can miss a defect. An uncertain verdict can indicate missing versions, incomplete excerpts or a rule that needs operator input. No quantity of model responses automatically counts as verified defects.

## Expand and maintain

Keep related services together. Use new folders and seeds to sample additional starts. The local runner can reuse exact eligible prior reviews within the same inventory and model profile. Multiple seeds can overlap. Track unique covered workflows separately from the number of calls.

```sh
./trace onsite --mapped --folder private/next --count 50 --seed 40722
./trace batch --folder private/next --live --workers 2 --tokens 640000 --seconds 1800
```

After a revision change, run prepare with `--config private/site-next.json`, carry over any approved scope restrictions and deployment facts, then run onsite with that configuration and a new folder. Unchanged content is reused. Keep the original database with its reports. Use `./trace coverage` and `./trace knowledge` for local inspection. Treat these outputs and every file under private as enterprise data.

For a different team or environment, use a separate installation directory or a separate `--db` before each command along with separate configuration and output paths. The [worker guide](WORKER-POOL.md) covers monitoring, rate limits and more advanced campaigns.

## Optional focused review

If a small model drifts into unrelated methods, try `./trace onsite --focused --folder private/focused --count 10` followed by `./trace batch --folder private/focused` for manual responses or add `--live` for the approved local endpoint. The same flag is available on explore and review.

This mode keeps the first operation, nearby contract comments, potential typed caller and implementation links, and complementary senders and receivers. It excludes neighbors connected only by shared strings or names. It withholds findings without a citation in the first excerpt. In dynamic systems, this can also hide important evidence. Compare outputs on separate unseen examples before selecting a default.

The event extractor now requires a complete action name. Analyzer version 4 also retries Java type-use markers on varargs when the first parse fails. It temporarily blanks the marker in the parser input, verifies the resulting parameter structure and keeps all original source for review. Recovered excerpts carry an annotated-varargs marker in their details. Upgrading from an earlier analyzer version requires a new index. Keep the old kit and its database together for replay. Use a fresh installation directory or a new `--db` path and generate new previews.
