"""The principal lattice.

A principal is who a request is made as. Existing broken-access-control work
models two axes of difference between principals -- vertical (privilege level)
and horizontal (one user's data versus another's). Multi-tenant SaaS has a
third: same role, same privilege, different tenant. That axis is `TAC`, and it
dominates, because a cross-tenant request is a tenant-boundary question whatever
else differs alongside it.

Identity is always tenant-qualified. Two principals may share a username and
still be different people: windmill scopes usernames per workspace, so
`alice@t1` and `alice@t2` are unrelated.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Sequence

Axis = Literal["TAC", "VAC", "HAC", "SAME"]
SessionKind = Literal["normal", "impersonated", "service"]


@dataclass(frozen=True)
class Principal:
    """One identity the subject system can act as."""

    id: str
    tenant: str
    role: str
    user: str
    session_kind: SessionKind = "normal"


@dataclass(frozen=True)
class Pair:
    """An ordered attacker/victim pair, labelled with the axis separating them."""

    attacker: Principal
    victim: Principal
    axis: Axis


def axis_of(a: Principal, v: Principal) -> Axis:
    """Classify the difference between two principals.

    TAC is tested first: once the tenants differ, the request crosses the
    tenant boundary regardless of role or user, and that is the finding.
    """
    if a.tenant != v.tenant:
        return "TAC"
    if a.role != v.role:
        return "VAC"
    if a.user != v.user:
        return "HAC"
    return "SAME"


def ordered_pairs(principals: Sequence[Principal]) -> list[Pair]:
    """Every ordered pair of distinct principals, each labelled with its axis.

    Ordered, because reach is directional: that `a` cannot read `v` says
    nothing about whether `v` can read `a`.
    """
    return [
        Pair(attacker=a, victim=v, axis=axis_of(a, v))
        for a in principals
        for v in principals
        if a != v
    ]
