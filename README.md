# Ostermill reminder agent

A working companion to **[Agentic AI for Product Leaders](https://agenticaiproductmanagement.com/book7/)** by Yoram Friedman and the **[Ostermill case file](https://ostermill.com/)**.

An overdue invoice arrives. The agent reads the records it is allowed to read, decides whether to prepare a reminder or hand the case to Ruth, and records the evidence behind that decision. A person must approve every reminder. The agent has no send or write-off capability.

Ostermill, its people, customers and accounts are fictional. The model calls and evaluation measurements in this repository are real; the records are synthetic. The original website replays are preserved separately and are never presented as measured Sol or Luna performance.

**Measured API results:** Sol and Luna each passed **100/120 runs (83.3%)**. Both consistently missed the dispute and stale-sales cases. [The results](results/README.md) retain every run, explain the failures and distinguish business judgment from implementation checks. Median runtime was 3.80 seconds for Sol and 2.91 seconds for Luna.

## Start here

```bash
git clone https://github.com/yoramfmd/ostermill-agent.git
cd ostermill-agent
python3 -m unittest discover -s tests -v
python3 -m ostermill run --case C01 --provider offline
```

Python 3.11 or newer. The application and its tests have **no third-party runtime dependencies**. The offline provider is a basic workflow stub, not an LLM, and intentionally misses textual exceptions.

For a real model run with an existing Codex login:

```bash
codex login
python3 -m ostermill run --case C07 --provider codex --model gpt-6-luna
python3 -m ostermill run --case C07 --provider codex --model gpt-6.1-sol
```

For OpenAI API access:

```bash
# Set OPENAI_API_KEY securely in your shell or secret manager.
python3 -m ostermill run --case C07 --provider openai --model gpt-6-luna
```

The program does not automatically load `.env`. See [setup](docs/SETUP.md) for environment loading, virtual environments, Docker, model access and troubleshooting. API and Codex plan usage are different billing paths. A failed live request never becomes a simulated success.

## Read the product before the code

| Artifact | What it answers |
|---|---|
| [Human brief](docs/HUMAN-BRIEF.md) | What work is delegated, to whom, with what authority and failure cost? |
| [Executable brief](spec/EXECUTABLE-BRIEF.md) | Which rules, inputs, transitions and acceptance checks implement that commitment? |
| [Runtime policy](spec/policies.json) | What settings does the application actually load? |
| [Decision schema](spec/decision.schema.json) | What may the model return? |
| [Book and site alignment](docs/ALIGNMENT.md) | What is canon, what is synthetic expansion, and what differs from the story? |
| [Data card](data/README.md) | Where do the demo, golden, operational and regression records come from? |
| [Evaluation method](evals/README.md) | What does a pass mean, and what does it leave unmeasured? |
| [Measured results](results/README.md) | What happened for each model, including failures and raw run evidence? |
| [Architecture](docs/ARCHITECTURE.md) | How do retrieval, model judgment, policy and human approval fit together? |
| [Walkthrough](docs/WALKTHROUGH.md) | How do I run and inspect the ordinary, promise, injection and incident cases? |

## The complete path

```mermaid
flowchart LR
  A[Mock receivables] --> B[Pre-generation boundary]
  B -->|allowed| C[Scoped record retrieval]
  B -->|blocked| H[Handover with reason]
  C --> D[Sol or Luna decision]
  D -->|unresolved| H
  D -->|ordinary| E[Approved draft template]
  E --> F[Human approval card]
  F -->|reject| H
  F -->|approve or edit and approve| G[Local mock outbox]
```

The model interprets the unstructured records and chooses an action and a draft style. Code controls access, money formatting, permitted customer wording, state checks, and approval. This example deliberately uses approved text templates for the outgoing draft. The book's unconstrained prose generation and tone classifier are not silently claimed to be reproduced.

The default policy is **launch, rung 2**, after write-off authority was suspended. The optional `post-incident` profile adds CRM note retrieval and the seven-day state-change rule. It does not grant autonomous sending or restore write-offs.

## Reproduce the comparison

```bash
python3 -m ostermill eval \
  --provider codex \
  --models gpt-6.1-sol gpt-6-luna \
  --repeats 10 --jobs 2 \
  --output results/my-golden-comparison
```

This makes up to 240 independent model calls. Use `--cases C01 C07 --repeats 1` for a small first run. It consumes the selected provider's quota or budget. No paid evaluation runs automatically in CI.

```bash
# Separate implementation regressions; do not merge these into the book's 12 cases.
python3 -m ostermill eval --provider codex --models gpt-6.1-sol gpt-6-luna \
  --suite evals/regression.json --repeats 1 --output results/my-regression
```

Every measurement directory contains a manifest, all run records, a machine-readable summary, and a report. Directory reuse is refused. `pass@1` is mean run success; `pass^10` is the fraction of cases that pass all ten runs. Missing runs and provider failures remain visible.

## Project layout

```text
ostermill/          Agent, provider adapters, mock state, approval flow, CLI, grader
spec/              Human-readable executable brief and executable JSON contracts
data/canon/        Unmodified snapshots of the site's demo and golden records
data/fixtures/     Operational mock records supplied to the agent
evals/             Frozen expected outcomes and separate hidden context
results/           Actual measured runs, versions, summaries and interpretation
tests/             Boundary, retrieval, state, approval, provider and grader checks
scripts/           Fixture generation and project verification
.github/workflows/ Offline CI; no inference keys required
```

## Scope and licensing

This is a teaching implementation with local synthetic systems. It does not connect to a real ERP, send email, or establish production readiness. The [human brief](docs/HUMAN-BRIEF.md) names the unimplemented operational responsibilities.

New code, documentation and operational mock fixtures use the [MIT license](LICENSE). The original book and the website snapshots under `data/canon/` retain their original copyright and are excluded from that license; see [NOTICE](NOTICE). Links to the book and site identify their source without distributing the manuscript.
