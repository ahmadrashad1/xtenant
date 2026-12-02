# Submission Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Close every gate in `SUBMISSION-GATES.md` so the paper can be submitted to a DOI-indexed journal.

**Architecture:** Six modules. Each ends in a deliverable that stands on its own and is enforced by a test, so a module can be abandoned or deferred without stranding the others. Modules are ordered by implementation readiness, not by scientific weight: M1 and M2 need no new infrastructure, M3 needs a deployed subject, and M4–M6 depend on M3.

**Tech Stack:** Python 3.14, psycopg 3, httpx, pytest, Postgres 17 under podman, LaTeX.

**Spec:** `SPEC.md` for the research requirements; `SUBMISSION-GATES.md` for the open gates this plan closes. `REVIEW.md` records what is already measured.

## Global Constraints

- No real personal data anywhere. `lead-lists/` is banned from this project.
- Subject code is read as data and executed only inside a disposable container with no network egress, never from a directory holding our own scripts.
- BACScan carries no licence: run and cite, never fork, modify or redistribute.
- Third-party findings are disclosed before submission; `DISCLOSURE.md` governs.
- `paper/main.tex` contains no owner, organisation, repository, role name, ARN, account id, credential or email address. Commercial subjects are "a commercial multi-tenant CRM" and "a second commercial deployment".
- Paper: 8–11 pages; ≥30 references, **every one with a DOI**; the abstract's final sentence is the artifact repository URL.
- Every number in the paper comes from a committed results file via `\result{}`.
- Commits are authored by the user only; no AI co-author trailer.
- No DOI is written down until it has been resolved against a registry.

## Review Focus

1. **A DOI that resolves to the wrong work.** A syntactically valid DOI that registers a different title is worse than a missing one; the verifier must compare the registered title, not just the HTTP status.
2. **A subject whose schema will not reconstruct.** Migrations that need platform objects fail; the audit must still report what did apply, with the failures named, rather than silently auditing a partial schema as if it were whole.
3. **A deployed subject that answers every request with a login page.** A corpus captured against an unauthenticated session records redirects, and replaying them yields "application denies" for every pair — the paper's own thesis, manufactured. Capture must assert it saw authenticated traffic.
4. **A marker that never reaches the database.** If seeding silently fails, the APP probe finds no leak anywhere and reports perfect isolation. Provisioning must verify its own markers are readable by their owner before any replay runs.
5. **An empty corpus.** Zero captured requests produce zero findings, which reads as a clean result. A field study with no requests must fail, not pass.

---

## Module 1 — The literature pass (30 DOI-verified references)

Closes the reference gate. Needs no infrastructure and blocks nothing, so it goes first.

### Task 1.1: DOI verifier

**Files:**
- Create: `tools/verify_dois.py`, `data/doi-cache.json`
- Test: `tests/test_verify_dois.py`

**Interfaces:**
- Produces: `resolve(doi: str, cache: dict) -> dict | None` returning the registry record (`{"doi", "title", "year", "type", "container"}`) or `None` if unregistered; `verify_bib(bib_path, cache_path) -> list[Problem]` where `Problem(doi, entry_key, reason)`; `title_matches(registered: str, cited: str) -> bool` comparing case-folded alphanumerics with a 0.9 similarity floor.
- Registry: Crossref (`https://api.crossref.org/works/<doi>`), no credentials, no personal data in the request. Results cached in `data/doi-cache.json` so a re-run is offline and a reviewer can audit what was checked.

- [ ] **Step 1: Write the failing tests**

