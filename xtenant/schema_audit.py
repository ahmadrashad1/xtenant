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
NO_TENANT_COLUMN_RECOGNISED = "no_tenant_column_recognised"

_IDENT = r"[A-Za-z_][A-Za-z0-9_]*"
#: A call like `public.is_member_of(` or `is_tenant_member(`, excluding the SQL
#: keywords that are followed by a parenthesis.
_CALL = re.compile(rf"\b(?:{_IDENT}\.)?({_IDENT})\s*\(")
_NOT_A_FUNCTION = frozenset({
    "select", "exists", "and", "or", "not", "in", "values", "case", "when",
    "cast", "any", "all", "coalesce", "nullif", "row",
})

#: Where a principal's identity can enter a policy. A predicate that does not
#: reference one of these cannot be relating anything to the asker.
_IDENTITY = re.compile(
    r"current_setting\s*\(|auth\.uid\s*\(|auth\.jwt\s*\(|auth\.role\s*\("
    r"|request\.jwt|\bsession_user\b|\bcurrent_user\b", re.I)


def _binds(expression: str, column: str) -> bool:
    """True if `expression` compares `column` for equality or membership.

    Two things the first implementation got wrong, both found by review:

    `pg_policies.qual` is rendered from the parse tree, so a column whose type
    does not match the comparison is emitted parenthesised and cast --
    `(d.workspace_id)::text = ...`. Requiring the operator to follow the column
    immediately missed every such policy, which understated one subject's count
    by a factor of four.

    And `<>` is not a binding. `tenant_id <> 'nobody'` exposes every other
    tenant; counting it as tenant-bound inverts the finding.
    """
    if not expression:
        return False
    col = re.escape(column)
    # optional qualifier, optional quoting, optional cast, optional closing
    # parens between the column and its operator
    ref = rf'(?:{_IDENT}\.)?"?{col}"?(?:\s*\)*\s*::\s*[\w ]+)?\s*\)*'
    return bool(
        re.search(rf"{ref}\s*(?:=|\bIN\b)", expression, re.I)
        or re.search(rf"(?:=|\bIN\b)\s*\(*\s*{ref}", expression, re.I)
    )


def _has_identity(expression: str) -> bool:
    """True if the expression reads the asking principal's identity."""
    return bool(expression) and bool(_IDENTITY.search(expression))


def _called_with_column(expression: str, column: str) -> set[str]:
    """Functions the expression calls **passing** `column` as an argument.

    A function that never receives the tenant column cannot be constraining
    it, however much its body mentions one. Review finding I1: without this,
    a pure platform-admin bypass whose body happens to compare some tenant
    column scored as tenant-bound.
    """
    if not expression:
        return set()
    out: set[str] = set()
    col = re.escape(column)
    for match in _CALL.finditer(expression):
        name = match.group(1).lower()
        if name in _NOT_A_FUNCTION:
            continue
        # Read the argument list, balancing parentheses.
        depth, index = 0, match.end() - 1
        while index < len(expression):
            if expression[index] == "(":
                depth += 1
            elif expression[index] == ")":
                depth -= 1
                if depth == 0:
                    break
            index += 1
        args = expression[match.end():index]
        if re.search(rf'(?:{_IDENT}\.)?"?{col}"?\b', args, re.I):
            out.add(name)
    return out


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
    tenant_referencing_policies: int
    tenant_column: str | None
    flags: list[str] = field(default_factory=list)


@dataclass
class StructuralReport:
    tables: list[TableAudit]
    bypassrls_roles: list[str]
    flags: list[str] = field(default_factory=list)


#: Boolean connectives, used to split a policy expression into clauses. A
#: connective inside a subquery splits a clause it should not, which makes the
#: test stricter rather than looser -- the safe direction for a measurement
#: that would otherwise over-report protection.
_CONNECTIVE = re.compile(r"\b(?:AND|OR)\b", re.I)


def _clauses(expression: str) -> list[str]:
    return [atom for atom in _CONNECTIVE.split(expression or "") if atom.strip()]


