"""Task 9: seeded faults, and the proof that each one reverts cleanly."""

import pytest
from support import P_T1, FixtureAdapter

from xtenant.dbprobe import probe_table
from xtenant.faults import CATALOGUE, apply, revert
from xtenant.schema_audit import audit


def test_catalogue_is_keyed_by_fault_id():
    # Ruling PF-5: a dict, not a list.
    assert CATALOGUE["F1"].id == "F1"


def test_catalogue_covers_both_layers():
    assert {f.layer for f in CATALOGUE.values()} == {"DB", "APP"}


def test_every_fault_has_a_description_and_expected_verdict():
    for fault in CATALOGUE.values():
        assert fault.description and fault.expected_verdict


@pytest.mark.parametrize("fault_id", sorted(CATALOGUE))
def test_every_fault_reverts_to_identical_catalogue_state(pg, fault_id):
    before = audit(pg)
    apply(pg, CATALOGUE[fault_id])
    try:
        pass
    finally:
        revert(pg, CATALOGUE[fault_id])
    assert audit(pg) == before


def test_f1_dropping_the_tenant_predicate_permits_cross_tenant(pg, pg_factory):
    fault = CATALOGUE["F1"]
    assert probe_table(pg_factory, FixtureAdapter(), P_T1,
                       fault.target).permits_cross_tenant is False
    apply(pg, fault)
    try:
        assert probe_table(pg_factory, FixtureAdapter(), P_T1,
                           fault.target).permits_cross_tenant is True
    finally:
        revert(pg, fault)


def test_f2_disabling_rls_permits_cross_tenant(pg, pg_factory):
    fault = CATALOGUE["F2"]
    apply(pg, fault)
    try:
        assert probe_table(pg_factory, FixtureAdapter(), P_T1,
                           fault.target).permits_cross_tenant is True
    finally:
        revert(pg, fault)


def test_f3_bypassrls_on_the_app_role_permits_cross_tenant(pg, pg_factory):
    fault = CATALOGUE["F3"]
    apply(pg, fault)
    try:
        assert probe_table(pg_factory, FixtureAdapter(), P_T1,
                           fault.target).permits_cross_tenant is True
    finally:
        revert(pg, fault)


def test_f4_using_true_permits_cross_tenant(pg, pg_factory):
    fault = CATALOGUE["F4"]
    apply(pg, fault)
    try:
        assert probe_table(pg_factory, FixtureAdapter(), P_T1,
                           fault.target).permits_cross_tenant is True
    finally:
        revert(pg, fault)


def test_f5_is_a_connection_fault_with_no_schema_change(pg):
    fault = CATALOGUE["F5"]
    assert fault.mechanism == "connection"
    before = audit(pg)
    apply(pg, fault)
    revert(pg, fault)
    assert audit(pg) == before


def test_f5_identity_outlives_its_transaction(pg_as_session):
    # The pooled-connection shape F5 names: identity committed at session level
    # survives into the next transaction on the same connection.
    with pg_as_session("app_user", {"session.tenant": "t2"}) as conn:
        conn.rollback()
        assert conn.execute(
            "select current_setting('session.tenant', true)").fetchone()[0] == "t2"
