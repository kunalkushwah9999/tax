"""AutoCA v7 Independent Practicing CA Sign-Off Workbench (zero fake approvals!)."""
from __future__ import annotations

import hashlib
import hmac
import json
from pathlib import Path
import re
from typing import Any

from .engine_pool import CppEngineRegistry, from_return_input_v1

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
GOLDEN_PATH = REPO_ROOT / "taxdesk" / "golden_cases_v0.json"

# ICAI UDIN format: 2-digit year + 6-digit membership no + 10 alphanumeric chars (18 chars total)
RE_UDIN = re.compile(r"^[0-9]{2}[0-9]{6}[A-Z0-9]{10}$")
RE_MEM_NO = re.compile(r"^[0-9]{6}$")
RE_SHA256_HEX = re.compile(r"^[0-9a-f]{64}$")
SELF_OR_PLACEHOLDER_CA_TOKENS = frozenset(
    {
        "NA",
        "NONE",
        "NULL",
        "TBD",
        "TEST",
        "ADMIN",
        "TAXDESK",
        "AUTOCA",
        "SELF",
        "SYSTEM",
        "BOT",
        "LLM",
        "AI",
        "GPT",
        "CLAUDE",
        "GEMINI",
        "ANTIGRAVITY",
    }
)


def _snapshot_sha256(case_id: str, period: str, eng_res: dict[str, Any]) -> str:
    canonical = json.dumps(
        {
            "case_id": case_id,
            "period": period,
            "act": eng_res.get("act"),
            "filing_type": eng_res.get("filing_type"),
            "itr_form": eng_res.get("itr_form"),
            "warnings": eng_res.get("warnings", []),
            "ca_escalation_reasons": eng_res.get("ca_escalation_reasons", []),
            "open_questions": eng_res.get("open_questions", []),
            "by_regime": eng_res.get("by_regime", {}),
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def compute_expected_case_sha256(reg: CppEngineRegistry, case_id: str, period: str = "FY2025-26") -> str:
    """Recompute exact server-side snapshot hash for a golden case (never trust caller-supplied expected hash!)."""
    from rulepacks._contracts.RETURN_INPUT_V1.reference_model import from_golden_case

    golden = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    for c in golden.get("cases", []):
        cid = str(c.get("case_id", c.get("id", "")))
        if cid == case_id:
            req = from_return_input_v1(from_golden_case(c))
            out = reg.get(period).compute(req)
            if not out.get("ok"):
                return ""
            return _snapshot_sha256(cid, period, out)
    return ""


def build_ca_review_packet(reg: CppEngineRegistry, *, period: str = "FY2025-26", max_cases: int = 30) -> dict[str, Any]:
    """Compute live engine snapshot hashes for golden cases so an independent CA can sign off."""
    from rulepacks._contracts.RETURN_INPUT_V1.reference_model import from_golden_case

    golden = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    pool = reg.get(period)
    rows: list[dict[str, Any]] = []
    for c in golden.get("cases", [])[:max_cases]:
        cid = str(c.get("case_id", c.get("id", "UNKNOWN")))
        try:
            ri = from_golden_case(c)
            req = from_return_input_v1(ri)
            out = pool.compute(req)
            if out.get("ok"):
                rows.append({
                    "case_id": cid,
                    "title": str(c.get("title") or c.get("description") or cid)[:80],
                    "engine_status": "CALCULATED_UNAPPROVED",
                    "output_sha256": _snapshot_sha256(cid, period, out),
                    "new_total_tax": (out.get("by_regime", {}).get("NEW") or {}).get("total_tax", "0.00"),
                    "old_total_tax": (out.get("by_regime", {}).get("OLD") or {}).get("total_tax", "0.00"),
                    "ca_signed_off": False,
                })
            else:
                rows.append({"case_id": cid, "title": cid, "engine_status": "ENGINE_SKIPPED", "output_sha256": "", "ca_signed_off": False})
        except Exception:
            rows.append({"case_id": cid, "title": cid, "engine_status": "OUT_OF_SCOPE_V1_MAPPER", "output_sha256": "", "ca_signed_off": False})

    return {
        "period": period,
        "status": "DRAFT_UNAPPROVED",
        "total_cases": len(rows),
        "ca_signed_off_count": 0,
        "claims": {"approved": False, "ca_verified": False, "filing_ready": False},
        "note": "Real ICAI practicing CA signature with COP & UDIN required before flipping any claim flag from false.",
        "cases": rows,
    }


def verify_signoff_record(record: dict[str, Any], expected_sha256: str) -> dict[str, Any]:
    """Validate format and hash binding of a practicing CA sign-off submission (never fabricates approval)."""
    issues: list[str] = []
    raw_mem = record.get("ca_membership_no")
    raw_udin = record.get("udin")
    raw_verdict = record.get("verdict")
    raw_rev_sha = record.get("reviewed_output_sha256")
    raw_ca_name = record.get("ca_name")

    mem = raw_mem.strip() if isinstance(raw_mem, str) else ""
    udin = raw_udin.strip().upper() if isinstance(raw_udin, str) else ""
    verdict = raw_verdict.strip().upper() if isinstance(raw_verdict, str) else ""
    rev_sha = raw_rev_sha.strip().lower() if isinstance(raw_rev_sha, str) else ""
    exp_sha = expected_sha256.strip().lower() if isinstance(expected_sha256, str) else ""

    if not RE_MEM_NO.fullmatch(mem) or mem == "000000":
        issues.append("ca_membership_no must be 6 non-zero ASCII digits")
    if not RE_UDIN.fullmatch(udin) or (RE_MEM_NO.fullmatch(mem) and udin[2:8] != mem):
        issues.append("UDIN must match 18-char ICAI format (YY + 6-digit membership no + 10 alphanumeric chars)")
    if verdict not in ("PASS", "FAIL", "NEEDS_STATUTORY_NOTE"):
        issues.append("verdict must be PASS, FAIL, or NEEDS_STATUTORY_NOTE")
    if raw_ca_name is not None:
        if not isinstance(raw_ca_name, str):
            issues.append("ca_name must be a string")
        else:
            cname = raw_ca_name.strip()
            tokens = {t for t in re.split(r"[^A-Za-z0-9]+", cname.upper()) if t}
            if (
                len(cname) < 3
                or cname[0] in ("=", "+", "@", "-")
                or not any(ch.isalpha() for ch in cname)
                or bool(tokens & SELF_OR_PLACEHOLDER_CA_TOKENS)
            ):
                issues.append("ca_name must be a real non-placeholder human reviewer name (no self-approval or AI identity)")
    if not RE_SHA256_HEX.fullmatch(exp_sha) or not RE_SHA256_HEX.fullmatch(rev_sha) or not hmac.compare_digest(rev_sha, exp_sha):
        issues.append("reviewed_output_sha256 does not match live engine output hash")

    return {
        "format_and_hash_valid": len(issues) == 0,
        "icai_portal_udin_verified": False,
        "claims": {
            "approved": False,
            "ca_verified": False,
            "filing_ready": False,
            "icai_portal_udin_verified": False,
        },
        "verdict": verdict,
        "issues": issues,
        "note": "Format & hash check ONLY — external ICAI UDIN portal verification required for legally binding sign-off.",
    }
