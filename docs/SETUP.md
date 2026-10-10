# Setup and configuration

## Local prerequisites

Python 3.11 or newer and Git are sufficient for offline operation and the test suite. The application uses the standard library. You may run from the clone without installing a package.

```bash
git clone https://github.com/yoramfmd/ostermill-agent.git
cd ostermill-agent
make test
make demo
```

For an isolated environment and the `ostermill` console command:

```bash
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -e .
ostermill --help
```

Alternatively, with uv installed:

```bash
uv sync --frozen
uv run ostermill --help
```

`pyproject.toml` defines the package and Python requirement; `uv.lock` locks the dependency graph. There are no third-party runtime packages. The package build uses setuptools. Run commands from the cloned project root, or supply `--root /path/to/ostermill-agent` before the subcommand. No source path is inferred by walking upward from a script.

## Provider: OpenAI Responses API

Set `OPENAI_API_KEY` in the child process environment using your preferred local secret manager. Do not put it in a command argument, commit it, paste it into an issue, or include it in an evaluation record.

The supplied `.env.example` contains names only. The program does not automatically source shell files. An optional helper reads only `OPENAI_API_KEY` from a selected local file without executing that file:

```bash
python3 scripts/with_env.py /path/to/private/.env -- \
  python3 -m ostermill run --provider openai --model gpt-6-luna --case C07
```

The file stays where it is. Unrelated credentials in it are not imported. The helper accepts ordinary quoted or unquoted single-line dotenv values and does not expand variables or support multiline secrets.

The adapter sends requests only to `https://api.openai.com/v1/responses`, with `store: false`, structured output, low reasoning by default and a 1,400 output-token limit. It does not inspect Codex credentials or repurpose a ChatGPT token as an API key. Your API account must have access to the requested model and sufficient balance or quota.

## Provider: signed-in Codex CLI

Install Codex through the [official instructions](https://learn.chatgpt.com/docs/codex-cli), then use its normal login:

```bash
codex login
codex login status
python3 -m ostermill run --provider codex --model gpt-6.1-sol --case C07
```

The published CLI experiment records its tested CLI version in each run. The adapter uses `exec`, `--ignore-user-config`, `--ephemeral`, a read-only sandbox, a fresh directory and `--output-schema`. It disables shell, app, browser, computer, hook, skill-search and delegation features and does not read project instructions. It rejects unexpected tool/activity events. New or older CLI versions may not support every flag; such failures are explicit, not silently downgraded.

This connection uses the CLI's existing login and the applicable plan limits. It has different surrounding instructions and token overhead from direct API inference. Compare models within one provider experiment; do not merge those token totals into an API cost estimate.

## Models and policy

The default CLI model is `gpt-6-luna`. Select `--model gpt-6.1-sol` for Sol. The evaluation command accepts `--models` to run both. Explicit command-line model selection is recorded in each result; no automatic fallback occurs. `--effort` accepts low, medium or high.

Change `spec/policies.json` to create a new policy experiment. Preserve its version and use a new version for changed semantics. The default profile is launch, with no write-off or autonomous send. `--profile post-incident` enables notes and the seven-day state-change boundary while retaining human approval.

The policy contains a 90-second workflow deadline, one model call, $25 example floor, and 0.75 example confidence marker. The provider timeout is 85 seconds. These settings are documented implementation choices, not new empirical facts about Ostermill.

## Local state and the kill switch

Default state is `.runtime/ostermill.sqlite`. It is ignored by Git. Use `--db` for another database. Every measured run uses its own temporary database rather than sharing interactive demo state.

```bash
python3 -m ostermill queue
python3 -m ostermill kill on
python3 -m ostermill kill off
```

The kill command controls `.runtime/KILL` under the project root. Agent runs and human release check it. Only turn it off when intentionally resuming the example. This is a local demonstration of revocation, not a production identity service.

Use `update-case --fixture <file>` to simulate a changed account or source. Existing pending drafts then fail their approval state check. Do not edit a frozen evaluation fixture to improve a published score.

## Docker

```bash
docker build -t ostermill-agent .
docker run --rm ostermill-agent run --case C01 --provider offline
# OPENAI_API_KEY must already be configured in the host shell.
docker run --rm -e OPENAI_API_KEY ostermill-agent run --case C07 --provider openai
```

Or `docker compose run --rm agent run --case C01 --provider offline`. The image runs as an unprivileged user, includes only the project, and keeps runtime files in a writable `.runtime` directory. `.dockerignore` excludes keys, Git history and local state. The image does not include Codex CLI or mount a host login. Docker commands are an optional path; use the verification record to distinguish tested configurations from supplied configurations.

## Troubleshooting

| Symptom | Meaning and next check |
|---|---|
| Key absent | Configure `OPENAI_API_KEY` or select the signed-in CLI provider. |
| OpenAI HTTP error | Check account access, quota and model name. No automatic retry is made. |
| Codex inference failed | Check `codex login status`, the requested model and CLI version. |
| Deadline exceeded | The run is a technical handover, not a passing business decision. |
| State changed | Re-run on current mock data before approving. |
| Policy changed | Old drafts cannot be approved under an unreviewed new policy. |
| Output directory not empty | Choose a new result directory to preserve the earlier experiment. |
| Offline model misses a hold | Expected limitation of the workflow stub. Run a real provider to test model behavior. |

## Official interface references

The [model catalog](https://developers.openai.com/api/docs/models) documents the Sol and Luna identifiers. [Structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs) describes the JSON-schema interface. [Codex non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode) describes the CLI automation path. These are interface references, not evidence of this account's access; successful calls in the result records provide that evidence.
