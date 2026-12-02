"""What the instrument needs to know about a subject system.

An adapter is the only subject-specific code. Everything else -- the probes,
the oracle, the report -- works against this protocol, so adding a subject
means writing one class and no changes anywhere else.

The two methods that matter are `db_role` and `identity_context`: together
they say how a principal's identity reaches the database. That is the whole
difference between measuring what the application permits and measuring what
the database permits, and it is subject-specific because every system wires it
differently -- Subject A through a JWT claim, windmill through session variables.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from xtenant.principals import Principal


@runtime_checkable
class Adapter(Protocol):
    """A subject system the instrument can measure."""

    name: str

    def db_role(self) -> str:
        """The database role the application connects as."""

    def identity_context(self, principal: Principal) -> dict[str, str]:
        """Settings that carry this principal's identity into the database.

        Keys are Postgres settings applied with `set_config`. An empty mapping
        means the database is told nothing about who is asking, which is itself
        a finding: no policy can reference an identity it never receives.
        """

    def tenant_column(self, table: str) -> str | None:
        """The column naming the owning tenant, or None if the table has none."""

    def tenant_column_candidates(self) -> tuple[str, ...]:
        """Column names that may name a tenant in this subject's schema.

        The structural audit needs candidates, not a per-table answer, and no
        fixed list covers every subject: one measured system names the column
        `org_id`, which is in none of the audit's defaults. A subject that does
        not say so would be audited as having no tenant boundary at all.
        """

    def session_headers(self, principal: Principal) -> dict[str, str]:
        """HTTP headers that authenticate this principal to the application."""

    def resources(self) -> list[str]:
        """Tables, or endpoint-backing relations, that hold tenant-owned data."""
