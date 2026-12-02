"""Task 13: the labelled oracle, the ablation, and the registered prediction."""

import csv
import pathlib
import subprocess

import pytest
from support import P_T1

from xtenant.faults import CATALOGUE
from xtenant.oracle import LATENT, join
from xtenant.report import precision_recall

ROOT = pathlib.Path(__file__).resolve().parent.parent
E4 = ROOT / "results" / "E4-fixture.csv"
E6 = ROOT / "results" / "E6-fixture.csv"


def _commit_time(path: str) -> int:
    out = subprocess.run(
        ["git", "log", "-1", "--format=%ct", "--", path],
        cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    assert out, f"{path} is not committed"
    return int(out)


def test_prediction_committed_before_ablation_results():
    assert _commit_time("PREDICTION.md") <= _commit_time("results/E6-fixture.csv")


def test_e4_covers_every_fault_in_the_catalogue():
    rows = list(csv.DictReader(E4.open()))
    assert {r["fault_id"] for r in rows} == set(CATALOGUE)


def test_p1_database_probe_detects_every_schema_fault():
    """Registered prediction P1, first half."""
    rows = {r["fault_id"]: r for r in csv.DictReader(E4.open())}
    for fault_id in ("F1", "F2", "F3", "F4"):
        assert rows[fault_id]["detected"] == "True", fault_id


def test_p1_database_probe_does_not_detect_the_connection_fault():
    """Registered prediction P1, second half."""
    rows = {r["fault_id"]: r for r in csv.DictReader(E4.open())}
    assert rows["F5"]["detected"] == "False"
    assert CATALOGUE["F5"].mechanism == "connection"


def test_p2_latent_is_unreachable_without_the_database_layer():
    """Registered prediction P2, demonstrated by the oracle, not by a count.

    With no database verdicts the join has nothing to pair, so no finding of
    any class is produced -- LATENT least of all. That is the structural reason
    an HTTP-only tool cannot reach this class.
    """
    from xtenant.principals import Pair
    from support import P_T2

    class App:
        resource, permitted = "doc", False
        pair = Pair(attacker=P_T1, victim=P_T2, axis="TAC")

    findings = join([App()], [])
    assert findings == []
    assert LATENT not in {f.verdict for f in findings}


def test_e6_db_only_row_is_measured_and_scored():
    rows = {r["configuration"]: r for r in csv.DictReader(E6.open())}
    assert rows["db-only"]["status"] == "measured"
    assert float(rows["db-only"]["recall"]) == 0.8
    assert float(rows["db-only"]["precision"]) == 1.0


def test_e6_unmeasured_configurations_are_marked_not_estimated():
    rows = {r["configuration"]: r for r in csv.DictReader(E6.open())}
    for config in ("http-only", "both"):
        assert rows[config]["status"] == "not measured"
        assert rows[config]["faults_detected"] == ""
        assert rows[config]["note"]


def test_e6_scores_match_a_recomputation_from_e4():
    rows = list(csv.DictReader(E4.open()))
    detected = {r["fault_id"] for r in rows if r["detected"] == "True"}
    precision, recall = precision_recall(detected, {r["fault_id"] for r in rows})
    db_only = {r["configuration"]: r for r in csv.DictReader(E6.open())}["db-only"]
    assert (round(precision, 4), round(recall, 4)) == (
        float(db_only["precision"]), float(db_only["recall"]))


@pytest.mark.parametrize("tool", ["bacscan", "burp"])
def test_baselines_are_recorded_as_not_run_rather_than_omitted(tool):
    """A baseline that was not run must say so, not simply be missing."""
    text = (ROOT / "results" / "BASELINES.md").read_text()
    assert tool in text.lower()
    assert "not run" in text.lower()
