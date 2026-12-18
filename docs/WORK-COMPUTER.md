# Trace on a work computer

For the first deployment, follow [Install Trace](INSTALL.md) and the [dashboard guide](DASHBOARD.md). This reference covers offline installation, CLI workflows and diagnostics. Codex is optional.

Keep the framework development and generated tests outside the enterprise. Bring in the approved kit through the organization's software transfer process. Source, excerpts, replies, databases and reports stay at work. No Astra subscription, premium API key, prior Luna results or training on enterprise code is needed.

This kit targets **Linux x86-64**. It contains the framework and dependencies for Pi and Python. It does not include model weights, a model account or a connection to an enterprise provider. Choose the mode that matches the work computer.

| Basic model access | Installation | What runs automatically |
|---|---|---|
| Approved local OpenAI-compatible streaming service | `./install.sh` | Inventory, indexing, selection, prompts, parallel Pi calls, checks and reports |
| Approved chat interface only | `./install.sh --manual` | Inventory, indexing, selection, prompts, response checks and reports. Copy prompts and answers inside the approved work environment |
| No model access yet | `./install.sh --manual` | Through prompt generation. No inference |

Both modes need Git, Python 3.12 with venv, tar and coreutils. Automated Pi inference additionally needs Node 22.19 or later at `/usr/bin/node` and Bubblewrap with working user namespaces. The chat mode skips both runtime checks. Use a private working directory. Installation verifies internal checksums and installs bundled wheels offline.

## First run

Place one archive and its separate checksum in an empty directory. Check the digest against the approved transfer record. Replace BASIC_MODEL_ID with the approved local model name. For chat-only use, substitute `./setup.sh --manual /path/to/approved-checkouts --all-source` for the last line.

```sh
sha256sum -c trace-enterprise-*.tar.gz.sha256
tar -xzf trace-enterprise-*.tar.gz
cd trace-enterprise-*-linux-x86_64
./setup.sh /path/to/approved-checkouts --all-source --contracts --model BASIC_MODEL_ID --port 8000
```

The setup script installs the kit and drafts an inventory of the Git checkouts under that directory. The standard installer sends one synthetic test through Pi to a temporary loopback fixture. The manual installer checks a generated prompt. Neither contacts the configured model. To run the steps separately, use the installer in the table, then `./trace prepare /path/to/approved-checkouts` with the same model and port options as applicable.

Inspect the generated `private/site.json` once before indexing. To include only specific checkouts supply repeated `--repo billing --repo ledger` options to prepare. The command only drafts an inventory. A previous configuration is never overwritten.

- Trace pins local HEAD in each direct child checkout. Uncommitted changes, symlinks, submodules and history are excluded. Use fully available UTF-8 source trees with SHA-1 Git commits. The tool does not fetch dependencies or execute application code.
- Without `--all-source`, preparation selects Java, JavaScript, Go and Python files up to 1 MB. Filename filters skip common test, output, Maven archetype, top-level docs and third-party paths. Inside src/main/java, output-like package names such as generated are retained. They cannot reliably identify every test, generated file or sensitive value. Remove any unapproved files or repositories. Add approved contract documents or schemas explicitly using the [inventory guide](ENTERPRISE-OPERATIONS.md).
- Initially active means part of a source snapshot. No actual deployment is inferred. If you know which revisions run together, set their revision pins, deployment description and active flags. Use null for unknown bindings and false for retired versions. Trace withholds conclusions on unknown bindings.

## Use the visual workspace

