-- AutoCA v7 Production PostgreSQL 15+ Multi-Tenant Schema (DRAFT — UNTESTED_ON_TARGET_VM)
-- Exact NUMERIC(20,2) money (zero float/double), Row-Level Security (RLS),
-- immutable SHA-256 hash-chained audit logs, and KMS envelope-wrapped per-tenant DEKs.

CREATE TABLE IF NOT EXISTS tenants (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL CHECK (kind IN ('INDIVIDUAL', 'FIRM')),
    name TEXT NOT NULL,
    audit_seq BIGINT NOT NULL DEFAULT 0,
    audit_head CHAR(64) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    email_lc TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    pw_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('OWNER', 'FIRM_OWNER', 'STAFF')),
    failed_logins INTEGER NOT NULL DEFAULT 0,
    locked_until_ms BIGINT NOT NULL DEFAULT 0,
    totp_secret_enc TEXT NOT NULL DEFAULT '',
    totp_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    totp_backup_hashes JSONB NOT NULL DEFAULT '[]'::jsonb,
    totp_last_step BIGINT NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS tenant_keys (
    tenant_id TEXT PRIMARY KEY REFERENCES tenants(id) ON DELETE CASCADE,
    kms_key_arn TEXT NOT NULL,
    kek_version INTEGER NOT NULL DEFAULT 1,
    wrapped_dek_b64 TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('ACTIVE', 'SHREDDED')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    shredded_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS clients (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    display_name TEXT NOT NULL,
    pan_masked TEXT,
    category TEXT NOT NULL CHECK (category IN ('SALARIED', 'INVESTOR', 'FREELANCER', 'BUSINESS', 'HNI')),
    status TEXT NOT NULL CHECK (status IN ('INTAKE', 'DOCS_PENDING', 'DRAFT_COMPUTED', 'NEEDS_CA_REVIEW', 'DRAFT_READY_FOR_REVIEW')),
    notes TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS saved_returns (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    client_id TEXT REFERENCES clients(id) ON DELETE SET NULL,
    label TEXT NOT NULL,
    period TEXT NOT NULL,
    itr_form TEXT NOT NULL,
    ca_tier TEXT NOT NULL,
    cheaper_regime TEXT NOT NULL,
    savings_identified NUMERIC(20, 2) NOT NULL DEFAULT 0.00,
    envelope_ciphertext TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ca_signoff_records (
    id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    period TEXT NOT NULL,
    ca_membership_no CHAR(6) NOT NULL,
    udin CHAR(18) NOT NULL,
    verdict TEXT NOT NULL CHECK (verdict IN ('PASS', 'FAIL', 'NEEDS_STATUTORY_NOTE')),
    reviewed_output_sha256 CHAR(64) NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    signed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS audit_events (
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
    seq BIGINT NOT NULL,
    ts TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    actor_user_id TEXT,
    action TEXT NOT NULL,
    resource_id TEXT,
    detail TEXT NOT NULL,
    prev_hash CHAR(64) NOT NULL,
    hash CHAR(64) NOT NULL,
    PRIMARY KEY (tenant_id, seq)
);

CREATE TABLE IF NOT EXISTS billing_orders (
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    order_id TEXT PRIMARY KEY,
    plan_id TEXT NOT NULL,
    billing_cycle TEXT NOT NULL CHECK (billing_cycle IN ('ANNUAL', 'MONTHLY')),
    amount_paise BIGINT NOT NULL CHECK (amount_paise >= 0),
    tax_paise BIGINT NOT NULL CHECK (tax_paise >= 0),
    total_paise BIGINT NOT NULL CHECK (total_paise > 0),
    currency CHAR(3) NOT NULL DEFAULT 'INR',
    receipt TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('CREATED', 'PAID', 'FAILED', 'REFUNDED')),
    provider TEXT NOT NULL DEFAULT 'razorpay',
    pg_order_id TEXT UNIQUE,
    pg_payment_id TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS billing_webhook_events (
    event_id TEXT PRIMARY KEY,
    event_type TEXT NOT NULL,
    pg_order_id TEXT,
    outcome TEXT NOT NULL,
    received_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Strict Row-Level Security (connection must run: SELECT set_config('app.tenant_id', $1, true);)
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE users FORCE ROW LEVEL SECURITY;
ALTER TABLE tenant_keys ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant_keys FORCE ROW LEVEL SECURITY;
ALTER TABLE clients ENABLE ROW LEVEL SECURITY;
ALTER TABLE clients FORCE ROW LEVEL SECURITY;
ALTER TABLE saved_returns ENABLE ROW LEVEL SECURITY;
ALTER TABLE saved_returns FORCE ROW LEVEL SECURITY;
ALTER TABLE audit_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_events FORCE ROW LEVEL SECURITY;
ALTER TABLE billing_orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE billing_orders FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS users_tenant_iso ON users;
CREATE POLICY users_tenant_iso ON users USING (tenant_id = current_setting('app.tenant_id', true));

DROP POLICY IF EXISTS keys_tenant_iso ON tenant_keys;
CREATE POLICY keys_tenant_iso ON tenant_keys USING (tenant_id = current_setting('app.tenant_id', true));

DROP POLICY IF EXISTS clients_tenant_iso ON clients;
CREATE POLICY clients_tenant_iso ON clients USING (tenant_id = current_setting('app.tenant_id', true));

DROP POLICY IF EXISTS returns_tenant_iso ON saved_returns;
CREATE POLICY returns_tenant_iso ON saved_returns USING (tenant_id = current_setting('app.tenant_id', true));

DROP POLICY IF EXISTS audit_tenant_iso ON audit_events;
CREATE POLICY audit_tenant_iso ON audit_events USING (tenant_id = current_setting('app.tenant_id', true));

DROP POLICY IF EXISTS billing_orders_tenant_iso ON billing_orders;
CREATE POLICY billing_orders_tenant_iso ON billing_orders
    USING (tenant_id = current_setting('app.tenant_id', true))
    WITH CHECK (tenant_id = current_setting('app.tenant_id', true));

-- Append-only immutability guard for audit_events (blocks UPDATE / DELETE)
CREATE OR REPLACE FUNCTION prevent_audit_mutation() RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'audit_events is strictly append-only';
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_audit_no_update ON audit_events;
CREATE TRIGGER trg_audit_no_update BEFORE UPDATE ON audit_events
    FOR EACH ROW EXECUTE FUNCTION prevent_audit_mutation();

DROP TRIGGER IF EXISTS trg_audit_no_delete ON audit_events;
CREATE TRIGGER trg_audit_no_delete BEFORE DELETE ON audit_events
    FOR EACH ROW EXECUTE FUNCTION prevent_audit_mutation();

-- High-scale tenant-scoped lookup indexes (prevents sequential scans under CA firm growth)
CREATE INDEX IF NOT EXISTS idx_pg_clients_tenant_status ON clients(tenant_id, status, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_pg_returns_tenant_created ON saved_returns(tenant_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_pg_returns_tenant_client ON saved_returns(tenant_id, client_id);
CREATE INDEX IF NOT EXISTS idx_pg_billing_orders_tenant_created ON billing_orders(tenant_id, created_at DESC, order_id DESC);
CREATE INDEX IF NOT EXISTS idx_pg_billing_orders_pg_order ON billing_orders(pg_order_id);
CREATE INDEX IF NOT EXISTS idx_pg_billing_orders_pg_payment ON billing_orders(pg_payment_id);
