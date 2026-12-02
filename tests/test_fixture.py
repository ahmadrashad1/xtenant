"""Task 2: the throwaway Postgres fixture with known RLS shapes.

These tests assert the fixture itself behaves as every later task assumes:
tenant-bound policies isolate, a BYPASSRLS role does not, and identity is
applied transaction-locally unless a test asks otherwise (ruling PF-2).
"""


def test_fixture_isolates_tenants(pg_as):
    with pg_as("app_user", {"session.tenant": "t1"}) as c:
        rows = c.execute("select marker from doc").fetchall()
    assert rows
    assert all(r[0].startswith("t1-") for r in rows)


def test_other_tenant_rows_exist_but_are_invisible(pg_as):
    with pg_as("app_user", {"session.tenant": "t1"}) as c:
        visible = c.execute("select count(*) from doc").fetchone()[0]
    with pg_as("app_admin", {}) as c:
        total = c.execute("select count(*) from doc").fetchone()[0]
    assert 0 < visible < total


def test_bypassrls_role_sees_every_tenant(pg_as):
    with pg_as("app_admin", {"session.tenant": "t1"}) as c:
        tenants = {r[0] for r in c.execute("select tenant_id from doc").fetchall()}
    assert tenants == {"t1", "t2"}


def test_note_has_rls_enabled_and_no_policy(pg):
    enabled = pg.execute(
        "select relrowsecurity from pg_class where relname = 'note'").fetchone()[0]
    policies = pg.execute(
        "select count(*) from pg_policies where tablename = 'note'").fetchone()[0]
    assert enabled is True and policies == 0


def test_log_has_tenant_column_and_no_rls(pg):
    enabled = pg.execute(
        "select relrowsecurity from pg_class where relname = 'log'").fetchone()[0]
    has_col = pg.execute(
        "select count(*) from information_schema.columns "
        "where table_name = 'log' and column_name = 'tenant_id'").fetchone()[0]
    assert enabled is False and has_col == 1


def test_identity_is_transaction_local_by_default(pg_as):
    # Ruling PF-2: default is set_config(..., true), so a second transaction
    # on the same connection does not inherit the previous identity.
    with pg_as("app_user", {"session.tenant": "t1"}) as c:
        c.rollback()
        assert c.execute(
            "select current_setting('session.tenant', true)").fetchone()[0] in (None, "")


def test_session_scoped_identity_persists_across_transactions(pg_as_session):
    # The shape fault F5 exercises: identity outliving its transaction.
    with pg_as_session("app_user", {"session.tenant": "t1"}) as c:
        c.rollback()
        assert c.execute(
            "select current_setting('session.tenant', true)").fetchone()[0] == "t1"


def test_markers_are_unique_per_tenant(pg_as):
    with pg_as("app_admin", {}) as c:
        markers = [r[0] for r in c.execute("select marker from doc").fetchall()]
    assert len(markers) == len(set(markers))
