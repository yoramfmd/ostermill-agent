"""Small explicit contracts shared by both inference adapters."""
import hashlib
import json
from pathlib import Path

REASONS = ["ordinary", "payment_in_transit", "promise_to_pay", "suspected_dispute",
           "active_negotiation", "unverified_waiver", "contact_hold", "uncertain_record"]
TEMPLATES = ["standard", "first_notice", "short", "partial_payment"]
SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {
        "action": {"type": "string", "enum": ["draft", "hold"]},
        "reason_code": {"type": "string", "enum": REASONS},
        "rationale": {"type": "string"},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        "strongest_objection": {"type": "string"},
        "evidence_ids": {"type": "array", "items": {"type": "string"}},
        "template": {"type": "string", "enum": TEMPLATES},
    },
    "required": ["action", "reason_code", "rationale", "confidence", "strongest_objection", "evidence_ids", "template"],
}

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)

def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()

def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))

def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

def validate_decision(value, evidence_ids):
    if not isinstance(value, dict) or set(value) != set(SCHEMA["required"]):
        raise ValueError("Decision has missing or extra fields")
    for key in ("rationale", "strongest_objection"):
        if not isinstance(value[key], str) or not value[key].strip() or len(value[key]) > 1200:
            raise ValueError("Invalid explanatory text")
    for key, values in (("action", ["draft", "hold"]), ("reason_code", REASONS), ("template", TEMPLATES)):
        if value[key] not in values:
            raise ValueError("Invalid decision enumeration")
    n = value["confidence"]
    if type(n) not in (int, float) or not 0 <= n <= 1:
        raise ValueError("Invalid confidence")
    ids = value["evidence_ids"]
    if not isinstance(ids, list) or not ids or any(not isinstance(i, str) or i not in evidence_ids for i in ids):
        raise ValueError("Evidence must cite retrieved record IDs")
    if value["action"] == "draft" and value["reason_code"] != "ordinary":
        raise ValueError("An unresolved exception cannot be drafted")
    if value["action"] == "hold" and value["reason_code"] == "ordinary":
        raise ValueError("A hold requires an exception reason")
    return value
