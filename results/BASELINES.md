# Baseline status for E4

The labelled fault set in `E4-fixture.csv` was run against XTENANT only. The
two baselines the plan names have **not run**, and are recorded here rather
than omitted, so a reader is never left to infer that a missing column means a
score of zero.

| baseline | status | what it needs |
| --- | --- | --- |
| **BACScan** (CCS 2025) | **not run** | the artifact, Elasticsearch, Playwright Chromium, and a running subject application. It also carries no licence, so it may be run and cited but not modified — see `repro/bacscan/README.md`. |
| **Burp Suite + Autorize** | **not run** | a licensed Burp installation and a running subject application. |

Both baselines operate over HTTP against a running application. The fault set
measured so far is a database-layer set evaluated against a schema, so there is
nothing for either baseline to scan until the field study stands a subject up.
Comparing them on this set as it stands would score them zero for a reason that
says nothing about the tools.

The comparison the paper needs is therefore still owed, and the claim that
XTENANT detects a class no baseline detects remains **argued, not measured**:
`tests/test_e4_e6.py::test_p2_latent_is_unreachable_without_the_database_layer`
demonstrates why an HTTP-only oracle cannot emit `LATENT`, which is an argument
from the oracle's structure, not a head-to-head result.
