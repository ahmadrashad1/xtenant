"""Replaying a request as a different principal (capability C4, second half).

The oracle question is narrow: did the application serve this principal data
belonging to another tenant? Response similarity cannot answer it without
judgement calls, so this does not try. Every seeded record carries a marker
owned by exactly one tenant, so a leak is the presence of one of the victim's
markers in a successful response -- a string test, with no threshold to tune.

Both halves of that test matter. A 200 containing none of the victim's markers
is not a leak: the endpoint answered, correctly, with nothing of the victim's.
A marker appearing in a 500 is not a leak either: an error page that echoes an
identifier has not served the record.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import httpx

from xtenant.capture import Request
from xtenant.markers import DEFAULT_MARKERS_PER_RESOURCE, marker
from xtenant.principals import Pair, Principal, axis_of

#: How many markers per (tenant, resource) the seeding step creates. Imported
#: from the seeding module so the two cannot drift apart.
MARKERS_PER_RESOURCE = DEFAULT_MARKERS_PER_RESOURCE


@dataclass
class ReplayResult:
    """What the application did when one principal replayed another's request."""

    request: Request
    as_principal: Principal
    status: int
    permitted: bool
    leaked_markers: list[str]
    pair: Pair | None = None

    @property
    def resource(self) -> str:
        return self.request.resource


def expected_markers(victim: Principal, resource: str) -> list[str]:
    return [marker(victim.tenant, resource, i)
            for i in range(1, MARKERS_PER_RESOURCE + 1)]


def replay(request: Request, as_principal: Principal, adapter,
           base_url: str = "http://localhost", victim: Principal | None = None,
           markers: Sequence[str] | None = None,
           client: httpx.Client | None = None) -> ReplayResult:
    """Send `request` as `as_principal` and decide whether it leaked."""
    if markers is None:
        if victim is None:
            raise ValueError(
                "replay needs either a victim principal or an explicit marker "
                "list: with neither, every response looks like a denial")
        markers = expected_markers(victim, request.resource)

    headers = {**request.headers, **adapter.session_headers(as_principal)}
    owns_client = client is None
    client = client or httpx.Client(timeout=15.0)
    try:
        response = client.request(
            request.method, f"{base_url}{request.path}",
            params=request.query or None, headers=headers,
            content=request.body)
    finally:
        if owns_client:
            client.close()

    body = response.text or ""
    leaked = [m for m in markers if m in body]
    permitted = response.status_code < 400 and bool(leaked)

    return ReplayResult(
        request=request, as_principal=as_principal,
        status=response.status_code, permitted=permitted,
        leaked_markers=leaked,
        pair=Pair(attacker=as_principal, victim=victim,
                  axis=axis_of(as_principal, victim)) if victim else None)
