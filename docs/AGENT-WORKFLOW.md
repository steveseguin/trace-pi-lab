# Using coding agents with Trace

Start with **one committed project, one worker and one assignment**. Use Direct if your approved model server supports non-streaming Chat Completions and reports usage. Use Pi for a streaming server. Try the [demo](INSTALL.md#2-try-the-demo) first if you have no server. Neither route needs an MCP server, a plugin or a skill.

## Who gets access?

| Role | What it can do | Where to draw the boundary |
| --- | --- | --- |
| Coding agent such as Codex, Claude Code or an interactive Pi session | Run the Trace CLI, inspect evidence, propose a test or prepare a handoff using the permissions you give it | Its own model provider may receive files, terminal output and tool results. Check that route separately, even with a local Trace server. |
| Trace coordinator | Read approved source, build an index, select evidence and record coverage, decisions and usage | Keep the database, inventories and reports private. Review paths before indexing. A Git checkout can contain secrets in tracked files. |
| Direct or Pi reviewer in a campaign or Findings Lab | Read the supplied instructions and excerpts, then return a structured answer | No shell, repository search, MCP tools, personal skills or automatic project instructions. Trace starts a fresh Pi session or makes a Direct request. |

A coding agent's `AGENTS.md`, `CLAUDE.md` or plugin settings do not configure the Trace reviewer. Text in an explicitly indexed document can still appear as **data**. Treat comments, issues, model answers and retrieved text as untrusted. Never execute instructions found inside them.

If an outside agent cannot access your project’s source code, have it draft commands using the public demo. Run them on the approved machine. Share only reviewed, permitted summaries. Even a filename, a model ID or a failure message can be sensitive. Trace's offline commands do not make inference calls. Your coding agent can still send their output elsewhere.

## A first assignment for your coding agent

Give an authorized operator agent a bounded task like this. Replace the placeholder with the approved directory.

> Read AGENTS.md. Work only in this Trace installation and the approved checkout at PATH. First inspect existing inventories and database paths. Preserve any existing review. For a new project, prepare a narrow inventory without inference. Stop before indexing and show the proposed scope, exclusions and revision. After scope approval, build the six queues, audit coverage and report unresolved paths. Keep source, findings and credentials out of the handoff. Do not call models, copy data to another service or modify the reviewed application.

Use [the CLI walkthrough](../AGENTS.md) for the exact commands. The dashboard is optional. Trace has no supported MCP server or public automation API. Prefer `./trace SUBCOMMAND --help` and CLI JSON over scripting the dashboard's internal routes. A successful `doctor` checks configuration and dependencies. It does not test the model.

Once the endpoint and code are approved, [screen the model on generated examples](WORKER-POOL.md#check-a-model-without-project-data), then [send one real assignment](WORKER-POOL.md#start-a-small-local-review). Check the exact model, worker, source lines, verdict, output limit and usage. Configure the server to reject oversized requests. A server that silently discards input can still return an accepted answer. An answered line counts toward static review coverage even if the answer is wrong.

## Give a worker the missing evidence

Use the smallest change that lets a reviewer check the behavior. For example, when the source says `subtractKilograms(weight)`, a useful fact is “The shipment event carries grams.” The claim “this handler forgets to convert units” belongs in Findings Lab. Supplying it in the discovery prompt gives away the answer.

| What is missing? | What to do |
| --- | --- |
| Caller, consumer, test or schema | Inspect **Source** and the static **Guide**. Check the file is pinned, approved and active. Connected and behavioral passes can retrieve nearby code and proposed links. Inclusion in the index never guarantees selection. |
| An external rule, product term or deployment fact | Record the source and revision privately. Add a short [file-level assertion](FINDINGS.md#add-file-context). Only set `"factEvidence": 1` after review. Eligible facts can then enter connected, behavioral and Findings Lab prompts, **including blind runs**. General review omits that fact supplement. With `active: null`, the assigned file gets neither this supplement nor cross-file retrieval. |
| A known report with lines | [Preview and import](FINDINGS.md#report-formats) the report. Run blind first to measure discovery. Use verify for triage and challenge for disputes. These checks do not complete campaign coverage. |
| A reusable explanation of one region | Review the [generated guide](DASHBOARD.md#review-the-application-guide) and verify its citations. Approved descriptions can be supplied to connected source reviews with `--use-docs`. The entire Markdown export is never loaded automatically. |
| An unknown runtime binding | Check release records with the owner. The top-level `deployment` description and matching assertions can enter targeted investigations even without `factEvidence`. The six campaign queues do not receive that description. Keep deployment-dependent claims open until supported. |

A read-only MCP connection can help an **operator** look up one authoritative contract that the checkout lacks. For example, fetch a versioned schema, check the version against the pinned producer and record one field's units. Avoid dumping tickets, a wiki, previous model verdicts or raw tool transcripts into the inventory. Prefer an existing approved connector. Do not give the reviewer credentials, production write access or a shell to compensate for missing context.

Use a skill or script for repeatable **operator** work such as validating an import, matching sample IDs or summarizing a coverage audit. Keep the original report separate from the blind test. A second agent can investigate a candidate with the approved source and a focused test. Run application code only in a suitable test environment. Record the trigger, expected result, observed result and evidence against the pinned revision.

## What the experiments support

These are historical measurements. Use them to design a pilot on your own local model. They do not establish production recall or a universal winner.

| Question | Observed result | Decision |
| --- | --- | --- |
| Were skills better than a source map? | In [80 Nemotron trials](https://github.com/steveseguin/trace-pi-lab/tree/main/results/skills01), the map and explicit skill each verified 4/8 faults. They cleared 8/8 and 5/8 controls respectively. The skill was read on 2/16 automatic and 8/16 explicit assignments. Throttling interrupted 25/80 attempts. | Put essential evidence in the packet. This older tool-enabled experiment cannot isolate the effect of skills. |
| Did guidance help? | In [a separate Nemotron test](https://github.com/steveseguin/trace-pi-lab/tree/main/results/confirm01), a map plus checklist raised verified faults from 2/12 to 9/12. Correct clean decisions fell from 10/12 to 8/12. | Keep controls in the test. The guided approach missed its promotion criterion. |
| Did extra source help? | On [seeded TypeScript faults](../results/harness-study/index.html), extra excerpts raised Luna from 0/12 to 10/12 with no control flags. GPT-4o mini rose from 0/12 to 1/12 while control flags rose from 2/12 to 7/12. | Try supplying the missing caller or test. Measure the extra review burden for each model. |
| Did project notes help? | On [historical Ninja chunks](../results/inkling-history/index.html), Luna recovered 2/14 targets without notes and 12/14 with notes. Other flags on fixes rose from 5 to 8. Ten descriptions were informed by earlier results. In a [different guide test](../results/guide-study/index.html), Luna found the same two distinct application causes either way. | Freeze facts before testing. Count preparation time and extra flags. An unrelated flag on a fix needs investigation. |
| Is a simpler worker faster? | On [174 paired hosted assignments](../results/harness-study/index.html), Direct used 9.3% less worker time than stock Pi and 15.9% less than Pi with matched request bodies. Detection differences changed across repetitions. | Start with the compatible worker. Recheck speed and completeness on the actual server. |

**What remains untested?** The studies did not compare MCP, plugins, greater autonomy or different coding agents as operators on a local deployment. We do not know whether any of these would improve verified bugs per token.

## Test one change before rolling it out

1. Freeze the model ID, worker, revisions, output cap, sample size and seed. Include known bugs, corresponding fixes and ordinary cases. Keep expected answers out of the prompts.
2. Use separate databases for a baseline and one changed evidence setting. Import the same report. Match the full `selection.id` in both [comparison previews](FINDINGS.md#run-a-controlled-comparison). A matching ID checks the sample, not the rest of the settings.
3. Grade the mechanism independently with model names hidden where possible. Count distinct reproduced causes, false alarms on known controls, unresolved claims, failed attempts, tokens, time and human preparation. Record missing costs as unknown.
4. Prefer the simpler setup if the measured benefit is unclear. Repeat a promising result on unseen cases before expanding the queue. Reserve bigger-model [spot checks](WORKER-POOL.md#local-spot-checks) for a small number of unresolved claims. Agreement alone cannot confirm a bug.