```python
def test_title_matches_ignores_case_and_punctuation():
    assert title_matches("BACScan: Automatic Black-Box Detection",
                         "bacscan automatic black box detection")

def test_title_matches_rejects_a_different_work():
    assert not title_matches("Automating the Detection of Access Control "
                             "Vulnerabilities", "A Survey of Robocalls")

def test_verify_bib_flags_an_entry_whose_doi_registers_another_title(tmp_path):
    # Review Focus 1
    cache = {"10.1145/3719027.3744825": {"title": "Something Else"}}
    problems = verify_bib(write_bib(tmp_path, "liu2025bacscan",
                                    "10.1145/3719027.3744825",
                                    "BACScan: Automatic Black-Box Detection"),
                          write_cache(tmp_path, cache))
    assert problems and "title" in problems[0].reason

def test_verify_bib_flags_an_entry_with_no_doi(tmp_path):
    assert verify_bib(write_bib(tmp_path, "k", None, "T"), empty_cache(tmp_path))

def test_verify_bib_accepts_a_matching_entry(tmp_path):
    cache = {"10.1145/3719027.3744825": {
        "title": "BACScan: Automatic Black-Box Detection"}}
    assert verify_bib(write_bib(tmp_path, "liu2025bacscan",
                                "10.1145/3719027.3744825",
                                "BACScan: Automatic Black-Box Detection"),
                      write_cache(tmp_path, cache)) == []

def test_resolve_uses_the_cache_without_network(monkeypatch):
    monkeypatch.setattr("tools.verify_dois._fetch", _fail)
    assert resolve("10.1/x", {"10.1/x": {"title": "T"}})["title"] == "T"
```

- [ ] **Step 2: Run to verify failure** — `.venv/bin/python -m pytest tests/test_verify_dois.py -q`
- [ ] **Step 3: Implement `tools/verify_dois.py`.** `difflib.SequenceMatcher` for similarity; `httpx` for the registry; a cache miss fetches once and writes through.
- [ ] **Step 4: Run to verify pass.**
- [ ] **Step 5: Commit** — `git commit -m "feat: DOI verifier that checks the registered title"`

### Task 1.2: Build the bibliography to 30 verified entries

**Files:**
- Modify: `paper/refs.bib`, `data/doi-cache.json`
- Test: `tests/test_paper_gates.py` (extend)

**Interfaces:**
- Consumes: `verify_bib` (Task 1.1).

- [ ] **Step 1: Write the failing tests**

```python
def test_bibliography_has_thirty_entries():
    assert len(bib_entries()) >= 30

def test_every_bib_doi_is_registry_verified():
    from tools.verify_dois import verify_bib
    assert verify_bib(BIB, ROOT / "data" / "doi-cache.json") == []

def test_submission_gates_records_the_current_reference_count():
    assert str(len(bib_entries())) in (ROOT / "SUBMISSION-GATES.md").read_text()
```

- [ ] **Step 2: Run to verify failure** (5 entries today).
- [ ] **Step 3: Research and add entries** across three areas, each DOI resolved before it is written: black-box and white-box broken-access-control detection; multi-tenancy and isolation in cloud services; database-enforced access control and row-level security. Update `SUBMISSION-GATES.md`'s count.
- [ ] **Step 4: Run to verify pass.**
- [ ] **Step 5: Commit** — `git commit -m "docs: bibliography at 30 registry-verified references"`

### Task 1.3: Related work section

**Files:**
- Modify: `paper/main.tex`
- Test: `tests/test_paper_gates.py` (extend)

- [ ] **Step 1: Write the failing test**

```python
def test_related_work_covers_three_areas_and_cites_widely():
    text = section_text("Related Work", TEX)
    assert len(set(re.findall(r"\\cite\{([^}]+)\}", text))) >= 12
    for area in ("black-box", "multi-tenan", "row-level"):
        assert area in text.lower()
```

- [ ] **Step 2: Run to verify failure** (one paragraph, 5 citations).
- [ ] **Step 3: Write three paragraphs**, one per area, each positioning this work rather than summarising the field.
- [ ] **Step 4: Run to verify pass.**
- [ ] **Step 5: Commit** — `git commit -m "docs: related work across the three adjacent areas"`

---

## Module 2 — A third subject (Django-CRM)

Fixes the artifact gap: Subject A is anonymised, so a reviewer currently cannot reproduce the "system that does bind the tenant" result. Django-CRM is a CRM, uses row-level security, and **uses `FORCE`** — the only subject so far that does.

