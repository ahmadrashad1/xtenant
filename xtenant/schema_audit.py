"""Structural audit of database-enforced tenant isolation (capability C1).

Everything here is read from the live catalogue: `pg_class`, `pg_policies`,
`pg_proc`, `pg_roles`, `information_schema.columns`. Migration files are a
history; only the catalogue says what is actually in force.

The one piece of real analysis is deciding whether a policy is *tenant-bound*.
A text scan of the policy expression is not enough: Subject A puts the predicate
inside `is_member_of(organization_id)`, a SECURITY DEFINER function, which
makes a text scan score it 2 of 67 policies instead of about 39 of 67. So the
expression's function calls are resolved one level deep and their bodies are
searched too. One level, not arbitrary depth, because that is what the
measured subjects need and deeper resolution would need a call graph this
audit deliberately does not build -- a limitation to state in the paper
rather than hide.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

DEFAULT_TENANT_COLUMNS = ("tenant_id", "organization_id", "workspace_id")

#: Table-level findings.
RLS_ENABLED_NO_POLICY = "rls_enabled_no_policy"
TENANT_COLUMN_NO_TENANT_BOUND_POLICY = "tenant_column_no_tenant_bound_policy"
FORCE_RLS_ABSENT = "force_rls_absent"
RLS_ABSENT_WITH_TENANT_COLUMN = "rls_absent_with_tenant_column"
#: Report-level findings (ruling PF-3).
BYPASSRLS_ROLE = "bypassrls_role"
NO_DATABASE_ENFORCEMENT = "no_database_enforcement"

_IDENT = r"[A-Za-z_][A-Za-z0-9_]*"
#: A call like `public.is_member_of(` or `is_tenant_member(`, excluding the SQL
#: keywords that are followed by a parenthesis.
_CALL = re.compile(rf"\b(?:{_IDENT}\.)?({_IDENT})\s*\(")
_NOT_A_FUNCTION = frozenset({
    "select", "exists", "and", "or", "not", "in", "values", "case", "when",
    "cast", "any", "all", "coalesce", "nullif", "row",
})


def _binds(expression: str, column: str) -> bool:
    """True if `expression` compares `column` to something.

    Both orders are accepted, since a policy may be written either way, and an
    `IN` test counts: `organization_id IN (select ...)` binds just as much as
    an equality does.
    """
    if not expression:
        return False
    col = re.escape(column)
    return bool(
        re.search(rf"\b{col}\b\s*(?:=|<>|!=|\bIN\b)", expression, re.I)
        or re.search(rf"(?:=|<>|!=)\s*(?:{_IDENT}\.)?\b{col}\b", expression, re.I)
    )


def _called_functions(expression: str) -> set[str]:
    if not expression:
        return set()
    return {
        m.group(1).lower() for m in _CALL.finditer(expression)
        if m.group(1).lower() not in _NOT_A_FUNCTION
    }


@dataclass
class TableAudit:
    table: str
    rls_enabled: bool
    rls_forced: bool
    policy_count: int
    tenant_bound_policies: int
    tenant_column: str | None
    flags: list[str] = field(default_factory=list)


@dataclass
class StructuralReport:
    tables: list[TableAudit]
    bypassrls_roles: list[str]
    flags: list[str] = field(default_factory=list)


def _function_bodies(conn) -> dict[str, str]:
    rows = conn.execute(
        "select lower(p.proname), pg_get_functiondef(p.oid) "
        "from pg_proc p join pg_namespace n on n.oid = p.pronamespace "
        "where n.nspname not in ('pg_catalog', 'information_schema')"
    ).fetchall()
    return {name: body for name, body in rows}


def audit(conn, tenant_columns: tuple[str, ...] = DEFAULT_TENANT_COLUMNS,
          resolve_functions: bool = True) -> StructuralReport:
    """Audit database-enforced tenant isolation in the connection's database.

    `resolve_functions=False` reads policy expressions only, which is what a
    text-level scan can do. The difference between the two is the measurement
    that justifies resolving at all: on a subject whose predicate lives inside
    a function, the text-only count is far lower and the wrong conclusion
    follows from it.
    """
    tables = conn.execute(
        "select c.relname, c.relrowsecurity, c.relforcerowsecurity "
        "from pg_class c join pg_namespace n on n.oid = c.relnamespace "
        "where c.relkind = 'r' and n.nspname = 'public' "
        "order by c.relname"
    ).fetchall()

    columns: dict[str, set[str]] = {}
    for table, column in conn.execute(
        "select table_name, column_name from information_schema.columns "
        "where table_schema = 'public'"
    ).fetchall():
        columns.setdefault(table, set()).add(column)

    policies: dict[str, list[tuple[str, str]]] = {}
    for table, qual, with_check in conn.execute(
        "select tablename, coalesce(qual, ''), coalesce(with_check, '') "
        "from pg_policies where schemaname = 'public'"
    ).fetchall():
        policies.setdefault(table, []).append((qual, with_check))

    bodies = _function_bodies(conn) if resolve_functions else {}

    audited: list[TableAudit] = []
    for name, rls_enabled, rls_forced in tables:
        tenant_column = next(
            (c for c in tenant_columns if c in columns.get(name, set())), None)
        table_policies = policies.get(name, [])

        bound = 0
        if tenant_column:
            for qual, with_check in table_policies:
                expression = f"{qual} {with_check}"
                if _binds(expression, tenant_column):
                    bound += 1
                    continue
                # Resolve one level: a function the policy calls may hold the
                # predicate, as Subject A's is_member_of does.
                if any(_binds(bodies.get(fn, ""), tenant_column)
                       for fn in _called_functions(expression)):
                    bound += 1

        flags: list[str] = []
        if rls_enabled and not table_policies:
            flags.append(RLS_ENABLED_NO_POLICY)
        if rls_enabled and not rls_forced:
            flags.append(FORCE_RLS_ABSENT)
        if tenant_column and not rls_enabled:
            flags.append(RLS_ABSENT_WITH_TENANT_COLUMN)
        if tenant_column and rls_enabled and table_policies and bound == 0:
            flags.append(TENANT_COLUMN_NO_TENANT_BOUND_POLICY)

        audited.append(TableAudit(
            table=name,
            rls_enabled=bool(rls_enabled),
            rls_forced=bool(rls_forced),
            policy_count=len(table_policies),
            tenant_bound_policies=bound,
            tenant_column=tenant_column,
            flags=flags,
        ))

    # A superuser bypasses RLS whether or not it carries the attribute, so both
    # are reported: either one makes policies inert for that connection.
    bypassrls_roles = [
        r[0] for r in conn.execute(
            "select rolname from pg_roles "
            "where rolbypassrls or rolsuper order by rolname"
        ).fetchall()
    ]

    report_flags: list[str] = []
    if bypassrls_roles:
        report_flags.append(BYPASSRLS_ROLE)
    if any(t.tenant_column for t in audited) and not any(
            t.rls_enabled for t in audited):
        report_flags.append(NO_DATABASE_ENFORCEMENT)

    return StructuralReport(tables=audited,
                            bypassrls_roles=bypassrls_roles,
                            flags=report_flags)
