"""Task 1.1: a DOI is not verified until the registry agrees about the title."""

import json
import pathlib

import pytest

from tools.verify_dois import resolve, title_matches, verify_bib

BACSCAN = "10.1145/3719027.3744825"
BACSCAN_TITLE = "BACScan: Automatic Black-Box Detection"


def write_bib(tmp_path: pathlib.Path, key: str, doi: str | None,
              title: str) -> pathlib.Path:
    doi_line = f"  doi = {{{doi}}},\n" if doi else ""
    path = tmp_path / "refs.bib"
    path.write_text(
        f"@inproceedings{{{key},\n  title = {{{title}}},\n{doi_line}"
        f"  year = {{2025}}\n}}\n")
    return path


def write_cache(tmp_path: pathlib.Path, cache: dict) -> pathlib.Path:
    """Write fixture records in the CURRENT schema.

    A record missing a field is treated as stale and refetched from the live
    registry -- so an old-schema fixture silently turned a unit test into a
    network test, and one passed only because the real title happened to
    match.
    """
    current = {doi: None if record is None
               else {"doi": doi, "authors": [], **record}
               for doi, record in cache.items()}
    path = tmp_path / "doi-cache.json"
    path.write_text(json.dumps(current))
    return path


def empty_cache(tmp_path: pathlib.Path) -> pathlib.Path:
    return write_cache(tmp_path, {})


def _fail(*args, **kwargs):
    raise AssertionError("the network must not be touched on a cache hit")


def test_title_matches_ignores_case_and_punctuation():
    assert title_matches(BACSCAN_TITLE, "bacscan automatic black box detection")


def test_title_matches_rejects_a_different_work():
    assert not title_matches(
        "Automating the Detection of Access Control Vulnerabilities",
        "A Survey of Robocalls")


def test_title_matches_tolerates_a_subtitle_difference():
    assert title_matches(
        "BACScan: Automatic Black-Box Detection of Broken-Access-Control "
        "Vulnerabilities in Web Applications",
        "BACScan: Automatic Black-Box Detection of Broken Access Control "
        "Vulnerabilities in Web Applications")


def test_verify_bib_flags_an_entry_whose_doi_registers_another_title(tmp_path):
    # Review Focus 1: a DOI that resolves to the wrong work is worse than none.
    cache = write_cache(tmp_path, {BACSCAN: {"title": "Something Else"}})
    problems = verify_bib(write_bib(tmp_path, "liu2025bacscan", BACSCAN,
                                    BACSCAN_TITLE), cache)
    assert problems and "title" in problems[0].reason


def test_verify_bib_flags_an_entry_with_no_doi(tmp_path):
    problems = verify_bib(write_bib(tmp_path, "k", None, "T"),
                          empty_cache(tmp_path))
    assert problems and "doi" in problems[0].reason


def test_verify_bib_flags_a_doi_the_registry_does_not_know(tmp_path):
    cache = write_cache(tmp_path, {"10.9999/nope": None})
    problems = verify_bib(write_bib(tmp_path, "k", "10.9999/nope", "T"), cache)
    assert problems and "unregistered" in problems[0].reason


def test_verify_bib_accepts_a_matching_entry(tmp_path):
    cache = write_cache(tmp_path, {BACSCAN: {"title": BACSCAN_TITLE}})
    assert verify_bib(write_bib(tmp_path, "liu2025bacscan", BACSCAN,
                                BACSCAN_TITLE), cache) == []


def test_verify_bib_reports_the_entry_key_so_it_can_be_found(tmp_path):
    problems = verify_bib(write_bib(tmp_path, "mykey", None, "T"),
                          empty_cache(tmp_path))
    assert problems[0].entry_key == "mykey"


def test_resolve_uses_the_cache_without_network(monkeypatch):
    monkeypatch.setattr("tools.verify_dois._fetch", _fail)
    current = {"doi": "10.1/x", "title": "T", "authors": []}
    assert resolve("10.1/x", {"10.1/x": current})["title"] == "T"


def test_resolve_returns_none_for_a_cached_unregistered_doi(monkeypatch):
    monkeypatch.setattr("tools.verify_dois._fetch", _fail)
    assert resolve("10.1/gone", {"10.1/gone": None}) is None


