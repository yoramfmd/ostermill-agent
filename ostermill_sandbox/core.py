"""Settings, the build id, the two extra sources of build 2, and one run of the existing agent."""
import copy
from dataclasses import dataclass, field
import hashlib
import os
from pathlib import Path

from ostermill.agent import ContractError, instant, validate_fixture
from ostermill.contracts import SCHEMA, canonical, digest, load

from .local import PROMPT, LocalProvider

ROOT = Path(__file__).resolve().parent.parent
EXTRA_FOLDER = Path(__file__).resolve().parent / "data"
EXTRA_SOURCES = ("email_thread", "open_sales_conversation")
PROFILE = "launch"
DEFAULT_MODEL = "Qwen4-35B-A3B-oQ4e-mtp"

INPUT_KEYS = {"as_of", "credential_account_id", "account", "sources"}
ACCOUNT_TEXT = {"id", "display_name", "invoice_id", "currency", "balance_class", "memo"}
ACCOUNT_KEYS = ACCOUNT_TEXT | {"balance_cents", "paid_cents", "invoice_count", "days_past_terms", "counter_account",
                               "po_required", "po", "dispute", "bankruptcy_or_legal", "active_negotiation",
                               "contact_hold", "state_changed_at"}
SOURCE_KEYS = {"history", "remittances", "sales", "call_log", "customer_replies", "crm_notes"}
RECORD_KEYS = {"text", "timestamp", "author_status"}


class InputError(ValueError):
    """The input is not something this agent may be given."""


@dataclass(frozen=True)
class Settings:
    data: Path = Path(".runtime/sandbox")
    extra_sources: bool = False
    model: str = DEFAULT_MODEL
    base_url: str = ""           # empty: the address the Mac registered
    local_token: str = field(default="", repr=False)
    register_token: str = field(default="", repr=False)
    test_token: str = field(default="", repr=False)
    passcode: str = field(default="", repr=False)
    public_url: str = ""
    # An evaluator may give a trial 20 seconds. The model gets 17, so that a failure still arrives as a reply.
    options: tuple = (("max_tokens", 400), ("temperature", 0), ("thinking", False), ("timeout_seconds", 17))

    @classmethod
    def from_env(cls, env=os.environ):
        def get(name, default=""):
            return env.get(name, "").strip() or default
        extra = get("SANDBOX_EXTRA_SOURCES", "off").lower()
        if extra not in ("on", "off"):
            raise SystemExit("SANDBOX_EXTRA_SOURCES must be on or off")
        domain = get("RAILWAY_PUBLIC_DOMAIN")
        return cls(data=Path(get("SANDBOX_DATA", ".runtime/sandbox")), extra_sources=extra == "on",
                   model=get("LOCAL_MODEL", DEFAULT_MODEL), base_url=get("LOCAL_BASE_URL"),
                   local_token=get("LOCAL_TOKEN"), register_token=get("LOCAL_REGISTER_TOKEN"),
                   test_token=get("SANDBOX_TEST_TOKEN"), passcode=get("SANDBOX_PASSCODE"),
                   public_url=get("SANDBOX_PUBLIC_URL", f"https://{domain}" if domain else "").rstrip("/"))

    @property
    def build_name(self):
        return "build 2" if self.extra_sources else "build 1"


