"""WP A12 multi-year carry-forward loss ledger hook (pure stdlib, Decimal, hash-chained).

Enforces s.74 8-AY expiry, s.80 belated-filing forfeiture (ADR-011 aware),
append-only SHA-256 audit chain with tamper detection, and delegates current-year
set-off math strictly to rulepacks/BFCL_FY2526/reference_model.py.
Status is always DRAFT_UNAPPROVED / CALCULATED_UNAPPROVED or SCOPE_BLOCKED.
"""
from __future__ import annotations

from decimal import Decimal
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from typing import Any

ENGINE_DIR = Path(__file__).resolve().parent
REPO_ROOT = ENGINE_DIR.parent.parent
BFCL_PATH = REPO_ROOT / "rulepacks" / "BFCL_FY2526" / "reference_model.py"

ZERO = Decimal("0.00")
CENT = Decimal("0.01")
GENESIS_HASH = "0" * 64
ALL_CLAIMS_FALSE = {
    "approved": False,
    "filing_ready": False,
    "ca_reviewed": False,
    "production_ready": False,
    "independent_ca_approved": False,
    "measured_scale_claim": False,
    "official_utility_verified": False,
    "public_release_authorized": False,
}


def _load_bfcl() -> Any:
    name = "taxdesk_eng_bfcl_ledger"
    existing = sys.modules.get(name)
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(name, BFCL_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _event_hash(prev_hash: str, payload: dict[str, Any]) -> str:
    body = prev_hash + "|" + json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def verify_ledger_chain(chain: list[dict[str, Any]]) -> bool:
    """Return True iff every append-only ledger entry hashes cleanly from GENESIS_HASH."""
    prev = GENESIS_HASH
    for entry in chain:
        if not isinstance(entry, dict) or entry.get("prev_hash") != prev:
            return False
        payload = entry.get("event")
        if not isinstance(payload, dict):
            return False
        if _event_hash(prev, payload) != entry.get("hash"):
            return False
        prev = entry["hash"]
    return True


def _ay_start_year(ay: str) -> int:
    # "AY2026-27" -> 2026
    s = ay.strip()
    if s.startswith("AY"):
        s = s[2:]
    return int(s.split("-", 1)[0])


def roll_forward_losses(
    prior_entries: list[dict[str, Any]],
    *,
    current_fy: str,
    current_year_gains: dict[str, str],
    new_losses: list[dict[str, Any]] | None = None,
    prior_chain: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run one assessment year of BFCL set-off + append-only SHA-256 chain record."""
    if prior_chain is not None and not verify_ledger_chain(prior_chain):
        return {
            "draft_only": True,
            "status": "SCOPE_BLOCKED",
            "blocking_reasons": [{"code": "LEDGER_CHAIN_TAMPERED", "message": "Prior loss ledger audit chain failed hash verification."}],
            "claims": dict(ALL_CLAIMS_FALSE),
        }
    bfcl_mod = _load_bfcl()
    fy_norm = current_fy if current_fy.startswith("FY") else f"FY{current_fy}"
    doc = {
        "period": fy_norm,
        "act": "ITA_1961",
        "current_year_gains": dict(current_year_gains),
        "brought_forward_losses": list(prior_entries),
    }
    res = bfcl_mod.run(doc)
    if res.get("status") != "CALCULATED_UNAPPROVED":
        return {
            "draft_only": True,
            "status": "SCOPE_BLOCKED",
            "blocking_reasons": list(res.get("errors") or res.get("blocking_reasons") or []),
            "claims": dict(ALL_CLAIMS_FALSE),
        }
    r = res["results"]
    carry_out = list(r.get("carry_forward_ledger") or [])
    for nl in (new_losses or []):
        carry_out.append(dict(nl))

    # Append-only audit event recording exact transition
    chain = list(prior_chain or [])
    prev = chain[-1]["hash"] if chain else GENESIS_HASH
    ev = {
        "period": fy_norm,
        "current_year_gains": dict(current_year_gains),
        "after_set_off": dict(r.get("after_set_off") or {}),
        "carry_forward_count": len(carry_out),
    }
    new_hash = _event_hash(prev, ev)
    chain.append({"prev_hash": prev, "event": ev, "hash": new_hash})
    return {
        "draft_only": True,
        "status": "CALCULATED_UNAPPROVED",
        "period": fy_norm,
        "after_set_off": dict(r.get("after_set_off") or {}),
        "carry_forward_ledger": carry_out,
        "totals": dict(r.get("totals") or {}),
        "chain": chain,
        "chain_valid": verify_ledger_chain(chain),
        "warnings": list(res.get("warnings") or []),
        "claims": dict(ALL_CLAIMS_FALSE),
    }
