"""Per-tenant quotas, audit DENY rate cap & last-owner guard (WP C02, stdlib only)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


DEFAULT_LIMITS = {
    "returns_per_month": 200,
    "exports_per_day": 50,
    "uploads_per_day": 100,
    "compute_per_hour": 300,
    "audit_deny_per_source_min": 30,
}


@dataclass
class QuotaTracker:
    """In-memory deterministic quota & DENY-flood cap helper (Stage A companion to SQLite store)."""

    limits: dict[str, int] = field(default_factory=lambda: dict(DEFAULT_LIMITS))
    _counts: dict[tuple[str, str, str], int] = field(default_factory=dict)

    def check_and_consume(self, tenant_id: str, action: str, window_key: str) -> dict[str, Any]:
        cap = self.limits.get(action)
        if cap is None:
            return {"allowed": False, "code": "UNKNOWN_QUOTA_ACTION"}
        k = (tenant_id, action, window_key)
        cur = self._counts.get(k, 0)
        if cur >= cap:
            return {"allowed": False, "code": f"QUOTA_EXCEEDED_{action.upper()}", "limit": cap, "used": cur}
        self._counts[k] = cur + 1
        return {"allowed": True, "code": "OK", "limit": cap, "used": cur + 1}

    def should_record_audit_deny(self, source_key: str, window_key: str) -> bool:
        """Cap audit DENY writes per source to prevent audit-log flooding (app G-25)."""
        res = self.check_and_consume(source_key, "audit_deny_per_source_min", window_key)
        return bool(res["allowed"])


def can_remove_owner(active_owners: list[str], target_user_id: str) -> tuple[bool, str]:
    """Enforce last-owner protection in code (app G-10)."""
    remaining = [u for u in active_owners if u != target_user_id]
    if target_user_id in active_owners and len(remaining) == 0:
        return False, "LAST_OWNER_PROTECTED"
    return True, "OK"
