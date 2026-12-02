# XTENANT Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build an instrument that measures tenant-isolation enforcement at both the application and database layers, run it on real subjects, and write the 8–11 page paper the results support.

**Architecture:** Two independent probes and a joining oracle. The DB probe connects as the application's own database role with a principal's identity context and measures what the database alone permits; the APP probe replays captured requests across principal pairs over HTTP. Results join on `(resource, principal pair)` — never by correlating logs or timestamps — and the four-cell oracle assigns a verdict. Per-tenant unique markers in synthetic fixtures make leak detection exact rather than response-similarity based.

**Tech Stack:** Python 3.12, `psycopg` 3, `httpx`, Playwright (capture only), pytest, Postgres 17 in Docker, LaTeX.

**Spec:** `SPEC.md` (alongside `SELECTION-RULE.md` and `FINDINGS-rls-subjects.md`)

## Global Constraints

- No real personal data anywhere. `lead-lists/` is banned from this project. All tenants, users and records are synthetic.
- Subject repositories live in gitignored `.work/`, are read as data, and are executed only inside a disposable container with no network egress, never from a directory holding our own scripts.
- BACScan carries **no licence**: run and cite it; never fork, modify or redistribute it. Request written permission from the authors at project start.
- Third-party findings are disclosed to that project before submission. No unfixed third-party finding is published with exploitation detail.
- `paper/main.tex` contains no owner, organisation, repository, role name, ARN, account id, credential or email address. Subject A is "a commercial multi-tenant CRM"; Subject B is "a second commercial deployment".
- Write probes always execute inside a transaction that is rolled back.
- Paper: 8–11 pages; ≥30 references, **every one with a DOI**; the abstract's final sentence is the artifact repository URL.
- Commits are authored by the user only; no AI co-author trailer.

## Review Focus

1. **A subject with no RLS at all** (every Group C app): the structural audit must report "no database enforcement" as a finding, not crash or emit an empty report that reads as "clean".
2. **NULL in the tenant column**: a row whose tenant is NULL must never be counted as same-tenant. Silent NULL handling would hide real foreign rows.
3. **An unset identity GUC**: `current_setting('session.user')` raises when unset, so a policy error must be classified distinctly from "zero rows visible" — otherwise a crash reads as perfect isolation.
4. **Identical usernames across tenants** (windmill permits this): principal identity must be tenant-qualified everywhere, or probe results are attributed to the wrong tenant.
5. **Non-destructiveness of the write probe**: rollback must be verified by more than a row count — sequences, triggers and audit tables can retain effects a `ROLLBACK` does not undo.

---

### Task 1: Principal lattice

**Files:**
- Create: `xtenant/principals.py`
- Test: `tests/test_principals.py`

**Interfaces:**
- Produces: `Principal(id, tenant, role, user, session_kind="normal")` frozen dataclass; `Pair(attacker, victim, axis)`; `axis_of(a, v) -> str` returning one of `"TAC" | "VAC" | "HAC" | "SAME"`; `ordered_pairs(principals) -> list[Pair]`.

- [ ] **Step 1: Write the failing tests**

```python
def test_axis_tac_dominates_role_difference():
    a = Principal("a", tenant="t1", role="admin", user="alice")
    v = Principal("v", tenant="t2", role="agent", user="bob")
    assert axis_of(a, v) == "TAC"

def test_axis_vac_same_tenant_different_role():
    assert axis_of(Principal("a","t1","admin","alice"),
                   Principal("v","t1","agent","bob")) == "VAC"

def test_axis_hac_same_tenant_same_role_different_user():
    assert axis_of(Principal("a","t1","agent","alice"),
                   Principal("v","t1","agent","bob")) == "HAC"

def test_same_username_in_two_tenants_is_cross_tenant():
    # Review Focus 4: windmill permits identical usernames per workspace
    assert axis_of(Principal("a","t1","agent","alice"),
                   Principal("v","t2","agent","alice")) == "TAC"

def test_ordered_pairs_excludes_self_and_is_directional():
    ps = [Principal("a","t1","agent","alice"), Principal("b","t2","agent","bob")]
    pairs = ordered_pairs(ps)
    assert len(pairs) == 2
    assert all(p.attacker != p.victim for p in pairs)
```

