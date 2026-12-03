# Disclosure record

Every finding about a system we do not own is recorded here with its date and
status, and nothing about a third-party system reaches the paper until the
entry says it has been disclosed. The base paper followed CNA practice for its
54 zero-days; this work follows the same practice for the same reason.

## Status: reported to windmill (GHSA-pg6g-prcc-g44v), awaiting response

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

**Status:** reported 3 Dec 2026 through windmill's private vulnerability reporting as **GHSA-pg6g-prcc-g44v** (https://github.com/windmill-labs/windmill/security/advisories/GHSA-pg6g-prcc-g44v). Awaiting maintainer response. The paper may describe the finding only after a response or the agreed timeline.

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
