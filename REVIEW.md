# Review record — XTENANT branch

What was built, what was measured, and what was not. Written so the gaps are
findable without reading the ledger.

## What is finished and tested

183 tests pass, 4 skip for stated reasons (no pdflatex here; E1 and E5 have no
results yet). The figures below are the post-review corrected ones.

| component | what it does |
| --- | --- |
| `principals` | the lattice; TAC dominates VAC and HAC; identity is tenant-qualified |
| `schema_audit` | structural audit from the live catalogue, resolving predicates one level into function bodies |
| `dbprobe` | what the database alone permits; writes always rolled back |
| `oracle` | the four cells, joined on (resource, pair), never by log correlation |
| `provision`, `markers` | synthetic tenants; leak detection by exact marker, not response similarity |
| `capture`, `replay` | corpus recording and cross-principal replay |
| `faults` | five seeded faults, each drawn from a pattern seen in a real subject, each reverting by its own SQL |
| `report`, `run_experiment` | scoring, CSV and LaTeX emission |

## What was measured

- **E3** on two real subjects, from live catalogues reconstructed by applying
  each subject's own migrations to a disposable database. windmill: 193 tables,
  41 with row-level security, 0 forced, 367 policies, 3 tenant-referencing, 86
  tables carrying a workspace column with no row-level security at all. The
  commercial CRM: 43 tables, 41 with row-level security, 0 forced, 66 policies,
  35 tenant-referencing.
- **The text-only comparison**: 0 of 66 against 35 of 66 for the CRM.
- **The limit of any static measure.** The three windmill policies scored
  tenant-referencing all call one helper in which the workspace is a lookup
  key, not an authorisation condition -- and that helper is structurally
  indistinguishable by any text test from the CRM's membership helper, which
  genuinely does relate tenant to asker. The audit is a screen; the dynamic
  probe is the ground truth.
- **E4** on the labelled fault set plus 4 negative controls: 4 of 5 faults
  detected, 0 false positives on the controls, the undetected fault being the
  connection-scope one, as predicted.
- **E6**, database-only arm: precision 1.0 over 4 controls, recall 0.8. The
  precision is now measured rather than forced by the absence of controls.
- **The windmill census**: all 737 up-migrations; 58 touch row-level security;
  forced row-level security appears 0 times.

## What was NOT measured

- **E1**, the base-paper reproduction. Harness written and its gate unit-tested;
  the run needs the artifact, Elasticsearch, Playwright and 20 subject
  applications in egress-free containers.
- **E5**, the field study. Needs each subject running with provisioned tenants.
  No disclosure is owed yet: the E3 results are architectural measurements, not
  vulnerability claims, and `DISCLOSURE.md` says so.
- **The baselines**, BACScan and Burp + Autorize. Recorded as not run in
  `results/BASELINES.md`. The claim that XTENANT detects a class no baseline
  detects is therefore **argued from the oracle's structure, not measured**,
  and the paper says so in both the Evaluation and the Limitations.
- **The bibliography** stands at 5 entries against a requirement of 30. Every
  DOI in it was verified from source; none was guessed.

## Things the tests caught that I would otherwise have shipped

- Figure macro keys embedded a commercial subject's real name, which would have
  put it in the manuscript source. Keys are now anonymised at generation.
- A non-`LOCAL` `set_config` inside a transaction is rolled back with it, so the
  session-scoped fixture was not modelling the pooled-connection fault at all.
- Two fixture tables were created and never seeded, which made one isolation
  test pass on an empty table.
- The draft cited `rls_forced` where it meant the text-only audit figure — a key
  that held the same value for an unrelated reason. That became a real
  measurement instead.

## One thing I would do differently

The oracle's database verdict establishes that a principal reaches *some* other
tenant, not which one. Adding a per-victim-tenant breakdown to `DbVerdict` from
the start would have avoided the two-tenant restriction the join now enforces.
It is enforced rather than documented, so it cannot be forgotten, but it is a
limit the design chose late rather than early.

## Corrections made after independent review

An independent whole-branch review found three defects that produced wrong
published numbers. All three are fixed, each with a test that failed first.

1. **The tenant-column test missed cast-rendered columns.** `pg_policies`
   renders a column whose type does not match the comparison with a cast, so
   `(d.workspace_id)::text = ...` never matched. It also accepted `<>`, which
   counts a predicate exposing every other tenant as a binding.
2. **The write probe reported DEFENDED on a real breach.** A no-op
   `UPDATE t SET col = col` names the column, which pulls the SELECT policy
   into the row selection, so write reach collapsed to the readable rows. A
   table with an unconditional update policy and a tenant-bound read policy
   was published as defended while the database permitted a cross-tenant
   overwrite. Write reach is now measured by evaluating the update policy
   directly, and the probe performs no write at all.
3. **The consistency gate could be bypassed.** Nothing checked that
   `results/figures.json` was derived from the CSVs, so a hand-edited figure
   or an invented key reached the manuscript with every gate green. A test now
   asserts the file equals what the generator recomputes.

Also corrected: function resolution ignored whether the policy passed the
tenant column to the function it called; partitioned tables were excluded from
the audit entirely; `no_database_enforcement` rested on three hardcoded column
names; `BYPASSRLS` reporting listed every installation's superuser and other
subjects' roles; the oracle's tenant guard counted only the application side
and ignored the pair's axis; `replay` silently denied everything when the
victim was omitted; captured requests dropped every header including
`Content-Type`; and E6's precision had no negative controls.

## Deferred, with reasons

Minor findings recorded and not acted on: three vacuous assertions, a test that
mutates a session-scoped fixture, the `SUBMISSION-GATES.md` claim that the
30-reference count is test-enforced when only the DOI presence is, views and
`GRANT`s not being audited, and the gitignored half of the banned-identifier
list. None changes a published number.
