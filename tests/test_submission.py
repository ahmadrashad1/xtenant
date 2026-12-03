"""The submission gate. Excluded from the default run; `pytest -m submission`.

These are expected to fail until the paper is ready to send, and each failure
names something that still has to happen. Keeping them out of the default run
means the engineering suite stays a reliable signal, while this file stays an
honest, executable list of what blocks submission.
"""

import pathlib
import re

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
TEX = ROOT / "paper" / "main.tex"
GATES = ROOT / "SUBMISSION-GATES.md"

pytestmark = pytest.mark.submission


def test_author_block_is_filled_in():
    """Yours to write: name, affiliation, and your supervisor's if co-authored."""
    assert re.search(r"\\author\{[^}]*\w", TEX.read_text())


def test_no_experiment_section_is_a_placeholder():
    text = TEX.read_text().lower()
    for phrase in ("not yet performed", "% not yet run", "tbd", "todo"):
        assert phrase not in text, phrase


def test_every_gate_row_is_closed():
    text = GATES.read_text()
    open_rows = [line for line in text.splitlines()
                 if line.startswith("|") and "**not run**" in line]
    assert not open_rows, open_rows


def test_compiled_pdf_is_within_the_page_budget():
    pdf = ROOT / "paper" / "main.pdf"
    assert pdf.exists(), "compile the paper first"
    pages = len(re.findall(rb"/Type\s*/Page[^s]", pdf.read_bytes()))
    assert 8 <= pages <= 11, pages


def test_abstract_url_has_been_pushed():
    """The abstract's last sentence is the artifact URL, and it must resolve.
    Pushing is your action, not an automated one."""
    import httpx
    url = re.search(r"\\url\{([^}]+)\}", TEX.read_text()).group(1)
    assert httpx.get(url, timeout=10, follow_redirects=True).status_code == 200
