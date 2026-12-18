# Auditing a large functional review backlog

Use the existing alert queue to measure review cost and how often a proposed defect holds up. Use a separate draw of decisions marked clean to check for missed defects. Neither sample tells you what happens in untouched code.

## Choose the unit before counting

- Keep every emitted P3 occurrence, including repeated alerts for a single cause. Freeze the original backlog before any filtering by confidence, team, model or ease of reproduction. If the source already merges alerts, record that and interpret the result as a ticket audit.
- Record the revision set, deployed versions, review policy, exclusions, model profile, tokens and what the reported coverage measures. Keep separate counts for executable lines, services, contracts exercised end to end and critical user journeys. Three percent of files and three percent of journeys can cover very different risks.
- Choose the sample size before opening alerts. For 3,000 P3 rows, 360 random rows with 180 confirmations give an exact 95% interval of 1,351–1,649 confirmed **rows**. A smaller pilot of 60 helps estimate effort. At five minutes per reviewer per row, two reviews take 10 person-hours for 60 or 60 person-hours for 360. Run a separately frozen main audit if you tune the process on a pilot.
- Investigate suspected urgent failures immediately in parallel. Keep targeted escalations separate from the random sample. Keep randomly selected escalations in the sample.

## Run inside the enterprise

The standalone `backlog.py` uses Python 3.12 and only the standard library. From a source checkout use `python3 lab/enterprise/backlog.py`. In the installed offline kit use `./trace backlog`. No model calls, database, source upload or network connection are required.

Use one immutable current live Trace report per audit or export a JSON array of local references from any tool. Each row needs a unique string ID per **occurrence** and either a priority or a clean verdict. A minimal example follows.

```json
[
  {"id":"occurrence-41","priority":"P3"},
  {"id":"occurrence-42","priority":"P3"},
  {"id":"start-91","verdict":"clean"}
]
```

A reference-only export keeps source and titles in the local review system. Freeze the evidence separately since changes behind an ID cannot be detected. For a Trace report, verify the run against the current inventory before exporting. The stored current flag records export time only. Candidates with a bug verdict enter the priority counts. Withheld findings, uncertain decisions, interrupted attempts and memory skips never count as clean reviews. Trace references use zero-based array positions. To pool multiple runs, export a single reference list with run-qualified IDs and retain all original reports.

For a full-size queue and at least 100 completed clean decisions, use the following commands. Adjust sizes to available populations. Never fill a quota by repeating rows.

```sh
umask 077
python3 backlog.py draw private/export.json private/p3 --size 360
python3 backlog.py draw private/export.json private/quiet --cohort clean --size 100
```

Save each printed commitment with a trusted evaluator before review. The default seed is random. A fixed `--seed` reproduces the sample on the same input. Each draw requires a fresh directory. Keep `manifest.json` with the coordinator. It maps opaque keys to local references. Only give reviewers their respective `first.json` or `second.json` and the necessary local evidence under those keys. Remove model identity, original priority, ranking, previous verdicts and tickets from review packets. The coordinator handles this masking. A hash cannot prevent a coordinator from redrawing or rewriting all files.

## Establish the outcome

Two reviewers work independently. Each sets a distinct top-level `reviewer` identifier and fills every selected key in `grades`. Record total person-minutes including reproduction and failed attempts. Record an evidence reference to the local test, trace or contract. Use the site's severity rubric and an independently maintained cause registry. Agree how keys are assigned before review, e.g. by broken contract, owning implementation and required fix. Avoid matching by title or line alone.

| Outcome | P3 alert | Clean decision |
|---|---|---|
| confirmed | The reported failure is reproducible under the deployed contract | An independent test reproduces a missed failure within the sampled scope |
| rejected | A counterexample, active guard or documented rule refutes the claim | The predefined checks completed without demonstrating a failure |
| uncertain | Missing version, rule or evidence prevents a decision | Coverage is insufficient to judge |
| pending | Work remains | Work remains |

For a confirmed row, supply one cause key, true severity P1–P4 and a Boolean `actionable`. Mark actionable when a concrete correction is warranted and owned. For a clean start with several misses, record the highest-impact cause, breaking ties by stable cause ID. Preserve any other defects separately. A clean decision is counted once. An example completed grade follows.

```json
{"outcome":"confirmed","minutes":8,"evidence":"local-test-16","cause":"invoice-rounding","severity":"P2","actionable":true}
```

Then score both draws locally.

```sh
python3 backlog.py score private/export.json private/p3
python3 backlog.py score private/export.json private/quiet
```

Compare the printed commitments with the saved originals. The scorer checks the draw, both grading sheets and consistent cause classifications. It cannot prove reviewer independence, test execution or evidence quality. Preserve original sheets when reconciling disputed classifications. Differing grades, pending work and uncertainty remain unresolved. Their time is included. No row is replaced.

## Interpret the result

- Divide `confirmedAlertTotal95` endpoints by `populationRows` for the interval on alert precision. The scorer inverts hypergeometric tails for a simple random draw without replacement. It allows unresolved rows to take either outcome. The interval covers sampling uncertainty with correct labels. It does not cover misgrading or biased exports.
- `refutedAlerts` measures wasted alerts. The share refuted among alerts is different from false positives among known clean cases. `missedStartTotal95` estimates clean decisions with a demonstrable missed failure under the audit procedure. It cannot establish recall without independent ground truth.
- `observedCauses`, `repeatedCauseRows`, `observedActionableCauses` and `minutesPerObservedActionableCause` describe only the sample. Large duplicate groups are easier to sample than isolated causes. Never multiply the distinct count by the inverse sample fraction. Review `upgradedP1P2Alerts` and `missedP1P2Starts` individually.
- AUDITED means complete agreement on this draw. It is separate from enterprise qualification. INCONCLUSIVE indicates unresolved rows. A zero count in a small sample cannot establish zero risk.

## Decide which model earns more work

Freeze separate unseen service families for an equal-budget comparison. Keep related producers and consumers together. Give each model the same deployed snapshots, access and time ceiling with its profile tuned on disjoint families. Include two tracks. In one, supply the same starting locations. In the other, supply only inventory and measure autonomous discovery. Hold back historical reproductions and fixed versions until grading.

Compare Nemotron alone, Luna alone, and a prespecified escalation policy that invokes a stronger model only for missing contract evidence or conflicting behavioral calculations. Include Terra as a standalone comparator on the same held-out workflows. Randomly audit some non-escalated decisions to measure routing misses. Merge the union of independently verified causes across arms and retain each arm's provenance. Count causes found only by each model, including those missed by Luna. A Luna-only backlog cannot measure those.

Rank policies by unique verified P1/P2 causes per million total tokens and per engineer-hour. Charge setup, retrieval, retries, escalation and review time. Report actionable P3 causes and repeat burden separately. Compare paired differences across independent service families and report uncertainty. Increase worker concurrency only while the verified yield improves and the inflow of alerts stays within measured review capacity. Keep the original transfer gates and blind installation requirements intact.