### Task 2.1: Django-CRM adapter and schema reconstruction

**Files:**
- Create: `xtenant/adapters/djangocrm.py`, `.work/preamble/djangocrm.sql`
- Modify: `xtenant/adapters/__init__.py`, `tools/run_experiment.py`
- Test: `tests/test_adapters.py` (extend), `tests/test_e3_e5.py` (extend)

**Interfaces:**
- Produces: `DjangoCrmAdapter` satisfying `Adapter`; `E3_SUBJECTS` in `tests/test_e3_e5.py` gains `"djangocrm"`.
- Django migrations are Python, not SQL, so the schema comes from `manage.py sqlmigrate` run inside the container, captured to `.work/djangocrm-schema.sql` and then applied by `tools/reconstruct_schema.py` as for the other subjects.

- [ ] **Step 1: Write the failing tests**

```python
def test_djangocrm_adapter_satisfies_the_protocol():
    assert isinstance(DjangoCrmAdapter(), Adapter)

def test_djangocrm_identity_context_is_not_empty():
    assert DjangoCrmAdapter().identity_context(P)

def test_e3_djangocrm_results_exist():
    assert (RESULTS / "E3-djangocrm.csv").exists()

def test_djangocrm_uses_forced_row_level_security():
    rows = list(csv.DictReader((RESULTS / "E3-djangocrm.csv").open()))
    assert any(r["forced"] == "True" for r in rows)
```

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Implement the adapter and generate the schema.** Record every migration that did not apply, with its error, as `tools/reconstruct_schema.py` already does (Review Focus 2).
- [ ] **Step 4: Run to verify pass**, then `.venv/bin/python tools/make_figures.py`.
- [ ] **Step 5: Commit** — `git commit -m "exp: E3 on a third subject that uses forced row-level security"`

### Task 2.2: Three-subject comparison in the paper

**Files:**
- Modify: `paper/main.tex`
- Test: `tests/test_paper_gates.py` (extend)

- [ ] **Step 1: Write the failing test**

```python
def test_e3_table_has_a_column_per_subject():
    table = table_text("tab:e3", TEX)
    for key in ("e3.windmill.", "e3.crm_a.", "e3.djangocrm."):
        assert key in table
```

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Add the column and the paragraph** on what `FORCE` being present in one subject and absent in two says about the distribution.
- [ ] **Step 4: Run to verify pass** and `tools/check_consistency.py`.
- [ ] **Step 5: Commit** — `git commit -m "docs: three-subject structural comparison"`

---

## Module 3 — E5, the field study

The scientifically decisive module: it exercises the APP probe, tests registered prediction P3, and turns `LATENT` from an argument into a measurement. It needs a deployed subject, which is why it is third rather than first — but it must not be deferred indefinitely, because P3 failing would change the paper.

### Task 3.1: Subject deployment harness

**Files:**
- Create: `repro/subjects/windmill/compose.yml`, `repro/subjects/README.md`, `tools/deploy_subject.py`
- Test: `tests/test_deploy.py`

**Interfaces:**
- Produces: `deploy(subject: str, timeout: float = 300.0) -> Deployment` where `Deployment(base_url, dsn, container_names)`; `teardown(deployment)`; `is_reachable(base_url) -> bool`.
- The subject's own containers get `network_mode` limited to an internal network with no default route; only the host port needed for capture is published. The compose file states this in a comment with the spec clause it satisfies.

- [ ] **Step 1: Write the failing tests**

```python
def test_compose_file_denies_egress_and_says_why():
    text = (ROOT / "repro/subjects/windmill/compose.yml").read_text()
    assert "internal: true" in text and "egress" in text.lower()

def test_deploy_returns_a_reachable_base_url_or_skips(subject_deployment):
    assert is_reachable(subject_deployment.base_url)

def test_teardown_removes_every_container(subject_deployment):
    teardown(subject_deployment)
    assert not any(container_exists(n) for n in subject_deployment.container_names)
```

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Write the compose file and `deploy_subject.py`.** Skip rather than fail when no container runtime is available, as `tests/conftest.py` already does for Postgres.
- [ ] **Step 4: Run to verify pass.**
- [ ] **Step 5: Commit** — `git commit -m "feat: egress-free subject deployment harness"`

