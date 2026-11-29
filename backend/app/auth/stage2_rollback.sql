-- ============================================================================
-- STAGE 2 ROLLBACK SCRIPT FOR FINOPS PLATFORM
-- ============================================================================
-- Purpose: Safely reverses all Stage 2 schema changes and restores the exact
-- pre-migration database baseline without data loss on pre-existing columns.
-- ============================================================================

-- 1. Drop Row-Level Security Policies & Disable RLS
DO $$
DECLARE
    tbl text;
    tables text[] := ARRAY[
        'cloud_resources', 'telemetry_metrics', 'processed_metrics',
        'policies', 'policy_evaluations', 'optimization_candidates',
        'optimization_decisions', 'recommendation_feedback',
        'automation_audit_logs', 'explanation_snapshots', 'system_events',
        'workspaces', 'authorized_users'
    ];
BEGIN
    FOREACH tbl IN ARRAY tables LOOP
        EXECUTE format('DROP POLICY IF EXISTS rls_tenant_isolation ON public.%I;', tbl);
        EXECUTE format('DROP POLICY IF EXISTS rls_system_events ON public.%I;', tbl);
        EXECUTE format('DROP POLICY IF EXISTS rls_workspaces ON public.%I;', tbl);
        EXECUTE format('DROP POLICY IF EXISTS rls_authorized_users ON public.%I;', tbl);
        EXECUTE format('ALTER TABLE public.%I NO FORCE ROW LEVEL SECURITY;', tbl);
        EXECUTE format('ALTER TABLE public.%I DISABLE ROW LEVEL SECURITY;', tbl);
    END LOOP;
END $$;

-- 2. Drop Security Definer Functions
DROP FUNCTION IF EXISTS app_auth.assert_session_context(VARCHAR, TIMESTAMPTZ, VARCHAR, VARCHAR);
DROP FUNCTION IF EXISTS app_auth.assert_worker_context(VARCHAR, TIMESTAMPTZ, VARCHAR, VARCHAR);
DROP FUNCTION IF EXISTS public.current_workspace_id();
DROP FUNCTION IF EXISTS public.current_user_uid();
DROP FUNCTION IF EXISTS app_auth.bootstrap_user_and_workspace(VARCHAR, VARCHAR, TIMESTAMPTZ, VARCHAR, VARCHAR);
DROP FUNCTION IF EXISTS app_auth.enroll_designated_administrator(VARCHAR, VARCHAR, TIMESTAMPTZ, VARCHAR, VARCHAR);

-- 3. Drop Foreign Keys & Columns on Operational Tables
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
        EXECUTE format('ALTER TABLE public.%I DROP CONSTRAINT IF EXISTS %I;', tbl, 'fk_' || tbl || '_workspace');
        EXECUTE format('DROP INDEX IF EXISTS public.%I;', 'idx_' || tbl || '_workspace_id');
        EXECUTE format('ALTER TABLE public.%I DROP COLUMN IF EXISTS workspace_id;', tbl);
    END LOOP;
END $$;

-- 4. Revert authorized_users Evolution
ALTER TABLE public.authorized_users DROP CONSTRAINT IF EXISTS fk_authorized_users_active_workspace;
DROP INDEX IF EXISTS public.uq_single_aws_authorized_user;
ALTER TABLE public.authorized_users DROP CONSTRAINT IF EXISTS uq_authorized_users_uid;
ALTER TABLE public.authorized_users 
    DROP COLUMN IF EXISTS uid,
    DROP COLUMN IF EXISTS is_aws_authorized,
    DROP COLUMN IF EXISTS active_workspace_id,
    DROP COLUMN IF EXISTS updated_at;
ALTER TABLE public.authorized_users ALTER COLUMN role DROP DEFAULT;

-- 5. Drop Workspaces Table
DROP TABLE IF EXISTS public.workspaces;

-- 6. Drop app_auth Schema & Vault Tables
DROP TABLE IF EXISTS app_auth.consumed_nonces;
DROP TABLE IF EXISTS app_auth.signing_secrets;
DROP SCHEMA IF EXISTS app_auth CASCADE;

-- 7. Revoke & Drop Runtime Roles
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM cloud_app_user, cloud_worker_user;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM cloud_app_user, cloud_worker_user;
REVOKE ALL ON SCHEMA public FROM cloud_app_user, cloud_worker_user;
DROP OWNED BY cloud_app_user;
DROP OWNED BY cloud_worker_user;
DROP ROLE IF EXISTS cloud_app_user;
DROP ROLE IF EXISTS cloud_worker_user;
