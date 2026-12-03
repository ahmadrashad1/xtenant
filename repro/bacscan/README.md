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

## Status: not reproducible from the released artifact

Attempted on 3 Dec 2026 against `LFYSec/BACScan` at its default branch.

The published figures cannot be reproduced from the released artifact, and the
reason is stated by its authors in its own README:

> The crawling component is treated as an independent work and will be
> open-sourced separately. As a result, the crawler currently used in BACScan
> is a simplified version. For the false negatives caused by limited crawler
> coverage, we use `add_node.py` to manually backfill missed requests and
> supplement the IDDG.

Three further facts, each checked in the clone:

- `target.json` configures **one** of the twenty subject applications
  (`memos`), at a private address.
- `auth/` holds session configuration for that one subject only.
- No ground-truth labels, CVE list or subject manifest is included.

So the crawler that produced the published figures is not released, a
human-in-the-loop step compensates for the one that is, and the evaluation set
is absent. Running the released tool would measure a different tool on a
different set, and reporting that as a reproduction would be wrong.

This is not a criticism of the authors, who disclosed the difference plainly.
It is a statement of what a reader can and cannot verify, recorded in
`results/E1-bacscan-reproduction.csv` with every row marked
`not reproducible from artifact` and the reason in full.

## What would close this

The authors' full crawler, once released, plus the subject manifest and labels.
The harness in `run.sh` is ready for it.
