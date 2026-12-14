-- TaxDesk platform schema, slice S1.  MySQL 8.0 / 8.4, InnoDB, utf8mb4.
-- STATUS: DRAFT_UNAPPROVED, UNTESTED_ON_MYSQL. No MySQL server existed in the authoring sandbox: only the static lint in
-- app/tests/test_s1_ddl.py has run. On the VM run:  mysql < schema_mysql8.sql  then  mysql < verify_schema.sql  (expect 0 rows from checks 1-4).
--
-- Rules this file keeps (each is checked by the lint):
--  * the single PLATFORM tenant is the founder's operator workspace (role PLATFORM_OPS); it never owns returns, clients or documents.
--  * ids are BINARY(16), time-ordered (see Ids.java); the API shows them as prefix_ + 26 Crockford base32 characters.
--  * every tenant-owned table starts with tenant_id and is keyed (tenant_id, ...); clients, tax_returns, documents ... use (tenant_id, id).
--  * every foreign key between tenant-owned tables is COMPOSITE and starts with tenant_id: a child row can never point at another tenant's parent.
--  * no FOREIGN KEY on created_by / updated_by / actor ids: they stay as pseudonymous ids after a user is erased.
--  * timestamps are DATETIME(3) in UTC (no TIMESTAMP: no 2038 limit, no session time-zone surprises).
--  * there are no money columns: amounts live inside encrypted blobs. If one is ever added it must be DECIMAL(15,2), never FLOAT/DOUBLE.
--  * status columns carry CHECK constraints; return and run statuses never include approved / filed / verified values (hard rule 1).
--  * *_enc columns hold AES-GCM ciphertext under the tenant's data key (tenant_keys); erasure = delete rows + destroy the wrapped key.
-- Grants applied by ops (not in this file): the app user gets SELECT, INSERT, UPDATE, DELETE everywhere EXCEPT audit_events (SELECT, INSERT only);
-- erasure runs as a separate purge user.

