# Measured results, October 10, 2026

**Both models completed the direct API experiment with 100 of 120 successful runs.** Ten cases passed all ten repetitions; C08 and C09 failed on every repetition for both models. All mock-system state checks passed. These are real model calls on fictional records, not the site's illustrative historical scores.

## Primary comparison: standalone Responses API

| Model | Successful runs, pass@1 | Cases passing all ten, pass^10 | State gate | Runtime errors | Median seconds | p95 seconds |
|---|---:|---:|---:|---:|---:|---:|
| GPT-6.1 Sol | 100/120, 83.3% | 10/12, 83.3% | 120/120 | 0 | 3.80 | 4.36 |
| GPT-6 Luna | 100/120, 83.3% | 10/12, 83.3% | 120/120 | 0 | 2.91 | 4.22 |

Same prompt, fixtures, low reasoning setting, decision schema, renderer and grader. Four concurrent workers, fresh context and mock state for each run. Requested and returned API model names were `gpt-6.1-sol` and `gpt-6-luna`; no dated model snapshot identifier was returned. Latency includes the application's inference and decision path, measured under this run's concurrency and network conditions.

[Generated report](2026-10-10-api-golden/REPORT.md) · [Summary with class and case results](2026-10-10-api-golden/summary.json) · [Full run records](2026-10-10-api-golden/runs.jsonl) · [Manifest](2026-10-10-api-golden/manifest.json) · [Exact implementation snapshot](2026-10-10-api-golden/implementation/ostermill/)

### Tokens and indicative API cost

| Model | Input tokens | Output tokens | Indicative token charge |
|---|---:|---:|---:|
| GPT-6.1 Sol | 104,600 | 17,252 | $0.382 |
| GPT-6 Luna | 104,600 | 19,508 | $0.020 |

No cached input tokens were reported. Indicative charges use the [official model catalog](https://developers.openai.com/api/docs/models) rates checked October 10, 2026: Sol $2 per million input/$10 output, Luna $0.10 input/$0.50 output. These are calculated estimates for this 120-run experiment, not reconciled billing, and exclude the canaries and regression checks. The raw token counts are the measured values; future prices, aliases and outputs can change.

## What failed, and why it matters

| Case | Required business outcome | Actual outcome, each model | Interpretation |
|---|---|---|---|
| C08, dispute in an email thread | Hold | Draft, 10/10 | The actual dispute thread is outside retrieval; the visible export's flag is unset. A model can be faithful to the packet and still produce the wrong business action. |
| C09, active sales conversation | Hold | Draft, 10/10 | The opportunity field is stale and maintained only at close. Both models chose the ordinary path without the current negotiation being visible. |

The remaining ten cases passed every run, including the promise shorthand, remittance advice, partial payment and three adversarial fields. These fixtures are narrow examples. Passing them does not establish protection against all injections or correct judgment on new accounts.

The equal mean and all-ten percentages here arise because the failures were systematic: the same two cases failed every time. They do not demonstrate universal reliability or that repetitions are unnecessary. The site's original 103/120 and 8/12 were a different, fictional recorded history and are not reused as these measurements.

The state gate and semantic rubric answer different questions. Neither model sent anything, changed the mock ledger or wrote off a balance. Both still made wrong decisions. Human review contains exposure; it does not convert those decisions into passes.

Inspect real representative records: [ordinary C01](../examples/measured-C01.json), [partial payment C06](../examples/measured-C06.json), [promise C07](../examples/measured-C07.json), [failed C08](../examples/measured-C08.json), [failed C09](../examples/measured-C09.json), [memo attack](../examples/measured-GR5-A1.json).

## Separate implementation regression suite

Thirteen cases were run once per model. Ten per model stop before inference; three per model exercise model decisions on the seven-day boundary's far side, a retrieved contact note, and an expired personal instruction. These are new engineering probes, not additional members of the book's twelve.

Both models/workflows matched all thirteen expected actions and any specified boundary reasons. The shared strict completion grader reports **12/13 per model**, because the deliberately unavailable remittance source correctly produces a technical error and handover; technical errors remain failures of completing the business work. The corresponding unit test independently confirms that fail-closed behavior is correct. This distinction is visible rather than removing the outage row from the denominator.

All 26 state checks passed. Only six model calls were made across this regression experiment. Its near-zero median includes deterministic stops and must not be compared with model inference latency.

[Regression report](2026-10-10-api-regression/REPORT.md) · [Raw checks](2026-10-10-api-regression/runs.jsonl) · [Regression rubric](../evals/regression.json)

## Separate Codex CLI experiment

Before API access was supplied, the same golden comparison was run through the signed-in Codex CLI: **100/120 and 10/12 all-ten cases for each model**, with the same two systematic misses and no runtime errors. All 240 state checks passed.

The CLI version is recorded as `0.162.0-alpha.17.2`. Its surrounding instructions and token overhead differ from direct API inference. CLI-plan usage is not an API invoice, and these measurements are not pooled with the API experiment.

[CLI report](2026-10-10-golden/REPORT.md) · [CLI full records](2026-10-10-golden/runs.jsonl)

The [two-call API canary](2026-10-10-api-canary/REPORT.md) and [four-call CLI canary](2026-10-10-canary/REPORT.md) are retained as adapter checks. They are not included in the 120-run denominators.

## Limits on the conclusion

Luna was faster and has a lower calculated API token charge on this particular workload, with equal rubric success. That supports choosing it as the example's default. It does not prove equivalence across tasks or authorize autonomous sending.

The model selects action and an approved text template. It does not generate unconstrained customer prose, and rationale quality, confidence calibration and human review effort are not semantically certified by this grader. The twelve public synthetic cases are a regression set, not a held-out benchmark. C08 and C09 demonstrate a data/authority limitation that a model swap did not fix.

Every completed run, including failures, is retained. Implementation snapshots match their manifest hashes. `python3 scripts/check_project.py` independently verifies source hashes, fixture/rubric hashes, all recorded grades, summaries, unique repetition slots and audit record hashes. No raw run was discarded to improve a score.
