-- ============================================================================
-- STAGE 2 MIGRATION SCRIPT FOR FINOPS PLATFORM MULTI-TENANCY & AUTH
-- ============================================================================
-- Invariants:
-- 1. Preserves all 13 baseline tables, all historical operational records, and all ML models.
-- 2. Synchronizes policies_id_seq to prevent sequence collision.
-- 3. Creates app_auth schema, signing_secrets vault table, and consumed_nonces table.
-- 4. Creates workspaces table and evolves authorized_users (1:1 personal workspace per UID).
-- 5. Backfills operational tenant records to ws_primary_finops.
-- 6. Preserves workspace_id = NULL for the 3,592 unclassified engine heartbeat logs in system_events.
-- 7. Creates least-privilege roles cloud_app_user and cloud_worker_user.
-- 8. Enforces database-level tenant isolation via Row-Level Security (RLS).
-- ============================================================================

-- 0. Required Extensions
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 1. Sequence Safety: Synchronize policies_id_seq
SELECT setval('public.policies_id_seq', (SELECT COALESCE(MAX(id), 1) FROM public.policies), true);

-- 2. Auth Schema & Secrets Vault
CREATE SCHEMA IF NOT EXISTS app_auth;

CREATE TABLE IF NOT EXISTS app_auth.signing_secrets (
    id SERIAL PRIMARY KEY,
    key_id VARCHAR(64) NOT NULL UNIQUE,
    secret_bytes BYTEA NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_single_active_signing_secret 
ON app_auth.signing_secrets (is_active) 
WHERE is_active = TRUE;

-- 3. Nonce Tracking Table
CREATE TABLE IF NOT EXISTS app_auth.consumed_nonces (
    nonce VARCHAR(64) PRIMARY KEY,
    identity_id VARCHAR(128) NOT NULL,
    consumed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_consumed_nonces_expires 
ON app_auth.consumed_nonces (expires_at);

-- 4. Workspaces Table
CREATE TABLE IF NOT EXISTS public.workspaces (
    id VARCHAR(64) PRIMARY KEY,
    owner_uid VARCHAR(128) NOT NULL UNIQUE,
    workspace_name VARCHAR(255) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_workspaces_owner_uid ON public.workspaces (owner_uid);

-- 5. User Schema Evolution (authorized_users)
ALTER TABLE public.authorized_users
    ADD COLUMN IF NOT EXISTS uid VARCHAR(128),
    ADD COLUMN IF NOT EXISTS is_aws_authorized BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS active_workspace_id VARCHAR(64),
    ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW();

ALTER TABLE public.authorized_users ALTER COLUMN role SET DEFAULT 'Viewer';

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'uq_authorized_users_uid') THEN
        ALTER TABLE public.authorized_users ADD CONSTRAINT uq_authorized_users_uid UNIQUE (uid);
    END IF;
END $$;

CREATE UNIQUE INDEX IF NOT EXISTS uq_single_aws_authorized_user 
ON public.authorized_users (is_aws_authorized) 
WHERE is_aws_authorized = TRUE;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_authorized_users_active_workspace') THEN
        ALTER TABLE public.authorized_users
            ADD CONSTRAINT fk_authorized_users_active_workspace 
            FOREIGN KEY (active_workspace_id) REFERENCES public.workspaces(id)
            ON DELETE SET NULL;
    END IF;
END $$;

-- 6. Operational Tables Schema Evolution: Add workspace_id column & Indexes
DO $$
DECLARE
    tbl text;
    tables text[] := ARRAY[
        'cloud_resources', 'telemetry_metrics', 'processed_metrics',
        'policies', 'policy_evaluations', 'optimization_candidates',
        'optimization_decisions', 'recommendation_feedback',
        'automation_audit_logs', 'explanation_snapshots', 'system_events'
    ];
BEGIN
    FOREACH tbl IN ARRAY tables LOOP
        EXECUTE format('ALTER TABLE public.%I ADD COLUMN IF NOT EXISTS workspace_id VARCHAR(64);', tbl);
        EXECUTE format('CREATE INDEX IF NOT EXISTS %I ON public.%I (workspace_id);', 'idx_' || tbl || '_workspace_id', tbl);
    END LOOP;
END $$;

-- 7. Seed Primary Workspace and Historical Data Backfill
INSERT INTO public.workspaces (id, owner_uid, workspace_name)
VALUES ('ws_primary_finops', 'placeholder_admin_pending_enrollment', 'Primary FinOps Workspace')
ON CONFLICT (id) DO NOTHING;

-- Verification Gate: Validate ws_primary_finops exists and owner_uid is compatible
DO $$
DECLARE
    v_ws_owner VARCHAR(128);
BEGIN
    SELECT owner_uid INTO v_ws_owner 
      FROM public.workspaces 
     WHERE id = 'ws_primary_finops';

    IF v_ws_owner IS NULL THEN
        RAISE EXCEPTION 'Migration Integrity Error: ws_primary_finops was not created' USING ERRCODE = 'P0002';
    END IF;

    -- If workspace already exists, it MUST either be pending enrollment or owned by the designated admin
    IF v_ws_owner != 'placeholder_admin_pending_enrollment' THEN
        IF NOT EXISTS (
            SELECT 1 FROM public.authorized_users 
            WHERE email = 'arsheencontractor26@gmail.com' 
              AND uid = v_ws_owner 
              AND is_aws_authorized = TRUE
        ) THEN
            RAISE EXCEPTION 'Migration Aborted: Existing workspace ws_primary_finops has incompatible owner "%" (expected designated admin)', 
                v_ws_owner USING ERRCODE = '23505';
        END IF;
    END IF;
END $$;

UPDATE public.cloud_resources SET workspace_id = 'ws_primary_finops' WHERE workspace_id IS NULL;
UPDATE public.telemetry_metrics SET workspace_id = 'ws_primary_finops' WHERE workspace_id IS NULL;
UPDATE public.processed_metrics SET workspace_id = 'ws_primary_finops' WHERE workspace_id IS NULL;
UPDATE public.policies SET workspace_id = 'ws_primary_finops' WHERE workspace_id IS NULL;
UPDATE public.policy_evaluations SET workspace_id = 'ws_primary_finops' WHERE workspace_id IS NULL;
UPDATE public.optimization_candidates SET workspace_id = 'ws_primary_finops' WHERE workspace_id IS NULL;
UPDATE public.optimization_decisions SET workspace_id = 'ws_primary_finops' WHERE workspace_id IS NULL;
UPDATE public.recommendation_feedback SET workspace_id = 'ws_primary_finops' WHERE workspace_id IS NULL;
UPDATE public.automation_audit_logs SET workspace_id = 'ws_primary_finops' WHERE workspace_id IS NULL;
UPDATE public.explanation_snapshots SET workspace_id = 'ws_primary_finops' WHERE workspace_id IS NULL;

-- 7 demonstration resource system events
UPDATE public.system_events SET workspace_id = 'ws_primary_finops'
WHERE id IN (5032, 5034, 5035, 5037, 5038, 7757, 7971);

-- Foreign Key Constraints referencing workspaces(id)
DO $$
DECLARE
    tbl text;
    tables text[] := ARRAY[
        'cloud_resources', 'telemetry_metrics', 'processed_metrics',
        'policies', 'policy_evaluations', 'optimization_candidates',
        'optimization_decisions', 'recommendation_feedback',
        'automation_audit_logs', 'explanation_snapshots', 'system_events'
    ];
BEGIN
    FOREACH tbl IN ARRAY tables LOOP
        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_' || tbl || '_workspace') THEN
            EXECUTE format('ALTER TABLE public.%I ADD CONSTRAINT %I FOREIGN KEY (workspace_id) REFERENCES public.workspaces(id) ON DELETE RESTRICT ON UPDATE CASCADE;', tbl, 'fk_' || tbl || '_workspace');
        END IF;
    END LOOP;
END $$;

-- NOT NULL Constraints on tenant operational tables (excluding system_events)
DO $$
DECLARE
    tbl text;
    tables text[] := ARRAY[
        'cloud_resources', 'telemetry_metrics', 'processed_metrics',
        'policies', 'policy_evaluations', 'optimization_candidates',
        'optimization_decisions', 'recommendation_feedback',
        'automation_audit_logs', 'explanation_snapshots'
    ];
BEGIN
    FOREACH tbl IN ARRAY tables LOOP
        EXECUTE format('ALTER TABLE public.%I ALTER COLUMN workspace_id SET NOT NULL;', tbl);
    END LOOP;
END $$;

-- 8. Runtime Roles
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'cloud_app_user') THEN
        CREATE ROLE cloud_app_user WITH LOGIN PASSWORD 'cloud_app_secure_pw_123';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'cloud_worker_user') THEN
        CREATE ROLE cloud_worker_user WITH LOGIN PASSWORD 'cloud_worker_secure_pw_123';
    END IF;
