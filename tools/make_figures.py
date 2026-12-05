#!/usr/bin/env python3
"""Derive every figure the paper may cite from the committed results CSVs.

The paper writes `\\result{e3.windmill.policies}`, never `364`. This script is
the only thing that turns a measurement into a citable figure, so a number
cannot appear in the manuscript unless a results file produced it.
"""

from __future__ import annotations

import csv
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"


def _rows(name: str) -> list[dict]:
    path = RESULTS / name
    return list(csv.DictReader(path.open())) if path.exists() else []


def figures() -> dict[str, object]:
    out: dict[str, object] = {}

    # Commercial subjects are anonymised in the key itself: the paper must not
    # contain their names, and a macro key is part of the manuscript source.
    labels = {"windmill": "windmill", "crm_a": "crm_a", "crm_b": "crm_b",
              "djangocrm": "djangocrm"}
    for subject, label in labels.items():
        rows = _rows(f"E3-{subject}.csv")
        if not rows:
            continue
        p = f"e3.{label}"
        out[f"{p}.tables"] = len(rows)
        out[f"{p}.rls_enabled"] = sum(r["rls"] == "True" for r in rows)
        out[f"{p}.rls_forced"] = sum(r["forced"] == "True" for r in rows)
        out[f"{p}.policies"] = sum(int(r["policies"]) for r in rows)
        out[f"{p}.tenant_bound"] = sum(int(r["tenant_bound"]) for r in rows)
        out[f"{p}.tenant_bound_text_only"] = sum(
            int(r.get("tenant_bound_text_only") or 0) for r in rows)
        for flag in ("rls_enabled_no_policy", "force_rls_absent",
                     "rls_absent_with_tenant_column",
                     "tenant_column_no_tenant_bound_policy"):
            out[f"{p}.flag.{flag}"] = sum(flag in r["flags"] for r in rows)

    for subject, label in labels.items():
        rows = _rows(f"E5-{subject}.csv")
        if not rows:
            continue
        p = f"e5.{label}"
        out[f"{p}.findings"] = len(rows)
        for verdict in ("DEFENDED", "LATENT", "BROKEN_FEATURE", "BREACH"):
            out[f"{p}.{verdict.lower()}"] = sum(
                r["verdict"] == verdict for r in rows)
        for dimension in ("read", "write"):
            out[f"{p}.latent_{dimension}"] = sum(
                r["verdict"] == "LATENT" and r["dimension"] == dimension
                for r in rows)

    population = RESULTS.parent / "data" / "population.json"
    classified = RESULTS.parent / "data" / "results.json"
    adjudication = RESULTS.parent / "data" / "adjudication.json"
    if population.exists() and classified.exists():
        pop = json.loads(population.read_text())
        rows = json.loads(classified.read_text())["results"]
        out["e2.discovered"] = len(pop["kept"]) + len(pop["dropped"])
        out["e2.screened"] = len(pop["kept"])
        for group in "ABCD":
            out[f"e2.mechanical.{group}"] = sum(
                r["strategy"].startswith(group) for r in rows)
        if adjudication.exists():
            adj = json.loads(adjudication.read_text())
            out["e2.adjudicated.removed"] = len(adj["removed_from_group_A"])
            out["e2.adjudicated.A"] = len(adj["confirmed_group_A"])

    e7 = _rows("E7-zap-windmill.csv")
    if e7:
        out["e7.replays"] = len(e7)
        out["e7.zap_bypassed"] = sum(r["autorize_bypassed"] == "True" for r in e7)
        out["e7.marker_leaked"] = sum(r["marker_leaked"] == "True" for r in e7)
        out["e7.app_401"] = sum(r["replay_status"] == "401" for r in e7)

    e4 = _rows("E4-fixture.csv")
    if e4:
        faults = [r for r in e4 if r.get("is_control") != "True"]
        controls = [r for r in e4 if r.get("is_control") == "True"]
        out["e4.faults"] = len(faults)
        out["e4.detected"] = sum(r["detected"] == "True" for r in faults)
        out["e4.controls"] = len(controls)
        out["e4.false_positives"] = sum(r["detected"] == "True"
                                        for r in controls)
        for row in faults:
            out[f"e4.{row['fault_id']}.detected"] = (
                "yes" if row["detected"] == "True" else "no")

    for row in _rows("E6-fixture.csv"):
        if row["status"] == "measured":
            key = f"e6.{row['configuration'].replace('-', '_')}"
            out[f"{key}.detected"] = int(row["faults_detected"])
            out[f"{key}.precision"] = float(row["precision"])
            out[f"{key}.recall"] = float(row["recall"])

    # Census of windmill's migration history, from the census JSON.
    census = RESULTS.parent / "data" / "windmill_rls_census.json"
    if census.exists():
        totals = json.loads(census.read_text())["totals"]
        for key in ("migrations_total", "migrations_touching_rls",
                    "enable_rls", "disable_rls", "force_rls",
                    "create_policy", "drop_policy", "policies_parsed"):
            out[f"census.windmill.{key}"] = totals[key]

    return out


