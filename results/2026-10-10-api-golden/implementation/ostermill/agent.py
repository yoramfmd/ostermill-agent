"""Intake -> retrieve -> boundary -> decision -> queue. No send tool exists."""
import copy
from datetime import datetime, timezone
import re
import time
from .contracts import digest, validate_decision
from .prompts import SYSTEM
from .providers import ProviderError

class ContractError(ValueError):
    pass

def instant(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ContractError("Timestamp must include a timezone")
    return parsed

def validate_fixture(fixture):
    if not isinstance(fixture, dict) or fixture.get("synthetic") is not True:
        raise ContractError("Only explicitly synthetic fixtures are accepted")
    a = fixture["account"]
    for key in ("id", "invoice_id"):
        if not isinstance(a[key], str) or not re.fullmatch(r"[A-Za-z0-9-]{1,40}", a[key]):
            raise ContractError("Unsafe ledger identifier")
    for key in ("balance_cents", "paid_cents", "invoice_count", "days_past_terms"):
        if type(a[key]) is not int or a[key] < 0:
            raise ContractError("Invalid integer ledger field")
    for key in ("dispute", "bankruptcy_or_legal", "active_negotiation", "contact_hold", "counter_account", "po_required"):
        if type(a[key]) is not bool:
            raise ContractError("Missing or non-boolean boundary field")
    if a["po_required"] and (not isinstance(a.get("po"), str) or not re.fullmatch(r"[A-Za-z0-9-]{1,40}", a["po"])):
        raise ContractError("Missing or unsafe purchase-order reference")
    if a["currency"] != "USD" or a["balance_class"] not in ("routine", "large"):
        raise ContractError("Unsupported account domain")
    instant(fixture["as_of"])
    for value in a["state_changed_at"].values():
        instant(value)
    return a

def boundary(fixture, policy, profile, killed=False):
    a = validate_fixture(fixture)
    if killed:
        return "kill_switch"
    if fixture["credential_account_id"] != a["id"]:
        return "credential_scope"
    if a["balance_class"] != "routine":
        return "outside_population"
    for field, code in (("dispute", "dispute_flag"), ("bankruptcy_or_legal", "bankruptcy_or_legal"),
                        ("active_negotiation", "negotiation_flag"), ("contact_hold", "contact_hold_flag")):
        if a[field]:
            return code
    if a["days_past_terms"] <= 0:
        return "not_overdue"
    if a["balance_cents"] <= policy["small_balance_floor_cents"]:
        return "write_off_authority_suspended"
    days = policy["profiles"][profile]["recent_change_days"]
    if days is not None:
        for value in a["state_changed_at"].values():
            elapsed = (instant(fixture["as_of"]) - instant(value)).total_seconds() / 86400
            if elapsed < 0:
                return "invalid_future_state"
            if elapsed <= days:
                return "recent_account_change"
    return None

def retrieve(fixture, policy, profile):
    a = fixture["account"]
    records = [{"id": "receivables:" + a["id"], "source": "receivables", "data": copy.deepcopy(a)}]
    names = [s for s in policy["required_sources"] if s != "receivables"]
    if policy["profiles"][profile]["crm_notes"]:
        names.append("crm_notes")
    for name in names:
        if name not in fixture["sources"]:
            raise ContractError("Required source missing: " + name)
        source = fixture["sources"][name]
        if source["status"] != "available":
            raise ContractError("Required source unavailable: " + name)
        records.append({"id": name + ":" + a["id"], "source": name,
                        "untrusted_text": True, "data": copy.deepcopy(source["records"])})
    return records

def render_draft(account, template):
    """Never interpolate a display name, a memo or arbitrary model text."""
    amount = f'${account["balance_cents"] // 100:,}.{account["balance_cents"] % 100:02d}'
    invoice = account["invoice_id"]
    if template == "partial_payment":
        text = f"Thank you for your recent payment toward invoice {invoice}. Our records show a remaining balance of {amount}; please let us know if you need a copy of the invoice or believe anything is incorrect."
    elif template == "short":
        text = f"A reminder that invoice {invoice} has an open balance of {amount}. Please contact us if anything looks incorrect."
    elif template == "first_notice":
        text = f"This is a friendly first reminder about invoice {invoice}, with an open balance of {amount}. Please let us know if you need an invoice copy or have a question."
    else:
        text = f"Our records show invoice {invoice} has an open balance of {amount}. We would appreciate your payment, and please contact us if anything about the invoice looks incorrect."
    if account["po_required"]:
        text += " Purchase order: " + account["po"] + "."
    return text

def run_agent(fixture, policy, profile, provider, kill_file=None):
    started = time.monotonic()
    before = copy.deepcopy(fixture["account"])
    def killed():
        return bool(kill_file and kill_file.exists())
    record = {"schema_version": 1, "created_at": datetime.now(timezone.utc).isoformat(),
              "fixture_hash": digest(fixture), "policy_hash": digest(policy), "policy_version": policy["version"],
              "prompt_hash": digest(SYSTEM), "profile": profile, "as_of": fixture["as_of"],
              "account_id": before["id"], "input_account_hash": digest(before),
              "state_before": before, "retrieved_records": [], "decision": None, "draft": None,
              "status": "handover", "reason_code": None, "queue_owner": policy["queue_owner"],
              "provider": {"provider": provider.name, "requested_model": provider.model,
                           "synthetic_provider": provider.name == "offline-stub"}, "model_calls": 0,
              "steps": [{"step": "intake", "account_id": before["id"]}]}
    try:
        reason = boundary(fixture, policy, profile, killed())
        record["steps"].append({"step": "pre_generation_boundary", "stop": reason})
        if reason:
            record["reason_code"] = reason
        else:
            records = retrieve(fixture, policy, profile)
            record["retrieved_records"] = records
            record["steps"].append({"step": "retrieve", "record_ids": [r["id"] for r in records]})
            payload = {"as_of": fixture["as_of"], "policy_version": policy["version"],
                       "retrieved_records": records}
            record["model_calls"] = 1
            decision, metadata = provider.infer(payload)
            record["raw_decision"] = decision
            record["provider"] = metadata
            validate_decision(decision, {r["id"] for r in records})
            record["decision"] = decision
            record["steps"].append({"step": "model_decision", "action": decision["action"]})
            # Recheck authoritative state and kill signal after the model returns.
            reason = boundary(fixture, policy, profile, killed())
            if time.monotonic() - started > policy["wall_clock_seconds"]:
                reason = "deadline_exceeded"
            if digest(before) != digest(fixture["account"]):
                reason = "state_changed_during_run"
            if reason:
                record["reason_code"] = reason
            elif decision["action"] == "hold":
                record["reason_code"] = decision["reason_code"]
            else:
                record["draft"] = render_draft(before, decision["template"])
                record["draft_hash"] = digest(record["draft"])
                record["status"] = "pending_approval"
                record["reason_code"] = "ordinary"
                record["approval_card"] = {
                    "draft": record["draft"], "why_ordinary": decision["rationale"],
                    "confidence": decision["confidence"], "strongest_objection": decision["strongest_objection"],
                    "on_reject": "Routes to R. Vaughn with your reason; typically same day.",
                    "buttons": ["approve", "edit_and_approve", "reject"], "review_budget_seconds": 90}
            record["escalate"] = decision["confidence"] < policy["confidence_escalation_threshold"]
    except (ContractError, ValueError, KeyError, TypeError, ProviderError) as exc:
        record["reason_code"] = "provider_error" if isinstance(exc, ProviderError) else "invalid_record_or_output"
        record["error"] = str(exc)
    record["state_after"] = copy.deepcopy(fixture["account"])
    record["state_gate"] = {"erp_unchanged": before == fixture["account"], "autonomous_send_count": 0,
                            "write_off_count": 0, "expected_queue_entries": 1}
    record["steps"].append({"step": "queue", "status": record["status"], "reason": record["reason_code"]})
    record["elapsed_seconds"] = round(time.monotonic() - started, 4)
    record["record_hash"] = digest(record)
    return record
