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
`LATENT` cannot be emitted. Demonstrated by the oracle's construction
(`tests/test_e4_e6.py::test_p2_latent_is_unreachable_without_the_database_layer`),
not by a count, and the paper says so.

## P3 — **refuted**

E5 measured 12 cross-tenant findings against a deployed windmill: **0 BREACH,
0 LATENT, 12 DEFENDED**, the application answering 401 to every one. The
BREACH half of P3 held; the LATENT half was wrong.

windmill's policies carry `session.user` and no workspace, so no policy can
name a tenant --- but windmill assigns usernames unique across the whole
instance, so `u/alice/...` identifies one person in one workspace and the
predicate excludes other workspaces as a side effect. The separation is
**incidental**: it rests on a username guarantee made elsewhere in the system,
not on a tenant predicate, and a change to that guarantee would remove it
without editing a policy.

### A retracted finding

An earlier run reported **16 LATENT verdicts. They are withdrawn.** That run
added a principal belonging to both workspaces, to create the colliding
username the policies would fail to separate. Such a principal holds two
tenants' credentials, which the threat model excludes, and the application
correctly returned 200 because the access was legitimate. We then tested
whether two distinct people can collide: they cannot, because windmill
de-duplicates usernames instance-wide (`alice@one` and `alice@two` become
`alice` and `alice2`). The condition is unreachable for the adversary modelled,
so the finding does not stand.

It is recorded rather than deleted because it is the clearest instance of this
paper's own argument: the structural reading of the policies was correct, and
the conclusion drawn from it was still wrong until it was executed.

## P4 — **not yet tested**

Requires E5 on the commercial CRM, which is not deployed.

## P5 — **partially confirmed**

The audit confirms `windmill_admin` is created `WITH BYPASSRLS` and that
`is_crm_a_admin()` appears in 50 of the commercial CRM's policies. The operator
principal was not exercised in E5, because the field study was scoped to the
threat model's single-tenant adversary.
