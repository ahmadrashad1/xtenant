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
import difflib
import json
import pathlib
import re
import sys
from dataclasses import dataclass

REGISTRY = "https://api.crossref.org/works/"
#: A generic client name: the registry asks automated clients to identify
#: themselves, and this project's own details are not theirs to have.
USER_AGENT = "xtenant-doi-verifier/1.0"
#: Below this similarity the registered title is treated as a different work.
TITLE_FLOOR = 0.9
#: Shortest registry title that may be accepted as a prefix of the cited one.
PREFIX_FLOOR = 6

_ENTRY = re.compile(r"@(\w+)\s*\{\s*([^,\s]+)\s*,(.*?)\n\}", re.S)
_FIELD = re.compile(r"^\s*(\w+)\s*=\s*\{(.*?)\}\s*,?\s*$", re.M | re.S)


@dataclass(frozen=True)
class Problem:
    doi: str | None
    entry_key: str
    reason: str


def _normalise(title: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", title.lower()).split())


def title_matches(registered: str, cited: str) -> bool:
    """True if the two titles name the same work.

    Compared on case-folded alphanumerics, so punctuation and hyphenation
    differences between a registry record and a BibTeX entry do not register as
    a mismatch -- `Broken-Access-Control` and `Broken Access Control` are the
    same paper.
    """
    left, right = _normalise(registered), _normalise(cited)
    if not left or not right:
        return False
    if left == right:
        return True
    # Some registry records hold only a short form of the title -- ACM's entry
    # for AuthScope is the single word "AUTHSCOPE". A registered title that is
    # a prefix of the cited one names the same work, provided it is long enough
    # to mean something; six characters is the floor, so a bare "auth" does not
    # match everything beginning with it.
    shorter, longer = sorted((left, right), key=len)
    if len(shorter) >= PREFIX_FLOOR and longer.startswith(shorter):
        return True
    return difflib.SequenceMatcher(None, left, right).ratio() >= TITLE_FLOOR


def _fetch(doi: str) -> dict | None:
    """Ask the registry about one DOI. Returns None if it does not know it."""
    import httpx  # imported here so a cached run needs no network stack

    response = httpx.get(f"{REGISTRY}{doi}", timeout=20.0,
                         headers={"User-Agent": USER_AGENT},
                         follow_redirects=True)
    if response.status_code == 404:
        return None
    response.raise_for_status()
    message = response.json()["message"]
    titles = message.get("title") or []
    containers = message.get("container-title") or []
    issued = (message.get("issued") or {}).get("date-parts") or [[None]]
    return {
        "doi": message.get("DOI", doi),
        "title": titles[0] if titles else "",
        "container": containers[0] if containers else "",
        "year": issued[0][0],
        "type": message.get("type", ""),
    }


def resolve(doi: str, cache: dict) -> dict | None:
    """The registry record for `doi`, from the cache when it is there.

    A cached `None` means the registry was asked and did not know the DOI; it
    is a result, not a miss, so it is not asked again.
    """
    if doi in cache:
        return cache[doi]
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
