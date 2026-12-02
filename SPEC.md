# SPEC — XTENANT: measuring tenant-isolation enforcement in multi-tenant SaaS

## The claim the paper makes

Existing broken-access-control detection models two axes of authorisation —
**vertical** (privilege level) and **horizontal** (one user's data vs another's).
Multi-tenant SaaS has a third, orthogonal axis: same role, same privilege, same
operation, **different tenant**. Nothing in the literature names or measures it.

This work defines **Broken Tenant Access Control (BTAC)**, builds an instrument
(**XTENANT**) that measures it at both enforcement layers, and reports what the
measurement finds in real systems.

**Base paper.** BACScan: *Automatic Black-Box Detection of Broken-Access-Control
Vulnerabilities in Web Applications*, Liu et al., ACM CCS 2025, pp. 1320–1333,
DOI `10.1145/3719027.3744825`. Artifact: `github.com/LFYSec/BACScan`.
Its own §6 states the gap this work fills:

> "Hooking database operations to determine which database actions are
> triggered by HTTP requests is a highly effective approach. However, in the
> context of black-box testing, we do not have access to the database."

**Secondary baseline.** BACAgent (Liu et al., CCS 2026) — white-box, LLM-inferred
policy intent, the HAC/VAC taxonomy this work extends. Neither paper mentions
tenancy: the words *tenant*, *multi-tenant*, *SaaS*, *row-level security* and
*organization* appear zero times in either full text.

## Definitions the paper fixes

- **Principal** `p = (tenant, role, user, session_kind)` where `session_kind ∈
  {normal, impersonated, service}`.
- **Tenant relation** between two principals: `same-tenant` or `cross-tenant`.
- **Axis of a request**: `VAC` if the principals differ in role, `HAC` if they
  differ in user within one tenant, **`TAC` if they differ in tenant**. A
  request may be on more than one axis; TAC dominates for classification.
- **BTAC**: a request authored by principal `a` that reads or modifies a
  resource owned by principal `v` where `tenant(a) ≠ tenant(v)`, and which the
  subject system permits.