def _is_consistency_join(clause: str, tenant_column: str,
                         tenant_columns: tuple[str, ...]) -> bool:
    """True if the clause only equates two rows' tenant columns.

    `d.workspace_id = eval_case.workspace_id` keeps a child row consistent
    with its parent. It constrains nothing about who is asking, so it must not
    count as a tenant binding however prominently the column appears.
    """
    col = re.escape(tenant_column)
    pattern = rf'(?:{_IDENT}\.)?"?{col}"?(?:\s*\)*\s*::\s*[\w ]+)?\s*\)*'
    # two separate references to a tenant column on either side of one `=`
    return bool(re.search(rf"{pattern}\s*=\s*\(*\s*{pattern}", clause, re.I))


def _tenant_referencing(expression: str, tenant_column: str,
                        bodies: dict[str, str],
                        tenant_columns: tuple[str, ...]) -> bool:
    """True if this policy's decision depends on identity AND on the tenant.

    Both halves are required, and requiring both is the correction review
    finding C1 forced. The paper's claim is semantic -- "the database is told
    which tenant is asking, and the policy uses it" -- so a predicate that
    compares the tenant column to *another row's* tenant column, as a
    parent/child consistency join does, is not a tenant binding even though
    the column appears in an equality. Measured on a real subject, the purely
    syntactic reading counted 14 such policies that constrain nothing about
    the asker.
    """
    # Per clause, not per expression. A policy is a conjunction of
    # independent tests, and a large one can contain a parent/child tenant
    # join in one clause and an identity check in another without relating
    # the tenant column to the asker at all -- which is exactly the shape of
    # the policies this correction was written for.
    if any(_binds(atom, tenant_column) and _has_identity(atom)
           and not _is_consistency_join(atom, tenant_column, tenant_columns)
           for atom in _clauses(expression)):
        return True
    # One level of indirection: the predicate may live inside a function the
    # policy calls, but only if the policy passes the tenant column to it.
    for name in _called_with_column(expression, tenant_column):
        body = bodies.get(name, "")
        if not _has_identity(body):
            continue
        for candidate in tenant_columns:
            if not _binds(body, candidate):
                continue
            if all(_is_consistency_join(atom, candidate, tenant_columns)
                   for atom in _clauses(body) if _binds(atom, candidate)):
                continue
            return True
    return False


def _function_bodies(conn) -> dict[str, str]:
    rows = conn.execute(
        "select lower(p.proname), pg_get_functiondef(p.oid) "
        "from pg_proc p join pg_namespace n on n.oid = p.pronamespace "
        "where n.nspname not in ('pg_catalog', 'information_schema')"
    ).fetchall()
    return {name: body for name, body in rows}


def audit(conn, tenant_columns: tuple[str, ...] = DEFAULT_TENANT_COLUMNS,
          resolve_functions: bool = True,
          app_roles: tuple[str, ...] | None = None) -> StructuralReport:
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
        "where c.relkind in ('r', 'p') and n.nspname = 'public' "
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
                if _tenant_referencing(expression, tenant_column, bodies,
                                       tenant_columns):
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
            tenant_referencing_policies=bound,
            tenant_column=tenant_column,
            flags=flags,
        ))

    # A superuser bypasses RLS whether or not it carries the attribute, so both
    # are reported: either one makes policies inert for that connection.
    if app_roles:
        # SPEC C1 asks for roles the application can connect as. Roles are
        # cluster-global, so listing every attribute holder mixes in other
        # databases' roles and every installation's superuser (finding I6).
        bypassrls_roles = [
            r[0] for r in conn.execute(
                "select rolname from pg_roles "
                "where (rolbypassrls or rolsuper) and rolname = any(%s) "
                "order by rolname", (list(app_roles),)).fetchall()
        ]
    else:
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
    if audited and not any(t.tenant_column for t in audited):
        # Review Focus 1 must not rest on a hardcoded column list: a subject
        # that names its tenant column something else would otherwise produce
        # an empty report that reads as clean (finding I3).
        report_flags.append(NO_TENANT_COLUMN_RECOGNISED)

    return StructuralReport(tables=audited,
                            bypassrls_roles=bypassrls_roles,
                            flags=report_flags)