END $$;

GRANT USAGE ON SCHEMA public TO cloud_app_user, cloud_worker_user;
GRANT USAGE ON SCHEMA app_auth TO cloud_app_user, cloud_worker_user;

-- 9. Security Definer Functions
CREATE OR REPLACE FUNCTION app_auth.assert_session_context(
    p_uid VARCHAR(128),
    p_exp TIMESTAMPTZ,
    p_nonce VARCHAR(64),
    p_sig VARCHAR(64)
) RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = app_auth, public, pg_temp
AS $$
DECLARE
    v_secret BYTEA;
    v_message TEXT;
    v_expected_hmac VARCHAR(64);
BEGIN
    IF SESSION_USER != 'cloud_app_user' THEN
        RETURN FALSE;
    END IF;

    IF p_exp <= clock_timestamp() THEN
        RETURN FALSE;
    END IF;

    SELECT secret_bytes INTO v_secret 
      FROM app_auth.signing_secrets 
     WHERE is_active = TRUE 
     LIMIT 1;

    IF v_secret IS NULL OR octet_length(v_secret) != 32 THEN
        RETURN FALSE;
    END IF;

    v_message := 'SESSION_CONTEXT:' || p_uid || ':' || to_char(p_exp AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"') || ':' || p_nonce;
    v_expected_hmac := encode(hmac(v_message::bytea, v_secret, 'sha256'), 'hex');

    IF digest(v_expected_hmac, 'sha256') IS DISTINCT FROM digest(p_sig, 'sha256') THEN
        RETURN FALSE;
    END IF;

    PERFORM 1 FROM app_auth.consumed_nonces 
      WHERE nonce = p_nonce 
        AND identity_id = p_uid 
        AND expires_at >= p_exp 
        AND expires_at > clock_timestamp();
    IF NOT FOUND THEN
        RETURN FALSE;
    END IF;

    PERFORM set_config('app.worker_id', '', true);
    PERFORM set_config('app.worker_exp', '', true);
    PERFORM set_config('app.worker_nonce', '', true);
    PERFORM set_config('app.worker_sig', '', true);

    PERFORM set_config('app.session_uid', p_uid, true);
    PERFORM set_config('app.session_exp', to_char(p_exp AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"'), true);
    PERFORM set_config('app.session_nonce', p_nonce, true);
    PERFORM set_config('app.session_sig', p_sig, true);

    RETURN TRUE;
END;
$$;

CREATE OR REPLACE FUNCTION app_auth.assert_worker_context(
    p_worker_id VARCHAR(64),
    p_exp TIMESTAMPTZ,
    p_nonce VARCHAR(64),
    p_sig VARCHAR(64)
) RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = app_auth, public, pg_temp
AS $$
DECLARE
    v_secret BYTEA;
    v_message TEXT;
    v_expected_hmac VARCHAR(64);
BEGIN
    IF SESSION_USER != 'cloud_worker_user' THEN
        RETURN FALSE;
    END IF;

    IF p_exp <= clock_timestamp() THEN
        RETURN FALSE;
    END IF;

    SELECT secret_bytes INTO v_secret 
      FROM app_auth.signing_secrets 
     WHERE is_active = TRUE 
     LIMIT 1;

    IF v_secret IS NULL OR octet_length(v_secret) != 32 THEN
        RETURN FALSE;
    END IF;

    v_message := 'WORKER_CONTEXT:' || p_worker_id || ':' || to_char(p_exp AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"') || ':' || p_nonce;
    v_expected_hmac := encode(hmac(v_message::bytea, v_secret, 'sha256'), 'hex');

    IF digest(v_expected_hmac, 'sha256') IS DISTINCT FROM digest(p_sig, 'sha256') THEN
        RETURN FALSE;
    END IF;

    PERFORM 1 FROM app_auth.consumed_nonces 
      WHERE nonce = p_nonce 
        AND identity_id = p_worker_id 
        AND expires_at >= p_exp 
        AND expires_at > clock_timestamp();
    IF NOT FOUND THEN
        RETURN FALSE;
    END IF;

    PERFORM set_config('app.session_uid', '', true);
    PERFORM set_config('app.session_exp', '', true);
    PERFORM set_config('app.session_nonce', '', true);
    PERFORM set_config('app.session_sig', '', true);

    PERFORM set_config('app.worker_id', p_worker_id, true);
    PERFORM set_config('app.worker_exp', to_char(p_exp AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"'), true);
    PERFORM set_config('app.worker_nonce', p_nonce, true);
    PERFORM set_config('app.worker_sig', p_sig, true);

    RETURN TRUE;
END;
$$;

CREATE OR REPLACE FUNCTION public.current_workspace_id() 
RETURNS VARCHAR(64)
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = app_auth, public, pg_temp
AS $$
DECLARE
    v_uid VARCHAR(128);
    v_exp_str TEXT;
    v_exp TIMESTAMPTZ;
    v_nonce VARCHAR(64);
    v_sig VARCHAR(64);
    v_secret BYTEA;
    v_message TEXT;
    v_expected_hmac VARCHAR(64);
    v_workspace_id VARCHAR(64);
    v_worker_id VARCHAR(64);
BEGIN
    IF SESSION_USER = 'cloud_app_user' THEN
        v_uid := current_setting('app.session_uid', true);
        v_exp_str := current_setting('app.session_exp', true);
        v_nonce := current_setting('app.session_nonce', true);
        v_sig := current_setting('app.session_sig', true);

        IF v_uid IS NULL OR v_uid = '' OR v_exp_str IS NULL OR v_exp_str = '' OR v_sig IS NULL OR v_sig = '' THEN
            RETURN NULL;
        END IF;

        BEGIN
            v_exp := v_exp_str::TIMESTAMPTZ;
        EXCEPTION WHEN OTHERS THEN
            RETURN NULL;
        END;

        IF v_exp <= clock_timestamp() THEN
            RETURN NULL;
        END IF;

        SELECT secret_bytes INTO v_secret 
          FROM app_auth.signing_secrets 
         WHERE is_active = TRUE 
         LIMIT 1;

        IF v_secret IS NULL OR octet_length(v_secret) != 32 THEN
            RETURN NULL;
        END IF;

        v_message := 'SESSION_CONTEXT:' || v_uid || ':' || v_exp_str || ':' || v_nonce;
        v_expected_hmac := encode(hmac(v_message::bytea, v_secret, 'sha256'), 'hex');

        IF digest(v_expected_hmac, 'sha256') IS DISTINCT FROM digest(v_sig, 'sha256') THEN
            RETURN NULL;
        END IF;

        SELECT u.active_workspace_id 
          INTO v_workspace_id
          FROM authorized_users u
          JOIN workspaces w 
            ON w.id = u.active_workspace_id 
           AND w.owner_uid = u.uid
         WHERE u.uid = v_uid 
           AND u.status = 'Active';

        RETURN v_workspace_id;

    ELSIF SESSION_USER = 'cloud_worker_user' THEN
        v_worker_id := current_setting('app.worker_id', true);
        v_exp_str := current_setting('app.worker_exp', true);
        v_nonce := current_setting('app.worker_nonce', true);
        v_sig := current_setting('app.worker_sig', true);

        IF v_worker_id IS NULL OR v_worker_id = '' OR v_exp_str IS NULL OR v_exp_str = '' OR v_sig IS NULL OR v_sig = '' THEN
            RETURN NULL;
        END IF;

        BEGIN
            v_exp := v_exp_str::TIMESTAMPTZ;
        EXCEPTION WHEN OTHERS THEN
            RETURN NULL;
        END;

        IF v_exp <= clock_timestamp() THEN
            RETURN NULL;
        END IF;

        SELECT secret_bytes INTO v_secret 
          FROM app_auth.signing_secrets 
         WHERE is_active = TRUE 
         LIMIT 1;

        IF v_secret IS NULL OR octet_length(v_secret) != 32 THEN
            RETURN NULL;
        END IF;

        v_message := 'WORKER_CONTEXT:' || v_worker_id || ':' || v_exp_str || ':' || v_nonce;
        v_expected_hmac := encode(hmac(v_message::bytea, v_secret, 'sha256'), 'hex');

        IF digest(v_expected_hmac, 'sha256') IS DISTINCT FROM digest(v_sig, 'sha256') THEN
            RETURN NULL;
        END IF;

        SELECT u.active_workspace_id 
          INTO STRICT v_workspace_id
          FROM authorized_users u
          JOIN workspaces w 
            ON w.id = u.active_workspace_id 
           AND w.owner_uid = u.uid
         WHERE u.is_aws_authorized = TRUE 
           AND u.status = 'Active';

        RETURN v_workspace_id;

    ELSE
        RETURN NULL;
    END IF;
EXCEPTION
    WHEN OTHERS THEN
        RETURN NULL;
END;
$$;

CREATE OR REPLACE FUNCTION public.current_user_uid() 
RETURNS VARCHAR(128)
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = app_auth, public, pg_temp
AS $$
DECLARE
    v_uid VARCHAR(128);
    v_exp_str TEXT;
    v_exp TIMESTAMPTZ;
    v_nonce VARCHAR(64);
    v_sig VARCHAR(64);
    v_secret BYTEA;
    v_message TEXT;
    v_expected_hmac VARCHAR(64);
BEGIN
    IF SESSION_USER != 'cloud_app_user' THEN
        RETURN NULL;
    END IF;

    v_uid := current_setting('app.session_uid', true);
    v_exp_str := current_setting('app.session_exp', true);
    v_nonce := current_setting('app.session_nonce', true);
    v_sig := current_setting('app.session_sig', true);

    IF v_uid IS NULL OR v_uid = '' OR v_exp_str IS NULL OR v_exp_str = '' OR v_sig IS NULL OR v_sig = '' THEN
        RETURN NULL;
    END IF;

    BEGIN
        v_exp := v_exp_str::TIMESTAMPTZ;
    EXCEPTION WHEN OTHERS THEN
        RETURN NULL;
    END;

    IF v_exp <= clock_timestamp() THEN
        RETURN NULL;
    END IF;

    SELECT secret_bytes INTO v_secret 
      FROM app_auth.signing_secrets 
     WHERE is_active = TRUE 
     LIMIT 1;

    IF v_secret IS NULL OR octet_length(v_secret) != 32 THEN
        RETURN NULL;
    END IF;

    v_message := 'SESSION_CONTEXT:' || v_uid || ':' || v_exp_str || ':' || v_nonce;
    v_expected_hmac := encode(hmac(v_message::bytea, v_secret, 'sha256'), 'hex');

    IF digest(v_expected_hmac, 'sha256') IS DISTINCT FROM digest(v_sig, 'sha256') THEN
        RETURN NULL;
    END IF;

    RETURN v_uid;
EXCEPTION
    WHEN OTHERS THEN
        RETURN NULL;
END;
$$;

CREATE OR REPLACE FUNCTION app_auth.bootstrap_user_and_workspace(
    p_uid VARCHAR(128),
    p_email VARCHAR(255),
    p_exp TIMESTAMPTZ,
    p_nonce VARCHAR(64),
    p_sig VARCHAR(64)
) RETURNS VARCHAR(64)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = app_auth, public, pg_temp
AS $$
DECLARE
    v_secret BYTEA;
    v_message TEXT;
    v_expected_hmac VARCHAR(64);
    v_workspace_id VARCHAR(64);
    v_existing_ws VARCHAR(64);
    v_existing_uid VARCHAR(128);
    v_ws_owner VARCHAR(128);
    v_rowcount INT;
    v_verified_count INT;
BEGIN
    IF SESSION_USER != 'cloud_app_user' THEN
        RAISE EXCEPTION 'Unauthorized database role' USING ERRCODE = '28000';
    END IF;

    IF p_exp <= clock_timestamp() THEN
        RAISE EXCEPTION 'Assertion expired' USING ERRCODE = '28000';
    END IF;

    SELECT secret_bytes INTO v_secret 
      FROM app_auth.signing_secrets 
     WHERE is_active = TRUE 
     LIMIT 1;

    IF v_secret IS NULL OR octet_length(v_secret) != 32 THEN
        RAISE EXCEPTION 'Key vault uninitialized' USING ERRCODE = '28000';
    END IF;

    v_message := 'BOOTSTRAP:' || p_uid || ':' || p_email || ':' || to_char(p_exp AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"') || ':' || p_nonce;
    v_expected_hmac := encode(hmac(v_message::bytea, v_secret, 'sha256'), 'hex');

    IF digest(v_expected_hmac, 'sha256') IS DISTINCT FROM digest(p_sig, 'sha256') THEN
        RAISE EXCEPTION 'Invalid assertion signature' USING ERRCODE = '28000';
    END IF;

    PERFORM 1 FROM app_auth.consumed_nonces 
      WHERE nonce = p_nonce 
        AND identity_id = p_uid 
        AND expires_at >= p_exp 
        AND expires_at > clock_timestamp();
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Nonce not registered' USING ERRCODE = '28000';
    END IF;

    SELECT uid, active_workspace_id INTO v_existing_uid, v_existing_ws
      FROM authorized_users
     WHERE email = lower(trim(p_email));

    IF v_existing_uid IS NOT NULL AND v_existing_uid != p_uid THEN
        RAISE EXCEPTION 'Identity Conflict: Email % is bound to UID %, cannot bootstrap with %',
            p_email, v_existing_uid, p_uid USING ERRCODE = '23505';
    END IF;

    IF v_existing_ws IS NOT NULL AND v_existing_uid = p_uid THEN
        SELECT owner_uid INTO v_ws_owner FROM workspaces WHERE id = v_existing_ws;
        IF v_ws_owner IS DISTINCT FROM p_uid THEN
            RAISE EXCEPTION 'Workspace Ownership Mismatch: Workspace % is owned by %, expected %',
                v_existing_ws, v_ws_owner, p_uid USING ERRCODE = '23505';
        END IF;
        RETURN v_existing_ws;
    END IF;

    v_workspace_id := 'ws_' || substr(encode(digest(p_uid, 'sha256'), 'hex'), 1, 16);

    INSERT INTO authorized_users (uid, email, role, status, is_aws_authorized, active_workspace_id)
    VALUES (p_uid, lower(trim(p_email)), 'Viewer', 'Active', FALSE, NULL)
    ON CONFLICT (email) DO UPDATE 
        SET uid = p_uid, 
            status = 'Active',
            updated_at = clock_timestamp()
      WHERE authorized_users.uid IS NULL OR authorized_users.uid = p_uid;

    GET DIAGNOSTICS v_rowcount = ROW_COUNT;
    IF v_rowcount != 1 THEN
        RAISE EXCEPTION 'User Upsert Integrity Tripped: Expected 1 affected row for %, got %', 
            p_uid, v_rowcount USING ERRCODE = '23505';
    END IF;

    INSERT INTO workspaces (id, owner_uid, workspace_name)
    VALUES (v_workspace_id, p_uid, 'Personal Workspace')
    ON CONFLICT (id) DO UPDATE 
        SET owner_uid = p_uid 
      WHERE workspaces.owner_uid = p_uid;

    GET DIAGNOSTICS v_rowcount = ROW_COUNT;
    IF v_rowcount != 1 THEN
        RAISE EXCEPTION 'Workspace Upsert Integrity Tripped: Expected 1 affected row for %, got %', 
            v_workspace_id, v_rowcount USING ERRCODE = '23505';
    END IF;

    SELECT COUNT(*) INTO v_verified_count
      FROM workspaces 
     WHERE id = v_workspace_id AND owner_uid = p_uid;

    IF v_verified_count != 1 THEN
        RAISE EXCEPTION 'Workspace Ownership Verification Failed: Expected 1 workspace with id % and owner %, found %', 
            v_workspace_id, p_uid, v_verified_count USING ERRCODE = '23505';
    END IF;

    UPDATE authorized_users 
       SET active_workspace_id = v_workspace_id 
     WHERE uid = p_uid;

    RETURN v_workspace_id;
END;
$$;

CREATE OR REPLACE FUNCTION app_auth.enroll_designated_administrator(
    p_uid VARCHAR(128),
    p_email VARCHAR(255),
    p_exp TIMESTAMPTZ,
    p_nonce VARCHAR(64),
    p_sig VARCHAR(64)
) RETURNS VARCHAR(64)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = app_auth, public, pg_temp
AS $$
DECLARE
    v_secret BYTEA;
    v_message TEXT;
    v_expected_hmac VARCHAR(64);
    v_existing_uid VARCHAR(128);
    v_existing_ws VARCHAR(64);
    v_ws_owner VARCHAR(128);
    v_rowcount INT;
    c_admin_email CONSTANT VARCHAR(255) := 'arsheencontractor26@gmail.com';
    c_admin_ws CONSTANT VARCHAR(64) := 'ws_primary_finops';
BEGIN
    IF SESSION_USER != 'cloud_app_user' THEN
        RAISE EXCEPTION 'Unauthorized database role' USING ERRCODE = '28000';
    END IF;

    IF lower(trim(p_email)) != c_admin_email THEN
        RAISE EXCEPTION 'Enrollment Rejected: % is not the designated administrator', p_email USING ERRCODE = '28000';
    END IF;

    IF p_exp <= clock_timestamp() THEN
        RAISE EXCEPTION 'Assertion expired' USING ERRCODE = '28000';
    END IF;

    SELECT secret_bytes INTO v_secret FROM app_auth.signing_secrets WHERE is_active = TRUE;
    IF v_secret IS NULL OR octet_length(v_secret) != 32 THEN
        RAISE EXCEPTION 'Key vault uninitialized' USING ERRCODE = '28000';
    END IF;

    v_message := 'ADMIN_ENROLL:' || p_uid || ':' || p_email || ':' || to_char(p_exp AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"') || ':' || p_nonce;
    v_expected_hmac := encode(hmac(v_message::bytea, v_secret, 'sha256'), 'hex');

    IF digest(v_expected_hmac, 'sha256') IS DISTINCT FROM digest(p_sig, 'sha256') THEN
        RAISE EXCEPTION 'Invalid assertion signature' USING ERRCODE = '28000';
    END IF;

    PERFORM 1 FROM app_auth.consumed_nonces 
      WHERE nonce = p_nonce 
        AND identity_id = p_uid 
        AND expires_at >= p_exp 
        AND expires_at > clock_timestamp();
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Nonce not registered' USING ERRCODE = '28000';
    END IF;

    SELECT uid, active_workspace_id INTO v_existing_uid, v_existing_ws 
      FROM authorized_users 
     WHERE email = c_admin_email;

    IF v_existing_uid IS NOT NULL AND v_existing_uid != p_uid THEN
        RAISE EXCEPTION 'Admin Enrollment Conflict: Account % is permanently bound to UID %, cannot re-enroll with %', 
            c_admin_email, v_existing_uid, p_uid USING ERRCODE = '23505';
    END IF;

    INSERT INTO authorized_users (uid, email, role, status, is_aws_authorized, active_workspace_id)
    VALUES (p_uid, c_admin_email, 'Admin', 'Active', TRUE, NULL)
    ON CONFLICT (email) DO UPDATE 
        SET uid = p_uid, 
            status = 'Active', 
            is_aws_authorized = TRUE,
            updated_at = clock_timestamp()
      WHERE authorized_users.uid IS NULL OR authorized_users.uid = p_uid;

    GET DIAGNOSTICS v_rowcount = ROW_COUNT;
    IF v_rowcount != 1 THEN
        RAISE EXCEPTION 'Admin Upsert Failed: Affected rows = %', v_rowcount USING ERRCODE = 'P0002';
    END IF;

    SELECT owner_uid INTO v_ws_owner FROM workspaces WHERE id = c_admin_ws;
    IF v_ws_owner IS NOT NULL AND v_ws_owner != p_uid AND v_ws_owner != 'placeholder_admin_pending_enrollment' THEN
        RAISE EXCEPTION 'Primary Workspace Conflict: % is owned by UID % (expected %)', c_admin_ws, v_ws_owner, p_uid USING ERRCODE = '23505';
    END IF;

    INSERT INTO workspaces (id, owner_uid, workspace_name)
    VALUES (c_admin_ws, p_uid, 'Primary FinOps Workspace')
    ON CONFLICT (id) DO UPDATE 
        SET owner_uid = p_uid 
      WHERE workspaces.owner_uid = p_uid OR workspaces.owner_uid = 'placeholder_admin_pending_enrollment';

    GET DIAGNOSTICS v_rowcount = ROW_COUNT;
    IF v_rowcount != 1 THEN
        RAISE EXCEPTION 'Admin Workspace Upsert Failed: Affected rows = %', v_rowcount USING ERRCODE = 'P0002';
    END IF;

    UPDATE authorized_users 
       SET active_workspace_id = c_admin_ws 
     WHERE uid = p_uid AND email = c_admin_email;

    RETURN c_admin_ws;
END;
$$;

-- Function Ownership & Permissions
ALTER FUNCTION app_auth.assert_session_context(VARCHAR, TIMESTAMPTZ, VARCHAR, VARCHAR) OWNER TO postgres;
ALTER FUNCTION app_auth.assert_worker_context(VARCHAR, TIMESTAMPTZ, VARCHAR, VARCHAR) OWNER TO postgres;
ALTER FUNCTION public.current_workspace_id() OWNER TO postgres;
ALTER FUNCTION public.current_user_uid() OWNER TO postgres;
ALTER FUNCTION app_auth.bootstrap_user_and_workspace(VARCHAR, VARCHAR, TIMESTAMPTZ, VARCHAR, VARCHAR) OWNER TO postgres;
ALTER FUNCTION app_auth.enroll_designated_administrator(VARCHAR, VARCHAR, TIMESTAMPTZ, VARCHAR, VARCHAR) OWNER TO postgres;

REVOKE ALL ON FUNCTION app_auth.assert_session_context(VARCHAR, TIMESTAMPTZ, VARCHAR, VARCHAR) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_auth.assert_worker_context(VARCHAR, TIMESTAMPTZ, VARCHAR, VARCHAR) FROM PUBLIC;
REVOKE ALL ON FUNCTION public.current_workspace_id() FROM PUBLIC;
REVOKE ALL ON FUNCTION public.current_user_uid() FROM PUBLIC;
REVOKE ALL ON FUNCTION app_auth.bootstrap_user_and_workspace(VARCHAR, VARCHAR, TIMESTAMPTZ, VARCHAR, VARCHAR) FROM PUBLIC;
REVOKE ALL ON FUNCTION app_auth.enroll_designated_administrator(VARCHAR, VARCHAR, TIMESTAMPTZ, VARCHAR, VARCHAR) FROM PUBLIC;

GRANT EXECUTE ON FUNCTION app_auth.assert_session_context(VARCHAR, TIMESTAMPTZ, VARCHAR, VARCHAR) TO cloud_app_user;
GRANT EXECUTE ON FUNCTION app_auth.assert_worker_context(VARCHAR, TIMESTAMPTZ, VARCHAR, VARCHAR) TO cloud_worker_user;
GRANT EXECUTE ON FUNCTION app_auth.bootstrap_user_and_workspace(VARCHAR, VARCHAR, TIMESTAMPTZ, VARCHAR, VARCHAR) TO cloud_app_user;
GRANT EXECUTE ON FUNCTION app_auth.enroll_designated_administrator(VARCHAR, VARCHAR, TIMESTAMPTZ, VARCHAR, VARCHAR) TO cloud_app_user;
GRANT EXECUTE ON FUNCTION public.current_workspace_id() TO cloud_app_user, cloud_worker_user;
GRANT EXECUTE ON FUNCTION public.current_user_uid() TO cloud_app_user, cloud_worker_user;

-- Table & Sequence Permissions for runtime roles
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO cloud_app_user, cloud_worker_user;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO cloud_app_user, cloud_worker_user;

REVOKE ALL ON TABLE app_auth.signing_secrets FROM PUBLIC, cloud_app_user, cloud_worker_user;
GRANT SELECT, INSERT, DELETE ON TABLE app_auth.consumed_nonces TO cloud_app_user, cloud_worker_user;

-- 10. Row-Level Security (RLS) Policies
DO $$
DECLARE
    tbl text;
    tables text[] := ARRAY[
        'cloud_resources', 'telemetry_metrics', 'processed_metrics',
        'policies', 'policy_evaluations', 'optimization_candidates',
        'optimization_decisions', 'recommendation_feedback',
        'automation_audit_logs', 'explanation_snapshots'
    ];
BEGIN
    FOREACH tbl IN ARRAY tables LOOP
        EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY;', tbl);
        EXECUTE format('ALTER TABLE public.%I FORCE ROW LEVEL SECURITY;', tbl);
        EXECUTE format('DROP POLICY IF EXISTS rls_tenant_isolation ON public.%I;', tbl);
        EXECUTE format('CREATE POLICY rls_tenant_isolation ON public.%I FOR ALL USING (workspace_id = public.current_workspace_id()) WITH CHECK (workspace_id = public.current_workspace_id());', tbl);
    END LOOP;
END $$;

ALTER TABLE public.system_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.system_events FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS rls_system_events ON public.system_events;
CREATE POLICY rls_system_events ON public.system_events FOR ALL 
USING (workspace_id = public.current_workspace_id() OR (workspace_id IS NULL AND public.current_workspace_id() IS NOT NULL))
WITH CHECK (workspace_id = public.current_workspace_id());

ALTER TABLE public.workspaces ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.workspaces FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS rls_workspaces ON public.workspaces;
CREATE POLICY rls_workspaces ON public.workspaces FOR ALL
USING (owner_uid = public.current_user_uid() OR id = public.current_workspace_id());

ALTER TABLE public.authorized_users ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.authorized_users FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS rls_authorized_users ON public.authorized_users;
CREATE POLICY rls_authorized_users ON public.authorized_users FOR ALL
USING (uid = public.current_user_uid() OR (SESSION_USER = 'cloud_worker_user' AND current_setting('app.worker_id', true) IS NOT NULL AND current_setting('app.worker_id', true) != ''));