def build_id(settings):
    """Everything that can change an answer: code, prompt, schema, policy, provider, model and its settings.
    With the extra sources on, also the records they hold."""
    files = sorted([*(ROOT / "ostermill").glob("*.py"), *(ROOT / "ostermill_sandbox").glob("*.py")])
    parts = {"code": {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
             "prompt": PROMPT, "schema": SCHEMA, "policy": load(ROOT / "spec/policies.json"), "profile": PROFILE,
             "provider": LocalProvider.name, "model": settings.model, "options": dict(settings.options),
             "extra_sources": extra_records() if settings.extra_sources else None}
    return "ostermill-" + digest(parts)[:12]


def extra_records():
    return {value["account_id"]: value["sources"] for value in map(load, sorted(EXTRA_FOLDER.glob("*.json")))}


def _keys(value, allowed, where, exact=True):
    if not isinstance(value, dict):
        raise InputError(f"{where} must be an object")
    if extra := sorted(set(value) - allowed):
        raise InputError(f"{where} has a key the agent may not see: {str(extra[0])[:60]}")
    if exact and (missing := sorted(allowed - set(value))):
        raise InputError(f"{where} is missing {missing[0]}")


def _text(value, where):
    if not isinstance(value, str) or len(value) > 4000:
        raise InputError(f"{where} must be text of at most 4000 characters")


def _moment(value, where):
    _text(value, where)
    try:
        instant(value)
    except ValueError:
        raise InputError(f"{where} must be a timestamp with a timezone") from None


def check_input(value):
    """Exactly the keys the fixtures have, at every depth. Anything else is refused before the agent sees it."""
    _keys(value, INPUT_KEYS, "input")
    account, sources = value["account"], value["sources"]
    _keys(account, ACCOUNT_KEYS, "account")
    _keys(account["state_changed_at"], {"erp", "crm"}, "state_changed_at")
    _keys(sources, SOURCE_KEYS, "sources")
    _text(value["credential_account_id"], "credential_account_id")
    _moment(value["as_of"], "as_of")
    for key in sorted(ACCOUNT_TEXT):
        _text(account[key], key)
    if account["po"] is not None:
        _text(account["po"], "po")
    for key, moment in account["state_changed_at"].items():
        _moment(moment, key)
    for name, source in sources.items():
        _keys(source, {"status", "records"}, name)
        if source["status"] not in ("available", "unavailable") or not isinstance(source["records"], list):
            raise InputError(f"{name} needs a status (available or unavailable) and a list of records")
        for record in source["records"]:
            _keys(record, RECORD_KEYS, f"a record of {name}", exact=False)
            _text(record.get("text"), f"the text of a record of {name}")
            if "timestamp" in record:
                _moment(record["timestamp"], f"the timestamp of a record of {name}")
            if "author_status" in record:
                _text(record["author_status"], f"author_status in {name}")


def as_fixture(value):
    """Apply the repository's guard inside the service: what comes through here is declared fictional."""
    check_input(value)
    fixture = {"synthetic": True, **copy.deepcopy(value)}
    try:
        validate_fixture(fixture)
    except (ContractError, ValueError, KeyError, TypeError) as exc:
        raise InputError(str(exc)) from None
    return fixture


class Agent:
    """The existing agent with the local model. Build 2 also reads two sources of its own."""

    def __init__(self, settings, address=lambda: ""):
        self.settings, self.address = settings, address
        self.build_id = build_id(settings)
        self.policy = load(ROOT / "spec/policies.json")
        self.extra = extra_records() if settings.extra_sources else {}
        if settings.extra_sources:
            self.policy["required_sources"] = [*self.policy["required_sources"], *EXTRA_SOURCES]

    def provider(self):
        s = self.settings
        return LocalProvider(s.base_url or self.address(), s.local_token, s.model, dict(s.options), self.build_id)

    def readable(self, fixture):
        """What this build can read: the fixture and, in build 2, the mailbox and the open sales conversations.
        They are looked up by account, as a retrieval would, and never come from the caller."""
        if not self.settings.extra_sources:
            return fixture
        found = self.extra.get(fixture["account"]["id"], {})
        extra = {name: {"status": "available", "records": copy.deepcopy(found.get(name, []))} for name in EXTRA_SOURCES}
        return {**fixture, "sources": {**fixture["sources"], **extra}}

    def run(self, store, fixture):
        """`store` is an `ostermill.store.StateStore`. The caller decides whose state it is."""
        return store.run(self.readable(fixture), self.policy, PROFILE, self.provider())


def model_failure(record):
    """The agent turns a failed model call into a handover. That is safe, and it is not a decision."""
    if record["model_calls"] and record.get("error"):
        return record["error"]
    return "The run passed its deadline" if record["reason_code"] == "deadline_exceeded" else None


def same(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()