def to_latex_defs(figs: dict[str, object]) -> str:
    """Emit each figure as a macro the manuscript can expand."""
    lines = ["% Generated by tools/make_figures.py -- do not edit.",
             "% Every figure here came from a committed results file.",
             r"\makeatletter",
             r"\newcommand{\result}[1]{\@ifundefined{result@#1}"
             r"{\textbf{??#1??}}{\csname result@#1\endcsname}}"]
    for key in sorted(figs):
        lines.append(r"\expandafter\def\csname result@%s\endcsname{%s}"
                     % (key, figs[key]))
    lines.append(r"\makeatother")
    return "\n".join(lines) + "\n"


#: The three subjects the E3 comparison covers, in spectrum order, with the
#: label each is shown under in the manuscript. ``crm_a`` is anonymised to
#: ``CRM`` here exactly as in Table III, because a figure is manuscript source.
_CHART_SUBJECTS = (("windmill", "windmill"), ("crm_a", "CRM"),
                   ("djangocrm", "Django-CRM"))


def to_policy_chart(figs: dict[str, object]) -> str | None:
    """Emit the three-subject policy comparison as a pgfplots bar chart.

    The numbers are baked from the same ``figs`` dict that produces
    ``figures.json`` and the ``\\result`` macros, so the chart cannot disagree
    with the text. Returns ``None`` if any subject is missing a figure, so the
    chart is never published half-populated.
    """
    try:
        totals = [(label, int(figs[f"e3.{key}.policies"]))
                  for key, label in _CHART_SUBJECTS]
        bound = [(label, int(figs[f"e3.{key}.tenant_bound"]))
                 for key, label in _CHART_SUBJECTS]
    except KeyError:
        return None
    coords = lambda pairs: " ".join(f"({x},{v})" for x, v in pairs)
    symbolic = ",".join(label for _, label in _CHART_SUBJECTS)
    ymax = max(v for _, v in totals) * 11 // 10 + 10
    return (
        "% Generated by tools/make_figures.py -- do not edit.\n"
        "% Every number is baked from results/figures.json by the same "
        "generator that writes the \\result macros.\n"
        "\\begin{figure}[t]\n\\centering\n\\begin{tikzpicture}\n"
        "\\begin{axis}[\n"
        "  ybar, bar width=8pt,\n"
        f"  width=\\columnwidth, height=5.2cm, ymin=0, ymax={ymax},\n"
        "  ylabel={Policies}, ylabel style={font=\\small},\n"
        f"  symbolic x coords={{{symbolic}}}, xtick=data,\n"
        "  enlarge x limits=0.35,\n"
        "  legend style={at={(0.5,1.02)}, anchor=south, legend columns=-1,\n"
        "    draw=none, column sep=1ex, font=\\small},\n"
        "  nodes near coords, nodes near coords style={font=\\scriptsize},\n"
        "  tick label style={font=\\small},\n"
        "]\n"
        f"\\addplot[fill=gray!30, draw=black] coordinates {{{coords(totals)}}};\n"
        f"\\addplot[fill=black, draw=black] coordinates {{{coords(bound)}}};\n"
        "\\legend{All RLS policies, Tenant-bound}\n"
        "\\end{axis}\n\\end{tikzpicture}\n"
        "\\caption{Tenant-bound policies against all row-level-security "
        "policies, by subject. A policy is counted tenant-bound only if it "
        "names the tenant; the gap between the bars is tenant isolation "
        "delegated to another layer.}\n"
        "\\label{fig:policy-comparison}\n"
        "\\end{figure}\n")


def main() -> int:
    figs = figures()
    (RESULTS / "figures.json").write_text(json.dumps(figs, indent=1, sort_keys=True))
    paper = ROOT / "paper"
    paper.mkdir(exist_ok=True)
    (paper / "figures.tex").write_text(to_latex_defs(figs))
    chart = to_policy_chart(figs)
    wrote_chart = ""
    if chart is not None:
        (paper / "figures").mkdir(exist_ok=True)
        (paper / "figures" / "policy_comparison.tex").write_text(chart)
        wrote_chart = " and paper/figures/policy_comparison.tex"
    print(f"wrote {len(figs)} figures to results/figures.json "
          f"and paper/figures.tex{wrote_chart}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
