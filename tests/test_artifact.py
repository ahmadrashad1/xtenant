"""Task 6.2: the artifact description, and CI that runs the suite."""

import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
ARTIFACT = ROOT / "ARTIFACT.md"
WORKFLOW = ROOT / ".github" / "workflows" / "tests.yml"


def test_artifact_doc_names_what_cannot_be_reproduced():
    text = ARTIFACT.read_text().lower()
    assert "commercial" in text
    assert "cannot" in text


def test_artifact_doc_lists_every_results_file():
    text = ARTIFACT.read_text()
    for path in sorted((ROOT / "results").glob("*.csv")):
        assert path.name in text, path.name


def test_artifact_doc_states_the_licence_constraint_on_the_baseline():
    assert "no licence" in ARTIFACT.read_text().lower()


def test_ci_runs_the_suite():
    assert "pytest" in WORKFLOW.read_text()


def test_ci_provides_a_database_for_the_suite():
    text = WORKFLOW.read_text()
    assert "postgres" in text and "XTENANT_TEST_DSN" in text


def test_ci_verifies_the_bibliography_offline():
    assert "verify_dois" in WORKFLOW.read_text()
