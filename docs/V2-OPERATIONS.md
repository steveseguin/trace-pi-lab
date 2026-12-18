# Trace v2 operator guide

Trace v2 is opt-in. The [development record](../results/v2-pilot/README.md)
is **INCONCLUSIVE**. The existing TrainTicket dashboard and queue retain their defaults. For a local enterprise deployment, see [installation](INSTALL.md) and [dashboard controls](DASHBOARD.md).
Use the dependencies in the [repository setup](../README.md).
Run the commands below from the repository root with the virtual environment active.

## Reproduce the development work offline

```sh
python -m unittest discover -s tests -v
python -m scripts.v2_evidence
python -m lab.v2 build
python -m lab.v2 index > private/cold.json
python -m lab.v2 index > private/warm.json
python -m lab.v2 slice > private/replay.json
python -m lab.v2 explore c83fddb09dd1dadd36062e73 --weighted --seed 40721
python -m lab.v2 freeze navigation --cases private/v2/development/starts.json --arms v2
python -m lab.v2 show navigation
```

Use a fresh directory via `--data PATH` before the subcommand for a cold index.
The default is `private/v2/development`. Build creates local Git objects and
84 development tasks. It reuses 30 earlier Java fault/control pairs, including
prior holdouts that are permanently ineligible for v2 confirmation. The 24
reservation tasks share causes. They test deployment combinations and both
starting directions. The trusted checker reads literal wire expressions,
serializes the booking, applies the relay and checks the required field.
It rejects unknown fixture shapes. No application or model-supplied code runs.

Index reads only allowlisted regular Git blobs from immutable commits and
stores extracted symbols and evidence in local SQLite. Tree-sitter supplies
function spans and calls. Literal fields, units, event topics, transitions
and version matches are navigation hints. Dynamic bindings need corroboration.
The packet cache covers all approved inputs, including deployment metadata.
Changes conservatively invalidate the packet and downstream decisions.
Unchanged repository units can be reused. Each hosted assignment builds
its own cold index. No prior judgments pass between twins or comparison arms.

Explore writes `starts.json` and `selection.json` under the data directory.
Omit `--weighted` for uniform selection. Save each set before repeating.
Within eligible categories, sample a service then a method without replacement.
An empty category falls back to uniform. History uses the supplied changed path.
For fixed-task comparisons, omit exploration. Development variants are
`full`, `generic` (omit specialty), `target` (first excerpt only)
and `single` (disable missing-fact follow-up). Use separate run names.

## Review approved snapshots

Supply a directory with `repos/NAME` Git repositories and `tasks.json`.
The latter maps opaque task IDs to these fields.

| Field | Content |
| --- | --- |
| target, line | Repository-prefixed source path and 1-based line inside a named method |
| repos | Object keyed by repository name, each containing revision (full SHA-1 commit), paths (approved relative files), active (true, false or null) |
| diff | Ordinary change in the starting repository, empty for exploration |
| deployment | Public topology, version bindings and applicable configuration facts |

Use separate names for concurrently deployed versions. Include every approved
source and contract needed to reason about the task. Never include expected
answers, hidden tests, future fixes, counterpart hints, unrelated private
material or credentials. The allowlist cannot judge embedded content. Use
only material approved for transmission to the configured NVIDIA endpoint.
Pi has a fresh home and read-only review mount. Raw model messages and
hidden reasoning are excluded from the ledger. Normalized findings,
source quotes and packets remain sensitive.

## Execute and monitor

```sh
python -m lab.v2 --data private/study freeze pilot --arms pr vanilla v1 v2
python -m lab.v2 --data private/study run pilot --live --seconds 900 --tokens 256000
python -m lab.v2 pause pilot
python -m lab.v2 resume pilot
python -m lab.v2 show pilot
```

Only the run command spends provider quota. The example limits are illustrative.
Set a funded budget before starting. Seconds apply to the invocation and
tokens to the cumulative campaign. The runner reserves a full assignment
before issuing it, including 180 seconds. Provider usage is checked after a
response and can overshoot by an in-flight request. Overruns prevent a valid
comparison. Failed or unmetered work reserves at least the full allowance.
Respect provider retry delays. Three successive rate limits pause the run.
Explicit quota exhaustion stops it. Do not resubmit failed assignments.