- [ ] **Step 2: Run to verify failure** — `pytest tests/test_principals.py -v`, expect `ImportError`.
- [ ] **Step 3: Implement `xtenant/principals.py`** with the signatures above. TAC is checked before VAC and HAC.
- [ ] **Step 4: Run to verify pass** — `pytest tests/test_principals.py -v`.
- [ ] **Step 5: Commit** — `git commit -m "feat: principal lattice with tenant axis"`

---

### Task 2: Postgres test fixture

**Files:**
- Create: `repro/docker-compose.yml`, `tests/conftest.py`, `tests/fixtures/minimal_rls.sql`
- Test: `tests/test_fixture.py`

**Interfaces:**
- Produces: pytest fixture `pg(request)` yielding a `psycopg.Connection` to a throwaway database; fixture `pg_as(role, context: dict[str,str])` yielding a connection as `role` with each `context` key applied via `set_config(key, value, false)`. `tests/fixtures/minimal_rls.sql` defines tables `doc` (tenant-bound policy), `note` (RLS enabled, **no policy**), `log` (tenant column, **no RLS**), roles `app_user` and `app_admin` (the latter `BYPASSRLS`), and seeds two tenants with per-tenant unique markers.

- [ ] **Step 1: Write the failing test**

```python
def test_fixture_isolates_tenants(pg_as):
    with pg_as("app_user", {"session.tenant": "t1"}) as c:
        rows = c.execute("select marker from doc").fetchall()
    assert all(r[0].startswith("t1-") for r in rows)
```

- [ ] **Step 2: Run to verify failure** — expect fixture-not-found.
- [ ] **Step 3: Implement the compose file, conftest fixtures and `minimal_rls.sql`.** Postgres 17; database created and dropped per session.
- [ ] **Step 4: Run to verify pass** — `pytest tests/test_fixture.py -v`.
- [ ] **Step 5: Commit** — `git commit -m "test: throwaway postgres fixture with known RLS shapes"`

---

### Task 3: Structural audit (C1)

**Files:**
- Create: `xtenant/schema_audit.py`
- Test: `tests/test_schema_audit.py`

**Interfaces:**
- Consumes: Task 2 fixtures.
- Produces: `TableAudit(table, rls_enabled, rls_forced, policy_count, tenant_bound_policies, tenant_column, flags)`; `StructuralReport(tables, bypassrls_roles, flags)`; `audit(conn, tenant_columns=("tenant_id","organization_id","workspace_id")) -> StructuralReport`.
- Flag vocabulary, fixed here and used by every later task: `rls_enabled_no_policy`, `tenant_column_no_tenant_bound_policy`, `force_rls_absent`, `bypassrls_role`, `rls_absent_with_tenant_column`.

A policy counts as tenant-bound if the tenant column appears in an equality or `IN` test in `pg_policies.qual`/`with_check`, **or** in the body of any function that expression calls, resolved one level deep via `pg_get_functiondef`. Without that resolution Subject A scores 2 of 67 instead of ~39 of 67 — see `FINDINGS-rls-subjects.md`.

- [ ] **Step 1: Write the failing tests**

```python
def test_flags_rls_enabled_but_no_policy(pg):
    r = audit(pg)
    assert "rls_enabled_no_policy" in table_of(r, "note").flags

def test_flags_tenant_column_without_rls(pg):
    assert "rls_absent_with_tenant_column" in table_of(r := audit(pg), "log").flags

def test_reports_force_rls_absent(pg):
    assert "force_rls_absent" in table_of(audit(pg), "doc").flags

def test_reports_bypassrls_roles(pg):
    assert "app_admin" in audit(pg).bypassrls_roles

def test_tenant_binding_resolved_through_function(pg):
    # the predicate lives inside a SECURITY DEFINER function, as in Subject A
    assert table_of(audit(pg), "doc_via_fn").tenant_bound_policies == 1

def test_subject_with_no_rls_reports_finding_not_empty(pg_no_rls):
    # Review Focus 1
    r = audit(pg_no_rls)
    assert r.flags and "no_database_enforcement" in r.flags
```

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Implement `audit()`** reading `pg_class.relrowsecurity`/`relforcerowsecurity`, `pg_policies`, `pg_roles.rolbypassrls`, `information_schema.columns`. Add `doc_via_fn` and a no-RLS database to the Task 2 fixtures.
- [ ] **Step 4: Run to verify pass.**
- [ ] **Step 5: Commit** — `git commit -m "feat: structural RLS audit with one-level function resolution"`

