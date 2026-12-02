#!/usr/bin/env python3
"""Flag AI-register phrasing so the author can rewrite it in their own voice.

This flags and never rewrites. A tool that "fixes" the register would just be
producing more machine prose, and the point is the opposite: the abstract,
introduction and conclusion should sound like the person whose name is on the
paper. The flagger reads; the author writes.
"""

from __future__ import annotations

import argparse
import pathlib
import re
import sys
from dataclasses import dataclass

#: phrase -> why it reads as machine prose
TELLS: dict[str, str] = {
    "rapidly evolving": "stock opener; says nothing about this work",
    "ever-evolving": "stock opener",
    "in today's": "stock opener",
    "delve into": "register tell; prefer a plain verb",
    "it is important to note": "filler; either state it or cut it",
    "it should be noted": "filler",
    "plays a crucial role": "vague intensifier",
    "plays a vital role": "vague intensifier",
    "a testament to": "promotional register",
    "seamless": "marketing adjective",
    "robust and scalable": "marketing pair",
    "cutting-edge": "marketing adjective",
    "state-of-the-art approach": "claim without a citation",
    "leverage": "prefer 'use' unless it means financial leverage",
    "utilize": "prefer 'use'",
    "furthermore, it is": "connective padding",
    "moreover, it is": "connective padding",
    "in conclusion, we have": "restates the section heading",
    "paradigm shift": "overstatement",
    "holistic": "vague",
    "myriad": "ornamental",
    "underscores the importance": "vague intensifier",
    "sheds light on": "ornamental",
    "navigate the complexities": "ornamental",
}


@dataclass(frozen=True)
class Flag:
    line: int
    phrase: str
    reason: str


def flag_register_text(text: str) -> list[Flag]:
    """Every register tell in `text`, with its line number."""
    flags: list[Flag] = []
    for number, line in enumerate(text.splitlines(), start=1):
        lowered = line.lower()
        for phrase, reason in TELLS.items():
            if re.search(rf"(?<!\w){re.escape(phrase)}", lowered):
                flags.append(Flag(line=number, phrase=phrase, reason=reason))
    return flags


def flag_register(path: str | pathlib.Path) -> list[Flag]:
    """Flag a file. Never writes to it."""
    return flag_register_text(pathlib.Path(path).read_text())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", default="paper/main.tex")
    args = parser.parse_args()
    flags = flag_register(args.path)
    for flag in flags:
        print(f"{args.path}:{flag.line}: '{flag.phrase}' -- {flag.reason}")
    print(f"{len(flags)} phrase(s) flagged; rewrite these yourself")
    return 0


if __name__ == "__main__":
    sys.exit(main())
