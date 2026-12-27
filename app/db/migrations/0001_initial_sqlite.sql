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
