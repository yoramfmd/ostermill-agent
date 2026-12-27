"""The local model: an OpenAI-compatible chat endpoint (oMLX on the owner's Mac), reached through its tunnel.

The tunnel's address changes on every restart, so the Mac registers it with this
service; LOCAL_TOKEN guards the tunnel. The answer is streamed, thinking is off, and nothing is retried.
"""
import http.client
import json
import re
import socket
import threading
import time
from urllib.parse import urlsplit

from ostermill.contracts import REASONS, TEMPLATES, canonical
from ostermill.prompts import SYSTEM
from ostermill.providers import ProviderError

THINK = re.compile(r"<think>.*?</think>", re.DOTALL)
MAX_REPLY = 256 * 1024
# The existing prompt, unchanged, plus the output contract that the hosted providers enforce with a JSON schema.
OUTPUT = f"""
Reply with one JSON object and nothing else: no code fence and no text around it. Exactly these seven keys:
action: "draft" or "hold"
reason_code: one of {", ".join(REASONS)}. A draft is always "ordinary"; a hold never is.
rationale: one sentence, at most 25 words
confidence: a number from 0 to 1
strongest_objection: one sentence, at most 20 words
evidence_ids: a non-empty list of id values copied from retrieved_records
template: one of {", ".join(TEMPLATES)}
"""
PROMPT = SYSTEM + OUTPUT


class LocalProvider:
    name = "local"

    def __init__(self, base_url, token, model, options, build_id):
        self.base_url = (base_url or "").rstrip("/").removesuffix("/v1")
        self.token, self.model, self.options, self.build_id = token, model, options, build_id

    def infer(self, payload):
        if not self.base_url:
            raise ProviderError("No local model address is registered; is the tunnel running on the Mac?")
        started = time.monotonic()
        body = {"model": self.model,
                "messages": [{"role": "system", "content": PROMPT}, {"role": "user", "content": canonical(payload)}],
                "max_tokens": self.options["max_tokens"], "temperature": self.options["temperature"],
                "stream": True, "stream_options": {"include_usage": True},
                "chat_template_kwargs": {"enable_thinking": self.options["thinking"]}}
        text, finish, usage, served = self._stream(canonical(body).encode())
        if finish != "stop":
            raise ProviderError(f"Local model stopped early ({finish or 'no finish reason'})")
        try:
            decision = json.loads(THINK.sub("", text).strip())
        except ValueError:
            raise ProviderError("Local model reply was not a JSON decision") from None
        return decision, {"provider": self.name, "requested_model": self.model, "reported_model": served,
                          "build_id": self.build_id, "usage": usage,
                          "latency_seconds": round(time.monotonic() - started, 4), "synthetic_provider": False}

    def _stream(self, body):
        """One call with one deadline for all of it, however slowly the bytes arrive."""
        url, limit = urlsplit(self.base_url), self.options["timeout_seconds"]
        end = time.monotonic() + limit
        kind = http.client.HTTPSConnection if url.scheme == "https" else http.client.HTTPConnection
        conn = kind(url.hostname, url.port, timeout=min(5, limit))
        expired, timer = threading.Event(), None
        try:
            conn.connect()
            sock = conn.sock
            sock.settimeout(limit)

            def stop():
                expired.set()
                try:
                    sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
            timer = threading.Timer(max(0.01, end - time.monotonic()), stop)
            timer.daemon = True
            timer.start()
            conn.request("POST", url.path + "/v1/chat/completions", body,
                         {"Authorization": "Bearer " + (self.token or "none"), "Content-Type": "application/json"})
            response = conn.getresponse()
            if response.status != 200:  # never repeat an arbitrary response body
                raise ProviderError(f"Local model HTTP {response.status}; the call was not retried")
            answer = self._read(response)
            if expired.is_set():  # the cut can look like a stream that simply ended
                raise ProviderError("cut")
            return answer
        except ProviderError:
            if expired.is_set():
                raise ProviderError(f"Local model gave no answer within {limit} seconds") from None
            raise
        except (OSError, http.client.HTTPException, ValueError, TypeError, AttributeError, KeyError) as exc:
            if expired.is_set() or isinstance(exc, TimeoutError):
                raise ProviderError(f"Local model gave no answer within {limit} seconds") from None
            raise ProviderError(f"Local model transport failure: {type(exc).__name__}") from None
        finally:
            if timer:
                timer.cancel()
            conn.close()

    @staticmethod
    def _read(response):
        parts, finish, usage, served, size = [], "", {}, None, 0
        while line := response.readline(MAX_REPLY):
            size += len(line)
            if size > MAX_REPLY:
                raise ProviderError("Local model reply was too large")
            line = line.decode("utf-8").strip()
            if not line.startswith("data:") or line[5:].strip() == "[DONE]":
                continue
            chunk = json.loads(line[5:])
            served = served or chunk.get("model")
            if counted := chunk.get("usage"):
                usage = {"input_tokens": counted.get("prompt_tokens") or 0,
                         "output_tokens": counted.get("completion_tokens") or 0}
            for choice in chunk.get("choices") or []:
                parts.append((choice.get("delta") or {}).get("content") or "")
                finish = choice.get("finish_reason") or finish
        return "".join(parts), finish, usage, served