---

### Task 4: Adapter protocol and the two first-party adapters

**Files:**
- Create: `xtenant/adapters/base.py`, `xtenant/adapters/crm_a.py`, `xtenant/adapters/windmill.py`
- Test: `tests/test_adapters.py`

**Interfaces:**
- Consumes: `Principal` (Task 1).
- Produces: `Adapter` protocol with `name: str`, `db_role() -> str`, `identity_context(p) -> dict[str, str]`, `tenant_column(table) -> str | None`, `session_headers(p) -> dict[str, str]`, `resources() -> list[str]`.
- `CrmAAdapter.identity_context` returns `{"request.jwt.claims": json.dumps({"sub": p.user, "role": "authenticated"})}` and `db_role()` returns `"authenticated"`.
- `WindmillAdapter.identity_context` returns keys `session.user`, `session.groups`, `session.pgroups`, `session.folders_read`, `session.folders_write` and `db_role()` returns `"windmill_user"`. It carries **no workspace key, because windmill defines none** — asserted by a test so the finding cannot silently rot.

- [ ] **Step 1: Write the failing tests**

```python
def test_crm_a_identity_context_carries_jwt_sub():
    ctx = CrmAAdapter().identity_context(Principal("p","org1","agent","11111111-..."))
    assert json.loads(ctx["request.jwt.claims"])["sub"] == "11111111-..."

def test_windmill_context_has_no_workspace_key():
    # the architectural finding, pinned
    assert not any("workspace" in k for k in
                   WindmillAdapter().identity_context(P).keys())

def test_adapters_satisfy_protocol():
    for a in (CrmAAdapter(), WindmillAdapter()):
        assert isinstance(a, Adapter)
```

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Implement the protocol and both adapters.**
- [ ] **Step 4: Run to verify pass.**
- [ ] **Step 5: Commit** — `git commit -m "feat: adapter protocol with Subject A and windmill adapters"`

---

### Task 5: DB-layer probe (C3)

**Files:**
- Create: `xtenant/dbprobe.py`
- Test: `tests/test_dbprobe.py`

**Interfaces:**
- Consumes: `Adapter` (Task 4), `Principal` (Task 1), Task 2 fixtures.
- Produces: `DbVerdict(table, principal, visible_rows, foreign_rows, write_reach, policy_error, permits_cross_tenant)`; `probe_table(conn_factory, adapter, principal, table) -> DbVerdict`; `probe_all(conn_factory, adapter, principals, tables) -> list[DbVerdict]`.
- `foreign_rows` counts visible rows whose tenant column differs from `principal.tenant`; a NULL tenant counts as foreign. `permits_cross_tenant` is `foreign_rows > 0`. `policy_error` is set when evaluation raised, and leaves the counts `None`.

- [ ] **Step 1: Write the failing tests**

```python
def test_tenant_bound_policy_shows_no_foreign_rows(pg_factory):
    v = probe_table(pg_factory, FixtureAdapter(), P_T1, "doc")
    assert v.foreign_rows == 0 and v.visible_rows > 0

def test_table_without_policy_is_flagged_permitting(pg_factory):
    assert probe_table(pg_factory, FixtureAdapter(), P_T1, "log").permits_cross_tenant

def test_null_tenant_counts_as_foreign(pg_factory):
    # Review Focus 2
    insert_row(tenant=None)
    assert probe_table(pg_factory, FixtureAdapter(), P_T1, "log").foreign_rows >= 1

def test_unset_identity_guc_records_policy_error_not_zero_rows(pg_factory):
    # Review Focus 3
    v = probe_table(pg_factory, BrokenContextAdapter(), P_T1, "doc")
    assert v.policy_error is not None and v.visible_rows is None

def test_write_probe_is_rolled_back(pg_factory):
    before = row_snapshot(pg_factory, "doc")
    probe_table(pg_factory, FixtureAdapter(), P_T1, "doc")
    assert row_snapshot(pg_factory, "doc") == before

def test_write_probe_leaves_no_sequence_or_audit_side_effect(pg_factory):
    # Review Focus 5
    before = (sequence_value(pg_factory, "doc_id_seq"), audit_count(pg_factory))
    probe_table(pg_factory, FixtureAdapter(), P_T1, "doc")
    assert (sequence_value(pg_factory, "doc_id_seq"), audit_count(pg_factory)) == before
```

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Implement `probe_table`.** Connect as `adapter.db_role()`, apply each `identity_context` entry with `set_config(key, value, true)` inside one transaction, measure `SELECT` visibility, attempt a no-op `UPDATE` to obtain `cursor.rowcount` as `write_reach`, then always `ROLLBACK`.
- [ ] **Step 4: Run to verify pass.**
- [ ] **Step 5: Commit** — `git commit -m "feat: database-layer tenant probe, writes always rolled back"`

