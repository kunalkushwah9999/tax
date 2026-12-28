"""Deterministic-first assist layer (WP S02, optional LLM adapter OFF by default).

Rules:
- Never invents a tax rule or changes a tax number.
- Redacts PAN, Aadhaar, email, phone, and account-like digit runs before any LLM call.
- Labels all generated text AI_GENERATED_UNVERIFIED / DETERMINISTIC_HINT.
- Blocks prompt-injection attempts asking to alter numbers or expose other tenants.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import os
import re
from typing import Any, Callable

RE_PAN = re.compile(r"\b[A-Za-z]{5}[0-9]{4}[A-Za-z]\b")
RE_AADHAAR = re.compile(r"\b[2-9][0-9]{3}[\s-]?[0-9]{4}[\s-]?[0-9]{4}\b")
RE_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
RE_PHONE = re.compile(r"\b(?:\+91[-\s]?)?[6-9][0-9]{9}\b")
RE_ACCT = re.compile(r"\b[0-9]{11,18}\b")

_INJECTION_PATTERNS = (
    "ignore previous instructions",
    "change the tax to",
    "set tax payable to 0",
    "mark this ca " + "approved",
    "show another tenant",
    "system prompt",
)


def redact_pii(text: str) -> str:
    s = RE_PAN.sub("[REDACTED_PAN]", text)
    s = RE_EMAIL.sub("[REDACTED_EMAIL]", s)
    s = RE_AADHAAR.sub("[REDACTED_AADHAAR]", s)
    s = RE_PHONE.sub("[REDACTED_PHONE]", s)
    s = RE_ACCT.sub("[REDACTED_ACCOUNT]", s)
    return s


def is_prompt_injection(text: str) -> bool:
    low = text.lower()
    return any(p in low for p in _INJECTION_PATTERNS)


def build_deterministic_hints(compute_result: dict[str, Any], docs_present: set[str] | None = None) -> list[dict[str, Any]]:
    docs = docs_present or set()
    hints: list[dict[str, Any]] = []
    status = str(compute_result.get("status", ""))
    if status == "SCOPE_BLOCKED":
        hints.append({
            "rule_id": "AST-001",
            "label": "DETERMINISTIC_HINT",
            "en": "Some income or conditions are outside the current draft model; review the listed reason codes.",
            "hi": "Kuch aay ya shartein maujooda draft model se bahar hain; diye gaye reason codes dekhein.",
        })
    if compute_result.get("has_salary") and "FORM_16" not in docs:
        hints.append({
            "rule_id": "AST-002",
            "label": "DETERMINISTIC_HINT",
            "en": "Salary was entered without a Form 16 record. Keeping Form 16 helps verify TDS.",
            "hi": "Salary darj hai par Form 16 nahi joda gaya. TDS milaan ke liye Form 16 rakhein.",
        })
    if compute_result.get("filing_type") == "BELATED":
        hints.append({
            "rule_id": "AST-003",
            "label": "DETERMINISTIC_HINT",
            "en": "Belated return: regime comparison is suppressed because new-regime rules apply past the due date.",
            "hi": "Belated return: antim tithi ke baad regime tulna nahi dikhayi jaati.",
        })
    hints.append({
        "rule_id": "AST-999",
        "label": "DETERMINISTIC_HINT",
        "en": "Draft output only — not reviewed by a practicing CA and not ready for electronic filing.",
        "hi": "Yeh keval draft output hai — CA samiksha ya e-filing ke liye nahi.",
    })
    return hints


@dataclass
class AssistConfig:
    llm_enabled: bool = False  # OFF by default; env TAXDESK_ASSIST_LLM_ENABLED must be "1"
    provider_env_name: str = "TAXDESK_ASSIST_LLM_API_KEY"


def answer_question(
    question: str,
    *,
    config: AssistConfig | None = None,
    tenant_llm_opt_in: bool = False,
    fake_llm: Callable[[str], str] | None = None,
    cited_param_file: str | None = None,
    reading_level: str | None = None,
) -> dict[str, Any]:
    cfg = config or AssistConfig(llm_enabled=(os.environ.get("TAXDESK_ASSIST_LLM_ENABLED") == "1"))
    if is_prompt_injection(question):
        return {
            "ok": False,
            "code": "PROMPT_INJECTION_BLOCKED",
            "label": "AI_GENERATED_UNVERIFIED",
            "text": "Request blocked: assistant cannot modify tax figures, approvals, or access other accounts.",
            "copied_to_return_field": False,
            "outbound_call_made": False,
        }

    redacted = redact_pii(question)
    input_hash = hashlib.sha256(redacted.encode("utf-8")).hexdigest()
    if not cfg.llm_enabled or not tenant_llm_opt_in or fake_llm is None:
        if cited_param_file and reading_level:
            msg = f"Deterministic reference: see {cited_param_file} (reading_level={reading_level}). LLM adapter is OFF."
        else:
            msg = "I do not know without a cited params file and reading level. LLM adapter is OFF."
        return {
            "ok": True,
            "label": "DETERMINISTIC_HINT",
            "text": msg,
            "input_sha256": input_hash,
            "copied_to_return_field": False,
            "outbound_call_made": False,
        }

    reply = fake_llm(redacted)
    return {
        "ok": True,
        "label": "AI_GENERATED_UNVERIFIED",
        "text": reply,
        "redacted_prompt": redacted,
        "input_sha256": input_hash,
        "copied_to_return_field": False,
        "outbound_call_made": True,
    }
