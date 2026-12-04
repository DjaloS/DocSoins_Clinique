-- Migration 2026-10-08 : journal d'audit des actions administratives (append-only).
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS admin_users (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     UUID NOT NULL UNIQUE,
    first_name  VARCHAR(60) NOT NULL,
    last_name   VARCHAR(60) NOT NULL,
    email       VARCHAR(255) NOT NULL UNIQUE,
    role        VARCHAR(20) NOT NULL CHECK (role IN ('SUPER_ADMIN', 'ADMIN_STAFF')),
    is_active   BOOLEAN NOT NULL DEFAULT TRUE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    revoked_at  TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS admin_audit_logs (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_id    UUID NOT NULL REFERENCES admin_users(id) ON DELETE RESTRICT,
    action_type VARCHAR(32) NOT NULL
                CHECK (action_type IN ('ADD_TEAM', 'REVOKE_TEAM', 'APPROVE_DOCTOR', 'CHANGE_PASSWORD')),
    target_id   UUID,
    details     TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_audit_created_at ON admin_audit_logs (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_actor ON admin_audit_logs (actor_id);

-- Journal indélébile : toute modification ou suppression est refusée.
CREATE OR REPLACE FUNCTION admin_audit_logs_immutable() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'admin_audit_logs est en lecture seule (append-only)';
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_admin_audit_logs_immutable ON admin_audit_logs;
CREATE TRIGGER trg_admin_audit_logs_immutable
    BEFORE UPDATE OR DELETE ON admin_audit_logs
    FOR EACH ROW EXECUTE FUNCTION admin_audit_logs_immutable();
