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
INSERT INTO doc_via_fn (tenant_id, marker) VALUES
    ('t1', 't1-docviafn-1-6b2d41fa'), ('t2', 't2-docviafn-1-0c8e57b1');

-- A tenant column, RLS enabled, and a policy that ignores the tenant entirely.
CREATE TABLE loose (
    id        SERIAL PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    marker    TEXT NOT NULL
);
ALTER TABLE loose ENABLE ROW LEVEL SECURITY;
CREATE POLICY loose_all ON loose FOR ALL USING (true);
INSERT INTO loose (tenant_id, marker) VALUES
    ('t1', 't1-loose-1-4e7c2a88'), ('t2', 't2-loose-1-b9015fd3');

GRANT SELECT, INSERT, UPDATE, DELETE ON doc_via_fn, loose, tenant_member
    TO app_user, app_admin;

-- ---------------------------------------------------------------------------
-- `strict` reads its identity WITHOUT missing_ok, so an unset identity raises
-- instead of filtering. That distinguishes "the policy errored" from "nothing
-- is visible" -- two outcomes that must never be conflated.
-- ---------------------------------------------------------------------------
CREATE TABLE strict (
    id        SERIAL PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    marker    TEXT NOT NULL
);
ALTER TABLE strict ENABLE ROW LEVEL SECURITY;
CREATE POLICY strict_tenant ON strict FOR ALL
    USING (tenant_id = current_setting('session.tenant'));
INSERT INTO strict (tenant_id, marker) VALUES
    ('t1', 't1-strict-1-55ab90cd'), ('t2', 't2-strict-1-d1e4f762');

-- An audit table written by a trigger, so the write probe exercises a trigger
-- path and the test can prove nothing from it survives the rollback.
CREATE TABLE fixture_audit (
    id     SERIAL PRIMARY KEY,
    at_tbl TEXT NOT NULL,
    op     TEXT NOT NULL
);
CREATE FUNCTION public.fixture_audit_trg() RETURNS TRIGGER AS $$
BEGIN
    INSERT INTO fixture_audit (at_tbl, op) VALUES (TG_TABLE_NAME, TG_OP);
    RETURN NEW;
END $$ LANGUAGE plpgsql SECURITY DEFINER;
CREATE TRIGGER doc_audit AFTER UPDATE ON doc
    FOR EACH ROW EXECUTE FUNCTION public.fixture_audit_trg();

GRANT SELECT, INSERT, UPDATE, DELETE ON strict, fixture_audit TO app_user, app_admin;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO app_user, app_admin;

-- ---------------------------------------------------------------------------
-- Cases the first audit got wrong (whole-branch review C1, I1, I2, Minor 8).
-- ---------------------------------------------------------------------------

-- A varchar tenant column: pg_policies renders the qual with a ::text cast,
-- which a naive "column immediately followed by an operator" regex misses.
CREATE TABLE cast_bound (
    id        SERIAL PRIMARY KEY,
    tenant_id VARCHAR(64) NOT NULL,
    marker    TEXT NOT NULL
);
ALTER TABLE cast_bound ENABLE ROW LEVEL SECURITY;
CREATE POLICY cast_bound_tenant ON cast_bound FOR ALL
    USING (tenant_id = current_setting('session.tenant', true));
INSERT INTO cast_bound (tenant_id, marker) VALUES
    ('t1', 't1-castbound-1-11aa22bb'), ('t2', 't2-castbound-1-33cc44dd');

-- A parent/child consistency join: the tenant column appears in an equality,
-- but against another ROW, never against the asker. Syntactically it looks
-- tenant-bound; semantically it binds nothing.
CREATE TABLE parent_row (
    id        SERIAL PRIMARY KEY,
    tenant_id TEXT NOT NULL
);
INSERT INTO parent_row (tenant_id) VALUES ('t1'), ('t2');
CREATE TABLE child_row (
    id        SERIAL PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    parent    INT NOT NULL REFERENCES parent_row(id),
    marker    TEXT NOT NULL
);
ALTER TABLE child_row ENABLE ROW LEVEL SECURITY;
CREATE POLICY child_parent_consistency ON child_row FOR ALL
    USING (EXISTS (SELECT 1 FROM parent_row p
                   WHERE p.id = child_row.parent
                     AND p.tenant_id = child_row.tenant_id));
INSERT INTO child_row (tenant_id, parent, marker) VALUES
    ('t1', 1, 't1-childrow-1-55ee66ff'), ('t2', 2, 't2-childrow-1-77aa88bb');

-- A platform-admin bypass whose body happens to mention a tenant column but
-- which takes no arguments and relates nothing to the asking tenant.
CREATE FUNCTION public.is_platform_admin() RETURNS BOOLEAN AS $$
    SELECT EXISTS (SELECT 1 FROM tenant_member
                   WHERE tenant_member.tenant_id = 'platform'
                     AND tenant_member.member = current_setting('session.user', true));