After approving the draft, run `./trace serve --config private/site.json` from the installation directory. Open [Trace on this computer](http://127.0.0.1:8732/). Use **Setup & Pi** to test Pi offline, configure the local service and **Build index & queues**. Use **Coverage** to audit the plans. **Processing** controls new batches and shows activity. **Results** opens evidence, and **Models** compares usage across inventories.

A manual installation can prepare plans and display results without Pi. For an automatic pilot confirm the endpoint’s routing, then start one assignment. **Targeted review** opens the separate sampled workflow at `/advanced`. These investigations have their own run history and do not count toward full review coverage.

## Review the whole approved codebase

Use `--all-source` when preparing the inventory. It adds tests, generated and vendor code, scripts, SQL, common configurations, build files, CI workflows and additional source languages. Standalone Markdown stays out by default. Inspect the draft before indexing. Hidden paths outside supported workflows, unusual names, binaries, unrecognized extensions and files over 1 MB can remain outside scope. Source exports have only their declared paths. Check skipped repositories in the setup output and exclusions for each Git pin.

```sh
./trace init --config private/site.json
./trace sweep exclusions > private/excluded.json
./trace sweep audit
./trace sweep audit --links
```

The first audit checks a contiguous partition of every approved file, down to long lines and final fragments. It preserves identical files at different paths. Every nonempty region is eligible even when parsing fails or a revision's deployment is unknown. Empty files are counted separately. The second audit constructs an independent queue for every proposed cross-repository link in the current map. No model calls occur during these steps. Auditing the map cannot reveal links that the extractor missed.

### Recover contracts from Java tests

Use `--all-source --contracts` on setup or prepare to include approved tests and make their recovered examples available to connected and behavioral reviews, including counterchecks. The general pass remains independent. For an existing inventory, include the approved test paths and add `"contractEvidence": 1` at the top level of a new copy, then refresh with that config. This creates a new generation. Omitting the option still allows the following local inspection commands, without adding evidence to prompts.

```sh
./trace contracts --audit > private/contracts.json
./trace contracts --state difference
./trace contracts --state conflict
./trace contracts --state unsupported
./trace contracts --boundaries
```

The first scan saves a ledger for the pinned generation. It parses code locally without running the repository, calling a model or requiring a JDK. Audit rebuilds and checks the records and line references. The report gives totals and one page of up to 50 examples. When `more` is true, use `--after ID` with the last record ID and repeat the same filter. Each record links the expected value to its source, line and revision. The trace uses zero-based indexes into the methods list. A boundary compares two cited inputs that differ by one in exactly one argument and have different expected outputs. It says nothing about untested inputs.

- **difference** means a bounded Java interpreter calculated a different return value. Check whether the input is legal, the test is current and the deployed versions match. Reproduce it and an ordinary control independently before escalating.
- **matches** covers just that example. Keep reviewing other paths.
- **conflict** preserves competing expectations for one method and input. Resolve the requirement with the owning team.
- **unsupported** retains an unresolved binding, type, operation or budget limit. A missing example may also mean the extractor could not recognize the test. No code is dropped from the source queues.

Supported examples include direct JUnit 3, 4 and 5 assertions, simple literal JUnit 5 CsvSource rows and adjacent Javadoc input/output examples. Replay requires an active, uniquely resolved top-level Java class in a file of the same name, exact primitive int arguments and an int or boolean return. Static calls and a subset of Java arithmetic are supported. Reflection, mutable service state, long and floating-point workflows, most fixtures, custom conversions and dynamic dispatch remain outside this check. Tests, documentation and pinned source can all be wrong. Claims remain candidates.

Connected and behavior prompts use up to 3,500 additional characters for relevant examples. Differences and conflicts take precedence. Review the full ledger for omitted cases. Tests must belong to the assessed snapshot. When evaluating transfer, keep later regression tests, labels and fixes outside the indexed files.

### Run all three passes

With an approved loopback model you can run all six queues from one command. Plan first, then start a short live batch. Use the same database and configuration when resuming.

```sh
./trace campaign
./trace campaign --live --workers 2 --count 50 --seconds 900 --tokens 500000 --recover-output 12288
./trace sweep compare
./trace sweep compare --links
```

Each pass starts a fresh Pi session for each assignment. Connected review follows callers, consumers and adapters. Behavioral review traces concrete inputs and checks controls. General review uses the original prompt. A campaign alternates source and link assignments within each pass while both have work. It fully schedules the connected queues first, followed by behavior and general. A clean answer in one pass never cancels the others. Prior findings stay out of the independent prompts.

Connected and behavioral reviews can add up to 7,000 characters of numbered evidence from the current index, including neighboring lines and possible callers and callees. Cross-file evidence depends on active bindings. Static links can be wrong and missing dependencies remain unknown. Confirm versions before relying on the results.

The count, token and wall time limits apply across all six queues **per invocation**. Each in-flight assignment reserves 64,000 tokens. Match the worker count to the service capacity. A single coordinator owns the live database. Run the same command again to resume pending work. A short batch may finish before the next pass starts. Watch `batch.stop`, `totalTokens`, `unmeteredOrInFlight` and the per-queue states. A missing usage record stops new admissions in that batch. Check accounting before resuming.

By default each job gets 4,096 output tokens. If enabled, `--recover-output` retries each metered incomplete first attempt at most once after the initial queues are exhausted. Use a value supported by your model. Interrupted, uncertain and persistently incomplete jobs stay visible as outstanding. Compare reports include line coverage per source pass and pages of conflicting verdicts. Inspect `--after NUMBER` for later disagreements. An assignment flagged by several reviewers may still be a single false alarm.

```sh
for pass in connected behavior general; do
  ./trace sweep audit --pass "$pass"
  ./trace sweep audit --pass "$pass" --links
done
./trace sweep findings --pass connected
./trace sweep gaps --pass behavior --links
./trace sweep challenge --pass connected --live --workers 2 --count 20
```

Challenges are separate calls with their own limits. They preserve the original claims and add evidence for the selected pass. Check each claim against reachable inputs, real contracts and an executable control wherever possible. Never resolve an uncertain job based on agreement alone.

### Inspect candidates together

Use `./trace triage --csv private/candidates.csv` to write all current candidate claims across existing passes and scopes into a new file. Keep this export inside the approved environment. It contains source paths, proposed links and model descriptions. Pick a new filename for later exports. Sort by file and line to see overlapping investigations. The distinct pass count is a navigation aid. Two claims at one line can describe unrelated issues. One defect can also appear on several lines. Read the individual triggers and outcomes before grouping. The latest challenge and its reason travel with each claim, including contradictions. A candidate remains unverified until independently checked.

### Working with one queue

Add `--pass connected` or `--pass behavior` to the following sweep commands to use the corresponding queue. The default is `general`. Use separate export folders for each scope and pass.

**Local API.** Use the approved loopback endpoint described below. Start with a small limit. Increase count and concurrency after inspecting throughput and memory. Each command resumes pending work from the same database. Tokens and seconds limit this invocation. Each additional worker requires a 64,000-token reservation. Count is a per-invocation cap. Re-run until pending is zero, checking the stop reason after each run.

```sh
./trace sweep run --live --workers 2 --count 50 --seconds 900 --tokens 500000
./trace sweep status
./trace sweep run --links --live --workers 2 --count 50 --seconds 900 --tokens 500000
./trace sweep status --links
```

**Chat only.** Export a batch with `./trace sweep export --count 10 --folder private/pass1`. Read each numbered text file in a fresh approved chat. Save each JSON reply beside it with the same number and a .json extension. Run `./trace sweep collect --folder private/pass1`. Missing answers remain pending. Use a new folder for the next export. The same commands accept `--links`. Manual usage is unmetered.

**Track unresolved work.** Run `./trace sweep gaps` and `./trace sweep findings`. Both show 100 regions by default. Use `--after NUMBER` with the last job number to page. `sweep ledger` includes the latest result for every job. All attempts remain in SQLite. A running job reserves its place as interrupted until the reply is saved. Check that the worker process has stopped and review provider accounting before retrying interrupted work. Use `--retry` on run or export to include interrupted or malformed attempts after untouched regions. Repeat with `--links` for the other queue.

For an uncertain review, supply missing evidence from active indexed files. Save a JSON object like `{"12":[{"path":"billing/pom.xml","first":15,"last":23}]}` in private/context.json. Replace 12 with an actual uncertain job number. Use `./trace sweep run --live --context private/context.json` to request a fresh review with the added lines. The original answer stays in the ledger. These follow-ups constitute operator assistance. Leave work open where evidence is unavailable.

Use `./trace sweep challenge --live --workers 2` to recheck reported defects with wider context. Run `sweep findings` to see each original claim and any challenges. Challenge tokens are separate from first-pass tokens and included in totalTokens. Agreement between agents does not prove a defect. Deduplicate by cause and independently reproduce high-impact claims. Audit both queues again after collection. A valid review is a line-cited answer for the assigned region. It cannot establish that every line was understood, every path executed or every bug found.

After a change, prepare and review the new inventory, then refresh the index. New generations get separate queues to avoid stale results. Keep each database and kit together for replay. Store all reports, source, prompts, results and inventories inside the approved environment.

## Optional targeted pilot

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
