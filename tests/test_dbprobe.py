"""Task 5: what the database alone permits, measured per principal."""

from support import (P_T1, BrokenContextAdapter, FixtureAdapter, audit_count,
                     insert_row, row_snapshot, sequence_value)

from xtenant.dbprobe import probe_all, probe_table


def test_tenant_bound_policy_shows_no_foreign_rows(pg_factory):
    v = probe_table(pg_factory, FixtureAdapter(), P_T1, "doc")
    assert v.visible_rows > 0 and v.foreign_rows == 0
    assert v.permits_cross_tenant is False


def test_table_without_policy_is_flagged_permitting(pg_factory):
    # `log` has a tenant column and no RLS, so the database permits everything.
    assert probe_table(pg_factory, FixtureAdapter(), P_T1, "log").permits_cross_tenant


def test_policy_ignoring_the_tenant_permits_cross_tenant(pg_factory):
    assert probe_table(pg_factory, FixtureAdapter(), P_T1, "loose").permits_cross_tenant


def test_predicate_inside_a_function_still_isolates(pg_factory):
    v = probe_table(pg_factory, FixtureAdapter(), P_T1, "doc_via_fn")
    # visible_rows > 0 matters: on an empty table foreign_rows == 0 proves nothing.
    assert v.visible_rows > 0 and v.foreign_rows == 0


def test_rls_enabled_without_policy_shows_nothing(pg_factory):
    v = probe_table(pg_factory, FixtureAdapter(), P_T1, "note")
    assert v.visible_rows == 0 and v.permits_cross_tenant is False


def test_null_tenant_counts_as_foreign(pg_factory):
    # Review Focus 2: a NULL tenant must never read as "mine".
    insert_row(pg_factory, "log", None, "orphan-log-1-00000000")
    assert probe_table(pg_factory, FixtureAdapter(), P_T1, "log").foreign_rows >= 1


def test_unset_identity_records_policy_error_not_zero_rows(pg_factory):
    # Review Focus 3: a policy that raises must not read as perfect isolation.
    v = probe_table(pg_factory, BrokenContextAdapter(), P_T1, "strict")
    assert v.policy_error is not None
    assert v.visible_rows is None and v.permits_cross_tenant is None


def test_write_probe_is_rolled_back(pg_factory):
    before = row_snapshot(pg_factory, "doc")
    probe_table(pg_factory, FixtureAdapter(), P_T1, "doc")
    assert row_snapshot(pg_factory, "doc") == before


def test_write_probe_leaves_no_persisted_trigger_side_effect(pg_factory):
    # Review Focus 5: the probe fires an UPDATE trigger that writes to an audit
    # table; nothing from it may survive. Sequence advancement is exempt and
    # documented in dbprobe's module docstring (ruling T5-2).
    before = audit_count(pg_factory)
    probe_table(pg_factory, FixtureAdapter(), P_T1, "doc")
    assert audit_count(pg_factory) == before


def test_write_reach_counts_only_writable_rows(pg_factory):
    v = probe_table(pg_factory, FixtureAdapter(), P_T1, "doc")
    assert v.write_reach == v.visible_rows


def test_probe_all_covers_every_requested_table(pg_factory):
    results = probe_all(pg_factory, FixtureAdapter(), [P_T1], ["doc", "log"])
    assert {r.table for r in results} == {"doc", "log"}


def test_sequence_advance_is_tolerated_and_visible(pg_factory):
    # Documents the one effect a rollback cannot undo, so the paper can state it.
    before = sequence_value(pg_factory, "fixture_audit_id_seq")
    probe_table(pg_factory, FixtureAdapter(), P_T1, "doc")
    assert sequence_value(pg_factory, "fixture_audit_id_seq") >= before
