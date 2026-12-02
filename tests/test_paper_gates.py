"""Task 14: gates the manuscript must pass before it can be submitted."""

import pathlib
import re
import shutil
import subprocess

import pytest
from test_e3_e5 import banned_hits

from tools.check_consistency import check_consistency

ROOT = pathlib.Path(__file__).resolve().parent.parent
TEX = ROOT / "paper" / "main.tex"
BIB = ROOT / "paper" / "refs.bib"
REPO_URL = "https://github.com/ahmadrashad1/xtenant"
REQUIRED_REFERENCES = 30


def bib_entries() -> list[dict]:
    text = BIB.read_text()
    entries = []
    for block in re.findall(r"@\w+\{(.*?)\n\}", text, re.S):
        fields = {name.lower() for name in
                  re.findall(r"^\s*(\w+)\s*=", block, re.M)}
        entries.append(fields)
    return entries


def test_every_result_macro_resolves_to_a_measurement():
    assert check_consistency(TEX, ROOT / "results") == []


def test_consistency_checker_catches_an_unsupported_figure(tmp_path):
    bad = tmp_path / "bad.tex"
    bad.write_text(r"we measured \result{e3.nowhere.total} tables")
    assert check_consistency(bad, ROOT / "results")


def test_every_reference_has_a_doi():
    entries = bib_entries()
    assert entries
    assert all("doi" in fields for fields in entries)


def test_bibliography_shortfall_is_recorded_not_hidden():
    gates = (ROOT / "SUBMISSION-GATES.md").read_text()
    assert str(REQUIRED_REFERENCES) in gates
    assert str(len(bib_entries())) in gates


def test_abstract_last_sentence_is_the_repository_url():
    abstract = re.search(r"\\begin\{abstract\}(.*?)\\end\{abstract\}",
                         TEX.read_text(), re.S).group(1)
    # Split on ". " so the dots inside the URL do not fragment it.
    last = abstract.strip().rstrip(".").split(". ")[-1]
    assert REPO_URL in last


def test_no_banned_identifier_in_paper():
    assert banned_hits(TEX.read_text()) == []


def test_commercial_subjects_are_anonymised():
    text = TEX.read_text().lower()
    for name in ("crm_a", "crm_b"):
        assert name not in text


def test_every_experiment_has_a_subsection():
    text = TEX.read_text()
    for experiment in ("E1", "E2", "E3", "E4", "E5", "E6"):
        assert re.search(rf"\\subsection\{{{experiment}:", text), experiment


@pytest.mark.skipif(shutil.which("pdflatex") is None,
                    reason="pdflatex is not installed")
def test_manuscript_compiles_and_is_within_the_page_budget(tmp_path):
    for name in ("main.tex", "refs.bib", "figures.tex"):
        shutil.copy(ROOT / "paper" / name, tmp_path / name)
    subprocess.run(["pdflatex", "-interaction=nonstopmode", "main.tex"],
                   cwd=tmp_path, capture_output=True, check=False)
    pdf = tmp_path / "main.pdf"
    assert pdf.exists(), "manuscript did not compile"
    pages = len(re.findall(rb"/Type\s*/Page[^s]", pdf.read_bytes()))
    assert 8 <= pages <= 11, f"outside the page budget: {pages}"


# --- whole-branch review: C3 ------------------------------------------------

def test_c3_figures_file_matches_what_the_results_produce():
    """The gate resolves keys against figures.json, so figures.json itself has
    to be derived from the CSVs rather than hand-held. Without this test a
    hand-typed value, or an invented key, reaches the manuscript with every
    gate green -- the reviewer demonstrated exactly that."""
    import json
    from tools.make_figures import figures
    on_disk = json.loads((ROOT / "results" / "figures.json").read_text())
    assert on_disk == json.loads(json.dumps(figures()))


def test_c3_an_invented_key_cannot_pass_the_gate(tmp_path):
    bad = tmp_path / "bad.tex"
    bad.write_text(r"the breach rate was \result{e3.crm_a.breach_rate}")
    assert check_consistency(bad, ROOT / "results")


def test_page_gate_has_a_lower_bound_too():
    source = (ROOT / "tests" / "test_paper_gates.py").read_text()
    assert "8 <= pages" in source
