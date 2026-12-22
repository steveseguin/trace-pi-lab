# Trace enterprise development kit

Start with the [installation guide](INSTALL.md) and the [local dashboard](DASHBOARD.md). See the [work computer reference](WORK-COMPUTER.md) for CLI workflows and chat-only review.

Use this build for local evaluation of functional regressions. Lab qualification remains **INCONCLUSIVE**. Private site performance is unassessed. See [the acceptance plan](ENTERPRISE-TRANSFER.md) for the evidence still required.

## Install without contacting a provider

Check the [Mac or Linux prerequisites](INSTALL.md) and choose a kit matching the computer. After extraction, run `./setup.sh --demo`. Open the address printed in the terminal to see the shipping example with two files and six queues. The demo inventory stays under `private/trace-demo`. No inference starts. Stop the demo with Ctrl+C.

For a direct local worker, run `./setup.sh --direct "/path/to/approved-checkout"` and open the printed dashboard address. Leave the model blank if offline. For streaming reviews install Pi with `./install.sh`. Trace tests the Pi runtime with a temporary loopback fixture and synthetic token usage. The optional `explore` CLI and **Targeted review** at /advanced keep separate coverage from full campaigns. The CLI and console share `private/enterprise/trace.sqlite` by default. Keep separate databases for development, blinded runs, families, arms and seeds. Supply `--db PATH` before the command name.

## Prepare an approved inventory

Use `./trace prepare /path/to/approved-checkout` or adapt a private copy of `examples/enterprise/inventory.json`. The JSON must contain a root relative to the configuration file or an absolute directory. Each repository key names a direct subdirectory of that root. Include an exact 40-character lowercase Git commit, a list of approved relative paths, and active as true, false or null. Omit hashes to read the pinned commit using Git. For exported trees supply every SHA-256 in hashes and obtain the source revision from the exporter. Do not include history, future fixes, hidden expectations, incident tags, credentials or unapproved documents. The allowlist is the operator’s responsibility. Use a separate inventory for each deployment environment.

Optional repository version and reason fields record operator context. Optional history must contain cutoff equal to the pinned revision and changes mapping every approved path to its nonnegative pre-cutoff change count. The history bucket samples the top quartile with positive counts and falls back to uniform if unavailable. No Git log is inspected. Top-level facts use kind (journey, terminology or deployment), minutes, statement, path including the repository name, and a 1-based line. Assertions are bounded to 20 entries and 120 minutes per inventory. They are operator input, never verified business rules.

An offline run works without a model endpoint. For inference configure profile with provider local, the port of a trusted loopback OpenAI-compatible Chat Completions endpoint and an exact model identifier. The default port is 8000. The endpoint must report total usage. A local endpoint must itself be configured to keep data on site. Verify its routing independently. Direct uses non-streaming requests without credentials. Pi uses streaming requests with a dummy credential.

```sh
./trace --db private/site.sqlite doctor --config private/site.json
./trace --db private/site.sqlite init --config private/site.json
./trace --db private/site.sqlite explore --policy targeted --count 10 --tokens 640000 --seconds 900 --live > private/run.json
./trace --db private/site.sqlite review --change private/change.json --live
./trace --db private/site.sqlite verify --bundle private/run.json
```

