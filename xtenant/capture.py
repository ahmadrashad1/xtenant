"""The request corpus (capability C4, first half).

A corpus is the set of requests a principal legitimately makes. Recording it
needs a browser, because a modern application's real traffic is produced by its
own front end; replaying it does not. The two are deliberately separate: the
recorder runs once per subject and writes JSON, and every measurement after
that is pure HTTP over that file. A measurement run therefore needs no browser,
is deterministic, and can be re-run from the committed corpus by anyone.

The Playwright recorder is exercised against a live subject in E5, not in the
unit tests -- there is nothing to record without an application running.
"""

from __future__ import annotations

import json
import pathlib
from dataclasses import asdict, dataclass, field


@dataclass(frozen=True)
class Request:
    """One request, as captured under some principal's session."""

    method: str
    path: str
    query: dict[str, str] = field(default_factory=dict)
    headers: dict[str, str] = field(default_factory=dict)
    body: str | None = None
    principal_id: str = ""
    resource: str = ""

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Request):
            return NotImplemented
        return asdict(self) == asdict(other)

    def __hash__(self) -> int:
        return hash((self.method, self.path, self.principal_id, self.resource))


#: Headers that carry a credential or a session. They are dropped from a
#: captured request, because the replay substitutes the attacker's own. Every
#: other header is kept: review finding I10 was that recording none of them
#: stripped Content-Type and Accept too, so replayed writes would come back
#: 400 or 415 and be scored as the application denying the request -- a bias
#: pointing straight at this paper's own thesis.
CREDENTIAL_HEADERS = frozenset({
    "authorization", "cookie", "set-cookie", "x-api-key", "x-auth-token",
    "x-csrf-token", "x-xsrf-token", "proxy-authorization",
})


def sanitize_headers(headers: dict[str, str],
                     drop: tuple[str, ...] = ()) -> dict[str, str]:
    """Keep every header except the ones that carry an identity."""
    banned = CREDENTIAL_HEADERS | {name.lower() for name in drop}
    return {k: v for k, v in headers.items() if k.lower() not in banned}


def save_corpus(requests: list[Request], path: str | pathlib.Path) -> None:
    """Write a corpus as indented JSON, so a reviewer can read the diff."""
    pathlib.Path(path).write_text(
        json.dumps([asdict(r) for r in requests], indent=1, sort_keys=True))


def load_corpus(path: str | pathlib.Path) -> list[Request]:
    return [Request(**row) for row in
            json.loads(pathlib.Path(path).read_text())]


def record_corpus(base_url: str, adapter, principal, resources: list[str],
                  out_path: str | pathlib.Path) -> list[Request]:
    """Drive the subject with a browser and record the requests it makes.

    Playwright is imported here, not at module scope, so that replaying a
    committed corpus never requires a browser to be installed.
    """
    from playwright.sync_api import sync_playwright  # noqa: PLC0415

    captured: list[Request] = []
    with sync_playwright() as play:
        browser = play.chromium.launch()
        context = browser.new_context(
            extra_http_headers=adapter.session_headers(principal))
        page = context.new_page()

        def on_request(request) -> None:
            url = request.url
            if not url.startswith(base_url):
                return
            tail = url[len(base_url):]
            path, _, raw_query = tail.partition("?")
            query = dict(
                part.split("=", 1) for part in raw_query.split("&") if "=" in part)
            resource = next((r for r in resources if r in path), "")
            captured.append(Request(
                method=request.method, path=path, query=query,
                headers=sanitize_headers(
                    dict(request.headers),
                    drop=tuple(adapter.session_headers(principal))),
                body=request.post_data,
                principal_id=principal.id, resource=resource))

        page.on("request", on_request)
        for resource in resources:
            page.goto(f"{base_url}/{resource}", wait_until="networkidle")
        browser.close()

    save_corpus(captured, out_path)
    return captured
