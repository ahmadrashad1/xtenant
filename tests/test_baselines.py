"""Module 4: what an HTTP-only tool can see, measured on the same corpus."""

import csv
import json
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
E5 = RESULTS / "E5-windmill.csv"
HTTP_ONLY = RESULTS / "E6-http-only-windmill.csv"


def test_bacscan_runner_never_modifies_the_artifact():
    text = (ROOT / "repro" / "bacscan" / "run.sh").read_text()
    for forbidden in ("sed -i", "git apply", "patch -p", "git checkout -B"):
        assert forbidden not in text


def test_baselines_record_states_what_was_and_was_not_run():
    text = (RESULTS / "BASELINES.md").read_text().lower()
    assert "zap" in text and "run" in text
    assert "not run" in text
    assert "burp" in text


@pytest.mark.skipif(not E5.exists(), reason="E5 has not been run")
def test_every_app_response_in_the_field_study_was_a_denial():
    """The measured fact the HTTP-only comparison rests on: not an argument
    about oracles, but what the application actually answered."""
    statuses = set()
    for row in csv.DictReader(E5.open()):
        evidence = json.loads((ROOT / row["evidence_ref"]).read_text())
        statuses.add(evidence["app"]["status"])
        assert evidence["app"]["permitted"] is False
    assert statuses and all(s >= 400 for s in statuses)


@pytest.mark.skipif(not HTTP_ONLY.exists(), reason="the arm has not been run")
def test_http_only_arm_finds_nothing_where_both_layers_find_latent():
    http_only = list(csv.DictReader(HTTP_ONLY.open()))
    assert http_only
    assert all(r["findings"] == "0" for r in http_only)
    latent = sum(r["verdict"] == "LATENT" for r in csv.DictReader(E5.open()))
    assert latent > 0
    assert any(int(r["both_layers_latent"]) == latent for r in http_only)