---

### Task 6: Four-cell oracle (C5)

**Files:**
- Create: `xtenant/oracle.py`
- Test: `tests/test_oracle.py`

**Interfaces:**
- Consumes: `DbVerdict` (Task 5), `ReplayResult` (Task 8), `Pair` (Task 1).
- Produces: `classify(app_permits: bool, db_permits: bool) -> str` returning `"DEFENDED" | "LATENT" | "BROKEN_FEATURE" | "BREACH"`; `Finding(resource, pair, verdict, app_evidence, db_evidence)`; `join(app_results, db_results) -> list[Finding]` keyed on `(resource, pair)`.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.parametrize("app,db,expected", [
    (False, False, "DEFENDED"),
    (False, True,  "LATENT"),
    (True,  False, "BROKEN_FEATURE"),
    (True,  True,  "BREACH"),
])
def test_four_cells(app, db, expected):
    assert classify(app, db) == expected

def test_join_only_pairs_matching_resource_and_pair():
    assert len(join([app_r("doc", PAIR_A)], [db_r("note", PAIR_A)])) == 0

def test_join_skips_db_results_with_policy_error():
    assert join([app_r("doc", PAIR_A)], [db_r_error("doc", PAIR_A)]) == []
```

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Implement `classify` and `join`.** A `policy_error` DB result yields no finding and is counted separately.
- [ ] **Step 4: Run to verify pass.**
- [ ] **Step 5: Commit** — `git commit -m "feat: four-cell tenant isolation oracle"`

---

### Task 7: Synthetic tenant provisioning (C2)

**Files:**
- Create: `xtenant/provision.py`, `xtenant/markers.py`
- Test: `tests/test_provision.py`

**Interfaces:**
- Consumes: `Adapter` (Task 4).
- Produces: `marker(tenant, resource, n) -> str` producing `"<tenant>-<resource>-<n>-<8 hex>"` from a seeded RNG; `provision(adapter, tenants=2, roles_per_tenant=3, operator=True) -> list[Principal]`.
- Every seeded record carries a marker, so a leak is detected by exact string presence rather than response similarity.

- [ ] **Step 1: Write the failing tests**

```python
def test_markers_are_unique_per_tenant_and_deterministic():
    assert marker("t1","doc",1) != marker("t2","doc",1)
    assert marker("t1","doc",1) == marker("t1","doc",1)

def test_provision_yields_operator_and_two_tenants():
    ps = provision(FixtureAdapter())
    assert {p.tenant for p in ps} >= {"t1","t2"}
    assert any(p.session_kind == "service" for p in ps)

def test_no_real_data_in_seeded_records():
    assert all(is_synthetic(r) for r in seeded_records(FixtureAdapter()))
```

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Implement both modules.** Seeded RNG so a run is reproducible.
- [ ] **Step 4: Run to verify pass.**
- [ ] **Step 5: Commit** — `git commit -m "feat: synthetic tenant provisioning with per-tenant markers"`

---

### Task 8: HTTP capture and replay (C4)

**Files:**
- Create: `xtenant/capture.py`, `xtenant/replay.py`
- Test: `tests/test_replay.py`

**Interfaces:**
- Consumes: `Adapter`, `Principal`, `marker` (Task 7).
- Produces: `Request(method, path, query, headers, body, principal_id, resource)`; `capture(adapter, principal) -> list[Request]`; `ReplayResult(request, as_principal, status, permitted, leaked_markers)`; `replay(request, as_principal, adapter) -> ReplayResult`.
- `permitted` is `status < 400 and leaked_markers != []` — a 200 that contains none of the victim's markers is not a leak.

- [ ] **Step 1: Write the failing tests**

```python
def test_replay_substitutes_only_the_session(httpx_mock):
    r = replay(REQ_VICTIM, P_ATTACKER, FixtureAdapter())
    assert r.request.path == REQ_VICTIM.path

