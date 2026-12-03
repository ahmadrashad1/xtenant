# Registered predictions

Written and committed **before** the ablation ran. The paper reports each one
verbatim with its outcome, whether confirmed or refuted. The previous paper in
this line registered a prediction that turned out wrong and reported it as
wrong; reviewers valued that more than the predictions that held.

Registered 2 December 2026, before any E4 or E6 result existed.

## P1 — the database probe detects the schema faults and not the connection fault

F1 (tenant predicate dropped), F2 (RLS disabled), F3 (BYPASSRLS on the
application role) and F4 (`USING (true)`) each change the catalogue, so the
database probe should detect all four. F5 changes no schema — it sets identity
at session scope instead of transaction scope — so the structural probe should
detect **none** of it, and it should require the replay path.

**Confidence: high.** This is close to a statement about the design.

## P2 — the LATENT class is unreachable without the database layer

With the database layer disabled the oracle receives no database verdicts, so
`join` produces no findings at all and `LATENT` cannot be emitted. This is why
an HTTP-only tool cannot find this class however good its oracle is.

**Confidence: high**, and it is an analytical claim rather than a measurement:
it should be demonstrated by the oracle's behaviour, not by a count.

## P3 — windmill's cross-tenant exposure will be mostly LATENT, not BREACH

E3 shows windmill's database binds the tenant in 3 of 364 policies, so the
database permits cross-tenant reach almost everywhere. If its application
layer scopes every query by workspace, as expected of a mature project, the
field study should return many `LATENT` verdicts and **few or no** `BREACH`
verdicts.

**Confidence: medium.** This is the prediction most likely to be wrong, and
the one worth registering. If E5 returns `BREACH` verdicts, the claim that the
application layer is holding is false. If it returns neither — if the
application denies and the database also denies — then our reading of the
policies is wrong and P3 fails in the other direction.

## P4 — Subject A's exposure will concentrate on the tables E3 already flagged

Subject A binds the tenant in 36 of 66 policies, so its `LATENT` verdicts should
cluster on the 4 tables flagged `tenant_column_no_tenant_bound_policy` and the
7 flagged `rls_enabled_no_policy`, rather than spreading across all 43 tables.

**Confidence: medium.**

## P5 — the platform-operator principal will reach every tenant in both subjects

`is_crm_a_admin()` appears in 50 of Subject A's policies and `windmill_admin` is
created `WITH BYPASSRLS`. Both should give the operator complete cross-tenant
reach at the database layer. This is expected behaviour, not a defect, and the
paper reports it as the measured cost of having a platform operator at all.

**Confidence: high.**

---

# Outcomes

Recorded after the runs, with the predictions above left exactly as registered.

## P1 — **confirmed**

The database probe detected F1-F4 and not F5. `results/E4-fixture.csv`.

## P2 — **confirmed as an analytical result, not a measurement**

With no database verdict the oracle produces no finding of any class, so
`LATENT` cannot be emitted. Demonstrated by the oracle's construction, not by a
count (`tests/test_e4_e6.py::test_p2_latent_is_unreachable_without_the_database_layer`).

## P3 — **partly confirmed (revised)**

Registered: windmill's exposure would be mostly `LATENT`, with few or no
`BREACH`.

Measured (`results/E5-windmill.csv`, 20 findings, identity taken from the
subject's own `whoami`): **6 `LATENT`, 14 `DEFENDED`, 0 `BREACH`**. The
application answered 401 to every request.

- The `LATENT` verdicts exist: they are the database-layer exposure of
  folder and membership rows to a single-workspace member.
- They are not mostly-LATENT: all six are on two tables, and the resource
  tables the corpus was built around are `DEFENDED`.
- `BREACH` did not occur, as registered.

### Superseded measurements (kept, not deleted)

Two earlier E5 results are withdrawn:

1. **16 `LATENT` on resource tables** — the attacker held credentials for two
   workspaces, which the threat model excludes. Retracted.
2. **12 `DEFENDED`, "both layers held"** — the database probe applied an
   invented group (`g/developer`) that no member has, so it saw nothing foreign
   and could not detect the exposure above. Superseded by the measurement
   against the subject's own identity.

Both are recorded because they show how a conclusion can be right in form and
wrong in substance. The second in particular was reported as a negative result
before it was checked against the subject's own view of the identity.

## P4 — **not yet tested**

Requires E5 on the commercial CRM, which is not deployed.

## P5 — **partially confirmed**

The audit confirms `windmill_admin` is created `WITH BYPASSRLS`, and that
`is_crm_a_admin()` appears in 50 of the commercial CRM's policies. The operator
principal was not exercised in E5.

---

## Anonymisation record (3 Dec 2026)

The commercial subjects were renamed in every file and in the git history:
`Subject A` to `Subject A` (`crm_a`), `Subject B` to `Subject B` (`crm_b)`, and
`CrmAAdapter` to `CrmAAdapter`. This is the only change made to any registered
text, and `tools/anonymise.py` records the mapping that the predictions gate
applies before comparing. No measurement or prediction was altered.
