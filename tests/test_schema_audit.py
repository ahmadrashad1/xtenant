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
    assert table_of(audit(pg), "doc").tenant_referencing_policies == 1


def test_tenant_binding_resolved_through_function(pg):
    # the predicate lives inside a SECURITY DEFINER function, as in Subject A
    assert table_of(audit(pg), "doc_via_fn").tenant_referencing_policies == 1


def test_table_whose_policy_ignores_the_tenant_is_flagged(pg):
    t = table_of(audit(pg), "loose")
    assert t.policy_count == 1 and t.tenant_referencing_policies == 0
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
    resolved = table_of(audit(pg), "doc_via_fn").tenant_referencing_policies
    text_only = table_of(audit(pg, resolve_functions=False),
                         "doc_via_fn").tenant_referencing_policies
    assert resolved == 1 and text_only == 0


def test_text_only_audit_still_sees_a_direct_predicate(pg):
    assert table_of(audit(pg, resolve_functions=False),
                    "doc").tenant_referencing_policies == 1


# --- whole-branch review: C1, I1, I2, I3, I6, Minor 8 ------------------------

def test_c1_cast_rendered_tenant_column_is_counted(pg):
    """pg_policies renders a varchar column with a ::text cast."""
    assert table_of(audit(pg), "cast_bound").tenant_referencing_policies == 1


def test_c1_parent_child_join_is_not_tenant_bound(pg):
    """The column is compared, but to another row -- never to the asker."""
    t = table_of(audit(pg), "child_row")
    assert t.policy_count == 1 and t.tenant_referencing_policies == 0


def test_i1_function_without_the_tenant_argument_is_not_tenant_bound(pg):
    """A platform bypass whose body merely mentions a tenant column."""
    t = table_of(audit(pg), "admin_only")
    assert t.policy_count == 1 and t.tenant_referencing_policies == 0


def test_minor8_anti_binding_is_not_counted_as_tenant_bound(pg):
    """`tenant_id <> 'nobody'` exposes every tenant; it binds nothing."""
    t = table_of(audit(pg), "anti")
    assert t.policy_count == 1 and t.tenant_referencing_policies == 0


def test_i2_partitioned_table_is_audited(pg):
    t = table_of(audit(pg), "ev")
    assert t.rls_enabled and t.rls_forced and t.tenant_referencing_policies == 1


def test_i2_partitioned_table_is_not_reported_as_unprotected(pg):
    report = audit(pg)
    assert "no_database_enforcement" not in report.flags


def test_i3_unrecognised_tenant_column_raises_its_own_finding(pg_other_column):
    """Review Focus 1 must not depend on three hardcoded column names."""
    report = audit(pg_other_column)
    assert "no_tenant_column_recognised" in report.flags


def test_i3_widened_candidates_recognise_account_id(pg_other_column):
    report = audit(pg_other_column,
                   tenant_columns=("tenant_id", "account_id"))
    assert table_of(report, "ledger").tenant_column == "account_id"
    assert "no_database_enforcement" in report.flags


def test_i6_bypassrls_excludes_superusers_and_other_subjects(pg):
    """SPEC C1 asks for roles the application can connect as."""
    report = audit(pg, app_roles=("app_user",))
    assert report.bypassrls_roles == []
    assert "bypassrls_role" not in report.flags


def test_i6_bypassrls_reports_the_app_role_when_it_really_has_it(pg):
    report = audit(pg, app_roles=("app_admin",))
    assert report.bypassrls_roles == ["app_admin"]
    assert "bypassrls_role" in report.flags


def test_c1_join_and_identity_in_separate_clauses_is_not_tenant_bound(pg):
    """The real shape of windmill's policies: a parent/child tenant join in
    one clause and an identity check in another. Nothing relates the tenant
    column to the asker, so the policy is not tenant-bound."""
    t = table_of(audit(pg), "mixed")
    assert t.policy_count == 1 and t.tenant_referencing_policies == 0


def test_function_indirection_is_judged_whole_body_not_per_clause(pg):
    """A policy helper answers one question -- may this asker reach this
    tenant -- so its body is judged as a unit, even though the tenant
    comparison and the identity read sit in different clauses of it."""
    assert table_of(audit(pg), "doc_via_fn").tenant_referencing_policies == 1
