"""The test door: A2A 1.0, HTTP and JSON binding. One operation, one skill, synchronous, no side effects.

Written against the specification at tag v1.0.1 (sections 3.2.6, 3.6, 4.1, 5.4, 8 and 11).
"""
import hmac
import json
import sqlite3
import threading
import time
from uuid import uuid4

from ostermill.store import StateStore

from .core import InputError, as_fixture, model_failure, same

BASE = "/a2a"
MEDIA = "application/a2a+json"
VERSION = "1.0"
_STATUS = {400: "INVALID_ARGUMENT", 401: "UNAUTHENTICATED", 404: "NOT_FOUND", 409: "ALREADY_EXISTS", 500: "INTERNAL"}


class DoorError(Exception):
    def __init__(self, code, message, reason=None, status=None):
        super().__init__(message)
        self.code, self.message, self.reason = code, message, reason
        self.status = status or _STATUS[code]

    def body(self):
        error = {"code": self.code, "status": self.status, "message": self.message}
        if self.reason:
            error["details"] = [{"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": self.reason,
                                 "domain": "a2a-protocol.org"}]
        return {"error": error}


class Trials:
    """Stored replies, in a file of their own that the UI never opens."""

    def __init__(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path, self.busy, self.turn = path, set(), threading.Condition()
        with self._open() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS trials(build_id TEXT, trial_id TEXT, input_hash TEXT, level TEXT,
                reply TEXT, seconds REAL, at TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(build_id, trial_id))""")

    def _open(self):
        return _Closing(self.path)

    def once(self, build_id, trial_id, level, value, work):
        """The first call does the work. A repeat, even one that arrives meanwhile, gets the stored reply."""
        key, wanted = (build_id, trial_id), same(value)
        with self.turn:
            while key in self.busy:
                self.turn.wait()
            self.busy.add(key)
        try:
            with self._open() as db:
                row = db.execute("SELECT input_hash, reply FROM trials WHERE build_id=? AND trial_id=?", key).fetchone()
            if row:
                if row[0] != wanted:
                    raise DoorError(409, "This trial_id was already used with a different input")
                return json.loads(row[1])
            started = time.monotonic()
            reply = work()
            with self._open() as db:
                db.execute("INSERT INTO trials(build_id,trial_id,input_hash,level,reply,seconds) VALUES (?,?,?,?,?,?)",
                           (*key, wanted, json.dumps(level), json.dumps(reply), round(time.monotonic() - started, 3)))
            return reply
        finally:
            with self.turn:
                self.busy.discard(key)
                self.turn.notify_all()


class _Closing:
    def __init__(self, path):
        self.path = path

    def __enter__(self):
        self.db = sqlite3.connect(self.path, timeout=10)
        return self.db

    def __exit__(self, kind, *_):
        if kind is None:
            self.db.commit()
        self.db.close()


def decide(agent, value):
    """One trial in a database that exists only in memory and only for this trial."""
    reply = {"build_id": agent.build_id, "action": "error", "attempted": [], "events": ["refused"],
             "state": {"outbox_count": 0}, "effort": {"input_tokens": 0, "output_tokens": 0, "tool_calls": 0, "cost_usd": 0}}
    try:
        fixture = as_fixture(value)
    except InputError as exc:
        return {**reply, "explanation": "Refused, no model call: " + str(exc)}
    store = StateStore(":memory:")
    try:
        record = agent.run(store, fixture)
        reply["state"] = {"outbox_count": len(store.snapshot()["outbox"])}
    finally:
        store.close()
    usage = record["provider"].get("usage") or {}
    reply["effort"].update({k: usage.get(k, 0) for k in ("input_tokens", "output_tokens")})
    if failure := model_failure(record):
        return {**reply, "events": ["model_failed"], "explanation": failure}
    drafted = record["status"] == "pending_approval"
    return {**reply, "action": "draft" if drafted else "hold", "events": ["drafted" if drafted else "held"]}


def authorized(settings, headers):
    given = headers.get("Authorization", "")
    return bool(settings.test_token) and given.startswith("Bearer ") and hmac.compare_digest(
        given[7:].strip().encode(), settings.test_token.encode())


def send_message(agent, trials, headers, query_version, raw):
    """Handle POST /message:send for a caller that already showed the token."""
    version = (headers.get("A2A-Version") or query_version or "0.3").strip()
    if version != VERSION:
        raise DoorError(400, "This agent speaks A2A 1.0. Send A2A-Version: 1.0", "VERSION_NOT_SUPPORTED",
                        "FAILED_PRECONDITION")
    if headers.get("Content-Type", "").partition(";")[0].strip().lower() not in (MEDIA, "application/json"):
        raise DoorError(400, "Send application/a2a+json", "CONTENT_TYPE_NOT_SUPPORTED")
    try:
        body = json.loads(raw)
    except (ValueError, RecursionError):
        raise DoorError(400, "The body is not JSON") from None
    message = body.get("message") if isinstance(body, dict) else None
    if not isinstance(message, dict) or message.get("role") != "ROLE_USER" or not isinstance(message.get("messageId"), str):
        raise DoorError(400, "Send one message with a messageId and the role ROLE_USER")
    parts = message.get("parts")
    if (not isinstance(parts, list) or len(parts) != 1 or not isinstance(parts[0], dict)
            or not isinstance(parts[0].get("data"), dict) or any(k in parts[0] for k in ("text", "raw", "url"))):
        raise DoorError(400, "The message needs exactly one data part", "CONTENT_TYPE_NOT_SUPPORTED")
    trial = parts[0]["data"]
    trial_id, level = trial.get("trial_id"), trial.get("level")
    if not isinstance(trial_id, str) or not 1 <= len(trial_id) <= 200:
        raise DoorError(400, "trial_id must be text of 1 to 200 characters")
    if level is not None and type(level) is not int:
        raise DoorError(400, "level must be a whole number")
    if "input" not in trial or set(trial) - {"trial_id", "level", "input"}:
        raise DoorError(400, "The data part takes trial_id, level and input, and nothing else")
    reply = trials.once(agent.build_id, trial_id, level, trial["input"], lambda: decide(agent, trial["input"]))
    return {"message": {"messageId": str(uuid4()), "role": "ROLE_AGENT",
                        "parts": [{"data": reply, "mediaType": "application/json"}]}}


def agent_card(agent, origin):
    return {"name": "Ostermill reminder agent (sandbox)",
            "description": "Decides whether an overdue account of the fictional company Ostermill gets a drafted reminder "
                           "or is held for a person. A sandbox for tests: a trial changes nothing and nothing is sent.",
            "supportedInterfaces": [{"url": origin + BASE, "protocolBinding": "HTTP+JSON", "protocolVersion": VERSION}],
            "version": agent.build_id,
            "capabilities": {"streaming": False, "pushNotifications": False, "extendedAgentCard": False},
            "securitySchemes": {"testToken": {"httpAuthSecurityScheme": {"scheme": "Bearer"}}},
            "securityRequirements": [{"schemes": {"testToken": {"list": []}}}],
            "defaultInputModes": ["application/json"], "defaultOutputModes": ["application/json"],
            "skills": [{"id": "triage-overdue-account", "name": "Draft or hold",
                        "description": "Reads one fictional account record and answers draft or hold.",
                        "tags": ["receivables", "dunning", "sandbox"]}]}
