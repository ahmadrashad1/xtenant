# Selection rule, run 2 Dec 2026 — results and what they are worth

182 repositories discovered, 124 survived screening, 124 probed.

| group | n | meaning |
| --- | --- | --- |
| D | 92 | no tenant boundary found — admitted by phase 1, not actually multi-tenant |
| B | 19 | `CREATE SCHEMA` present — schema-per-tenant *candidates*, unconfirmed |
| A | 8 | RLS in schema-like paths |
| C | 5 | tenant columns, RLS hits incidental |

## This classification is a screen, not a result

92 of 124 in group D means the discovery queries have poor precision for
"multi-tenant application": `topic:saas` and a README mention admit boilerplate,
SDKs and unrelated tools. Phase 2's token list removes teaching material and
scaffolding, not mislabelled projects.

Group A contains four false positives that reading the paths exposes:

| repo | why it is not a subject |
| --- | --- |
| BerriAI/litellm | the only hit is a test for request-log indexes |
| citusdata/citus | a Postgres extension; hits are in its regression suite |
| pgplex/pgschema | a schema-diff tool; hits are in test data |
| niledatabase/niledatabase | a multi-tenant Postgres *platform*, not an application |

Genuine new candidates the rule found, which the hand-picked pilot missed:

| repo | stars | evidence |
| --- | --- | --- |
| **Django-CRM/Django-CRM** | 2.5k | a dedicated `backend/common/rls/` module, **and uses `FORCE ROW LEVEL SECURITY`** |
| **melgarafael/DeskcommCRM** | 5.6k | Supabase migrations with RLS, **uses `FORCE`** |
| logto-io/logto | 15.0k | identity platform, RLS in schema alterations |
| outsourc-e/hermes-workspace | 6.9k | RLS in schema SQL |

## The finding this changes

windmill (0 of 737 migrations) and Subject A (0 of 62) never use
`FORCE ROW LEVEL SECURITY`, so in both the table owner bypasses every policy.
Django-CRM and DeskcommCRM do use it. `FORCE` is therefore **rare but not
unknown**, which is a measurable distribution rather than a uniform absence —
a stronger and more honest claim than the pilot supported.

## What the rule needs before the paper cites it

1. Tighten phase 1: drop `topic:saas` alone as sufficient, require a tenancy
   signal in code rather than in prose.
2. Adjudicate groups A and B by reading paths, as above. The automated label
   is evidence, never the classification.
3. Re-run and report both the mechanical output and the adjudicated set, so a
   reviewer can see how much human judgement was applied.
