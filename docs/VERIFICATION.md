# Verification record

Initial release prepared October 10, 2026.

## Completed locally

- Python 3.14.7: 42 unit and integration tests passed. They cover pre-generation boundaries, missing sources, malicious output schemas, retrieval scope, state mutation, kill checks, exact-version approval, rejection, human edits, provider failures and grader failure controls.
- `uv sync --frozen --python /opt/homebrew/bin/python3`: package built and installed into an isolated virtual environment; installed `ostermill` entry point ran the ordinary case successfully. The absolute interpreter path is a verification fact, not a project dependency.
- Real Responses API calls completed for both requested model aliases. Golden experiment: 240 runs; regression: 26 checks, six model calls; API canary: two calls.
- Real Codex CLI golden experiment: 240 runs; CLI canary: four calls. These are separate from API inference.
- Independent before/after SQLite checks recorded no autonomous send or financial-record mutation.
- Project integrity checks recomputed 512 retained run records, their grades and summaries; verified original source hashes and local documentation links.

## Release checks

The public repository excludes environment files, local databases, virtual environments, host credentials, private profile material and the manuscript. Its source datasets are the fictional published Ostermill records. The book and companion site were read, not modified.

Docker is not installed on the preparation host, so the local Docker path was not claimed as tested. The included GitHub Actions workflow builds and runs the image and tests Python 3.11 through 3.14. Its actual result should be checked at the published commit; a workflow file alone is not evidence that CI ran.

API results show equal scores with two systematic missing-data failures. Passing technical state checks is not semantic certification or production readiness. See `results/README.md` for the actual comparison and limitations.
