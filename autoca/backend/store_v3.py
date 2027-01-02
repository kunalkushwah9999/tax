"""Multi-tenant SQLite WAL store for AutoCA v3: Auth, Lockout, RBAC, CA Firm Clients, Audit Chain, DPDP."""
from __future__ import annotations

import base64
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import threading
import time
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .egress import IDLE_TIMEOUT_MS, STEP_UP_WINDOW_MS, mask_pan as _egress_mask_pan, scrub_text as _scrub_text
from .jobs_v8 import DurableJobQueue
from .kms_envelope import KmsProvider, LocalEnvKekProvider
from .totp import (
    build_otpauth_uri,
    consume_backup_code,
    generate_backup_codes,
    generate_totp_secret,
    verify_totp_code,
)

ZERO_HEX64 = "0" * 64
RE_EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[^@\s]{2,24}$")
RE_PAN_SYNTH = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
VALID_CLIENT_STATUSES = ("INTAKE", "DOCS_PENDING", "DRAFT_COMPUTED", "NEEDS_CA_REVIEW", "DRAFT_READY_FOR_REVIEW")


class CryptoShreddedError(RuntimeError):
    """Raised when attempting to read a blob whose tenant DEK has been shredded."""


def _etm_encrypt(key: bytes, plaintext: bytes, aad: bytes) -> str:
    """AES-256-GCM authenticated encryption (cryptography library, 96-bit nonce, AAD-bound)."""
    if len(key) != 32:
        raise ValueError("AES-256-GCM key must be exactly 32 bytes")
    nonce = secrets.token_bytes(12)
    ct_and_tag = AESGCM(key).encrypt(nonce, plaintext, aad)
    return "GCM1:" + base64.b64encode(nonce + ct_and_tag).decode("ascii")


def _legacy_etm1_decrypt(key: bytes, token: str, aad: bytes) -> bytes:
    """Backward-compatibility reader for legacy ETM1: (HMAC-SHA256 CTR + Encrypt-then-MAC) blobs."""
    try:
        raw = base64.b64decode(token[5:].encode("ascii"), validate=True)
    except (ValueError, UnicodeEncodeError) as exc:
        raise ValueError("Malformed base64 in ciphertext envelope") from exc
    if len(raw) < 48:
        raise ValueError("Truncated ciphertext envelope")
    nonce, tag, ct = raw[:16], raw[16:48], raw[48:]
    mac_key = hmac.new(key, b"autoca-mac-v1", hashlib.sha256).digest()
    exp_tag = hmac.new(mac_key, b"ETM1" + nonce + aad + ct, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, exp_tag):
        raise ValueError("Ciphertext authentication tag mismatch")
    enc_key = hmac.new(key, b"autoca-enc-v1", hashlib.sha256).digest()
    pt = bytearray(len(ct))
    counter = 0
    pos = 0
    while pos < len(ct):
        ks = hmac.new(enc_key, nonce + counter.to_bytes(8, "big"), hashlib.sha256).digest()
        take = min(32, len(ct) - pos)
        for i in range(take):
            pt[pos + i] = ct[pos + i] ^ ks[i]
        pos += take
        counter += 1
    return bytes(pt)


def _etm_decrypt(key: bytes, token: str, aad: bytes) -> bytes:
    """Decrypt GCM1: (AES-256-GCM) or legacy ETM1: envelope; fails closed on tag/AAD mismatch."""
    if token.startswith("GCM1:"):
        if len(key) != 32:
            raise ValueError("AES-256-GCM key must be exactly 32 bytes")
        try:
            raw = base64.b64decode(token[5:].encode("ascii"), validate=True)
        except (ValueError, UnicodeEncodeError) as exc:
            raise ValueError("Malformed base64 in ciphertext envelope") from exc
        if len(raw) < 28:  # 12-byte nonce + 16-byte GCM tag
            raise ValueError("Truncated ciphertext envelope")
        nonce, ct_and_tag = raw[:12], raw[12:]
        try:
            return AESGCM(key).decrypt(nonce, ct_and_tag, aad)
        except InvalidTag as exc:
            raise ValueError("Ciphertext authentication tag mismatch") from exc
    if token.startswith("ETM1:"):
        return _legacy_etm1_decrypt(key, token, aad)
    raise ValueError("Unsupported ciphertext envelope")


class AuthError(RuntimeError):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _mask_pan(raw: str | None) -> str | None:
    return _egress_mask_pan(raw)


PBKDF2_SEM = threading.BoundedSemaphore(8)
DEFAULT_PBKDF2_ITERATIONS = 600_000  # OWASP PBKDF2-HMAC-SHA256 recommendation


def hash_password(password: str, iterations: int = DEFAULT_PBKDF2_ITERATIONS) -> str:
    salt = secrets.token_bytes(16)
    with PBKDF2_SEM:
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"pbkdf2_sha256${iterations}${salt.hex()}${dk.hex()}"


def password_needs_rehash(stored: str, target_iterations: int) -> bool:
    try:
        algo, iters_s, _salt_hex, _dk_hex = stored.split("$", 3)
        return algo == "pbkdf2_sha256" and int(iters_s) < int(target_iterations)
    except Exception:
        return True


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iters_s, salt_hex, dk_hex = stored.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        with PBKDF2_SEM:
            dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iters_s))
        return hmac.compare_digest(dk, bytes.fromhex(dk_hex))
    except Exception:
        return False


def _token_hash(token: str) -> bytes:
    return hashlib.sha256(token.encode("utf-8")).digest()


SCHEMA_V3 = """
CREATE TABLE IF NOT EXISTS tenants (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL CHECK (kind IN ('INDIVIDUAL','FIRM')),
    name TEXT NOT NULL,
    audit_seq INTEGER NOT NULL DEFAULT 0,
    audit_head TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    email_lc TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('INDIVIDUAL','FIRM_OWNER','STAFF')),
    password_hash TEXT NOT NULL,
    failed_logins INTEGER NOT NULL DEFAULT 0,
    locked_until_ms INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    FOREIGN KEY (tenant_id) REFERENCES tenants(id)
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash BLOB PRIMARY KEY,
    user_id TEXT NOT NULL,
    tenant_id TEXT NOT NULL,
    role TEXT NOT NULL,
    expires_ms INTEGER NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS clients (
    tenant_id TEXT NOT NULL,
    id TEXT NOT NULL,
    display_name TEXT NOT NULL,
    pan_masked TEXT,
    category TEXT NOT NULL CHECK (category IN ('SALARIED','INVESTOR','FREELANCER','BUSINESS','HNI')),
    status TEXT NOT NULL CHECK (status IN ('INTAKE','DOCS_PENDING','DRAFT_COMPUTED','AUTO_SOLVED','NEEDS_CA_REVIEW','DRAFT_READY_FOR_REVIEW','READY_FOR_FILING')),
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE IF NOT EXISTS saved_returns (
    tenant_id TEXT NOT NULL,
    id TEXT NOT NULL,
    client_id TEXT,
    label TEXT NOT NULL,
    period TEXT NOT NULL,
    itr_form TEXT NOT NULL,
    ca_tier TEXT NOT NULL,
    savings_potential TEXT NOT NULL DEFAULT '0.00',
    record_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (tenant_id, id)
);

CREATE TABLE IF NOT EXISTS audit_events (
    tenant_id TEXT NOT NULL,
    seq INTEGER NOT NULL,
    ts TEXT NOT NULL,
    actor_user_id TEXT,
    action TEXT NOT NULL,
    resource_id TEXT,
    detail TEXT NOT NULL,
    prev_hash TEXT NOT NULL,
    hash TEXT NOT NULL,
    PRIMARY KEY (tenant_id, seq)
);

CREATE TABLE IF NOT EXISTS tenant_keys (
    tenant_id TEXT PRIMARY KEY,
    dek_b64 TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('ACTIVE','SHREDDED')),
    created_at TEXT NOT NULL,
    shredded_at TEXT
);

CREATE TABLE IF NOT EXISTS idempotency_keys (
    tenant_id TEXT NOT NULL,
    idem_key TEXT NOT NULL,
    request_sha256 TEXT NOT NULL DEFAULT '',
    status_code INTEGER NOT NULL,
    response_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (tenant_id, idem_key)
);

CREATE TABLE IF NOT EXISTS ca_tasks (
    tenant_id TEXT NOT NULL,
    id TEXT NOT NULL,
    client_id TEXT,
    title TEXT NOT NULL,
    task_type TEXT NOT NULL CHECK (task_type IN ('FILING','DOC_REQUEST','RECON','NOTICE','GST','TDS')),
    due_date TEXT NOT NULL DEFAULT '',
    priority TEXT NOT NULL CHECK (priority IN ('LOW','MEDIUM','HIGH','CRITICAL')),
    status TEXT NOT NULL CHECK (status IN ('OPEN','IN_PROGRESS','BLOCKED','DONE')),
    assigned_to TEXT NOT NULL DEFAULT '',
    version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (tenant_id, id)
);

CREATE INDEX IF NOT EXISTS idx_clients_tenant_status ON clients(tenant_id, status, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_clients_tenant_updated ON clients(tenant_id, updated_at DESC, id DESC);
CREATE INDEX IF NOT EXISTS idx_clients_tenant_name ON clients(tenant_id, LOWER(display_name) ASC, id ASC);
CREATE INDEX IF NOT EXISTS idx_returns_tenant_created ON saved_returns(tenant_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_returns_tenant_client ON saved_returns(tenant_id, client_id);
CREATE INDEX IF NOT EXISTS idx_sessions_tenant_user ON sessions(tenant_id, user_id);
CREATE INDEX IF NOT EXISTS idx_sessions_expires ON sessions(expires_ms);
CREATE INDEX IF NOT EXISTS idx_tasks_tenant_status ON ca_tasks(tenant_id, status, due_date);
CREATE INDEX IF NOT EXISTS idx_tasks_tenant_client ON ca_tasks(tenant_id, client_id);

CREATE TABLE IF NOT EXISTS loss_ledger_entries (
    tenant_id TEXT NOT NULL,
    lot_id TEXT NOT NULL,
    origin_fy TEXT NOT NULL,
    loss_type TEXT NOT NULL CHECK (loss_type IN ('HP','BUSINESS_NON_SPEC','SPECULATIVE','STCL','LTCL','UNABSORBED_DEPRECIATION','VDA_NON_CARRYFORWARD')),
    original_amount TEXT NOT NULL,
    utilized_amount TEXT NOT NULL DEFAULT '0.00',
    filed_within_due_date INTEGER NOT NULL DEFAULT 1,
    expiry_fy_start INTEGER NOT NULL,
    rule_section TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (tenant_id, lot_id)
);

CREATE TABLE IF NOT EXISTS billing_orders (
    tenant_id TEXT NOT NULL,
    order_id TEXT PRIMARY KEY,
    plan_id TEXT NOT NULL,
    billing_cycle TEXT NOT NULL CHECK (billing_cycle IN ('ANNUAL','MONTHLY')),
    amount_paise INTEGER NOT NULL CHECK (amount_paise >= 0),
    tax_paise INTEGER NOT NULL CHECK (tax_paise >= 0),
    total_paise INTEGER NOT NULL CHECK (total_paise > 0),
    currency TEXT NOT NULL DEFAULT 'INR',
    receipt TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('CREATED','PAID','FAILED','REFUNDED')),
    provider TEXT NOT NULL DEFAULT 'razorpay',
    pg_order_id TEXT UNIQUE,
    pg_payment_id TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS billing_webhook_events (
    event_id TEXT PRIMARY KEY,
    event_type TEXT NOT NULL,
    pg_order_id TEXT,
    outcome TEXT NOT NULL,
    received_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS auth_action_tokens (
    token_hash BLOB PRIMARY KEY,
    user_id TEXT NOT NULL,
    tenant_id TEXT NOT NULL,
    purpose TEXT NOT NULL CHECK (purpose IN ('PASSWORD_RESET','EMAIL_VERIFY')),
    expires_ms INTEGER NOT NULL,
    used_at_ms INTEGER,
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE INDEX IF NOT EXISTS idx_action_tokens_user ON auth_action_tokens(user_id, purpose);
CREATE INDEX IF NOT EXISTS idx_billing_orders_tenant_created ON billing_orders(tenant_id, created_at DESC, order_id DESC);
CREATE INDEX IF NOT EXISTS idx_billing_orders_pg_order ON billing_orders(pg_order_id);
CREATE INDEX IF NOT EXISTS idx_billing_orders_pg_payment ON billing_orders(pg_payment_id);
"""

