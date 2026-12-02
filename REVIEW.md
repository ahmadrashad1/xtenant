# Review record — XTENANT branch

What was built, what was measured, and what was not. Written so the gaps are
findable without reading the ledger.

## What is finished and tested

145 tests pass, 4 skip for stated reasons (no pdflatex here; E1 and E5 have no
results yet).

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
  each subject's own migrations to a disposable database. windmill: 192 tables,
  40 with row-level security, 0 forced, 364 policies, 3 tenant-bound. The
  commercial CRM: 43 tables, 41 with row-level security, 0 forced, 66 policies,
  36 tenant-bound.
- **The text-only comparison**, which justifies the design: 1 of 66 against 36
  of 66 for the CRM, 0 of 364 against 3 of 364 for windmill.
- **E4** on the labelled fault set: 4 of 5 detected, the undetected one being
  the connection-scope fault, as predicted.
- **E6**, database-only arm: precision 1.0, recall 0.8.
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
