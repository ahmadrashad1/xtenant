# Selection rule R — subject systems for the tenant-isolation study

This is the methods text for the population of subject systems. It is written
so a reviewer can re-run it and get the same answer. The executable form is
`tools/select_subjects.py`; the outputs are in `data/`.

Nothing here clones or executes a subject repository. Every fact comes from
the GitHub REST API: repository metadata and code search. Any subject system
that is later run locally gets its own isolated directory and its own note.

## What the rule is for

The study needs a defensible answer to one question: **among open-source
multi-tenant applications that people actually run, where is tenant isolation
enforced?** A hand-picked list cannot answer it — the selection becomes the
result. So the population is defined by a mechanical rule, applied in three
phases, with every admission and every exclusion recorded.

## Phase 1 — discovery

The population is the union of eight GitHub repository searches. All eight
carry the same base filter:

```
stars:>=1000  pushed:>=2026-06-02  archived:false  fork:false  is:public
```

- `stars >= 1000` — a proxy for "someone other than the author runs this".
- `pushed >= 2026-06-02` — active within six months, so findings concern live
  software rather than abandoned code.
- `archived:false`, `fork:false` — no read-only history, no duplicates.

The eight queries, which differ only in how they identify multi-tenancy:

| # | Query |
|---|---|
| 1 | `topic:multi-tenant` |
| 2 | `topic:multitenancy` |
| 3 | `topic:multitenant` |
| 4 | `topic:saas` |
| 5 | `"multi-tenant" in:description` |
| 6 | `"multi-tenancy" in:description` |
| 7 | `"multi tenant" in:description` |
| 8 | `"multi-tenant" in:readme` (stars >= 5000) |

Query 8 uses a higher star threshold deliberately: a README mention is weaker
evidence of multi-tenant design than a topic or a description, so it is only
admitted for projects with a larger installed base. Topics are author-assigned
and descriptions are author-written, which means phases 1 and 2 inherit
whatever the authors chose to say about their own projects. Phase 3 does not —
it reads code.

## Phase 2 — screening

Discovery returns repositories that are not deployable applications: teaching
material, scaffolding, and libraries. These are removed mechanically, by token
match against the name, description and topics:

```
awesome, tutorial, course, learning, example(s), demo, sample, playground,
boilerplate, starter, template, scaffold, skeleton, seed, cookiecutter,
workshop, book, roadmap, interview, cheatsheet, study, clone of
```

and by phrase match against the description only, so that an application which
merely mentions shipping an SDK is not dropped for saying so:

```
a library, this library, sdk for, client library, orm for,
framework for building, python package, npm package, gem for,
plugin for, extension for, wrapper for, bindings for
```

Every dropped repository is written to `data/population.json` under `dropped`,
with the token or phrase that removed it. The exclusion list is auditable and
arguable; that is the point of recording it.

## Phase 3 — probing

Each surviving repository gets three code searches, throttled to GitHub's
authenticated code-search limit of ten requests per minute:

| Probe | Query | What it establishes |
|---|---|---|
| RLS | `"ROW LEVEL SECURITY"` | tenancy enforced by the database |
| Tenant column | `tenant_id OR workspace_id OR organization_id` | a tenant boundary exists in the data model |
| Schema separation | `"CREATE SCHEMA"` | tenancy by physical separation |

The schema probe is skipped where the RLS probe already returned substantive
hits, to save requests.

### Hit filtering — why raw counts are not used

A naive count of `"ROW LEVEL SECURITY"` hits produces false subjects. Two
examples found during the pilot:

- **activepieces** returned 12 hits. All were translation strings and UI
  copy inside its *Supabase integration connector* — strings about someone
  else's RLS, in a directory of third-party connectors.
- **trigger.dev** returned 5 hits. All were documentation pages describing
  how to use Supabase.

Neither uses RLS for its own tenancy. So each hit path is classified:

- **noise** if the path contains `/i18n/`, `/locales/`, `/docs/`,
  `/website/`, `/translation`, `/pieces/community/`, `/integrations/`,
  `/examples/`, `/__tests__/`, or ends `.md`, `.mdx`, `.spec.*`, `.test.*`
- **substantive** if it survives that and also looks like schema or data-access
  code: `migration(s)`, `schema`, `/db/`, `/sql/`, `.sql`, `/prisma/`,
  `/alembic/`, `/entity/`, `/entities/`, `/models/`

Only substantive hits drive the classification. Both the substantive and the
discarded paths are kept in `data/results.json`, so the filter can be checked
rather than trusted.

### Classification

| Group | Meaning |
|---|---|
| **A** | Database-enforced — RLS policies in migration or schema code |
| **B** | Schema-per-tenant — physical separation (flagged for manual confirmation) |
| **C** | Application-only — a tenant boundary in the data model, nothing enforcing it in the database |
| **D** | No tenant boundary found — admitted by phase 1 but not actually multi-tenant |

Group B is never assigned automatically as final: `CREATE SCHEMA` appears in
plenty of single-tenant migrations, so every B is confirmed by hand before it
counts.

## Known limitations of the rule

Stated here so they can go straight into the paper's threats-to-validity
section rather than being discovered by a reviewer.

1. **GitHub code search does not index every file.** Large repositories and
   some file types are partially indexed, so a zero result is weaker evidence
   than a positive one. Any repository classified **C** that the study relies
   on for a claim must be confirmed by reading its schema directly.
2. **Stars measure attention, not deployment.** They are the best available
   proxy and a poor one.
3. **Phases 1 and 2 trust author-written metadata.** An application that never
   calls itself multi-tenant is invisible to the rule, and the `topic:saas`
   query admits hosted products whose tenancy model is not public.
4. **Database-enforced is not the same as correct.** Group A says policies
   exist. Whether they hold is the question the instrument answers, not this
   rule.
5. **The rule is a snapshot.** Results carry the retrieval date; stars,
   activity and code all move.

## Reproducing

```bash
gh auth status                      # needs an authenticated gh
python3 tools/select_subjects.py    # ~40 min, dominated by code-search throttling
```

Outputs:

| File | Contents |
|---|---|
| `data/population.json` | the rule, every admission, every exclusion with its reason |
| `data/probes.json` | raw probe hits per repository (resumable cache) |
| `data/results.json` | the classified population |
| `data/run.log` | the run transcript |

The probe cache makes the run resumable: a rate-limit interruption can be
restarted without repeating completed work.
