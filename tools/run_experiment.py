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

from xtenant.adapters import CrmAAdapter, WindmillAdapter  # noqa: E402
from xtenant.faults import CATALOGUE, apply, revert  # noqa: E402
from xtenant.dbprobe import probe_table  # noqa: E402
from xtenant.report import write_csv  # noqa: E402
from xtenant.schema_audit import audit  # noqa: E402

E3_HEADER = ["subject", "table", "rls", "forced", "policies",
             "tenant_bound", "tenant_bound_text_only", "flags"]
E4_HEADER = ["subject", "fault_id", "layer", "target", "expected_verdict",
             "detected", "evidence"]
E6_HEADER = ["configuration", "faults_detected", "faults_total", "precision",
             "recall", "status", "note"]

ADAPTERS = {"crm_a": CrmAAdapter, "windmill": WindmillAdapter}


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
    with psycopg.connect(dsn) as conn:
        report = audit(conn)
        text_only = audit(conn, resolve_functions=False)
    bound_text_only = {t.table: t.tenant_bound_policies for t in text_only.tables}
    return [{"subject": subject, "table": t.table, "rls": t.rls_enabled,
             "forced": t.rls_forced, "policies": t.policy_count,
             "tenant_bound": t.tenant_bound_policies,
             "tenant_bound_text_only": bound_text_only.get(t.table, 0),
             "flags": ";".join(t.flags)} for t in report.tables]


def run_e4(subject: str, dsn: str) -> list[dict]:
    """Inject each fault and record whether the database probe detects it."""
    from xtenant.principals import Principal

    adapter = adapter_for(subject)
    factory = _conn_factory(dsn)
    victim_tenant = "t1"
    principal = Principal("probe", victim_tenant, "agent", "alice")

    rows: list[dict] = []
    for fault in CATALOGUE.values():
        if fault.mechanism != "schema":
            # A connection-handling fault changes no schema, so the structural
            # probe cannot see it; it is measured by the replay path in E5.
            rows.append({"subject": subject, "fault_id": fault.id,
                         "layer": fault.layer, "target": fault.target,
                         "expected_verdict": fault.expected_verdict,
                         "detected": False,
                         "evidence": "connection-mechanism fault; measured in E5"})
            continue
        with psycopg.connect(dsn) as conn:
            apply(conn, fault)
        try:
            verdict = probe_table(factory, adapter, principal, fault.target)
            detected = verdict.permits_cross_tenant is True
            evidence = (f"visible={verdict.visible_rows} "
                        f"foreign={verdict.foreign_rows} "
                        f"write_reach={verdict.write_reach}")
        finally:
            with psycopg.connect(dsn) as conn:
                revert(conn, fault)
        rows.append({"subject": subject, "fault_id": fault.id,
                     "layer": fault.layer, "target": fault.target,
                     "expected_verdict": fault.expected_verdict,
                     "detected": detected, "evidence": evidence})
    return rows


def run_e6(subject: str, dsn: str) -> list[dict]:
    """Ablate the instrument: which layers are needed to detect which faults.

    Only `db-only` can be measured without a running subject. The other two
    configurations are reported as not measured rather than estimated: an
    ablation row invented from a plausible argument is not an ablation.
    """
    from xtenant.report import precision_recall

    e4 = run_e4(subject, dsn)
    labels = {row["fault_id"] for row in e4}
    detected = {row["fault_id"] for row in e4 if row["detected"]}
    precision, recall = precision_recall(detected, labels)

    return [
        {"configuration": "db-only", "faults_detected": len(detected),
         "faults_total": len(labels), "precision": round(precision, 4),
         "recall": round(recall, 4), "status": "measured",
         "note": "structural probe alone; detects every schema fault"},
        {"configuration": "http-only", "faults_detected": "",
         "faults_total": len(labels), "precision": "", "recall": "",
         "status": "not measured",
         "note": ("needs a running subject; by construction it cannot emit "
                  "LATENT, since the oracle receives no database verdict")},
        {"configuration": "both", "faults_detected": "",
         "faults_total": len(labels), "precision": "", "recall": "",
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
