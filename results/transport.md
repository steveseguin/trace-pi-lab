# Report transport diagnostics

These six one-off checks followed [the first two blocks](dev01/). They used the same map plus guide on a faulty Checkout scenario and a correct Calendar scenario. Pi could choose its own inputs. Trials were sequential, in the order below. They are excluded from both selection and confirmation.

| Workflow | Intervention | Seconds | Outcome |
| --- | --- | ---: | --- |
| Checkout | 1,024 reasoning budget | 37.5 | Exact JSON and a verified defect |
| Checkout | Requested thinking off and temperature 0.2 | 56.5 | Output length limit |
| Checkout | Budget plus request for a short JSON final line | 12.5 | Valid JSON, claimed bug failed witness and location |
| Calendar | 1,024 reasoning budget | 47.8 | Exact JSON and correct clean answer |
| Calendar | Requested thinking off and temperature 0.2 | 15.8 | One valid clean verdict surrounded by text |
| Calendar | Budget plus request for a short JSON final line | 30.0 | Exact JSON and correct clean answer |

Two runs exposed an event-reader cleanup exception after the end event. The runner now terminates the process, drains the reader thread and closes the pipe in that order. Recorded diagnostic outcomes carry no statistical weight.

**Implication.** Formatting and semantic correctness can fail independently. We cannot recover the five previous format failures because those raw answers were discarded. The short suffix and richer transport measurements are common to all arms in the next sample. This small check cannot tell us whether disabling thinking helps. [NVIDIA's upstream notes](https://github.com/NVIDIA-AI-Blueprints/nemotron-voice-agent/blob/main/docs/06-troubleshooting.md) describe extraneous tool-selection text in a different deployment with thinking disabled.
