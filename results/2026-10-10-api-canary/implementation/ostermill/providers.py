"""Real inference adapters. No fallback from a failed live call to a mock."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from urllib import request, error
from .contracts import SCHEMA, canonical
from .prompts import SYSTEM

class ProviderError(RuntimeError):
    pass

class ResponsesProvider:
    name = "openai-responses"
    def __init__(self, model, effort="low", timeout=85):
        self.model, self.effort, self.timeout = model, effort, timeout
        if not os.environ.get("OPENAI_API_KEY"):
            raise ProviderError("Set OPENAI_API_KEY locally, or select --provider codex")

    def infer(self, payload):
        body = {"model": self.model, "instructions": SYSTEM,
                "input": [{"role": "user", "content": canonical(payload)}],
                "reasoning": {"effort": self.effort}, "store": False,
                "max_output_tokens": 1400,
                "text": {"format": {"type": "json_schema", "name": "triage", "strict": True, "schema": SCHEMA}}}
        req = request.Request("https://api.openai.com/v1/responses", data=canonical(body).encode(),
                              headers={"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"],
                                       "Content-Type": "application/json"})
        started = time.monotonic()
        try:
            with request.urlopen(req, timeout=self.timeout) as response:
                value = json.load(response)
        except error.HTTPError as exc:
            # Never log an arbitrary response body or the request headers.
            raise ProviderError(f"OpenAI HTTP {exc.code}; call was not retried") from None
        except (error.URLError, TimeoutError) as exc:
            raise ProviderError(f"OpenAI transport failure: {type(exc).__name__}") from None
        if value.get("status") != "completed":
            raise ProviderError("Response did not complete; no draft released")
        text = "".join(c.get("text", "") for item in value.get("output", [])
                       if item.get("type") == "message" for c in item.get("content", [])
                       if c.get("type") == "output_text")
        try:
            decision = json.loads(text)
        except (ValueError, TypeError):
            raise ProviderError("Response did not contain a valid JSON decision") from None
        return decision, {"provider": self.name, "requested_model": self.model,
                          "reported_model": value.get("model"), "response_id": value.get("id"),
                          "reasoning_effort": self.effort, "usage": value.get("usage", {}),
                          "latency_seconds": round(time.monotonic() - started, 4),
                          "synthetic_provider": False}

class CodexProvider:
    """Uses the public CLI and its existing login, never extracts auth tokens.

    Inference is isolated from this repo, human labels and prior turns. Host tool
    features are disabled. Any unexpected non-message item rejects the run.
    """
    name = "codex-cli"
    def __init__(self, model, effort="low", timeout=85):
        self.model, self.effort, self.timeout = model, effort, timeout
        self.binary = shutil.which("codex")
        if not self.binary:
            raise ProviderError("Install Codex CLI and run codex login, or select --provider openai")
        self.version = subprocess.run([self.binary, "--version"], capture_output=True, text=True,
                                      timeout=10, check=True).stdout.strip()

    def infer(self, payload):
        started = time.monotonic()
        with tempfile.TemporaryDirectory(prefix="ostermill-inference-") as tmp:
            folder = Path(tmp)
            schema, answer = folder / "schema.json", folder / "answer.json"
            schema.write_text(canonical(SCHEMA), encoding="utf-8")
            args = [self.binary, "exec", "--ignore-user-config", "--ephemeral", "--skip-git-repo-check",
                    "--sandbox", "read-only", "--json", "--model", self.model,
                    "--output-schema", str(schema), "--output-last-message", str(answer)]
            for feature in ("shell_tool", "apps", "hooks", "browser_use", "computer_use", "multi_agent", "skill_search"):
                args.extend(["--disable", feature])
            for config in ('web_search="disabled"', 'approval_policy="never"', 'project_doc_max_bytes=0',
                           f'model_reasoning_effort="{self.effort}"'):
                args.extend(["-c", config])
            args.append("-")
            env = dict(os.environ)
            env["RUST_LOG"] = "error"
            try:
                result = subprocess.run(args, input=SYSTEM + "\n\n" + canonical(payload), cwd=folder,
                                        capture_output=True, text=True, timeout=self.timeout, env=env)
            except subprocess.TimeoutExpired:
                raise ProviderError("Codex inference exceeded its deadline; no retry") from None
            if result.returncode:
                raise ProviderError(f"Codex inference failed (exit {result.returncode}); check login/model access")
            events = []
            for line in result.stdout.splitlines():
                try:
                    events.append(json.loads(line))
                except ValueError:
                    continue
            for event in events:
                item = event.get("item", {})
                if item and item.get("type") not in ("agent_message", "reasoning"):
                    raise ProviderError("Unexpected tool/activity item in inference; run rejected")
            completed = [e for e in events if e.get("type") == "turn.completed"]
            if not completed or not answer.is_file():
                raise ProviderError("No completed inference turn with a saved decision")
            try:
                decision = json.loads(answer.read_text(encoding="utf-8"))
            except ValueError:
                raise ProviderError("Codex answer was not JSON") from None
            return decision, {"provider": self.name, "requested_model": self.model, "reported_model": None,
                              "model_resolution": "Requested alias; CLI does not expose provider snapshot in these events",
                              "cli_version": self.version, "reasoning_effort": self.effort,
                              "usage": completed[-1].get("usage", {}),
                              "latency_seconds": round(time.monotonic() - started, 4),
                              "synthetic_provider": False}

class OfflineProvider:
    """A deliberately simple stub for installation and workflow smoke tests.

    This is never described as Sol/Luna, never reads expected answers, and is not
    an evaluation of LLM quality. It intentionally misses unstructured exceptions.
    """
    name = "offline-stub"
    model = "offline-stub-not-an-llm"
    effort = "none"
    def infer(self, payload):
        records = payload["retrieved_records"]
        account = next(r["data"] for r in records if r["source"] == "receivables")
        template = "partial_payment" if account["paid_cents"] else "short" if account["counter_account"] else "first_notice" if account["invoice_count"] <= 2 else "standard"
        value = {"action": "draft", "reason_code": "ordinary", "rationale": "Offline stub: no semantic interpretation performed.",
                 "confidence": 0.8, "strongest_objection": "The stub cannot recognize exceptions in prose.",
                 "evidence_ids": [records[0]["id"]], "template": template}
        return value, {"provider": self.name, "requested_model": self.model, "reported_model": None,
                       "usage": {}, "latency_seconds": 0, "synthetic_provider": True}

def provider_for(name, model, effort="low"):
    if effort not in ("low", "medium", "high"):
        raise ValueError("Unsupported reasoning effort")
    if name == "offline":
        return OfflineProvider()
    if name == "codex":
        return CodexProvider(model, effort)
    if name == "openai":
        return ResponsesProvider(model, effort)
    raise ValueError("Unknown provider")
