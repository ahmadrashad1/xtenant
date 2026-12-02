"""The four-cell oracle (capability C5).

Each layer either permits a cross-tenant request or denies it, giving four
outcomes. Three are already understood by the literature; one is not:

    app deny  / db deny    DEFENDED        both layers hold
    app deny  / db PERMIT  LATENT          nothing observable goes wrong, and
                                           one missing application check is all
                                           that stands between the tenants
    app PERMIT/ db deny    BROKEN_FEATURE  the feature fails; the usual fix is
                                           a privileged connection, which turns
                                           this cell into LATENT
    app PERMIT/ db PERMIT  BREACH          confirmed cross-tenant access

LATENT is why this work needs the database. An HTTP-level tool sees a refusal
and records a pass, because from outside nothing is wrong -- and nothing is,
until the day the application's check moves, is refactored, or is bypassed by a
background job that connects with more privilege.

The two layers are measured independently and joined on (resource, principal
pair). There is no log or timestamp correlation anywhere: a request is never
matched to the SQL it happened to cause, because that correlation is exactly
the fragile part, and nothing here needs it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

DEFENDED = "DEFENDED"
LATENT = "LATENT"
BROKEN_FEATURE = "BROKEN_FEATURE"
BREACH = "BREACH"

VERDICTS = (DEFENDED, LATENT, BROKEN_FEATURE, BREACH)

_CELLS = {
    (False, False): DEFENDED,
    (False, True): LATENT,
    (True, False): BROKEN_FEATURE,
    (True, True): BREACH,
}


@dataclass
class Finding:
    """One verdict about one resource for one ordered principal pair."""

    resource: str
    pair: Any
    verdict: str
    app_evidence: Any
    db_evidence: Any
    approximate: bool = False


def classify(app_permits: bool, db_permits: bool) -> str:
    """Assign the verdict class for one cell of the oracle."""
    return _CELLS[(bool(app_permits), bool(db_permits))]


def join(app_results: Iterable[Any], db_results: Iterable[Any],
         allow_approximate: bool = False) -> list[Finding]:
    """Join the two layers' measurements into findings.

    `app_results` expose `.resource`, `.pair` and `.permitted`; `db_results`
    expose `.table`, `.principal` and `.permits_cross_tenant`, which is how
    `DbVerdict` and `ReplayResult` are shaped. Duck-typed rather than imported
    because the oracle is specified before the replay engine exists
    (ruling PF-4).

    A database result whose policy raised yields no finding: an unanswered
    question is not evidence either way, and silently treating it as "denied"
    would turn a crash into a clean bill of health.

    The database verdict says that a principal reaches *some* other tenant, not
    which one. With exactly two tenants those are the same statement. With
    three or more they are not, so this refuses to guess unless the caller
    accepts the approximation, and every finding it then returns is marked
    `approximate` (ruling T6-1).
    """
    app_list = list(app_results)
    db_list = list(db_results)

    tenants = {p.pair.attacker.tenant for p in app_list} | {
        p.pair.victim.tenant for p in app_list}
    if len(tenants) > 2 and not allow_approximate:
        raise ValueError(
            "cannot attribute a database verdict across three or more tenants: "
            "pass allow_approximate=True to accept an over-approximation")
    approximate = len(tenants) > 2

    by_key = {}
    for verdict in db_list:
        if getattr(verdict, "policy_error", None) is not None:
            continue
        if verdict.permits_cross_tenant is None:
            continue
        by_key[(verdict.table, verdict.principal)] = verdict

    findings: list[Finding] = []
    for result in app_list:
        verdict = by_key.get((result.resource, result.pair.attacker))
        if verdict is None:
            continue
        findings.append(Finding(
            resource=result.resource,
            pair=result.pair,
            verdict=classify(result.permitted, verdict.permits_cross_tenant),
            app_evidence=result,
            db_evidence=verdict,
            approximate=approximate,
        ))
    return findings
