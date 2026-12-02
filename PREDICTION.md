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