def test_title_matches_accepts_an_abbreviated_registry_record():
    """Some registry records hold only a short form, e.g. ACM's 'AUTHSCOPE'
    for a paper whose full title is much longer. That is the same work."""
    assert title_matches(
        "AUTHSCOPE",
        "AuthScope: Towards Automatic Discovery of Vulnerable Authorizations "
        "in Online Services")


def test_title_matches_rejects_a_short_registry_title_that_is_unrelated():
    assert not title_matches("SURVEY", "AuthScope: Towards Automatic Discovery")


def test_title_matches_rejects_a_too_short_prefix():
    """A prefix of fewer than six characters is not evidence of anything."""
    assert not title_matches("auth", "AuthScope: Towards Automatic Discovery")


def test_best_match_picks_the_candidate_whose_title_matches():
    from tools.verify_dois import best_match
    candidates = [
        {"doi": "10.1/wrong", "title": "A Survey of Robocalls"},
        {"doi": "10.1/right", "title": "AuthScope: Towards Automatic Discovery"},
    ]
    assert best_match("AuthScope: Towards Automatic Discovery",
                      candidates)["doi"] == "10.1/right"


def test_best_match_returns_none_when_nothing_matches():
    from tools.verify_dois import best_match
    assert best_match("AuthScope", [{"doi": "10.1/x", "title": "Robocalls"}]) is None


def test_title_matches_rejects_a_one_word_difference_in_a_long_title():
    """Found in practice: the registry offered a paper about *Vue*
    applications for a cited title about *Web* applications. Character
    similarity was 0.97; the works are unrelated."""
    assert not title_matches(
        "Static Detection of Access Control Vulnerabilities in Vue Applications",
        "Static Detection of Access Control Vulnerabilities in Web Applications")


def test_title_matches_still_accepts_pure_punctuation_differences():
    assert title_matches("Broken-Access-Control Detection",
                         "Broken Access Control Detection")


def test_record_carries_authors_for_bibtex_generation():
    from tools.verify_dois import _record_from
    record = _record_from({
        "DOI": "10.1/x", "title": ["T"], "container-title": ["C"],
        "issued": {"date-parts": [[2020]]}, "type": "proceedings-article",
        "author": [{"given": "Ada", "family": "Lovelace"},
                   {"given": "Alan M.", "family": "Turing"}]})
    assert record["authors"] == ["Lovelace, Ada", "Turing, Alan M."]


def test_record_tolerates_a_work_with_no_authors():
    from tools.verify_dois import _record_from
    assert _record_from({"DOI": "10.1/x", "title": ["T"]})["authors"] == []


def test_resolve_refetches_a_cached_record_from_an_older_schema(monkeypatch):
    """Found by compiling the paper: five entries -- the base paper among them
    -- printed with no authors, because they were cached before author
    extraction existed and `resolve` trusted any cached record."""
    fetched = []

    def fake_fetch(doi):
        fetched.append(doi)
        return {"doi": doi, "title": "T", "authors": ["Liu, Fengyu"]}

    monkeypatch.setattr("tools.verify_dois._fetch", fake_fetch)
    cache = {"10.1/old": {"doi": "10.1/old", "title": "T"}}   # no "authors"
    record = resolve("10.1/old", cache)
    assert fetched == ["10.1/old"]
    assert record["authors"] == ["Liu, Fengyu"]
    assert cache["10.1/old"]["authors"] == ["Liu, Fengyu"]


def test_resolve_keeps_a_current_cached_record(monkeypatch):
    monkeypatch.setattr("tools.verify_dois._fetch", _fail)
    cache = {"10.1/new": {"doi": "10.1/new", "title": "T", "authors": []}}
    assert resolve("10.1/new", cache)["authors"] == []


def test_unit_tests_never_reach_the_registry(monkeypatch, tmp_path):
    """Guard for the defect above: with the network forbidden, every fixture
    cache must still answer."""
    monkeypatch.setattr("tools.verify_dois._fetch", _fail)
    cache = write_cache(tmp_path, {BACSCAN: {"title": BACSCAN_TITLE}})
    assert verify_bib(write_bib(tmp_path, "k", BACSCAN, BACSCAN_TITLE),
                      cache) == []