- **Enforcement layer**: `APP` (the application's own authorisation code) or
  `DB` (database-enforced access control: RLS policies, role grants, views).
- **Coverage**: layer `L` covers axis `A` for resource `R` if `L` denies every
  cross-axis request to `R`.

## The four-cell oracle

For a resource and an ordered cross-tenant principal pair, each layer either
permits or denies. The verdict classes:

| APP | DB | class | meaning |
| --- | --- | --- | --- |
| deny | deny | `DEFENDED` | both layers hold |
| deny | **permit** | `LATENT` | **novel class.** Nothing observable goes wrong; one missing application check exposes it. Invisible to every HTTP-level tool, including the base paper. |
| permit | deny | `BROKEN-FEATURE` | the feature fails; the common fix is a privileged connection, which converts it to `LATENT` |
| **permit** | **permit** | `BREACH` | confirmed cross-tenant access |

`LATENT` is the contribution. It is unreachable without observing the database,
which is what the base paper says a black-box method cannot do.

## Threat model

The adversary holds **valid credentials for exactly one tenant** and may hold
any role within it, up to tenant administrator. They may issue any HTTP request
and may choose identifiers belonging to other tenants. They **cannot** obtain
credentials for a second tenant, cannot reach the database directly, and cannot
read or modify the subject's source or configuration. Platform-operator
("super-admin") principals are **in scope as subjects of measurement** — their
cross-tenant reach is reported, not treated as a breach — and **out of scope as
adversaries**.

## What the instrument must do

| Capability | Requirement |
| --- | --- |
| **C1 Structural audit** | From the live database catalogue alone, report per table: RLS enabled, RLS forced, policy count, policies bound to the tenant column, and roles carrying `BYPASSRLS`. Must flag: RLS enabled with no policy; a tenant column with no tenant-bound policy; `FORCE` absent; any `BYPASSRLS` role the application can connect as. |
| **C2 Principal lattice** | Provision ≥2 tenants × ≥3 roles per tenant plus one platform-operator principal, synthetic data only, and emit every ordered pair with its axis label. |
| **C3 DB-layer probe** | For each (table, principal), evaluate what the database alone permits, by connecting as the application's role with that principal's identity context and measuring visible rows and write reach. Writes execute inside a transaction that is always rolled back. |
| **C4 APP-layer probe** | Replay a corpus of requests captured under principal `v` using principal `a`'s session, and classify each outcome as permit or deny. |
| **C5 Oracle** | Join C3 and C4 on (resource, principal pair) and assign a verdict class. The layers are measured **independently and joined**, not correlated per request — no log-timestamp correlation anywhere. |
| **C6 Seeded faults** | Inject a catalogue of known BTAC faults to produce labelled ground truth for precision and recall. |
| **C7 Baselines** | Run BACScan and Burp Suite + Autorize over the same subjects and the same labelled set. |

## Subjects

| Subject | Role | Isolation strategy |
| --- | --- | --- |
| **windmill-labs/windmill** | third-party, Group A | RLS present; **tenant axis absent from DB** — no session variable carries the workspace |
| **Subject A** (ours) | first-party, Group A | RLS with tenant axis enforced via `is_member_of(organization_id)`; platform bypass via `is_crm_a_admin()` in 50 policies |
| **Subject B** (ours) | first-party, Group A | same architecture, independent schema |
| **Group C set** | third-party, ≥6 | application-only tenancy, no DB enforcement |
| **BACScan's 20 apps** | fidelity check | reproduce the base paper's published numbers |

The classified population comes from `SELECTION-RULE.md`; `FINDINGS-rls-subjects.md`
holds the windmill and Subject A readings that motivate C1 and C3.

## Experiments

| # | Experiment | Success criterion |
| --- | --- | --- |
| **E1** | Reproduce BACScan on its own ground-truth set | Published precision/recall reproduced within ±2 points, or every deviation explained |
| **E2** | Population study: how is tenancy enforced across the population | Every repository classified with recorded evidence; the mechanism-vs-coverage caveat stated |
| **E3** | Structural audit (C1) across all live subjects | Per-table table of structural properties; every flag traced to a catalogue query |
| **E4** | Labelled oracle (C6): XTENANT vs BACScan vs Burp | XTENANT detects ≥1 fault class that **no** baseline detects, with the mechanism explained |
| **E5** | Field study on windmill, Subject A, Subject B | Every verdict reproducible from committed artefacts; third-party findings disclosed before submission |
| **E6** | Ablation: HTTP-only vs DB-only vs both; registered prediction | Prediction registered in the repo **before** the run, and reported as-is whether confirmed or refuted |

**E6's prediction is registered before execution and reported verbatim even if
wrong.** The previous paper did this and reviewers valued it.

## Hard constraints

**Data.** No real personal data, ever. `lead-lists/` is banned from this project
entirely. All tenants, users and records are synthetic.

**Third-party code.** Subject repositories are cached in gitignored `.work/`,
read as data, never committed. They are executed **only** inside a disposable
container with no network egress, and never from a directory that also holds our
scripts. Never pass a subject file to an interpreter or build tool outside that
container.

**BACScan licence.** The artifact carries **no licence**. It may be run as a
baseline and cited. It may **not** be forked, modified or redistributed without
written permission from the authors — which must be requested at project start.

**Disclosure.** Any third-party finding is reported to that project before the
paper is submitted, following the base paper's own CNA-aligned practice. No
unfixed third-party finding is published with exploitation detail.

**Anonymity.** Subject A and Subject B appear as "a commercial multi-tenant CRM" and
"a second commercial deployment". No owner, organisation, repository, role name,
ARN, account id, credential or email address appears in `paper/main.tex`.

**Authorship.** Commits are authored by the user only. No AI co-author trailer.

## Paper requirements

- **8–11 pages**, two-column journal format.
- **≥30 references, every one with a DOI.**
- Target: *Computers & Security* (Elsevier) or *IEEE TDSC*.
- The abstract's **final sentence** is the artifact repository URL.
- Every number in `paper/main.tex` must be produced by a committed script and
  asserted by `tools/check_consistency.py`; the paper does not build if a
  number drifts.
- Register-flagging pass before submission: AI-register phrasing in abstract,
  introduction and conclusion is flagged for the author to rewrite in their own
  voice. The flagging is automated; the rewriting is not.

## Out of scope, by name

- Performance or noisy-neighbour isolation. This is an authorisation paper.
- Attacks requiring two tenants' credentials, DB access, or source modification.
- Any claim that a subject is "vulnerable" without a reproducible proof of
  concept and completed disclosure.
- Any exploit tooling, payload generator, or evasion technique.
- Schema-per-tenant systems beyond one confirmatory data point (twenty).
- LLM-based policy inference — that is BACAgent's contribution, cited not rebuilt.