### Task 3.2: Tenant provisioning against a live subject

**Files:**
- Create: `xtenant/seed.py`
- Test: `tests/test_seed.py`

**Interfaces:**
- Consumes: `Deployment` (Task 3.1), `provision`, `seeded_records`, `marker`.
- Produces: `seed_subject(deployment, adapter, principals) -> SeedReport` where `SeedReport(records_written, verified, unreadable)`; it raises `SeedError` when a record is not readable by its own owner.

- [ ] **Step 1: Write the failing tests**

```python
def test_seed_verifies_each_marker_is_readable_by_its_owner(fake_subject):
    # Review Focus 4
    report = seed_subject(fake_subject, FixtureAdapter(), PRINCIPALS)
    assert report.verified == report.records_written and report.unreadable == []

def test_seed_raises_when_a_marker_cannot_be_read_back(fake_subject_dropping):
    with pytest.raises(SeedError, match="not readable"):
        seed_subject(fake_subject_dropping, FixtureAdapter(), PRINCIPALS)
```

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Implement `seed_subject`.** Write through the subject's own API where one exists, else the database; read back as the owning principal.
- [ ] **Step 4: Run to verify pass.**
- [ ] **Step 5: Commit** — `git commit -m "feat: seeding that verifies its own markers"`

### Task 3.3: Corpus capture with an authentication assertion

**Files:**
- Modify: `xtenant/capture.py`
- Test: `tests/test_replay.py` (extend)

**Interfaces:**
- Produces: `CaptureReport(requests, authenticated_responses, redirects_to_login)`; `record_corpus(...) -> CaptureReport` raising `CaptureError` when no response was authenticated.

- [ ] **Step 1: Write the failing tests**

```python
def test_capture_rejects_a_corpus_of_login_redirects():
    # Review Focus 3
    with pytest.raises(CaptureError, match="authenticated"):
        summarise_capture(responses=[(302, "/login"), (302, "/login")])

def test_capture_accepts_a_corpus_with_authenticated_responses():
    assert summarise_capture(
        responses=[(200, "/api/doc"), (302, "/login")]).authenticated_responses == 1
```

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Implement `summarise_capture` and wire it into `record_corpus`.**
- [ ] **Step 4: Run to verify pass.**
- [ ] **Step 5: Commit** — `git commit -m "feat: capture refuses a corpus that never authenticated"`

### Task 3.4: Run E5 and report it

**Files:**
- Modify: `tools/run_experiment.py`
- Create: `results/E5-windmill.csv`
- Test: `tests/test_e3_e5.py` (the two skipped tests now run)

**Interfaces:**
- Produces: `run_e5(subject, dsn, base_url, corpus_path) -> list[dict]` with columns `subject,resource,pair_axis,verdict,dimension,evidence_ref`, written for both the read and the write dimension.

- [ ] **Step 1: Write the failing tests**

```python
def test_e5_refuses_an_empty_corpus(tmp_path):
    # Review Focus 5
    with pytest.raises(SystemExit, match="corpus"):
        main(["--subject", "windmill", "--experiment", "E5",
              "--corpus", str(empty_corpus(tmp_path))])

def test_e5_reports_both_dimensions():
    rows = list(csv.DictReader((RESULTS / "E5-windmill.csv").open()))
    assert {r["dimension"] for r in rows} == {"read", "write"}
```

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Implement `run_e5` and run it.** Every verdict writes an evidence file the existing gate already checks.
- [ ] **Step 4: Run to verify pass** — the two previously skipped gates in `tests/test_e3_e5.py` must now execute.
- [ ] **Step 5: Commit** — `git commit -m "exp: E5 field study results"`

### Task 3.5: Report prediction P3's outcome

**Files:**
- Modify: `paper/main.tex`, `PREDICTION.md`, `DISCLOSURE.md`
- Test: `tests/test_e4_e6.py` (extend)

