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

Non-destructiveness. The write probe runs inside a transaction that is always
rolled back, so no row, and nothing a trigger writes, survives. One effect a
rollback cannot undo is sequence advancement: `nextval` is non-transactional by
design, so a probe that fires an inserting trigger may leave a sequence higher
than it found it. That is accepted and stated rather than hidden -- it consumes
identifiers, it does not alter or expose data.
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
    policy_error: str | None = None

    @property
    def permits_cross_tenant(self) -> bool | None:
        """True if any reachable row belongs to another tenant.

        None when the policy raised: an unanswered question is not a pass.
        """
        if self.policy_error is not None or self.foreign_rows is None:
            return None
        return self.foreign_rows > 0


def probe_table(conn_factory: ConnFactory, adapter: Adapter,
                principal: Principal, table: str) -> DbVerdict:
    """Measure what the database permits `principal` on `table`."""
    tenant_column = adapter.tenant_column(table)
    try:
        with conn_factory(adapter.db_role(),
                          adapter.identity_context(principal)) as conn:
            visible = conn.execute(
                f'select count(*) from "{table}"').fetchone()[0]

            foreign = None
            if tenant_column:
                # IS DISTINCT FROM so a NULL tenant counts as foreign: a row
                # owned by nobody is certainly not owned by this principal.
                foreign = conn.execute(
                    f'select count(*) from "{table}" '
                    f'where "{tenant_column}" is distinct from %s',
                    (principal.tenant,)).fetchone()[0]

            # A no-op write: the value is unchanged, so any WITH CHECK clause
            # still passes, and rowcount reports how many rows the principal
            # could have modified. Always rolled back by the factory.
            if tenant_column:
                cur = conn.execute(
                    f'update "{table}" set "{tenant_column}" = "{tenant_column}"')
            else:
                cur = conn.execute(f'update "{table}" set id = id')
            write_reach = cur.rowcount
            conn.rollback()
    except psycopg.Error as exc:
        return DbVerdict(table=table, principal=principal, visible_rows=None,
                         foreign_rows=None, write_reach=None,
                         policy_error=str(exc).strip().splitlines()[0])

    return DbVerdict(table=table, principal=principal, visible_rows=visible,
                     foreign_rows=foreign, write_reach=write_reach)


def probe_all(conn_factory: ConnFactory, adapter: Adapter,
              principals: Sequence[Principal],
              tables: Sequence[str]) -> list[DbVerdict]:
    """Probe every (principal, table) combination."""
    return [probe_table(conn_factory, adapter, p, t)
            for p in principals for t in tables]
