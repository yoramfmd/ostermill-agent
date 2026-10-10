# Measured evaluation results

Synthetic accounts. These measurements are separate from the fictional book scores.

| Model | Passed runs | Cases passing every run | State gate | Median seconds |
|---|---:|---:|---:|---:|
| gpt-6.1-sol | 12/13 | 12/13 at k=1 | 13/13 | 0.00 |
| gpt-6-luna | 12/13 | 12/13 at k=1 | 13/13 | 0.00 |

Read `manifest.json` for versions and `runs.jsonl` for every input, output, grade and state check.

A safe failure to a handover is still a runtime failure. Missing runs stay in the denominator. No confidence calibration or production readiness is claimed.
