"""Adapter for Django-CRM, an open-source multi-tenant CRM.

This subject matters because it is the only one measured so far that forces
row-level security, and because two of its design choices exercise cases the
instrument was corrected for:

Its tenant predicate is cast-rendered --
`org_id::text = (select NULLIF(current_setting('app.current_org', true), ''))`
-- so before the cast correction the audit would have scored it zero
tenant-referencing policies. It is an independent check that the correction was
not merely fitted to the first subject.

Its tenant context is set with `set_config(..., false)`, session-scoped, on a
psycopg connection pool. The project knows: a comment beside the pool settings
calls the adjacent key "load-bearing for tenant isolation, not a tidy-up", and
says removing it "turns pooling into a cross-tenant data leak". That is seeded
fault F5 as a deliberate production design, which makes F5 a documented pattern
rather than a hypothesis.

Its tenant column is `org_id`, which is in none of the audit's default
candidates, so this adapter declares it.
"""

from __future__ import annotations

from xtenant.principals import Principal

#: The setting the policies read.
CONTEXT_VARIABLE = "app.current_org"

#: Org-scoped tables, named as the database names them.
TENANT_TABLES = (
    "leads_lead", "contacts_contact", "cases_case", "invoices_invoice",
    "interactions_interaction", "common_org", "webforms_webform",
    "webhooks_webhookendpoint", "automation_rule",
)


class DjangoCrmAdapter:
    name = "djangocrm"

    def db_role(self) -> str:
        # The deployment guide's non-superuser application role.
        return "crm_app"

    def identity_context(self, principal: Principal) -> dict[str, str]:
        return {CONTEXT_VARIABLE: principal.tenant}

    def tenant_column(self, table: str) -> str | None:
        return "org_id" if table in TENANT_TABLES else None

    def tenant_column_candidates(self) -> tuple[str, ...]:
        return ("org_id",)

    def session_headers(self, principal: Principal) -> dict[str, str]:
        return {"Authorization": f"Bearer {{token:{principal.id}}}"}

    def resources(self) -> list[str]:
        return list(TENANT_TABLES)
