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


def _registration(path: str) -> tuple[str, int]:
    """The commit that first added `path`, and its time.

    Needs full history. In a shallow clone every file appears to be added by
    the newest commit, which silently turns this into a comparison of the file
    with itself -- so fail with that explanation instead of a bare mismatch.
    """
    shallow = subprocess.run(
        ["git", "rev-parse", "--is-shallow-repository"], cwd=ROOT,
        capture_output=True, text=True, check=True).stdout.strip()
    if shallow == "true":
        pytest.fail("this check needs full git history; the clone is shallow "
                    "(in CI, set fetch-depth: 0 on actions/checkout)")
    out = subprocess.run(
        ["git", "log", "--diff-filter=A", "--format=%H %ct", "--", path],
        cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    assert out, f"{path} was never committed"
    return out[-2], int(out[-1])


def test_prediction_registered_before_ablation_results():
    """Registration is the commit that ADDED the file, not its latest edit:
    appending outcomes after a run is correct practice, and comparing the
    latest commit made that read as registering late."""
    _, registered = _registration("PREDICTION.md")
    assert registered <= _commit_time("results/E6-fixture.csv")


def test_registered_predictions_are_unchanged_since_registration():
    """The stronger guarantee: everything above `# Outcomes` is byte-identical
    to the registration commit. Outcomes may be appended; predictions may not
    be edited to fit the result."""
    commit, _ = _registration("PREDICTION.md")
    registered = subprocess.run(
        ["git", "show", f"{commit}:PREDICTION.md"], cwd=ROOT,
        capture_output=True, text=True, check=True).stdout
    current = (ROOT / "PREDICTION.md").read_text()
    head = current.split("\n---\n\n# Outcomes", 1)[0]
    # The anonymisation rename (3 Dec 2026) is the only permitted change to
    # the registered text; it is applied to the registration before comparing,
    # and the mapping is recorded in PREDICTION.md.
    from tools.anonymise import RENAMES
    for old, new in RENAMES:
        registered = registered.replace(old, new)
    assert head.rstrip() == registered.rstrip()


def test_e4_covers_every_fault_in_the_catalogue():
    rows = [r for r in csv.DictReader(E4.open()) if r["is_control"] == "False"]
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


def test_e6_recall_matches_a_recomputation_from_e4():
    """Recall is over injected faults only; controls carry no fault to recall."""
    faults = [r for r in csv.DictReader(E4.open()) if r["is_control"] == "False"]
    detected = {r["fault_id"] for r in faults if r["detected"] == "True"}
    _, recall = precision_recall(detected, {r["fault_id"] for r in faults})
    db_only = {r["configuration"]: r for r in csv.DictReader(E6.open())}["db-only"]
    assert round(recall, 4) == float(db_only["recall"])


@pytest.mark.parametrize("tool", ["bacscan", "burp"])
def test_baselines_are_recorded_as_not_run_rather_than_omitted(tool):
    """A baseline that was not run must say so, not simply be missing."""
    text = (ROOT / "results" / "BASELINES.md").read_text()
    assert tool in text.lower()
    assert "not run" in text.lower()


# --- whole-branch review: I5 ------------------------------------------------

def test_i5_e4_includes_negative_controls():
    """Precision with no un-faulted probes can only ever be 1.0."""
    rows = list(csv.DictReader(E4.open()))
    assert any(r["is_control"] == "True" for r in rows)


def test_i5_no_control_is_reported_as_detected():
    """A detection on a table with no fault injected is a false positive."""
    for row in csv.DictReader(E4.open()):
        if row["is_control"] == "True":
            assert row["detected"] == "False", row["target"]


def test_i5_precision_accounts_for_control_false_positives():
    rows = list(csv.DictReader(E4.open()))
    faults = [r for r in rows if r["is_control"] == "False"]
    controls = [r for r in rows if r["is_control"] == "True"]
    tp = sum(r["detected"] == "True" for r in faults)
    fp = sum(r["detected"] == "True" for r in controls)
    expected = tp / (tp + fp) if (tp + fp) else 0.0
    db_only = {r["configuration"]: r
               for r in csv.DictReader(E6.open())}["db-only"]
    assert float(db_only["precision"]) == round(expected, 4)
    assert int(db_only["controls"]) == len(controls)
