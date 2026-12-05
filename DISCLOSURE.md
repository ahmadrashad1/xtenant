# Disclosure record

Every finding about a system we do not own is recorded here with its date and
status, and nothing about a third-party system reaches the paper until the
entry says it has been disclosed. The base paper followed CNA practice for its
54 zero-days; this work follows the same practice for the same reason.

## Status: reported to windmill (GHSA-pg6g-prcc-g44v); closed by maintainers as not applicable (4 Dec 2026)

The E3 results in `results/` are **architectural measurements, not
vulnerability claims**. That windmill's policies do not bind the workspace is a
design property readable from its public migrations, published deliberately by
its authors; it becomes a finding only if the field study (E5) shows a request
crossing a tenant boundary in a running instance.

E5 has not been run. It needs each subject running with two provisioned
tenants, which is the next step after this branch.

## What triggers an entry

A `BREACH` verdict in `results/E5-field.csv` against a subject we do not own.
The entry records: the subject, the resource, the date reported, the channel,
the maintainers' response, and the date the paper may describe it. A
`BREACH` with no completed entry fails `tests/test_e3_e5.py`.

## Entries

| date | subject | resource | reported via | status |
| --- | --- | --- | --- | --- |
| — | — | — | — | none yet |


## windmill -- database-layer exposure of folder and membership rows

**Status:** reported 3 Dec 2026 through windmill's private vulnerability
reporting as **GHSA-pg6g-prcc-g44v**
(https://github.com/windmill-labs/windmill/security/advisories/GHSA-pg6g-prcc-g44v).
**Closed by the maintainer as not applicable on 4 Dec 2026.** The paper must
represent this outcome and the maintainer's reasoning, and must not describe the
measurement as a vulnerability or exposure in windmill.

**Maintainer response (Ruben Fiszel, windmill-labs, verbatim).**

> Row-level security in Windmill is defense-in-depth beneath application-level
> workspace scoping, not the tenant boundary itself. The session.user,
> session.groups and session.pgroups settings are set by the trusted backend on
> its own connections; a workspace member has no way to obtain a windmill_user
> connection to the Windmill database or to choose those settings. A client that
> can connect as windmill_user and set them can impersonate any user or group
> regardless of how the policies are written, so the reproduction assumes a
> capability that is already outside the threat model. As your testing showed,
> the API enforces workspace isolation and returned 401 for every cross-workspace
> request.
>
> If you find a path by which a workspace member can obtain such a connection, or
> run SQL against the instance database with the backend's session settings, we
> would treat that as a vulnerability and would like to hear about it. Otherwise
> we are closing this as not applicable.

**Our assessment of the response.** It is correct. The database probe assumes a
`windmill_user` connection with settable session context, which no threat-model
attacker holds. The measurement remains a true statement about the policies in
isolation -- they do not bind the workspace -- but it is **not a demonstrated
vulnerability**, and the maintainer confirms the architectural fact our
structural audit inferred: RLS is defence-in-depth, and workspace isolation is
enforced at the application layer. The paper is reframed accordingly: the
\textsc{latent} verdict marks where tenant isolation is delegated entirely to
the application and the database offers no second layer, which is a design
posture to measure, not a breach to report.

**Residual condition investigated and closed.** The one path that would fall
*inside* the maintainer's own criterion is backend connection reuse: if windmill
set these GUCs with session scope on a pooled `windmill_user` connection and did
not reset them between requests, a later request could be evaluated under an
earlier user's identity -- a cross-tenant read through the backend's own
connection, needing no attacker database access. We checked the source
(`backend/windmill-common/src/db.rs` and migration
`20250412144540_improve_perf_api_role.up.sql`). `UserDB::begin` opens a
transaction per request and calls `set_session_context()`, which sets every GUC
with `set_config(key, value, true)` -- `is_local = true`, i.e. transaction
scope. Postgres discards transaction-local settings when the transaction ends,
which is before sqlx returns the connection to the pool, so a pooled connection
carries no residual identity into the next request. Migration
`20260714230440_wrap_session_gucs_in_rls_policies.up.sql` states the same intent
in a comment. The path is closed by design; the maintainer is correct without
qualification, and **no in-scope finding survives**.

**Summary.** A workspace member, holding credentials for one workspace only,
can read the folder and membership rows of another workspace when connected
through windmill's database role. The application refuses the same requests
with HTTP 401. Every member of every workspace belongs to the group `all`, and
the `usr_to_group` policy is `USING (true)` for `windmill_user`, so workspace
separation for these two tables is not enforced by a policy that names the
workspace.

**Scope.** Database-layer read exposure of folder names and membership rows
across workspaces. The write probe found the membership table writable across
workspaces; folders were not writable. No application endpoint returned the
other workspace's data during the test. This is not a demonstrated application
data leak.

**Reproduction (no exploit payload).** Create two workspaces and one member of
each. As the member's identity (session settings `session.user`,
`session.groups = all`, `session.pgroups = g/all`) connected as `windmill_user`,
select from `folder` and `usr_to_group`: rows of the other workspace are
returned. The same member's HTTP requests to the other workspace's folder and
user listings return 401.

**Version.** windmill `main` image as of 3 Dec 2026; the image digest should be
recorded before sending.

**Disclosure route.** To be decided by the author: the project's security
policy (check the repository's SECURITY file first), then the maintainers.

**Before publication.** The maintainers have a reasonable period to respond.
The paper describes the finding only after that, and only at the level of
detail above.
