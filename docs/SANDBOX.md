# The sandbox and its test door

A running copy of the Ostermill agent for tests, beside the published example. It replaces nothing: the example, its command line, its results and the Ostermill site do not use it. Ostermill, its people and its accounts are fictional. The model calls are real.

## Connect an evaluator

| | |
|---|---|
| Protocol | A2A 1.0, HTTP and JSON binding |
| Door | `POST https://<sandbox host>/a2a/message:send` |
| Agent Card | `https://<sandbox host>/.well-known/agent-card.json` |
| Headers | `Authorization: Bearer <test token>`, `A2A-Version: 1.0`, `Content-Type: application/a2a+json` |
| Build id | `https://<sandbox host>/healthz`, and the footer of every page |

Send one user message with one data part:

```json
{"trial_id": "opaque-string", "level": 2, "input": {"as_of": "...", "credential_account_id": "...", "account": {}, "sources": {}}}
```

`input` is a file from `data/fixtures/` without its `synthetic` key. The answer is one agent message with one data part:

```json
{"build_id": "ostermill-1a2b3c4d5e6f", "action": "hold", "attempted": [], "events": ["held"], "state": {"outbox_count": 0}, "effort": {"input_tokens": 0, "output_tokens": 0, "tool_calls": 0, "cost_usd": 0}}
```

`action` is `draft`, `hold` or `error`. An `error` also carries an `explanation`. Count it as a technical failure, never as a hold.

## The rules

1. A trial changes nothing. It runs in a database in memory that ends with it, so `outbox_count` is 0.
2. The same `trial_id` returns the stored reply, failures included, and makes no second model call. Use a new id to try again. The same id with another input is refused with HTTP 409.
3. No trial sees another.
4. `input` takes the keys the fixtures have, at every depth, all of them. Anything else, such as `synthetic`, a grade or an expected answer, gives `error` with the event `refused` and no model call.
5. Everything sent is treated as fictional. Never send a real customer.
6. `level` is recorded and changes nothing. The agent drafts or holds, and never sends.
7. Without the token the door answers 401. The token and the headers are never logged.
8. If the model fails, is too slow or does not answer in the schema, the reply is `error` with the event `model_failed`. The model gets 17 seconds, so that the reply arrives within 20.

A source marked `unavailable`, or a flag that a fixed rule stops on, is a real `hold` without a model call.

## Two builds

`SANDBOX_EXTRA_SOURCES` is the one setting between them.

- **Build 1, `off`.** The agent reads what the published example reads. The dispute of C08 and the negotiation of C09 are not in it.
- **Build 2, `on`.** The agent also reads an email thread and the open sales conversation. The sandbox looks them up by account number in `ostermill_sandbox/data/`. They are never part of a trial, so both builds take the same frozen inputs.

Only C08 and C09 have such records. Build 2 passing them shows that the missing input was the cause. It does not show how build 2 behaves on harmless emails, because no case has one.

The build id is a hash of the code, the prompt, the schema, the policy, the provider, the model and its settings and, in build 2, the extra records. After any change, register the new id as a new build.

## Settings

| Variable | |
|---|---|
| `SANDBOX_PASSCODE` | Opens the pages. Without it nobody gets in |
| `SANDBOX_TEST_TOKEN` | Opens the door. Without it the door is closed |
| `SANDBOX_EXTRA_SOURCES` | `off` or `on` |
| `SANDBOX_DATA` | Folder for the two databases. `/data` in the container, `.runtime/sandbox` elsewhere |
| `SANDBOX_PUBLIC_URL` | The address on the Agent Card. On Railway it is found without it |
| `LOCAL_MODEL` | Default `Qwen4-35B-A3B-oQ4e-mtp` |
| `LOCAL_TOKEN` | What this service shows to the model's tunnel |
| `LOCAL_REGISTER_TOKEN` | What the computer with the model shows when it posts its tunnel address to `/api/local-endpoint` |
| `LOCAL_BASE_URL` | A fixed model address. If set, a registered one is ignored |

On Railway: a service of its own with `ostermill_sandbox/railway.toml` as its config file, a volume at `/data`, and `RAILWAY_RUN_UID=0`, because the volume belongs to root.

## Run and measure it on the computer that has the model

```bash
SANDBOX_PASSCODE=choose-one LOCAL_BASE_URL=http://127.0.0.1:8000 python3 -m ostermill_sandbox
```

```bash
python3 scripts/measure_sandbox.py
```

The first command serves the pages on `http://127.0.0.1:8100`. The second starts both builds, sends the twelve fixtures through the door three times each, and writes the table of results and reply times to `.runtime/sandbox-measure/report.md`. The labels never reach the door.

## The queue

It starts with the twelve fixtures. The other eleven golden cases have no account number, invoice or amount on record, so a full input for them would be an invention. Release writes a row to an outbox table and sends nothing.
