"""Task 12: gates on the structural audit and field-study results."""

import csv
import pathlib
import re

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
E3_SUBJECTS = ("windmill", "crm_a", "djangocrm")
E5_PATH = RESULTS / "E5-windmill.csv"

#: Classes of string that must never reach a results file or the paper. Written
#: as patterns, not literals, so no secret is committed in order to ban it.
BANNED_PATTERNS = {
    "email": re.compile(r"[\w.+-]+@[\w-]+\.[a-z]{2,}", re.I),
    "aws_arn": re.compile(r"arn:aws[\w-]*:", re.I),
    "aws_account_id": re.compile(r"\b\d{12}\b"),
    "access_key": re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    "bearer_token": re.compile(r"\bey[A-Za-z0-9_-]{20,}\.", re.I),
}
#: Optional extra literals, kept out of git (names of real organisations etc).
EXTRA = ROOT / ".work" / "banned.txt"


def banned_hits(text: str) -> list[str]:
    hits = [name for name, pattern in BANNED_PATTERNS.items()
            if pattern.search(text)]
    if EXTRA.exists():
        hits += [line.strip() for line in EXTRA.read_text().splitlines()
                 if line.strip() and line.strip() in text]
    return hits


@pytest.mark.parametrize("subject", E3_SUBJECTS)
def test_e3_results_exist_for_every_live_subject(subject):
    assert (RESULTS / f"E3-{subject}.csv").exists()


@pytest.mark.parametrize("subject", E3_SUBJECTS)
def test_e3_rows_are_complete(subject):
    rows = list(csv.DictReader((RESULTS / f"E3-{subject}.csv").open()))
    assert rows
    for row in rows:
        assert row["table"]
        assert row["rls"] in ("True", "False")
        assert row["forced"] in ("True", "False")
        assert row["policies"].isdigit() and row["tenant_bound"].isdigit()


@pytest.mark.parametrize("subject", E3_SUBJECTS)
def test_tenant_bound_never_exceeds_policy_count(subject):
    for row in csv.DictReader((RESULTS / f"E3-{subject}.csv").open()):
        assert int(row["tenant_bound"]) <= int(row["policies"])


def test_windmill_tenant_axis_is_absent_from_the_database():
    """The central finding, asserted against the live catalogue."""
    rows = list(csv.DictReader((RESULTS / "E3-windmill.csv").open()))
    bound = sum(int(r["tenant_bound"]) for r in rows)
    policies = sum(int(r["policies"]) for r in rows)
    assert policies > 300
    assert bound / policies < 0.02


def test_crm_a_tenant_axis_is_present_via_functions():
    """And the contrast: the same measurement on a system that does bind it."""
    rows = list(csv.DictReader((RESULTS / "E3-crm_a.csv").open()))
    bound = sum(int(r["tenant_bound"]) for r in rows)
    policies = sum(int(r["policies"]) for r in rows)
    assert bound / policies > 0.5


@pytest.mark.parametrize("subject", ("windmill", "crm_a"))
def test_force_rls_is_absent_in_the_first_two_subjects(subject):
    rows = list(csv.DictReader((RESULTS / f"E3-{subject}.csv").open()))
    assert all(r["forced"] == "False" for r in rows)


def test_djangocrm_forces_row_level_security_on_every_protected_table():
    """The data point that makes FORCE a distribution rather than an absence."""
    rows = list(csv.DictReader((RESULTS / "E3-djangocrm.csv").open()))
    protected = [r for r in rows if r["rls"] == "True"]
    assert protected and all(r["forced"] == "True" for r in protected)


def test_djangocrm_binds_the_tenant_in_every_policy():
    """A subject that fully binds the tenant scores 100%, which is evidence
    the measure does not systematically under-count."""
    rows = list(csv.DictReader((RESULTS / "E3-djangocrm.csv").open()))
    policies = sum(int(r["policies"]) for r in rows)
    assert policies > 100
    assert sum(int(r["tenant_bound"]) for r in rows) == policies


def test_djangocrm_flags_are_recorded_as_adjudicated():
    """All six flags on this subject are documented deliberate exclusions in
    the subject's own source, so the findings file must say so before the
    paper can mention them."""
    flagged = {r["table"] for r in csv.DictReader((RESULTS / "E3-djangocrm.csv").open())
               if r["flags"]}
    notes = (ROOT / "FINDINGS-djangocrm.md").read_text()
    for table in flagged:
        assert table in notes, table


