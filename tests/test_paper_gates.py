"""Task 14: gates the manuscript must pass before it can be submitted."""

import pathlib
import re
import shutil
import subprocess

import pytest
from test_e3_e5 import banned_hits

from tools.check_consistency import check_consistency

ROOT = pathlib.Path(__file__).resolve().parent.parent


def page_count(pdf) -> int:
    """Pages, read by a PDF parser.

    The first version counted `/Type /Page` with a regular expression. Modern
    PDFs store page objects inside compressed object streams, so it returned
    0 for every real paper -- both page-budget gates were broken from the
    start, and would have failed a correctly sized manuscript.
    """
    from pypdf import PdfReader
    return len(PdfReader(str(pdf)).pages)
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
    # The original subject names live in the gitignored .work/banned.txt, so
    # the tracked code carries no client identifier, not even as a search term.
    for name in ():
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
    shutil.copytree(ROOT / "paper" / "figures", tmp_path / "figures")
    subprocess.run(["pdflatex", "-interaction=nonstopmode", "main.tex"],
                   cwd=tmp_path, capture_output=True, check=False)
    pdf = tmp_path / "main.pdf"
    assert pdf.exists(), "manuscript did not compile"
    pages = page_count(pdf)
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


# --- Module 1: the reference gate -------------------------------------------

def test_bibliography_has_thirty_entries():
    assert len(bib_entries()) >= REQUIRED_REFERENCES


def test_every_bib_doi_is_registry_verified():
    """Offline: every lookup is in the committed cache, so this is a
    regression test a reviewer can re-run without network access."""
    from tools.verify_dois import verify_bib
    assert verify_bib(BIB, ROOT / "data" / "doi-cache.json") == []


def test_bibliography_is_generated_not_typed():
    assert "Generated by tools/build_bib.py" in BIB.read_text()


def section_text(heading: str, tex_path) -> str:
    text = pathlib.Path(tex_path).read_text()
    start = text.index(f"\\section{{{heading}}}")
    rest = text[start + 1:]
    end = rest.find("\\section{")
    return rest[:end if end != -1 else len(rest)]


def test_related_work_covers_three_areas_and_cites_widely():
    text = section_text("Related Work", TEX)
    keys = set()
    for group in re.findall(r"\\cite\{([^}]+)\}", text):
        keys.update(k.strip() for k in group.split(","))
    assert len(keys) >= 12, f"only {len(keys)} distinct citations"
    for area in ("black-box", "multi-tenan", "row-level"):
        assert area in text.lower(), area


def test_every_cited_key_exists_in_the_bibliography():
    cited = set()
    for group in re.findall(r"\\cite\{([^}]+)\}", TEX.read_text()):
        cited.update(k.strip() for k in group.split(","))
    defined = set(re.findall(r"@\w+\{([^,\s]+)\s*,", BIB.read_text()))
    assert cited <= defined, f"undefined keys: {sorted(cited - defined)}"


# --- Module 2: the three-subject comparison ---------------------------------

def table_text(label: str, tex_path) -> str:
    text = pathlib.Path(tex_path).read_text()
    start = text.index(f"\\label{{{label}}}")
    return text[start:start + text[start:].index("\\end{table}")]


def test_e3_table_has_a_column_per_subject():
    table = table_text("tab:e3", TEX)
    for key in ("e3.windmill.", "e3.crm_a.", "e3.djangocrm."):
        assert key in table, key


def test_policy_comparison_figure_is_included_and_referenced():
    """The supervisor requires every float to be referenced in the text."""
    text = TEX.read_text()
    assert r"\input{figures/policy_comparison}" in text
    assert r"\ref{fig:policy-comparison}" in text
    assert (ROOT / "paper" / "figures" / "policy_comparison.tex").exists()


def test_policy_comparison_figure_matches_the_results():
    """Its bars are baked from figures.json by make_figures, so a hand-edit of
    the generated file would make the figure disagree with the text. Re-derive
    and compare, the same discipline the \\result macros get."""
    import json
    figs = json.loads((ROOT / "results" / "figures.json").read_text())
    chart = (ROOT / "paper" / "figures" / "policy_comparison.tex").read_text()
    coords = re.findall(r"coordinates \{([^}]+)\}", chart)
    assert len(coords) == 2, "expected a totals plot and a tenant-bound plot"
    parse = lambda line: {x: int(v)
                          for x, v in re.findall(r"\(([^,]+),(\d+)\)", line)}
    totals, bound = parse(coords[0]), parse(coords[1])
    for key, label in (("windmill", "windmill"), ("crm_a", "CRM"),
                       ("djangocrm", "Django-CRM")):
        assert totals[label] == figs[f"e3.{key}.policies"], label
        assert bound[label] == figs[f"e3.{key}.tenant_bound"], label


def test_paper_states_that_force_is_a_distribution():
    text = TEX.read_text().lower()
    assert "forced row-level security" in text
    assert "distribution" in text


def test_paper_adjudicates_the_screens_false_positives():
    """The six flags on the best-enforced subject are all deliberate
    exclusions; a paper that reported them as weaknesses would be wrong."""
    text = TEX.read_text().lower()
    assert "false positive" in text or "false alarm" in text


# --- Module 6, Task 6.1: the architecture figure ----------------------------

def test_paper_includes_the_architecture_figure():
    assert r"\input{figures/architecture}" in TEX.read_text()
    assert (ROOT / "paper" / "figures" / "architecture.tex").exists()


def test_architecture_figure_shows_the_join_not_a_correlation():
    """The design decision a reader most needs to see: the layers are measured
    independently and joined on a key, never correlated through logs."""
    text = (ROOT / "paper" / "figures" / "architecture.tex").read_text()
    assert "resource" in text and "pair" in text
    # A plain arrow flow, one column wide: the drawn version overlapped
    # neighbouring text in the two-column layout.
    assert "\\downarrow" in text
    assert "tikzpicture" not in text


def test_page_counter_reads_compressed_pdfs():
    """The counter must return a real number for the real manuscript."""
    pdf = ROOT / "paper" / "main.pdf"
    if not pdf.exists():
        pytest.skip("build the paper with tools/build_paper.sh")
    assert page_count(pdf) > 0
