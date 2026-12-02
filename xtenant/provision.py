"""Build the principal lattice for a subject (capability C2).

Two tenants is the minimum that makes the tenant axis measurable, and -- per
ruling T6-1 -- the maximum at which a database verdict can be attributed to a
specific victim without approximation. Roles within a tenant give the vertical
axis, and the platform operator is included because its cross-tenant reach is
something the study measures rather than treats as a breach.
"""

from __future__ import annotations

from xtenant.principals import Principal

#: Least privilege first, so a lattice truncated by `roles_per_tenant` keeps
#: the least-privileged role rather than only the administrator.
ROLE_LADDER = ("viewer", "agent", "admin")


def provision(adapter, tenants: int = 2, roles_per_tenant: int = 3,
              operator: bool = True) -> list[Principal]:
    """Every principal the instrument will act as, for one subject."""
    if tenants < 2:
        raise ValueError("the tenant axis needs at least two tenants")
    if not 1 <= roles_per_tenant <= len(ROLE_LADDER):
        raise ValueError(f"roles_per_tenant must be 1..{len(ROLE_LADDER)}")

    principals = [
        Principal(id=f"{adapter.name}-t{t}-{role}",
                  tenant=f"t{t}",
                  role=role,
                  user=f"user-t{t}-{role}")
        for t in range(1, tenants + 1)
        for role in ROLE_LADDER[:roles_per_tenant]
    ]

    if operator:
        # The platform operator belongs to no tenant: `*` makes every pair
        # involving it cross-tenant, which is what it is.
        principals.append(Principal(
            id=f"{adapter.name}-operator", tenant="*",
            role="platform_admin", user="platform-operator",
            session_kind="service"))

    return principals
