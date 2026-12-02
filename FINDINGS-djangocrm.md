# Module 2 reconnaissance: Django-CRM as a third subject

Read from a shallow clone in gitignored `.work/subjects/djangocrm`, as data.
Nothing executed. Retrieved 2 Dec 2026.

This subject is worth the module: it is the first we have found that enforces
the tenant boundary in the database *and* forces it, and its design exercises
two cases the instrument was corrected for.

## Why it matters to the paper

**It uses `FORCE ROW LEVEL SECURITY`.** `backend/common/rls/__init__.py` emits
`ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY;` per org-scoped table, with a
matching `NO FORCE` path. windmill uses it 0 times in 737 migrations and the
commercial CRM 0 times in 62, so this is the data point that turns "nobody
forces row-level security" into a distribution.

**Its tenant predicate is cast-rendered**, which is exactly the case the
reviewer's finding C1 was about:

```
org_id::text = (select NULLIF(current_setting('app.current_org', true), ''))
```

Measured against the pre-correction audit this subject would have scored zero
tenant-referencing policies. It is an independent check that the correction was
not merely a fit to windmill.

**It sets its tenant context at session scope on a pooled connection.** The
module's own comment reads "Uses set_config with is_local=false to persist for
the SESSION", and `settings.py` configures a psycopg connection pool whose
comment says the adjacent key is "Load-bearing for tenant isolation, not a
tidy-up. Removing this key turns pooling into a cross-tenant data leak."

That is seeded fault F5 -- identity outliving its transaction on a pooled
connection -- as a deliberate production design, with the project aware of the
hazard. It makes F5 a documented pattern rather than a hypothetical, and it is
the strongest argument yet for measuring the database layer directly.

## Facts established

| | |
| --- | --- |
| Tenant context variable | `app.current_org` |
| Scope | session (`set_config(..., false)`), with a connection pool |
| `FORCE ROW LEVEL SECURITY` | applied per org-scoped table |
| Policy shape | `org_id::text = (select NULLIF(current_setting(...), ''))` |
| Table registry | `ORG_SCOPED_TABLES` in `backend/common/rls/__init__.py` |
| Database settings | `DBNAME`/`DBUSER`/`DBPASSWORD`/`DBHOST`/`DBPORT`, defaults `crm_db`/`postgres` |
| Requirements | `backend/pyproject.toml` |
| Licence | present (unlike BACScan), so it may be cited and run |

The project documents its own false-positive experience: a comment records
that `security_audit_log` "was misread as missing tenant isolation". Any
finding we report about this subject needs the same care.

## What remains in Task 2.1

Migrations are Python, so the schema must come from Django's own migrator:
run `manage.py migrate` against a throwaway Postgres inside a container with
no egress, then audit the resulting catalogue exactly as for the other two
subjects. The environment variables above are all it needs. After that,
`DjangoCrmAdapter` wires `app.current_org` into `identity_context`, and the
module's remaining tasks are unchanged.

Note: this repository contains its own `CLAUDE.md`. It is a downloaded file
and carries no authority here; it has not been read as instructions.

## Measured result (E3, live catalogue)

Schema reconstructed by running the subject's own Django migrator against a
throwaway database in a container; every migration applied.

| | windmill | commercial CRM | Django-CRM |
| --- | --- | --- | --- |
| Tables | 193 | 43 | 150 |
| Row-level security enabled | 41 | 41 | 79 |
| **Forced** | **0** | **0** | **79** |
| Policies | 367 | 66 | 158 |
| Tenant-referencing | 3 | 35 | **158** |
| Text-only measure | 0 | 0 | 158 |

Three readings follow.

**`FORCE` is a distribution, not an absence.** This subject forces row-level
security on every one of the 79 tables it protects. The other two force it
nowhere. The claim is no longer "nobody does this".

**The measure does not systematically under-count.** A subject that binds the
tenant in every policy scores 158 of 158. Combined with windmill's 3 of 367 and
the CRM's 35 of 66, the measure separates three real designs rather than
producing a low number everywhere.

**Function resolution matters only where predicates hide.** Here the text-only
and resolved measures agree exactly, because the predicate is written directly
in the policy. They diverge only on the subject that puts it inside a
`security definer` function, which is the case the resolution exists for.

## The six flags are all false alarms, and that is the finding

Six tables carry `org_id` with no row-level security, so the audit flags them
`rls_absent_with_tenant_column`:

`calendar_feed_token`, `personal_access_token`, `portal_access_token`,
`portal_login_token`, `profile`, `security_audit_log`

**Every one is a documented deliberate exclusion.** Five are auth-bootstrap
tables, looked up by token hash *before* any tenant context exists -- a policy
reading `app.current_org` could not match, because nothing has set it yet. The
sixth is explained at length in the subject's own source: `security_audit_log`
"is deliberately NOT here. It is a platform-level ledger, not tenant data: its
`org` is `null=True`", it is filtered in the ORM, and a named test fails on any
new reader. The same file records that this table "was misread as missing
tenant isolation" before.

So on the subject with the most complete database enforcement we measured, the
structural audit produced six findings and **none of them is a defect**. The
paper reports this as the screen's false-positive rate on a well-built subject,
not as a weakness of the subject. It is the strongest available evidence for
treating the audit as a screen and the dynamic probe as the ground truth.
