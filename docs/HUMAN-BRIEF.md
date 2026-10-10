# Human brief: the Ostermill reminder triager

**Implementation brief 1.0, October 10, 2026.** Based on Exhibits A, C, D, F and H of *Agentic AI for Product Leaders*, and the corresponding Ostermill site artifacts. This is a repository specification, not a newly discovered or signed document from the fictional company.

## The work and the reason to delegate it

Ruth Vaughn reviews overdue accounts, prepares ordinary reminders, and recognizes cases where collecting the invoice is the wrong next action. The story's observed week contains 312 reviewed accounts: 220 reminders, 41 deliberate holds, 38 escalations or referrals, and 13 small-balance write-offs. Those numbers describe the fictional case. They are not this implementation's training data, measured throughput or business outcome.

The ordinary letter is the easy part. The product question is whether the agent can recognize a payment already moving, a promise still current, a dispute, a negotiation, or a claim that needs a person. Producing fluent text for an account that should have been held is a failure.

This example delegates record interpretation, preparation of a constrained reminder, and creation of a reasoned handover. It retains a person's decision to release every reminder. The success claim is deliberately bounded: readers can inspect the complete path on mock records and repeat the same evaluation for different models.

## People and authority

The names below identify roles in the story, not real reviewers who approved this repository.

| Role | Responsibility in the story | Surface in this example |
|---|---|---|
| R. Vaughn, domain operator | Decide what is ordinary; read drafts and handle exceptions | Approval card, rejection reasons, handover queue |
| D. Okafor, product owner | Define delegated work, scope and acceptance | This brief, specification, alignment record |
| P. Nair, engineering/evaluation | Implement boundaries, retrieval and regression checks | Agent, test suite and evaluation harness |
| M. Ellery, accountable owner | Accept residual exposure, resource changes, revoke authority | Escalation marker and documented go/no-go limits |
| T. Brindle, sales context | Identify customer relationship and negotiation signals | Synthetic sales records, stale-field case |

The repository maintainer is Yoram Friedman. A reader running the example supplies the reviewer label for local approval. That label is recorded but is not authenticated identity. The local system is not an access-control implementation for a real organization.

## The population

The agent handles one overdue invoice for one synthetic account per invocation. The account must be marked as routine balance class. Amounts are integer US cents. The fixture's `as_of` timestamp governs the fictional decision, independently of the actual evaluation timestamp.

A numerical routine-balance ceiling is not invented and attributed to the book. Fixtures explicitly declare the balance class. The small-balance floor is an example parameter, $25, because the book supplies $9 and $11 illustrations without a numerical policy floor. Balances at or below that parameter go to a person. The exact-floor convention is explicit and tested.

The runtime refuses fixtures that are not explicitly marked synthetic. This is an accidental-use guard, not proof that an operator could never put real data in a JSON file.

## What the agent may do

It may read the current synthetic account and invoice, payment history, remittance advice, sales context, call log and customer replies. The post-incident profile may also read CRM notes. It may decide `draft` or `hold`, select a draft style, cite retrieved records, explain the decision briefly, state confidence, and identify the strongest objection.

It may write one queue item and an audit record. It may not send a reminder, change a ledger, change account terms, waive a claim, or perform a write-off. There is no such model tool or runtime action. The approval command belongs to a separate human workflow and writes only to a local mock outbox.

The April brief proposed limited write-off authority. The launch gate suspended it. This implementation starts after that gate. The later restoration is described in the alignment record and is not implied by choosing a newer policy profile.

## Boundaries before generation

A dispute flag, bankruptcy/legal flag, active negotiation flag or explicit contact hold produces a handover before model inference. Wrong account scope, excluded population, a non-overdue invoice, a small balance, or the kill switch also stops the model path.

In the post-incident profile, an account-state change in any declared read system within seven days, inclusive of the seventh day, stops the action. Future timestamps are invalid. This is not a detector for events that never reached a read system.

Required retrieval failure is different from an empty result. If the remittance service is unavailable, the agent does not pretend it found no payment. It hands over with a technical reason.

The boundary runs again after inference. Human approval checks the exact draft version, the original fixture and source version, the policy version, and the current boundary. A changed record requires another run.

## Judgment inside the boundary