Use `TRACE_EXPERIMENTS=1 PORT=8090 python -m dashboard.server` on the existing
trusted TrainTicket LAN dashboard host with its configured checkout. Open **Experiments**
or `/experiments`. This view uses the existing LAN access restrictions and
exposes private excerpts to permitted viewers. Refresh for updates. Export
downloads aggregate metrics. Read per-request accounting in the local rows.
Leave this option disabled on hosts whose viewers cannot see the snapshots.

Pause and cancel take effect between assignments. Resume clears the pause.
Relaunch the same run command if the worker exited. Cancel is final.
The shared provider lock and `private/lab/STOP` are honored. A crashed
assignment remains incomplete with unresolved metering. A changed code
fingerprint requires a new campaign. Recover only from the original locked
checkout. Preserve the original evidence for every attempt.

## Independent confirmation

1. An independent curator supplies ten previously unseen families and the
   280 approved tasks, isolated from development. Keep labels and trusted
   validators on the evaluation side. Check family independence, separate
   owners, multiple consumers, topology, version coexistence and distractors
   manually. Prepare a label map keyed by task ID. Each label includes
   `caseHash`, `family`, `kind` (http, event, other or clean), `labeler` and a
   `witness` containing the trusted check and reproducible outcome.
   Faults require a unique `cause` and `priority`. Cross-repository faults
   require `endpoints` (path and line pairs), `origin` (sender or receiver),
   `intermediate` and `mixed` booleans. Clean cases require `control`
   (twin, cross or local) and twins require `twinOf` naming the cause.
   Digests use the canonical JSON SHA-256 function in `lab.v2.index`.
2. Before tuning, the curator runs
   `python -m lab.v2 --data private/study prepare --labels private/judge/labels.json --development private/v2/development/tasks.json`.
   Archive the seal, task digest, checks, exclusions, rubric and curator
   identity. Reject overlap beyond the exact revisions checked automatically.
   Give the review operator only the tasks, authorized snapshots and seal.
3. After locking a candidate, run
   `python -m lab.v2 --data private/study freeze confirm --seal "$LABEL_SEAL"`.
   Verify the fingerprint and order. All four arms use Pi 1.10.0 and
   NVIDIA Nemotron 3.5 Lightning 30B A3B. The PR arm sees the changed
   repository only. Vanilla gets the full mount. V1 retains the dashboard's
   two-stage trace and assessment, full-read requirement and root search.
   V2 starts with at most ten excerpts. Use the run command with the approved
   confirmation budget. The 1,120 scheduled starts have a combined nominal
   ceiling of 71.68 million tokens. Do not inspect interim answers.
4. After all starts, run `python -m lab.v2 blind confirm`.
   Deliver only `private/v2/confirm/blind.json` and appropriate evidence
   to blinded graders. Keep the arm mapping private. Assess behavior before
   localization. Independently replay every credited trigger and clean case,
   adjudicate unmatched claims and sample misses. A newly discovered failure
   contradicting a clean label requires quarantine.
5. In the protected grading directory, supply `grades.json` keyed by blind
   row digest. Each grade has `hash` equal to its key, `adjudicator`,
   `witness` equal to the canonical digest of the label witness,
   `quarantine` and `claims` keyed by finding ID. For each claim provide
   `cause` (null when unsupported), `reproduced`, `actionable`, optional
   `contradicted` and a common `group` for duplicate unsupported symptoms.
   Provide `audit.json` with independently evidenced boolean attestations
   for sealed, independent, noLeakage, replayed, usageComplete,
   missesAudited and testsPassed. These require real external evidence.
   The scorer cannot supply or certify the grader's independence.
6. From the locked clone with the matching private artifacts, run
   `python -m lab.v2 --data private/study score confirm --evaluator private/judge`.
   The command rechecks citations and revisions, checks the label seal and
   ordering, and regenerates `score.json`. It does not execute supplied scripts.
   Publish only sanitized metrics and approved evidence. Keep the protected
   replay bundle available to authorized auditors.

Apply [all gates](V2-GOAL.md). Keep v1 as default after FAIL or INCONCLUSIVE.
Any new candidate must use a fresh holdout. The separately authorized
1,000-start shadow study across two real systems remains necessary before
a production recommendation.
