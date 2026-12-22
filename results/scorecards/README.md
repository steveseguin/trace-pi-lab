# Shared model scores

Each JSON file here represents one Trace workspace. Trace reads these files when you open **Models → All sources** or run `./trace scores --all`. A checkout can read the shared scores before you build a local index. No provider calls are involved.

## Contribute a result

This directory is public. For a private comparison use **Download scores** and **Import scores** over an approved transfer channel. Do not commit internal model IDs or measurements without permission to publish them.

1. Pull the latest code and use the original review database. Run `./trace --db path/to/review.sqlite scores` to inspect its automatic six-queue reviews, checks and operator decisions. Anonymous manual answers and targeted investigations have separate ledgers.
2. Choose **Models → Share scores → Inspect shared JSON**. Check the model IDs and aggregate measurements for anything private. **Save to checkout** creates or updates one file in this directory. The equivalent CLI command is `./trace --db path/to/review.sqlite scores --publish`.
3. Run `./trace scores --check`. Review the file path printed in step 2. Commit and push just that JSON file when authorized. There is no background Git write or network upload.
4. On other machines, pull and open **Models → All sources**. Use **Sources** to check the source ID, revision and models. The dashboard notices file changes on refresh. Use the individual source selector to inspect one contributor.

Re-publish after more attempts, decisions or control labels. Keep the same database for a continuing series. A normal backup preserves the source ID. Avoid concurrent publishing from separate writable copies. Older copies made before source IDs existed may have independent IDs. Choose one authoritative copy in that case.

## What travels

The `trace-scores/v1` snapshot includes a random workspace ID, revision, UTC date, model IDs, provider, effort and aggregate counts, timing and estimated charges. Inputs, answers, paths, inventory identifiers, per-attempt receipts, notes, endpoints and credentials stay outside it. Only local automated results enter an export. Keep model identifiers suitable for sharing. Aggregate data can still be sensitive.

Trace recomputes rates from summed counts. A newer revision replaces an older revision from the same source. An already loaded snapshot has no additional effect. A conflicting revision is flagged and excluded from the combined view. The local database takes precedence over its own saved copy. Separate databases can cover identical tasks, so use comparable workloads and inspect sample sizes before drawing conclusions.

For an installation without Git, use **Download scores** and **Import scores** as described in the [operator guide](../../docs/DASHBOARD.md#share-results-between-machines). The full **Export summary** file is for local analysis and cannot be imported here.
