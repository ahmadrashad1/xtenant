"""Task 1: the principal lattice and its axis classification."""

from xtenant.principals import Pair, Principal, axis_of, ordered_pairs


def test_axis_tac_dominates_role_difference():
    a = Principal("a", tenant="t1", role="admin", user="alice")
    v = Principal("v", tenant="t2", role="agent", user="bob")
    assert axis_of(a, v) == "TAC"


def test_axis_vac_same_tenant_different_role():
    assert axis_of(Principal("a", "t1", "admin", "alice"),
                   Principal("v", "t1", "agent", "bob")) == "VAC"


def test_axis_hac_same_tenant_same_role_different_user():
    assert axis_of(Principal("a", "t1", "agent", "alice"),
                   Principal("v", "t1", "agent", "bob")) == "HAC"


def test_same_username_in_two_tenants_is_cross_tenant():
    # Review Focus 4: windmill permits identical usernames per workspace
    assert axis_of(Principal("a", "t1", "agent", "alice"),
                   Principal("v", "t2", "agent", "alice")) == "TAC"


def test_axis_same_for_identical_principal():
    p = Principal("a", "t1", "agent", "alice")
    assert axis_of(p, p) == "SAME"


def test_ordered_pairs_excludes_self_and_is_directional():
    ps = [Principal("a", "t1", "agent", "alice"),
          Principal("b", "t2", "agent", "bob")]
    pairs = ordered_pairs(ps)
    assert len(pairs) == 2
    assert all(p.attacker != p.victim for p in pairs)


def test_ordered_pairs_labels_each_pair_with_its_axis():
    ps = [Principal("a", "t1", "agent", "alice"),
          Principal("b", "t2", "agent", "bob")]
    assert {p.axis for p in ordered_pairs(ps)} == {"TAC"}


def test_principal_is_frozen():
    import dataclasses
    import pytest
    p = Principal("a", "t1", "agent", "alice")
    with pytest.raises(dataclasses.FrozenInstanceError):
        p.tenant = "t2"


def test_session_kind_defaults_to_normal():
    assert Principal("a", "t1", "agent", "alice").session_kind == "normal"


def test_pair_carries_both_principals_and_axis():
    a = Principal("a", "t1", "agent", "alice")
    v = Principal("v", "t2", "agent", "bob")
    pair = Pair(attacker=a, victim=v, axis="TAC")
    assert (pair.attacker, pair.victim, pair.axis) == (a, v, "TAC")
