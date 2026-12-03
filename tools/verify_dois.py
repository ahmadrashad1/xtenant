#!/usr/bin/env python3
"""Verify that every DOI in the bibliography registers the work we cite.

A DOI that resolves to a different paper is worse than a missing one: it looks
right, survives review, and a reviewer who checks a single reference and finds
it wrong discounts the whole bibliography. So this does not merely check that a
DOI resolves -- it compares the title the registry holds against the title we
cite.

Every lookup is cached in `data/doi-cache.json`, which is committed, so a later
run is offline and a reviewer can audit exactly what was checked and when. Only
the DOI is sent to the registry; no personal data and no project identifiers
leave this machine.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys
from dataclasses import dataclass

REGISTRY = "https://api.crossref.org/works/"
#: A generic client name: the registry asks automated clients to identify
#: themselves, and this project's own details are not theirs to have.
USER_AGENT = "xtenant-doi-verifier/1.0"
#: Shortest registry title that may be accepted as a prefix of the cited one.
PREFIX_FLOOR = 6
#: Every field a current cache record carries. A record missing any of them was
#: written by an older version of this tool and is refetched.
RECORD_FIELDS = ("doi", "title", "authors")

_ENTRY = re.compile(r"@(\w+)\s*\{\s*([^,\s]+)\s*,(.*?)\n\}", re.S)
_FIELD = re.compile(r"^\s*(\w+)\s*=\s*\{(.*?)\}\s*,?\s*$", re.M | re.S)


@dataclass(frozen=True)
class Problem:
    doi: str | None
    entry_key: str
    reason: str


def _words(title: str) -> list[str]:
    """Case-folded alphanumeric words, which is what a title comparison is."""
    return re.sub(r"[^a-z0-9]+", " ", title.lower()).split()


def title_matches(registered: str, cited: str) -> bool:
    """True if the two titles name the same work.

    Compared as word lists over case-folded alphanumerics, so punctuation and
    hyphenation differences between a registry record and a BibTeX entry do not
    register as a mismatch -- `Broken-Access-Control` and `Broken Access
    Control` are the same paper.

    Comparison is by words, not by character similarity, because character
    similarity is dangerously permissive on long titles. Asked for "Static
    Detection of Access Control Vulnerabilities in Web Applications", the
    registry offered a paper on *Vue* applications: one word different out of
    ten, 0.97 character similarity, and an entirely different work. One
    differing content word is therefore enough to reject.

    The one exception is an abbreviated registry record -- ACM holds the single
    word "AUTHSCOPE" for a paper with a much longer title. A registered title
    whose words are a leading run of the cited title's words names the same
    work, provided it is long enough to mean anything.
    """
    left, right = _words(registered), _words(cited)
    if not left or not right:
        return False
    if left == right:
        return True
    shorter, longer = sorted((left, right), key=len)
    if (len("".join(shorter)) >= PREFIX_FLOOR
            and longer[:len(shorter)] == shorter):
        return True
    return False


def _record_from(message: dict) -> dict:
    """The fields a BibTeX entry needs, taken from a registry record.

    Generating entries from the registry rather than typing them is what makes
    the verifier more than a formality: the entry cannot disagree with the
    record it was built from.
    """
    titles = message.get("title") or []
    containers = message.get("container-title") or []
    issued = (message.get("issued") or {}).get("date-parts") or [[None]]
    authors = []
    for person in message.get("author") or []:
        family, given = person.get("family"), person.get("given")
        if family and given:
            authors.append(f"{family}, {given}")
        elif family:
            authors.append(family)
    return {
        "doi": message.get("DOI", ""),
        "title": titles[0] if titles else "",
        "container": containers[0] if containers else "",
        "year": issued[0][0],
        "type": message.get("type", ""),
        "authors": authors,
        "page": message.get("page", ""),
        "publisher": message.get("publisher", ""),
    }


def _fetch(doi: str) -> dict | None:
    """Ask the registry about one DOI. Returns None if it does not know it."""
    import httpx  # imported here so a cached run needs no network stack

    response = httpx.get(f"{REGISTRY}{doi}", timeout=20.0,
                         headers={"User-Agent": USER_AGENT},
                         follow_redirects=True)
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return _record_from(response.json()["message"])


def search(title: str, rows: int = 5) -> list[dict]:
    """Ask the registry for works whose bibliographic record matches `title`.

    Used to find a DOI rather than to guess one: the candidate it returns is
    then checked by `best_match`, so a reference enters the bibliography only
    when the registry itself supplied both its DOI and its title.
    """
    import httpx  # noqa: PLC0415

    response = httpx.get(
        "https://api.crossref.org/works", timeout=30.0,
        headers={"User-Agent": USER_AGENT},
        params={"query.bibliographic": title, "rows": rows,
                "select": "DOI,title,container-title,issued,type"})
    response.raise_for_status()
    out = []
    for item in response.json()["message"]["items"]:
        titles = item.get("title") or []
        containers = item.get("container-title") or []
        issued = (item.get("issued") or {}).get("date-parts") or [[None]]
        out.append({"doi": item.get("DOI", ""),
                    "title": titles[0] if titles else "",
                    "container": containers[0] if containers else "",
                    "year": issued[0][0],
                    "type": item.get("type", "")})
    return out


def best_match(title: str, candidates: list[dict]) -> dict | None:
    """The candidate whose registered title names the work `title` does."""
    for candidate in candidates:
        if title_matches(candidate.get("title", ""), title):
            return candidate
    return None


def resolve(doi: str, cache: dict) -> dict | None:
    """The registry record for `doi`, from the cache when it is there.

    A cached `None` means the registry was asked and did not know the DOI; it
    is a result, not a miss, so it is not asked again.
    """
    if doi in cache:
        record = cache[doi]
        # A record cached before a field was added is stale, not current:
        # trusting it printed references with no authors. `None` is a real
        # answer (the registry does not know the DOI) and is kept as one.
        if record is None or all(key in record for key in RECORD_FIELDS):
            return record
    record = _fetch(doi)
    cache[doi] = record
    return record


def parse_bib(path: str | pathlib.Path) -> list[dict]:
    """Every entry as `{"key", "type", <fields>}`."""
    entries = []
    for kind, key, body in _ENTRY.findall(pathlib.Path(path).read_text()):
        fields = {name.lower(): " ".join(value.split())
                  for name, value in _FIELD.findall(body)}
        entries.append({"key": key, "type": kind, **fields})
    return entries


def verify_bib(bib_path: str | pathlib.Path,
               cache_path: str | pathlib.Path) -> list[Problem]:
    """Every entry whose DOI is missing, unregistered, or names another work."""
    cache_path = pathlib.Path(cache_path)
    cache = json.loads(cache_path.read_text()) if cache_path.exists() else {}
    problems: list[Problem] = []

    for entry in parse_bib(bib_path):
        doi = entry.get("doi")
        if not doi:
            problems.append(Problem(None, entry["key"], "no doi field"))
            continue
        record = resolve(doi, cache)
        if record is None:
            problems.append(Problem(doi, entry["key"],
                                    "unregistered: the registry does not know this doi"))
            continue
        cited = entry.get("title", "")
        if not title_matches(record.get("title", ""), cited):
            problems.append(Problem(
                doi, entry["key"],
                f"title mismatch: registry has {record.get('title', '')!r}"))

    cache_path.write_text(json.dumps(cache, indent=1, sort_keys=True))
    return problems


def main() -> int:
    root = pathlib.Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bib", default=str(root / "paper" / "refs.bib"))
    parser.add_argument("--cache", default=str(root / "data" / "doi-cache.json"))
    args = parser.parse_args()

    problems = verify_bib(args.bib, args.cache)
    for problem in problems:
        print(f"{problem.entry_key}: {problem.reason}", file=sys.stderr)
    print(f"{len(parse_bib(args.bib))} entries, {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
