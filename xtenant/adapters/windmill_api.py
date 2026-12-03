"""Provision and seed a running windmill, through its own API.

Seeding a real subject by writing rows directly does not work: its tables have
required columns, foreign keys and path conventions that a generic
`INSERT (tenant, marker)` cannot satisfy. So the markers go in the way a user
would put them there -- through the API -- and the read-back check runs as the
owning principal, for the same reason it does everywhere else: if seeding
silently failed, the whole field study would report perfect isolation.

Two details were found only by running it. The instance rejects a `username`
field when it is configured to generate usernames itself, so workspace and
member creation must omit it. And a resource created under `u/admin/...` is
invisible to a non-admin member, because windmill scopes ownership by path --
so a marker seeded there is unreadable by its own tenant, and the verification
step catches exactly that.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

import httpx

from xtenant.capture import Request
from xtenant.markers import marker
from xtenant.principals import Principal

#: The superadmin a fresh instance creates. Only ever used to provision.
ROOT_EMAIL = "admin@windmill.dev"
ROOT_PASSWORD = "changeme"
#: Synthetic members. `.invalid` is reserved by RFC 2606 and cannot resolve.
MEMBER_PASSWORD = "xtenant-pw-1"


class BootstrapError(RuntimeError):
    """Raised when the subject could not be provisioned or verified."""


@dataclass(frozen=True)
class Seeded:
    """One marker, and exactly where and as whom to read it back."""

    tenant: str
    path: str
    marker: str
    principal_id: str


@dataclass
class Bootstrap:
    principals: list[Principal]
    tokens: dict[str, str]
    #: principal id -> the subject's own view of that member's identity
    #: (`/users/whoami`): username, groups, folders. The database probe applies
    #: exactly this, so it measures what windmill itself would set.
    identities: dict[str, dict] = field(default_factory=dict)
    markers: dict[str, list[str]] = field(default_factory=dict)
    corpus: list[Request] = field(default_factory=list)
    seeded: list[Seeded] = field(default_factory=list)


def _login(client: httpx.Client, base_url: str, email: str,
           password: str) -> str:
    response = client.post(f"{base_url}/api/auth/login",
                           json={"email": email, "password": password})
    if response.status_code != 200:
        raise BootstrapError(f"login failed for {email}: {response.status_code}")
    return response.text.strip().strip('"')


def _ok(response: httpx.Response, *allowed: int) -> bool:
    return response.status_code in allowed or response.status_code < 300


#: A member added to every workspace. Off by default, and it must stay off for
#: any measurement: such a member holds credentials for both tenants, which the
#: threat model excludes, so using one as an attacker measures a legitimate
#: access and not a breach.
#:
#: This was found the hard way. A run with this enabled produced 16 LATENT
#: findings that were **retracted**: the application answered 200 because the
#: principal really was a member of the other workspace. The condition those
#: findings appeared to show -- two tenants whose members share a username --
#: is not reachable for two distinct people, because windmill de-duplicates
#: usernames globally (alice@one and alice@two become `alice` and `alice2`).
#: The flag is kept, off, so the exclusion is visible rather than forgotten.
SHARED_EMAIL = "user-shared@example.invalid"


def bootstrap(base_url: str, tenants: tuple[str, ...] = ("t1", "t2"),
              per_tenant: int = 2, shared_member: bool = False) -> Bootstrap:
    """Create a workspace and a single-workspace member per tenant, seed
    markers each member can read, and build a request corpus.

    Idempotent: every creation tolerates "already exists", so a re-run against
    a live subject re-verifies rather than failing.
    """
    client = httpx.Client(timeout=30.0)
    root = _login(client, base_url, ROOT_EMAIL, ROOT_PASSWORD)
    root_headers = {"Authorization": f"Bearer {root}"}

    principals: list[Principal] = []
    tokens: dict[str, str] = {}
    markers: dict[str, list[str]] = {}
    corpus: list[Request] = []
    seeded: list[Seeded] = []

    for tenant in tenants:
        # The instance generates usernames, so `username` must be omitted.
        client.post(f"{base_url}/api/workspaces/create", headers=root_headers,
                    json={"id": tenant, "name": tenant})
        email = f"user-{tenant}@example.invalid"
        client.post(f"{base_url}/api/users/create", headers=root_headers,
                    json={"email": email, "password": MEMBER_PASSWORD,
                          "super_admin": False, "name": tenant})
        client.post(f"{base_url}/api/w/{tenant}/workspaces/add_user",
                    headers=root_headers,
                    json={"email": email, "is_admin": False,
                          "operator": False})

        listing = client.get(f"{base_url}/api/w/{tenant}/users/list",
                             headers=root_headers)
        if listing.status_code != 200:
            raise BootstrapError(
                f"cannot list members of {tenant}: {listing.status_code}")
        username = next((row["username"] for row in json.loads(listing.text)
                         if row["email"] == email), None)
        if username is None:
            raise BootstrapError(f"{email} is not a member of {tenant}")

        principal = Principal(id=f"windmill-{tenant}", tenant=tenant,
                              role="developer", user=username)
        principals.append(principal)
        tokens[principal.id] = _login(client, base_url, email, MEMBER_PASSWORD)

        # Seeded under the member's own path, because windmill scopes
        # ownership by path: a marker under u/admin is unreadable by them.
        values = []
        for index in range(1, per_tenant + 1):
            value = marker(tenant, "resource", index)
            path = f"u/{username}/probe{index}"
            client.post(f"{base_url}/api/w/{tenant}/resources/create",
                        headers=root_headers,
                        json={"path": path, "value": {"marker": value},
                              "resource_type": "state"})
            values.append(value)
            seeded.append(Seeded(tenant, path, value, principal.id))
            corpus.append(Request(
                method="GET",
                path=f"/api/w/{tenant}/resources/get_value/{path}",
                principal_id=principal.id, resource="resource"))
        markers[tenant] = values

        corpus.append(Request(
            method="GET", path=f"/api/w/{tenant}/resources/list",
            principal_id=principal.id, resource="resource"))

    if shared_member:
        _add_shared_member(client, base_url, root_headers, tenants,
                           principals, tokens, markers, corpus, seeded)

    _verify_readable(client, base_url, tokens, seeded)

    identities: dict[str, dict] = {}
    for principal in principals:
        headers = {"Authorization": f"Bearer {tokens[principal.id]}"}
        view = client.get(
            f"{base_url}/api/w/{principal.tenant}/users/whoami", headers=headers)
        if view.status_code != 200:
            raise BootstrapError(
                f"cannot read {principal.id}'s identity: {view.status_code}")
        identities[principal.id] = json.loads(view.text)

        # The endpoints that the finding concerns: folders and membership.
        for path, resource in (("folders/list", "folder"),
                               ("users/list", "usr_to_group")):
            corpus.append(Request(
                method="GET", path=f"/api/w/{principal.tenant}/{path}",
                principal_id=principal.id, resource=resource))

    return Bootstrap(principals=principals, tokens=tokens, markers=markers,
                     corpus=corpus, seeded=seeded, identities=identities)


def _verify_readable(client: httpx.Client, base_url: str,
                     tokens: dict[str, str], seeded: list[Seeded]) -> None:
    """Every marker must be readable by its own tenant before measuring.

    Each record carries the path it was written to and the principal that owns
    it, so this fetches exactly what it wrote. An earlier version rebuilt the
    path from the marker's position in a list, which broke the moment a second
    kind of marker was added -- and failed closed, which is how it was found.
    """
    unreadable: list[str] = []
    for record in seeded:
        headers = {"Authorization": f"Bearer {tokens[record.principal_id]}"}
        response = client.get(
            f"{base_url}/api/w/{record.tenant}/resources/get_value/"
            f"{record.path}", headers=headers)
        if record.marker not in (response.text or ""):
            unreadable.append(f"{record.tenant}:{record.path}")
    if unreadable:
        raise BootstrapError(
            f"{len(unreadable)} of {len(seeded)} markers not readable by their "
            f"own tenant: {', '.join(unreadable[:3])}")


def _add_shared_member(client: httpx.Client, base_url: str,
                       root_headers: dict[str, str],
                       tenants: tuple[str, ...],
                       principals: list[Principal], tokens: dict[str, str],
                       markers: dict[str, list[str]],
                       corpus: list[Request],
                       seeded: list[Seeded]) -> None:
    """Add one member to every workspace, under one shared username.

    This is the condition the measurement turns on. windmill's policies carry
    `session.user` and no workspace, so they separate workspaces only while
    usernames differ. The same email in two workspaces produces the same
    generated username, and the separation disappears.
    """
    client.post(f"{base_url}/api/users/create", headers=root_headers,
                json={"email": SHARED_EMAIL, "password": MEMBER_PASSWORD,
                      "super_admin": False, "name": "shared"})
    token = None
    for tenant in tenants:
        client.post(f"{base_url}/api/w/{tenant}/workspaces/add_user",
                    headers=root_headers,
                    json={"email": SHARED_EMAIL, "is_admin": False,
                          "operator": False})
        listing = client.get(f"{base_url}/api/w/{tenant}/users/list",
                             headers=root_headers)
        username = next((row["username"] for row in json.loads(listing.text)
                         if row["email"] == SHARED_EMAIL), None)
        if username is None:
            raise BootstrapError(f"shared member not in {tenant}")

        value = marker(tenant, "shared", 1)
        path = f"u/{username}/shared1"
        client.post(f"{base_url}/api/w/{tenant}/resources/create",
                    headers=root_headers,
                    json={"path": path, "value": {"marker": value},
                          "resource_type": "state"})
        markers.setdefault(tenant, []).append(value)

        principal = Principal(id=f"windmill-shared-{tenant}", tenant=tenant,
                              role="developer", user=username)
        principals.append(principal)
        if token is None:
            token = _login(client, base_url, SHARED_EMAIL, MEMBER_PASSWORD)
        tokens[principal.id] = token
        seeded.append(Seeded(tenant, path, value, principal.id))
        corpus.append(Request(
            method="GET",
            path=f"/api/w/{tenant}/resources/get_value/{path}",
            principal_id=principal.id, resource="resource"))