- [ ] **Step 1: Write the failing test**

```python
def test_p3_outcome_is_recorded_verbatim_with_its_verdict():
    text = (ROOT / "PREDICTION.md").read_text()
    assert re.search(r"P3.*\*\*(confirmed|refuted)\*\*", text, re.S)

def test_any_third_party_breach_has_a_disclosure_entry():
    # already enforced; it now has data to enforce against
    ...
```

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Record P3's outcome** in `PREDICTION.md` and in §VI, as registered, whichever way it went. Open a `DISCLOSURE.md` entry for every third-party `BREACH`.
- [ ] **Step 4: Run to verify pass.**
- [ ] **Step 5: Commit** — `git commit -m "docs: report prediction P3 as registered"`

---

## Module 4 — Baselines

Turns "argued from the oracle's structure" into a measured comparison. Needs M3's deployed subject.

### Task 4.1: Baseline runners

**Files:**
- Create: `repro/baselines/run_bacscan.sh`, `repro/baselines/run_burp.md`, `tools/score_baselines.py`
- Modify: `results/BASELINES.md`
- Test: `tests/test_baselines.py`

**Interfaces:**
- Produces: `score(tool: str, detections: set[str], labels: set[str]) -> dict` emitting `results/E4-baselines.csv` with `tool,fault_id,detected`.

- [ ] **Step 1: Write the failing tests**

```python
def test_bacscan_runner_never_modifies_the_artifact():
    text = (ROOT / "repro/baselines/run_bacscan.sh").read_text()
    for forbidden in ("sed -i", "git apply", "patch -p"):
        assert forbidden not in text

def test_every_baseline_has_a_row_per_fault():
    rows = list(csv.DictReader((RESULTS / "E4-baselines.csv").open()))
    for tool in ("bacscan", "burp"):
        assert {r["fault_id"] for r in rows if r["tool"] == tool} == FAULT_IDS
```

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Write the runners, execute both, score them.** Rewrite `BASELINES.md` from "not run" to the measured outcome.
- [ ] **Step 4: Run to verify pass.**
- [ ] **Step 5: Commit** — `git commit -m "exp: baseline comparison on the labelled set"`

### Task 4.2: Comparison table and the claim it licenses

**Files:**
- Modify: `paper/main.tex`
- Test: `tests/test_paper_gates.py` (extend)

- [ ] **Step 1: Write the failing test**

```python
def test_the_no_baseline_detects_claim_is_backed_by_a_results_file():
    text = TEX.read_text()
    if "no baseline detects" in text:
        assert "E4-baselines" in (ROOT / "results" / "figures.json").read_text()
```

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Add the table, and restate §VI and §VII** now that the claim is measured rather than argued.
- [ ] **Step 4: Run to verify pass.**
- [ ] **Step 5: Commit** — `git commit -m "docs: measured baseline comparison"`

---

## Module 5 — E1, the reproduction

### Task 5.1: Run the harness and record the figures

**Files:**
- Create: `results/E1-bacscan-reproduction.csv`
- Test: `tests/test_e1_reproduction.py` (the skipped test now runs)

- [ ] **Step 1: Run `repro/bacscan/run.sh`** and record `set,metric,published,measured,delta,explanation`.
- [ ] **Step 2: Run the gate** — `pytest tests/test_e1_reproduction.py -q`; the skip must become a pass.
- [ ] **Step 3: Write §VI-A** from the CSV, explaining every deviation over 2 points.
- [ ] **Step 4: Run the suite and `tools/check_consistency.py`.**
- [ ] **Step 5: Commit** — `git commit -m "exp: reproduce the base method's published figures"`

---

## Module 6 — Paper completion and submission package

### Task 6.1: The architecture figure

**Files:**
- Create: `paper/figures/architecture.tex`
- Modify: `paper/main.tex`
- Test: `tests/test_paper_gates.py` (extend)

**Interfaces:**
- A TikZ figure showing the two probes, the independent measurement, and the join on (resource, pair) — the design decision a reader most needs to see, and the one hardest to carry in prose.