@pytest.mark.parametrize("subject", E3_SUBJECTS)
def test_no_banned_identifier_in_results(subject):
    text = (RESULTS / f"E3-{subject}.csv").read_text()
    assert banned_hits(text) == []


def test_banned_hits_detects_a_planted_email():
    assert "email" in banned_hits("contact someone@example.com for details")


def test_banned_hits_detects_an_account_id():
    assert "aws_account_id" in banned_hits("account 123456789012 owns it")


@pytest.mark.skipif(not E5_PATH.exists(),
                    reason="E5 needs a running subject; see DISCLOSURE.md")
def test_every_e5_verdict_has_reproducible_evidence():
    for row in csv.DictReader(E5_PATH.open()):
        assert (ROOT / row["evidence_ref"]).exists()


@pytest.mark.skipif(not E5_PATH.exists(), reason="E5 has not been run")
def test_no_third_party_breach_published_before_disclosure():
    disclosure = (ROOT / "DISCLOSURE.md").read_text()
    for row in csv.DictReader(E5_PATH.open()):
        if row["verdict"] == "BREACH" and row["subject"] not in ("crm_a", "crm_b"):
            assert row["subject"] in disclosure and row["resource"] in disclosure


# --- Module 3, Task 3.4: the E5 driver --------------------------------------

def test_e5_refuses_an_empty_corpus(tmp_path):
    """Review Focus 5: zero requests produce zero findings, which reads as a
    clean result. It must fail instead."""
    import json
    import pytest
    from tools.run_experiment import main
    corpus = tmp_path / "corpus.json"
    corpus.write_text(json.dumps([]))
    with pytest.raises(SystemExit, match="corpus"):
        main(["--subject", "windmill", "--experiment", "E5",
              "--dsn", "postgresql://127.0.0.1/none",
              "--base-url", "http://127.0.0.1:1",
              "--corpus", str(corpus), "--out", str(tmp_path)])


def test_e5_requires_a_base_url(tmp_path):
    import pytest
    from tools.run_experiment import main
    with pytest.raises(SystemExit, match="base-url"):
        main(["--subject", "windmill", "--experiment", "E5",
              "--dsn", "postgresql://127.0.0.1/none", "--out", str(tmp_path)])


@pytest.mark.skipif(not E5_PATH.exists(), reason="E5 has not been run")
def test_e5_reports_both_dimensions():
    rows = list(csv.DictReader(E5_PATH.open()))
    assert {r["dimension"] for r in rows} == {"read", "write"}


@pytest.mark.skipif(not E5_PATH.exists(), reason="E5 has not been run")
def test_e5_classifies_only_cross_tenant_pairs():
    for row in csv.DictReader(E5_PATH.open()):
        assert row["pair_axis"] == "TAC"


def test_e5_adversary_holds_one_tenants_credentials_only():
    """The threat model's adversary. An earlier run used a principal who was a
    member of both workspaces; the application answered 200 because the access
    was legitimate, and 16 LATENT findings had to be retracted."""
    rows = list(csv.DictReader(E5_PATH.open()))
    assert rows
    assert not any("shared" in r["attacker"] for r in rows)


def test_p3_outcome_is_recorded_with_its_verdict():
    """This gate was missing, and its absence let an edit to PREDICTION.md
    silently match nothing -- the outcome went unrecorded for a turn."""
    text = (ROOT / "PREDICTION.md").read_text()
    # Two headings carry "## P3": the registration and the outcome. The
    # outcome is the one that states a verdict.
    p3 = [line for line in text.splitlines() if line.startswith("## P3")]
    assert any("partly confirmed" in line.lower() for line in p3), p3
    assert "superseded" in text.lower()
    assert "retracted" in text.lower()


def test_every_registered_prediction_has_an_outcome():
    text = (ROOT / "PREDICTION.md").read_text()
    registered = {m for m in re.findall(r"^## (P\d)", text, re.M)}
    outcomes = {m for m in re.findall(r"^## (P\d) ", text, re.M)}
    assert registered and registered <= outcomes


def test_e5_finding_is_on_the_tables_the_mechanism_predicts():
    """The LATENT verdicts must sit where the usr_to_group / group 'all'
    mechanism predicts, not on the resource tables the corpus was built for."""
    rows = list(csv.DictReader(E5_PATH.open()))
    latent_tables = {r["resource"] for r in rows if r["verdict"] == "LATENT"}
    assert latent_tables <= {"folder", "usr_to_group"}


def test_e5_findings_are_attributed_to_single_workspace_members():
    rows = list(csv.DictReader(E5_PATH.open()))
    assert all("shared" not in r["attacker"] for r in rows)
