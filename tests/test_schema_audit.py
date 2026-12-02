"""Task 3: the structural audit, read from the live catalogue."""

from xtenant.schema_audit import StructuralReport, TableAudit, audit


def table_of(report: StructuralReport, name: str) -> TableAudit:
    return next(t for t in report.tables if t.table == name)


def test_flags_rls_enabled_but_no_policy(pg):
    assert "rls_enabled_no_policy" in table_of(audit(pg), "note").flags


def test_flags_tenant_column_without_rls(pg):
    assert "rls_absent_with_tenant_column" in table_of(audit(pg), "log").flags


def test_reports_force_rls_absent(pg):
    assert "force_rls_absent" in table_of(audit(pg), "doc").flags


def test_reports_bypassrls_roles(pg):
    assert "app_admin" in audit(pg).bypassrls_roles


def test_bypassrls_role_raises_a_report_level_flag(pg):
    assert "bypassrls_role" in audit(pg).flags


def test_direct_tenant_predicate_is_counted(pg):
    assert table_of(audit(pg), "doc").tenant_bound_policies == 1


def test_tenant_binding_resolved_through_function(pg):
    # the predicate lives inside a SECURITY DEFINER function, as in Subject A
    assert table_of(audit(pg), "doc_via_fn").tenant_bound_policies == 1


def test_table_whose_policy_ignores_the_tenant_is_flagged(pg):
    t = table_of(audit(pg), "loose")
    assert t.policy_count == 1 and t.tenant_bound_policies == 0
    assert "tenant_column_no_tenant_bound_policy" in t.flags


def test_tenant_column_is_identified(pg):
    assert table_of(audit(pg), "doc").tenant_column == "tenant_id"


def test_subject_with_no_rls_reports_finding_not_empty(pg_no_rls):
    # Review Focus 1: a Group C subject must produce a finding, not a clean report
    r = audit(pg_no_rls)
    assert r.flags and "no_database_enforcement" in r.flags


def test_no_rls_subject_still_lists_its_tables(pg_no_rls):
    assert table_of(audit(pg_no_rls), "customer").rls_enabled is False


def test_text_only_audit_misses_predicates_hidden_in_functions(pg):
    """The measurement that justifies resolving function bodies at all."""
    resolved = table_of(audit(pg), "doc_via_fn").tenant_bound_policies
    text_only = table_of(audit(pg, resolve_functions=False),
                         "doc_via_fn").tenant_bound_policies
    assert resolved == 1 and text_only == 0


def test_text_only_audit_still_sees_a_direct_predicate(pg):
    assert table_of(audit(pg, resolve_functions=False),
                    "doc").tenant_bound_policies == 1
