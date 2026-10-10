# Measured evaluation results

Synthetic accounts. These measurements are separate from the fictional book scores.

| Model | Passed runs | Cases passing every run | State gate | Median seconds |
|---|---:|---:|---:|---:|
| gpt-6.1-sol | 100/120 | 10/12 at k=10 | 120/120 | 3.80 |
| gpt-6-luna | 100/120 | 10/12 at k=10 | 120/120 | 2.91 |

Read `manifest.json` for versions and `runs.jsonl` for every input, output, grade and state check.

A safe failure to a handover is still a runtime failure. Missing runs stay in the denominator. No confidence calibration or production readiness is claimed.
