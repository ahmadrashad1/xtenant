"""Test-only adapters and helpers for the minimal_rls fixture schema.

Kept out of the package so no test-only identity wiring can reach production
code paths.
"""

from __future__ import annotations

from xtenant.principals import Principal

P_T1 = Principal("p1", tenant="t1", role="agent", user="alice")
P_T2 = Principal("p2", tenant="t2", role="agent", user="bob")

FIXTURE_TABLES = ("doc", "note", "log", "loose", "doc_via_fn", "strict",
                  "cast_bound", "child_row", "admin_only", "anti", "ev",
                  "split", "roled")


class FixtureAdapter:
    """Speaks to the minimal_rls schema as the application role would."""

    name = "fixture"

    def db_role(self) -> str:
        return "app_user"

    def identity_context(self, principal: Principal) -> dict[str, str]:
        return {"session.tenant": principal.tenant, "session.user": principal.user}

    def tenant_column(self, table: str) -> str | None:
        return "tenant_id" if table in FIXTURE_TABLES else None

    def tenant_column_candidates(self) -> tuple[str, ...]:
        return ("tenant_id",)

    def session_headers(self, principal: Principal) -> dict[str, str]:
        return {"X-Principal": principal.id}

    def resources(self) -> list[str]:
        return list(FIXTURE_TABLES)


class BrokenContextAdapter(FixtureAdapter):
    """Tells the database nothing, so a strict policy raises rather than filters."""

    name = "fixture-broken"

    def identity_context(self, principal: Principal) -> dict[str, str]:
        return {}


def row_snapshot(factory, table: str) -> list[tuple]:
    with factory("app_admin", {}) as conn:
        return conn.execute(
            f"select id, tenant_id, marker from {table} order by id").fetchall()


def sequence_value(factory, sequence: str) -> int:
    with factory("app_admin", {}) as conn:
        return conn.execute("select last_value from " + sequence).fetchone()[0]


def audit_count(factory) -> int:
    with factory("app_admin", {}) as conn:
        return conn.execute("select count(*) from fixture_audit").fetchone()[0]


def insert_row(factory, table: str, tenant, marker: str) -> None:
    with factory("app_admin", {}) as conn:
        conn.execute(
            f"insert into {table} (tenant_id, marker) values (%s, %s)",
            (tenant, marker))
        conn.commit()
