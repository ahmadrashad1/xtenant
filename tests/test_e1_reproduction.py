"""Task 11: the gate E1's results must pass, and the harness that produces them."""

import csv
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
CSV_PATH = ROOT / "results" / "E1-bacscan-reproduction.csv"
HEADER = ["set", "metric", "published", "measured", "delta", "explanation"]
PUBLISHED = {("MBAC", "precision"): 100.00, ("MBAC", "recall"): 92.98,
             ("RBAC", "precision"): 81.82, ("RBAC", "recall"): 87.80}


def within_two_points_or_explained(row: dict) -> bool:
    """The gate: a figure is reproduced, or its deviation is explained."""
    if not row.get("measured"):
        return bool(row.get("explanation"))
    delta = abs(float(row["measured"]) - float(row["published"]))
    return delta <= 2.0 or bool(row.get("explanation"))


def test_gate_accepts_a_reproduced_figure():
    assert within_two_points_or_explained(
        {"published": "92.98", "measured": "92.10", "explanation": ""})


def test_gate_rejects_an_unexplained_deviation():
    assert not within_two_points_or_explained(
        {"published": "92.98", "measured": "70.00", "explanation": ""})


def test_gate_accepts_an_explained_deviation():
    assert within_two_points_or_explained(
        {"published": "92.98", "measured": "70.00",
         "explanation": "two subjects no longer build"})


def test_published_targets_match_the_paper():
    assert PUBLISHED[("MBAC", "precision")] == 100.00
    assert PUBLISHED[("RBAC", "recall")] == 87.80


def test_harness_exists_and_refuses_to_patch_the_artifact():
    script = (ROOT / "repro" / "bacscan" / "run.sh").read_text()
    assert "git clone" in script
    # Commands that would modify the artifact, which its absent licence forbids.
    for forbidden in ("sed -i", "git apply", "patch -p", "git checkout -B"):
        assert forbidden not in script


@pytest.mark.skipif(not CSV_PATH.exists(),
                    reason="E1 has not been run; see repro/bacscan/README.md")
def test_every_published_figure_within_two_points_or_explained():
    rows = list(csv.DictReader(CSV_PATH.open()))
    assert [r for r in rows]
    assert all(within_two_points_or_explained(r) for r in rows)
    assert {(r["set"], r["metric"]) for r in rows} == set(PUBLISHED)