VALID_TASK_TYPES = ("FILING", "DOC_REQUEST", "RECON", "NOTICE", "GST", "TDS")
VALID_TASK_PRIORITIES = ("LOW", "MEDIUM", "HIGH", "CRITICAL")
VALID_TASK_STATUSES = ("OPEN", "IN_PROGRESS", "BLOCKED", "DONE")


class AutoCAStoreV3:
    """Thread-safe multi-tenant persistence with lock-free PBKDF2 & hash-chained audit logs."""

    def __init__(self, db_path: str = ":memory:", pbkdf2_iterations: int = DEFAULT_PBKDF2_ITERATIONS, kms_provider: KmsProvider | None = None) -> None:
        self.db_path = db_path
        self.pbkdf2_iterations = max(1000, int(pbkdf2_iterations))
        # Precomputed once off-lock so unknown-email logins run constant-work PBKDF2 without stalling self._lock!
        self._dummy_pw_hash = hash_password(secrets.token_urlsafe(24), self.pbkdf2_iterations)
        self.kms: KmsProvider | None = kms_provider if kms_provider is not None else LocalEnvKekProvider.from_env()
        if str(os.environ.get("AUTOCA_REQUIRE_KEK") or "false").strip().lower() == "true" and self.kms is None:
            raise RuntimeError("AUTOCA_REQUIRE_KEK=true requires AUTOCA_MASTER_KEK_B64, AUTOCA_KEK_HEX, or an active KmsProvider")
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.execute("PRAGMA secure_delete=ON")
        self._conn.execute("PRAGMA cache_size=-32000")
        self._conn.execute("PRAGMA temp_store=MEMORY")
        if db_path != ":memory:":
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA synchronous=NORMAL")
        self._conn.execute("PRAGMA busy_timeout=5000")
        self._conn.executescript(SCHEMA_V3)
        # Safe additive migration: add optimistic-locking version column on existing DBs
        cols = {str(r[1]) for r in self._conn.execute("PRAGMA table_info(clients)").fetchall()}
        if "version" not in cols:
            self._conn.execute("ALTER TABLE clients ADD COLUMN version INTEGER NOT NULL DEFAULT 1")
        icols = {str(r[1]) for r in self._conn.execute("PRAGMA table_info(idempotency_keys)").fetchall()}
        if "request_sha256" not in icols:
            self._conn.execute("ALTER TABLE idempotency_keys ADD COLUMN request_sha256 TEXT NOT NULL DEFAULT ''")
        if "pan_enc" not in cols:
            self._conn.execute("ALTER TABLE clients ADD COLUMN pan_enc TEXT NOT NULL DEFAULT ''")
        scols = {str(r[1]) for r in self._conn.execute("PRAGMA table_info(sessions)").fetchall()}
        if "last_seen_ms" not in scols:
            self._conn.execute("ALTER TABLE sessions ADD COLUMN last_seen_ms INTEGER NOT NULL DEFAULT 0")
        if "step_up_ms" not in scols:
            self._conn.execute("ALTER TABLE sessions ADD COLUMN step_up_ms INTEGER NOT NULL DEFAULT 0")
        ucols = {str(r[1]) for r in self._conn.execute("PRAGMA table_info(users)").fetchall()}
        if "totp_secret_enc" not in ucols:
            self._conn.execute("ALTER TABLE users ADD COLUMN totp_secret_enc TEXT NOT NULL DEFAULT ''")
        if "totp_enabled" not in ucols:
            self._conn.execute("ALTER TABLE users ADD COLUMN totp_enabled INTEGER NOT NULL DEFAULT 0")
        if "totp_backup_hashes" not in ucols:
            self._conn.execute("ALTER TABLE users ADD COLUMN totp_backup_hashes TEXT NOT NULL DEFAULT '[]'")
        if "totp_last_step" not in ucols:
            self._conn.execute("ALTER TABLE users ADD COLUMN totp_last_step INTEGER NOT NULL DEFAULT 0")
        if "email_verified" not in ucols:
            self._conn.execute("ALTER TABLE users ADD COLUMN email_verified INTEGER NOT NULL DEFAULT 0")
        if "email_verified_at" not in ucols:
            self._conn.execute("ALTER TABLE users ADD COLUMN email_verified_at TEXT")
        idx_cols = [str(r[2]) for r in self._conn.execute("PRAGMA index_info(idx_clients_tenant_updated)").fetchall()]
        if idx_cols != ["tenant_id", "updated_at", "id"]:
            self._conn.execute("DROP INDEX IF EXISTS idx_clients_tenant_updated")
            self._conn.execute("CREATE INDEX idx_clients_tenant_updated ON clients(tenant_id, updated_at DESC, id DESC)")
        ll_sql_row = self._conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='loss_ledger_entries'").fetchone()
        if ll_sql_row is not None and "UNABSORBED_DEPRECIATION" not in str(ll_sql_row[0]):
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                self._conn.execute(
                    """CREATE TABLE loss_ledger_entries_new (
                        tenant_id TEXT NOT NULL,
                        lot_id TEXT NOT NULL,
                        origin_fy TEXT NOT NULL,
                        loss_type TEXT NOT NULL CHECK (loss_type IN ('HP','BUSINESS_NON_SPEC','SPECULATIVE','STCL','LTCL','UNABSORBED_DEPRECIATION','VDA_NON_CARRYFORWARD')),
                        original_amount TEXT NOT NULL,
                        utilized_amount TEXT NOT NULL DEFAULT '0.00',
                        filed_within_due_date INTEGER NOT NULL DEFAULT 1,
                        expiry_fy_start INTEGER NOT NULL,
                        rule_section TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        PRIMARY KEY (tenant_id, lot_id)
                    )"""
                )
                self._conn.execute("INSERT INTO loss_ledger_entries_new SELECT * FROM loss_ledger_entries")
                self._conn.execute("DROP TABLE loss_ledger_entries")
                self._conn.execute("ALTER TABLE loss_ledger_entries_new RENAME TO loss_ledger_entries")
                self._conn.execute("COMMIT")
            except Exception:
                self._conn.execute("ROLLBACK")
                raise
        self._conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_loss_ledger_tenant_expiry "
            "ON loss_ledger_entries(tenant_id, expiry_fy_start ASC, lot_id ASC)"
        )
        self.jobs = DurableJobQueue(self._conn, self._lock)
        # Ensure dedicated local anonymous demo workspace exists for frictionless free preview saves
        self._ensure_public_demo_tenant()

    def _ensure_public_demo_tenant(self) -> None:
        with self._lock:
            row = self._conn.execute("SELECT id FROM tenants WHERE id = 'ten_local_demo'").fetchone()
            if row is None:
                self._conn.execute(
                    "INSERT INTO tenants (id, kind, name, audit_seq, audit_head, created_at) VALUES (?,?,?,?,?,?)",
                    ("ten_local_demo", "INDIVIDUAL", "Anonymous Local Demo", 0, ZERO_HEX64, _now_iso()),
                )

    def _audit_locked(self, tenant_id: str, actor_user_id: str | None, action: str, resource_id: str | None, detail: str) -> None:
        row = self._conn.execute("SELECT audit_seq, audit_head FROM tenants WHERE id = ?", (tenant_id,)).fetchone()
        if row is None:
            return
        seq = int(row["audit_seq"]) + 1
        prev = str(row["audit_head"])
        ts = _now_iso()
        clean_detail = _scrub_text(detail)[:200]
        raw = f"{tenant_id}|{seq}|{ts}|{actor_user_id or ''}|{action}|{resource_id or ''}|{clean_detail}|{prev}".encode("utf-8")
        digest = hashlib.sha256(raw).hexdigest()
        self._conn.execute(
            "INSERT INTO audit_events (tenant_id, seq, ts, actor_user_id, action, resource_id, detail, prev_hash, hash) VALUES (?,?,?,?,?,?,?,?,?)",
            (tenant_id, seq, ts, actor_user_id, action, resource_id, clean_detail, prev, digest),
        )
        self._conn.execute("UPDATE tenants SET audit_seq = ?, audit_head = ? WHERE id = ?", (seq, digest, tenant_id))

    def register(self, email: str, password: str, display_name: str, account_kind: str = "INDIVIDUAL", workspace_name: str | None = None) -> dict[str, Any]:
        email_lc = email.strip().lower()
        if not RE_EMAIL.fullmatch(email_lc):
            raise AuthError(422, "INVALID_EMAIL", "Valid email address required")
        if len(password) < 10 or len(password) > 128:
            raise AuthError(422, "WEAK_PASSWORD", "Passphrase must be 10..128 characters")
        kind = "FIRM" if account_kind.upper() == "FIRM" else "INDIVIDUAL"
        role = "FIRM_OWNER" if kind == "FIRM" else "INDIVIDUAL"
        pw_hash = hash_password(password, self.pbkdf2_iterations)  # lock-free CPU work!
        tid = f"ten_{secrets.token_hex(6)}"
        uid = f"usr_{secrets.token_hex(6)}"
        tok = f"actok_{secrets.token_urlsafe(32)}"
        ts = _now_iso()
        exp_ms = int(time.time() * 1000) + 24 * 3600 * 1000
        wname = (workspace_name or display_name or email_lc.split("@")[0])[:100]
        with self._lock:
            exists = self._conn.execute("SELECT id FROM users WHERE email_lc = ?", (email_lc,)).fetchone()
            if exists:
                raise AuthError(409, "EMAIL_EXISTS", "Account already exists for this email")
            self._conn.execute(
                "INSERT INTO tenants (id, kind, name, audit_seq, audit_head, created_at) VALUES (?,?,?,?,?,?)",
                (tid, kind, wname, 0, ZERO_HEX64, ts),
            )
            self._conn.execute(
                "INSERT INTO users (id, tenant_id, email_lc, display_name, role, password_hash, failed_logins, locked_until_ms, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (uid, tid, email_lc, display_name[:100] or "User", role, pw_hash, 0, 0, ts),
            )
            self._conn.execute(
                "INSERT INTO sessions (token_hash, user_id, tenant_id, role, expires_ms, created_at, last_seen_ms, step_up_ms) VALUES (?,?,?,?,?,?,?,0)",
                (_token_hash(tok), uid, tid, role, exp_ms, ts, int(time.time() * 1000)),
            )
            self._audit_locked(tid, uid, "auth.register", uid, f"kind={kind}")
        return {
            "access_token": tok,
            "user": {"id": uid, "email": email_lc, "display_name": display_name[:100], "role": role, "tenant_id": tid, "tenant_kind": kind, "workspace_name": wname},
        }

    def login(self, email: str, password: str, *, totp_code: str | None = None) -> dict[str, Any]:
        email_lc = email.strip().lower()
        now_ms = int(time.time() * 1000)
        with self._lock:
            row = self._conn.execute(
                "SELECT u.*, t.kind AS tenant_kind, t.name AS workspace_name FROM users u JOIN tenants t ON t.id = u.tenant_id WHERE u.email_lc = ?",
                (email_lc,),
            ).fetchone()
            if row is None:
                # Constant-work dummy hash (precomputed off-lock) prevents enumeration oracle & global lock stall
                stored_hash = self._dummy_pw_hash
                row_id = None
            else:
                if int(row["locked_until_ms"]) > now_ms:
                    raise AuthError(429, "ACCOUNT_LOCKED", "Account temporarily locked after failed attempts; retry later")
                stored_hash = str(row["password_hash"])
                row_id = str(row["id"])

        pw_ok = verify_password(password, stored_hash)  # lock-free!
        rehash_value: str | None = None
        if row_id is not None and pw_ok and password_needs_rehash(stored_hash, self.pbkdf2_iterations):
            rehash_value = hash_password(password, self.pbkdf2_iterations)  # lock-free CPU upgrade!
        with self._lock:
            if row_id is None:
                raise AuthError(401, "INVALID_CREDENTIALS", "Invalid email or passphrase")
            fresh = self._conn.execute("SELECT * FROM users WHERE id = ?", (row_id,)).fetchone()
            if fresh is None or int(fresh["locked_until_ms"]) > int(time.time() * 1000):
                raise AuthError(429, "ACCOUNT_LOCKED", "Account locked")
            if not pw_ok:
                fails = int(fresh["failed_logins"]) + 1
                lock_until = (int(time.time() * 1000) + 15 * 60 * 1000) if fails >= 5 else 0
                self._conn.execute("UPDATE users SET failed_logins = ?, locked_until_ms = ? WHERE id = ?", (fails, lock_until, row_id))
                self._audit_locked(str(fresh["tenant_id"]), row_id, "auth.login_failed", row_id, f"fails={fails}")
                raise AuthError(401, "INVALID_CREDENTIALS", "Invalid email or passphrase")
            audit_detail = "ok"
            if int(fresh["totp_enabled"] or 0) == 1:
                supplied = str(totp_code or "").strip()
                if not supplied:
                    raise AuthError(401, "TOTP_REQUIRED", "6-digit authenticator code or backup recovery code required")
                tid_f = str(fresh["tenant_id"])
                dek = self._get_or_create_dek_locked(tid_f)
                aad = f"{tid_f}:totp:{row_id}".encode("utf-8")
                secret_b32 = _etm_decrypt(dek, str(fresh["totp_secret_enc"] or ""), aad).decode("ascii")
                ok_totp, new_step = verify_totp_code(secret_b32, supplied, last_step=int(fresh["totp_last_step"] or 0))
                if ok_totp:
                    self._conn.execute("UPDATE users SET totp_last_step = ? WHERE id = ?", (new_step, row_id))
                    audit_detail = "totp_ok"
                else:
                    hashes = json.loads(str(fresh["totp_backup_hashes"] or "[]"))
                    ok_bk, rem_hashes = consume_backup_code(supplied, hashes if isinstance(hashes, list) else [])
                    if ok_bk:
                        self._conn.execute("UPDATE users SET totp_backup_hashes = ? WHERE id = ?", (json.dumps(rem_hashes), row_id))
                        audit_detail = "totp_backup_used"
                    else:
                        fails = int(fresh["failed_logins"]) + 1
                        lock_until = (int(time.time() * 1000) + 15 * 60 * 1000) if fails >= 5 else 0
                        self._conn.execute("UPDATE users SET failed_logins = ?, locked_until_ms = ? WHERE id = ?", (fails, lock_until, row_id))
                        self._audit_locked(tid_f, row_id, "auth.login_totp_failed", row_id, f"fails={fails}")
                        raise AuthError(401, "INVALID_TOTP_CODE", "Invalid or already-used 2FA code")
            if rehash_value is not None:
                self._conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (rehash_value, row_id))
                self._audit_locked(str(fresh["tenant_id"]), row_id, "auth.password_rehash", row_id, f"iters={self.pbkdf2_iterations}")
            tok = f"actok_{secrets.token_urlsafe(32)}"
            ts = _now_iso()
            exp_ms = int(time.time() * 1000) + 24 * 3600 * 1000
            self._conn.execute("UPDATE users SET failed_logins = 0, locked_until_ms = 0 WHERE id = ?", (row_id,))
            self._conn.execute(
                "INSERT INTO sessions (token_hash, user_id, tenant_id, role, expires_ms, created_at, last_seen_ms, step_up_ms) VALUES (?,?,?,?,?,?,?,0)",
                (_token_hash(tok), row_id, str(fresh["tenant_id"]), str(fresh["role"]), exp_ms, ts, int(time.time() * 1000)),
            )
            self._audit_locked(str(fresh["tenant_id"]), row_id, "auth.login", row_id, audit_detail)
            trow = self._conn.execute("SELECT kind, name FROM tenants WHERE id = ?", (str(fresh["tenant_id"]),)).fetchone()
        return {
            "access_token": tok,
            "user": {
                "id": row_id,
                "email": str(fresh["email_lc"]),
                "display_name": str(fresh["display_name"]),
                "role": str(fresh["role"]),
                "tenant_id": str(fresh["tenant_id"]),
                "tenant_kind": str(trow["kind"]),
                "workspace_name": str(trow["name"]),
            },
        }

    def authenticate(self, token: str | None) -> dict[str, Any] | None:
        if not token:
            return None
        th = _token_hash(token)
        now_ms = int(time.time() * 1000)
        with self._lock:
            row = self._conn.execute(
                "SELECT s.user_id, s.tenant_id, s.role, s.expires_ms, s.last_seen_ms, s.step_up_ms, u.email_lc, u.display_name, t.kind AS tenant_kind, t.name AS workspace_name "
                "FROM sessions s JOIN users u ON u.id = s.user_id JOIN tenants t ON t.id = s.tenant_id "
                "WHERE s.token_hash = ?",
                (th,),
            ).fetchone()
            if row is None or int(row["expires_ms"]) < now_ms:
                return None
            last_seen = int(row["last_seen_ms"] or 0)
            if last_seen > 0 and (now_ms - last_seen) > IDLE_TIMEOUT_MS:
                self._conn.execute("DELETE FROM sessions WHERE token_hash = ?", (th,))
                return None
            if last_seen == 0 or (now_ms - last_seen) >= 30_000:
                self._conn.execute("UPDATE sessions SET last_seen_ms = ? WHERE token_hash = ?", (now_ms, th))
            step_up_ms = int(row["step_up_ms"] or 0)
            return {
                "id": str(row["user_id"]),
                "tenant_id": str(row["tenant_id"]),
                "role": str(row["role"]),
                "email": str(row["email_lc"]),
                "display_name": str(row["display_name"]),
                "tenant_kind": str(row["tenant_kind"]),
                "workspace_name": str(row["workspace_name"]),
                "token_hash": th,
                "step_up_active": step_up_ms > 0 and (now_ms - step_up_ms) <= STEP_UP_WINDOW_MS,
            }

    def reveal_pii(
        self,
        tenant_id: str,
        actor_uid: str,
        actor_role: str,
        token_hash: bytes,
        *,
        field_class: str,
        record_id: str,
        password: str | None = None,
    ) -> dict[str, Any]:
        """P4 step-up reveal: 10-min step-up window, 404 cross-tenant, zero-PII audit event."""
        if actor_role == "STAFF":
            raise AuthError(403, "FORBIDDEN", "STAFF role cannot reveal protected personal fields")
        fc = field_class.strip().lower()
        if fc not in ("pan", "email"):
            raise AuthError(422, "INVALID_FIELD_CLASS", "field_class must be 'pan' or 'email'")
        now_ms = int(time.time() * 1000)
        with self._lock:
            urow = self._conn.execute(
                "SELECT password_hash, email_lc, failed_logins, locked_until_ms FROM users WHERE id = ? AND tenant_id = ?",
                (actor_uid, tenant_id),
            ).fetchone()
            srow = self._conn.execute("SELECT step_up_ms FROM sessions WHERE token_hash = ? AND tenant_id = ?", (token_hash, tenant_id)).fetchone()
            if urow is None or srow is None:
                raise AuthError(401, "UNAUTHENTICATED", "Session invalid")
            if int(urow["locked_until_ms"] or 0) > now_ms:
                raise AuthError(429, "ACCOUNT_LOCKED", "Account temporarily locked after failed attempts; retry later")
            stored_hash = str(urow["password_hash"])
            step_up_ms = int(srow["step_up_ms"] or 0)
            email_val = str(urow["email_lc"])

        if password is not None and password != "":
            if not verify_password(password, stored_hash):
                with self._lock:
                    fr = self._conn.execute("SELECT failed_logins FROM users WHERE id = ? AND tenant_id = ?", (actor_uid, tenant_id)).fetchone()
                    fails = (int(fr["failed_logins"]) if fr else 0) + 1
                    lock_until = (int(time.time() * 1000) + 15 * 60 * 1000) if fails >= 5 else 0
                    self._conn.execute(
                        "UPDATE users SET failed_logins = ?, locked_until_ms = ? WHERE id = ? AND tenant_id = ?",
                        (fails, lock_until, actor_uid, tenant_id),
                    )
                    self._audit_locked(tenant_id, actor_uid, "pii.reveal_denied", record_id[:64], f"field={fc};reason=bad_step_up;fails={fails}")
                raise AuthError(403, "STEP_UP_FAILED", "Step-up verification failed")
            with self._lock:
                self._conn.execute("UPDATE users SET failed_logins = 0, locked_until_ms = 0 WHERE id = ? AND tenant_id = ?", (actor_uid, tenant_id))
                self._conn.execute("UPDATE sessions SET step_up_ms = ? WHERE token_hash = ?", (now_ms, token_hash))
        elif step_up_ms <= 0 or (now_ms - step_up_ms) > STEP_UP_WINDOW_MS:
            raise AuthError(403, "STEP_UP_REQUIRED", "Recent password confirmation required within 10 minutes")

        with self._lock:
            if fc == "email":
                if record_id not in ("me", actor_uid):
                    raise AuthError(404, "NOT_FOUND", "Record not found")
                val = email_val
            else:
                crow = self._conn.execute("SELECT pan_enc FROM clients WHERE tenant_id = ? AND id = ?", (tenant_id, record_id)).fetchone()
                if crow is None:
                    raise AuthError(404, "NOT_FOUND", "Record not found")
                pan_enc = str(crow["pan_enc"] or "")
                if not pan_enc:
                    raise AuthError(404, "NOT_FOUND", "No protected PAN stored for this record")
                dek = self._get_or_create_dek_locked(tenant_id)
                aad = f"{tenant_id}:pan:{record_id}".encode("utf-8")
                val = _etm_decrypt(dek, pan_enc, aad).decode("utf-8")
            self._audit_locked(tenant_id, actor_uid, "pii.reveal", record_id[:64], f"field={fc};step_up=ok")
        return {"ok": True, "field_class": fc, "record_id": record_id, "value": val, "expires_in_s": 30, "one_time": True}

    def logout(self, token: str | None) -> None:
        if not token:
            return
        with self._lock:
            self._conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_token_hash(token),))

    def _get_or_create_dek_locked(self, tenant_id: str) -> bytes:
        row = self._conn.execute("SELECT dek_b64, state FROM tenant_keys WHERE tenant_id = ?", (tenant_id,)).fetchone()
        if row is not None:
            if str(row["state"]) != "ACTIVE":
                raise CryptoShreddedError(f"Tenant DEK destroyed for {tenant_id}")
            stored = str(row["dek_b64"])
            if stored.startswith(("KMS2:", "KMS1:")):
                if self.kms is None:
                    raise CryptoShreddedError("KMS provider required to unwrap KMS DEK")
                return self.kms.unwrap_dek(stored, tenant_id)
            return base64.b64decode(stored.encode("ascii"))
        dek = secrets.token_bytes(32)
        stored_val = self.kms.wrap_dek(dek, tenant_id) if self.kms is not None else base64.b64encode(dek).decode("ascii")
        self._conn.execute(
            "INSERT INTO tenant_keys (tenant_id, dek_b64, state, created_at) VALUES (?,?,?,?)",
            (tenant_id, stored_val, "ACTIVE", _now_iso()),
        )
        return dek

    def _encrypt_return_locked(self, tenant_id: str, rid: str, obj: dict[str, Any]) -> str:
        dek = self._get_or_create_dek_locked(tenant_id)
        aad = f"{tenant_id}:{rid}".encode("utf-8")
        pt = json.dumps(obj, separators=(",", ":")).encode("utf-8")
        return _etm_encrypt(dek, pt, aad)

    def _decrypt_return_locked(self, tenant_id: str, rid: str, stored: str) -> dict[str, Any]:
        # Fail closed: accept GCM1 (AES-256-GCM) and legacy ETM1 blobs only; reject plaintext downgrades.
        if not stored.startswith(("GCM1:", "ETM1:")):
            raise ValueError("Unsupported or downgraded ciphertext envelope")
        row = self._conn.execute("SELECT dek_b64, state FROM tenant_keys WHERE tenant_id = ?", (tenant_id,)).fetchone()
        if row is None or str(row["state"]) != "ACTIVE":
            raise CryptoShreddedError(f"Tenant key shredded for {tenant_id}")
        raw_dek = str(row["dek_b64"])
        if raw_dek.startswith(("KMS2:", "KMS1:")):
            if self.kms is None:
                raise CryptoShreddedError("KMS provider required to unwrap KMS DEK")
            dek = self.kms.unwrap_dek(raw_dek, tenant_id)
        else:
            dek = base64.b64decode(raw_dek.encode("ascii"))
        aad = f"{tenant_id}:{rid}".encode("utf-8")
        return json.loads(_etm_decrypt(dek, stored, aad).decode("utf-8"))

    def rotate_tenant_deks(self) -> dict[str, Any]:
        """Re-wrap every active tenant DEK under the active KMS KEK version (zero downtime, zero return re-encryption)."""
        if self.kms is None:
            raise RuntimeError("No KMS provider configured for KEK rotation")
        rotated = 0
        with self._lock:
            rows = self._conn.execute("SELECT tenant_id, dek_b64 FROM tenant_keys WHERE state = 'ACTIVE'").fetchall()
            for r in rows:
                tid = str(r["tenant_id"])
                stored = str(r["dek_b64"])
                dek = self.kms.unwrap_dek(stored, tid) if stored.startswith(("KMS2:", "KMS1:")) else base64.b64decode(stored.encode("ascii"))
                new_wrapped = self.kms.wrap_dek(dek, tid)
                self._conn.execute("UPDATE tenant_keys SET dek_b64 = ? WHERE tenant_id = ?", (new_wrapped, tid))
                rotated += 1
        return {"ok": True, "rotated_tenants": rotated, "active_kek_version": self.kms.active_version}

    # --- Saved Returns (Strictly Tenant-Scoped + DEK Encrypted at Rest) ---
    def save_return(self, tenant_id: str, actor_uid: str | None, label: str, record: dict[str, Any], client_id: str | None = None) -> dict[str, Any]:
        rid = f"ac_{secrets.token_hex(6)}"
        now = _now_iso()
        eng = record["engine_result"]
        esc = record["ca_escalation"]
        opt = record.get("optimizer") or {}
        savings = str(opt.get("total_identified_potential") or "0.00")
        payload = {**record, "id": rid, "label": label[:120], "client_id": client_id, "created_at": now}
        with self._lock:
            if client_id:
                c = self._conn.execute("SELECT id FROM clients WHERE tenant_id = ? AND id = ?", (tenant_id, client_id)).fetchone()
                if c is None:
                    raise AuthError(404, "CLIENT_NOT_FOUND", "Client not found in this workspace")
            sealed = self._encrypt_return_locked(tenant_id, rid, payload)
            self._conn.execute(
                "INSERT INTO saved_returns (tenant_id, id, client_id, label, period, itr_form, ca_tier, savings_potential, record_json, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (tenant_id, rid, client_id, payload["label"], eng.get("period", "FY2025-26"), eng.get("itr_form", ""), esc.get("tier", ""), savings, sealed, now),
            )
            self._audit_locked(tenant_id, actor_uid, "returns.save", rid, f"form={eng.get('itr_form')} tier={esc.get('tier')} enc=GCM1")
        return {"id": rid, "client_id": client_id, "label": payload["label"], "period": eng.get("period"), "itr_form": eng.get("itr_form"), "ca_tier": esc.get("tier"), "savings_potential": savings, "created_at": now}

    def list_returns(self, tenant_id: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, client_id, label, period, itr_form, ca_tier, savings_potential, created_at FROM saved_returns WHERE tenant_id = ? ORDER BY created_at DESC LIMIT 200",
                (tenant_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_return(self, tenant_id: str, rid: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT record_json FROM saved_returns WHERE tenant_id = ? AND id = ?", (tenant_id, rid)).fetchone()
            if row is None:
                return None
            return self._decrypt_return_locked(tenant_id, rid, str(row["record_json"]))

    def delete_return(self, tenant_id: str, actor_uid: str | None, rid: str) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM saved_returns WHERE tenant_id = ? AND id = ?", (tenant_id, rid))
            if cur.rowcount > 0:
                self._audit_locked(tenant_id, actor_uid, "returns.delete", rid, "dpdp_delete")
                return True
            return False

    @staticmethod
    def _reject_formula_prefix(value: str | None, field: str) -> None:
        if not value:
            return
        for cand in (value, value.lstrip()):
            if cand and cand[0] in ("=", "+", "-", "@", "\t", "\r"):
                raise ValueError(f"Formula-injection prefix rejected in {field}")

    # --- CA Firm Client Management ---
    def create_client(
        self,
        tenant_id: str,
        actor_uid: str,
        display_name: str,
        pan: str | None,
        category: str,
        status: str = "INTAKE",
        notes: str = "",
        *,
        idem_key: str | None = None,
        request_sha256: str = "",
    ) -> dict[str, Any]:
        self._reject_formula_prefix(display_name, "display_name")
        self._reject_formula_prefix(notes, "notes")
        cid = f"cli_{secrets.token_hex(6)}"
        cat = category.upper() if category.upper() in ("SALARIED", "INVESTOR", "FREELANCER", "BUSINESS", "HNI") else "SALARIED"
        st = status.upper() if status.upper() in VALID_CLIENT_STATUSES else "INTAKE"
        now = _now_iso()
        masked = _mask_pan(pan)
        clean_idem = f"clients.post:{idem_key.strip()[:128]}" if (idem_key and idem_key.strip()) else None
        with self._lock:
            if clean_idem:
                cached = self._conn.execute(
                    "SELECT request_sha256, response_json FROM idempotency_keys WHERE tenant_id = ? AND idem_key = ?",
                    (tenant_id, clean_idem),
                ).fetchone()
                if cached is not None:
                    old_sha = str(cached["request_sha256"] or "")
                    if old_sha and request_sha256 and old_sha != request_sha256:
                        raise AuthError(409, "IDEMPOTENCY_PAYLOAD_MISMATCH", "Idempotency-Key reused with a different request payload")
                    doc = json.loads(str(cached["response_json"]))
                    return {**doc["client"], "_replayed": True}
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                pan_enc = ""
                if pan and RE_PAN_SYNTH.fullmatch(pan.strip().upper()):
                    dek = self._get_or_create_dek_locked(tenant_id)
                    aad = f"{tenant_id}:pan:{cid}".encode("utf-8")
                    pan_enc = _etm_encrypt(dek, pan.strip().upper().encode("utf-8"), aad)
                self._conn.execute(
                    "INSERT INTO clients (tenant_id, id, display_name, pan_masked, pan_enc, category, status, notes, version, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,1,?,?)",
                    (tenant_id, cid, display_name[:100], masked, pan_enc, cat, st, notes[:400], now, now),
                )
                self._audit_locked(tenant_id, actor_uid, "clients.create", cid, f"category={cat}")
                cli_obj = {"id": cid, "display_name": display_name[:100], "pan_masked": masked, "category": cat, "status": st, "notes": notes[:400], "version": 1, "created_at": now, "updated_at": now}
                if clean_idem:
                    self._conn.execute(
                        "INSERT INTO idempotency_keys (tenant_id, idem_key, request_sha256, status_code, response_json, created_at) VALUES (?,?,?,?,?,?)",
                        (tenant_id, clean_idem, request_sha256, 201, json.dumps({"ok": True, "client": cli_obj}, separators=(",", ":")), now),
                    )
                self._conn.execute("COMMIT")
                return cli_obj
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise

    def list_clients(self, tenant_id: str) -> list[dict[str, Any]]:
        return self.list_clients_paged(tenant_id, limit=500, offset=0)["items"]

    def list_clients_paged(
        self,
        tenant_id: str,
        *,
        q: str = "",
        status: str = "",
        category: str = "",
        sort: str = "updated_desc",
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        clauses = ["tenant_id = ?"]
        params: list[Any] = [tenant_id]
        if q.strip():
            esc_q = q.strip()[:60].replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            like = f"%{esc_q}%"
            clauses.append("(display_name LIKE ? ESCAPE '\\' OR COALESCE(pan_masked,'') LIKE ? ESCAPE '\\' OR notes LIKE ? ESCAPE '\\')")
            params.extend([like, like, like])
        if status.strip() and status.strip().upper() in VALID_CLIENT_STATUSES:
            clauses.append("status = ?")
            params.append(status.strip().upper())
        if category.strip() and category.strip().upper() in ("SALARIED", "INVESTOR", "FREELANCER", "BUSINESS", "HNI"):
            clauses.append("category = ?")
            params.append(category.strip().upper())
        where = " AND ".join(clauses)
        order_sql = {
            "updated_desc": "updated_at DESC, id DESC",
            "name_asc": "LOWER(display_name) ASC, id ASC",
            "status_asc": "status ASC, updated_at DESC",
        }.get(sort, "updated_at DESC, id DESC")
        lim = max(1, min(500, int(limit)))
        off = max(0, int(offset))
        with self._lock:
            total = int(self._conn.execute(f"SELECT COUNT(*) FROM clients WHERE {where}", params).fetchone()[0])
            rows = self._conn.execute(
                f"SELECT id, display_name, pan_masked, category, status, notes, version, created_at, updated_at FROM clients WHERE {where} ORDER BY {order_sql} LIMIT ? OFFSET ?",
                [*params, lim, off],
            ).fetchall()
        return {"items": [dict(r) for r in rows], "total": total, "limit": lim, "offset": off}

    def update_client_status(self, tenant_id: str, actor_uid: str, cid: str, status: str, *, expected_version: int | None = None) -> dict[str, Any] | None:
        now = _now_iso()
        with self._lock:
            # A18-G2: check tenant ownership before validating status to prevent cross-tenant 422 oracle.
            owned = self._conn.execute("SELECT version FROM clients WHERE tenant_id = ? AND id = ?", (tenant_id, cid)).fetchone()
            if owned is None:
                return None
            st = status.upper()
            if st not in VALID_CLIENT_STATUSES:
                raise AuthError(422, "INVALID_STATUS", f"Status must be one of {VALID_CLIENT_STATUSES}")
            if expected_version is not None:
                cur = self._conn.execute(
                    "UPDATE clients SET status = ?, version = version + 1, updated_at = ? WHERE tenant_id = ? AND id = ? AND version = ?",
                    (st, now, tenant_id, cid, int(expected_version)),
                )
                if cur.rowcount == 0:
                    raise AuthError(409, "VERSION_CONFLICT", f"Client was modified concurrently (current version={owned['version']}, expected={expected_version})")
            else:
                cur = self._conn.execute(
                    "UPDATE clients SET status = ?, version = version + 1, updated_at = ? WHERE tenant_id = ? AND id = ?",
                    (st, now, tenant_id, cid),
                )
                if cur.rowcount == 0:
                    return None
            self._audit_locked(tenant_id, actor_uid, "clients.status", cid, f"status={st}")
            row = self._conn.execute("SELECT id, display_name, pan_masked, category, status, notes, version, created_at, updated_at FROM clients WHERE tenant_id = ? AND id = ?", (tenant_id, cid)).fetchone()
        return dict(row)

    # --- Idempotency Keys ---
    def get_idempotent(self, tenant_id: str, idem_key: str) -> tuple[int, dict[str, Any]] | None:
        clean_k = idem_key.strip()[:128]
        if not clean_k:
            return None
        with self._lock:
            row = self._conn.execute("SELECT status_code, response_json FROM idempotency_keys WHERE tenant_id = ? AND idem_key = ?", (tenant_id, clean_k)).fetchone()
        if row is None:
            return None
        return int(row["status_code"]), json.loads(str(row["response_json"]))

    def save_idempotent(self, tenant_id: str, idem_key: str, status_code: int, body: dict[str, Any]) -> None:
        clean_k = idem_key.strip()[:128]
        if not clean_k:
            return
        with self._lock:
            self._conn.execute(
                "INSERT OR IGNORE INTO idempotency_keys (tenant_id, idem_key, status_code, response_json, created_at) VALUES (?,?,?,?,?)",
                (tenant_id, clean_k, int(status_code), json.dumps(body, separators=(",", ":")), _now_iso()),
            )

    # --- CA Tasks & Document Requests ---
    def create_task(self, tenant_id: str, actor_uid: str, title: str, *, client_id: str | None = None, task_type: str = "FILING", due_date: str = "", priority: str = "MEDIUM", assigned_to: str = "") -> dict[str, Any]:
        tt = task_type.upper() if task_type.upper() in VALID_TASK_TYPES else "FILING"
        pr = priority.upper() if priority.upper() in VALID_TASK_PRIORITIES else "MEDIUM"
        clean_title = title.strip()[:160]
        if not clean_title:
            raise AuthError(422, "INVALID_TITLE", "Task title is required")
        clean_assignee = assigned_to.strip()[:80]
        self._reject_formula_prefix(clean_title, "title")
        self._reject_formula_prefix(clean_assignee, "assigned_to")
        tid_task = f"tsk_{secrets.token_hex(6)}"
        now = _now_iso()
        with self._lock:
            if client_id:
                c = self._conn.execute("SELECT id FROM clients WHERE tenant_id = ? AND id = ?", (tenant_id, client_id)).fetchone()
                if c is None:
                    raise AuthError(404, "CLIENT_NOT_FOUND", "Client not found in this workspace")
            self._conn.execute(
                "INSERT INTO ca_tasks (tenant_id, id, client_id, title, task_type, due_date, priority, status, assigned_to, version, created_at, updated_at) "
                "VALUES (?,?,?,?,?,?,?,'OPEN',?,1,?,?)",
                (tenant_id, tid_task, client_id, clean_title, tt, due_date.strip()[:16], pr, clean_assignee, now, now),
            )
            self._audit_locked(tenant_id, actor_uid, "tasks.create", tid_task, f"type={tt} priority={pr}")
        return {"id": tid_task, "client_id": client_id, "title": clean_title, "task_type": tt, "due_date": due_date.strip()[:16], "priority": pr, "status": "OPEN", "assigned_to": clean_assignee, "version": 1, "created_at": now, "updated_at": now}

    def list_tasks(self, tenant_id: str, *, status: str = "", limit: int = 100, offset: int = 0) -> dict[str, Any]:
        clauses = ["tenant_id = ?"]
        params: list[Any] = [tenant_id]
        if status.strip() and status.strip().upper() in VALID_TASK_STATUSES:
            clauses.append("status = ?")
            params.append(status.strip().upper())
        where = " AND ".join(clauses)
        lim = max(1, min(200, int(limit)))
        off = max(0, int(offset))
        with self._lock:
            total = int(self._conn.execute(f"SELECT COUNT(*) FROM ca_tasks WHERE {where}", params).fetchone()[0])
            rows = self._conn.execute(
                f"SELECT id, client_id, title, task_type, due_date, priority, status, assigned_to, version, created_at, updated_at FROM ca_tasks WHERE {where} ORDER BY due_date ASC, updated_at DESC LIMIT ? OFFSET ?",
                [*params, lim, off],
            ).fetchall()
        return {"items": [dict(r) for r in rows], "total": total, "limit": lim, "offset": off}

    def update_task_status(self, tenant_id: str, actor_uid: str, task_id: str, status: str) -> dict[str, Any] | None:
        st = status.upper()
        if st not in VALID_TASK_STATUSES:
            raise AuthError(422, "INVALID_STATUS", f"Task status must be one of {VALID_TASK_STATUSES}")
        now = _now_iso()
        with self._lock:
            cur = self._conn.execute(
                "UPDATE ca_tasks SET status = ?, version = version + 1, updated_at = ? WHERE tenant_id = ? AND id = ?",
                (st, now, tenant_id, task_id),
            )
            if cur.rowcount == 0:
                return None
            self._audit_locked(tenant_id, actor_uid, "tasks.status", task_id, f"status={st}")
            row = self._conn.execute("SELECT id, client_id, title, task_type, due_date, priority, status, assigned_to, version, created_at, updated_at FROM ca_tasks WHERE tenant_id = ? AND id = ?", (tenant_id, task_id)).fetchone()
        return dict(row)

    def bulk_update_client_status(self, tenant_id: str, actor_uid: str, client_ids: list[str], status: str) -> int:
        st = status.upper()
        if st not in VALID_CLIENT_STATUSES:
            raise AuthError(422, "INVALID_STATUS", f"Status must be one of {VALID_CLIENT_STATUSES}")
        clean_ids = [str(c).strip() for c in client_ids[:200] if str(c).strip()]
        if not clean_ids:
            return 0
        now = _now_iso()
        ph = ",".join("?" for _ in clean_ids)
        with self._lock:
            cur = self._conn.execute(
                f"UPDATE clients SET status = ?, version = version + 1, updated_at = ? WHERE tenant_id = ? AND id IN ({ph})",
                [st, now, tenant_id, *clean_ids],
            )
            updated = cur.rowcount
            self._audit_locked(tenant_id, actor_uid, "clients.bulk_status", None, f"status={st} count={updated}")
        return updated

    def delete_client(self, tenant_id: str, actor_uid: str, cid: str) -> bool:
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                cur = self._conn.execute("DELETE FROM clients WHERE tenant_id = ? AND id = ?", (tenant_id, cid))
                if cur.rowcount > 0:
                    self._conn.execute("DELETE FROM saved_returns WHERE tenant_id = ? AND client_id = ?", (tenant_id, cid))
                    self._conn.execute("DELETE FROM ca_tasks WHERE tenant_id = ? AND client_id = ?", (tenant_id, cid))
                    self._audit_locked(tenant_id, actor_uid, "clients.delete", cid, "dpdp_delete")
                    self._conn.execute("COMMIT")
                    return True
                self._conn.execute("COMMIT")
                return False
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise

    def firm_dashboard_kpis(self, tenant_id: str) -> dict[str, Any]:
        with self._lock:
            c_rows = self._conn.execute("SELECT status, category FROM clients WHERE tenant_id = ?", (tenant_id,)).fetchall()
            r_rows = self._conn.execute("SELECT ca_tier, savings_potential FROM saved_returns WHERE tenant_id = ?", (tenant_id,)).fetchall()
        total_cli = len(c_rows)
        total_ret = len(r_rows)
        ca_needed = sum(1 for r in r_rows if r["ca_tier"] == "HUMAN_CA_REQUIRED")
        auto_ok = total_ret - ca_needed
        total_sav = sum((Decimal(str(r["savings_potential"] or "0.00")) for r in r_rows), Decimal("0.00"))
        auto_pct = f"{(auto_ok * 100 // total_ret) if total_ret else 100}%"
        by_status: dict[str, int] = {s: 0 for s in VALID_CLIENT_STATUSES}
        for c in c_rows:
            by_status[str(c["status"])] = by_status.get(str(c["status"]), 0) + 1
        return {
            "total_clients": total_cli,
            "total_returns": total_ret,
            "auto_solved_returns": auto_ok,
            "ca_escalated_returns": ca_needed,
            "auto_solved_pct": auto_pct,
            "total_savings_identified": f"{total_sav:.2f}",
            "clients_by_status": by_status,
        }

    # --- Tamper-Evident Audit Chain Verification & DPDP ---
    def verify_audit_chain(self, tenant_id: str) -> dict[str, Any]:
        with self._lock:
            trow = self._conn.execute("SELECT audit_seq, audit_head FROM tenants WHERE id = ?", (tenant_id,)).fetchone()
            if trow is None:
                return {"ok": False, "checked": 0, "error": "tenant_not_found"}
            rows = self._conn.execute("SELECT * FROM audit_events WHERE tenant_id = ? ORDER BY seq ASC", (tenant_id,)).fetchall()
        prev = ZERO_HEX64
        for idx, r in enumerate(rows, start=1):
            if int(r["seq"]) != idx or str(r["prev_hash"]) != prev:
                return {"ok": False, "checked": idx - 1, "error": f"chain_break_at_seq_{idx}"}
            raw = f"{r['tenant_id']}|{r['seq']}|{r['ts']}|{r['actor_user_id'] or ''}|{r['action']}|{r['resource_id'] or ''}|{r['detail']}|{prev}".encode("utf-8")
            calc = hashlib.sha256(raw).hexdigest()
            if calc != str(r["hash"]):
                return {"ok": False, "checked": idx - 1, "error": f"hash_mismatch_at_seq_{idx}"}
            prev = calc
        ok = (len(rows) == int(trow["audit_seq"])) and (prev == str(trow["audit_head"]))
        return {"ok": ok, "checked": len(rows), "head_hash": prev}

    def create_staff_member(self, tenant_id: str, actor_uid: str, email: str, password: str, display_name: str) -> dict[str, Any]:
        """Add a least-privilege STAFF user inside an existing FIRM tenant."""
        em = email.strip().lower()
        if not RE_EMAIL.fullmatch(em):
            raise AuthError(422, "INVALID_EMAIL", "Provide a valid email address")
        if len(password) < 10 or len(password) > 128:
            raise AuthError(422, "WEAK_PASSWORD", "Passphrase must be 10-128 characters")
        pw_hash = hash_password(password, self.pbkdf2_iterations)
        uid = f"usr_{secrets.token_hex(6)}"
        now = _now_iso()
        with self._lock:
            trow = self._conn.execute("SELECT kind FROM tenants WHERE id = ?", (tenant_id,)).fetchone()
            if trow is None or str(trow["kind"]) != "FIRM":
                raise AuthError(403, "FORBIDDEN", "Only CA Firm workspaces can invite STAFF users")
            if self._conn.execute("SELECT id FROM users WHERE email_lc = ?", (em,)).fetchone() is not None:
                raise AuthError(409, "EMAIL_EXISTS", "An account with this email already exists")
            self._conn.execute(
                "INSERT INTO users (id, tenant_id, email_lc, display_name, role, password_hash, failed_logins, locked_until_ms, created_at) VALUES (?,?,?,?,?,?,0,0,?)",
                (uid, tenant_id, em, display_name.strip()[:80] or "Staff Member", "STAFF", pw_hash, now),
            )
            self._audit_locked(tenant_id, actor_uid, "staff.create", uid, f"role=STAFF")
        return {"id": uid, "tenant_id": tenant_id, "email": em, "display_name": display_name.strip()[:80] or "Staff Member", "role": "STAFF", "created_at": now}

    def issue_action_token(self, email: str, purpose: str) -> str | None:
        """Issue a single-use, expiring, SHA-256-hashed token (returns raw token ONLY to caller/mailer hook)."""
        if purpose not in ("PASSWORD_RESET", "EMAIL_VERIFY"):
            raise ValueError(f"Unsupported action token purpose: {purpose!r}")
        email_lc = str(email or "").strip().lower()
        if not RE_EMAIL.fullmatch(email_lc):
            return None
        ttl_ms = 15 * 60 * 1000 if purpose == "PASSWORD_RESET" else 24 * 3600 * 1000
        now_ms = int(time.time() * 1000)
        ts = _now_iso()
        raw_tok = secrets.token_urlsafe(32)
        th = _token_hash(raw_tok)
        with self._lock:
            row = self._conn.execute("SELECT id, tenant_id, email_verified FROM users WHERE email_lc = ?", (email_lc,)).fetchone()
            if row is None:
                return None
            if purpose == "EMAIL_VERIFY" and int(row["email_verified"] or 0) == 1:
                return None
            uid = str(row["id"])
            tid = str(row["tenant_id"])
            self._conn.execute(
                "DELETE FROM auth_action_tokens WHERE user_id = ? AND purpose = ? AND used_at_ms IS NULL",
                (uid, purpose),
            )
            self._conn.execute(
                "INSERT INTO auth_action_tokens (token_hash, user_id, tenant_id, purpose, expires_ms, used_at_ms, created_at) VALUES (?,?,?,?,?,NULL,?)",
                (th, uid, tid, purpose, now_ms + ttl_ms, ts),
            )
            self._audit_locked(tid, uid, f"auth.{purpose.lower()}_issued", uid, "hashed_single_use")
        return raw_tok

    def confirm_password_reset(self, token: str, new_password: str) -> dict[str, Any]:
        """Consume a PASSWORD_RESET token atomically, update password hash, unlock, and revoke all sessions."""
        raw_tok = str(token or "").strip()
        if len(raw_tok) < 20 or len(raw_tok) > 256:
            raise AuthError(400, "INVALID_OR_EXPIRED_TOKEN", "Invalid or expired reset token")
        if len(new_password) < 10 or len(new_password) > 128:
            raise AuthError(422, "WEAK_PASSWORD", "Passphrase must be 10..128 characters")
        new_hash = hash_password(new_password, self.pbkdf2_iterations)  # lock-free!
        th = _token_hash(raw_tok)
        now_ms = int(time.time() * 1000)
        with self._lock:
            row = self._conn.execute(
                "SELECT user_id, tenant_id, expires_ms, used_at_ms FROM auth_action_tokens WHERE token_hash = ? AND purpose = 'PASSWORD_RESET'",
                (th,),
            ).fetchone()
            if row is None or row["used_at_ms"] is not None or int(row["expires_ms"]) <= now_ms:
                raise AuthError(400, "INVALID_OR_EXPIRED_TOKEN", "Invalid or expired reset token")
            upd = self._conn.execute(
                "UPDATE auth_action_tokens SET used_at_ms = ? WHERE token_hash = ? AND used_at_ms IS NULL AND purpose = 'PASSWORD_RESET' AND expires_ms > ?",
                (now_ms, th, now_ms),
            )
            if upd.rowcount != 1:
                raise AuthError(400, "INVALID_OR_EXPIRED_TOKEN", "Invalid or expired reset token")
            uid = str(row["user_id"])
            tid = str(row["tenant_id"])
            self._conn.execute(
                "UPDATE users SET password_hash = ?, failed_logins = 0, locked_until_ms = 0 WHERE id = ?",
                (new_hash, uid),
            )
            self._conn.execute("DELETE FROM sessions WHERE user_id = ?", (uid,))
            self._conn.execute("DELETE FROM auth_action_tokens WHERE user_id = ? AND purpose = 'PASSWORD_RESET' AND used_at_ms IS NULL", (uid,))
            self._audit_locked(tid, uid, "auth.password_reset_confirmed", uid, "sessions_revoked")
        return {"ok": True, "message": "Password updated; please sign in again."}

    def confirm_email_verification(self, token: str) -> dict[str, Any]:
        """Consume an EMAIL_VERIFY token atomically and mark user email_verified=1."""
        raw_tok = str(token or "").strip()
        if len(raw_tok) < 20 or len(raw_tok) > 256:
            raise AuthError(400, "INVALID_OR_EXPIRED_TOKEN", "Invalid or expired verification token")
        th = _token_hash(raw_tok)
        now_ms = int(time.time() * 1000)
        ts = _now_iso()
        with self._lock:
            row = self._conn.execute(
                "SELECT user_id, tenant_id, expires_ms, used_at_ms FROM auth_action_tokens WHERE token_hash = ? AND purpose = 'EMAIL_VERIFY'",
                (th,),
            ).fetchone()
            if row is None or row["used_at_ms"] is not None or int(row["expires_ms"]) <= now_ms:
                raise AuthError(400, "INVALID_OR_EXPIRED_TOKEN", "Invalid or expired verification token")
            upd = self._conn.execute(
                "UPDATE auth_action_tokens SET used_at_ms = ? WHERE token_hash = ? AND used_at_ms IS NULL AND purpose = 'EMAIL_VERIFY' AND expires_ms > ?",
                (now_ms, th, now_ms),
            )
            if upd.rowcount != 1:
                raise AuthError(400, "INVALID_OR_EXPIRED_TOKEN", "Invalid or expired verification token")
            uid = str(row["user_id"])
            tid = str(row["tenant_id"])
            self._conn.execute("UPDATE users SET email_verified = 1, email_verified_at = ? WHERE id = ?", (ts, uid))
            self._audit_locked(tid, uid, "auth.email_verified", uid, "ok")
        return {"ok": True, "email_verified": True}

    def prune_expired_records(self, *, idem_max_age_days: int = 7, job_max_age_days: int = 30) -> dict[str, int]:
        """Remove expired sessions, action tokens, stale idempotency keys, and old terminal jobs."""
        now_ms = int(time.time() * 1000)
        from datetime import timedelta
        idem_cut = (datetime.now(timezone.utc) - timedelta(days=idem_max_age_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
        job_cut = (datetime.now(timezone.utc) - timedelta(days=job_max_age_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
        with self._lock:
            s_del = self._conn.execute("DELETE FROM sessions WHERE expires_ms < ?", (now_ms,)).rowcount
            t_del = self._conn.execute("DELETE FROM auth_action_tokens WHERE expires_ms < ? OR used_at_ms IS NOT NULL", (now_ms,)).rowcount
            i_del = self._conn.execute("DELETE FROM idempotency_keys WHERE created_at < ?", (idem_cut,)).rowcount
            j_del = self._conn.execute("DELETE FROM jobs WHERE status IN ('SUCCEEDED','DEAD_LETTER','FAILED') AND updated_at < ?", (job_cut,)).rowcount
        return {"sessions_pruned": s_del, "action_tokens_pruned": t_del, "idempotency_pruned": i_del, "jobs_pruned": j_del}

    def export_tenant_data(self, tenant_id: str, actor_uid: str | None = None) -> dict[str, Any]:
        with self._lock:
            u_rows = self._conn.execute(
                "SELECT id, email_lc AS email, display_name, role, created_at FROM users WHERE tenant_id = ? ORDER BY created_at ASC",
                (tenant_id,),
            ).fetchall()
            c_rows = self._conn.execute(
                "SELECT id, display_name, pan_masked, category, status, notes, version, created_at, updated_at FROM clients WHERE tenant_id = ? ORDER BY updated_at DESC, id DESC",
                (tenant_id,),
            ).fetchall()
            r_rows = self._conn.execute(
                "SELECT id, record_json FROM saved_returns WHERE tenant_id = ? ORDER BY created_at DESC",
                (tenant_id,),
            ).fetchall()
            decrypted_returns = [self._decrypt_return_locked(tenant_id, str(r["id"]), str(r["record_json"])) for r in r_rows]
            t_rows = self._conn.execute(
                "SELECT id, client_id, title, task_type, due_date, priority, status, assigned_to, version, created_at, updated_at FROM ca_tasks WHERE tenant_id = ? ORDER BY created_at DESC",
                (tenant_id,),
            ).fetchall()
            l_rows = self._conn.execute(
                "SELECT lot_id, origin_fy, loss_type, original_amount, utilized_amount, filed_within_due_date, expiry_fy_start, rule_section, created_at "
                "FROM loss_ledger_entries WHERE tenant_id = ? ORDER BY expiry_fy_start ASC, lot_id ASC",
                (tenant_id,),
            ).fetchall()
            b_rows = self._conn.execute(
                "SELECT order_id, plan_id, billing_cycle, amount_paise, tax_paise, total_paise, currency, receipt, status, provider, pg_order_id, created_at, updated_at "
                "FROM billing_orders WHERE tenant_id = ? ORDER BY created_at DESC, order_id DESC",
                (tenant_id,),
            ).fetchall()
            self._audit_locked(tenant_id, actor_uid, "dpdp.export", actor_uid, "mode=masked")
        return {
            "export_kind": "DPDP_DATA_EXPORT_FULL_PORTABILITY_DRAFT",
            "tenant_id": tenant_id,
            "exported_at": _now_iso(),
            "users": [dict(u) for u in u_rows],
            "clients": [dict(c) for c in c_rows],
            "tasks": [dict(t) for t in t_rows],
            "returns": decrypted_returns,
            "loss_ledger": [dict(l) for l in l_rows],
            "billing_orders": [dict(b) for b in b_rows],
            "audit_chain": self.verify_audit_chain(tenant_id),
        }

    def erase_tenant_account(self, tenant_id: str, actor_uid: str) -> dict[str, Any]:
        if tenant_id == "ten_local_demo":
            raise AuthError(403, "FORBIDDEN", "Cannot erase shared local demo namespace")
        ts = _now_iso()
        with self._lock:
            # Cryptographic shred: overwrite & mark DEK destroyed, delete rows, VACUUM + WAL TRUNCATE.
            self._conn.execute(
                "UPDATE tenant_keys SET dek_b64 = 'SHREDDED', state = 'SHREDDED', shredded_at = ? WHERE tenant_id = ?",
                (ts, tenant_id),
            )
            self._conn.execute("DELETE FROM saved_returns WHERE tenant_id = ?", (tenant_id,))
            self._conn.execute("DELETE FROM ca_tasks WHERE tenant_id = ?", (tenant_id,))
            self._conn.execute("DELETE FROM loss_ledger_entries WHERE tenant_id = ?", (tenant_id,))
            self._conn.execute(
                "UPDATE billing_webhook_events SET pg_order_id = NULL WHERE pg_order_id IN (SELECT pg_order_id FROM billing_orders WHERE tenant_id = ? AND pg_order_id IS NOT NULL)",
                (tenant_id,),
            )
            self._conn.execute("DELETE FROM billing_orders WHERE tenant_id = ?", (tenant_id,))
            self._conn.execute("DELETE FROM idempotency_keys WHERE tenant_id = ?", (tenant_id,))
            self._conn.execute("DELETE FROM jobs WHERE tenant_id = ?", (tenant_id,))
            self._conn.execute("DELETE FROM clients WHERE tenant_id = ?", (tenant_id,))
            self._conn.execute("DELETE FROM sessions WHERE tenant_id = ?", (tenant_id,))
            self._conn.execute("DELETE FROM audit_events WHERE tenant_id = ?", (tenant_id,))
            self._conn.execute("DELETE FROM tenant_keys WHERE tenant_id = ?", (tenant_id,))
            self._conn.execute("DELETE FROM users WHERE tenant_id = ?", (tenant_id,))
            self._conn.execute("DELETE FROM tenants WHERE id = ?", (tenant_id,))
            if self.db_path != ":memory:":
                self._conn.execute("VACUUM")
                self._conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        return {"erased": True, "crypto_shredded": True, "tenant_id": tenant_id, "erased_at": ts}

    def metrics_counts(self) -> dict[str, int]:
        """Zero-PII aggregate counts for Prometheus /metrics."""
        with self._lock:
            t_cnt = int(self._conn.execute("SELECT COUNT(*) FROM tenants").fetchone()[0])
            c_cnt = int(self._conn.execute("SELECT COUNT(*) FROM clients").fetchone()[0])
            r_cnt = int(self._conn.execute("SELECT COUNT(*) FROM saved_returns").fetchone()[0])
            k_cnt = int(self._conn.execute("SELECT COUNT(*) FROM tenant_keys WHERE state = 'ACTIVE'").fetchone()[0])
        return {"tenants": t_cnt, "clients": c_cnt, "saved_returns": r_cnt, "active_deks": k_cnt}

    def add_loss_entry(
        self,
        tenant_id: str,
        actor_uid: str | None,
        *,
        origin_fy: str,
        loss_type: str,
        amount: Any,
        filed_within_due_date: bool = True,
    ) -> dict[str, Any]:
        """Persist a statutory loss carry-forward lot validated via LossLedger rules."""
        from autoca.backend.loss_ledger import LossLedger, _parse_fy_start
        ll = LossLedger()
        lot_id = f"loss_{secrets.token_hex(6)}"
        entry = ll.register_loss(
            lot_id=lot_id,
            origin_fy=origin_fy,
            loss_type=loss_type,
            amount=amount,
            filed_within_due_date=filed_within_due_date,
        )
        start_yr = _parse_fy_start(entry["origin_fy"])
        exp_yr = 9999 if entry["expiry_fy"] == "INDEFINITE" else _parse_fy_start(entry["expiry_fy"])
        ts = _now_iso()
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO loss_ledger_entries (tenant_id, lot_id, origin_fy, loss_type, original_amount, utilized_amount, filed_within_due_date, expiry_fy_start, rule_section, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    tenant_id, lot_id, entry["origin_fy"], entry["loss_type"],
                    entry["original_amount"], entry["utilized_amount"], 1 if entry["filed_within_due_date"] else 0,
                    exp_yr, entry["rule_section"], ts,
                ),
            )
            self._audit_locked(tenant_id, actor_uid, "LOSS_LOT_ADDED", lot_id, f"{entry['loss_type']}:{entry['origin_fy']}")
        return {**entry, "expiry_fy_start": exp_yr, "origin_fy_start": start_yr, "created_at": ts}

    def list_loss_entries(self, tenant_id: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT lot_id, origin_fy, loss_type, original_amount, utilized_amount, filed_within_due_date, expiry_fy_start, rule_section, created_at FROM loss_ledger_entries WHERE tenant_id = ? ORDER BY expiry_fy_start ASC, lot_id ASC",
                (tenant_id,),
            ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            from decimal import Decimal
            orig = Decimal(str(r[3]))
            util = Decimal(str(r[4]))
            rem = max(Decimal("0.00"), orig - util)
            out.append({
                "lot_id": r[0],
                "origin_fy": r[1],
                "loss_type": r[2],
                "original": f"{orig:.2f}",
                "utilized": f"{util:.2f}",
                "remaining": f"{rem:.2f}",
                "filed_within_due_date": bool(r[5]),
                "expiry_fy_start": int(r[6]),
                "expiry_fy": "INDEFINITE" if int(r[6]) >= 9999 else f"FY{int(r[6])}-{str(int(r[6]) + 1)[-2:]}",
                "rule_section": r[7],
                "created_at": r[8],
            })
        return out

    def delete_loss_entry(self, tenant_id: str, actor_uid: str | None, lot_id: str) -> bool:
        with self._lock, self._conn:
            cur = self._conn.execute("DELETE FROM loss_ledger_entries WHERE tenant_id = ? AND lot_id = ?", (tenant_id, lot_id))
            if cur.rowcount == 0:
                return False
            self._audit_locked(tenant_id, actor_uid, "LOSS_LOT_DELETED", lot_id, "removed")
        return True

    def create_billing_order(
        self,
        tenant_id: str,
        actor_uid: str,
        *,
        plan_id: str,
        billing_cycle: str,
        amount_paise: int,
        tax_paise: int,
        total_paise: int,
        receipt: str,
        pg_order_id: str,
        provider: str = "razorpay",
        currency: str = "INR",
    ) -> dict[str, Any]:
        """Persist a verified gateway order created from server-side plan pricing (zero card data)."""
        oid = f"ord_{secrets.token_hex(8)}"
        ts = _now_iso()
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                self._conn.execute(
                    "INSERT INTO billing_orders (tenant_id, order_id, plan_id, billing_cycle, amount_paise, tax_paise, total_paise, currency, receipt, status, provider, pg_order_id, pg_payment_id, created_at, updated_at) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (tenant_id, oid, plan_id, billing_cycle, int(amount_paise), int(tax_paise), int(total_paise), currency, receipt, "CREATED", provider, pg_order_id, None, ts, ts),
                )
                self._audit_locked(tenant_id, actor_uid, "billing.order_create", oid, f"plan={plan_id};cycle={billing_cycle};total_paise={int(total_paise)}")
                self._conn.execute("COMMIT")
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise
        return {
            "order_id": oid,
            "plan_id": plan_id,
            "billing_cycle": billing_cycle,
            "amount_paise": int(amount_paise),
            "tax_paise": int(tax_paise),
            "total_paise": int(total_paise),
            "currency": currency,
            "receipt": receipt,
            "status": "CREATED",
            "provider": provider,
            "pg_order_id": pg_order_id,
            "created_at": ts,
            "updated_at": ts,
        }

    def list_billing_orders(self, tenant_id: str, limit: int = 50) -> list[dict[str, Any]]:
        lim = max(1, min(200, int(limit)))
        with self._lock:
            rows = self._conn.execute(
                "SELECT order_id, plan_id, billing_cycle, amount_paise, tax_paise, total_paise, currency, receipt, status, provider, pg_order_id, pg_payment_id, created_at, updated_at "
                "FROM billing_orders WHERE tenant_id = ? ORDER BY created_at DESC, order_id DESC LIMIT ?",
                (tenant_id, lim),
            ).fetchall()
        return [dict(r) for r in rows]

    def mark_billing_order_paid(self, tenant_id: str, pg_order_id: str, pg_payment_id: str, actor_uid: str) -> dict[str, Any] | None:
        """Transition tenant-owned order CREATED->PAID after verified Razorpay signature (idempotent on PAID)."""
        ts = _now_iso()
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                r = self._conn.execute(
                    "SELECT order_id, plan_id, billing_cycle, amount_paise, tax_paise, total_paise, currency, receipt, status, provider, pg_order_id, pg_payment_id, created_at, updated_at "
                    "FROM billing_orders WHERE tenant_id = ? AND pg_order_id = ?",
                    (tenant_id, pg_order_id),
                ).fetchone()
                if r is None:
                    self._conn.execute("COMMIT")
                    return None
                cur = str(r["status"])
                if cur == "PAID":
                    self._conn.execute("COMMIT")
                    return dict(r)
                if cur == "REFUNDED":
                    self._conn.execute("ROLLBACK")
                    raise AuthError(409, "INVALID_ORDER_STATE", "Refunded order cannot be marked paid")
                self._conn.execute(
                    "UPDATE billing_orders SET status = 'PAID', pg_payment_id = ?, updated_at = ? WHERE tenant_id = ? AND pg_order_id = ?",
                    (pg_payment_id, ts, tenant_id, pg_order_id),
                )
                self._audit_locked(tenant_id, actor_uid, "billing.order_paid", str(r["order_id"]), f"plan={r['plan_id']};pg_order={pg_order_id}")
                out = dict(r)
                out["status"] = "PAID"
                out["pg_payment_id"] = pg_payment_id
                out["updated_at"] = ts
                self._conn.execute("COMMIT")
                return out
            except BaseException:
                if self._conn.in_transaction:
                    self._conn.execute("ROLLBACK")
                raise

    def apply_billing_webhook_event(
        self,
        *,
        event_id: str,
        event_type: str,
        pg_order_id: str | None,
        pg_payment_id: str | None = None,
        amount_paise: int | None = None,
        currency: str | None = None,
    ) -> dict[str, Any]:
        """Durable replay-protected webhook state transition with amount/currency check & monotonic state machine."""
        ts = _now_iso()
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                cur_dup = self._conn.execute(
                    "INSERT OR IGNORE INTO billing_webhook_events (event_id, event_type, pg_order_id, outcome, received_at) VALUES (?,?,?,?,?)",
                    (event_id, event_type, pg_order_id, "PROCESSING", ts),
                )
                if cur_dup.rowcount == 0:
                    self._conn.execute("COMMIT")
                    return {"ok": True, "code": "DUPLICATE_IGNORED", "event_id": event_id}

                outcome = "IGNORED_UNHANDLED_EVENT"
                order_state: str | None = None
                r = None
                if pg_order_id:
                    r = self._conn.execute(
                        "SELECT tenant_id, order_id, plan_id, status, total_paise, currency FROM billing_orders WHERE pg_order_id = ?",
                        (pg_order_id,),
                    ).fetchone()
                elif pg_payment_id:
                    r = self._conn.execute(
                        "SELECT tenant_id, order_id, plan_id, status, total_paise, currency FROM billing_orders WHERE pg_payment_id = ?",
                        (pg_payment_id,),
                    ).fetchone()
                if pg_order_id or pg_payment_id:
                    if r is None:
                        outcome = "ORDER_NOT_FOUND"
                    else:
                        tid, oid, cur_st = str(r["tenant_id"]), str(r["order_id"]), str(r["status"])
                        order_state = cur_st
                        et = event_type.strip().lower()
                        if et == "payment.captured":
                            if amount_paise is None or isinstance(amount_paise, bool) or not isinstance(amount_paise, int):
                                outcome = "AMOUNT_REQUIRED"
                            elif int(amount_paise) != int(r["total_paise"]):
                                outcome = "AMOUNT_MISMATCH"
                            elif not isinstance(currency, str) or not currency.strip():
                                outcome = "CURRENCY_REQUIRED"
                            elif currency.strip().upper() != str(r["currency"]).upper():
                                outcome = "CURRENCY_MISMATCH"
                            elif cur_st in ("CREATED", "FAILED"):
                                self._conn.execute(
                                    "UPDATE billing_orders SET status = 'PAID', pg_payment_id = COALESCE(?, pg_payment_id), updated_at = ? WHERE order_id = ?",
                                    (pg_payment_id, ts, oid),
                                )
                                self._audit_locked(tid, None, "billing.webhook_paid", oid, f"event={event_id}")
                                outcome = "APPLIED"
                                order_state = "PAID"
                            elif cur_st == "PAID":
                                outcome = "ALREADY_PAID"
                            else:
                                outcome = "INVALID_STATE_TRANSITION"
                        elif et == "payment.failed":
                            if cur_st == "CREATED":
                                self._conn.execute(
                                    "UPDATE billing_orders SET status = 'FAILED', updated_at = ? WHERE order_id = ?",
                                    (ts, oid),
                                )
                                self._audit_locked(tid, None, "billing.webhook_failed", oid, f"event={event_id}")
                                outcome = "APPLIED"
                                order_state = "FAILED"
                            else:
                                outcome = "INVALID_STATE_TRANSITION"
                        elif et == "refund.processed":
                            if cur_st == "PAID":
                                self._conn.execute(
                                    "UPDATE billing_orders SET status = 'REFUNDED', updated_at = ? WHERE order_id = ?",
                                    (ts, oid),
                                )
                                self._audit_locked(tid, None, "billing.webhook_refunded", oid, f"event={event_id}")
                                outcome = "APPLIED"
                                order_state = "REFUNDED"
                            else:
                                outcome = "INVALID_STATE_TRANSITION"
                self._conn.execute(
                    "UPDATE billing_webhook_events SET outcome = ? WHERE event_id = ?",
                    (outcome, event_id),
                )
                self._conn.execute("COMMIT")
                return {
                    "ok": True,
                    "code": outcome,
                    "event_id": event_id,
                    "event_type": event_type,
                    "state": order_state,
                }
            except BaseException:
                if self._conn.in_transaction:
                    self._conn.execute("ROLLBACK")
                raise

    def list_live_subscription_rows(self) -> list[dict[str, Any]]:
        """Honest ledger rows for compute_saas_metrics() — zero fake revenue/customers."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT plan_id, billing_cycle, status, total_paise FROM billing_orders WHERE status IN ('PAID','FAILED','REFUNDED')"
            ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            st = str(r["status"])
            row: dict[str, Any] = {
                "plan_id": str(r["plan_id"]),
                "billing_cycle": str(r["billing_cycle"]),
                "status": "ACTIVE" if st == "PAID" else ("CHURNED" if st == "REFUNDED" else "FAILED"),
            }
            if st == "FAILED":
                row["payment_failed"] = True
            if st == "REFUNDED":
                row["refunded_inr"] = f"{Decimal(int(r['total_paise'])) / Decimal('100'):.2f}"
            out.append(row)
        return out

    def totp_status(self, tenant_id: str, user_id: str) -> dict[str, Any]:
        with self._lock:
            r = self._conn.execute(
                "SELECT totp_enabled, totp_backup_hashes FROM users WHERE id = ? AND tenant_id = ?",
                (user_id, tenant_id),
            ).fetchone()
            if r is None:
                raise AuthError(404, "NOT_FOUND", "User not found")
            hashes = json.loads(str(r["totp_backup_hashes"] or "[]"))
            return {
                "ok": True,
                "enabled": int(r["totp_enabled"] or 0) == 1,
                "backup_codes_remaining": len(hashes) if isinstance(hashes, list) else 0,
            }

    def totp_setup(self, tenant_id: str, user_id: str) -> dict[str, Any]:
        """Generate a pending encrypted TOTP secret (never overwrites an already-enabled 2FA secret)."""
        now_ms = int(time.time() * 1000)
        with self._lock:
            r = self._conn.execute(
                "SELECT email_lc, totp_enabled, locked_until_ms FROM users WHERE id = ? AND tenant_id = ?",
                (user_id, tenant_id),
            ).fetchone()
            if r is None:
                raise AuthError(404, "NOT_FOUND", "User not found")
            if int(r["locked_until_ms"] or 0) > now_ms:
                raise AuthError(429, "ACCOUNT_LOCKED", "Account temporarily locked after failed attempts; retry later")
            if int(r["totp_enabled"] or 0) == 1:
                raise AuthError(409, "TOTP_ALREADY_ENABLED", "Disable existing 2FA before generating a new secret")
            secret_b32 = generate_totp_secret()
            dek = self._get_or_create_dek_locked(tenant_id)
            aad = f"{tenant_id}:totp:{user_id}".encode("utf-8")
            enc = _etm_encrypt(dek, secret_b32.encode("ascii"), aad)
            self._conn.execute(
                "UPDATE users SET totp_secret_enc = ?, totp_enabled = 0, totp_last_step = 0 WHERE id = ? AND tenant_id = ?",
                (enc, user_id, tenant_id),
            )
            self._audit_locked(tenant_id, user_id, "auth.totp_setup", user_id, "pending")
            email_val = str(r["email_lc"])
        return {
            "ok": True,
            "secret_b32": secret_b32,
            "otpauth_uri": build_otpauth_uri(secret_b32, email_val, issuer="ReduceTaxPe"),
            "enabled": False,
        }

    def totp_enable(self, tenant_id: str, user_id: str, password: str, code: str, *, keep_token_hash: bytes | None = None) -> dict[str, Any]:
        now_ms = int(time.time() * 1000)
        with self._lock:
            r = self._conn.execute(
                "SELECT password_hash, totp_secret_enc, totp_enabled, locked_until_ms FROM users WHERE id = ? AND tenant_id = ?",
                (user_id, tenant_id),
            ).fetchone()
            if r is None:
                raise AuthError(404, "NOT_FOUND", "User not found")
            if int(r["locked_until_ms"] or 0) > now_ms:
                raise AuthError(429, "ACCOUNT_LOCKED", "Account temporarily locked after failed attempts; retry later")
            if int(r["totp_enabled"] or 0) == 1:
                raise AuthError(409, "TOTP_ALREADY_ENABLED", "2FA is already enabled")
            enc = str(r["totp_secret_enc"] or "")
            if not enc:
                raise AuthError(409, "TOTP_SETUP_REQUIRED", "Run 2FA setup first")
            pw_hash = str(r["password_hash"])
        if not verify_password(password, pw_hash):
            with self._lock:
                fr = self._conn.execute("SELECT failed_logins FROM users WHERE id = ? AND tenant_id = ?", (user_id, tenant_id)).fetchone()
                fails = (int(fr["failed_logins"]) if fr else 0) + 1
                lock_until = (int(time.time() * 1000) + 15 * 60 * 1000) if fails >= 5 else 0
                self._conn.execute("UPDATE users SET failed_logins = ?, locked_until_ms = ? WHERE id = ? AND tenant_id = ?", (fails, lock_until, user_id, tenant_id))
                self._audit_locked(tenant_id, user_id, "auth.totp_enable_failed", user_id, f"reason=bad_pw;fails={fails}")
            raise AuthError(403, "INVALID_PASSWORD", "Current passphrase verification failed")
        plain_codes, hashed_codes = generate_backup_codes(8)
        with self._lock:
            fr = self._conn.execute("SELECT failed_logins, locked_until_ms FROM users WHERE id = ? AND tenant_id = ?", (user_id, tenant_id)).fetchone()
            if fr is None or int(fr["locked_until_ms"] or 0) > int(time.time() * 1000):
                raise AuthError(429, "ACCOUNT_LOCKED", "Account temporarily locked after failed attempts; retry later")
            dek = self._get_or_create_dek_locked(tenant_id)
            aad = f"{tenant_id}:totp:{user_id}".encode("utf-8")
            secret_b32 = _etm_decrypt(dek, enc, aad).decode("ascii")
            ok_t, step = verify_totp_code(secret_b32, code, last_step=0)
            if not ok_t:
                fails = int(fr["failed_logins"] or 0) + 1
                lock_until = (int(time.time() * 1000) + 15 * 60 * 1000) if fails >= 5 else 0
                self._conn.execute("UPDATE users SET failed_logins = ?, locked_until_ms = ? WHERE id = ? AND tenant_id = ?", (fails, lock_until, user_id, tenant_id))
                self._audit_locked(tenant_id, user_id, "auth.totp_enable_failed", user_id, f"reason=bad_code;fails={fails}")
                raise AuthError(401, "INVALID_TOTP_CODE", "Invalid 6-digit authenticator code")
            self._conn.execute(
                "UPDATE users SET totp_enabled = 1, totp_backup_hashes = ?, totp_last_step = ?, failed_logins = 0, locked_until_ms = 0 WHERE id = ? AND tenant_id = ?",
                (json.dumps(hashed_codes), step, user_id, tenant_id),
            )
            if keep_token_hash is not None:
                self._conn.execute(
                    "DELETE FROM sessions WHERE user_id = ? AND tenant_id = ? AND token_hash != ?",
                    (user_id, tenant_id, keep_token_hash),
                )
            else:
                self._conn.execute("DELETE FROM sessions WHERE user_id = ? AND tenant_id = ?", (user_id, tenant_id))
            self._audit_locked(tenant_id, user_id, "auth.totp_enabled", user_id, "ok")
        return {"ok": True, "enabled": True, "backup_codes": plain_codes}

    def totp_disable(self, tenant_id: str, user_id: str, password: str, code: str, *, keep_token_hash: bytes | None = None) -> dict[str, Any]:
        now_ms = int(time.time() * 1000)
        with self._lock:
            r = self._conn.execute(
                "SELECT password_hash, totp_secret_enc, totp_enabled, totp_backup_hashes, totp_last_step, locked_until_ms FROM users WHERE id = ? AND tenant_id = ?",
                (user_id, tenant_id),
            ).fetchone()
            if r is None:
                raise AuthError(404, "NOT_FOUND", "User not found")
            if int(r["locked_until_ms"] or 0) > now_ms:
                raise AuthError(429, "ACCOUNT_LOCKED", "Account temporarily locked after failed attempts; retry later")
            if int(r["totp_enabled"] or 0) != 1:
                raise AuthError(409, "TOTP_NOT_ENABLED", "2FA is not currently enabled")
            pw_hash = str(r["password_hash"])
            enc = str(r["totp_secret_enc"] or "")
            hashes = json.loads(str(r["totp_backup_hashes"] or "[]"))
            last_step = int(r["totp_last_step"] or 0)
        if not verify_password(password, pw_hash):
            with self._lock:
                fr = self._conn.execute("SELECT failed_logins FROM users WHERE id = ? AND tenant_id = ?", (user_id, tenant_id)).fetchone()
                fails = (int(fr["failed_logins"]) if fr else 0) + 1
                lock_until = (int(time.time() * 1000) + 15 * 60 * 1000) if fails >= 5 else 0
                self._conn.execute("UPDATE users SET failed_logins = ?, locked_until_ms = ? WHERE id = ? AND tenant_id = ?", (fails, lock_until, user_id, tenant_id))
                self._audit_locked(tenant_id, user_id, "auth.totp_disable_failed", user_id, f"reason=bad_pw;fails={fails}")
            raise AuthError(403, "INVALID_PASSWORD", "Current passphrase verification failed")
        with self._lock:
            fr = self._conn.execute("SELECT failed_logins, locked_until_ms FROM users WHERE id = ? AND tenant_id = ?", (user_id, tenant_id)).fetchone()
            if fr is None or int(fr["locked_until_ms"] or 0) > int(time.time() * 1000):
                raise AuthError(429, "ACCOUNT_LOCKED", "Account temporarily locked after failed attempts; retry later")
            dek = self._get_or_create_dek_locked(tenant_id)
            aad = f"{tenant_id}:totp:{user_id}".encode("utf-8")
            secret_b32 = _etm_decrypt(dek, enc, aad).decode("ascii")
            ok_t, _ = verify_totp_code(secret_b32, code, last_step=last_step)
            ok_bk, _ = consume_backup_code(code, hashes if isinstance(hashes, list) else []) if not ok_t else (False, [])
            if not ok_t and not ok_bk:
                fails = int(fr["failed_logins"] or 0) + 1
                lock_until = (int(time.time() * 1000) + 15 * 60 * 1000) if fails >= 5 else 0
                self._conn.execute("UPDATE users SET failed_logins = ?, locked_until_ms = ? WHERE id = ? AND tenant_id = ?", (fails, lock_until, user_id, tenant_id))
                self._audit_locked(tenant_id, user_id, "auth.totp_disable_failed", user_id, f"reason=bad_code;fails={fails}")
                raise AuthError(401, "INVALID_TOTP_CODE", "Invalid 2FA or backup recovery code")
            self._conn.execute(
                "UPDATE users SET totp_enabled = 0, totp_secret_enc = '', totp_backup_hashes = '[]', totp_last_step = 0, failed_logins = 0, locked_until_ms = 0 WHERE id = ? AND tenant_id = ?",
                (user_id, tenant_id),
            )
            if keep_token_hash is not None:
                self._conn.execute(
                    "DELETE FROM sessions WHERE user_id = ? AND tenant_id = ? AND token_hash != ?",
                    (user_id, tenant_id, keep_token_hash),
                )
            else:
                self._conn.execute("DELETE FROM sessions WHERE user_id = ? AND tenant_id = ?", (user_id, tenant_id))
            self._audit_locked(tenant_id, user_id, "auth.totp_disabled", user_id, "backup" if ok_bk else "totp")
        return {"ok": True, "enabled": False}

    def close(self) -> None:
        self.jobs.stop()
        with self._lock:
            self._conn.close()