def test_leak_requires_victim_marker_not_just_200(httpx_mock):
    httpx_mock.add_response(status_code=200, text="{}")
    assert replay(REQ_VICTIM, P_ATTACKER, FixtureAdapter()).permitted is False

def test_marker_in_body_is_a_leak(httpx_mock):
    httpx_mock.add_response(status_code=200, text=f'{{"x":"{MARKER_T2}"}}')
    assert replay(REQ_VICTIM, P_ATTACKER, FixtureAdapter()).permitted is True
```

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Implement capture (Playwright, recorded to JSON) and replay (`httpx`).** Capture writes a corpus file; replay is pure HTTP and never launches a browser.
- [ ] **Step 4: Run to verify pass.**
- [ ] **Step 5: Commit** — `git commit -m "feat: request capture and cross-principal replay with marker oracle"`

---

### Task 9: Seeded fault catalogue (C6)

**Files:**
- Create: `tools/seed_faults.py`, `xtenant/faults.py`
- Test: `tests/test_faults.py`

**Interfaces:**
- Produces: `Fault(id, layer, description, apply_sql, revert_sql, expected_verdict)`; `CATALOGUE: list[Fault]` with at least `F1` drop a policy's tenant predicate, `F2` disable RLS on one table, `F3` grant `BYPASSRLS` to the app role, `F4` replace a tenant-bound policy with `USING (true)`, `F5` set an identity GUC session-wide instead of transaction-locally (the pooling hazard), each with its `expected_verdict`; `apply(conn, fault)` / `revert(conn, fault)`.

- [ ] **Step 1: Write the failing tests**

```python
def test_every_fault_reverts_to_identical_catalogue_state(pg):
    for f in CATALOGUE:
        before = audit(pg)
        apply(pg, f); revert(pg, f)
        assert audit(pg) == before

def test_f1_produces_expected_verdict(pg_factory):
    apply(pg, CATALOGUE["F1"])
    assert probe_table(pg_factory, FixtureAdapter(), P_T1, "doc").permits_cross_tenant

def test_catalogue_covers_both_layers():
    assert {f.layer for f in CATALOGUE} == {"DB", "APP"}
```

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Implement the catalogue and apply/revert.** Each fault is reverted by its own SQL, never by restoring a dump.
- [ ] **Step 4: Run to verify pass.**
- [ ] **Step 5: Commit** — `git commit -m "feat: seeded BTAC fault catalogue with verified revert"`

---

### Task 10: Experiment driver and result tables

**Files:**
- Create: `tools/run_experiment.py`, `xtenant/report.py`
- Test: `tests/test_report.py`

**Interfaces:**
- Consumes: every prior module.
- Produces: CLI `python tools/run_experiment.py --subject <name> --experiment E3|E4|E5` writing `results/<experiment>-<subject>.csv`; `to_latex(rows, caption, label) -> str` emitting a `booktabs` tabular; `precision_recall(findings, labels) -> tuple[float, float]`.

- [ ] **Step 1: Write the failing tests**

```python
def test_precision_recall_matches_hand_computed_example():
    assert precision_recall(FINDINGS_FIXTURE, LABELS_FIXTURE) == (1.0, 0.75)

def test_latex_escapes_underscores_in_identifiers():
    assert r"org\_id" in to_latex([{"col": "org_id"}], "c", "l")

def test_driver_writes_csv_with_stable_column_order(tmp_path):
    main(["--subject","fixture","--experiment","E3","--out",str(tmp_path)])
    assert header_of(tmp_path/"E3-fixture.csv") == EXPECTED_HEADER
```

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Implement the driver and `report.py`.**
- [ ] **Step 4: Run to verify pass.**
- [ ] **Step 5: Commit** — `git commit -m "feat: experiment driver emitting csv and latex tables"`

---

### Task 11: E1 — reproduce the base paper

**Files:**
- Create: `repro/bacscan/README.md`, `results/E1-bacscan-reproduction.csv`, `repro/bacscan/run.sh`
- Test: `tests/test_e1_reproduction.py`

**Interfaces:**
- Produces: `results/E1-bacscan-reproduction.csv` with columns `set,metric,published,measured,delta`.

Run the unmodified BACScan artifact on its own ground-truth set inside the container. Published targets to reproduce: MBAC precision 100.00 / recall 92.98; RBAC precision 81.82 / recall 87.80.

- [ ] **Step 1: Write the failing test**

```python
def test_every_published_figure_within_two_points_or_explained():
    for row in read_csv("results/E1-bacscan-reproduction.csv"):
        assert abs(row.measured - row.published) <= 2.0 or row.explanation
