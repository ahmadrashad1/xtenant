# Baseline status

## OWASP ZAP (access-control replay) -- run

`tools/run_zap_baseline.py` routes every field-study request through ZAP's proxy
as the owning member, then as the other workspace's member, and applies the
Autorize decision rule. Results: `E7-zap-windmill.csv`. ZAP flagged **0 of 10**
replays as bypassed and no owner marker leaked. The application answered 401
to every cross-workspace request, so an HTTP replay tool has nothing to find.
This is the claim the paper makes, measured rather than argued. It is not a
comparison of tools: ZAP sees only HTTP, and the exposure is at the database.

## Burp Suite Professional with Autorize -- not run

Licensed commercial software; no licence is held. Not reported.

## BACScan -- not run

Needs its artifact, Elasticsearch, Playwright, and the 20 applications it
evaluated; its artifact configures one of them and ships no ground truth. It
carries no licence, so it can be run and cited but not modified. Running it
against windmill would measure a black-box scanner on a subject where every
cross-tenant request is refused, which would again say nothing about the tool.

## What the field study established

Both layers were measured on the same corpus. The database-layer `LATENT`
verdicts (folder and membership rows) are invisible to the HTTP baseline by
construction.
