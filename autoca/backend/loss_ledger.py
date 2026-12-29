"""Standalone Loss Set-Off, Carry-Forward, Expiry & Anti-Double-Utilization Ledger (Phase D)."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import hashlib
import json
from typing import Any

PAISE = 100

LOSS_RULES: dict[str, dict[str, Any]] = {
    "HP": {"cf_years": 8, "belated_allowed": True, "section": "s.71B", "same_head_only_bf": True},
    "BUSINESS_NON_SPEC": {"cf_years": 8, "belated_allowed": False, "section": "s.72/s.80", "same_head_only_bf": True},
    "SPECULATIVE": {"cf_years": 4, "belated_allowed": False, "section": "s.73/s.80", "same_head_only_bf": True},
    "STCL": {"cf_years": 8, "belated_allowed": False, "section": "s.74/s.80", "same_head_only_bf": True},
    "LTCL": {"cf_years": 8, "belated_allowed": False, "section": "s.74/s.80", "same_head_only_bf": True},
    "UNABSORBED_DEPRECIATION": {"cf_years": None, "belated_allowed": True, "section": "s.32(2)", "same_head_only_bf": False},
    "VDA_NON_CARRYFORWARD": {"cf_years": 0, "belated_allowed": False, "section": "s.115BBH", "same_head_only_bf": True},
}


def _to_paise_pos(val: Any, field: str) -> int:
    if isinstance(val, bool) or val in (None, ""):
        raise ValueError(f"{field} must be a non-negative finite decimal string")
    try:
        d = Decimal(str(val).replace(",", "").strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{field} invalid decimal: {val!r}") from exc
    if not d.is_finite() or d < 0:
        raise ValueError(f"{field} must be finite and >= 0")
    return int((d * Decimal(PAISE)).to_integral_exact()) if d.as_tuple().exponent >= -2 else int((d * Decimal(PAISE)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _fmt(paise: int) -> str:
    return f"{paise // PAISE}.{paise % PAISE:02d}"


def _parse_fy_start(fy: str) -> int:
    s = str(fy).strip().upper().replace("TY", "FY")
    if not s.startswith("FY") or len(s) < 6:
        raise ValueError(f"Expected FY label like 'FY2025-26', got {fy!r}")
    yr_s = s[2:6]
    if not (yr_s.isascii() and yr_s.isdigit()):
        raise ValueError(f"Invalid FY start year in {fy!r}")
    return int(yr_s)


@dataclass
class LossLot:
    lot_id: str
    origin_fy: str
    loss_type: str
    original_paise: int
    utilized_paise: int
    filed_within_due_date: bool
    expiry_fy_start: int | None
    rule_section: str

    @property
    def remaining_paise(self) -> int:
        return max(0, self.original_paise - self.utilized_paise)


class LossLedger:
    """Exact-paise loss ledger enforcing statutory expiry, s.80 belated lock & duplicate-claim prevention."""

    def __init__(self) -> None:
        self._lots: dict[str, LossLot] = {}
        self._seen_claims: set[str] = set()

    def register_loss(
        self,
        *,
        lot_id: str,
        origin_fy: str,
        loss_type: str,
        amount: Any,
        filed_within_due_date: bool = True,
    ) -> dict[str, Any]:
        if lot_id in self._lots:
            raise ValueError(f"Duplicate loss lot_id: {lot_id!r}")
        lt = str(loss_type).strip().upper()
        if lt not in LOSS_RULES:
            raise ValueError(f"Unsupported loss_type: {loss_type!r}")
        if not isinstance(filed_within_due_date, bool):
            raise ValueError("filed_within_due_date must be a boolean")
        paise = _to_paise_pos(amount, "loss amount")
        start_yr = _parse_fy_start(origin_fy)
        spec = LOSS_RULES[lt]
        expiry_start = None if spec["cf_years"] is None else (start_yr + int(spec["cf_years"]))
        lot = LossLot(
            lot_id=lot_id,
            origin_fy=f"FY{start_yr}-{str(start_yr + 1)[-2:]}",
            loss_type=lt,
            original_paise=paise,
            utilized_paise=0,
            filed_within_due_date=filed_within_due_date,
            expiry_fy_start=expiry_start,
            rule_section=str(spec["section"]),
        )
        self._lots[lot_id] = lot
        return self._lot_dict(lot)

    def apply_setoff(
        self,
        *,
        claim_id: str,
        target_fy: str,
        target_head: str,
        available_gain: Any,
        regime: str = "NEW",
    ) -> dict[str, Any]:
        """FIFO-by-expiry set-off preventing duplicate claims, expired losses, s.80 violations & s.71(2A) errors."""
        if not isinstance(claim_id, str) or not claim_id.strip():
            raise ValueError("claim_id must be a non-empty string")
        if claim_id in self._seen_claims:
            raise ValueError(f"Duplicate loss utilization claim_id rejected: {claim_id!r}")
        tgt_yr = _parse_fy_start(target_fy)
        head = str(target_head).strip().upper()
        reg = str(regime).strip().upper()
        rem_gain = _to_paise_pos(available_gain, "available_gain")
        trace: list[dict[str, str]] = []
        blocked: list[dict[str, str]] = []
        total_used = 0

        compatible: dict[str, frozenset[str]] = {
            "SALARY": frozenset(),  # BF losses and unabsorbed depreciation NEVER offset salary (s.71(2A)/s.72/s.32(2))
            "HP": frozenset({"HP", "UNABSORBED_DEPRECIATION"}),
            "BUSINESS_NON_SPEC": frozenset({"BUSINESS_NON_SPEC", "UNABSORBED_DEPRECIATION"}),
            "SPECULATIVE": frozenset({"BUSINESS_NON_SPEC", "SPECULATIVE", "UNABSORBED_DEPRECIATION"}),
            "STCG": frozenset({"STCL", "UNABSORBED_DEPRECIATION"}),
            "LTCG": frozenset({"STCL", "LTCL", "UNABSORBED_DEPRECIATION"}),
        }
        if head not in compatible:
            raise ValueError(f"Unsupported target_head: {target_head!r}")
        if reg not in ("NEW", "OLD"):
            raise ValueError(f"Unsupported regime: {regime!r} (expected NEW or OLD)")
        allowed_types = compatible[head]

        # Deterministic FIFO ordering: earliest finite expiry first, indefinite last, then lot_id
        for lot in sorted(self._lots.values(), key=lambda x: (99999 if x.expiry_fy_start is None else x.expiry_fy_start, x.lot_id)):
            if lot.remaining_paise == 0 or lot.loss_type not in allowed_types:
                continue
            spec = LOSS_RULES[lot.loss_type]
            if lot.loss_type == "VDA_NON_CARRYFORWARD":
                blocked.append({"lot_id": lot.lot_id, "code": "VDA_NO_CF_115BBH"})
                continue
            if lot.loss_type == "HP" and reg == "NEW":
                blocked.append({"lot_id": lot.lot_id, "code": "HP_BF_BLOCKED_NEW_REGIME"})
                continue
            if not lot.filed_within_due_date and not spec["belated_allowed"]:
                blocked.append({"lot_id": lot.lot_id, "code": "S80_BELATED_RETURN_BLOCK"})
                continue
            if lot.expiry_fy_start is not None and tgt_yr > lot.expiry_fy_start:
                blocked.append({"lot_id": lot.lot_id, "code": "LOSS_EXPIRED"})
                continue
            if tgt_yr < _parse_fy_start(lot.origin_fy):
                blocked.append({"lot_id": lot.lot_id, "code": "FUTURE_ORIGIN_LOSS"})
                continue
            if rem_gain == 0:
                continue
            use = min(rem_gain, lot.remaining_paise)
            lot.utilized_paise += use
            rem_gain -= use
            total_used += use
            trace.append({
                "lot_id": lot.lot_id,
                "loss_type": lot.loss_type,
                "origin_fy": lot.origin_fy,
                "rule_section": lot.rule_section,
                "utilized": _fmt(use),
                "remaining": _fmt(lot.remaining_paise),
            })

        self._seen_claims.add(claim_id)
        return {
            "claim_id": claim_id,
            "target_fy": target_fy,
            "target_head": head,
            "regime": reg,
            "total_utilized": _fmt(total_used),
            "remaining_gain": _fmt(rem_gain),
            "trace": trace,
            "blocked": blocked,
        }

    def snapshot(self) -> dict[str, Any]:
        lots = [self._lot_dict(lot) for lot in sorted(self._lots.values(), key=lambda x: (x.origin_fy, x.lot_id))]
        digest = hashlib.sha256(json.dumps(lots, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
        return {"lot_count": len(lots), "lots": lots, "ledger_sha256": digest}

    @staticmethod
    def _lot_dict(lot: LossLot) -> dict[str, Any]:
        return {
            "lot_id": lot.lot_id,
            "origin_fy": lot.origin_fy,
            "loss_type": lot.loss_type,
            "original_amount": _fmt(lot.original_paise),
            "utilized_amount": _fmt(lot.utilized_paise),
            "remaining_amount": _fmt(lot.remaining_paise),
            "filed_within_due_date": lot.filed_within_due_date,
            "expiry_fy": "INDEFINITE" if lot.expiry_fy_start is None else f"FY{lot.expiry_fy_start}-{str(lot.expiry_fy_start + 1)[-2:]}",
            "rule_section": lot.rule_section,
        }
