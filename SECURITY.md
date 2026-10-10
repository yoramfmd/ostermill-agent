# Security and data handling

This repository accepts explicit synthetic fixtures and writes to a local mock outbox. It has no external mail or accounting integration. Do not place real customer information in its public data or result files.

API keys belong in the process environment or a local ignored file, not command arguments or repository files. `scripts/with_env.py` imports only the OpenAI key from a file chosen by the operator and does not execute dotenv contents. Live-provider failures never fall back to canned successful results.

Untrusted input is still capable of misleading a model. The schema, execution boundary and constrained renderer limit the consequences; evaluation measures remaining decision failures. A prompt warning alone is not an access boundary.

Local reviewer labels and audit hashes are demonstration mechanisms. They are not production authentication or tamper-resistant logging. Do not connect a real sender or ledger without adding those controls, invoice-wide idempotency, maintained source semantics and explicit authority.

Report vulnerabilities privately through GitHub's private vulnerability reporting where enabled. Otherwise contact the maintainer through their public GitHub profile without posting a working credential or private dataset.