```

- [ ] **Step 2: Run to verify failure** — no CSV yet.
- [ ] **Step 3: Write `repro/bacscan/run.sh`** (clone into an isolated directory, `uv sync`, Elasticsearch, Playwright chromium, run against the ground-truth set), record results, write the CSV with an `explanation` column for any deviation.
- [ ] **Step 4: Run to verify pass.**
- [ ] **Step 5: Commit** — `git commit -m "exp: reproduce BACScan published precision and recall"`

---

### Task 12: E3 and E5 — structural audit and field study

**Files:**
- Create: `results/E3-structural.csv`, `results/E5-field.csv`, `DISCLOSURE.md`
- Test: `tests/test_e3_e5.py`

**Interfaces:**
- Produces: `results/E3-structural.csv` (`subject,table,rls,forced,policies,tenant_bound,flags`) and `results/E5-field.csv` (`subject,resource,pair_axis,verdict,evidence_ref`).

- [ ] **Step 1: Write the failing tests**

```python
def test_every_e5_verdict_has_reproducible_evidence():
    for r in read_csv("results/E5-field.csv"):
        assert pathlib.Path(r.evidence_ref).exists()

def test_no_third_party_breach_published_before_disclosure():
    for r in read_csv("results/E5-field.csv"):
        if r.verdict == "BREACH" and is_third_party(r.subject):
            assert disclosure_recorded(r.subject, r.resource)

def test_paper_facing_results_contain_no_identifying_strings():
    assert not any(s in read("results/E5-field.csv") for s in BANNED_IDENTIFIERS)
```

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Run E3 across all live subjects and E5 across windmill, Subject A and Subject B**; open `DISCLOSURE.md` with a dated entry per third-party finding.
- [ ] **Step 4: Run to verify pass.**
- [ ] **Step 5: Commit** — `git commit -m "exp: structural audit and field study results"`

---

### Task 13: E4 and E6 — labelled oracle, baselines, registered ablation

**Files:**
- Create: `PREDICTION.md`, `results/E4-labelled.csv`, `results/E6-ablation.csv`
- Test: `tests/test_e4_e6.py`

**Interfaces:**
- Produces: `results/E4-labelled.csv` (`tool,fault_id,detected,tp,fp,fn`) and `results/E6-ablation.csv` (`configuration,faults_detected,precision,recall`).

`PREDICTION.md` is committed **before** E6 runs and states, for each ablation configuration, the expected outcome. The paper reports it verbatim whether confirmed or refuted.

- [ ] **Step 1: Write the failing tests**

```python
def test_prediction_committed_before_ablation_results():
    assert git_commit_time("PREDICTION.md") < git_commit_time("results/E6-ablation.csv")

def test_xtenant_detects_a_fault_class_no_baseline_detects():
    rows = read_csv("results/E4-labelled.csv")
    assert any(detected_only_by("xtenant", f, rows) for f in FAULT_IDS)

def test_latent_class_is_detected_only_with_db_layer_enabled():
    abl = read_csv("results/E6-ablation.csv")
    assert row(abl, "http-only").faults_detected < row(abl, "both").faults_detected
```

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Commit `PREDICTION.md`, then run E4 (XTENANT, BACScan, Burp+Autorize over the fault catalogue) and E6 (http-only, db-only, both).**
- [ ] **Step 4: Run to verify pass.**
- [ ] **Step 5: Commit** — `git commit -m "exp: labelled oracle, baselines and registered ablation"`

---

### Task 14: Paper scaffold and number-consistency gate

**Files:**
- Create: `paper/main.tex`, `paper/refs.bib`, `tools/check_consistency.py`
- Test: `tests/test_paper_gates.py`

**Interfaces:**
- Produces: `check_consistency(tex_path, results_dir) -> list[str]` returning one message per number in the paper that no results file supports. Every reported figure is written as `\result{<key>}` resolved from `results/`.

- [ ] **Step 1: Write the failing tests**

```python
def test_every_result_macro_resolves_to_a_results_file():
    assert check_consistency("paper/main.tex", "results/") == []

