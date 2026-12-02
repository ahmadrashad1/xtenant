#!/usr/bin/env python3
"""Run one experiment against one subject and write its results CSV.

Usage:
    python tools/run_experiment.py --subject fixture --experiment E3 --dsn ...

E3  structural audit of database-enforced isolation
E4  labelled oracle: inject each fault, see which the instrument detects
E5  field study, which needs a running application and a captured corpus
"""

from __future__ import annotations

import argparse
import pathlib
import sys

import psycopg

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from xtenant.adapters import (CrmAAdapter, DjangoCrmAdapter,  # noqa: E402
                              WindmillAdapter)
from xtenant.faults import CATALOGUE, apply, revert  # noqa: E402
from xtenant.dbprobe import probe_table  # noqa: E402
from xtenant.report import write_csv  # noqa: E402
from xtenant.schema_audit import audit  # noqa: E402

E3_HEADER = ["subject", "table", "rls", "forced", "policies",
             "tenant_bound", "tenant_bound_text_only", "flags"]
E4_HEADER = ["subject", "fault_id", "layer", "target", "expected_verdict",
             "detected", "is_control", "evidence"]
E6_HEADER = ["configuration", "faults_detected", "faults_total", "controls",
             "false_positives", "precision", "recall", "probe_errors",
             "status", "note"]

ADAPTERS = {"crm_a": CrmAAdapter, "windmill": WindmillAdapter,
            "djangocrm": DjangoCrmAdapter}

#: Tables with no fault injected, used as negative controls so precision can
#: fall below 1.0 (review finding I5). Each is scored tenant-bound by the
#: structural audit, so a detection on one is a false positive.
CONTROL_TABLES = {"fixture": ("doc", "doc_via_fn", "cast_bound", "ev")}


def _fixture_adapter():
    """The fixture schema's adapter, kept with the tests that define it."""
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tests"))
    from support import FixtureAdapter  # noqa: PLC0415
    return FixtureAdapter()


def adapter_for(subject: str):
    if subject in ADAPTERS:
        return ADAPTERS[subject]()
    if subject == "fixture":
        return _fixture_adapter()
    raise SystemExit(f"unknown subject: {subject}")


def _conn_factory(dsn: str):
    import contextlib

    def factory(role: str, context: dict[str, str]):
        @contextlib.contextmanager
        def _cm():
            with psycopg.connect(dsn) as conn:
                if role:
                    conn.execute(f'SET ROLE "{role}"')
                for key, value in context.items():
                    conn.execute("select set_config(%s, %s, true)", (key, value))
                try:
                    yield conn
                finally:
                    conn.rollback()
        return _cm()
    return factory


def run_e3(subject: str, dsn: str) -> list[dict]:
    """Audit twice: resolving functions, and text-only, to measure the gap."""
    candidates = adapter_for(subject).tenant_column_candidates()
    with psycopg.connect(dsn) as conn:
        report = audit(conn, tenant_columns=candidates)
        text_only = audit(conn, tenant_columns=candidates,
                          resolve_functions=False)
    bound_text_only = {t.table: t.tenant_referencing_policies for t in text_only.tables}
    return [{"subject": subject, "table": t.table, "rls": t.rls_enabled,
             "forced": t.rls_forced, "policies": t.policy_count,
             "tenant_bound": t.tenant_referencing_policies,
             "tenant_bound_text_only": bound_text_only.get(t.table, 0),
             "flags": ";".join(t.flags)} for t in report.tables]


