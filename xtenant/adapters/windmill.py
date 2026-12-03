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
    "completed_job", "v2_job", "capture", "http_trigger", "usr_to_group",
)


class WindmillAdapter:
    name = "windmill"

    def __init__(self, tokens: dict[str, str] | None = None,
                 identities: dict[str, dict] | None = None) -> None:
        #: principal id -> bearer token, filled in by `bootstrap`.
        self.tokens = dict(tokens or {})
        #: principal id -> the subject's own identity view, from `whoami`.
        self.identities = dict(identities or {})

    def bootstrap(self, base_url: str):
        """Provision, seed and build a corpus through the subject's own API."""
        from xtenant.adapters.windmill_api import bootstrap  # noqa: PLC0415

        result = bootstrap(base_url)
        self.tokens.update(result.tokens)
        self.identities.update(result.identities)
        return result

    def db_role(self) -> str:
        return "windmill_user"

    def identity_context(self, principal: Principal) -> dict[str, str]:
        """The settings windmill's own `set_session_context` would set.

        Built from the member's `whoami`, which is windmill's view of the
        member. Every workspace member is in the group `all`, so `session.groups`
        is `all` and `session.pgroups` is `g/all` -- the values the live
        function sets, not invented ones. Refusing an unknown principal is
        deliberate: a default identity would measure a different user.
        """
        view = self.identities.get(principal.id)
        if view is None:
            raise KeyError(
                f"no identity for {principal.id}; call bootstrap() first")
        groups = view.get("groups", [])
        return {
            "session.user": view["username"],
            "session.groups": ",".join(groups),
            "session.pgroups": ",".join(f"g/{g}" for g in groups),
            "session.folders_read": ",".join(view.get("folders_read", [])),
            # `whoami` does not expose folders_write; no member in this
            # deployment has write-folder grants, which is why it is empty.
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
