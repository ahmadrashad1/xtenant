"""Adapter for windmill, an open-source workspace-based automation platform.

Its policies key on user, group and folder, read from session settings. No
setting carries the workspace: across all 737 up-migrations the complete set is
`session.user`, `session.groups`, `session.pgroups`, `session.folders_read`,
`session.folders_write` and `session.is_admin`. The database is therefore never
told which workspace is asking, so its RLS enforces ownership within a
workspace and cannot enforce the workspace boundary itself.

`identity_context` reflects that exactly, and a test asserts the absence, so
the finding cannot quietly rot if this file is edited later.
"""

from __future__ import annotations

from xtenant.principals import Principal

TENANT_TABLES = (
    "script", "flow", "resource", "variable", "schedule", "app", "folder",
    "completed_job", "v2_job", "capture", "http_trigger",
)


class WindmillAdapter:
    name = "windmill"

    def __init__(self, tokens: dict[str, str] | None = None) -> None:
        #: principal id -> bearer token, filled in by `bootstrap`.
        self.tokens = dict(tokens or {})

    def bootstrap(self, base_url: str):
        """Provision, seed and build a corpus through the subject's own API."""
        from xtenant.adapters.windmill_api import bootstrap  # noqa: PLC0415

        result = bootstrap(base_url)
        self.tokens.update(result.tokens)
        return result

    def db_role(self) -> str:
        return "windmill_user"

    def identity_context(self, principal: Principal) -> dict[str, str]:
        groups = f"g/{principal.role}"
        return {
            "session.user": principal.user,
            "session.groups": groups,
            "session.pgroups": groups,
            "session.folders_read": "",
            "session.folders_write": "",
        }

    def tenant_column(self, table: str) -> str | None:
        return "workspace_id" if table in TENANT_TABLES else None

    def tenant_column_candidates(self) -> tuple[str, ...]:
        return ("workspace_id",)

    def session_headers(self, principal: Principal) -> dict[str, str]:
        token = self.tokens.get(principal.id)
        if token is None:
            # Never silently send an unauthenticated request: it would come
            # back 401 and be recorded as the application denying access.
            raise KeyError(
                f"no token for {principal.id}; call bootstrap() first")
        return {"Authorization": f"Bearer {token}"}

    def resources(self) -> list[str]:
        return list(TENANT_TABLES)
