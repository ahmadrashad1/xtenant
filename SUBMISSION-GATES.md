# Submission gates still open

Executable: `.venv/bin/python -m pytest -m submission`. Excluded from the
default run so the engineering suite stays a reliable signal; each failure here
names something that still has to happen before the paper is sent.

Each item below is enforced by a test, so none of them can be forgotten. The
instrument and the measurements it has produced are complete; these are the
things that are genuinely not done.

| gate | required | current | enforced by |
| --- | --- | --- | --- |
| References, all with a DOI | 30 | **32, all registry-verified** | `tests/test_paper_gates.py` |
| E1 — reproduce BACScan | 4 figures within 2 points or explained | **attempted: not reproducible from the released artifact**, each row explained | `tests/test_e1_reproduction.py` |
| E5 — field study | every verdict with reproducible evidence | **run: 20 findings, 6 LATENT (folder and membership tables), 14 DEFENDED, 0 BREACH** | `tests/test_e3_e5.py` |
| Baselines for E4 | BACScan and Burp scored on the labelled set | **not run** | `results/BASELINES.md` |
| Page count | 8–11 | **8**, IEEE journal class, built offline by `tools/build_paper.sh` | `tests/test_submission.py` |

## How the bibliography was built

`paper/refs.bib` is **generated** by `tools/build_bib.py` from DOI registry
records, so no entry can disagree with the work it cites, and
`tools/verify_dois.py` checks every entry's registered title offline against a
committed cache. The curated DOI list lives in `build_bib.py`, grouped by the
section that cites it, because a bibliography padded with whatever a search
returned is worse than a short one.

The verifier earned its keep immediately: asked for "Static Detection of
Access Control Vulnerabilities in **Web** Applications" the registry offered a
paper about **Vue** applications -- one word different, 0.97 character
similarity, an unrelated work. Title comparison is now by words, not by
character similarity, and that reference was dropped.

## What is finished

- The instrument: structural audit, database probe, four-cell oracle,
  principal lattice, provisioning, capture/replay, fault catalogue, driver.
- E3 on two real subjects, from live catalogues reconstructed from their own
  migrations: 192 tables for windmill, 43 for Subject A.
- E4 on the labelled fault set, and the db-only arm of E6.
- The predictions in `PREDICTION.md`, registered before any result existed.
- E5 on a deployed windmill, provisioned and seeded through its own API inside
  an egress-free container, with per-verdict evidence files. Prediction P3 is
  reported as registered: refuted as written, confirmed under a condition we
  had not stated.
