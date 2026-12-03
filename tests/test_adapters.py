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


WM_VIEW = {"username": "usert1", "groups": ["all"],
           "folders_read": [], "folders_owners": []}


def wm(view=WM_VIEW):
    return WindmillAdapter(identities={P.id: view})


def test_windmill_context_has_no_workspace_key():
    # The architectural finding from FINDINGS-rls-subjects.md, pinned so it
    # cannot rot: across all 737 windmill migrations no session variable
    # carries the workspace, so its RLS cannot reference the tenant.
    ctx = wm().identity_context(P)
    assert ctx
    assert not any("workspace" in key for key in ctx)


def test_windmill_context_carries_the_gucs_its_policies_read():
    ctx = wm().identity_context(P)
    assert set(ctx) == {
        "session.user", "session.groups", "session.pgroups",
        "session.folders_read", "session.folders_write",
    }


def test_windmill_context_is_the_subjects_own_view():
    """Found in review: the probe used `g/developer`, which every member lacks,
    and so saw none of the other workspace's rows. The identity must be
    windmill's own `whoami`, set the way `set_session_context` sets it."""
    ctx = wm().identity_context(P)
    assert ctx["session.user"] == "usert1"
    assert ctx["session.groups"] == "all"
    assert ctx["session.pgroups"] == "g/all"


def test_windmill_refuses_an_unknown_principal():
    """A default identity would measure a different user and report it as this one."""
    import pytest
    with pytest.raises(KeyError):
        WindmillAdapter().identity_context(P)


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


# --- Module 2: a third subject ----------------------------------------------

def test_djangocrm_adapter_satisfies_the_protocol():
    from xtenant.adapters import DjangoCrmAdapter
    assert isinstance(DjangoCrmAdapter(), Adapter)


def test_djangocrm_identity_arrives_as_its_own_setting():
    from xtenant.adapters import DjangoCrmAdapter
    ctx = DjangoCrmAdapter().identity_context(P)
    assert ctx == {"app.current_org": P.tenant}


def test_djangocrm_tenant_column_is_org_id():
    from xtenant.adapters import DjangoCrmAdapter
    assert DjangoCrmAdapter().tenant_column("leads_lead") == "org_id"


def test_djangocrm_declares_org_id_as_a_candidate_column():
    """`org_id` is in none of the audit's default candidates, so a subject
    that names its tenant column differently must say so (finding I3)."""
    from xtenant.adapters import DjangoCrmAdapter
    assert "org_id" in DjangoCrmAdapter().tenant_column_candidates()


def test_every_adapter_declares_candidate_columns():
    from xtenant.adapters import CrmAAdapter, DjangoCrmAdapter, WindmillAdapter
    for adapter in (CrmAAdapter(), WindmillAdapter(), DjangoCrmAdapter()):
        candidates = adapter.tenant_column_candidates()
        assert candidates and all(isinstance(c, str) for c in candidates)


def test_windmill_bootstrap_does_not_add_a_member_of_two_workspaces():
    """The threat model gives the adversary credentials for exactly ONE
    tenant. A member of two workspaces holds both tenants' credentials, so
    using one as an attacker measures something the threat model excludes --
    and produced a LATENT finding that had to be retracted."""
    import inspect

    from xtenant.adapters import windmill_api
    source = inspect.getsource(windmill_api)
    assert "shared_member: bool = False" in source
    assert "retracted" in source.lower()
