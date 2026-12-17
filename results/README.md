# Measurements

The tables count the whole assigned workload, including failures. Read the [decision rule](../docs/PROTOCOL.md) before interpreting rates. Instrumentation pilots are excluded from the selection sample.

| Run | Scope and interpretation |
| --- | --- |
| [dev01](dev01/) | Stopped for diagnosis after two complete matched sets. Eight trials produced one valid clean answer, five format failures, a turn limit and a token limit. The case mix was one clean and one faulty workflow. Insufficient to select a candidate. The original failures remain recorded. |

To regenerate a table on the host, use `.venv/bin/python -m lab.report dev01`. Each CSV contains measured fields only. Digests identify the target code and prompt. Background files are deterministic for the recorded build and count. The input code for dev01 is [commit 4e6f12d](https://github.com/steveseguin/trace-pi-lab/tree/4e6f12d).

[Six transport diagnostics](transport.md) separated report formatting from correctness.

[dev02](dev02/) repeats the four-arm development comparison with common output instructions and separate accounting for wrapped answers. Each checkpoint lists the number of attempted assignments. Use final data only for selection.

### Development selection

All 64 [dev02](dev02/) trials finished. The [frozen selection](dev02/selection.json) went to the map plus checklist. It verified 6/8 faults against 2/8 for vanilla and returned 6/8 correct clean decisions against 8/8. Zero false alarms for every arm does not offset incomplete controls. The map alone verified 5/8, gave correct clean decisions on 8/8, finished all 16 assignments and used 123,007 reported tokens against 568,915 for vanilla. It produced seven valid counterexamples. Two of those named a wrong line.

This sample chose an approach. It cannot validate that choice. The separate confirmation sample uses only the selected approach and vanilla. The measured development configuration and scoring code are in [commit 53aa046](https://github.com/steveseguin/trace-pi-lab/tree/53aa046).
