#!/usr/bin/env python3
"""Fail the build if the paper cites a number no measurement produced.

Every figure in `paper/main.tex` is written `\\result{key}`. This resolves each
key against `results/figures.json`, which `tools/make_figures.py` derives from
the committed CSVs. A key with no backing figure is an error.

This checks the keys, not the prose: a bare numeral typed into a sentence is
not caught here. `tests/test_paper_gates.py` closes the other half of the gap
by asserting that `figures.json` equals what `make_figures` recomputes from the
CSVs, so a hand-edited figure cannot survive either.
"""

from __future__ import annotations

import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
RESULT_MACRO = re.compile(r"\\result\{([^}]+)\}")


def check_consistency(tex_path: str | pathlib.Path,
                      results_dir: str | pathlib.Path) -> list[str]:
    """Return one message per unsupported figure; empty means consistent."""
    tex = pathlib.Path(tex_path)
    figures_path = pathlib.Path(results_dir) / "figures.json"
    if not tex.exists():
        return [f"missing manuscript: {tex}"]
    if not figures_path.exists():
        return [f"missing figures file: {figures_path}; run tools/make_figures.py"]

    figures = json.loads(figures_path.read_text())
    problems: list[str] = []
    for key in sorted(set(RESULT_MACRO.findall(tex.read_text()))):
        if key not in figures:
            problems.append(
                f"\\result{{{key}}} has no measurement in {figures_path.name}")
    return problems


def main() -> int:
    problems = check_consistency(ROOT / "paper" / "main.tex", ROOT / "results")
    for problem in problems:
        print(problem, file=sys.stderr)
    print(f"{len(problems)} unsupported figure(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
