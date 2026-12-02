"""Adapter for Subject A, a commercial multi-tenant CRM (Supabase/PostgREST).

Identity reaches the database as a JWT claim: policies call `auth.uid()`,
which reads `request.jwt.claims`. The tenant predicate is not in the policy
text -- it is inside `is_member_of(organization_id)`, a SECURITY DEFINER
function -- so this subject is the reason the structural audit resolves
function bodies.
"""

from __future__ import annotations

import json

from xtenant.principals import Principal

#: Tables holding tenant-owned business data. Names only; no customer data.
TENANT_TABLES = (
    "leads", "call_activities", "campaigns", "meetings", "custom_fields",
    "lead_import_batches", "audit_log", "usage_ledger",
)


class CrmAAdapter:
    name = "crm_a"

    def db_role(self) -> str:
        return "authenticated"

    def identity_context(self, principal: Principal) -> dict[str, str]:
        return {
            "request.jwt.claims": json.dumps(
                {"sub": principal.user, "role": "authenticated"},
                separators=(",", ":"), sort_keys=True,
            )
        }

    def tenant_column(self, table: str) -> str | None:
        return "organization_id" if table in TENANT_TABLES else None

    def tenant_column_candidates(self) -> tuple[str, ...]:
        return ("organization_id",)

    def session_headers(self, principal: Principal) -> dict[str, str]:
        # The bearer token is minted per principal by the provisioning step;
        # the principal id is the lookup key, never a credential itself.
        return {"Authorization": f"Bearer {{token:{principal.id}}}"}

    def resources(self) -> list[str]:
        return list(TENANT_TABLES)
