"""Task 4: the adapter protocol and the two first-party adapters."""

import json

from xtenant.adapters import CrmAAdapter, Adapter, WindmillAdapter
from xtenant.principals import Principal

P = Principal("p", tenant="org1", role="agent", user="11111111-1111-1111-1111-111111111111")


def test_crm_a_identity_context_carries_jwt_sub():
    ctx = CrmAAdapter().identity_context(P)
    assert json.loads(ctx["request.jwt.claims"])["sub"] == P.user


def test_crm_a_connects_as_the_authenticated_role():
    assert CrmAAdapter().db_role() == "authenticated"


def test_windmill_context_has_no_workspace_key():
    # The architectural finding from FINDINGS-rls-subjects.md, pinned so it
    # cannot rot: across all 737 windmill migrations no session variable
    # carries the workspace, so its RLS cannot reference the tenant.
    ctx = WindmillAdapter().identity_context(P)
    assert ctx
    assert not any("workspace" in key for key in ctx)


def test_windmill_context_carries_the_gucs_its_policies_read():
    ctx = WindmillAdapter().identity_context(P)
    assert set(ctx) == {
        "session.user", "session.groups", "session.pgroups",
        "session.folders_read", "session.folders_write",
    }


def test_windmill_connects_as_windmill_user():
    assert WindmillAdapter().db_role() == "windmill_user"


def test_adapters_satisfy_protocol():
    for adapter in (CrmAAdapter(), WindmillAdapter()):
        assert isinstance(adapter, Adapter)


def test_tenant_column_differs_by_subject():
    assert CrmAAdapter().tenant_column("leads") == "organization_id"
    assert WindmillAdapter().tenant_column("script") == "workspace_id"


def test_session_headers_are_per_principal():
    a, b = CrmAAdapter().session_headers(P), CrmAAdapter().session_headers(
        Principal("q", "org2", "agent", "22222222-2222-2222-2222-222222222222"))
    assert a != b


def test_resources_are_non_empty_and_unique():
    for adapter in (CrmAAdapter(), WindmillAdapter()):
        resources = adapter.resources()
        assert resources and len(resources) == len(set(resources))