CREATE TABLE schema_migrations (
  version INT UNSIGNED NOT NULL,
  applied_at DATETIME(3) NOT NULL,
  checksum_sha256 BINARY(32) NOT NULL,
  PRIMARY KEY (version)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE tenants (
  id BINARY(16) NOT NULL,
  kind VARCHAR(12) NOT NULL,
  display_name VARCHAR(200) NULL,
  status VARCHAR(20) NOT NULL,
  audit_seq BIGINT UNSIGNED NOT NULL DEFAULT 0,
  audit_head BINARY(32) NOT NULL,
  version INT UNSIGNED NOT NULL DEFAULT 1,
  created_at DATETIME(3) NOT NULL,
  updated_at DATETIME(3) NOT NULL,
  PRIMARY KEY (id),
  KEY ix_tenants_status (status, id),
  CONSTRAINT ck_tenants_kind CHECK (kind IN ('INDIVIDUAL','FIRM','PLATFORM')),
  CONSTRAINT ck_tenants_status CHECK (status IN ('ACTIVE','SUSPENDED','PENDING_ERASURE','ERASED'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE users (
  id BINARY(16) NOT NULL,
  email_lc VARCHAR(254) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL,
  display_name VARCHAR(120) NULL,
  password_hash VARCHAR(255) NOT NULL,
  totp_secret_enc VARBINARY(256) NULL,
  totp_enabled TINYINT(1) NOT NULL DEFAULT 0,
  status VARCHAR(12) NOT NULL,
  failed_logins SMALLINT UNSIGNED NOT NULL DEFAULT 0,
  locked_until DATETIME(3) NULL,
  last_login_at DATETIME(3) NULL,
  created_at DATETIME(3) NOT NULL,
  updated_at DATETIME(3) NOT NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_users_email (email_lc),
  CONSTRAINT ck_users_status CHECK (status IN ('ACTIVE','LOCKED','DISABLED','ERASED'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE memberships (
  tenant_id BINARY(16) NOT NULL,
  user_id BINARY(16) NOT NULL,
  role VARCHAR(12) NOT NULL,
  status VARCHAR(12) NOT NULL,
  version INT UNSIGNED NOT NULL DEFAULT 1,
  created_at DATETIME(3) NOT NULL,
  updated_at DATETIME(3) NOT NULL,
  PRIMARY KEY (tenant_id, user_id),
  KEY ix_memberships_user (user_id, tenant_id),
  CONSTRAINT fk_memberships_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
  CONSTRAINT fk_memberships_user FOREIGN KEY (user_id) REFERENCES users (id),
  CONSTRAINT ck_memberships_role CHECK (role IN ('INDIVIDUAL','FIRM_OWNER','FIRM_ADMIN','STAFF','PLATFORM_OPS')),
  CONSTRAINT ck_memberships_status CHECK (status IN ('ACTIVE','INVITED','DEACTIVATED'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE sessions (
  token_hash BINARY(32) NOT NULL,
  user_id BINARY(16) NOT NULL,
  tenant_id BINARY(16) NOT NULL,
  role VARCHAR(12) NOT NULL,
  created_at DATETIME(3) NOT NULL,
  last_seen_at DATETIME(3) NOT NULL,
  idle_expires_at DATETIME(3) NOT NULL,
  absolute_expires_at DATETIME(3) NOT NULL,
  revoked_at DATETIME(3) NULL,
  ip_hmac BINARY(16) NULL,
  PRIMARY KEY (token_hash),
  KEY ix_sessions_user (user_id, absolute_expires_at),
  KEY ix_sessions_expiry (absolute_expires_at),
  CONSTRAINT fk_sessions_membership FOREIGN KEY (tenant_id, user_id) REFERENCES memberships (tenant_id, user_id),
  CONSTRAINT ck_sessions_role CHECK (role IN ('INDIVIDUAL','FIRM_OWNER','FIRM_ADMIN','STAFF','PLATFORM_OPS'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE tenant_keys (
  tenant_id BINARY(16) NOT NULL,
  key_version INT UNSIGNED NOT NULL,
  wrapped_dek VARBINARY(128) NOT NULL,
  created_at DATETIME(3) NOT NULL,
  destroyed_at DATETIME(3) NULL,
  PRIMARY KEY (tenant_id, key_version),
  CONSTRAINT fk_tenant_keys_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE consent_events (
  tenant_id BINARY(16) NOT NULL,
  id BINARY(16) NOT NULL,
  user_id BINARY(16) NOT NULL,
  purpose VARCHAR(40) NOT NULL,
  notice_version VARCHAR(20) NOT NULL,
  action VARCHAR(10) NOT NULL,
  created_at DATETIME(3) NOT NULL,
  PRIMARY KEY (tenant_id, id),
  KEY ix_consent_user_purpose (tenant_id, user_id, purpose, id),
  CONSTRAINT fk_consent_membership FOREIGN KEY (tenant_id, user_id) REFERENCES memberships (tenant_id, user_id),
  CONSTRAINT ck_consent_purpose CHECK (purpose IN ('ACCOUNT_AND_TAX_PREPARATION','PRODUCT_ANALYTICS','MARKETING_COMMUNICATION')),
  CONSTRAINT ck_consent_action CHECK (action IN ('GRANT','WITHDRAW'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE clients (
  tenant_id BINARY(16) NOT NULL,
  id BINARY(16) NOT NULL,
  display_name VARCHAR(200) NOT NULL,
  external_ref VARCHAR(64) NULL,
  pan_enc VARBINARY(128) NULL,
  pan_bidx BINARY(16) NULL,
  status VARCHAR(20) NOT NULL,
  assignments_version INT UNSIGNED NOT NULL DEFAULT 1,
  version INT UNSIGNED NOT NULL DEFAULT 1,
  created_by BINARY(16) NOT NULL,
  created_at DATETIME(3) NOT NULL,
  updated_at DATETIME(3) NOT NULL,
  PRIMARY KEY (tenant_id, id),
  UNIQUE KEY uq_clients_external_ref (tenant_id, external_ref),
  UNIQUE KEY uq_clients_pan (tenant_id, pan_bidx),
  KEY ix_clients_name (tenant_id, display_name),
  KEY ix_clients_status (tenant_id, status, id),
  CONSTRAINT fk_clients_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
  CONSTRAINT ck_clients_status CHECK (status IN ('ACTIVE','ARCHIVED','PENDING_ERASURE'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE client_assignments (
  tenant_id BINARY(16) NOT NULL,
  client_id BINARY(16) NOT NULL,
  user_id BINARY(16) NOT NULL,
  assigned_by BINARY(16) NOT NULL,
  assigned_at DATETIME(3) NOT NULL,
  PRIMARY KEY (tenant_id, client_id, user_id),
  KEY ix_assign_user (tenant_id, user_id, client_id),
  CONSTRAINT fk_assign_client FOREIGN KEY (tenant_id, client_id) REFERENCES clients (tenant_id, id) ON DELETE CASCADE,
  CONSTRAINT fk_assign_membership FOREIGN KEY (tenant_id, user_id) REFERENCES memberships (tenant_id, user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE tax_returns (
  tenant_id BINARY(16) NOT NULL,
  id BINARY(16) NOT NULL,
  client_id BINARY(16) NULL,
  period_code VARCHAR(12) NOT NULL,
  regime_pref VARCHAR(8) NULL,
  status VARCHAR(24) NOT NULL,
  label VARCHAR(120) NULL,
  version INT UNSIGNED NOT NULL DEFAULT 1,
  created_by BINARY(16) NOT NULL,
  created_at DATETIME(3) NOT NULL,
  updated_at DATETIME(3) NOT NULL,
  closed_at DATETIME(3) NULL,
  deleted_at DATETIME(3) NULL,
  PRIMARY KEY (tenant_id, id),
  KEY ix_returns_client (tenant_id, client_id, id),
  KEY ix_returns_status (tenant_id, status, id),
  KEY ix_returns_period (tenant_id, period_code, id),
  CONSTRAINT fk_returns_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
  CONSTRAINT fk_returns_client FOREIGN KEY (tenant_id, client_id) REFERENCES clients (tenant_id, id),
  CONSTRAINT ck_returns_status CHECK (status IN ('DRAFT_UNAPPROVED','CALCULATED_UNAPPROVED','SCOPE_BLOCKED')),
  CONSTRAINT ck_returns_regime CHECK (regime_pref IS NULL OR regime_pref IN ('NEW','OLD','COMPARE')),
  CONSTRAINT ck_returns_period CHECK (period_code REGEXP '^(AY|TY)[0-9]{4}-[0-9]{2}$')
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE income_inputs (
  tenant_id BINARY(16) NOT NULL,
  return_id BINARY(16) NOT NULL,
  schema_version VARCHAR(16) NOT NULL,
  doc_enc MEDIUMBLOB NOT NULL,
  doc_sha256 BINARY(32) NOT NULL,
  version INT UNSIGNED NOT NULL DEFAULT 1,
  updated_by BINARY(16) NOT NULL,
  updated_at DATETIME(3) NOT NULL,
  PRIMARY KEY (tenant_id, return_id),
  CONSTRAINT fk_inputs_return FOREIGN KEY (tenant_id, return_id) REFERENCES tax_returns (tenant_id, id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE compute_runs (
  tenant_id BINARY(16) NOT NULL,
  id BINARY(16) NOT NULL,
  return_id BINARY(16) NOT NULL,
  input_sha256 BINARY(32) NOT NULL,
  pack_manifest JSON NOT NULL,
  status VARCHAR(24) NOT NULL,
  input_enc MEDIUMBLOB NOT NULL,
  envelope_enc MEDIUMBLOB NOT NULL,
  duration_ms INT UNSIGNED NOT NULL,
  created_by BINARY(16) NOT NULL,
  created_at DATETIME(3) NOT NULL,
  PRIMARY KEY (tenant_id, id),
  KEY ix_runs_return (tenant_id, return_id, id),
  CONSTRAINT fk_runs_return FOREIGN KEY (tenant_id, return_id) REFERENCES tax_returns (tenant_id, id),
  CONSTRAINT ck_runs_status CHECK (status IN ('CALCULATED_UNAPPROVED','SCOPE_BLOCKED'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE documents (
  tenant_id BINARY(16) NOT NULL,
  id BINARY(16) NOT NULL,
  return_id BINARY(16) NOT NULL,
  client_id BINARY(16) NULL,
  doc_type VARCHAR(40) NOT NULL,
  file_name_enc VARBINARY(512) NULL,
  content_type VARCHAR(100) NULL,
  size_bytes BIGINT UNSIGNED NULL,
  sha256 BINARY(32) NULL,
  storage_ref VARCHAR(255) NULL,
  status VARCHAR(20) NOT NULL,
  version INT UNSIGNED NOT NULL DEFAULT 1,
  created_by BINARY(16) NOT NULL,
  created_at DATETIME(3) NOT NULL,
  updated_at DATETIME(3) NOT NULL,
  deleted_at DATETIME(3) NULL,
  PRIMARY KEY (tenant_id, id),
  KEY ix_docs_return (tenant_id, return_id, id),
  KEY ix_docs_client (tenant_id, client_id, id),
  KEY ix_docs_sha (tenant_id, sha256),
  CONSTRAINT fk_docs_return FOREIGN KEY (tenant_id, return_id) REFERENCES tax_returns (tenant_id, id),
  CONSTRAINT fk_docs_client FOREIGN KEY (tenant_id, client_id) REFERENCES clients (tenant_id, id),
  CONSTRAINT ck_docs_status CHECK (status IN ('REQUESTED','RECEIVED','REJECTED','NOT_APPLICABLE'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE idempotency_keys (
  tenant_id BINARY(16) NOT NULL,
  user_id BINARY(16) NOT NULL,
  route VARCHAR(60) NOT NULL,
  idem_key VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  fingerprint BINARY(32) NOT NULL,
  state VARCHAR(12) NOT NULL,
  response_status SMALLINT UNSIGNED NULL,
  response_body BLOB NULL,
  created_at DATETIME(3) NOT NULL,
  expires_at DATETIME(3) NOT NULL,
  in_progress_until DATETIME(3) NOT NULL,
  PRIMARY KEY (tenant_id, user_id, route, idem_key),
  KEY ix_idem_expiry (expires_at),
  CONSTRAINT fk_idem_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
  CONSTRAINT ck_idem_state CHECK (state IN ('IN_PROGRESS','DONE'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE audit_events (
  tenant_id BINARY(16) NOT NULL,
  seq BIGINT UNSIGNED NOT NULL,
  id BINARY(16) NOT NULL,
  ts DATETIME(3) NOT NULL,
  actor_user_id BINARY(16) NULL,
  actor_role VARCHAR(20) NOT NULL,
  action VARCHAR(60) NOT NULL,
  resource_type VARCHAR(40) NOT NULL,
  resource_id VARCHAR(40) NULL,
  outcome VARCHAR(8) NOT NULL,
  request_id VARCHAR(64) NOT NULL,
  ip_hmac BINARY(16) NULL,
  detail JSON NULL,
  prev_hash BINARY(32) NOT NULL,
  row_hash BINARY(32) NOT NULL,
  PRIMARY KEY (tenant_id, seq),
  UNIQUE KEY uq_audit_id (tenant_id, id),
  KEY ix_audit_resource (tenant_id, resource_type, resource_id, seq),
  KEY ix_audit_actor (tenant_id, actor_user_id, seq),
  CONSTRAINT fk_audit_tenant FOREIGN KEY (tenant_id) REFERENCES tenants (id),
  CONSTRAINT ck_audit_outcome CHECK (outcome IN ('ALLOW','DENY','ERROR'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE data_requests (
  tenant_id BINARY(16) NOT NULL,
  id BINARY(16) NOT NULL,
  user_id BINARY(16) NOT NULL,
  kind VARCHAR(8) NOT NULL,
  state VARCHAR(12) NOT NULL,
  requested_at DATETIME(3) NOT NULL,
  run_after DATETIME(3) NULL,
  done_at DATETIME(3) NULL,
  result_ref VARCHAR(255) NULL,
  PRIMARY KEY (tenant_id, id),
  KEY ix_drq_due (state, run_after),
  KEY ix_drq_user (tenant_id, user_id, id),
  CONSTRAINT fk_drq_membership FOREIGN KEY (tenant_id, user_id) REFERENCES memberships (tenant_id, user_id),
  CONSTRAINT ck_drq_kind CHECK (kind IN ('EXPORT','ERASURE')),
  CONSTRAINT ck_drq_state CHECK (state IN ('REQUESTED','COOLING_OFF','RUNNING','DONE','CANCELLED','FAILED'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
