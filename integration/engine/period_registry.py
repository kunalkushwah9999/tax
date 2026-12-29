"""WP A15 year-parametric period registry and fail-closed loader (ADR-018).

Guarantees FY2025-26 returns never execute with another period's parameters,
and Tax Year 2026-27 (ITA 2025) remains strictly SCOPE_BLOCKED until WP F01
is VERIFIED and primary statutory text is confirmed.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

ENGINE_DIR = Path(__file__).resolve().parent
_DEFAULT_REPO_ROOT = ENGINE_DIR.parent.parent

PERIOD_REGISTRY: dict[str, dict[str, Any]] = {
    "FY2025-26": {
        "act": "ITA_1961",
        "assessment_year": "AY2026-27",
        "config_path": "integration/engine/config.json",
        "enabled": True,
        "status": "DRAFT_UNAPPROVED",
    },
    "TY2026-27": {
        "act": "ITA_2025",
        "assessment_year": None,
        "config_path": None,
        "enabled": False,
        "status": "SCOPE_BLOCKED",
        "reason_code": "PERIOD_NOT_ENABLED_PENDING_F01",
    },
}

_DEFAULT_CONFIG_PATHS: dict[str, Path] = {
    k: _DEFAULT_REPO_ROOT / str(v["config_path"])
    for k, v in PERIOD_REGISTRY.items()
    if v.get("config_path")
}


class PeriodResolutionError(ValueError):
    """Raised when a requested tax period is unknown or disabled."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def normalize_period_key(period_obj: dict[str, Any] | str) -> str:
    if isinstance(period_obj, str):
        s = period_obj.strip().upper()
        if s in ("2025-26", "FY2025-26"):
            return "FY2025-26"
        if s in ("2026-27", "TY2026-27", "FY2026-27"):
            return "TY2026-27"
        return s
    if not isinstance(period_obj, dict):
        raise PeriodResolutionError("INVALID_PERIOD", "period must be a string or object")
    act = str(period_obj.get("act") or "").upper()
    if act == "ITA_2025" or period_obj.get("tax_year"):
        ty = str(period_obj.get("tax_year") or period_obj.get("income_fy") or "")
        return ty if ty.startswith("TY") else f"TY{ty}"
    fy = str(period_obj.get("income_fy") or "")
    key = fy if fy.startswith("FY") else f"FY{fy}"
    if key == "FY2026-27":
        return "TY2026-27"
    return key


def resolve_period_config(period_obj: dict[str, Any] | str, repo_root: Path | None = None) -> dict[str, Any]:
    """Resolve config for an enabled period; never fall back across years."""
    key = normalize_period_key(period_obj)
    entry = PERIOD_REGISTRY.get(key)
    if entry is None:
        raise PeriodResolutionError("UNSUPPORTED_PERIOD", f"Unsupported tax period: {key}")
    if isinstance(period_obj, dict) and period_obj.get("act"):
        if str(period_obj["act"]).upper() != entry["act"]:
            raise PeriodResolutionError("ACT_PERIOD_MISMATCH", f"Period {key} requires act={entry['act']}, got {period_obj['act']}")
    if not entry.get("enabled"):
        raise PeriodResolutionError(str(entry.get("reason_code") or "PERIOD_DISABLED"), f"Period {key} is gated until WP F01 is VERIFIED.")
    cfg_path = _DEFAULT_CONFIG_PATHS[key] if repo_root is None else (repo_root / str(entry["config_path"]))
    return {
        "period_key": key,
        "act": entry["act"],
        "assessment_year": entry["assessment_year"],
        "config_path": cfg_path,
        "status": entry["status"],
    }
