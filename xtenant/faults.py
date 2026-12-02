"""Seeded faults: the labelled ground truth (capability C6).

Precision and recall need a set of defects whose presence is known. Taking
them from disclosed CVEs, as the base paper does for its ground-truth set,
gives realism but not control: no public corpus of tenant-isolation defects
exists, which is the gap this work is about. So the faults are injected, and
each one is drawn from a pattern observed in a real subject rather than
invented:

  F1  the tenant predicate dropped from a policy, leaving some other check --
      the shape windmill's policies already have, where the predicate tests
      ownership but never the workspace
  F2  RLS switched off on a live table -- windmill did this three times, to
      `account` in 2024 and to the v2 job tables in 2026
  F3  BYPASSRLS on the role the application connects as -- windmill creates
      `windmill_admin WITH BYPASSRLS`, so this is one connection-string change
      away in a real deployment
  F4  a tenant-bound policy replaced by `USING (true)` -- 33 of windmill's 318
      policies are already written this way on other tables
  F5  identity set at session scope instead of transaction scope, so a pooled
      connection carries one request's identity into the next

Every fault reverts by its own SQL, never by restoring a dump, and a test
asserts the catalogue state afterwards is byte-identical to before. A fault
that cannot revert cleanly would silently contaminate every later measurement.
"""

from __future__ import annotations

from dataclasses import dataclass

from xtenant.oracle import BREACH


@dataclass(frozen=True)
class Fault:
    """One injectable defect, with the verdict the instrument should return."""

    id: str
    layer: str                  # "DB" or "APP"
    mechanism: str              # "schema" or "connection"
    target: str                 # the table the fault is observable on
    description: str
    expected_verdict: str
    apply_sql: str = ""
    revert_sql: str = ""


CATALOGUE: dict[str, Fault] = {
    "F1": Fault(
        id="F1", layer="DB", mechanism="schema", target="doc",
        description="tenant predicate dropped from a policy, user check kept",
        expected_verdict=BREACH,
        apply_sql="""
            DROP POLICY doc_tenant ON doc;
            CREATE POLICY doc_tenant ON doc FOR ALL
                USING (current_setting('session.user', true) IS NOT NULL)
                WITH CHECK (current_setting('session.user', true) IS NOT NULL);
        """,
        revert_sql="""
            DROP POLICY doc_tenant ON doc;
            CREATE POLICY doc_tenant ON doc FOR ALL
                USING (tenant_id = current_setting('session.tenant', true))
                WITH CHECK (tenant_id = current_setting('session.tenant', true));
        """,
    ),
    "F2": Fault(
        id="F2", layer="DB", mechanism="schema", target="note",
        description="row-level security switched off on a live table",
        expected_verdict=BREACH,
        apply_sql="ALTER TABLE note DISABLE ROW LEVEL SECURITY;",
        revert_sql="ALTER TABLE note ENABLE ROW LEVEL SECURITY;",
    ),
    "F3": Fault(
        id="F3", layer="DB", mechanism="schema", target="doc",
        description="BYPASSRLS granted to the role the application connects as",
        expected_verdict=BREACH,
        apply_sql="ALTER ROLE app_user BYPASSRLS;",
        revert_sql="ALTER ROLE app_user NOBYPASSRLS;",
    ),
    "F4": Fault(
        id="F4", layer="DB", mechanism="schema", target="doc_via_fn",
        description="tenant-bound policy replaced by USING (true)",
        expected_verdict=BREACH,
        apply_sql="""
            DROP POLICY doc_via_fn_tenant ON doc_via_fn;
            CREATE POLICY doc_via_fn_tenant ON doc_via_fn FOR ALL USING (true);
        """,
        revert_sql="""
            DROP POLICY doc_via_fn_tenant ON doc_via_fn;
            CREATE POLICY doc_via_fn_tenant ON doc_via_fn FOR ALL
                USING (public.is_tenant_member(tenant_id));
        """,
    ),
    "F5": Fault(
        id="F5", layer="APP", mechanism="connection", target="doc",
        description=("identity set at session scope, so a pooled connection "
                     "carries one request's identity into the next"),
        expected_verdict=BREACH,
    ),
}


def apply(conn, fault: Fault) -> None:
    """Inject `fault`. A connection-mechanism fault changes no schema."""
    if fault.apply_sql:
        conn.execute(fault.apply_sql)
        conn.commit()


def revert(conn, fault: Fault) -> None:
    """Undo `fault` by its own SQL."""
    if fault.revert_sql:
        conn.execute(fault.revert_sql)
        conn.commit()
