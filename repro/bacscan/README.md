# E1 — reproducing the base paper

Reproduce BACScan's published precision and recall before extending it. The
previous paper in this line did the same with GLITCH and reviewers valued it:
criticising a tool you have not run is an argument, not a measurement.

## Published targets

From Liu et al., CCS 2025, Table 3 (DOI 10.1145/3719027.3744825):

| set | metric | published |
| --- | --- | --- |
| MBAC | precision | 100.00 |
| MBAC | recall | 92.98 |
| RBAC | precision | 81.82 |
| RBAC | recall | 87.80 |

## Licence constraint

`github.com/LFYSec/BACScan` carries **no licence file**, so it is all rights
reserved. It may be cloned and run as a baseline and it must be cited. It may
**not** be forked, modified or redistributed. `run.sh` therefore clones it
read-only into a gitignored directory and never patches it; if a change proves
necessary, written permission from the authors is required first.

## Status

**Not yet run.** `results/E1-bacscan-reproduction.csv` does not exist, and
until it does the paper cannot cite E1 — `tools/check_consistency.py` fails any
`\result{}` macro with no backing results file, which is the mechanism that
keeps an unrun experiment out of the manuscript.

What it needs: the artifact, Elasticsearch, Playwright Chromium, and its 20
subject applications, each in a disposable container with no network egress.
