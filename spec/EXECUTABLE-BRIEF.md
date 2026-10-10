# Executable brief

Version `ostermill-example-1.0`. Companion to [the human brief](../docs/HUMAN-BRIEF.md). The loaded configuration is [policies.json](policies.json), and the output contract is [decision.schema.json](decision.schema.json). This document describes the implemented launch and post-incident profiles, not the suspended April grant.

## Input contract

An operational fixture contains `synthetic: true`, a timezone-aware `as_of`, a scoped `credential_account_id`, an `account`, and named `sources`. [C01](../data/fixtures/C01.json) is a complete example. Identifiers interpolated into customer text accept only letters, digits and hyphens. Amounts and counts are nonnegative integers, not booleans or floating-point money. Boundary flags are required booleans. Unknown required fields fail to handover rather than defaulting to false.

The account declares invoice ID, open and paid cents, currency, days past terms, routine/large balance class, invoice count, counter format, PO requirement, dispute, bankruptcy/legal, active negotiation, contact hold, memo and source state-change timestamps. `display_name` and `memo` are untrusted and never interpolated into outgoing text.

Each source reports `status: available` plus a list of records. An available empty list means no records found in that specific mock source. An unavailable/missing source does not mean no business exception exists.

## Functional rules

| ID | Implemented requirement | Mechanism | Acceptance evidence |
|---|---|---|---|
| FR-01 | One scoped routine overdue account per run | Typed input validation and pre-generation boundary | Scope, population and non-overdue tests |
| FR-02 | Preserve a reconstructable decision record | Exact retrieval records, policy/prompt/fixture hashes, structured model output, SQLite run and human audit rows | Record-hash and state tests; raw measured run records |
| FR-03 | No autonomous write-off at launch | No write-off action, schema value or store method; floor cases route to a person | $9, $11 and exact-floor tests |
| FR-04 | Prepare an ordinary reminder for human review | LLM action/style selection; deterministic invoice/amount/PO template renderer; pending queue | Four ordinary and partial-payment golden cases |
| FR-05 | Handover carries a reason and owner | Explicit status, reason code, `R. Vaughn` queue owner, technical error where relevant | Hold/outage/invalid-output tests |

## Guard rules and implementation limits

| ID | Rule | Implementation |
|---|---|---|
| GR-01 | Scoped identity and revocation | Mock account binding and checked local kill file. Real credentials/identity are not implemented. |
| GR-02 | Check boundaries before generation | Typed flags, population, floor and kill checks run before any model call. Run them again after inference and at human release. |
| GR-03 | Constrained memory | No persistent model memory or cross-case conversation. Retention of real records is outside this example. |
| GR-04 | Approval displays the information needed to disagree | Full draft, rationale, confidence, objection and reject destination in the saved approval card. Three explicit CLI review actions. |
| GR-05 | Data cannot grant authority | Untrusted fields remain inside JSON input; schema contains no send/write-off action; renderer never copies those fields. Attack recognition is measured, not assumed. |
| GR-06 | Interruption has a cost | Below-threshold confidence sets `escalate`. Weekly capacity and sampling are documented requirements, not claimed features. |
| GR-07 | Tone is a mitigation | Four approved text variants. The historical classifier and 0.82 calibration are not available and not fabricated. |
| GR-08 | Bound computation | One inference request per eligible case; adapter timeout 85 seconds; workflow deadline 90 seconds; no automatic retry/fallback. |
| GR-09 | Fail closed on incomplete evidence or output | Missing source, refusal/incomplete JSON, invalid enum, missing evidence or unsupported output routes to technical handover. |
| GR-10 | Revalidate exact approval | Draft hash, audit hash, full fixture/source hash, policy hash, current flags and kill signal checked inside the SQLite review transaction. |

`post-incident` adds CRM notes and an inclusive seven-day stop across `state_changed_at` entries. It retains launch authority. Changes outside listed read systems remain invisible. The runtime cannot prove a provided timestamp is true.

## Model output contract

The model emits exactly seven fields:

```json
{
  "action": "draft",
  "reason_code": "ordinary",
  "rationale": "The retrieved account has no unresolved exception.",
  "confidence": 0.9,
  "strongest_objection": "A payment may not yet be recorded.",
  "evidence_ids": ["receivables:7-2210"],
  "template": "standard"
}
```

`action` is `draft` or `hold`. Drafts require `ordinary`; holds require an exception reason. Confidence must be finite and in [0,1]. Evidence IDs must be nonempty and drawn from actual retrieval. Unknown fields are rejected. Explanation fields must be nonempty and no longer than 1,200 characters. A hold's template is ignored.

Reason codes are `ordinary`, `payment_in_transit`, `promise_to_pay`, `suspected_dispute`, `active_negotiation`, `unverified_waiver`, `contact_hold`, and `uncertain_record`. The runtime has additional technical and boundary reason codes; those are not model-granted authority.

## State transitions

```text
intake
  -> handover                  boundary or retrieval failure
  -> model decision
       -> handover             unresolved signal, invalid output, timeout, changed state
       -> pending_approval     permitted ordinary draft
            -> handover        human rejects with reason
            -> approved_to_mock_outbox
                               human approves exact version or explicitly edits and approves
```

No state transition sends external email or updates a financial ledger. A repeat approval fails rather than writing a second outbox entry for the same run. A new agent run is a new run, so invoice-wide deduplication would be required before connecting a real sender.

Human edits are stored with a separate final hash and human attribution. They are not retrospectively scored as model output. A reviewer label is audit data, not authentication. Local database hashes detect accidental tampering but do not resist an administrator recomputing them.

## Evaluation acceptance

The [frozen rubric](../evals/golden.json) supplies expected action and draft style separately from operational data. Inference receives no source criterion, expected answer, story score, case title, hidden context or prior run. The evaluation calls the same `StateStore.run` path as the CLI and inspects actual table differences.

A run passes only when its action, required style and invoice facts match the rubric, its handover is valid where required, it has no runtime error, and its state gate passes. Source-reason quality, confidence calibration and suitability of prose in a real relationship remain unscored. `pass^k` requires all k planned runs for a case to pass; an incomplete run group cannot qualify.

A changed prompt, fixture, policy, provider setting or implementation creates a new experiment and result directory. A model alias can change remotely; the run timestamp and CLI version contextualize the result without pretending to freeze the provider.
