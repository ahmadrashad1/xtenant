"""Task 3.2: seeding that proves its own markers landed and are readable."""

import pytest
from support import P_T1, P_T2, FixtureAdapter

from xtenant.seed import SeedError, SeedReport, seed_subject

PRINCIPALS = [P_T1, P_T2]


def test_seed_verifies_each_marker_is_readable_by_its_owner(pg_factory):
    # Review Focus 4: if seeding silently fails, the APP probe finds no leak
    # anywhere and reports perfect isolation.
    report = seed_subject(pg_factory, FixtureAdapter(), PRINCIPALS,
                          tables=("doc",))
    assert isinstance(report, SeedReport)
    assert report.records_written == report.verified > 0
    assert report.unreadable == []


def test_seed_raises_when_a_marker_cannot_be_read_back(pg_factory):
    """`note` has row-level security enabled and no policy, so a row written
    by the owner is invisible to the application role -- exactly the silent
    failure this guard exists for."""
    with pytest.raises(SeedError, match="not readable"):
        seed_subject(pg_factory, FixtureAdapter(), PRINCIPALS,
                     tables=("note",))


def test_seed_writes_markers_owned_by_the_right_tenant(pg_factory):
    seed_subject(pg_factory, FixtureAdapter(), PRINCIPALS, tables=("doc",))
    with pg_factory("app_admin", {}) as conn:
        rows = conn.execute(
            "select tenant_id, marker from doc where marker like '%%-doc-%%'"
        ).fetchall()
    assert rows
    for tenant, marker in rows:
        assert marker.startswith(f"{tenant}-")


def test_seed_is_idempotent_for_a_repeated_run(pg_factory):
    first = seed_subject(pg_factory, FixtureAdapter(), PRINCIPALS,
                         tables=("doc",))
    second = seed_subject(pg_factory, FixtureAdapter(), PRINCIPALS,
                          tables=("doc",))
    assert first.records_written == second.records_written


def test_seed_refuses_a_tenant_with_no_principal(pg_factory):
    with pytest.raises(SeedError, match="no principal"):
        seed_subject(pg_factory, FixtureAdapter(), [P_T1], tables=("doc",),
                     tenants=("t1", "t9"))
