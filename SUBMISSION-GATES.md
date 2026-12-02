# Submission gates still open

Each item below is enforced by a test, so none of them can be forgotten. The
instrument and the measurements it has produced are complete; these are the
things that are genuinely not done.

| gate | required | current | enforced by |
| --- | --- | --- | --- |
| References, all with a DOI | 30 | **5** | `tests/test_paper_gates.py` |
| E1 — reproduce BACScan | 4 figures within 2 points or explained | **not run** | `tests/test_e1_reproduction.py` (skips) |
| E5 — field study | every verdict with reproducible evidence | **not run** | `tests/test_e3_e5.py` (skips) |
| Baselines for E4 | BACScan and Burp scored on the labelled set | **not run** | `results/BASELINES.md` |
| Page count | 8–11 | **scaffold only** | `tests/test_paper_gates.py` |

## Why the bibliography stands at five

Only DOIs verified from the source during this work are in `paper/refs.bib`. A
plausible-looking DOI is worse than a missing one: it survives review and
breaks later, and a reviewer who checks one and finds it wrong discounts the
whole bibliography. The remaining 25 come from a literature pass, each DOI
resolved before it is written down.

## What is finished

- The instrument: structural audit, database probe, four-cell oracle,
  principal lattice, provisioning, capture/replay, fault catalogue, driver.
- E3 on two real subjects, from live catalogues reconstructed from their own
  migrations: 192 tables for windmill, 43 for Subject A.
- E4 on the labelled fault set, and the db-only arm of E6.
- The predictions in `PREDICTION.md`, registered before any result existed.
