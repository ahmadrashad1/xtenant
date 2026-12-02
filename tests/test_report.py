"""Task 10: precision/recall, LaTeX emission, and the experiment driver."""

import csv

from xtenant.report import precision_recall, to_latex, write_csv

E3_HEADER = ["subject", "table", "rls", "forced", "policies",
             "tenant_bound", "tenant_bound_text_only", "flags"]
LABELS_FIXTURE = {"F1", "F2", "F3", "F4"}
FINDINGS_FIXTURE = {"F1", "F2", "F3"}


def test_precision_recall_matches_hand_computed_example():
    assert precision_recall(FINDINGS_FIXTURE, LABELS_FIXTURE) == (1.0, 0.75)


def test_precision_recall_counts_false_positives():
    assert precision_recall({"F1", "FX"}, {"F1"}) == (0.5, 1.0)


def test_precision_recall_of_nothing_detected_is_zero_not_an_error():
    assert precision_recall(set(), {"F1"}) == (0.0, 0.0)


def test_precision_recall_accepts_objects_carrying_fault_ids():
    class F:
        def __init__(self, fault_id):
            self.fault_id = fault_id
    assert precision_recall([F("F1")], {"F1"}) == (1.0, 1.0)


def test_latex_escapes_underscores_in_identifiers():
    assert r"org\_id" in to_latex([{"col": "org_id"}], "c", "l")


def test_latex_carries_caption_and_label():
    out = to_latex([{"a": 1}], "A caption", "tab:x")
    assert "A caption" in out and r"\label{tab:x}" in out


def test_latex_uses_booktabs_rules():
    out = to_latex([{"a": 1}], "c", "l")
    assert r"\toprule" in out and r"\bottomrule" in out


def test_write_csv_keeps_the_given_column_order(tmp_path):
    path = tmp_path / "x.csv"
    write_csv(path, E3_HEADER, [{k: k for k in E3_HEADER}])
    assert next(csv.reader(path.open())) == E3_HEADER


def test_driver_writes_e3_csv_with_stable_column_order(tmp_path, pg_dsn):
    from tools.run_experiment import main
    main(["--subject", "fixture", "--experiment", "E3",
          "--dsn", pg_dsn, "--out", str(tmp_path)])
    with (tmp_path / "E3-fixture.csv").open() as fh:
        assert next(csv.reader(fh)) == E3_HEADER


def test_driver_e3_reports_the_known_fixture_findings(tmp_path, pg_dsn):
    from tools.run_experiment import main
    main(["--subject", "fixture", "--experiment", "E3",
          "--dsn", pg_dsn, "--out", str(tmp_path)])
    rows = list(csv.DictReader((tmp_path / "E3-fixture.csv").open()))
    by_table = {r["table"]: r for r in rows}
    assert "rls_enabled_no_policy" in by_table["note"]["flags"]
    assert by_table["doc"]["forced"] == "False"


def test_driver_e4_detects_every_db_fault(tmp_path, pg_dsn):
    from tools.run_experiment import main
    main(["--subject", "fixture", "--experiment", "E4",
          "--dsn", pg_dsn, "--out", str(tmp_path)])
    rows = list(csv.DictReader((tmp_path / "E4-fixture.csv").open()))
    detected = {r["fault_id"] for r in rows if r["detected"] == "True"}
    assert {"F1", "F2", "F3", "F4"} <= detected
