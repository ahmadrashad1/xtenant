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