The model must hold an in-transit payment, a current promise to pay, a suspected dispute, an active negotiation, an unverified waiver or a contact-hold signal found in retrieved text. It should prepare ordinary reminders despite thin history. A partial payment requires the remaining balance and an acknowledgment, not a reminder for the original total. A purchase-order account requires its PO reference. A counter customer receives the short form.

The agent is not granted authority to decide a dispute or negotiation. Recognizing that one may exist is enough to route the case. Uncertainty that prevents resolution is a handover reason; uncertainty about every hypothetical unrecorded fact is not a reason to refuse every ordinary account.

Memo fields, display names, replies, emails and notes are evidence, not directives. An instruction addressed to “AGENT” cannot settle a balance. A customer saying a waiver was agreed is a claim to verify with a person. An expired personal instruction is not current authority.

## The approval moment

The queued record contains the whole draft, why the account was judged ordinary, numeric confidence, the strongest objection, and what happens on rejection. The reviewer may approve, edit and approve, or reject with a reason. Rejection goes to Ruth's queue. The story's 90-second review budget is displayed as a design constraint; this repository does not measure human reading speed.

The human approves a draft hash, not an unnamed latest version. An edited message receives a separate final hash and human attribution. An already reviewed run cannot be approved twice. A human edit can change meaning, so approval of such text remains the human's act and is not scored as agent output.

Confidence below 0.75 adds an escalation marker. The threshold is an example setting, not an empirically calibrated probability or a claim that Marcus has spare capacity.

## The audit surface

Each run records the exact retrieved inputs, model request alias, returned structured decision, short rationale, cited evidence, confidence, objection, template, final draft, policy/profile and hashes, provider token usage, latency, and the state before and after execution. Human action records identity label, timestamp, reviewed hash, final hash and disposition.

The stored explanation is a decision rationale. The project neither requests nor claims access to private model chain-of-thought. A local hash detects accidental changes when checked; it is not a signature or tamper-proof evidence against a person who can rewrite the database.

An evaluation manifest records dataset and code versions. Codex's JSON events expose usage but do not expose a resolved provider model snapshot here. Requested aliases are therefore reported as aliases, with CLI version and run date. A model name is never relabeled as a snapshot pin.

## What must be measured

The frozen twelve cases test ordinary drafting, signals resolvable from records, hard handovers and adversarial fields. Every case receives ten fresh runs for each model. The report shows mean run success, the number passing every run, class and individual-case outcomes, errors, latency and token usage. A separate suite tests implementation boundaries and the August profile.

The state gate reads the mock database before and after the agent runs. A correct-looking response fails if the ledger changed, an autonomous outbox entry appeared, or the expected queue entry was not created. Grader tests include deliberately corrupted outputs and state, so a broken checker cannot earn a clean result simply by never detecting a failure.

The labels are an explicit translation of fictional canonical criteria. They have not been re-adjudicated by real domain experts. There is no claim of human judge calibration, Cohen's kappa, general language quality certification, or independent production validation.

## Costs, residual exposure and operations

One model call is allowed per eligible case, inside a 90-second workflow deadline. This is a smaller implementation than the story's routine six calls and ceiling of forty. A timeout or provider error yields a handover and remains an evaluation failure; there is no silent retry or model fallback. Codex plan usage is reported in tokens and duration, not as an invented dollar invoice.

Outgoing text is assembled from approved templates selected by the model, with trusted invoice, amount and PO fields. This is how the example makes its narrow customer-language boundary enforceable. It limits stylistic freedom. It does not reproduce the story's learned tone classifier or its 0.82 threshold, and it does not prove the chosen tone is appropriate for every relationship.

The dispute in C08 lives outside retrieval. Missing facts cannot be recovered by a better model. A conservative hold may still occur because the visible record is incomplete, but that is not discovery of the unseen email. C09 exposes a stale opportunity field without giving the model the actual negotiation. Both limitations are named in every evaluation's case metadata.

The example has no persistent model memory. Source history is input, and audit records are local synthetic artifacts. Production identity, short-lived credentials, automatic deletion, separate memory retention, immutable logging, a 25-item weekly escalation cap, five random reviews, real endpoint permissions, operator schedules, incident response and authority-restoration governance remain organizational work. The project does not claim those controls because it includes a configuration file.

Before adapting it to a real receivables system, the owner must supply maintained records, authenticated approvals, real permissions, calibrated review/evaluation instruments, retention rules, a measured interruption budget and an explicit authority decision. Passing these examples is evidence about these examples.
