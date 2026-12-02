"""Results: scoring, CSV, and LaTeX the paper includes directly.

Every number the paper reports comes from a CSV written here, and the LaTeX
tables are generated rather than typed, so a figure cannot drift between the
measurement and the manuscript. `tools/check_consistency.py` enforces that
later; this module is what makes it possible.
"""

from __future__ import annotations

import csv
import pathlib
from typing import Any, Iterable, Mapping, Sequence


def _ids(items: Iterable[Any]) -> set[str]:
    """Accept fault ids as strings or as objects carrying `.fault_id`."""
    out: set[str] = set()
    for item in items:
        out.add(item if isinstance(item, str) else item.fault_id)
    return out


def precision_recall(detected: Iterable[Any],
                     labels: Iterable[Any]) -> tuple[float, float]:
    """Precision and recall of `detected` against the labelled fault set.

    Detecting nothing scores zero on both rather than raising: a tool that
    finds nothing has a real, reportable score, and making that an error would
    tempt a run to omit it.
    """
    found, truth = _ids(detected), _ids(labels)
    true_positives = len(found & truth)
    precision = true_positives / len(found) if found else 0.0
    recall = true_positives / len(truth) if truth else 0.0
    return (precision, recall)


def write_csv(path: str | pathlib.Path, header: Sequence[str],
              rows: Iterable[Mapping[str, Any]]) -> None:
    """Write `rows` in exactly `header`'s column order."""
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(header))
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in header})


_LATEX_ESCAPES = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%",
                  "$": r"\$", "#": r"\#", "_": r"\_", "{": r"\{",
                  "}": r"\}", "~": r"\textasciitilde{}",
                  "^": r"\textasciicircum{}"}


def latex_escape(value: Any) -> str:
    return "".join(_LATEX_ESCAPES.get(ch, ch) for ch in str(value))


def to_latex(rows: Sequence[Mapping[str, Any]], caption: str,
             label: str) -> str:
    """A booktabs table, with every cell escaped."""
    if not rows:
        raise ValueError("cannot render an empty table")
    columns = list(rows[0].keys())
    body = " \\\\\n".join(
        " & ".join(latex_escape(row.get(col, "")) for col in columns)
        for row in rows)
    return (
        "\\begin{table}[t]\n"
        f"\\caption{{{caption}}}\n"
        f"\\label{{{label}}}\n"
        "\\centering\n"
        f"\\begin{{tabular}}{{{'l' * len(columns)}}}\n"
        "\\toprule\n"
        + " & ".join(latex_escape(c) for c in columns) + " \\\\\n"
        "\\midrule\n"
        + body + " \\\\\n"
        "\\bottomrule\n"
        "\\end{tabular}\n"
        "\\end{table}\n"
    )
