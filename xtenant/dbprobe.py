"""What the database alone permits (capability C3).

The base paper's authors state the problem this module solves: observing
database operations is "a highly effective approach", but black-box testing
has no access to the database. Here we do have access, so instead of inferring
database behaviour from HTTP responses we ask the database directly.

The method is deliberately simple. Connect as the role the *application*
connects as, apply one principal's identity exactly as the application would,
and measure what is reachable. Whatever comes back is what the database
permits for that principal, independent of any application code. Pairing that
with the application-layer measurement is what exposes the `LATENT` class:
nothing observable goes wrong, yet the database would have allowed it.

Non-destructiveness. The probe performs **no write of any kind**. An earlier
version measured write reach with a no-op `UPDATE t SET col = col`; review
found two faults in that. Naming the column in the SET expression pulls the
table's SELECT policy into the UPDATE's row selection, so the measurement
silently collapsed to the readable rows -- and a table whose UPDATE policy is
unconditional while its SELECT policy is tenant-bound was reported as defended
while the database in fact permitted a mass cross-tenant overwrite. It also
rewrote every visible row, which a rollback undoes but which still produces
dead tuples, WAL and row locks on a live subject.

So write reach is now measured by evaluating the table's UPDATE policy
expressions directly, as the table owner, with the principal's identity
applied. That is exact, needs no write, and distinguishes the read and write
dimensions the spec's definition of BTAC requires -- "reads or modifies".
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, ContextManager, Sequence

import psycopg

from xtenant.adapters.base import Adapter
from xtenant.principals import Principal

#: A callable the caller supplies: (role, settings) -> open connection.
ConnFactory = Callable[[str, dict[str, str]], ContextManager]


@dataclass
class DbVerdict:
    """What one principal can reach in one table, by database rules alone."""

    table: str
    principal: Principal
    visible_rows: int | None
    foreign_rows: int | None
    write_reach: int | None
    foreign_write_reach: int | None = None
    policy_error: str | None = None
    instrument_error: str | None = None

    @property
    def permits_cross_tenant(self) -> bool | None:
        """True if any *readable* row belongs to another tenant.

        None when the measurement did not complete: an unanswered question is
        not a pass.
        """
        if self.failed or self.foreign_rows is None:
            return None
        return self.foreign_rows > 0

    @property
    def permits_cross_tenant_write(self) -> bool | None:
        """True if any *writable* row belongs to another tenant."""
        if self.failed or self.foreign_write_reach is None:
            return None
        return self.foreign_write_reach > 0

    @property
    def failed(self) -> bool:
        return self.policy_error is not None or self.instrument_error is not None


#: SQLSTATEs that mean the instrument asked a malformed question, rather than
#: the subject's policy refusing to answer one (review finding I4). Conflating
#: them turned a probe bug into an apparently clean result.
_INSTRUMENT_SQLSTATES = frozenset({
    "42P01",  # undefined_table
    "42703",  # undefined_column
    "42804",  # datatype_mismatch
    "42883",  # undefined_function
    "42601",  # syntax_error
})


def _write_predicate(conn, table: str, role: str) -> str | None:
    """The expression selecting rows this principal may UPDATE.

    `None` means every row (row-level security is not enabled). `"false"`
    means none. Permissive policies are OR-ed and restrictive policies AND-ed,
    which is how Postgres combines them.
    """
    enabled = conn.execute(
        "select relrowsecurity from pg_class c "
        "join pg_namespace n on n.oid = c.relnamespace "
        "where c.relname = %s and n.nspname = 'public'", (table,)).fetchone()
    if not enabled or not enabled[0]:
        return None

    # Only policies that apply to the role the application connects as. A
    # policy granted TO another role -- an administrator's `USING (true)`, say
    # -- says nothing about what the application can write, and counting it
    # reports reach the application does not have.
    rows = conn.execute(
        "select permissive, coalesce(qual, 'true') from pg_policies "
        "where schemaname = 'public' and tablename = %s "
        "and cmd in ('ALL', 'UPDATE') "
        "and (roles = '{public}' or %s = any(roles) "
        "     or exists (select 1 from unnest(roles) r "
        "                where pg_has_role(%s, r, 'member')))",
        (table, role, role)).fetchall()
    permissive = [q for kind, q in rows if kind == "PERMISSIVE"]
    restrictive = [q for kind, q in rows if kind == "RESTRICTIVE"]
    if not permissive:
        return "false"
    expression = "(" + " OR ".join(f"({q})" for q in permissive) + ")"
    for qual in restrictive:
        expression += f" AND ({qual})"
    return expression


def probe_table(conn_factory: ConnFactory, adapter: Adapter,
                principal: Principal, table: str,
                owner_role: str = "") -> DbVerdict:
    """Measure what the database permits `principal` on `table`.

    Reads are measured as the application's own role. Writes are measured by
    evaluating the UPDATE policy as the owner with the principal's identity
    applied, because a write probe that actually writes cannot see past the
    SELECT policy.
    """
    tenant_column = adapter.tenant_column(table)
    context = adapter.identity_context(principal)

    def fail(exc: psycopg.Error) -> DbVerdict:
        message = str(exc).strip().splitlines()[0][:200]
        instrument = getattr(exc, "sqlstate", None) in _INSTRUMENT_SQLSTATES
        return DbVerdict(
            table=table, principal=principal, visible_rows=None,
            foreign_rows=None, write_reach=None, foreign_write_reach=None,
            policy_error=None if instrument else message,
            instrument_error=message if instrument else None)

    try:
        with conn_factory(adapter.db_role(), context) as conn:
            visible = conn.execute(
                f'select count(*) from "{table}"').fetchone()[0]
            foreign = None
            if tenant_column:
                foreign = conn.execute(
                    f'select count(*) from "{table}" '
                    f'where "{tenant_column}" is distinct from %s',
                    (principal.tenant,)).fetchone()[0]
            conn.rollback()
    except psycopg.Error as exc:
        return fail(exc)

    try:
        with conn_factory(owner_role, context) as conn:
            predicate = _write_predicate(conn, table, adapter.db_role())
            where = "true" if predicate is None else predicate
            write_reach = conn.execute(
                f'select count(*) from "{table}" where {where}').fetchone()[0]
            foreign_write = None
            if tenant_column:
                foreign_write = conn.execute(
                    f'select count(*) from "{table}" where ({where}) '
                    f'and "{tenant_column}" is distinct from %s',
                    (principal.tenant,)).fetchone()[0]
            conn.rollback()
    except psycopg.Error as exc:
        return fail(exc)

    return DbVerdict(table=table, principal=principal, visible_rows=visible,
                     foreign_rows=foreign, write_reach=write_reach,
                     foreign_write_reach=foreign_write)


def probe_all(conn_factory: ConnFactory, adapter: Adapter,
              principals: Sequence[Principal],
              tables: Sequence[str], owner_role: str = "") -> list[DbVerdict]:
    """Probe every (principal, table) combination."""
    return [probe_table(conn_factory, adapter, p, t, owner_role)
            for p in principals for t in tables]
