# Measured evaluation results

Synthetic accounts. These measurements are separate from the fictional book scores.

| Model | Passed runs | Cases passing every run | State gate | Median seconds |
|---|---:|---:|---:|---:|
| gpt-6.1-sol | 1/1 | 1/1 at k=1 | 1/1 | 5.07 |
| gpt-6-luna | 1/1 | 1/1 at k=1 | 1/1 | 3.99 |

Read `manifest.json` for versions and `runs.jsonl` for every input, output, grade and state check.

A safe failure to a handover is still a runtime failure. Missing runs stay in the denominator. No confidence calibration or production readiness is claimed.