$$ LANGUAGE SQL STABLE SECURITY DEFINER;
CREATE TABLE admin_only (
    id        SERIAL PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    marker    TEXT NOT NULL
);
ALTER TABLE admin_only ENABLE ROW LEVEL SECURITY;
CREATE POLICY admin_only_p ON admin_only FOR ALL
    USING (public.is_platform_admin());
INSERT INTO admin_only (tenant_id, marker) VALUES
    ('t1', 't1-adminonly-1-99cc00dd');

-- An anti-binding: every tenant EXCEPT one. Syntactically an equality test on
-- the tenant column; semantically the opposite of isolation.
CREATE TABLE anti (
    id        SERIAL PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    marker    TEXT NOT NULL
);
ALTER TABLE anti ENABLE ROW LEVEL SECURITY;
CREATE POLICY anti_p ON anti FOR ALL USING (tenant_id <> 'nobody');
INSERT INTO anti (tenant_id, marker) VALUES
    ('t1', 't1-anti-1-aabbccdd'), ('t2', 't2-anti-1-eeff0011');

-- A partitioned table, correctly protected. relkind is 'p', not 'r'.
CREATE TABLE ev (
    id        SERIAL,
    tenant_id TEXT NOT NULL,
    marker    TEXT NOT NULL
) PARTITION BY LIST (tenant_id);
CREATE TABLE ev_t1 PARTITION OF ev FOR VALUES IN ('t1');
CREATE TABLE ev_t2 PARTITION OF ev FOR VALUES IN ('t2');
ALTER TABLE ev ENABLE ROW LEVEL SECURITY;
ALTER TABLE ev FORCE ROW LEVEL SECURITY;
CREATE POLICY ev_tenant ON ev FOR ALL
    USING (tenant_id = current_setting('session.tenant', true));
INSERT INTO ev (tenant_id, marker) VALUES
    ('t1', 't1-ev-1-12ab34cd'), ('t2', 't2-ev-1-56ef78ab');

-- Separate SELECT and UPDATE policies with different predicates: the write
-- side permits every tenant while the read side does not. The first write
-- probe could not see this.
CREATE TABLE split (
    id        SERIAL PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    marker    TEXT NOT NULL
);
ALTER TABLE split ENABLE ROW LEVEL SECURITY;
CREATE POLICY split_read ON split FOR SELECT
    USING (tenant_id = current_setting('session.tenant', true));
CREATE POLICY split_write ON split FOR UPDATE USING (true);
INSERT INTO split (tenant_id, marker) VALUES
    ('t1', 't1-split-1-0f1e2d3c'), ('t2', 't2-split-1-4b5a6978'),
    ('t2', 't2-split-2-8c9daebf');

GRANT SELECT, INSERT, UPDATE, DELETE ON cast_bound, child_row, parent_row,
    admin_only, anti, ev, split TO app_user, app_admin;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO app_user, app_admin;

-- A large policy that contains BOTH a parent/child tenant join AND an
-- identity check, in separate clauses. windmill's real policies look like
-- this, and an expression-level test counts them as tenant-bound even though
-- nothing relates the tenant column to the asker.
CREATE TABLE mixed (
    id        SERIAL PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    owner     TEXT NOT NULL,
    parent    INT NOT NULL REFERENCES parent_row(id),
    marker    TEXT NOT NULL
);
ALTER TABLE mixed ENABLE ROW LEVEL SECURITY;
CREATE POLICY mixed_p ON mixed FOR ALL
    USING (EXISTS (SELECT 1 FROM parent_row p
                   WHERE p.id = mixed.parent AND p.tenant_id = mixed.tenant_id)
           AND owner = current_setting('session.user', true));
INSERT INTO mixed (tenant_id, owner, parent, marker) VALUES
    ('t1', 'alice', 1, 't1-mixed-1-aa11bb22'),
    ('t2', 'bob', 2, 't2-mixed-1-cc33dd44');
GRANT SELECT, INSERT, UPDATE, DELETE ON mixed TO app_user, app_admin;

-- A permissive write policy that applies to a DIFFERENT role. A probe that
-- ignores a policy's role would count it and report write reach the
-- application's role does not have.
CREATE TABLE roled (
    id        SERIAL PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    marker    TEXT NOT NULL
);
ALTER TABLE roled ENABLE ROW LEVEL SECURITY;
CREATE POLICY roled_read ON roled FOR SELECT TO app_user
    USING (tenant_id = current_setting('session.tenant', true));
CREATE POLICY roled_write_admin ON roled FOR UPDATE TO app_admin USING (true);
INSERT INTO roled (tenant_id, marker) VALUES
    ('t1', 't1-roled-1-7e8f9a0b'), ('t2', 't2-roled-1-1c2d3e4f');
GRANT SELECT, INSERT, UPDATE, DELETE ON roled TO app_user, app_admin;
