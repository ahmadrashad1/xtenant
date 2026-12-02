"""Seed a subject with per-tenant markers, and prove they landed (C2).

The leak oracle looks for a victim's marker in a response. If seeding silently
failed, there would be no marker to find, the replay would report that the
application denied everything, and the measurement would read as perfect
isolation. That failure is invisible unless it is checked for, so this writes
each marker and then reads it back **as its owning principal** before any
measurement runs.

Writes go in as the table owner and are committed, because the markers must
outlive this function. Read-back goes through the application's own database
role with the owner's identity applied, which is the same path the application
takes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Sequence

from xtenant.markers import marker
from xtenant.principals import Principal


class SeedError(RuntimeError):
    """Raised when seeding cannot be shown to have worked."""


@dataclass
class SeedReport:
    records_written: int
    verified: int
    unreadable: list[str] = field(default_factory=list)


def seed_subject(conn_factory, adapter, principals: Sequence[Principal],
                 tables: Sequence[str] | None = None,
                 tenants: Sequence[str] | None = None,
                 per_table: int = 2, owner_role: str = "") -> SeedReport:
    """Write one marker per (tenant, table, index) and verify each is readable."""
    tables = tuple(tables if tables is not None else adapter.resources())
    by_tenant = {p.tenant: p for p in principals}
    tenants = tuple(tenants if tenants is not None else by_tenant)

    missing = [t for t in tenants if t not in by_tenant]
    if missing:
        raise SeedError(f"no principal for tenant(s): {', '.join(missing)}")

    wanted: list[tuple[str, str, str]] = [
        (tenant, table, marker(tenant, table, index))
        for tenant in tenants for table in tables
        for index in range(1, per_table + 1)
    ]

    with conn_factory(owner_role, {}) as conn:
        for tenant, table, value in wanted:
            column = adapter.tenant_column(table) or "tenant_id"
            conn.execute(
                f'insert into "{table}" ("{column}", marker) values (%s, %s) '
                f'on conflict do nothing', (tenant, value))
        conn.commit()

    unreadable: list[str] = []
    for tenant, table, value in wanted:
        principal = by_tenant[tenant]
        with conn_factory(adapter.db_role(),
                          adapter.identity_context(principal)) as conn:
            found = conn.execute(
                f'select 1 from "{table}" where marker = %s', (value,)).fetchone()
        if found is None:
            unreadable.append(f"{table}:{value}")

    if unreadable:
        raise SeedError(
            f"{len(unreadable)} of {len(wanted)} markers not readable by their "
            f"own tenant: {', '.join(unreadable[:3])}")

    return SeedReport(records_written=len(wanted), verified=len(wanted),
                      unreadable=[])
