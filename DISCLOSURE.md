# Disclosure record

Every finding about a system we do not own is recorded here with its date and
status, and nothing about a third-party system reaches the paper until the
entry says it has been disclosed. The base paper followed CNA practice for its
54 zero-days; this work follows the same practice for the same reason.

## Status: no disclosure owed yet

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
