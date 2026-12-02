"""Task 16: flagging AI-register phrasing for the author to rewrite."""

import pathlib
import shutil

from tools.flag_register import flag_register, flag_register_text

ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_flags_known_register_phrases():
    flags = flag_register_text(
        "In today's rapidly evolving landscape, we delve into the problem.")
    assert {f.phrase for f in flags} >= {"rapidly evolving", "delve into"}


def test_flags_carry_a_line_number_and_a_reason():
    flag = flag_register_text("line one\nwe delve into it\n")[0]
    assert flag.line == 2 and flag.reason


def test_clean_prose_is_not_flagged():
    assert flag_register_text(
        "The database permits the request; the application denies it.") == []


def test_flagger_does_not_modify_the_file(tmp_path):
    target = tmp_path / "main.tex"
    shutil.copy(ROOT / "paper" / "main.tex", target)
    before = target.read_text()
    flag_register(target)
    assert target.read_text() == before


def test_flagger_reads_the_real_manuscript_without_error():
    assert isinstance(flag_register(ROOT / "paper" / "main.tex"), list)


def test_review_record_names_what_was_not_measured():
    review = (ROOT / "REVIEW.md").read_text().lower()
    for item in ("e1", "e5", "baseline"):
        assert item in review
