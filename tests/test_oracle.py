"""Task 6: the four-cell oracle joining the two enforcement layers."""

from dataclasses import dataclass

import pytest
from support import P_T1, P_T2

from xtenant.oracle import BREACH, DEFENDED, LATENT, classify, join
from xtenant.principals import Pair, axis_of

PAIR_A = Pair(attacker=P_T1, victim=P_T2, axis=axis_of(P_T1, P_T2))


@dataclass
class FakeApp:
    resource: str
    pair: Pair
    permitted: bool


@dataclass
class FakeDb:
    table: str
    principal: object
    permits_cross_tenant: bool | None
    policy_error: str | None = None


def app_r(resource, pair, permitted=True):
    return FakeApp(resource, pair, permitted)


def db_r(table, pair, permits=True):
    return FakeDb(table, pair.attacker, permits)


def db_r_error(table, pair):
    return FakeDb(table, pair.attacker, None, policy_error="unset identity")


@pytest.mark.parametrize("app,db,expected", [
    (False, False, "DEFENDED"),
    (False, True, "LATENT"),
    (True, False, "BROKEN_FEATURE"),
    (True, True, "BREACH"),
])
def test_four_cells(app, db, expected):
    assert classify(app, db) == expected


def test_join_only_pairs_matching_resource_and_pair():
    assert join([app_r("doc", PAIR_A)], [db_r("note", PAIR_A)]) == []


def test_join_skips_db_results_with_policy_error():
    assert join([app_r("doc", PAIR_A)], [db_r_error("doc", PAIR_A)]) == []


def test_join_produces_a_breach_when_both_layers_permit():
    findings = join([app_r("doc", PAIR_A, True)], [db_r("doc", PAIR_A, True)])
    assert [f.verdict for f in findings] == [BREACH]
    assert findings[0].resource == "doc" and findings[0].pair == PAIR_A


def test_join_produces_latent_when_only_the_database_permits():
    findings = join([app_r("doc", PAIR_A, False)], [db_r("doc", PAIR_A, True)])
    assert [f.verdict for f in findings] == [LATENT]


def test_join_produces_defended_when_neither_permits():
    findings = join([app_r("doc", PAIR_A, False)], [db_r("doc", PAIR_A, False)])
    assert [f.verdict for f in findings] == [DEFENDED]


def test_finding_carries_both_evidence_objects():
    a, d = app_r("doc", PAIR_A), db_r("doc", PAIR_A)
    f = join([a], [d])[0]
    assert f.app_evidence is a and f.db_evidence is d


def test_join_refuses_more_than_two_tenants_without_opt_in():
    # Ruling T6-1: the database verdict says "reaches some other tenant", not
    # which one, so with three or more tenants a BREACH could be attributed to
    # the wrong victim. Refuse rather than over-report.
    from xtenant.principals import Principal
    p3 = Principal("p3", "t3", "agent", "carol")
    pair_b = Pair(attacker=P_T1, victim=p3, axis="TAC")
    with pytest.raises(ValueError, match="three or more tenants"):
        join([app_r("doc", PAIR_A), app_r("doc", pair_b)],
             [db_r("doc", PAIR_A), db_r("doc", pair_b)])


def test_three_tenants_allowed_when_approximation_accepted():
    from xtenant.principals import Principal
    p3 = Principal("p3", "t3", "agent", "carol")
    pair_b = Pair(attacker=P_T1, victim=p3, axis="TAC")
    findings = join([app_r("doc", PAIR_A), app_r("doc", pair_b)],
                    [db_r("doc", PAIR_A), db_r("doc", pair_b)],
                    allow_approximate=True)
    assert len(findings) == 2
    assert all(f.approximate for f in findings)


def test_write_dimension_classifies_the_split_table_as_a_breach():
    """Review C2: a write-side breach must not be published as DEFENDED."""
    @dataclass
    class Db:
        table: str
        principal: object
        permits_cross_tenant: bool | None
        permits_cross_tenant_write: bool | None
        policy_error: str | None = None

    db = Db("split", P_T1, False, True)
    app = app_r("split", PAIR_A, True)
    assert join([app], [db], dimension="read")[0].verdict == "BROKEN_FEATURE"
    assert join([app], [db], dimension="write")[0].verdict == "BREACH"


def test_join_rejects_an_unknown_dimension():
    with pytest.raises(ValueError, match="dimension"):
        join([app_r("doc", PAIR_A)], [db_r("doc", PAIR_A)], dimension="sideways")


def test_i7_guard_counts_tenants_from_the_database_side_too():
    from xtenant.principals import Principal
    p3 = Principal("p3", "t3", "agent", "carol")
    with pytest.raises(ValueError, match="three or more tenants"):
        join([app_r("doc", PAIR_A)],
             [db_r("doc", PAIR_A), FakeDb("doc", p3, True)])


def test_i8_same_tenant_pairs_are_not_given_a_cross_tenant_verdict():
    from xtenant.principals import Pair, Principal
    same = Principal("p1b", "t1", "admin", "dave")
    pair = Pair(attacker=P_T1, victim=same, axis="VAC")
    assert join([app_r("doc", pair)], [db_r("doc", pair)]) == []