- [ ] **Step 1: Write the failing test**

```python
def test_paper_includes_the_architecture_figure():
    assert r"\input{figures/architecture}" in TEX.read_text()
    assert (ROOT / "paper" / "figures" / "architecture.tex").exists()
```

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Draw the figure** and reference it from §IV.
- [ ] **Step 4: Run to verify pass.**
- [ ] **Step 5: Commit** — `git commit -m "docs: architecture figure"`

### Task 6.2: Artifact repository

**Files:**
- Create: `ARTIFACT.md`, `.github/workflows/tests.yml`
- Test: `tests/test_artifact.py`

**Interfaces:**
- Produces: `ARTIFACT.md` naming exactly what a reviewer can and cannot reproduce — the instrument, the fault set, the windmill and Django-CRM results yes; the anonymised commercial subjects no — with the reason.

- [ ] **Step 1: Write the failing tests**

```python
def test_artifact_doc_names_what_cannot_be_reproduced():
    text = (ROOT / "ARTIFACT.md").read_text().lower()
    assert "commercial" in text and "cannot" in text

def test_artifact_doc_lists_every_results_file():
    text = (ROOT / "ARTIFACT.md").read_text()
    for path in (ROOT / "results").glob("*.csv"):
        assert path.name in text

def test_ci_runs_the_suite():
    assert "pytest" in (ROOT / ".github/workflows/tests.yml").read_text()
```

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Write both files.** Pushing the repository and confirming the abstract's URL resolves is the user's action, not an automated one.
- [ ] **Step 4: Run to verify pass.**
- [ ] **Step 5: Commit** — `git commit -m "docs: artifact description and CI"`

### Task 6.3: Submission gate sweep

**Files:**
- Modify: `SUBMISSION-GATES.md`, `REVIEW.md`, `paper/main.tex`
- Test: `tests/test_paper_gates.py` (extend)

- [ ] **Step 1: Write the failing tests**

```python
def test_no_subsection_says_not_yet_performed():
    assert "not yet performed" not in TEX.read_text().lower()

def test_submission_gates_has_no_open_rows():
    text = (ROOT / "SUBMISSION-GATES.md").read_text().lower()
    assert "not run" not in text

def test_author_block_is_filled_in():
    assert re.search(r"\\author\{[^}]*\w", TEX.read_text())
```

- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Close every row**, fill the author block, and run `tools/flag_register.py` so the author can rewrite the abstract, introduction and conclusion in their own voice. **The rewriting is the author's; the flagging is ours.**
- [ ] **Step 4: Run the suite, the consistency gate, and the page-budget gate.**
- [ ] **Step 5: Commit** — `git commit -m "docs: close every submission gate"`

---

## Self-review notes

- **Gate coverage:** references → M1; artifact reproducibility → M2 + 6.2; E5 → M3; baselines → M4; E1 → M5; page budget, figure, author block, voice → M6.
- **Review Focus coverage:** (1) Task 1.1 `test_verify_bib_flags_an_entry_whose_doi_registers_another_title`; (2) Task 2.1 step 3, using the existing failure recording; (3) Task 3.3 `test_capture_rejects_a_corpus_of_login_redirects`; (4) Task 3.2 `test_seed_raises_when_a_marker_cannot_be_read_back`; (5) Task 3.4 `test_e5_refuses_an_empty_corpus`.
- **Type consistency:** `Deployment(base_url, dsn, container_names)` is produced in 3.1 and consumed in 3.2 and 3.4; `SeedReport` in 3.2; `CaptureReport` in 3.3; `run_e5`'s columns match the gate already in `tests/test_e3_e5.py`.
- **Known risk, deliberate:** M3 is third by readiness but first by scientific weight. If P3 is refuted, Task 3.5 reports it and M4–M6 proceed unchanged; what changes is the paper's framing, not the plan's structure.
- **Dependency note:** M4 needs M3's deployment; M5 and M6.1 are independent of everything; M6.3 is last by construction.
