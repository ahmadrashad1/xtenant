"""Task 7: synthetic tenants, and markers that make a leak unambiguous."""

import re

import pytest
from support import FixtureAdapter

from xtenant.markers import MARKER_RE, is_synthetic, marker, seeded_records
from xtenant.provision import provision


def test_markers_are_unique_per_tenant_and_deterministic():
    assert marker("t1", "doc", 1) != marker("t2", "doc", 1)
    assert marker("t1", "doc", 1) == marker("t1", "doc", 1)


def test_marker_is_prefixed_by_its_tenant():
    assert marker("t1", "doc", 1).startswith("t1-doc-1-")


def test_marker_matches_the_documented_shape():
    assert re.fullmatch(MARKER_RE, marker("t1", "doc", 7))


def test_different_resources_give_different_markers():
    assert marker("t1", "doc", 1) != marker("t1", "note", 1)


def test_provision_yields_two_tenants_and_an_operator():
    ps = provision(FixtureAdapter())
    assert {p.tenant for p in ps} >= {"t1", "t2"}
    assert any(p.session_kind == "service" for p in ps)


def test_provision_gives_each_tenant_the_requested_roles():
    ps = provision(FixtureAdapter(), tenants=2, roles_per_tenant=3)
    for tenant in ("t1", "t2"):
        assert len({p.role for p in ps if p.tenant == tenant}) == 3


def test_provision_ids_are_unique():
    ps = provision(FixtureAdapter(), tenants=3, roles_per_tenant=2)
    assert len({p.id for p in ps}) == len(ps)


def test_operator_can_be_omitted():
    assert not any(p.session_kind == "service"
                   for p in provision(FixtureAdapter(), operator=False))


def test_no_real_data_in_seeded_records():
    assert all(is_synthetic(r) for r in seeded_records(FixtureAdapter()))


def test_a_record_carrying_an_email_is_not_synthetic():
    from xtenant.markers import SeededRecord
    bad = SeededRecord(tenant="t1", resource="doc", index=1,
                       marker="someone@example.com")
    assert not is_synthetic(bad)


def test_seeded_records_cover_every_resource():
    records = seeded_records(FixtureAdapter())
    assert {r.resource for r in records} == set(FixtureAdapter().resources())
