"""SQLite WAL multi-tenant store implementing TaxDesk S4/S5 persistence contracts (stdlib only)."""
from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
import re
import secrets
import sqlite3
import threading
import time
from typing import Any

from .ids import (
    generate_totp_secret,
    hash_password,
    hash_token,
    hmac_hex,
    is_valid_id,
    new_bearer_token,
    new_id,
    sign_cursor,
    verify_cursor,
    verify_password,
    verify_totp_code,
)
from .strict_json import PARAMS, RE_EMAIL_SIMPLE, RE_PAN, RequestEdgeError

ZERO_HEX64 = "0" * 64
_RE_PAN_SUB = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
_RE_EMAIL_SUB = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PURPOSES = ("ACCOUNT_AND_TAX_PREPARATION", "PRODUCT_ANALYTICS", "MARKETING_COMMUNICATION")
OPENAPI_CLAIMS_FALSE = {
    "approved": False,
    "filing_ready": False,
    "ca_reviewed": False,
    "production_ready": False,
}

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS tenants (
  id TEXT PRIMARY KEY,
  kind TEXT NOT NULL CHECK (kind IN ('INDIVIDUAL','FIRM','PLATFORM')),
  display_name TEXT,
  status TEXT NOT NULL CHECK (status IN ('ACTIVE','SUSPENDED','PENDING_ERASURE','ERASED')),
  audit_seq INTEGER NOT NULL DEFAULT 0,
  audit_head TEXT NOT NULL,
  version INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
  id TEXT PRIMARY KEY,
  email_lc TEXT NOT NULL UNIQUE,
  display_name TEXT,
  password_hash TEXT NOT NULL,
  totp_secret TEXT,
  totp_enabled INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL CHECK (status IN ('ACTIVE','LOCKED','DISABLED','ERASED')),
  failed_logins INTEGER NOT NULL DEFAULT 0,
  locked_until_ms INTEGER,
  last_login_at TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS memberships (
  tenant_id TEXT NOT NULL,
  user_id TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('INDIVIDUAL','FIRM_OWNER','FIRM_ADMIN','STAFF','PLATFORM_OPS')),
  status TEXT NOT NULL CHECK (status IN ('ACTIVE','INVITED','DEACTIVATED')),
  version INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  PRIMARY KEY (tenant_id, user_id),
  FOREIGN KEY (tenant_id) REFERENCES tenants(id),
  FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS sessions (
  token_hash BLOB PRIMARY KEY,
  user_id TEXT NOT NULL,
  tenant_id TEXT NOT NULL,
  role TEXT NOT NULL,
  created_at TEXT NOT NULL,
  last_seen_ms INTEGER NOT NULL,
  idle_expires_ms INTEGER NOT NULL,
  absolute_expires_ms INTEGER NOT NULL,
  revoked_ms INTEGER,
  ip_hmac TEXT
);

CREATE TABLE IF NOT EXISTS consent_events (
  id TEXT PRIMARY KEY,
  tenant_id TEXT NOT NULL,
  user_id TEXT NOT NULL,
  purpose TEXT NOT NULL CHECK (purpose IN ('ACCOUNT_AND_TAX_PREPARATION','PRODUCT_ANALYTICS','MARKETING_COMMUNICATION')),
  state TEXT NOT NULL CHECK (state IN ('GRANTED','WITHDRAWN')),
  notice_version TEXT NOT NULL,
  at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS data_requests (
  id TEXT PRIMARY KEY,
  tenant_id TEXT NOT NULL,
  user_id TEXT NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('EXPORT','ERASURE')),
  state TEXT NOT NULL CHECK (state IN ('REQUESTED','COOLING_OFF','RUNNING','DONE','CANCELLED','FAILED')),
  reason TEXT,
  requested_at TEXT NOT NULL,
  run_after TEXT,
  done_at TEXT
);

CREATE TABLE IF NOT EXISTS clients (
  tenant_id TEXT NOT NULL,
  id TEXT NOT NULL,
  display_name TEXT NOT NULL,
  external_ref TEXT,
  pan_masked TEXT,
  status TEXT NOT NULL CHECK (status IN ('ACTIVE','ARCHIVED','PENDING_ERASURE')),
  version INTEGER NOT NULL DEFAULT 1,
  deleted_at TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  PRIMARY KEY (tenant_id, id)
);

CREATE TABLE IF NOT EXISTS client_assignments (
  tenant_id TEXT NOT NULL,
  client_id TEXT NOT NULL,
  user_id TEXT NOT NULL,
  version INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL,
  PRIMARY KEY (tenant_id, client_id, user_id)
);

CREATE TABLE IF NOT EXISTS tax_returns (
  tenant_id TEXT NOT NULL,
  id TEXT NOT NULL,
  client_id TEXT,
  period TEXT NOT NULL,
  regime_pref TEXT NOT NULL CHECK (regime_pref IN ('NEW','OLD','COMPARE')),
  status TEXT NOT NULL CHECK (status IN ('DRAFT_UNAPPROVED','CALCULATED_UNAPPROVED','SCOPE_BLOCKED')),
  label TEXT,
  version INTEGER NOT NULL DEFAULT 1,
  deleted_at TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  PRIMARY KEY (tenant_id, id)
);

CREATE TABLE IF NOT EXISTS income_inputs (
  tenant_id TEXT NOT NULL,
  return_id TEXT NOT NULL,
  ici_json TEXT NOT NULL,
  ici_sha256 TEXT NOT NULL,
  version INTEGER NOT NULL DEFAULT 1,
  updated_at TEXT NOT NULL,
  PRIMARY KEY (tenant_id, return_id)
);

CREATE TABLE IF NOT EXISTS compute_runs (
  tenant_id TEXT NOT NULL,
  id TEXT NOT NULL,
  return_id TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('CALCULATED_UNAPPROVED','SCOPE_BLOCKED')),
  input_sha256 TEXT NOT NULL,
  pack_manifest_json TEXT NOT NULL,
  result_json TEXT NOT NULL,
  created_at TEXT NOT NULL,
  created_by TEXT NOT NULL,
  PRIMARY KEY (tenant_id, id)
);

CREATE TABLE IF NOT EXISTS documents (
  tenant_id TEXT NOT NULL,
  id TEXT NOT NULL,
  return_id TEXT NOT NULL,
  client_id TEXT,
  doc_type TEXT NOT NULL,
  file_name TEXT,
  content_type TEXT,
  size_bytes INTEGER,
  sha256 TEXT,
  status TEXT NOT NULL CHECK (status IN ('REQUESTED','RECEIVED','REJECTED','NOT_APPLICABLE')),
  version INTEGER NOT NULL DEFAULT 1,
  deleted_at TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  PRIMARY KEY (tenant_id, id)
);

CREATE TABLE IF NOT EXISTS idempotency_keys (
  tenant_id TEXT NOT NULL,
  user_id TEXT NOT NULL,
  route_template TEXT NOT NULL,
  idem_key TEXT NOT NULL,
  fingerprint TEXT NOT NULL,
  state TEXT NOT NULL CHECK (state IN ('IN_PROGRESS','DONE')),
  status_code INTEGER,
  response_json TEXT,
  created_ms INTEGER NOT NULL,
  expires_ms INTEGER NOT NULL,
  PRIMARY KEY (tenant_id, user_id, route_template, idem_key)
);

CREATE TABLE IF NOT EXISTS audit_events (
  tenant_id TEXT NOT NULL,
  seq INTEGER NOT NULL,
  ts TEXT NOT NULL,
  actor_user_id TEXT,
  actor_role TEXT NOT NULL,
  action TEXT NOT NULL,
  resource_type TEXT NOT NULL,
  resource_id TEXT,
  outcome TEXT NOT NULL CHECK (outcome IN ('ALLOW','DENY','ERROR')),
  request_id TEXT NOT NULL,
  ip_hmac TEXT,
  detail_json TEXT NOT NULL,
  prev_hash TEXT NOT NULL,
  hash TEXT NOT NULL,
  PRIMARY KEY (tenant_id, seq)
);

