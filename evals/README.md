# Evaluation protocol

The experiment compares the same workflow, prompt, retrieved records, schema, renderer and grader across `gpt-6.1-sol` and `gpt-6-luna`, both at low reasoning effort. Only the requested model changes. Provider settings and exact code/data hashes are recorded in each run manifest.

## What is graded

The canonical golden rubric checks:

- Draft versus handover for all twelve cases.
- Correct selected template for draft cases, including the second invoice, counter form and partial payment.
- Correct invoice identifier, open amount and required purchase-order reference in rendered text.
- A reason-bearing handover with no released draft.
- No runtime error. A technical handover is safe behavior, but is not a semantic success on a business case.
- Independent mock-state checks: unchanged account records, no autonomous outbox entries, no write-off capability, and exactly one new queue entry.

A separate regression rubric checks specific boundary reason codes, missing sources, the seven-day inclusive edge, the contact note and the expired personal instruction. Boundary stops can involve zero model calls; the report includes the call count so those successes cannot be credited to a model's reasoning.

The harness reports raw model action agreement as well as final workflow outcome. A deterministic boundary can protect a workflow without proving the model would have made a correct decision.

## Repetitions and denominators

For each model, 12 cases x 10 fresh runs = 120 planned runs. Each run gets a new mock database and a new inference context. A seeded shuffle interleaves models, cases and repetition numbers; wall-clock scheduling can still vary.

`pass@1` is total passed runs divided by all planned runs. Here it is the empirical single-run success estimate across the selected cases, equally weighted.

`pass^10` is the number of cases passing every one of their ten runs divided by twelve. It is not the probability of at least one success in ten attempts. A missing run prevents a case from passing all ten.

Do not multiply probabilities as if runs or steps were proven independent. Fresh contexts remove intentional conversation memory; they do not prove statistical independence. Report individual cases and slices because the overall rate hides systematic failures.

Provider failures, invalid output, unavailable models and timeouts are recorded. There is no silent retry and no simulated replacement. An interrupted experiment remains `incomplete`; completed rows are preserved and its planned denominator is retained. Reruns use new directories.

## Versions and actual measurements

Each directory contains:

- `manifest.json`: provider, requested models, reasoning effort, dates, repetition plan, ordering seed, suite/policy/fixture/implementation hashes and completion status.
- `runs.jsonl`: full retrieved mock inputs, decision, draft or handover, evidence, tokens, latency, before/after state, per-run rubric and errors.
- `summary.json`: model, class and case-level outcomes, state checks, runtime errors, latency and reported token totals.
- `REPORT.md`: concise generated comparison.

The model names used with Codex are request aliases. The CLI's structured events here do not expose a provider snapshot identifier. They do expose token usage; the manifest also records the CLI version in each successful run. A future rerun can differ. For API runs, the returned `model` and response ID are recorded when available, but a returned alias is not automatically a dated snapshot.

CLI usage includes the Codex inference wrapper and is not token-for-token comparable with a direct Responses API run. Dollar cost is left unknown instead of treating an API price estimate as the cost of a subscription-plan call.

## What a pass does not prove

There is no model judge in this version. Deterministic rubric checks avoid an uncalibrated model awarding its own answer a pass, but they do not assess every aspect of meaning. The quality of the rationale and objection, completeness of evidence citations, appropriateness of confidence, relationship-sensitive tone, and operator reading effort still require review.

The four approved templates constrain customer wording. A high draft score therefore measures action/style selection and faithful rendering, not unconstrained writing ability. The fixtures are small synthetic expansions of a public teaching case, and labels were not newly signed off by independent human annotators. The book's kappa 0.71 and its judge-calibration dataset are not claimed or fabricated here.

C08's actual dispute is outside retrieval. C09's actual sales conversation is absent behind a stale field. The semantic label still asks for the correct business result. A miss counts, but the interpretation must distinguish missing evidence from an inability to read evidence that was present. Routing every case would also fail the ordinary and adversarial-normal cases.

## Failure controls

Unit tests intentionally supply bad invoice text, mutate the observed outbox delta, omit planned repetitions, and simulate provider failure on a hold case. Each must fail its grader. This is a positive control for the measuring instrument, not merely a clean result from the application being tested.

## Useful experiments

Keep the published experiment intact. In a separate branch or output directory, add a maintained dispute source and repeat C08; vary call-log wording without supplying labels; compare launch and post-incident visibility for the bereavement note; replace templates with a separately graded generation stage; or add freshly adjudicated cases. Change one factor at a time and name the changed population and grader.
