# Operator review, 18 December 2026

## Real source inventory

A local Linux x86-64 run used Apache Flink commit `11f4089a796a250746e1e00a8402ddf50a0a8856`. The checkout was named `flink`. The test selected `--all-source` with no model or contract settings. It read committed files and did not run the application, its build, or any inference.

| Measurement | Observed |
| --- | ---: |
| Selected files | 18,934 |
| Lines, including tests and generated sources | 3,657,381 |
| Excluded Git paths | 9,042 |
| Empty files | 1 |
| Files with parse errors | 7 |
| First index wall time, seconds | 89.4 |
| Peak child resident memory during indexing, MiB | 351.8 |
| Campaign preparation wall time, seconds | 10.6 |
| Source regions per pass | 40,580 |
| Proposed cross-repository links | 0 |
| Pending assignments across the three passes | 121,740 |
| Answered assignments | 0 |

The operator opened Coverage in Chromium, searched for Maven archetype templates and exported the full list. The export matched the database for all 9,042 excluded paths and seven parse errors. The parse errors were six Java template files and `docs/assets/search-data.js`. Each had source assignments in all three passes. The operator audited all six queues, then paged forward and back through the assignment ledger.

To repeat, use a fresh installation and the pinned checkout. Keep the private database and exported paths on the review computer.

```sh
./setup.sh --manual /path/to/flink --all-source
./trace init
./trace campaign
./trace serve
```

Open **Coverage → Inspect excluded files and parse failures**, then **Audit coverage**. Use **Results → All assignments** to check pagination.

## Scheduler and service checks

The concurrency exercise used 270 temporary Java repositories, scripted replies, four batches and a cap of 32 workers. It completed 810 assignments with 62 planned length retries. All 872 receipts and reported token totals reconciled. This measures queue bookkeeping. It does not establish throughput for a particular model endpoint.

Run the regressions from a configured checkout with the test dependencies installed. Browser tests need Playwright and a local Chrome installation or a Playwright browser selected with `TRACE_TEST_BROWSER=chromium` or `TRACE_TEST_BROWSER=webkit`.

```sh
.venv/bin/python -m unittest -v tests.test_inventory_edges tests.test_monitor tests.test_operator_scheduling tests.test_operator_live tests.test_operator_browser
.venv/bin/python scripts/check_first_run.py /path/to/extracted-kit
```

The live worker test uses Pi and a synthetic streaming service on loopback. The browser tests cover settings, launch confirmation, polling, pause, source details, export and recovery from failed requests. The kit test uses a clean home directory, paths with spaces, a new single-repository inventory and a narrow browser viewport.

The single real checkout cannot measure cross-repository recall. These checks establish no model accuracy, enterprise qualification or production cost.