CREATE TABLE IF NOT EXISTS pricing_versions (
  version INTEGER PRIMARY KEY,
  ca_fee_paise INTEGER NOT NULL CHECK (ca_fee_paise >= 0),
  platform_fee_paise INTEGER NOT NULL CHECK (platform_fee_paise >= 0),
  ai_agent_fee_paise INTEGER NOT NULL DEFAULT 0 CHECK (ai_agent_fee_paise = 0),
  currency TEXT NOT NULL CHECK (currency = 'INR'),
  note TEXT,
  created_by TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS credit_ledger (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL,
  delta_paise INTEGER NOT NULL CHECK (delta_paise != 0),
  reason TEXT NOT NULL,
  quote_id TEXT,
  created_by TEXT NOT NULL,
  created_at TEXT NOT NULL,
  FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS ca_assist_quotes (
  id TEXT PRIMARY KEY,
  tenant_id TEXT NOT NULL,
  user_id TEXT NOT NULL,
  return_id TEXT,
  action TEXT NOT NULL CHECK (action IN ('ACCEPT','DECLINE')),
  pricing_version INTEGER NOT NULL,
  ca_fee_paise INTEGER NOT NULL CHECK (ca_fee_paise >= 0),
  platform_fee_paise INTEGER NOT NULL CHECK (platform_fee_paise >= 0),
  ai_agent_fee_paise INTEGER NOT NULL DEFAULT 0 CHECK (ai_agent_fee_paise = 0),
  eligible_credit_paise INTEGER NOT NULL CHECK (eligible_credit_paise >= 0),
  net_payable_paise INTEGER NOT NULL CHECK (net_payable_paise >= 0),
  live_payment_released INTEGER NOT NULL DEFAULT 0 CHECK (live_payment_released = 0),
  created_at TEXT NOT NULL,
  FOREIGN KEY (pricing_version) REFERENCES pricing_versions(version)
);

CREATE TABLE IF NOT EXISTS refund_records (
  id TEXT PRIMARY KEY,
  quote_id TEXT NOT NULL,
  user_id TEXT NOT NULL,
  amount_paise INTEGER NOT NULL CHECK (amount_paise > 0),
  reason TEXT NOT NULL,
  created_by TEXT NOT NULL,
  created_at TEXT NOT NULL,
  FOREIGN KEY (quote_id) REFERENCES ca_assist_quotes(id)
);
"""

_RE_NONNEG_MONEY = re.compile(r"^(0|[1-9][0-9]{0,9})\.([0-9]{2})\Z")
COMPLAINT_EMAIL_PLACEHOLDER = "grievance-placeholder@example.invalid"


def _paise_to_str(paise: int) -> str:
    sign = "-" if paise < 0 else ""
    ap = abs(int(paise))
    return f"{sign}{ap // 100}.{ap % 100:02d}"


def _parse_nonneg_paise(raw: Any, field: str, *, require_positive: bool = False) -> int:
    if not isinstance(raw, str):
        raise RequestEdgeError(422, "VALIDATION_FAILED", f"{field} must be a 2-decimal rupee string", [{"pointer": f"/{field}", "code": "WRONG_TYPE"}])
    m = _RE_NONNEG_MONEY.fullmatch(raw)
    if m is None:
        raise RequestEdgeError(422, "VALIDATION_FAILED", f"{field} must match non-negative 0.00 format", [{"pointer": f"/{field}", "code": "BAD_FORMAT"}])
    paise = int(m.group(1)) * 100 + int(m.group(2))
    if require_positive and paise <= 0:
        raise RequestEdgeError(422, "VALIDATION_FAILED", f"{field} must be greater than 0.00", [{"pointer": f"/{field}", "code": "MIN_VALUE"}])
    return paise


def _utc_iso(ms: int) -> str:
    dt = datetime.fromtimestamp(ms / 1000.0, tz=timezone.utc)  # not money
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{ms % 1000:03d}Z"


def _default_empty_ici(period_code: str, regime_pref: str) -> dict[str, Any]:
    """Valid minimal RETURN_INPUT_V1 v1 document stored automatically on return creation."""
    reg_map = {"NEW": "NEW", "OLD": "OLD", "COMPARE": "BOTH"}
    return {
        "return_input_version": "1.0",
        "period": {
            "act": "ITA_1961",
            "income_fy": "2025-26",
            "assessment_year": "2026-27",
            "tax_year": None,
        },
        "taxpayer": {"type": "INDIVIDUAL", "residency": "ROR", "dob": "1995-01-01"},
        "regime": reg_map.get(regime_pref, "BOTH"),
        "filing": {"return_type": "ORIGINAL", "filing_date": None, "due_date": None},
        "salary_by_employer": [{"id": "EMPLOYER_1", "gross_salary_before_standard_deduction": "0.00"}],
        "interest": {"eligible_savings": "0.00", "eligible_bank_fd": "0.00", "nonqualifying_deposit": "0.00"},
        "house_properties": [],
        "other_sources": {
            "interest_savings": "0.00",
            "interest_deposits": "0.00",
            "interest_refund": "0.00",
            "dividends": "0.00",
            "family_pension": "0.00",
            "gifts_non_relative_total": "0.00",
            "winnings": "0.00",
        },
        "deductions": {"80C": "0.00", "80D": "0.00", "80CCD_1B": "0.00"},
        "exempt_income_for_rate": {"agricultural": "0.00"},
        "credits": {"tds": "0.00", "tcs": "0.00", "advance_tax": "0.00", "self_assessment_tax": "0.00"},
        "fact_status": {
            "salary": "CONFIRMED",
            "interest": "CONFIRMED",
            "house_property": "CONFIRMED",
            "other_sources": "CONFIRMED",
            "deductions": "CONFIRMED",
            "credits": "CONFIRMED",
        },
        "completeness": {"income_completeness": "CONFIRMED", "deduction_inventory_complete": True},
        "screening": {
            "business_income": False,
            "capital_gains": False,
            "house_property_income": False,
            "family_pension": False,
            "foreign_income": False,
            "foreign_assets": False,
            "foreign_signing_authority": False,
            "company_director": False,
            "unlisted_equity": False,
            "deferred_esop_tax": False,
            "tds_194N": False,
            "brought_forward_losses": False,
            "carry_forward_losses": False,
            "vda_income": False,
            "lottery_or_special_rate_income": False,
            "agricultural_income": False,
            "salary_exemptions_or_professional_tax": False,
            "employer_nps_deduction": False,
            "other_unmodelled_income_or_deduction": False,
        },
    }


def _mask_pan(pan: str | None) -> str | None:
    if not pan:
        return None
    # Show only the 4 digits at positions 5..8 per OpenAPI Client schema: *****1234*
    return f"*****{pan[5:9]}*"


def _canonical_sha256(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")).hexdigest()


class TaxDeskStore:
    """Thread-safe multi-tenant SQLite store enforcing TaxDesk platform contracts."""

    def __init__(
        self,
        db_path: str = ":memory:",
        *,
        pbkdf2_iterations: int | None = None,
        hmac_secret: bytes | None = None,
        clock_fn: Any | None = None,
    ) -> None:
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        if db_path != ":memory:":
            self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.execute("PRAGMA busy_timeout=5000")
        self._conn.executescript(SCHEMA_SQL)

        self.pbkdf2_iterations = int(PARAMS["auth.pbkdf2.iterations"]) if pbkdf2_iterations is None else int(pbkdf2_iterations)
        self._hmac_key = hmac_secret if hmac_secret is not None else secrets.token_bytes(32)
        self._clock = clock_fn if clock_fn is not None else (lambda: int(time.time() * 1000))
        self._ip_failures: dict[str, list[int]] = {}
        self._rate_buckets: dict[str, list[int]] = {}
        self._ops_metrics = {"started_ms": self._clock(), "requests_total": 0, "errors_5xx_total": 0}
        self._dummy_hash = hash_password("DummyTimingSafe#123456", self.pbkdf2_iterations)
        self._conn.execute(
            """INSERT OR IGNORE INTO pricing_versions
               (version, ca_fee_paise, platform_fee_paise, ai_agent_fee_paise, currency, note, created_by, created_at)
               VALUES (1, 49900, 9900, 0, 'INR', 'DRAFT_SYNTHETIC_DEFAULT_NOT_LIVE_PRICING', 'system', ?)""",
            (_utc_iso(self.now_ms()),),
        )

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def now_ms(self) -> int:
        return int(self._clock())

    def bump_request_metric(self, is_5xx: bool = False) -> None:
        with self._lock:
            self._ops_metrics["requests_total"] += 1
            if is_5xx:
                self._ops_metrics["errors_5xx_total"] += 1

    MAX_TRACKED_KEYS = 4096

    @staticmethod
    def _bound_bucket_map(mapping: dict[str, list[int]], cutoff: int, cap: int) -> None:
        if len(mapping) < cap:
            return
        stale_keys = [k for k, vals in mapping.items() if not vals or vals[-1] <= cutoff]
        for k in stale_keys:
            mapping.pop(k, None)
        while len(mapping) >= cap:
            oldest_k = min(mapping, key=lambda k: mapping[k][-1] if mapping[k] else 0)
            mapping.pop(oldest_k, None)

    def _record_ip_failure(self, ip_k: str, ts_ms: int, window_ms: int) -> None:
        cutoff = ts_ms - window_ms
        with self._lock:
            hits = [t for t in self._ip_failures.get(ip_k, []) if t > cutoff]
            if not hits:
                self._bound_bucket_map(self._ip_failures, cutoff, self.MAX_TRACKED_KEYS)
            hits.append(ts_ms)
            self._ip_failures[ip_k] = hits

    def check_rate_limit(self, key: str, limit: int, window_ms: int) -> None:
        """Sliding window rate limit raising 429 RATE_LIMITED with bounded memory."""
        now = self.now_ms()
        cutoff = now - window_ms
        with self._lock:
            hits = [t for t in self._rate_buckets.get(key, []) if t > cutoff]
            if len(hits) >= limit:
                raise RequestEdgeError(429, "RATE_LIMITED", "Rate limit exceeded; retry later")
            if not hits and key not in self._rate_buckets:
                self._bound_bucket_map(self._rate_buckets, cutoff, self.MAX_TRACKED_KEYS)
            hits.append(now)
            self._rate_buckets[key] = hits

    def prune_expired_records(self) -> dict[str, int]:
        """Remove expired idempotency keys and expired/revoked sessions without touching active state."""
        now = self.now_ms()
        with self._lock:
            self._begin()
            try:
                cur_i = self._conn.execute("DELETE FROM idempotency_keys WHERE expires_ms <= ?", (now,))
                cur_s = self._conn.execute("DELETE FROM sessions WHERE revoked_ms IS NOT NULL OR absolute_expires_ms <= ?", (now,))
                self._commit()
                return {
                    "idempotency_deleted": max(0, int(cur_i.rowcount or 0)),
                    "sessions_deleted": max(0, int(cur_s.rowcount or 0)),
                }
            except Exception:
                self._rollback()
                raise

    def _begin(self) -> None:
        self._conn.execute("BEGIN IMMEDIATE")

    def _commit(self) -> None:
        self._conn.execute("COMMIT")

    def _rollback(self) -> None:
        try:
            self._conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    def _ip_tag(self, ip: str) -> str:
        return hmac_hex(self._hmac_key, ip.encode("utf-8"))[:32]

    # ------------------------- audit hash chain -------------------------
    def _append_audit(
        self,
        *,
        tenant_id: str,
        actor_user_id: str | None,
        actor_role: str,
        action: str,
        resource_type: str,
        resource_id: str | None,
        outcome: str,
        request_id: str,
        ip: str = "127.0.0.1",
        detail: dict[str, Any] | None = None,
        ts_ms: int | None = None,
    ) -> None:
        ms = self.now_ms() if ts_ms is None else ts_ms
        ts = _utc_iso(ms)
        row = self._conn.execute("SELECT audit_seq, audit_head FROM tenants WHERE id = ?", (tenant_id,)).fetchone()
        if row is None:
            return
        seq = int(row["audit_seq"]) + 1
        prev_hash = str(row["audit_head"])
        # Scrub detail to scalar/field-count strings only and strip PII/secrets
        safe_detail: dict[str, str] = {}
        if detail:
            sensitive_keys = ("email", "pan", "password", "secret", "token", "totp", "cookie", "auth")
            for k in sorted(detail)[:20]:
                ks = str(k)[:40]
                if any(sk in ks.lower() for sk in sensitive_keys):
                    safe_detail[ks] = "[REDACTED]"
                else:
                    vs = _RE_PAN_SUB.sub("[PAN_REDACTED]", str(detail[k])[:200])
                    vs = _RE_EMAIL_SUB.sub("[EMAIL_REDACTED]", vs)
                    safe_detail[ks] = vs
        detail_json = json.dumps(safe_detail, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        chain_input = (
            f"{tenant_id}|{seq}|{ts}|{actor_user_id or ''}|{actor_role}|{action}|"
            f"{resource_type}|{resource_id or ''}|{outcome}|{request_id}|{detail_json}|{prev_hash}"
        ).encode("utf-8")
        ev_hash = hashlib.sha256(chain_input).hexdigest()
        ip_h = self._ip_tag(ip)
        self._conn.execute(
            """INSERT INTO audit_events
               (tenant_id, seq, ts, actor_user_id, actor_role, action, resource_type, resource_id, outcome, request_id, ip_hmac, detail_json, prev_hash, hash)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (tenant_id, seq, ts, actor_user_id, actor_role, action, resource_type, resource_id, outcome, request_id, ip_h, detail_json, prev_hash, ev_hash),
        )
        self._conn.execute("UPDATE tenants SET audit_seq = ?, audit_head = ? WHERE id = ?", (seq, ev_hash, tenant_id))

    def list_audit_events(
        self,
        *,
        tenant_id: str,
        limit: int,
        cursor: str | None,
        resource_type: str | None = None,
        resource_id: str | None = None,
        actor_user_id: str | None = None,
    ) -> dict[str, Any]:
        filters = {"rt": resource_type, "ri": resource_id, "au": actor_user_id}
        after_seq: int | None = None
        if cursor is not None:
            dec = verify_cursor(self._hmac_key, cursor, tenant_id, "audit:list", filters)
            if dec is None or not isinstance(dec.get("k"), int):
                raise RequestEdgeError(400, "CURSOR_INVALID", "Invalid or stale cursor")
            after_seq = int(dec["k"])

        sql = "SELECT * FROM audit_events WHERE tenant_id = ?"
        params: list[Any] = [tenant_id]
        if resource_type is not None:
            sql += " AND resource_type = ?"
            params.append(resource_type)
        if resource_id is not None:
            sql += " AND resource_id = ?"
            params.append(resource_id)
        if actor_user_id is not None:
            sql += " AND actor_user_id = ?"
            params.append(actor_user_id)
        if after_seq is not None:
            sql += " AND seq < ?"
            params.append(after_seq)
        sql += " ORDER BY seq DESC LIMIT ?"
        params.append(limit + 1)

        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        has_more = len(rows) > limit
        rows = rows[:limit]
        items = []
        for r in rows:
            item: dict[str, Any] = {
                "seq": int(r["seq"]),
                "ts": r["ts"],
                "actor_role": r["actor_role"],
                "action": r["action"],
                "resource_type": r["resource_type"],
                "outcome": r["outcome"],
                "request_id": r["request_id"],
                "prev_hash": r["prev_hash"],
                "hash": r["hash"],
            }
            if r["actor_user_id"] is not None:
                item["actor_user_id"] = r["actor_user_id"]
            if r["resource_id"] is not None:
                item["resource_id"] = r["resource_id"]
            det = json.loads(r["detail_json"])
            if det:
                item["detail"] = det
            items.append(item)
        next_cur = None
        if has_more and items:
            next_cur = sign_cursor(self._hmac_key, {"t": tenant_id, "r": "audit:list", "f": filters, "k": items[-1]["seq"]})
        return {"items": items, "next_cursor": next_cur}

    def verify_audit_chain(self, *, tenant_id: str, anchor: str | None = None) -> dict[str, Any]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM audit_events WHERE tenant_id = ? ORDER BY seq ASC", (tenant_id,)).fetchall()
        prev_hash = ZERO_HEX64
        checked = 0
        for idx, r in enumerate(rows, 1):
            seq = int(r["seq"])
            if seq != idx:
                return {"ok": False, "checked": checked, "first_bad_seq": idx, "reason": "SEQ_GAP", "head_hash": prev_hash}
            if r["prev_hash"] != prev_hash:
                return {"ok": False, "checked": checked, "first_bad_seq": seq, "reason": "PREV_HASH_MISMATCH", "head_hash": prev_hash}
            det_str = json.dumps(json.loads(r["detail_json"]), sort_keys=True, separators=(",", ":"), ensure_ascii=True)
            chain_in = (
                f"{tenant_id}|{seq}|{r['ts']}|{r['actor_user_id'] or ''}|{r['actor_role']}|{r['action']}|"
                f"{r['resource_type']}|{r['resource_id'] or ''}|{r['outcome']}|{r['request_id']}|{det_str}|{prev_hash}"
            ).encode("utf-8")
            calc = hashlib.sha256(chain_in).hexdigest()
            if calc != r["hash"]:
                return {"ok": False, "checked": checked, "first_bad_seq": seq, "reason": "HASH_MISMATCH", "head_hash": prev_hash}
            prev_hash = calc
            checked += 1
        if anchor is not None and prev_hash != anchor:
            return {"ok": False, "checked": checked, "first_bad_seq": max(1, checked), "reason": "ANCHOR_MISMATCH", "head_hash": prev_hash}
        return {"ok": True, "checked": checked, "head_hash": prev_hash}

    # ------------------------- bootstrap / auth / sessions -------------------------
    def bootstrap_platform_ops(self, *, email: str, password: str, display_name: str = "Platform Operator") -> dict[str, str]:
        """Explicitly create single PLATFORM tenant + PLATFORM_OPS user (for tests/admin init)."""
        now = self.now_ms()
        ts = _utc_iso(now)
        with self._lock:
            self._begin()
            try:
                existing_plat = self._conn.execute("SELECT id FROM tenants WHERE kind = 'PLATFORM'").fetchone()
                ten_id = str(existing_plat["id"]) if existing_plat else new_id("ten", now)
                if not existing_plat:
                    self._conn.execute(
                        "INSERT INTO tenants (id, kind, display_name, status, audit_seq, audit_head, version, created_at, updated_at) VALUES (?, 'PLATFORM', ?, 'ACTIVE', 0, ?, 1, ?, ?)",
                        (ten_id, "Platform Ops Workspace", ZERO_HEX64, ts, ts),
                    )
                usr_id = new_id("usr", now)
                pw_h = hash_password(password, self.pbkdf2_iterations)
                self._conn.execute(
                    "INSERT INTO users (id, email_lc, display_name, password_hash, status, created_at, updated_at) VALUES (?, ?, ?, ?, 'ACTIVE', ?, ?)",
                    (usr_id, email.strip().lower(), display_name, pw_h, ts, ts),
                )
                self._conn.execute(
                    "INSERT INTO memberships (tenant_id, user_id, role, status, version, created_at, updated_at) VALUES (?, ?, 'PLATFORM_OPS', 'ACTIVE', 1, ?, ?)",
                    (ten_id, usr_id, ts, ts),
                )
                self._commit()
                return {"user_id": usr_id, "tenant_id": ten_id}
            except Exception:
                self._rollback()
                raise

    def _issue_session(self, user_id: str, tenant_id: str, role: str, tenant_kind: str, ip: str) -> dict[str, Any]:
        now = self.now_ms()
        ts = _utc_iso(now)
        if tenant_kind == "INDIVIDUAL":
            idle_s = int(PARAMS["session.individual.idle_minutes"]) * 60
            abs_s = int(PARAMS["session.individual.absolute_hours"]) * 3600
        else:
            idle_s = int(PARAMS["session.firm.idle_minutes"]) * 60
            abs_s = int(PARAMS["session.firm.absolute_hours"]) * 3600
        raw_tok = new_bearer_token()
        tok_h = hash_token(raw_tok)
        self._conn.execute(
            "INSERT INTO sessions (token_hash, user_id, tenant_id, role, created_at, last_seen_ms, idle_expires_ms, absolute_expires_ms, revoked_ms, ip_hmac) VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, ?)",
            (tok_h, user_id, tenant_id, role, ts, now, now + idle_s * 1000, now + abs_s * 1000, self._ip_tag(ip)),
        )
        return {
            "access_token": raw_tok,
            "token_type": "Bearer",
            "expires_in": abs_s,
            "idle_timeout_s": idle_s,
            "tenant": {"id": tenant_id, "kind": tenant_kind, "role": role},
        }

    def register(self, *, email: str, password: str, display_name: str | None, accepts_notice_version: str, request_id: str, ip: str) -> dict[str, Any]:
        email_lc = email.strip().lower()
        if not RE_EMAIL_SIMPLE.fullmatch(email_lc):
            raise RequestEdgeError(422, "VALIDATION_FAILED", "Invalid email format", [{"pointer": "/email", "code": "BAD_FORMAT"}])
        now = self.now_ms()
        ts = _utc_iso(now)
        usr_id = new_id("usr", now)
        ten_id = new_id("ten", now + 1)
        con_id = new_id("drq", now + 2)  # unique consent event id
        pw_h = hash_password(password, self.pbkdf2_iterations)
        with self._lock:
            self._begin()
            try:
                if self._conn.execute("SELECT 1 FROM users WHERE email_lc = ?", (email_lc,)).fetchone():
                    self._rollback()
                    raise RequestEdgeError(409, "EMAIL_TAKEN", "Account already registered")
                self._conn.execute(
                    "INSERT INTO users (id, email_lc, display_name, password_hash, status, created_at, updated_at) VALUES (?, ?, ?, ?, 'ACTIVE', ?, ?)",
                    (usr_id, email_lc, display_name, pw_h, ts, ts),
                )
                self._conn.execute(
                    "INSERT INTO tenants (id, kind, display_name, status, audit_seq, audit_head, version, created_at, updated_at) VALUES (?, 'INDIVIDUAL', ?, 'ACTIVE', 0, ?, 1, ?, ?)",
                    (ten_id, display_name or "Personal Workspace", ZERO_HEX64, ts, ts),
                )
                self._conn.execute(
                    "INSERT INTO memberships (tenant_id, user_id, role, status, version, created_at, updated_at) VALUES (?, ?, 'INDIVIDUAL', 'ACTIVE', 1, ?, ?)",
                    (ten_id, usr_id, ts, ts),
                )
                self._conn.execute(
                    "INSERT INTO consent_events (id, tenant_id, user_id, purpose, state, notice_version, at) VALUES (?, ?, ?, 'ACCOUNT_AND_TAX_PREPARATION', 'GRANTED', ?, ?)",
                    (con_id, ten_id, usr_id, accepts_notice_version, ts),
                )
                tok = self._issue_session(usr_id, ten_id, "INDIVIDUAL", "INDIVIDUAL", ip)
                self._append_audit(
                    tenant_id=ten_id, actor_user_id=usr_id, actor_role="INDIVIDUAL",
                    action="auth.register", resource_type="user", resource_id=usr_id,
                    outcome="ALLOW", request_id=request_id, ip=ip, ts_ms=now,
                )
                self._commit()
                return tok
            except RequestEdgeError:
                raise
            except Exception:
                self._rollback()
                raise

    def login(self, *, email: str, password: str, totp_code: str | None, request_id: str, ip: str, prior_token_hash: bytes | None = None) -> dict[str, Any]:
        email_lc = email.strip().lower()
        now = self.now_ms()
        max_acc_fail = int(PARAMS["auth.lock.failures_per_account"])
        max_ip_fail = int(PARAMS["auth.lock.failures_per_ip"])
        window_ms = 15 * 60 * 1000
        ip_k = self._ip_tag(ip)

        pw_target: str | None = None
        user_id_cand: str | None = None
        pre_fail_reason: str | None = None
        with self._lock:
            ip_hits = [t for t in self._ip_failures.get(ip_k, []) if t > now - window_ms]
            self._ip_failures[ip_k] = ip_hits
            if len(ip_hits) >= max_ip_fail:
                pre_fail_reason = "IP_LOCKED"
            else:
                user = self._conn.execute("SELECT id, password_hash, locked_until_ms FROM users WHERE email_lc = ?", (email_lc,)).fetchone()
                if user is None:
                    pre_fail_reason = "NO_USER"
                else:
                    locked_until = user["locked_until_ms"]
                    if locked_until is not None and int(locked_until) > now:
                        pre_fail_reason = "ACC_LOCKED"
                    else:
                        user_id_cand = str(user["id"])
                        pw_target = str(user["password_hash"])

        if pre_fail_reason is not None or pw_target is None:
            verify_password(password, self._dummy_hash)
            with self._lock:
                if pre_fail_reason == "NO_USER":
                    self._record_ip_failure(ip_k, self.now_ms(), window_ms)
                raise RequestEdgeError(401, "UNAUTHENTICATED", "Authentication failed")

        # Run slow PBKDF2 verification outside self._lock so concurrent API reads/logins do not serialize
        ok_pw = verify_password(password, pw_target)
        now2 = self.now_ms()
        with self._lock:
            ip_hits = [t for t in self._ip_failures.get(ip_k, []) if t > now2 - window_ms]
            self._ip_failures[ip_k] = ip_hits
            if len(ip_hits) >= max_ip_fail:
                raise RequestEdgeError(401, "UNAUTHENTICATED", "Authentication failed")

            user = self._conn.execute("SELECT * FROM users WHERE id = ?", (user_id_cand,)).fetchone()
            if user is None:
                self._record_ip_failure(ip_k, now2, window_ms)
                raise RequestEdgeError(401, "UNAUTHENTICATED", "Authentication failed")
            locked_until2 = user["locked_until_ms"]
            if locked_until2 is not None and int(locked_until2) > now2:
                raise RequestEdgeError(401, "UNAUTHENTICATED", "Authentication failed")

            ok_pw_final = ok_pw and (pw_target == str(user["password_hash"]))
            if not ok_pw_final or user["status"] != "ACTIVE":
                fails = int(user["failed_logins"]) + 1
                new_lock = (now2 + window_ms) if fails >= max_acc_fail else None
                self._begin()
                try:
                    self._conn.execute(
                        "UPDATE users SET failed_logins = ?, locked_until_ms = ?, updated_at = ? WHERE id = ?",
                        (fails, new_lock, _utc_iso(now2), user["id"]),
                    )
                    m_row = self._conn.execute("SELECT tenant_id, role FROM memberships WHERE user_id = ? AND status = 'ACTIVE' ORDER BY created_at ASC LIMIT 1", (user["id"],)).fetchone()
                    if m_row:
                        self._append_audit(
                            tenant_id=m_row["tenant_id"], actor_user_id=user["id"], actor_role=m_row["role"],
                            action="auth.login", resource_type="session", resource_id=None,
                            outcome="DENY", request_id=request_id, ip=ip, ts_ms=now2,
                        )
                    self._commit()
                except Exception:
                    self._rollback()
                self._record_ip_failure(ip_k, now2, window_ms)
                raise RequestEdgeError(401, "UNAUTHENTICATED", "Authentication failed")

            if int(user["totp_enabled"]) == 1:
                if not totp_code or not verify_totp_code(str(user["totp_secret"]), totp_code, now_s=now2 // 1000):
                    raise RequestEdgeError(401, "TOTP_REQUIRED", "Valid TOTP code is required")

            m_row = self._conn.execute(
                """SELECT m.tenant_id, m.role, t.kind FROM memberships m
                   JOIN tenants t ON t.id = m.tenant_id
                   WHERE m.user_id = ? AND m.status = 'ACTIVE'
                   ORDER BY CASE WHEN t.kind='INDIVIDUAL' THEN 0 ELSE 1 END, m.created_at ASC LIMIT 1""",
                (user["id"],),
            ).fetchone()
            if m_row is None:
                raise RequestEdgeError(401, "UNAUTHENTICATED", "No active workspace membership")

            self._begin()
            try:
                self._conn.execute(
                    "UPDATE users SET failed_logins = 0, locked_until_ms = NULL, last_login_at = ?, updated_at = ? WHERE id = ?",
                    (_utc_iso(now2), _utc_iso(now2), user["id"]),
                )
                if prior_token_hash is not None:
                    self._conn.execute(
                        "UPDATE sessions SET revoked_ms = ? WHERE token_hash = ? AND revoked_ms IS NULL",
                        (now2, prior_token_hash),
                    )
                tok = self._issue_session(str(user["id"]), str(m_row["tenant_id"]), str(m_row["role"]), str(m_row["kind"]), ip)
                self._append_audit(
                    tenant_id=str(m_row["tenant_id"]), actor_user_id=str(user["id"]), actor_role=str(m_row["role"]),
                    action="auth.login", resource_type="session", resource_id=None,
                    outcome="ALLOW", request_id=request_id, ip=ip, ts_ms=now2,
                )
                self._commit()
                return tok
            except Exception:
                self._rollback()
                raise

    def authenticate(self, raw_token: str) -> dict[str, Any]:
        """Resolve bearer token -> live session + active membership + tenant status."""
        if not raw_token or not isinstance(raw_token, str):
            raise RequestEdgeError(401, "UNAUTHENTICATED", "Missing bearer token")
        th = hash_token(raw_token)
        now = self.now_ms()
        with self._lock:
            row = self._conn.execute(
                """SELECT s.*, m.role AS live_role, m.status AS m_status, t.kind AS tenant_kind, t.status AS tenant_status, u.email_lc, u.display_name, u.totp_enabled, u.status AS u_status
                   FROM sessions s
                   JOIN memberships m ON m.tenant_id = s.tenant_id AND m.user_id = s.user_id
                   JOIN tenants t ON t.id = s.tenant_id
                   JOIN users u ON u.id = s.user_id
                   WHERE s.token_hash = ?""",
                (th,),
            ).fetchone()
            if row is None:
                raise RequestEdgeError(401, "UNAUTHENTICATED", "Invalid session token")
            if row["revoked_ms"] is not None or now > int(row["idle_expires_ms"]) or now > int(row["absolute_expires_ms"]):
                raise RequestEdgeError(401, "UNAUTHENTICATED", "Session expired or revoked")
            if row["m_status"] != "ACTIVE" or row["u_status"] != "ACTIVE":
                raise RequestEdgeError(401, "UNAUTHENTICATED", "Membership or user is inactive")

            idle_s = int(PARAMS["session.individual.idle_minutes"]) * 60 if row["tenant_kind"] == "INDIVIDUAL" else int(PARAMS["session.firm.idle_minutes"]) * 60
            self._conn.execute(
                "UPDATE sessions SET last_seen_ms = ?, idle_expires_ms = ? WHERE token_hash = ?",
                (now, now + idle_s * 1000, th),
            )
            return {
                "token_hash": th,
                "user_id": str(row["user_id"]),
                "tenant_id": str(row["tenant_id"]),
                "tenant_kind": str(row["tenant_kind"]),
                "tenant_status": str(row["tenant_status"]),
                "role": str(row["live_role"]),
                "email": str(row["email_lc"]),
                "display_name": row["display_name"],
                "totp_enabled": bool(int(row["totp_enabled"])),
            }

    def logout(self, *, ctx: dict[str, Any], request_id: str, ip: str) -> None:
        now = self.now_ms()
        with self._lock:
            self._begin()
            try:
                self._conn.execute("UPDATE sessions SET revoked_ms = ? WHERE token_hash = ?", (now, ctx["token_hash"]))
                self._append_audit(
                    tenant_id=ctx["tenant_id"], actor_user_id=ctx["user_id"], actor_role=ctx["role"],
                    action="auth.logout", resource_type="session", resource_id=None,
                    outcome="ALLOW", request_id=request_id, ip=ip, ts_ms=now,
                )
                self._commit()
            except Exception:
                self._rollback()
                raise

    def switch_tenant(self, *, ctx: dict[str, Any], target_tenant_id: str, request_id: str, ip: str) -> dict[str, Any]:
        if not is_valid_id(target_tenant_id, "ten"):
            raise RequestEdgeError(422, "VALIDATION_FAILED", "Invalid tenant_id", [{"pointer": "/tenant_id", "code": "BAD_FORMAT"}])
        now = self.now_ms()
        with self._lock:
            row = self._conn.execute(
                """SELECT m.role, m.status AS m_status, t.kind, t.status AS t_status
                   FROM memberships m JOIN tenants t ON t.id = m.tenant_id
                   WHERE m.tenant_id = ? AND m.user_id = ?""",
                (target_tenant_id, ctx["user_id"]),
            ).fetchone()
            if row is None or row["m_status"] != "ACTIVE":
                raise RequestEdgeError(404, "NOT_FOUND", "Workspace not found")
            if row["t_status"] == "SUSPENDED":
                raise RequestEdgeError(403, "TENANT_SUSPENDED", "Target workspace is suspended")
            self._begin()
            try:
                tok = self._issue_session(ctx["user_id"], target_tenant_id, str(row["role"]), str(row["kind"]), ip)
                self._append_audit(
                    tenant_id=target_tenant_id, actor_user_id=ctx["user_id"], actor_role=str(row["role"]),
                    action="auth.switch_tenant", resource_type="tenant", resource_id=target_tenant_id,
                    outcome="ALLOW", request_id=request_id, ip=ip, ts_ms=now,
                )
                self._commit()
                return tok
            except Exception:
                self._rollback()
                raise

    def enroll_totp(self, *, ctx: dict[str, Any], request_id: str, ip: str) -> dict[str, str]:
        sec = generate_totp_secret()
        now = self.now_ms()
        with self._lock:
            existing = self._conn.execute("SELECT totp_enabled FROM users WHERE id = ?", (ctx["user_id"],)).fetchone()
            if existing is not None and int(existing["totp_enabled"]) == 1:
                raise RequestEdgeError(409, "CONFLICT", "TOTP MFA is already enabled; cannot silently overwrite")
            self._begin()
            try:
                self._conn.execute(
                    "UPDATE users SET totp_secret = ?, totp_enabled = 0, updated_at = ? WHERE id = ?",
                    (sec, _utc_iso(now), ctx["user_id"]),
                )
                self._append_audit(
                    tenant_id=ctx["tenant_id"], actor_user_id=ctx["user_id"], actor_role=ctx["role"],
                    action="auth.totp_enroll", resource_type="user", resource_id=ctx["user_id"],
                    outcome="ALLOW", request_id=request_id, ip=ip, ts_ms=now,
                )
                self._commit()
            except Exception:
                self._rollback()
                raise
        return {"otpauth_uri": f"otpauth://totp/TaxDesk:{ctx['email']}?secret={sec}&issuer=TaxDesk"}

    def verify_totp_enroll(self, *, ctx: dict[str, Any], code: str, request_id: str, ip: str) -> None:
        now = self.now_ms()
        with self._lock:
            row = self._conn.execute("SELECT totp_secret FROM users WHERE id = ?", (ctx["user_id"],)).fetchone()
            if row is None or not row["totp_secret"] or not verify_totp_code(str(row["totp_secret"]), code, now_s=now // 1000):
                raise RequestEdgeError(401, "UNAUTHENTICATED", "Invalid TOTP verification code")
            self._begin()
            try:
                self._conn.execute("UPDATE users SET totp_enabled = 1, updated_at = ? WHERE id = ?", (_utc_iso(now), ctx["user_id"]))
                self._append_audit(
                    tenant_id=ctx["tenant_id"], actor_user_id=ctx["user_id"], actor_role=ctx["role"],
                    action="auth.totp_verify", resource_type="user", resource_id=ctx["user_id"],
                    outcome="ALLOW", request_id=request_id, ip=ip, ts_ms=now,
                )
                self._commit()
            except Exception:
                self._rollback()
                raise

    def change_password(self, *, ctx: dict[str, Any], current_password: str, new_password: str, request_id: str, ip: str) -> None:
        with self._lock:
            row = self._conn.execute("SELECT password_hash FROM users WHERE id = ?", (ctx["user_id"],)).fetchone()
            old_h = str(row["password_hash"]) if row is not None else None
        if old_h is None or not verify_password(current_password, old_h):
            raise RequestEdgeError(401, "UNAUTHENTICATED", "Current password incorrect")
        new_h = hash_password(new_password, self.pbkdf2_iterations)
        now = self.now_ms()
        with self._lock:
            row2 = self._conn.execute("SELECT password_hash FROM users WHERE id = ?", (ctx["user_id"],)).fetchone()
            if row2 is None or str(row2["password_hash"]) != old_h:
                raise RequestEdgeError(409, "CONFLICT", "Concurrent credential update; retry")
            self._begin()
            try:
                self._conn.execute("UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?", (new_h, _utc_iso(now), ctx["user_id"]))
                # Revoke all OTHER sessions of this user
                self._conn.execute(
                    "UPDATE sessions SET revoked_ms = ? WHERE user_id = ? AND token_hash != ? AND revoked_ms IS NULL",
                    (now, ctx["user_id"], ctx["token_hash"]),
                )
                self._append_audit(
                    tenant_id=ctx["tenant_id"], actor_user_id=ctx["user_id"], actor_role=ctx["role"],
                    action="auth.password_change", resource_type="user", resource_id=ctx["user_id"],
                    outcome="ALLOW", request_id=request_id, ip=ip, ts_ms=now,
                )
                self._commit()
            except Exception:
                self._rollback()
                raise

    def get_me(self, *, ctx: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            mems = self._conn.execute(
                """SELECT m.tenant_id, t.kind, m.role FROM memberships m
                   JOIN tenants t ON t.id = m.tenant_id
                   WHERE m.user_id = ? AND m.status = 'ACTIVE' ORDER BY t.created_at ASC""",
                (ctx["user_id"],),
            ).fetchall()
        out: dict[str, Any] = {
            "user_id": ctx["user_id"],
            "email": ctx["email"],
            "tenant": {"id": ctx["tenant_id"], "kind": ctx["tenant_kind"], "role": ctx["role"]},
            "memberships": [{"id": str(r["tenant_id"]), "kind": str(r["kind"]), "role": str(r["role"])} for r in mems],
            "totp_enabled": ctx["totp_enabled"],
        }
        if ctx["display_name"] is not None:
            out["display_name"] = ctx["display_name"]
        return out

    # ------------------------- consents & data requests -------------------------
    def list_consents(self, *, ctx: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT purpose, state, notice_version, at FROM consent_events WHERE tenant_id = ? AND user_id = ? ORDER BY at DESC, id DESC",
                (ctx["tenant_id"], ctx["user_id"]),
            ).fetchall()
        latest: dict[str, dict[str, str]] = {}
        for r in rows:
            p = str(r["purpose"])
            if p not in latest:
                latest[p] = {"purpose": p, "state": str(r["state"]), "notice_version": str(r["notice_version"]), "at": str(r["at"])}
        return {"items": [latest[p] for p in PURPOSES if p in latest]}

    def record_consent(self, *, ctx: dict[str, Any], purpose: str, state: str, notice_version: str, request_id: str, ip: str) -> dict[str, Any]:
        now = self.now_ms()
        ts = _utc_iso(now)
        ev_id = new_id("drq", now)
        with self._lock:
            self._begin()
            try:
                self._conn.execute(
                    "INSERT INTO consent_events (id, tenant_id, user_id, purpose, state, notice_version, at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (ev_id, ctx["tenant_id"], ctx["user_id"], purpose, state, notice_version, ts),
                )
                self._append_audit(
                    tenant_id=ctx["tenant_id"], actor_user_id=ctx["user_id"], actor_role=ctx["role"],
                    action=f"consent.{state.lower()}", resource_type="consent", resource_id=purpose,
                    outcome="ALLOW", request_id=request_id, ip=ip, detail={"purpose": purpose}, ts_ms=now,
                )
                self._commit()
            except Exception:
                self._rollback()
                raise
        return {"purpose": purpose, "state": state, "notice_version": notice_version, "at": ts}

    def request_export(self, *, ctx: dict[str, Any], request_id: str, ip: str) -> dict[str, Any]:
        now = self.now_ms()
        ts = _utc_iso(now)
        drq_id = new_id("drq", now)
        with self._lock:
            self._begin()
            try:
                self._conn.execute(
                    "INSERT INTO data_requests (id, tenant_id, user_id, kind, state, requested_at, done_at) VALUES (?, ?, ?, 'EXPORT', 'DONE', ?, ?)",
                    (drq_id, ctx["tenant_id"], ctx["user_id"], ts, ts),
                )
                self._append_audit(
                    tenant_id=ctx["tenant_id"], actor_user_id=ctx["user_id"], actor_role=ctx["role"],
                    action="privacy.export", resource_type="data_request", resource_id=drq_id,
                    outcome="ALLOW", request_id=request_id, ip=ip, ts_ms=now,
                )
                self._commit()
            except Exception:
                self._rollback()
                raise
        return {"id": drq_id, "kind": "EXPORT", "state": "DONE", "requested_at": ts, "done_at": ts}

    def request_erasure(self, *, ctx: dict[str, Any], reason: str | None, request_id: str, ip: str) -> dict[str, Any]:
        now = self.now_ms()
        ts = _utc_iso(now)
        cool_days = int(PARAMS["erasure.cooling_off_days"])
        run_after_ms = now + cool_days * 86400 * 1000
        run_after = _utc_iso(run_after_ms)
        drq_id = new_id("drq", now)
        with self._lock:
            self._begin()
            try:
                self._conn.execute(
                    "INSERT INTO data_requests (id, tenant_id, user_id, kind, state, reason, requested_at, run_after) VALUES (?, ?, ?, 'ERASURE', 'COOLING_OFF', ?, ?, ?)",
                    (drq_id, ctx["tenant_id"], ctx["user_id"], reason, ts, run_after),
                )
                self._append_audit(
                    tenant_id=ctx["tenant_id"], actor_user_id=ctx["user_id"], actor_role=ctx["role"],
                    action="privacy.erasure_request", resource_type="data_request", resource_id=drq_id,
                    outcome="ALLOW", request_id=request_id, ip=ip, ts_ms=now,
                )
                self._commit()
            except Exception:
                self._rollback()
                raise
        return {"id": drq_id, "kind": "ERASURE", "state": "COOLING_OFF", "requested_at": ts, "run_after": run_after}

    def get_data_request(self, *, ctx: dict[str, Any], drq_id: str) -> dict[str, Any]:
        if not is_valid_id(drq_id, "drq"):
            raise RequestEdgeError(404, "NOT_FOUND", "Data request not found")
        with self._lock:
            r = self._conn.execute(
                "SELECT id, kind, state, requested_at, run_after, done_at FROM data_requests WHERE tenant_id = ? AND user_id = ? AND id = ?",
                (ctx["tenant_id"], ctx["user_id"], drq_id),
            ).fetchone()
        if r is None:
            raise RequestEdgeError(404, "NOT_FOUND", "Data request not found")
        out: dict[str, Any] = {"id": r["id"], "kind": r["kind"], "state": r["state"], "requested_at": r["requested_at"]}
        if r["run_after"] is not None:
            out["run_after"] = r["run_after"]
        if r["done_at"] is not None:
            out["done_at"] = r["done_at"]
        return out

    def cancel_erasure(self, *, ctx: dict[str, Any], drq_id: str, request_id: str, ip: str) -> dict[str, Any]:
        if not is_valid_id(drq_id, "drq"):
            raise RequestEdgeError(404, "NOT_FOUND", "Data request not found")
        now = self.now_ms()
        with self._lock:
            r = self._conn.execute(
                "SELECT * FROM data_requests WHERE tenant_id = ? AND user_id = ? AND id = ?",
                (ctx["tenant_id"], ctx["user_id"], drq_id),
            ).fetchone()
            if r is None:
                raise RequestEdgeError(404, "NOT_FOUND", "Data request not found")
            if r["kind"] != "ERASURE" or r["state"] != "COOLING_OFF":
                raise RequestEdgeError(409, "CONFLICT", "Only COOLING_OFF erasure requests can be cancelled")
            self._begin()
            try:
                self._conn.execute("UPDATE data_requests SET state = 'CANCELLED', done_at = ? WHERE id = ?", (_utc_iso(now), drq_id))
                self._append_audit(
                    tenant_id=ctx["tenant_id"], actor_user_id=ctx["user_id"], actor_role=ctx["role"],
                    action="privacy.erasure_cancel", resource_type="data_request", resource_id=drq_id,
                    outcome="ALLOW", request_id=request_id, ip=ip, ts_ms=now,
                )
                self._commit()
            except Exception:
                self._rollback()
                raise
        out: dict[str, Any] = {"id": drq_id, "kind": "ERASURE", "state": "CANCELLED", "requested_at": r["requested_at"], "done_at": _utc_iso(now)}
        if r["run_after"] is not None:
            out["run_after"] = r["run_after"]
        return out

    # ------------------------- firms & staff -------------------------
    def create_firm(self, *, ctx: dict[str, Any], name: str, request_id: str, ip: str) -> dict[str, Any]:
        now = self.now_ms()
        ts = _utc_iso(now)
        ten_id = new_id("ten", now)
        with self._lock:
            self._begin()
            try:
                self._conn.execute(
                    "INSERT INTO tenants (id, kind, display_name, status, audit_seq, audit_head, version, created_at, updated_at) VALUES (?, 'FIRM', ?, 'ACTIVE', 0, ?, 1, ?, ?)",
                    (ten_id, name, ZERO_HEX64, ts, ts),
                )
                self._conn.execute(
                    "INSERT INTO memberships (tenant_id, user_id, role, status, version, created_at, updated_at) VALUES (?, ?, 'FIRM_OWNER', 'ACTIVE', 1, ?, ?)",
                    (ten_id, ctx["user_id"], ts, ts),
                )
                self._append_audit(
                    tenant_id=ten_id, actor_user_id=ctx["user_id"], actor_role="FIRM_OWNER",
                    action="firm.create", resource_type="firm", resource_id=ten_id,
                    outcome="ALLOW", request_id=request_id, ip=ip, ts_ms=now,
                )
                self._commit()
            except Exception:
                self._rollback()
                raise
        return {"tenant_id": ten_id, "name": name, "status": "ACTIVE", "version": 1, "created_at": ts}

    def get_firm(self, *, ctx: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            r = self._conn.execute("SELECT id, display_name, status, version, created_at FROM tenants WHERE id = ? AND kind = 'FIRM'", (ctx["tenant_id"],)).fetchone()
        if r is None:
            raise RequestEdgeError(404, "NOT_FOUND", "Firm not found")
        return {"tenant_id": r["id"], "name": r["display_name"] or "", "status": r["status"], "version": int(r["version"]), "created_at": r["created_at"]}

    def update_firm(self, *, ctx: dict[str, Any], name: str, expected_version: int, request_id: str, ip: str) -> dict[str, Any]:
        now = self.now_ms()
        ts = _utc_iso(now)
        with self._lock:
            r = self._conn.execute("SELECT * FROM tenants WHERE id = ? AND kind = 'FIRM'", (ctx["tenant_id"],)).fetchone()
            if r is None:
                raise RequestEdgeError(404, "NOT_FOUND", "Firm not found")
            if int(r["version"]) != expected_version:
                raise RequestEdgeError(412, "PRECONDITION_FAILED", "ETag version mismatch")
            new_v = expected_version + 1
            self._begin()
            try:
                self._conn.execute("UPDATE tenants SET display_name = ?, version = ?, updated_at = ? WHERE id = ?", (name, new_v, ts, ctx["tenant_id"]))
                self._append_audit(
                    tenant_id=ctx["tenant_id"], actor_user_id=ctx["user_id"], actor_role=ctx["role"],
                    action="firm.update", resource_type="firm", resource_id=ctx["tenant_id"],
                    outcome="ALLOW", request_id=request_id, ip=ip, ts_ms=now,
                )
                self._commit()
            except Exception:
                self._rollback()
                raise
        return {"tenant_id": ctx["tenant_id"], "name": name, "status": r["status"], "version": new_v, "created_at": r["created_at"]}

    def list_staff(self, *, ctx: dict[str, Any], limit: int, cursor: str | None) -> dict[str, Any]:
        after_uid: str | None = None
        if cursor is not None:
            dec = verify_cursor(self._hmac_key, cursor, ctx["tenant_id"], "staff:list", {})
            if dec is None or not is_valid_id(dec.get("k"), "usr"):
                raise RequestEdgeError(400, "CURSOR_INVALID", "Invalid cursor")
            after_uid = str(dec["k"])
        sql = """SELECT m.user_id, u.email_lc, u.display_name, m.role, m.status, m.version, m.created_at
                 FROM memberships m JOIN users u ON u.id = m.user_id
                 WHERE m.tenant_id = ?"""
        params: list[Any] = [ctx["tenant_id"]]
        if after_uid is not None:
            sql += " AND m.user_id < ?"
            params.append(after_uid)
        sql += " ORDER BY m.user_id DESC LIMIT ?"
        params.append(limit + 1)
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        more = len(rows) > limit
        rows = rows[:limit]
        items = []
        for r in rows:
            item: dict[str, Any] = {
                "user_id": r["user_id"], "email": r["email_lc"], "role": r["role"],
                "status": r["status"], "version": int(r["version"]), "created_at": r["created_at"],
            }
            if r["display_name"] is not None:
                item["display_name"] = r["display_name"]
            items.append(item)
        nc = sign_cursor(self._hmac_key, {"t": ctx["tenant_id"], "r": "staff:list", "f": {}, "k": items[-1]["user_id"]}) if more and items else None
        return {"items": items, "next_cursor": nc}

    def invite_staff(self, *, ctx: dict[str, Any], email: str, role: str, display_name: str | None, request_id: str, ip: str) -> dict[str, Any]:
        if ctx["role"] == "FIRM_ADMIN" and role != "STAFF":
            raise RequestEdgeError(403, "FORBIDDEN", "FIRM_ADMIN may invite role STAFF only")
        email_lc = email.strip().lower()
        if not RE_EMAIL_SIMPLE.fullmatch(email_lc):
            raise RequestEdgeError(422, "VALIDATION_FAILED", "Invalid email format", [{"pointer": "/email", "code": "BAD_FORMAT"}])
        now = self.now_ms()
        ts = _utc_iso(now)
        with self._lock:
            self._begin()
            try:
                user = self._conn.execute("SELECT id, display_name FROM users WHERE email_lc = ?", (email_lc,)).fetchone()
                if user is None:
                    usr_id = new_id("usr", now)
                    tmp_pw = hash_password(f"InviteTmp#{secrets.token_hex(12)}", self.pbkdf2_iterations)
                    self._conn.execute(
                        "INSERT INTO users (id, email_lc, display_name, password_hash, status, created_at, updated_at) VALUES (?, ?, ?, ?, 'ACTIVE', ?, ?)",
                        (usr_id, email_lc, display_name, tmp_pw, ts, ts),
                    )
                    eff_dn = display_name
                else:
                    usr_id = str(user["id"])
                    eff_dn = user["display_name"] if user["display_name"] is not None else display_name
                    if self._conn.execute("SELECT 1 FROM memberships WHERE tenant_id = ? AND user_id = ?", (ctx["tenant_id"], usr_id)).fetchone():
                        self._rollback()
                        raise RequestEdgeError(409, "CONFLICT", "User is already a member of this firm")
                self._conn.execute(
                    "INSERT INTO memberships (tenant_id, user_id, role, status, version, created_at, updated_at) VALUES (?, ?, ?, 'ACTIVE', 1, ?, ?)",
                    (ctx["tenant_id"], usr_id, role, ts, ts),
                )
                self._append_audit(
                    tenant_id=ctx["tenant_id"], actor_user_id=ctx["user_id"], actor_role=ctx["role"],
                    action="staff.invite", resource_type="staff", resource_id=usr_id,
                    outcome="ALLOW", request_id=request_id, ip=ip, detail={"role": role}, ts_ms=now,
                )
                self._commit()
            except RequestEdgeError:
                raise
            except Exception:
                self._rollback()
                raise
        out: dict[str, Any] = {"user_id": usr_id, "email": email_lc, "role": role, "status": "ACTIVE", "version": 1, "created_at": ts}
        if eff_dn is not None:
            out["display_name"] = eff_dn
        return out

    def get_staff_member(self, *, ctx: dict[str, Any], user_id: str) -> dict[str, Any]:
        if not is_valid_id(user_id, "usr"):
            raise RequestEdgeError(404, "NOT_FOUND", "Staff member not found")
        with self._lock:
            r = self._conn.execute(
                """SELECT m.user_id, u.email_lc, u.display_name, m.role, m.status, m.version, m.created_at
                   FROM memberships m JOIN users u ON u.id = m.user_id
                   WHERE m.tenant_id = ? AND m.user_id = ?""",
                (ctx["tenant_id"], user_id),
            ).fetchone()
        if r is None:
            raise RequestEdgeError(404, "NOT_FOUND", "Staff member not found")
        out: dict[str, Any] = {"user_id": r["user_id"], "email": r["email_lc"], "role": r["role"], "status": r["status"], "version": int(r["version"]), "created_at": r["created_at"]}
        if r["display_name"] is not None:
            out["display_name"] = r["display_name"]
        return out

    def update_staff_member(self, *, ctx: dict[str, Any], user_id: str, new_role: str | None, new_status: str | None, expected_version: int, request_id: str, ip: str) -> dict[str, Any]:
        if not is_valid_id(user_id, "usr"):
            raise RequestEdgeError(404, "NOT_FOUND", "Staff member not found")
        now = self.now_ms()
        with self._lock:
            r = self._conn.execute(
                "SELECT m.*, u.email_lc, u.display_name FROM memberships m JOIN users u ON u.id = m.user_id WHERE m.tenant_id = ? AND m.user_id = ?",
                (ctx["tenant_id"], user_id),
            ).fetchone()
            if r is None:
                raise RequestEdgeError(404, "NOT_FOUND", "Staff member not found")
            if ctx["role"] == "FIRM_ADMIN":
                if r["role"] != "STAFF" or (new_role is not None and new_role != "STAFF"):
                    raise RequestEdgeError(403, "FORBIDDEN", "FIRM_ADMIN may act only on STAFF and set role STAFF only")
            if int(r["version"]) != expected_version:
                raise RequestEdgeError(412, "PRECONDITION_FAILED", "ETag version mismatch")
            eff_role = new_role if new_role is not None else str(r["role"])
            eff_status = new_status if new_status is not None else str(r["status"])
            if str(r["role"]) == "FIRM_OWNER" and str(r["status"]) == "ACTIVE" and (eff_role != "FIRM_OWNER" or eff_status != "ACTIVE"):
                owners = self._conn.execute(
                    "SELECT COUNT(*) FROM memberships WHERE tenant_id = ? AND role = 'FIRM_OWNER' AND status = 'ACTIVE'",
                    (ctx["tenant_id"],),
                ).fetchone()[0]
                if int(owners) <= 1:
                    raise RequestEdgeError(409, "CONFLICT", "Cannot demote or deactivate the last active FIRM_OWNER")
            new_v = expected_version + 1
            self._begin()
            try:
                self._conn.execute(
                    "UPDATE memberships SET role = ?, status = ?, version = ?, updated_at = ? WHERE tenant_id = ? AND user_id = ?",
                    (eff_role, eff_status, new_v, _utc_iso(now), ctx["tenant_id"], user_id),
                )
                self._append_audit(
                    tenant_id=ctx["tenant_id"], actor_user_id=ctx["user_id"], actor_role=ctx["role"],
                    action="staff.update", resource_type="staff", resource_id=user_id,
                    outcome="ALLOW", request_id=request_id, ip=ip, ts_ms=now,
                )
                self._commit()
            except Exception:
                self._rollback()
                raise
        out: dict[str, Any] = {"user_id": user_id, "email": r["email_lc"], "role": eff_role, "status": eff_status, "version": new_v, "created_at": r["created_at"]}
        if r["display_name"] is not None:
            out["display_name"] = r["display_name"]
        return out

    # ------------------------- clients & assignments -------------------------
    def _client_row_to_dto(self, r: sqlite3.Row) -> dict[str, Any]:
        out: dict[str, Any] = {
            "id": r["id"], "display_name": r["display_name"], "status": r["status"],
            "version": int(r["version"]), "created_at": r["created_at"], "updated_at": r["updated_at"],
        }
        if r["external_ref"] is not None:
            out["external_ref"] = r["external_ref"]
        if r["pan_masked"] is not None:
            out["pan_masked"] = r["pan_masked"]
        return out

    @staticmethod
    def _reject_formula_prefix(value: str | None, field: str) -> None:
        if value is None:
            return
        prefixes = ("=", "+", "-", "@", "\t", "\r")
        if value.startswith(prefixes) or value.strip().startswith(prefixes):
            raise RequestEdgeError(
                422,
                "VALIDATION_FAILED",
                f"{field} cannot start with a spreadsheet formula character",
                [{"pointer": f"/{field}", "code": "INVALID_FORMULA_PREFIX"}],
            )

    def create_client(self, *, ctx: dict[str, Any], display_name: str, external_ref: str | None, pan: str | None, request_id: str, ip: str) -> dict[str, Any]:
        self._reject_formula_prefix(display_name, "display_name")
        self._reject_formula_prefix(external_ref, "external_ref")
        now = self.now_ms()
        ts = _utc_iso(now)
        cli_id = new_id("cli", now)
        pan_m = _mask_pan(pan)
        with self._lock:
            self._begin()
            try:
                self._conn.execute(
                    "INSERT INTO clients (tenant_id, id, display_name, external_ref, pan_masked, status, version, created_at, updated_at) VALUES (?, ?, ?, ?, ?, 'ACTIVE', 1, ?, ?)",
                    (ctx["tenant_id"], cli_id, display_name, external_ref, pan_m, ts, ts),
                )
                if ctx["role"] == "STAFF":
                    self._conn.execute(
                        "INSERT INTO client_assignments (tenant_id, client_id, user_id, version, created_at) VALUES (?, ?, ?, 1, ?)",
                        (ctx["tenant_id"], cli_id, ctx["user_id"], ts),
                    )
                self._append_audit(
                    tenant_id=ctx["tenant_id"], actor_user_id=ctx["user_id"], actor_role=ctx["role"],
                    action="clients.create", resource_type="client", resource_id=cli_id,
                    outcome="ALLOW", request_id=request_id, ip=ip, ts_ms=now,
                )
                self._commit()
            except Exception:
                self._rollback()
                raise
        out: dict[str, Any] = {"id": cli_id, "display_name": display_name, "status": "ACTIVE", "version": 1, "created_at": ts, "updated_at": ts}
        if external_ref is not None:
            out["external_ref"] = external_ref
        if pan_m is not None:
            out["pan_masked"] = pan_m
        return out

    def list_clients(self, *, ctx: dict[str, Any], limit: int, cursor: str | None, status: str | None, q: str | None) -> dict[str, Any]:
        filters = {"s": status, "q": q}
        after_id: str | None = None
        if cursor is not None:
            dec = verify_cursor(self._hmac_key, cursor, ctx["tenant_id"], "clients:list", filters)
            if dec is None or not is_valid_id(dec.get("k"), "cli"):
                raise RequestEdgeError(400, "CURSOR_INVALID", "Invalid cursor")
            after_id = str(dec["k"])
        sql = "SELECT c.* FROM clients c WHERE c.tenant_id = ? AND c.deleted_at IS NULL"
        params: list[Any] = [ctx["tenant_id"]]
        if ctx["role"] == "STAFF":
            sql += " AND EXISTS (SELECT 1 FROM client_assignments a WHERE a.tenant_id = c.tenant_id AND a.client_id = c.id AND a.user_id = ?)"
            params.append(ctx["user_id"])
        if status is not None:
            sql += " AND c.status = ?"
            params.append(status)
        if q is not None:
            escaped_q = q.lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            sql += " AND LOWER(c.display_name) LIKE ? ESCAPE '\\'"
            params.append(escaped_q + "%")
        if after_id is not None:
            sql += " AND c.id < ?"
            params.append(after_id)
        sql += " ORDER BY c.id DESC LIMIT ?"
        params.append(limit + 1)
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        more = len(rows) > limit
        rows = rows[:limit]
        items = [self._client_row_to_dto(r) for r in rows]
        nc = sign_cursor(self._hmac_key, {"t": ctx["tenant_id"], "r": "clients:list", "f": filters, "k": items[-1]["id"]}) if more and items else None
        return {"items": items, "next_cursor": nc}

    def _get_client_row_scoped(self, *, ctx: dict[str, Any], cli_id: str) -> sqlite3.Row:
        if not is_valid_id(cli_id, "cli"):
            raise RequestEdgeError(404, "NOT_FOUND", "Client not found")
        sql = "SELECT c.* FROM clients c WHERE c.tenant_id = ? AND c.id = ? AND c.deleted_at IS NULL"
        params: list[Any] = [ctx["tenant_id"], cli_id]
        if ctx["role"] == "STAFF":
            sql += " AND EXISTS (SELECT 1 FROM client_assignments a WHERE a.tenant_id = c.tenant_id AND a.client_id = c.id AND a.user_id = ?)"
            params.append(ctx["user_id"])
        r = self._conn.execute(sql, params).fetchone()
        if r is None:
            raise RequestEdgeError(404, "NOT_FOUND", "Client not found")
        return r

    def get_client(self, *, ctx: dict[str, Any], cli_id: str, request_id: str, ip: str) -> dict[str, Any]:
        with self._lock:
            r = self._get_client_row_scoped(ctx=ctx, cli_id=cli_id)
            self._begin()
            try:
                self._append_audit(
                    tenant_id=ctx["tenant_id"], actor_user_id=ctx["user_id"], actor_role=ctx["role"],
                    action="clients.read", resource_type="client", resource_id=cli_id,
                    outcome="ALLOW", request_id=request_id, ip=ip,
                )
                self._commit()
            except Exception:
                self._rollback()
            return self._client_row_to_dto(r)

    def update_client(self, *, ctx: dict[str, Any], cli_id: str, patch: dict[str, Any], expected_version: int, request_id: str, ip: str) -> dict[str, Any]:
        now = self.now_ms()
        ts = _utc_iso(now)
        with self._lock:
            r = self._get_client_row_scoped(ctx=ctx, cli_id=cli_id)
            if int(r["version"]) != expected_version:
                raise RequestEdgeError(412, "PRECONDITION_FAILED", "ETag version mismatch")
            dn = patch.get("display_name", r["display_name"])
            er = patch.get("external_ref", r["external_ref"])
            if "display_name" in patch:
                self._reject_formula_prefix(dn, "display_name")
            if "external_ref" in patch:
                self._reject_formula_prefix(er, "external_ref")
            pm = _mask_pan(patch["pan"]) if "pan" in patch else r["pan_masked"]
            st = patch.get("status", r["status"])
            nv = expected_version + 1
            self._begin()
            try:
                self._conn.execute(
                    "UPDATE clients SET display_name = ?, external_ref = ?, pan_masked = ?, status = ?, version = ?, updated_at = ? WHERE tenant_id = ? AND id = ?",
                    (dn, er, pm, st, nv, ts, ctx["tenant_id"], cli_id),
                )
                updated = self._conn.execute("SELECT * FROM clients WHERE tenant_id = ? AND id = ?", (ctx["tenant_id"], cli_id)).fetchone()
                self._append_audit(
                    tenant_id=ctx["tenant_id"], actor_user_id=ctx["user_id"], actor_role=ctx["role"],
                    action="clients.update", resource_type="client", resource_id=cli_id,
                    outcome="ALLOW", request_id=request_id, ip=ip, detail={"fields": ",".join(sorted(patch))}, ts_ms=now,
                )
                self._commit()
                assert updated is not None
                return self._client_row_to_dto(updated)
            except Exception:
                self._rollback()
                raise

    def delete_client(self, *, ctx: dict[str, Any], cli_id: str, expected_version: int, request_id: str, ip: str) -> None:
        now = self.now_ms()
        ts = _utc_iso(now)
        with self._lock:
            r = self._get_client_row_scoped(ctx=ctx, cli_id=cli_id)
            if int(r["version"]) != expected_version:
                raise RequestEdgeError(412, "PRECONDITION_FAILED", "ETag version mismatch")
            self._begin()
            try:
                self._conn.execute(
                    "UPDATE clients SET status = 'ARCHIVED', deleted_at = ?, version = ?, updated_at = ? WHERE tenant_id = ? AND id = ?",
                    (ts, expected_version + 1, ts, ctx["tenant_id"], cli_id),
                )
                self._append_audit(
                    tenant_id=ctx["tenant_id"], actor_user_id=ctx["user_id"], actor_role=ctx["role"],
                    action="clients.delete", resource_type="client", resource_id=cli_id,
                    outcome="ALLOW", request_id=request_id, ip=ip, ts_ms=now,
                )
                self._commit()
            except Exception:
                self._rollback()
                raise

    def import_clients_csv(self, *, ctx: dict[str, Any], csv_text: str, dry_run: bool, request_id: str, ip: str) -> dict[str, Any]:
        max_rows = int(PARAMS["clients.import.max_rows"])
        reader = csv.DictReader(io.StringIO(csv_text, newline=""))
        try:
            rows = list(reader)
        except csv.Error as exc:
            raise RequestEdgeError(422, "VALIDATION_FAILED", f"Malformed CSV: {exc}", [{"pointer": "/csv", "code": "MALFORMED_CSV"}]) from exc
        if len(rows) > max_rows:
            raise RequestEdgeError(422, "VALIDATION_FAILED", f"CSV exceeds max {max_rows} rows", [{"pointer": "/csv", "code": "TOO_MANY_ROWS"}])
        errors: list[dict[str, Any]] = []
        valid_rows: list[tuple[str, str | None, str | None]] = []
        formula_prefixes = ("=", "+", "-", "@", "\t", "\r")
        for idx, row in enumerate(rows, 1):
            raw_dn = row.get("display_name") or ""
            raw_ext = row.get("external_ref") or ""
            dn = raw_dn.strip()
            ext = raw_ext.strip() or None
            pan = (row.get("pan") or "").strip() or None
            if raw_dn.startswith(formula_prefixes) or dn.startswith(formula_prefixes):
                errors.append({"row": idx, "code": "INVALID_FORMULA_PREFIX", "field": "display_name"})
                continue
            if raw_ext.startswith(formula_prefixes) or (ext is not None and ext.startswith(formula_prefixes)):
                errors.append({"row": idx, "code": "INVALID_FORMULA_PREFIX", "field": "external_ref"})
                continue
            if not dn or len(dn) > 200:
                errors.append({"row": idx, "code": "INVALID_DISPLAY_NAME", "field": "display_name"})
                continue
            if pan and not RE_PAN.fullmatch(pan):
                errors.append({"row": idx, "code": "INVALID_PAN", "field": "pan"})
                continue
            valid_rows.append((dn, ext, pan))

        created_ids: list[str] = []
        if not dry_run and not errors and valid_rows:
            now = self.now_ms()
            ts = _utc_iso(now)
            with self._lock:
                self._begin()
                try:
                    for off, (dn, ext, pan) in enumerate(valid_rows):
                        cid = new_id("cli", now + off)
                        self._conn.execute(
                            "INSERT INTO clients (tenant_id, id, display_name, external_ref, pan_masked, status, version, created_at, updated_at) VALUES (?, ?, ?, ?, ?, 'ACTIVE', 1, ?, ?)",
                            (ctx["tenant_id"], cid, dn, ext, _mask_pan(pan), ts, ts),
                        )
                        created_ids.append(cid)
                    self._append_audit(
                        tenant_id=ctx["tenant_id"], actor_user_id=ctx["user_id"], actor_role=ctx["role"],
                        action="clients.import", resource_type="client", resource_id=None,
                        outcome="ALLOW", request_id=request_id, ip=ip, detail={"created": len(created_ids)}, ts_ms=now,
                    )
                    self._commit()
                except Exception:
                    self._rollback()
                    raise
        out: dict[str, Any] = {
            "dry_run": dry_run, "rows_total": len(rows), "rows_ok": len(valid_rows),
            "rows_error": len(errors), "errors": errors[:200],
        }
        if not dry_run:
            out["created_ids"] = created_ids
        return out

    def get_assignments(self, *, ctx: dict[str, Any], cli_id: str) -> dict[str, Any]:
        with self._lock:
            c = self._get_client_row_scoped(ctx=ctx, cli_id=cli_id)
            rows = self._conn.execute(
                "SELECT user_id, version FROM client_assignments WHERE tenant_id = ? AND client_id = ? ORDER BY user_id ASC",
                (ctx["tenant_id"], c["id"]),
            ).fetchall()
        ver = max([int(r["version"]) for r in rows], default=int(c["version"]))
        return {"client_id": cli_id, "user_ids": [str(r["user_id"]) for r in rows], "version": ver}

    def put_assignments(self, *, ctx: dict[str, Any], cli_id: str, user_ids: list[str], expected_version: int, request_id: str, ip: str) -> dict[str, Any]:
        now = self.now_ms()
        ts = _utc_iso(now)
        with self._lock:
            c = self._get_client_row_scoped(ctx=ctx, cli_id=cli_id)
            rows = self._conn.execute("SELECT version FROM client_assignments WHERE tenant_id = ? AND client_id = ?", (ctx["tenant_id"], c["id"])).fetchall()
            cur_v = max([int(r["version"]) for r in rows], default=int(c["version"]))
            if cur_v != expected_version:
                raise RequestEdgeError(412, "PRECONDITION_FAILED", "ETag version mismatch")
            for uid in user_ids:
                if not is_valid_id(uid, "usr"):
                    raise RequestEdgeError(422, "VALIDATION_FAILED", "Invalid user_id", [{"pointer": "/user_ids", "code": "BAD_FORMAT"}])
                m = self._conn.execute("SELECT 1 FROM memberships WHERE tenant_id = ? AND user_id = ? AND status = 'ACTIVE'", (ctx["tenant_id"], uid)).fetchone()
                if m is None:
                    raise RequestEdgeError(404, "NOT_FOUND", "Firm member not found")
            new_v = cur_v + 1
            self._begin()
            try:
                self._conn.execute("DELETE FROM client_assignments WHERE tenant_id = ? AND client_id = ?", (ctx["tenant_id"], cli_id))
                for uid in sorted(set(user_ids)):
                    self._conn.execute(
                        "INSERT INTO client_assignments (tenant_id, client_id, user_id, version, created_at) VALUES (?, ?, ?, ?, ?)",
                        (ctx["tenant_id"], cli_id, uid, new_v, ts),
                    )
                self._conn.execute("UPDATE clients SET version = ?, updated_at = ? WHERE tenant_id = ? AND id = ?", (new_v, ts, ctx["tenant_id"], cli_id))
                self._append_audit(
                    tenant_id=ctx["tenant_id"], actor_user_id=ctx["user_id"], actor_role=ctx["role"],
                    action="assignments.write", resource_type="client", resource_id=cli_id,
                    outcome="ALLOW", request_id=request_id, ip=ip, detail={"count": len(user_ids)}, ts_ms=now,
                )
                self._commit()
            except Exception:
                self._rollback()
                raise
        return {"client_id": cli_id, "user_ids": sorted(set(user_ids)), "version": new_v}

    # ------------------------- returns, income inputs, compute runs -------------------------
    def _ret_row_to_dto(self, r: sqlite3.Row) -> dict[str, Any]:
        out: dict[str, Any] = {
            "id": r["id"], "period": r["period"], "status": r["status"], "version": int(r["version"]),
            "claims": dict(OPENAPI_CLAIMS_FALSE), "created_at": r["created_at"], "updated_at": r["updated_at"],
        }
        if r["client_id"] is not None:
            out["client_id"] = r["client_id"]
        if r["regime_pref"] is not None:
            out["regime_pref"] = r["regime_pref"]
        if r["label"] is not None:
            out["label"] = r["label"]
        return out

    def create_return(self, *, ctx: dict[str, Any], period: str, client_id: str | None, regime_pref: str | None, label: str | None, request_id: str, ip: str) -> dict[str, Any]:
        eff_reg = regime_pref or "COMPARE"
        now = self.now_ms()
        ts = _utc_iso(now)
        ret_id = new_id("ret", now)
        with self._lock:
            if ctx["tenant_kind"] == "FIRM":
                if not client_id:
                    raise RequestEdgeError(422, "VALIDATION_FAILED", "client_id is required in a FIRM workspace", [{"pointer": "/client_id", "code": "REQUIRED"}])
                self._get_client_row_scoped(ctx=ctx, cli_id=client_id)
            elif client_id is not None:
                self._get_client_row_scoped(ctx=ctx, cli_id=client_id)

            ici_obj = _default_empty_ici(period, eff_reg)
            ici_json = json.dumps(ici_obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
            ici_sha = hashlib.sha256(ici_json.encode("utf-8")).hexdigest()
            self._begin()
            try:
                self._conn.execute(
                    "INSERT INTO tax_returns (tenant_id, id, client_id, period, regime_pref, status, label, version, created_at, updated_at) VALUES (?, ?, ?, ?, ?, 'DRAFT_UNAPPROVED', ?, 1, ?, ?)",
                    (ctx["tenant_id"], ret_id, client_id, period, eff_reg, label, ts, ts),
                )
                self._conn.execute(
                    "INSERT INTO income_inputs (tenant_id, return_id, ici_json, ici_sha256, version, updated_at) VALUES (?, ?, ?, ?, 1, ?)",
                    (ctx["tenant_id"], ret_id, ici_json, ici_sha, ts),
                )
                self._append_audit(
                    tenant_id=ctx["tenant_id"], actor_user_id=ctx["user_id"], actor_role=ctx["role"],
                    action="returns.create", resource_type="return", resource_id=ret_id,
                    outcome="ALLOW", request_id=request_id, ip=ip, detail={"period": period}, ts_ms=now,
                )
                self._commit()
            except Exception:
                self._rollback()
                raise
        out: dict[str, Any] = {
            "id": ret_id, "period": period, "regime_pref": eff_reg, "status": "DRAFT_UNAPPROVED",
            "version": 1, "claims": dict(OPENAPI_CLAIMS_FALSE), "created_at": ts, "updated_at": ts,
        }
        if client_id is not None:
            out["client_id"] = client_id
        if label is not None:
            out["label"] = label
        return out

    def list_returns(self, *, ctx: dict[str, Any], limit: int, cursor: str | None, status: str | None, client_id: str | None, period: str | None) -> dict[str, Any]:
        filters = {"s": status, "c": client_id, "p": period}
        after_id: str | None = None
        if cursor is not None:
            dec = verify_cursor(self._hmac_key, cursor, ctx["tenant_id"], "returns:list", filters)
            if dec is None or not is_valid_id(dec.get("k"), "ret"):
                raise RequestEdgeError(400, "CURSOR_INVALID", "Invalid cursor")
            after_id = str(dec["k"])
        sql = "SELECT r.* FROM tax_returns r WHERE r.tenant_id = ? AND r.deleted_at IS NULL"
        params: list[Any] = [ctx["tenant_id"]]
        if ctx["role"] == "STAFF":
            sql += " AND r.client_id IS NOT NULL AND EXISTS (SELECT 1 FROM client_assignments a WHERE a.tenant_id = r.tenant_id AND a.client_id = r.client_id AND a.user_id = ?)"
            params.append(ctx["user_id"])
        if status is not None:
            sql += " AND r.status = ?"
            params.append(status)
        if client_id is not None:
            sql += " AND r.client_id = ?"
            params.append(client_id)
        if period is not None:
            sql += " AND r.period = ?"
            params.append(period)
        if after_id is not None:
            sql += " AND r.id < ?"
            params.append(after_id)
        sql += " ORDER BY r.id DESC LIMIT ?"
        params.append(limit + 1)
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        more = len(rows) > limit
        items = [self._ret_row_to_dto(r) for r in rows[:limit]]
        nc = sign_cursor(self._hmac_key, {"t": ctx["tenant_id"], "r": "returns:list", "f": filters, "k": items[-1]["id"]}) if more and items else None
        return {"items": items, "next_cursor": nc}

    def _get_return_row_scoped(self, *, ctx: dict[str, Any], ret_id: str) -> sqlite3.Row:
        if not is_valid_id(ret_id, "ret"):
            raise RequestEdgeError(404, "NOT_FOUND", "Return not found")
        sql = "SELECT r.* FROM tax_returns r WHERE r.tenant_id = ? AND r.id = ? AND r.deleted_at IS NULL"
        params: list[Any] = [ctx["tenant_id"], ret_id]
        if ctx["role"] == "STAFF":
            sql += " AND r.client_id IS NOT NULL AND EXISTS (SELECT 1 FROM client_assignments a WHERE a.tenant_id = r.tenant_id AND a.client_id = r.client_id AND a.user_id = ?)"
            params.append(ctx["user_id"])
        r = self._conn.execute(sql, params).fetchone()
        if r is None:
            raise RequestEdgeError(404, "NOT_FOUND", "Return not found")
        return r

    def get_return(self, *, ctx: dict[str, Any], ret_id: str, request_id: str, ip: str) -> dict[str, Any]:
        with self._lock:
            r = self._get_return_row_scoped(ctx=ctx, ret_id=ret_id)
            self._begin()
            try:
                self._append_audit(
                    tenant_id=ctx["tenant_id"], actor_user_id=ctx["user_id"], actor_role=ctx["role"],
                    action="returns.read", resource_type="return", resource_id=ret_id,
                    outcome="ALLOW", request_id=request_id, ip=ip,
                )
                self._commit()
            except Exception:
                self._rollback()
            return self._ret_row_to_dto(r)

    def update_return(self, *, ctx: dict[str, Any], ret_id: str, patch: dict[str, Any], expected_version: int, request_id: str, ip: str) -> dict[str, Any]:
        now = self.now_ms()
        ts = _utc_iso(now)
        with self._lock:
            r = self._get_return_row_scoped(ctx=ctx, ret_id=ret_id)
            if int(r["version"]) != expected_version:
                raise RequestEdgeError(412, "PRECONDITION_FAILED", "ETag version mismatch")
            eff_reg = patch.get("regime_pref", r["regime_pref"])
            eff_lbl = patch.get("label", r["label"])
            nv = expected_version + 1
            self._begin()
            try:
                self._conn.execute(
                    "UPDATE tax_returns SET regime_pref = ?, label = ?, version = ?, updated_at = ? WHERE tenant_id = ? AND id = ?",
                    (eff_reg, eff_lbl, nv, ts, ctx["tenant_id"], ret_id),
                )
                updated = self._conn.execute("SELECT * FROM tax_returns WHERE tenant_id = ? AND id = ?", (ctx["tenant_id"], ret_id)).fetchone()
                self._append_audit(
                    tenant_id=ctx["tenant_id"], actor_user_id=ctx["user_id"], actor_role=ctx["role"],
                    action="returns.update", resource_type="return", resource_id=ret_id,
                    outcome="ALLOW", request_id=request_id, ip=ip, detail={"fields": ",".join(sorted(patch))}, ts_ms=now,
                )
                self._commit()
                assert updated is not None
                return self._ret_row_to_dto(updated)
            except Exception:
                self._rollback()
                raise

    def delete_return(self, *, ctx: dict[str, Any], ret_id: str, expected_version: int, request_id: str, ip: str) -> None:
        now = self.now_ms()
        ts = _utc_iso(now)
        with self._lock:
            r = self._get_return_row_scoped(ctx=ctx, ret_id=ret_id)
            if int(r["version"]) != expected_version:
                raise RequestEdgeError(412, "PRECONDITION_FAILED", "ETag version mismatch")
            self._begin()
            try:
                self._conn.execute("UPDATE tax_returns SET deleted_at = ?, version = ?, updated_at = ? WHERE tenant_id = ? AND id = ?", (ts, expected_version + 1, ts, ctx["tenant_id"], ret_id))
                self._append_audit(
                    tenant_id=ctx["tenant_id"], actor_user_id=ctx["user_id"], actor_role=ctx["role"],
                    action="returns.delete", resource_type="return", resource_id=ret_id,
                    outcome="ALLOW", request_id=request_id, ip=ip, ts_ms=now,
                )
                self._commit()
            except Exception:
                self._rollback()
                raise

    def get_income_inputs(self, *, ctx: dict[str, Any], ret_id: str) -> dict[str, Any]:
        with self._lock:
            self._get_return_row_scoped(ctx=ctx, ret_id=ret_id)
            r = self._conn.execute("SELECT * FROM income_inputs WHERE tenant_id = ? AND return_id = ?", (ctx["tenant_id"], ret_id)).fetchone()
            assert r is not None
            return {
                "return_id": ret_id,
                "ici": json.loads(r["ici_json"]),
                "ici_sha256": r["ici_sha256"],
                "version": int(r["version"]),
                "updated_at": r["updated_at"],
            }

    def put_income_inputs(self, *, ctx: dict[str, Any], ret_id: str, ici_doc: dict[str, Any], expected_version: int, request_id: str, ip: str) -> dict[str, Any]:
        now = self.now_ms()
        ts = _utc_iso(now)
        ici_json = json.dumps(ici_doc, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        ici_sha = hashlib.sha256(ici_json.encode("utf-8")).hexdigest()
        with self._lock:
            self._get_return_row_scoped(ctx=ctx, ret_id=ret_id)
            r = self._conn.execute("SELECT version FROM income_inputs WHERE tenant_id = ? AND return_id = ?", (ctx["tenant_id"], ret_id)).fetchone()
            assert r is not None
            if int(r["version"]) != expected_version:
                raise RequestEdgeError(412, "PRECONDITION_FAILED", "ETag version mismatch")
            nv = expected_version + 1
            self._begin()
            try:
                self._conn.execute(
                    "UPDATE income_inputs SET ici_json = ?, ici_sha256 = ?, version = ?, updated_at = ? WHERE tenant_id = ? AND return_id = ?",
                    (ici_json, ici_sha, nv, ts, ctx["tenant_id"], ret_id),
                )
                self._append_audit(
                    tenant_id=ctx["tenant_id"], actor_user_id=ctx["user_id"], actor_role=ctx["role"],
                    action="inputs.write", resource_type="return", resource_id=ret_id,
                    outcome="ALLOW", request_id=request_id, ip=ip, detail={"version": nv}, ts_ms=now,
                )
                self._commit()
            except Exception:
                self._rollback()
                raise
        return {"return_id": ret_id, "ici": ici_doc, "ici_sha256": ici_sha, "version": nv, "updated_at": ts}

    def store_compute_run(self, *, ctx: dict[str, Any], ret_id: str, openapi_result: dict[str, Any], run_id: str, pack_refs: list[dict[str, str]], request_id: str, ip: str) -> dict[str, Any]:
        now = self.now_ms()
        ts = _utc_iso(now)
        res_json = json.dumps(openapi_result, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        pm_json = json.dumps(pack_refs, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        with self._lock:
            self._get_return_row_scoped(ctx=ctx, ret_id=ret_id)
            self._begin()
            try:
                self._conn.execute(
                    "INSERT INTO compute_runs (tenant_id, id, return_id, status, input_sha256, pack_manifest_json, result_json, created_at, created_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (ctx["tenant_id"], run_id, ret_id, openapi_result["status"], openapi_result["input_sha256"], pm_json, res_json, ts, ctx["user_id"]),
                )
                self._conn.execute(
                    "UPDATE tax_returns SET status = ?, updated_at = ? WHERE tenant_id = ? AND id = ?",
                    (openapi_result["status"], ts, ctx["tenant_id"], ret_id),
                )
                self._append_audit(
                    tenant_id=ctx["tenant_id"], actor_user_id=ctx["user_id"], actor_role=ctx["role"],
                    action="compute.return", resource_type="compute_run", resource_id=run_id,
                    outcome="ALLOW", request_id=request_id, ip=ip, detail={"status": openapi_result["status"], "packs": len(pack_refs)}, ts_ms=now,
                )
                self._commit()
            except Exception:
                self._rollback()
                raise
        return {
            "id": run_id, "return_id": ret_id, "status": openapi_result["status"],
            "input_sha256": openapi_result["input_sha256"], "pack_manifest": pack_refs,
            "created_at": ts, "created_by": ctx["user_id"], "result": openapi_result,
        }

    def list_results(self, *, ctx: dict[str, Any], ret_id: str, limit: int, cursor: str | None) -> dict[str, Any]:
        after_id: str | None = None
        if cursor is not None:
            dec = verify_cursor(self._hmac_key, cursor, ctx["tenant_id"], f"results:list:{ret_id}", {})
            if dec is None or not is_valid_id(dec.get("k"), "run"):
                raise RequestEdgeError(400, "CURSOR_INVALID", "Invalid cursor")
            after_id = str(dec["k"])
        with self._lock:
            self._get_return_row_scoped(ctx=ctx, ret_id=ret_id)
            sql = "SELECT id, return_id, status, input_sha256, pack_manifest_json, created_at, created_by FROM compute_runs WHERE tenant_id = ? AND return_id = ?"
            params: list[Any] = [ctx["tenant_id"], ret_id]
            if after_id is not None:
                sql += " AND id < ?"
                params.append(after_id)
            sql += " ORDER BY id DESC LIMIT ?"
            params.append(limit + 1)
            rows = self._conn.execute(sql, params).fetchall()
        more = len(rows) > limit
        items = [
            {
                "id": r["id"], "return_id": r["return_id"], "status": r["status"],
                "input_sha256": r["input_sha256"], "pack_manifest": json.loads(r["pack_manifest_json"]),
                "created_at": r["created_at"], "created_by": r["created_by"],
            }
            for r in rows[:limit]
        ]
        nc = sign_cursor(self._hmac_key, {"t": ctx["tenant_id"], "r": f"results:list:{ret_id}", "f": {}, "k": items[-1]["id"]}) if more and items else None
        return {"items": items, "next_cursor": nc}

    def get_result(self, *, ctx: dict[str, Any], ret_id: str, run_id: str, request_id: str, ip: str) -> dict[str, Any]:
        if not is_valid_id(run_id, "run"):
            raise RequestEdgeError(404, "NOT_FOUND", "Result run not found")
        with self._lock:
            self._get_return_row_scoped(ctx=ctx, ret_id=ret_id)
            r = self._conn.execute("SELECT * FROM compute_runs WHERE tenant_id = ? AND return_id = ? AND id = ?", (ctx["tenant_id"], ret_id, run_id)).fetchone()
            if r is None:
                raise RequestEdgeError(404, "NOT_FOUND", "Result run not found")
            self._begin()
            try:
                self._append_audit(
                    tenant_id=ctx["tenant_id"], actor_user_id=ctx["user_id"], actor_role=ctx["role"],
                    action="results.read", resource_type="compute_run", resource_id=run_id,
                    outcome="ALLOW", request_id=request_id, ip=ip,
                )
                self._commit()
            except Exception:
                self._rollback()
            return {
                "id": r["id"], "return_id": r["return_id"], "status": r["status"],
                "input_sha256": r["input_sha256"], "pack_manifest": json.loads(r["pack_manifest_json"]),
                "created_at": r["created_at"], "created_by": r["created_by"], "result": json.loads(r["result_json"]),
            }

    def get_result_export_context(
        self,
        *,
        ctx: dict[str, Any],
        ret_id: str,
        run_id: str,
        export_format: str,
        request_id: str,
        ip: str,
    ) -> dict[str, Any]:
        if not is_valid_id(run_id, "run"):
            raise RequestEdgeError(404, "NOT_FOUND", "Result run not found")
        with self._lock:
            ret_row = self._get_return_row_scoped(ctx=ctx, ret_id=ret_id)
            r = self._conn.execute(
                "SELECT * FROM compute_runs WHERE tenant_id = ? AND return_id = ? AND id = ?",
                (ctx["tenant_id"], ret_id, run_id),
            ).fetchone()
            if r is None:
                raise RequestEdgeError(404, "NOT_FOUND", "Result run not found")
            client_name = None
            pan_masked = None
            if ret_row["client_id"] is not None:
                c_row = self._conn.execute(
                    "SELECT display_name, pan_masked FROM clients WHERE tenant_id = ? AND id = ? AND deleted_at IS NULL",
                    (ctx["tenant_id"], ret_row["client_id"]),
                ).fetchone()
                if c_row is not None:
                    client_name = c_row["display_name"]
                    pan_masked = c_row["pan_masked"]
            self._begin()
            try:
                self._append_audit(
                    tenant_id=ctx["tenant_id"], actor_user_id=ctx["user_id"], actor_role=ctx["role"],
                    action="results.export", resource_type="compute_run", resource_id=run_id,
                    outcome="ALLOW", request_id=request_id, ip=ip,
                    detail={"format": export_format, "status": r["status"]},
                )
                self._commit()
            except Exception:
                self._rollback()
                raise
            return {
                "return": self._ret_row_to_dto(ret_row),
                "client_display_name": client_name,
                "pan_masked": pan_masked,
                "run": {
                    "id": r["id"], "return_id": r["return_id"], "status": r["status"],
                    "input_sha256": r["input_sha256"], "pack_manifest": json.loads(r["pack_manifest_json"]),
                    "created_at": r["created_at"], "created_by": r["created_by"], "result": json.loads(r["result_json"]),
                },
            }

    # ------------------------- documents -------------------------
    def _doc_row_to_dto(self, r: sqlite3.Row) -> dict[str, Any]:
        out: dict[str, Any] = {
            "id": r["id"], "return_id": r["return_id"], "doc_type": r["doc_type"],
            "status": r["status"], "version": int(r["version"]),
            "created_at": r["created_at"], "updated_at": r["updated_at"],
        }
        for col in ("client_id", "file_name", "content_type", "sha256"):
            if r[col] is not None:
                out[col] = r[col]
        if r["size_bytes"] is not None:
            out["size_bytes"] = int(r["size_bytes"])
        return out

    def create_document(self, *, ctx: dict[str, Any], ret_id: str, data: dict[str, Any], request_id: str, ip: str) -> dict[str, Any]:
        now = self.now_ms()
        ts = _utc_iso(now)
        doc_id = new_id("doc", now)
        with self._lock:
            ret = self._get_return_row_scoped(ctx=ctx, ret_id=ret_id)
            self._begin()
            try:
                self._conn.execute(
                    """INSERT INTO documents (tenant_id, id, return_id, client_id, doc_type, file_name, content_type, size_bytes, sha256, status, version, created_at, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)""",
                    (ctx["tenant_id"], doc_id, ret_id, ret["client_id"], data["doc_type"], data.get("file_name"), data.get("content_type"), data.get("size_bytes"), data.get("sha256"), data.get("status", "REQUESTED"), ts, ts),
                )
                row = self._conn.execute("SELECT * FROM documents WHERE tenant_id = ? AND id = ?", (ctx["tenant_id"], doc_id)).fetchone()
                self._append_audit(
                    tenant_id=ctx["tenant_id"], actor_user_id=ctx["user_id"], actor_role=ctx["role"],
                    action="documents.create", resource_type="document", resource_id=doc_id,
                    outcome="ALLOW", request_id=request_id, ip=ip, detail={"doc_type": data["doc_type"]}, ts_ms=now,
                )
                self._commit()
                assert row is not None
                return self._doc_row_to_dto(row)
            except Exception:
                self._rollback()
                raise

    def list_documents(self, *, ctx: dict[str, Any], ret_id: str, limit: int, cursor: str | None) -> dict[str, Any]:
        after_id: str | None = None
        if cursor is not None:
            dec = verify_cursor(self._hmac_key, cursor, ctx["tenant_id"], f"docs:list:{ret_id}", {})
            if dec is None or not is_valid_id(dec.get("k"), "doc"):
                raise RequestEdgeError(400, "CURSOR_INVALID", "Invalid cursor")
            after_id = str(dec["k"])
        with self._lock:
            self._get_return_row_scoped(ctx=ctx, ret_id=ret_id)
            sql = "SELECT * FROM documents WHERE tenant_id = ? AND return_id = ? AND deleted_at IS NULL"
            params: list[Any] = [ctx["tenant_id"], ret_id]
            if after_id is not None:
                sql += " AND id < ?"
                params.append(after_id)
            sql += " ORDER BY id DESC LIMIT ?"
            params.append(limit + 1)
            rows = self._conn.execute(sql, params).fetchall()
        more = len(rows) > limit
        items = [self._doc_row_to_dto(r) for r in rows[:limit]]
        nc = sign_cursor(self._hmac_key, {"t": ctx["tenant_id"], "r": f"docs:list:{ret_id}", "f": {}, "k": items[-1]["id"]}) if more and items else None
        return {"items": items, "next_cursor": nc}

    def _get_doc_row_scoped(self, *, ctx: dict[str, Any], doc_id: str) -> sqlite3.Row:
        if not is_valid_id(doc_id, "doc"):
            raise RequestEdgeError(404, "NOT_FOUND", "Document not found")
        r = self._conn.execute(
            """SELECT d.* FROM documents d
               JOIN tax_returns tr ON tr.tenant_id = d.tenant_id AND tr.id = d.return_id
               WHERE d.tenant_id = ? AND d.id = ? AND d.deleted_at IS NULL AND tr.deleted_at IS NULL""",
            (ctx["tenant_id"], doc_id),
        ).fetchone()
        if r is None:
            raise RequestEdgeError(404, "NOT_FOUND", "Document not found")
        if ctx["role"] == "STAFF":
            if not r["client_id"]:
                raise RequestEdgeError(404, "NOT_FOUND", "Document not found")
            a = self._conn.execute("SELECT 1 FROM client_assignments WHERE tenant_id = ? AND client_id = ? AND user_id = ?", (ctx["tenant_id"], r["client_id"], ctx["user_id"])).fetchone()
            if a is None:
                raise RequestEdgeError(404, "NOT_FOUND", "Document not found")
        return r

    def get_document(self, *, ctx: dict[str, Any], doc_id: str, request_id: str, ip: str) -> dict[str, Any]:
        with self._lock:
            r = self._get_doc_row_scoped(ctx=ctx, doc_id=doc_id)
            self._begin()
            try:
                self._append_audit(
                    tenant_id=ctx["tenant_id"], actor_user_id=ctx["user_id"], actor_role=ctx["role"],
                    action="documents.read", resource_type="document", resource_id=doc_id,
                    outcome="ALLOW", request_id=request_id, ip=ip,
                )
                self._commit()
            except Exception:
                self._rollback()
            return self._doc_row_to_dto(r)

    def update_document(self, *, ctx: dict[str, Any], doc_id: str, patch: dict[str, Any], expected_version: int, request_id: str, ip: str) -> dict[str, Any]:
        now = self.now_ms()
        ts = _utc_iso(now)
        with self._lock:
            r = self._get_doc_row_scoped(ctx=ctx, doc_id=doc_id)
            if int(r["version"]) != expected_version:
                raise RequestEdgeError(412, "PRECONDITION_FAILED", "ETag version mismatch")
            nv = expected_version + 1
            self._begin()
            try:
                self._conn.execute(
                    "UPDATE documents SET doc_type = ?, file_name = ?, status = ?, version = ?, updated_at = ? WHERE tenant_id = ? AND id = ?",
                    (patch.get("doc_type", r["doc_type"]), patch.get("file_name", r["file_name"]), patch.get("status", r["status"]), nv, ts, ctx["tenant_id"], doc_id),
                )
                updated = self._conn.execute("SELECT * FROM documents WHERE tenant_id = ? AND id = ?", (ctx["tenant_id"], doc_id)).fetchone()
                self._append_audit(
                    tenant_id=ctx["tenant_id"], actor_user_id=ctx["user_id"], actor_role=ctx["role"],
                    action="documents.update", resource_type="document", resource_id=doc_id,
                    outcome="ALLOW", request_id=request_id, ip=ip, ts_ms=now,
                )
                self._commit()
                assert updated is not None
                return self._doc_row_to_dto(updated)
            except Exception:
                self._rollback()
                raise

    def delete_document(self, *, ctx: dict[str, Any], doc_id: str, expected_version: int, request_id: str, ip: str) -> None:
        now = self.now_ms()
        ts = _utc_iso(now)
        with self._lock:
            r = self._get_doc_row_scoped(ctx=ctx, doc_id=doc_id)
            if int(r["version"]) != expected_version:
                raise RequestEdgeError(412, "PRECONDITION_FAILED", "ETag version mismatch")
            self._begin()
            try:
                self._conn.execute("UPDATE documents SET deleted_at = ?, version = ?, updated_at = ? WHERE tenant_id = ? AND id = ?", (ts, expected_version + 1, ts, ctx["tenant_id"], doc_id))
                self._append_audit(
                    tenant_id=ctx["tenant_id"], actor_user_id=ctx["user_id"], actor_role=ctx["role"],
                    action="documents.delete", resource_type="document", resource_id=doc_id,
                    outcome="ALLOW", request_id=request_id, ip=ip, ts_ms=now,
                )
                self._commit()
            except Exception:
                self._rollback()
                raise

    # ------------------------- idempotency & ops -------------------------
    def idempotency_begin(self, *, tenant_id: str, user_id: str, route_template: str, idem_key: str, fingerprint: str) -> tuple[str, int | None, dict[str, Any] | None]:
        """Claim or inspect idempotency slot. Returns ('PROCEED'|'REPLAY', status, body)."""
        now = self.now_ms()
        inprog_ms = int(PARAMS["idempotency.in_progress_timeout_s"]) * 1000
        ttl_ms = int(PARAMS["idempotency.ttl_hours"]) * 3600 * 1000
        with self._lock:
            r = self._conn.execute(
                "SELECT * FROM idempotency_keys WHERE tenant_id = ? AND user_id = ? AND route_template = ? AND idem_key = ?",
                (tenant_id, user_id, route_template, idem_key),
            ).fetchone()
            if r is not None:
                if now >= int(r["expires_ms"]):
                    self._conn.execute(
                        "DELETE FROM idempotency_keys WHERE tenant_id = ? AND user_id = ? AND route_template = ? AND idem_key = ?",
                        (tenant_id, user_id, route_template, idem_key),
                    )
                else:
                    if str(r["fingerprint"]) != fingerprint:
                        raise RequestEdgeError(422, "IDEMPOTENCY_KEY_REUSED", "Idempotency-Key reused with different request")
                    if str(r["state"]) == "IN_PROGRESS":
                        if now - int(r["created_ms"]) < inprog_ms:
                            raise RequestEdgeError(409, "IDEMPOTENCY_IN_PROGRESS", "Request with this Idempotency-Key is still in progress")
                        self._conn.execute(
                            "DELETE FROM idempotency_keys WHERE tenant_id = ? AND user_id = ? AND route_template = ? AND idem_key = ?",
                            (tenant_id, user_id, route_template, idem_key),
                        )
                    else:
                        return "REPLAY", int(r["status_code"]), json.loads(r["response_json"])

            self._begin()
            try:
                self._conn.execute(
                    """INSERT INTO idempotency_keys (tenant_id, user_id, route_template, idem_key, fingerprint, state, created_ms, expires_ms)
                       VALUES (?, ?, ?, ?, ?, 'IN_PROGRESS', ?, ?)""",
                    (tenant_id, user_id, route_template, idem_key, fingerprint, now, now + ttl_ms),
                )
                self._commit()
            except sqlite3.IntegrityError:
                self._rollback()
                raise RequestEdgeError(409, "IDEMPOTENCY_IN_PROGRESS", "Concurrent request in progress")
            except Exception:
                self._rollback()
                raise
            return "PROCEED", None, None

    def idempotency_finish(self, *, tenant_id: str, user_id: str, route_template: str, idem_key: str, status_code: int, body: dict[str, Any] | None) -> None:
        with self._lock:
            self._begin()
            try:
                if status_code >= 500 or status_code == 429:
                    self._conn.execute(
                        "DELETE FROM idempotency_keys WHERE tenant_id = ? AND user_id = ? AND route_template = ? AND idem_key = ?",
                        (tenant_id, user_id, route_template, idem_key),
                    )
                else:
                    raw_body = json.dumps(body if body is not None else {}, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
                    self._conn.execute(
                        "UPDATE idempotency_keys SET state = 'DONE', status_code = ?, response_json = ? WHERE tenant_id = ? AND user_id = ? AND route_template = ? AND idem_key = ?",
                        (status_code, raw_body, tenant_id, user_id, route_template, idem_key),
                    )
                self._commit()
            except Exception:
                self._rollback()

    def _pricing_row_to_dto(self, r: sqlite3.Row) -> dict[str, Any]:
        return {
            "version": int(r["version"]),
            "ca_fee": _paise_to_str(int(r["ca_fee_paise"])),
            "platform_fee": _paise_to_str(int(r["platform_fee_paise"])),
            "ai_agent_fee": "0.00",
            "decline_cost": "0.00",
            "currency": str(r["currency"]),
            "formula": "CA fee + platform fee - eligible credit (no AI-agent fee; declining costs Rs 0.00)",
            "note": r["note"],
            "created_by": r["created_by"],
            "created_at": r["created_at"],
            "live_payments_released": False,
            "terms_status": "DRAFT_NOT_LAUNCHED",
            "complaint_email": COMPLAINT_EMAIL_PLACEHOLDER,
        }

    def get_current_pricing(self) -> dict[str, Any]:
        with self._lock:
            r = self._conn.execute("SELECT * FROM pricing_versions ORDER BY version DESC LIMIT 1").fetchone()
            assert r is not None
            return self._pricing_row_to_dto(r)

    def list_pricing_versions(self) -> dict[str, Any]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM pricing_versions ORDER BY version DESC").fetchall()
        return {"items": [self._pricing_row_to_dto(r) for r in rows]}

    def create_pricing_version(self, *, ctx: dict[str, Any], ca_fee_raw: Any, platform_fee_raw: Any, note: str | None, request_id: str, ip: str) -> dict[str, Any]:
        ca_p = _parse_nonneg_paise(ca_fee_raw, "ca_fee")
        plat_p = _parse_nonneg_paise(platform_fee_raw, "platform_fee")
        now = self.now_ms()
        ts = _utc_iso(now)
        with self._lock:
            self._begin()
            try:
                cur_max = int(self._conn.execute("SELECT COALESCE(MAX(version), 0) FROM pricing_versions").fetchone()[0])
                nv = cur_max + 1
                self._conn.execute(
                    """INSERT INTO pricing_versions
                       (version, ca_fee_paise, platform_fee_paise, ai_agent_fee_paise, currency, note, created_by, created_at)
                       VALUES (?, ?, ?, 0, 'INR', ?, ?, ?)""",
                    (nv, ca_p, plat_p, note, ctx["user_id"], ts),
                )
                self._append_audit(
                    tenant_id=ctx["tenant_id"], actor_user_id=ctx["user_id"], actor_role=ctx["role"],
                    action="ops.pricing_version_create", resource_type="pricing_version", resource_id=str(nv),
                    outcome="ALLOW", request_id=request_id, ip=ip, detail={"version": nv, "ai_agent_fee": "0.00"}, ts_ms=now,
                )
                row = self._conn.execute("SELECT * FROM pricing_versions WHERE version = ?", (nv,)).fetchone()
                self._commit()
                assert row is not None
                return self._pricing_row_to_dto(row)
            except Exception:
                self._rollback()
                raise

    def _credit_balance_paise(self, user_id: str) -> int:
        row = self._conn.execute("SELECT COALESCE(SUM(delta_paise), 0) FROM credit_ledger WHERE user_id = ?", (user_id,)).fetchone()
        return max(0, int(row[0]))

    def grant_credit(self, *, ctx: dict[str, Any], target_user_id: str, amount_raw: Any, reason: str, request_id: str, ip: str) -> dict[str, Any]:
        if not is_valid_id(target_user_id, "usr"):
            raise RequestEdgeError(404, "NOT_FOUND", "User not found")
        amt_p = _parse_nonneg_paise(amount_raw, "amount", require_positive=True)
        now = self.now_ms()
        ts = _utc_iso(now)
        ev_id = new_id("drq", now)
        with self._lock:
            u = self._conn.execute("SELECT id, status FROM users WHERE id = ?", (target_user_id,)).fetchone()
            if u is None or u["status"] == "ERASED":
                raise RequestEdgeError(404, "NOT_FOUND", "User not found")
            self._begin()
            try:
                self._conn.execute(
                    "INSERT INTO credit_ledger (id, user_id, delta_paise, reason, quote_id, created_by, created_at) VALUES (?, ?, ?, ?, NULL, ?, ?)",
                    (ev_id, target_user_id, amt_p, reason, ctx["user_id"], ts),
                )
                bal = self._credit_balance_paise(target_user_id)
                self._append_audit(
                    tenant_id=ctx["tenant_id"], actor_user_id=ctx["user_id"], actor_role=ctx["role"],
                    action="ops.credit_grant", resource_type="credit", resource_id=ev_id,
                    outcome="ALLOW", request_id=request_id, ip=ip, detail={"amount_paise": amt_p}, ts_ms=now,
                )
                self._commit()
            except Exception:
                self._rollback()
                raise
        return {
            "id": ev_id,
            "user_id": target_user_id,
            "amount": _paise_to_str(amt_p),
            "balance": _paise_to_str(bal),
            "reason": reason,
            "created_at": ts,
        }

    def _quote_row_to_dto(self, r: sqlite3.Row, refunded_paise: int = 0) -> dict[str, Any]:
        return {
            "id": r["id"],
            "return_id": r["return_id"],
            "action": r["action"],
            "pricing_version": int(r["pricing_version"]),
            "ca_fee": _paise_to_str(int(r["ca_fee_paise"])),
            "platform_fee": _paise_to_str(int(r["platform_fee_paise"])),
            "ai_agent_fee": "0.00",
            "eligible_credit": _paise_to_str(int(r["eligible_credit_paise"])),
            "net_payable": _paise_to_str(int(r["net_payable_paise"])),
            "refunded_total": _paise_to_str(refunded_paise),
            "live_payment_released": False,
            "created_at": r["created_at"],
        }

    def list_ca_assist_quotes(self, *, ctx: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM ca_assist_quotes WHERE tenant_id = ? AND user_id = ? ORDER BY created_at DESC, id DESC LIMIT 100",
                (ctx["tenant_id"], ctx["user_id"]),
            ).fetchall()
            bal = self._credit_balance_paise(ctx["user_id"])
            items = []
            for r in rows:
                ref_p = int(self._conn.execute("SELECT COALESCE(SUM(amount_paise), 0) FROM refund_records WHERE quote_id = ?", (r["id"],)).fetchone()[0])
                items.append(self._quote_row_to_dto(r, ref_p))
        return {"credit_balance": _paise_to_str(bal), "items": items, "live_payments_released": False}

    def create_ca_assist_quote(self, *, ctx: dict[str, Any], action: str, return_id: str | None, use_credit: bool, request_id: str, ip: str) -> dict[str, Any]:
        now = self.now_ms()
        ts = _utc_iso(now)
        q_id = "quo_" + new_id("run", now)[4:]
        with self._lock:
            if return_id is not None:
                self._get_return_row_scoped(ctx=ctx, ret_id=return_id)
            self._begin()
            try:
                pv = self._conn.execute("SELECT * FROM pricing_versions ORDER BY version DESC LIMIT 1").fetchone()
                assert pv is not None
                ca_p = int(pv["ca_fee_paise"])
                plat_p = int(pv["platform_fee_paise"])
                if action == "DECLINE":
                    elig_p = 0
                    net_p = 0
                else:
                    bal_p = self._credit_balance_paise(ctx["user_id"]) if use_credit else 0
                    elig_p = min(bal_p, ca_p + plat_p)
                    net_p = ca_p + plat_p - elig_p
                    if elig_p > 0:
                        self._conn.execute(
                            "INSERT INTO credit_ledger (id, user_id, delta_paise, reason, quote_id, created_by, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                            (new_id("drq", now + 1), ctx["user_id"], -elig_p, "CA_ASSIST_QUOTE_CREDIT", q_id, ctx["user_id"], ts),
                        )
                self._conn.execute(
                    """INSERT INTO ca_assist_quotes
                       (id, tenant_id, user_id, return_id, action, pricing_version, ca_fee_paise, platform_fee_paise, ai_agent_fee_paise, eligible_credit_paise, net_payable_paise, live_payment_released, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, 0, ?)""",
                    (q_id, ctx["tenant_id"], ctx["user_id"], return_id, action, int(pv["version"]), ca_p, plat_p, elig_p, net_p, ts),
                )
                self._append_audit(
                    tenant_id=ctx["tenant_id"], actor_user_id=ctx["user_id"], actor_role=ctx["role"],
                    action="ca_assist.quote", resource_type="ca_assist_quote", resource_id=q_id,
                    outcome="ALLOW", request_id=request_id, ip=ip, detail={"action": action, "pricing_version": int(pv["version"])}, ts_ms=now,
                )
                row = self._conn.execute("SELECT * FROM ca_assist_quotes WHERE id = ?", (q_id,)).fetchone()
                self._commit()
                assert row is not None
                return self._quote_row_to_dto(row, 0)
            except Exception:
                self._rollback()
                raise

    def list_refunds(self) -> dict[str, Any]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM refund_records ORDER BY created_at DESC, id DESC LIMIT 100").fetchall()
        return {
            "items": [
                {
                    "id": r["id"],
                    "quote_id": r["quote_id"],
                    "amount": _paise_to_str(int(r["amount_paise"])),
                    "reason": r["reason"],
                    "created_by": r["created_by"],
                    "created_at": r["created_at"],
                }
                for r in rows
            ],
            "live_payments_released": False,
        }

    def record_refund(self, *, ctx: dict[str, Any], quote_id: str, amount_raw: Any, reason: str, request_id: str, ip: str) -> dict[str, Any]:
        amt_p = _parse_nonneg_paise(amount_raw, "amount", require_positive=True)
        now = self.now_ms()
        ts = _utc_iso(now)
        ref_id = "ref_" + new_id("run", now)[4:]
        with self._lock:
            self._begin()
            try:
                q = self._conn.execute("SELECT * FROM ca_assist_quotes WHERE id = ?", (quote_id,)).fetchone()
                if q is None:
                    self._rollback()
                    raise RequestEdgeError(404, "NOT_FOUND", "Quote not found")
                if str(q["action"]) != "ACCEPT":
                    self._rollback()
                    raise RequestEdgeError(409, "CONFLICT", "Declined CA Assist quotes cost Rs 0.00 and cannot be refunded")
                already = int(self._conn.execute("SELECT COALESCE(SUM(amount_paise), 0) FROM refund_records WHERE quote_id = ?", (quote_id,)).fetchone()[0])
                net_p = int(q["net_payable_paise"])
                if already + amt_p > net_p:
                    self._rollback()
                    raise RequestEdgeError(409, "CONFLICT", "Refund exceeds remaining refundable net payable amount")
                self._conn.execute(
                    "INSERT INTO refund_records (id, quote_id, user_id, amount_paise, reason, created_by, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (ref_id, quote_id, q["user_id"], amt_p, reason, ctx["user_id"], ts),
                )
                self._append_audit(
                    tenant_id=ctx["tenant_id"], actor_user_id=ctx["user_id"], actor_role=ctx["role"],
                    action="ops.refund_record", resource_type="refund", resource_id=ref_id,
                    outcome="ALLOW", request_id=request_id, ip=ip, detail={"amount_paise": amt_p}, ts_ms=now,
                )
                self._commit()
            except RequestEdgeError:
                raise
            except Exception:
                self._rollback()
                raise
        return {
            "id": ref_id,
            "quote_id": quote_id,
            "amount": _paise_to_str(amt_p),
            "remaining_refundable": _paise_to_str(net_p - (already + amt_p)),
            "reason": reason,
            "live_payments_released": False,
            "created_at": ts,
        }

    def get_ops_metrics(self, *, engine_workers_alive: int) -> dict[str, Any]:
        with self._lock:
            tenants_total = int(self._conn.execute("SELECT COUNT(*) FROM tenants").fetchone()[0])
            registered_users = int(
                self._conn.execute(
                    """SELECT COUNT(*) FROM users u
                       WHERE u.status != 'ERASED'
                         AND NOT EXISTS (
                           SELECT 1 FROM memberships m WHERE m.user_id = u.id AND m.role = 'PLATFORM_OPS' AND m.status = 'ACTIVE'
                         )"""
                ).fetchone()[0]
            )
            active_users = int(
                self._conn.execute(
                    """SELECT COUNT(*) FROM users u
                       WHERE u.status != 'ERASED'
                         AND NOT EXISTS (
                           SELECT 1 FROM memberships m WHERE m.user_id = u.id AND m.role = 'PLATFORM_OPS' AND m.status = 'ACTIVE'
                         )
                         AND (
                           EXISTS (SELECT 1 FROM compute_runs cr WHERE cr.created_by = u.id)
                           OR EXISTS (SELECT 1 FROM ca_assist_quotes q WHERE q.user_id = u.id)
                           OR EXISTS (SELECT 1 FROM audit_events ae WHERE ae.actor_user_id = u.id AND ae.action IN ('returns.create','inputs.write','compute.return'))
                         )"""
                ).fetchone()[0]
            )
            pv_cnt = int(self._conn.execute("SELECT COUNT(*) FROM pricing_versions").fetchone()[0])
            cur_pv = int(self._conn.execute("SELECT COALESCE(MAX(version), 1) FROM pricing_versions").fetchone()[0])
            q_acc = int(self._conn.execute("SELECT COUNT(*) FROM ca_assist_quotes WHERE action = 'ACCEPT'").fetchone()[0])
            q_dec = int(self._conn.execute("SELECT COUNT(*) FROM ca_assist_quotes WHERE action = 'DECLINE'").fetchone()[0])
            ref_cnt = int(self._conn.execute("SELECT COUNT(*) FROM refund_records").fetchone()[0])
            up_s = max(0, (self.now_ms() - int(self._ops_metrics["started_ms"])) // 1000)
            req_tot = int(self._ops_metrics["requests_total"])
            err_5 = int(self._ops_metrics["errors_5xx_total"])
        return {
            "uptime_s": up_s,
            "requests_total": req_tot,
            "errors_5xx_total": err_5,
            "compute_queue_depth": 0,
            "engine_workers_alive": engine_workers_alive,
            "db_pool_in_use": 1,
            "tenants_total": tenants_total,
            "registered_users_total": registered_users,
            "active_users_total": active_users,
            "registered_never_used_total": max(0, registered_users - active_users),
            "pricing_versions_total": pv_cnt,
            "current_pricing_version": cur_pv,
            "quotes_accepted_total": q_acc,
            "quotes_declined_total": q_dec,
            "refunds_total": ref_cnt,
            "live_payments_released": False,
        }

    def suspend_tenant(self, *, ctx: dict[str, Any], target_tenant_id: str, reason: str, request_id: str, ip: str) -> dict[str, Any]:
        if not is_valid_id(target_tenant_id, "ten"):
            raise RequestEdgeError(404, "NOT_FOUND", "Workspace not found")
        now = self.now_ms()
        with self._lock:
            t = self._conn.execute("SELECT id, kind, status, version FROM tenants WHERE id = ?", (target_tenant_id,)).fetchone()
            if t is None or t["kind"] == "PLATFORM":
                raise RequestEdgeError(404, "NOT_FOUND", "Workspace not found")
            self._begin()
            try:
                self._conn.execute(
                    "UPDATE tenants SET status = 'SUSPENDED', version = ?, updated_at = ? WHERE id = ?",
                    (int(t["version"]) + 1, _utc_iso(now), target_tenant_id),
                )
                self._append_audit(
                    tenant_id=ctx["tenant_id"], actor_user_id=ctx["user_id"], actor_role=ctx["role"],
                    action="ops.tenant_suspend", resource_type="tenant", resource_id=target_tenant_id,
                    outcome="ALLOW", request_id=request_id, ip=ip, detail={"reason_len": len(reason)}, ts_ms=now,
                )
                self._commit()
            except Exception:
                self._rollback()
                raise
        return {"id": target_tenant_id, "status": "SUSPENDED"}

    def audit_deny(self, *, tenant_id: str, actor_user_id: str | None, actor_role: str, action: str, resource_type: str, request_id: str, ip: str) -> None:
        with self._lock:
            self._begin()
            try:
                self._append_audit(
                    tenant_id=tenant_id, actor_user_id=actor_user_id, actor_role=actor_role,
                    action=action, resource_type=resource_type, resource_id=None,
                    outcome="DENY", request_id=request_id, ip=ip,
                )
                self._commit()
            except Exception:
                self._rollback()