def run_e4(subject: str, dsn: str) -> list[dict]:
    """Inject each fault, and also probe un-faulted tables as controls.

    Without controls, precision is forced to 1.0 by construction: every
    detection is of a fault we injected, so there is nothing a false positive
    could be. Review finding I5. The controls are tables whose policies the
    structural audit scores as tenant-bound, probed with no fault applied; any
    detection on one is a false positive.
    """
    from xtenant.principals import Principal

    adapter = adapter_for(subject)
    factory = _conn_factory(dsn)
    principal = Principal("probe", "t1", "agent", "alice")

    rows: list[dict] = []
    for fault in CATALOGUE.values():
        if fault.mechanism != "schema":
            rows.append({"subject": subject, "fault_id": fault.id,
                         "layer": fault.layer, "target": fault.target,
                         "expected_verdict": fault.expected_verdict,
                         "detected": False, "is_control": False,
                         "evidence": "connection-mechanism fault; measured in E5"})
            continue
        with psycopg.connect(dsn) as conn:
            apply(conn, fault)
        try:
            verdict = probe_table(factory, adapter, principal, fault.target)
            detected = verdict.permits_cross_tenant is True
            evidence = (f"visible={verdict.visible_rows} "
                        f"foreign={verdict.foreign_rows} "
                        f"write_reach={verdict.write_reach} "
                        f"foreign_write={verdict.foreign_write_reach}")
            if verdict.failed:
                evidence = (f"policy_error={verdict.policy_error} "
                            f"instrument_error={verdict.instrument_error}")
        finally:
            with psycopg.connect(dsn) as conn:
                revert(conn, fault)
        rows.append({"subject": subject, "fault_id": fault.id,
                     "layer": fault.layer, "target": fault.target,
                     "expected_verdict": fault.expected_verdict,
                     "detected": detected, "is_control": False,
                     "evidence": evidence})

    for target in CONTROL_TABLES.get(subject, ()):
        verdict = probe_table(factory, adapter, principal, target)
        rows.append({
            "subject": subject, "fault_id": f"C-{target}", "layer": "DB",
            "target": target, "expected_verdict": "DEFENDED",
            "detected": verdict.permits_cross_tenant is True,
            "is_control": True,
            "evidence": (f"visible={verdict.visible_rows} "
                         f"foreign={verdict.foreign_rows} "
                         f"foreign_write={verdict.foreign_write_reach}")})
    return rows


def run_e6(subject: str, dsn: str) -> list[dict]:
    """Ablate the instrument: which layers detect which faults.

    Only `db-only` can be measured without a running subject. The others are
    reported as not measured rather than estimated: an ablation row invented
    from a plausible argument is not an ablation.
    """
    e4 = run_e4(subject, dsn)
    faults = [r for r in e4 if not r["is_control"]]
    controls = [r for r in e4 if r["is_control"]]
    true_positives = sum(r["detected"] for r in faults)
    false_positives = sum(r["detected"] for r in controls)
    errors = sum("instrument_error=" in str(r["evidence"])
                 and "instrument_error=None" not in str(r["evidence"])
                 for r in e4)
    precision = (true_positives / (true_positives + false_positives)
                 if (true_positives + false_positives) else 0.0)
    recall = true_positives / len(faults) if faults else 0.0

    return [
        {"configuration": "db-only", "faults_detected": true_positives,
         "faults_total": len(faults), "controls": len(controls),
         "false_positives": false_positives,
         "precision": round(precision, 4), "recall": round(recall, 4),
         "probe_errors": errors, "status": "measured",
         "note": "structural probe alone, scored against negative controls"},
        {"configuration": "http-only", "faults_detected": "",
         "faults_total": len(faults), "controls": "", "false_positives": "",
         "precision": "", "recall": "", "probe_errors": "",
         "status": "not measured",
         "note": ("needs a running subject; by construction it cannot emit "
                  "LATENT, since the oracle receives no database verdict")},
        {"configuration": "both", "faults_detected": "",
         "faults_total": len(faults), "controls": "", "false_positives": "",
         "precision": "", "recall": "", "probe_errors": "",
         "status": "not measured", "note": "needs a running subject"},
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--subject", required=True)
    parser.add_argument("--experiment", required=True,
                        choices=["E3", "E4", "E5", "E6"])
    parser.add_argument("--dsn", default=None,
                        help="Postgres DSN; required for E3 and E4")
    parser.add_argument("--out", default="results")
    args = parser.parse_args(argv)

    out = pathlib.Path(args.out) / f"{args.experiment}-{args.subject}.csv"

    if args.experiment == "E5":
        raise SystemExit(
            "E5 needs a running subject and a captured corpus; it is produced "
            "by the field-study task, not by this path yet")
    if not args.dsn:
        raise SystemExit(f"{args.experiment} needs --dsn")

    if args.experiment == "E3":
        write_csv(out, E3_HEADER, run_e3(args.subject, args.dsn))
    elif args.experiment == "E4":
        write_csv(out, E4_HEADER, run_e4(args.subject, args.dsn))
    else:
        write_csv(out, E6_HEADER, run_e6(args.subject, args.dsn))
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
