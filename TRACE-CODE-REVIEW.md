# Trace code review

17 December 2026

All five findings are fixed. The review covered Trace's dashboard, API, queue, code index and Pi launcher. The tests used temporary source files, in-memory queues, Chrome and scripted model responses. They did not review TrainTicket or contact NVIDIA.

## P2 · Queue only could start a review

With one dialog open, a second tab could start the queue. Clicking **Queue only** in the first tab then added a job to the active run, which could send code to the model unexpectedly.

The [dialog](dashboard/static/app.js#L697) sends the action shown when it opened. The [queue](dashboard/jobs.py#L110) checks that action under the same lock it uses to add jobs. If the queue has started, Trace leaves it unchanged and explains how to join. The [two-tab test](tests/test_browser_sync.py) checks that joining takes a separate, explicit action.

## P2 · The wrong source could appear under a function name

After a server restart, a tab could display a name from the old index alongside source from the new one when a numeric function ID had changed meaning.

The [API](dashboard/server.py#L52) now checks the index version for function, source and report requests, status polls and writes. On a mismatch, the [browser](dashboard/static/app.js#L120) reloads the map with no selection. It never resubmits the old action. [API tests](tests/test_dashboard.py) cover outdated requests. A [browser test](tests/test_browser_sync.py) replaces the index while the tab is open.

## P2 · An incomplete read could count as a clean review

A single line could satisfy the trace step. The assessment then received at most 18,000 bytes, so both steps could miss the last calculation in a long function.

[Trace](dashboard/reviewer.py#L110) checks each line returned by successful Pi reads against the indexed source. The [assessment](dashboard/reviewer.py#L343) gets the complete function or must read it again in full if it exceeds 64,000 bytes. Missing lines fail the job and leave coverage unchanged. [Long-function tests](tests/test_coverage.py) cover truncated, overlapping and failed reads. A [Pi CLI test](tests/test_pi.py) checks that reading only the signature fails.

## P3 · A missing checkout could stall the queue

When the source directory disappeared, Pi setup could exit before the worker cleared its current job. Remaining jobs could stay stuck after the files were restored.

The [launcher](pi_harness.py#L183) reports missing source as a setup error. The [worker](dashboard/jobs.py#L176) records the failure, pauses the queue and releases the job even if a helper exits. [Queue tests](tests/test_dashboard.py) check that the next job can run after recovery without restarting Trace.

## P3 · Spring endpoints could disappear from the map

A method's route could be used twice when its controller lacked a shared path. For example, the map registered `/api/v1/cart/total/api/v1/cart/total` and missed the caller of `/api/v1/cart/total`.

The [indexer](dashboard/indexer.py#L127) now reads the method and enclosing class annotations separately. It checks outgoing calls inside the method body. [Route tests](tests/test_indexer.py) cover method-only mappings, shared prefixes, path variables and several controllers in one file.

## Model selection

An earlier fix removed a saved GLM default that could override the host's choice. [Preference handling](dashboard/static/app.js#L945) remembers explicit user choices. The [Chrome test](tests/test_model_ui.py) checks the header, settings, review dialog, submitted model and a later deliberate switch back to GLM.
