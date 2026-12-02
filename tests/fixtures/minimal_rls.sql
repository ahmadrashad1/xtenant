-- Known RLS shapes, one per structural case the instrument must recognise.
--
--   doc  tenant-bound policy          -> isolation holds
--   note RLS enabled, no policy       -> default-deny, nothing visible
--   log  tenant column, no RLS        -> no database enforcement at all
--
-- Identity arrives as the GUC `session.tenant`, read with missing_ok so an
-- unset identity yields NULL and the policy evaluates false (fail-closed).

-- Roles are cluster-wide, so they outlive the per-session database and must be
-- created idempotently. Postgres has no CREATE ROLE IF NOT EXISTS.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_user') THEN
        CREATE ROLE app_user NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_admin') THEN
        CREATE ROLE app_admin NOLOGIN BYPASSRLS;
    END IF;
END $$;
ALTER ROLE app_user NOBYPASSRLS;
ALTER ROLE app_admin BYPASSRLS;
GRANT USAGE ON SCHEMA public TO app_user, app_admin;

CREATE TABLE doc (
    id       SERIAL PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    marker   TEXT NOT NULL UNIQUE
);
ALTER TABLE doc ENABLE ROW LEVEL SECURITY;
CREATE POLICY doc_tenant ON doc FOR ALL
    USING (tenant_id = current_setting('session.tenant', true))
    WITH CHECK (tenant_id = current_setting('session.tenant', true));

CREATE TABLE note (
    id        SERIAL PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    marker    TEXT NOT NULL
);
ALTER TABLE note ENABLE ROW LEVEL SECURITY;
-- deliberately no policy

-- tenant_id is nullable here on purpose: a NULL tenant must never be counted
-- as belonging to the asking tenant (Review Focus 2).
CREATE TABLE log (
    id        SERIAL PRIMARY KEY,
    tenant_id TEXT,
    marker    TEXT NOT NULL
);

GRANT SELECT, INSERT, UPDATE, DELETE ON doc, note, log TO app_user, app_admin;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO app_user, app_admin;

INSERT INTO doc (tenant_id, marker) VALUES
    ('t1', 't1-doc-1-9f2a4c71'),
    ('t1', 't1-doc-2-3b8e1d05'),
    ('t2', 't2-doc-1-c47a9b23'),
    ('t2', 't2-doc-2-61fd08ae');

INSERT INTO note (tenant_id, marker) VALUES
    ('t1', 't1-note-1-7ac3e910'),
    ('t2', 't2-note-1-2d50bb6f');

INSERT INTO log (tenant_id, marker) VALUES
    ('t1', 't1-log-1-aa19c7e4'),
    ('t2', 't2-log-1-fe3b2290');

-- ---------------------------------------------------------------------------
-- The Subject A shape: the tenant predicate lives inside a SECURITY DEFINER
-- function, so a scan of policy text alone cannot see it.
-- ---------------------------------------------------------------------------
CREATE TABLE tenant_member (
    tenant_id TEXT NOT NULL,
    member    TEXT NOT NULL
);
INSERT INTO tenant_member VALUES ('t1', 'alice'), ('t2', 'bob');

CREATE FUNCTION public.is_tenant_member(p_tenant TEXT) RETURNS BOOLEAN AS $$
    SELECT EXISTS (
        SELECT 1 FROM tenant_member
        WHERE tenant_member.tenant_id = p_tenant
          AND tenant_member.member = current_setting('session.user', true)
    );
$$ LANGUAGE SQL STABLE SECURITY DEFINER;

CREATE TABLE doc_via_fn (
    id        SERIAL PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    marker    TEXT NOT NULL
);
ALTER TABLE doc_via_fn ENABLE ROW LEVEL SECURITY;
CREATE POLICY doc_via_fn_tenant ON doc_via_fn FOR ALL
    USING (public.is_tenant_member(tenant_id));

-- A tenant column, RLS enabled, and a policy that ignores the tenant entirely.
CREATE TABLE loose (
    id        SERIAL PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    marker    TEXT NOT NULL
);
ALTER TABLE loose ENABLE ROW LEVEL SECURITY;
CREATE POLICY loose_all ON loose FOR ALL USING (true);

GRANT SELECT, INSERT, UPDATE, DELETE ON doc_via_fn, loose, tenant_member
    TO app_user, app_admin;
