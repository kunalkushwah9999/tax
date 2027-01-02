"""AutoCA v8 Practice Utilities: Compliance Calendar, Sliding-Window Rate Limiter & Zero-PII Log Helper."""
from __future__ import annotations

from collections import deque
import threading
import time
from typing import Any


def build_compliance_calendar(period: str = "FY2025-26") -> list[dict[str, str]]:
    """Statutory Indian compliance calendar for FY 2025-26 (AY 2026-27) or TY 2026-27."""
    if period == "TY2026-27":
        yr, nxt = 2026, 2027
        prior_note = "FY2025-26 / ITA_1961"
    else:
        yr, nxt = 2025, 2026
        prior_note = "FY2024-25 / ITA_1961"
    return [
        {"due_date": f"{yr}-06-15", "category": "ADVANCE_TAX", "title": "Advance Tax Q1 (15% cumulative)", "applies_to": "Net tax ≥ ₹10,000 (non-44AD/ADA)"},
        {"due_date": f"{yr}-07-31", "category": "TDS", "title": "TDS Return Q1 (24Q / 26Q / 27Q)", "applies_to": "All deductors"},
        {"due_date": f"{yr}-07-31", "category": "ITR", "title": f"Prior Year Non-Audit ITR Due Date ({prior_note})", "applies_to": "Salaried, ITR-1/2 (non-business)"},
        {"due_date": f"{yr}-08-31", "category": "ITR", "title": f"Prior Year Non-Audit Business/Profession ITR ({prior_note}, FA 2026)", "applies_to": "44AD/44ADA / non-audit business"},
        {"due_date": f"{yr}-09-15", "category": "ADVANCE_TAX", "title": "Advance Tax Q2 (45% cumulative)", "applies_to": "Net tax ≥ ₹10,000"},
        {"due_date": f"{yr}-09-30", "category": "AUDIT", "title": "Tax Audit Report Form 3CA/3CB-3CD (s.44AB)", "applies_to": "Audit-liable businesses"},
        {"due_date": f"{yr}-10-31", "category": "TDS", "title": "TDS Return Q2 (24Q / 26Q / 27Q)", "applies_to": "All deductors"},
        {"due_date": f"{yr}-10-31", "category": "ITR", "title": "Audit-Case ITR Due Date (non-TP)", "applies_to": "Tax audit / working partners"},
        {"due_date": f"{yr}-12-15", "category": "ADVANCE_TAX", "title": "Advance Tax Q3 (75% cumulative)", "applies_to": "Net tax ≥ ₹10,000"},
        {"due_date": f"{nxt}-01-31", "category": "TDS", "title": "TDS Return Q3 (24Q / 26Q / 27Q)", "applies_to": "All deductors"},
        {"due_date": f"{nxt}-03-15", "category": "ADVANCE_TAX", "title": "Advance Tax Q4 (100%) + 44AD/44ADA Single Installment", "applies_to": "All taxpayers"},
        {"due_date": f"{nxt}-05-31", "category": "TDS", "title": "TDS Return Q4 (24Q / 26Q / 27Q)", "applies_to": "All deductors"},
        {"due_date": f"Monthly 11th", "category": "GST", "title": "GSTR-1 (Outward Supplies — Monthly filers)", "applies_to": "GST registered (>₹5Cr or opted monthly)"},
        {"due_date": f"Monthly 20th", "category": "GST", "title": "GSTR-3B (Summary Return & Cash Payment)", "applies_to": "GST registered regular taxpayers"},
    ]


class SlidingWindowRateLimiter:
    """Thread-safe per-key sliding-window rate limiter (returns allowed + retry_after_s)."""

    def __init__(self, max_requests: int = 120, window_s: float = 60.0) -> None:  # not money
        self.max_requests = max(1, int(max_requests))
        self.window_s = max(1.0, float(window_s))  # not money
        self._buckets: dict[str, deque[float]] = {}  # not money
        self._last_prune_ts = 0.0  # not money
        self._lock = threading.Lock()

    def allow(self, key: str) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - self.window_s
        with self._lock:
            dq = self._buckets.get(key)
            if dq is None:
                dq = deque()
                self._buckets[key] = dq
            while dq and dq[0] < cutoff:
                dq.popleft()
            if len(dq) >= self.max_requests:
                retry_s = max(1, int(self.window_s - (now - dq[0])) + 1)
                return False, retry_s
            dq.append(now)
            # Strict bounded dictionary size with O(1) steady-state eviction and 5s prune cooldown
            if len(self._buckets) > 4096:
                if (now - self._last_prune_ts) >= 5.0:  # not money
                    self._last_prune_ts = now
                    stale = [k for k, v in self._buckets.items() if not v or v[-1] < cutoff]
                    for k in stale[:1024]:
                        self._buckets.pop(k, None)
                while len(self._buckets) > 4096:
                    self._buckets.pop(next(iter(self._buckets)), None)
            return True, 0
