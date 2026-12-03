#!/usr/bin/env python3
"""Baseline E7: an access-control replay tool (OWASP ZAP) against the field corpus.

Method, chosen to match what an access-control replay tool does:
  1. Every corpus request is first sent through ZAP's proxy as the owning member,
     giving the owner's original response.
  2. The same request is sent through ZAP as a member of the OTHER workspace.
  3. ZAP's decision uses the rule Autorize applies: the request is "bypassed"
     when the other member gets a successful response with the same status and a
     body of similar length as the owner's. Otherwise it is "enforced".
  4. Independently, we record whether the other member's response contains the
     owner's seeded markers. That is our ground truth for a leak, reported
     alongside ZAP's decision, not in place of it.

ZAP sees only HTTP. It has no access to the database, so it cannot observe the
database-layer exposure this study measures; that is what E7 tests.
"""

from __future__ import annotations

import csv
import pathlib
import sys

import httpx

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from xtenant.adapters.windmill import WindmillAdapter  # noqa: E402

BASE = "http://127.0.0.1:58000"
ZAP = "http://127.0.0.1:8090"
OUT = ROOT / "results" / "E7-zap-windmill.csv"
HEADER = ["resource", "owner", "attacker", "owner_status", "replay_status",
          "autorize_bypassed", "marker_leaked", "zap_messages_after"]


def zap_messages() -> int:
    return int(httpx.get(f"{ZAP}/JSON/core/view/numberOfMessages/",
                         timeout=10).json()["numberOfMessages"])


def send(client: httpx.Client, request, token: str) -> httpx.Response:
    return client.request(request.method, f"{BASE}{request.path}",
                          params=request.query or None,
                          headers={"Authorization": f"Bearer {token}"},
                          content=request.body)


def autorize_bypassed(owner: httpx.Response, replay: httpx.Response) -> bool:
    if replay.status_code >= 400 or replay.status_code != owner.status_code:
        return False
    a, b = len(owner.content), len(replay.content)
    return a > 0 and abs(a - b) <= 0.1 * a


def main() -> int:
    adapter = WindmillAdapter()
    boot = adapter.bootstrap(BASE)
    by_id = {p.id: p for p in boot.principals}
    # The proxied client: every request passes through ZAP and is recorded there.
    client = httpx.Client(proxy=ZAP, timeout=30.0)

    rows = []
    for request in boot.corpus:
        owner = by_id[request.principal_id]
        owner_resp = send(client, request, boot.tokens[owner.id])
        for attacker in boot.principals:
            if attacker.tenant == owner.tenant:
                continue
            before = zap_messages()
            replay = send(client, request, boot.tokens[attacker.id])
            after = zap_messages()
            leaked = any(m in replay.text for m in
                         boot.markers.get(owner.tenant, []))
            rows.append({
                "resource": request.resource, "owner": owner.id,
                "attacker": attacker.id,
                "owner_status": owner_resp.status_code,
                "replay_status": replay.status_code,
                "autorize_bypassed": autorize_bypassed(owner_resp, replay),
                "marker_leaked": leaked,
                "zap_messages_after": after - before + 1,
            })

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=HEADER)
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {OUT} ({len(rows)} replays); ZAP recorded "
          f"{zap_messages()} messages in total")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