For review, change JSON contains target (repo/path), line and diff. Explore accepts none of these. The default is a packet preview with zero calls. Only the CLI can enable hosted inference. Pin a provider and pass both `--live` and `--allow-hosted`. See the [OpenAI CLI guide](WORKER-POOL.md#optional-openai-reviews-from-the-cli) for macOS and Linux. The [NVIDIA Build guide](WORKER-POOL.md#nvidia-build-on-macos-and-linux) covers hosted Pi packets on both platforms and a separate key. The model receives the diff, deployment description, applicable operator statements, revision identifiers and selected excerpts. Never include secrets. The private site can keep all work on loopback.

## Inspect and maintain

Use [Processing](DASHBOARD.md#monitor-and-pause) for full review batches. The following run IDs, pause and resume commands apply to targeted `explore` and `review` runs, also available under **Targeted review** at `/advanced`. The active inventory is shared.

- Inspect coverage for generations, parse failures, exclusions, repository status and run identifiers. An unknown deployment needs independent verification. A campaign may still accept a model answer. Static route, topic, literal and symbol links are candidates. The extractor does not fully resolve dynamic proxies, overloads, dependency injection or gateway rules. Documents and schemas are indexed as text. Repeated strings can introduce unrelated neighbors. Very common terms with more than 64 matches are skipped.
- Use `refresh --config private/site.json` after pinning a change. Only changed content is parsed. Every refresh rechecks the approved bytes. Publication is atomic and old reports lose current status. Roll back with `rollback GENERATION`. The prior generation must be compatible with the analyzer. For incompatible upgrades, initialize a new database, compare coverage, then switch the CLI and console together.
- Use `pause RUN` to stop before the next assignment, `resume RUN` to release the pause, then repeat the exact original command. The wall clock continues across pauses. `report RUN` exports the local evidence. Completed assignments are reused. An interrupted or unmetered attempt blocks automatic retries. Preserve it and investigate the cause before scheduling any new run. The runner reserves 64,000 tokens per start, charges actual usage and stops when it cannot admit another full reservation. Limits are checked around requests. Enforce hard billing limits at the endpoint too.
- Verify checks the evidence against the live generation and local ledger. Preserve the database and matching source pins for reproducibility. Reports include source and must remain private. Use SQLite backup or close all connections before copying. Old generations and source blobs remain on disk until the operator retires that database. Use access-controlled encrypted storage and the site’s retention policy.
- Findings remain internal candidates. The default is one bounded packet pass. The [study guide](TRANSFER-STUDY.md) covers optional counterevidence, memory and shorter prompts. Incomplete or conflicting evidence can produce uncertainty. No finding is independently verified by a model verdict or by quote matching. Keep the original records for refutations and independent review.

## Offline evaluator

Run these in a separate trusted evaluator workspace using the supplied venv. The scoring module never invokes Pi.

```sh
.venv/bin/python -m lab.enterprise.evaluate schedule design.json > assignments.json
.venv/bin/python -m lab.enterprise.evaluate diagnostic fixed-results.json > diagnostic-report.json
.venv/bin/python -m lab.enterprise.evaluate transfer adjudicated.json > numerical-report.json
.venv/bin/python -m lab.enterprise.evaluate site shadow.json > intervals.json
```

Design JSON provides tasks (280 opaque IDs), systems (at least five independent IDs), profiles (nemotron, glm, deepseek and qwen mapped to distinct frozen model strings) and three seeds. Archive the commitment independently before assignment. This generates the run order only. It neither launches a campaign nor proves independence.

Diagnostic input contains plan, profiles, cases, labels, rows, grades and audit. Supply the v2 case, witness, claim and audit formats with the model identifier embedded in each row before hashing. Keep rows in exact scheduled order. The evaluator preserves the original Nemotron comparison and computes the per-family minimum, win count and separate portability checks. Model calibration and role independence need their own audit.

Transfer input contains plan, labels and rows. Labels maps each system to globally unique cause IDs with priority, cross and historical flags. Each row supplies assignment copied from plan.transfer, metered, complete, seconds, charges split into setup, review, verification and failed, and alerts. Include each reviewed alert’s grader, minutes, confirmed, priority and cumulative token position at. Confirmed alerts also need cause, independent witness, actionable and novelPriority for previously unknown causes. Keep the external evidence and blinding record separate. Empty alert queues have undefined precision. The evaluator rejects incomplete comparisons and reports numerical gates without awarding a lab pass.

Site input contains rows with unique independent cluster identifiers, graded set true and outcome correct, false or quiet. This calculates one-sided exact binomial bounds for precision and false alerts per thousand starts. Correlated units require separate cluster-aware analysis. These intervals alone cannot authorize deployment.

## Rebuild

From a clean source checkout use `scripts/enterprise_bundle.sh /path/to/output` with the pinned Pi installed, fd and its matching Debian notice available via FD_BIN and FD_COPYRIGHT, and the development venv. The builder archives only specified committed paths, downloads wheels and the Pi license, and includes the installed Pi distribution. For an offline build, point `PI_LICENSE` at the approved Pi license and set `PIP_NO_INDEX=1` and `PIP_FIND_LINKS` to an approved local wheel directory. Validate the builder’s runtime sources before redistribution. The revision appears in REVISION. The kit excludes the lab’s development fixtures, live databases, evaluator labels and operator credentials.
