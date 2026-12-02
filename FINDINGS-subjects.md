# Findings: how two real systems enforce tenant isolation in Postgres

Two subject systems read in full. Both are Group A — both enable row-level
security — and they cover opposite axes. That contrast is the study's central
observation.

Retrieved 2 Dec 2026. windmill read from GitHub at `main`; Subject A read from the
local working copy.

| | **windmill-labs/windmill** | **Subject A** (ours) |
| --- | --- | --- |
| Migrations | 737 up-migrations, **58** touch RLS | 62, **27** touch RLS |
| `ENABLE ROW LEVEL SECURITY` | 41 | 41 |
| `DISABLE ROW LEVEL SECURITY` | **3** | 0 |
| `FORCE ROW LEVEL SECURITY` | **0** | **0** |
| `CREATE POLICY` / `DROP POLICY` | 359 / 84 | 67 / 68 |
| Policies parsed | 318 | 67 |
| `USING (true)` policies | 33 | 0 |
| Identity reaches the DB as | session GUCs (`session.user`, …) | `auth.uid()` from the JWT |
| **Tenant axis enforced in DB?** | **No** | **Yes**, via helper functions |
| Cross-tenant bypass | `windmill_admin WITH BYPASSRLS` | `is_crm_a_admin()` in 50 policies |
| `SECURITY DEFINER` functions | 3 | **27** |

## windmill: the database is never told which tenant is asking

Across all 737 migrations the complete set of session variables is:

```
session.user ×119   session.pgroups ×82   session.folders_write ×55
session.groups ×32  session.folders_read ×25
session.user,true ×6   session.groups,true ×4   session.is_admin ×1
```

**No variable carries the workspace.** The tenant identity never enters the
database, so RLS structurally cannot enforce the tenant boundary — this is an
architectural property, not a missing predicate.

What the policies do enforce is ownership *within* a workspace:

```sql
see_own     USING (SPLIT_PART(path,'/',1)='u'
               AND SPLIT_PART(path,'/',2) = current_setting('session.user'))
see_member  USING (SPLIT_PART(path,'/',1)='g' AND SPLIT_PART(path,'/',2)
               = any(regexp_split_to_array(current_setting('session.groups'),',')))
see_extra_perms_user
            USING (extra_perms ? CONCAT('u/', current_setting('session.user')))
```

Isolation predicates are **string parsing** and **JSONB document lookups**, not
key comparisons. 12 of 318 policies mention `workspace_id`, but none compares it
to a session-derived value: they are parent-child consistency joins
(`WHERE r.workspace_id = resource_version.workspace_id`) plus one hardcoded
`workspace_id = 'starter'` SELECT grant for the demo workspace.

Two independent bypass routes exist: `CREATE ROLE windmill_admin WITH BYPASSRLS`
makes RLS inert for that role, and the absence of `FORCE ROW LEVEL SECURITY`
anywhere means the table owner bypasses every policy.

### Datable coverage drift

| Event | Date | Migration |
| --- | --- | --- |
| `account` RLS enabled | Jul 2022 | `20220707094935_add_client_to_account` |
| `account` RLS **disabled** + 3 policies dropped | Jan 2024 | `20240113112935_remove_account_perms` |
| `v2_job_queue`, `v2_job_completed` **disabled** | 25 Jan 2026 | `20260125000000_v2_finalize` |
| `v2_job` enabled | 7 Feb 2026 | `20260207000001_concurrent_indexes_v2_job` |
| `raw_app` enabled, 5 months after its siblings | May 2023 | `20230515131104_rls_raw_app` |

The v2 pair gives a **13-day window** in which the job tables carried no RLS.

The newest tables — `ai_token_usage` (Aug 2026), `ai_shared_session` (Oct),
`ai_shared_session_opened` (Nov), `recent_run_hidden_item` (Nov) — each carry
exactly one policy: `admin_policy FOR ALL TO windmill_admin USING (true)`. No
`windmill_user` policy at all, so users are default-denied (fail-closed) and the
database makes no per-user or per-tenant distinction on those tables.

## Subject A: the tenant axis is enforced, inside functions

```sql
CREATE FUNCTION public.is_member_of(p_organization_id UUID) RETURNS BOOLEAN AS $$
    SELECT EXISTS (SELECT 1 FROM user_organization_roles
                   WHERE user_id = auth.uid()
                     AND organization_id = p_organization_id
                     AND is_active IS TRUE);
$$ LANGUAGE SQL STABLE SECURITY DEFINER;
```

`is_member_of()` appears in 39 policies, `is_org_admin()` adds a
permission-based vertical check, and `is_crm_a_admin()` appears in **50** — a
deliberate platform-administrator grant that crosses every tenant boundary at
the database layer. That is by design, but it means the super-admin path is
enforced by one function used 50 times: a single point of failure worth testing
directly.

**A false alarm, recorded because it is instructive.** Two migrations define
`is_crm_a_admin()` with different bodies — one tests `user_profiles.is_admin`,
the later one `user_profiles.is_platform_admin`. Read as text, that looks like a
`CREATE OR REPLACE` collision in which a tenant-level flag could be mistaken for
a platform-level one. It is not: the later migration *renames* the column
`is_admin` → `is_platform_admin` and redefines the function in the same step, so
the final state is consistent. Reading the migrations in isolation produced a
plausible, wrong conclusion.

## The methodological result

Counting policy text is not a valid measure of tenant-axis coverage.

| Measure | windmill | Subject A |
| --- | --- | --- |
| Policies whose **text** names the tenant column | 12 / 318 (3.8%) | **2 / 67 (2%)** |
| Tenant axis actually enforced | **No** | **Yes — ~39 of 67 policies** |

For Subject A the text measure is wrong by a factor of about twenty, because the
predicate lives inside a `SECURITY DEFINER` function the scan cannot see; Subject A
has 27 such functions. For windmill the text measure happens to agree with
reality, but only by coincidence.

Two conclusions follow, and both argue for the instrument this study proposes:

1. **Static analysis of policy text cannot answer the question.** The predicate
   may be behind a function, a view, or a string operation. Enforcement has to
   be *executed* and observed, not read.
2. **"Uses RLS" is not a security property.** Both systems enable RLS on 41
   tables. One enforces the tenant boundary in the database and one does not.
   Any population-level claim that sorts systems by whether RLS is present —
   including the selection rule in `SELECTION-RULE.md` — classifies
   *mechanism*, not *coverage*, and must say so.

## The one property both systems share

Neither uses `FORCE ROW LEVEL SECURITY`: 0 occurrences in 737 windmill
migrations and 0 in 62 Subject A migrations. In both, a connection owning the tables
bypasses every policy. This is the single most consistent finding so far and the
cheapest thing for the instrument to check.

## Open, requires a running instance

- Whether windmill sets its session GUCs transaction-locally. Every policy reads
  a connection-level variable, so under transaction-mode pooling a reused
  connection could evaluate a request under the previous user's identity. Not
  yet verified — do not state it as fact until it is.
- Which DB role each system's application actually connects as. If either
  connects as the table owner or as `windmill_admin`, RLS is decorative for that
  path regardless of policy content.
- The cumulative live policy set. Migrations are a history; the effective state
  is their sum, and must be read from `pg_policies` on a running instance.