def test_at_least_thirty_references_all_with_doi():
    entries = parse_bib("paper/refs.bib")
    assert len(entries) >= 30
    assert all(e.get("doi") for e in entries)

def test_abstract_last_sentence_is_the_repository_url():
    assert abstract_sentences("paper/main.tex")[-1].strip().endswith(REPO_URL)

def test_no_banned_identifier_in_paper():
    assert not any(s in read("paper/main.tex") for s in BANNED_IDENTIFIERS)
```

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Implement the scaffold and `check_consistency.py`.** Sections: I Introduction; II Background and base paper; III The tenant axis (BTAC, threat model, lattice); IV XTENANT design; V Implementation; VI Evaluation E1–E6; VII Discussion and limitations; VIII Related work; IX Conclusion.
- [ ] **Step 4: Run to verify pass.**
- [ ] **Step 5: Commit** — `git commit -m "docs: paper scaffold with number-consistency gate"`

---

### Task 15: Write the paper

**Files:**
- Modify: `paper/main.tex`
- Test: `tests/test_paper_gates.py` (extended)

**Interfaces:**
- Consumes: every results file and `check_consistency` (Task 14).

- [ ] **Step 1: Write the failing gate tests**

```python
def test_page_count_within_eight_to_eleven():
    assert 8 <= pdf_pages("paper/main.pdf") <= 11

def test_every_experiment_has_a_results_subsection():
    for e in ("E1","E2","E3","E4","E5","E6"):
        assert section_for(e, "paper/main.tex")

def test_negative_result_is_reported():
    assert "PREDICTION" in read("paper/main.tex") or prediction_quoted()
```

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Draft all nine sections**, every figure via `\result{}`, the E6 prediction quoted verbatim with its outcome, and the population caveat from `SELECTION-RULE.md` in the threats-to-validity section.
- [ ] **Step 4: Run `pdflatex` and the gates to verify pass.**
- [ ] **Step 5: Commit** — `git commit -m "docs: full paper draft"`

---

### Task 16: Register-flagging pass and submission package

**Files:**
- Create: `tools/flag_register.py`, `REVIEW.md`
- Test: `tests/test_register.py`

**Interfaces:**
- Produces: `flag_register(tex_path) -> list[Flag]` where `Flag(line, phrase, reason)` marks AI-register phrasing in the abstract, introduction and conclusion. It **flags only** — it never rewrites. The author rewrites those passages.

- [ ] **Step 1: Write the failing test**

```python
def test_flags_known_register_phrases():
    flags = flag_register_text("In today's rapidly evolving landscape, we delve into...")
    assert {f.phrase for f in flags} >= {"rapidly evolving", "delve into"}

def test_flagger_does_not_modify_the_file(tmp_path):
    before = read(p := copy_tex(tmp_path)); flag_register(p); assert read(p) == before
```

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Implement the flagger; write `REVIEW.md`** recording what each experiment showed, which claims rest on first-party subjects only, and every limitation already known.
- [ ] **Step 4: Run to verify pass; hand the flag list to the author.**
- [ ] **Step 5: Commit** — `git commit -m "docs: register flagging and review record"`

---

## Self-review notes

- **Spec coverage:** C1→T3, C2→T7, C3→T5, C4→T8, C5→T6, C6→T9, C7→T13. E1→T11, E2→already produced by `tools/select_subjects.py` (reported in T12's CSV), E3/E5→T12, E4/E6→T13. Paper requirements→T14–T16. Threat model→T1 (axis) and T4 (identity context).
- **Review Focus coverage:** (1) T3 `test_subject_with_no_rls_reports_finding_not_empty`; (2) T5 `test_null_tenant_counts_as_foreign`; (3) T5 `test_unset_identity_guc_records_policy_error_not_zero_rows`; (4) T1 `test_same_username_in_two_tenants_is_cross_tenant`; (5) T5 `test_write_probe_leaves_no_sequence_or_audit_side_effect`.
- **Type consistency:** `DbVerdict.permits_cross_tenant` feeds `classify(db_permits=…)`; `ReplayResult.permitted` feeds `classify(app_permits=…)`; both joined on `(resource, Pair)`. Flag vocabulary fixed in T3 and reused in T12.
- **Known gap, deliberate:** E2's population run predates this plan and is not re-derived by a task; T12's test asserts its CSV is present and its caveat is carried into the paper.
