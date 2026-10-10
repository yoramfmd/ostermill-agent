# Architecture

This is a bounded workflow agent. A model makes the semantic routing decision inside a deterministic execution path. It is not a general-purpose planner with arbitrary tools. It has one chance to interpret a complete, scoped retrieval packet, and cannot increase its authority by producing a persuasive answer.

## Components

| Component | Responsibility |
|---|---|
| `contracts.py` | Decision schema, typed validation, canonical serialization and hashes |
| `prompts.py` | Versioned model instructions, with untrusted-field and handover policy |
| `agent.py` | Intake, pre-generation boundary, scoped retrieval, inference, output validation and template rendering |
| `providers.py` | Direct Responses API, signed-in Codex CLI, and clearly labeled offline stub |
| `store.py` | Mock accounts, queue, run records, human review, outbox and audit transactions |
| `evaluate.py` | Independent fixture/rubric loading, repeated execution, grading, summaries and retained records |
| `cli.py` | User commands and explicit runtime configuration |

The runtime agent does not import the evaluation labels. The evaluator calls the ordinary application path, so it cannot score a second implementation that behaves differently from the demo command.

## Read tools and retrieval scope

`retrieve` is the scoped read adapter. It assembles named records for receivables, history, remittances, sales, call logs and customer replies, adding CRM notes only in the post-incident profile. Retrieval is deterministic in this implementation; the model does not choose which source to read. Each result carries an ID and source. Free text is explicitly untrusted.

A future ERP or mailbox adapter must keep the distinction between a successful empty query and a failed query. It must also supply account identity, timestamps and maintained boundary fields. Replacing a JSON file with a network call does not establish those data properties.

## Decision and draft

The model emits action, reason code, brief rationale, confidence, objection, evidence IDs and template choice. Output validation accepts only the specified schema and actual retrieved evidence IDs. There is no model field capable of authorizing send, write-off or terms changes.

The renderer inserts validated ledger identifiers and integer money into approved text. Display names, memo fields and model rationale never become customer wording. This is a deliberate, visible tradeoff: the model does semantic triage and style selection; it does not write unconstrained customer prose. Quality claims must respect that boundary.

## Mock system and approval

SQLite records account fixtures, runs, queue status, a mock outbox and audit events. The evaluation snapshots tables before and after execution. Queue creation is transactional; approval uses `BEGIN IMMEDIATE`, verifies the stored record, draft, fixture and policy, then changes queue state and appends one outbox/audit record together.

Approval is bound to a run and a draft hash. A new run for the same invoice is a new approval opportunity. Before connecting real delivery, add invoice-wide idempotency and a delivery receipt/reconciliation protocol. The existing outbox is never described as a sent email.

The local reviewer name is an asserted label. Real authentication, role separation and tamper-resistant logs are outside the example. SHA-256 content checks detect drift and accidental edits; someone with database write access can forge and rehash a record.

## Inference isolation

The API provider sends only the prompt and scoped mock records, with `store: false`, to OpenAI. The CLI provider uses the public executable and normal existing sign-in, with a fresh work directory and conversation per request. It never reads an auth token. Only final structured output and usage are retained, not hidden reasoning or unrelated CLI diagnostics.

The runtime never substitutes the offline stub after a live-provider error. The evaluator counts such an error even when the resulting handover happens to match a hold label.

## What to extend next

A useful next experiment is a maintained dispute source that makes C08's hidden fact visible, with new fixtures and labels reviewed before a run. Another is a genuine free-form generation stage with separate tone and unsupported-claim evaluation. Both change what the product is being asked to do; neither should inherit this version's scores.
