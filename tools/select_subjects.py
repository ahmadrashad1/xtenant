#!/usr/bin/env python3
"""
Selection rule R: build a defensible population of open-source multi-tenant
applications and classify how each enforces tenant isolation.

Reads only GitHub API metadata and code-search results. Never clones, never
executes anything from a subject repository.

Phase 1  discovery   - union of repository-search queries (stated in RULE)
Phase 2  screening   - mechanical exclusion by name/description keywords
Phase 3  probing     - code search per surviving repo, classifying isolation
Output   data/population.json, data/probes.json, data/results.json

Resumable: every probe is cached in data/probes.json, so a rate-limit stop
can be restarted without repeating work.
"""
import json
import pathlib
import subprocess
import sys
import time
import urllib.parse
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)

# ---------------------------------------------------------------- rule ----

MIN_STARS = 1000
PUSHED_SINCE = "2026-06-02"  # active within the last 6 months

BASE = f"stars:>={MIN_STARS} pushed:>={PUSHED_SINCE} archived:false fork:false is:public"

DISCOVERY_QUERIES = [
    f"topic:multi-tenant {BASE}",
    f"topic:multitenancy {BASE}",
    f"topic:multitenant {BASE}",
    f"topic:saas {BASE}",
    f'"multi-tenant" in:description {BASE}',
    f'"multi-tenancy" in:description {BASE}',
    f'"multi tenant" in:description {BASE}',
    f'"multi-tenant" in:readme stars:>=5000 pushed:>={PUSHED_SINCE} archived:false fork:false is:public',
]

# Phase 2: mechanical exclusion. A repo is dropped if any token appears in its
# name, description or topics. These remove non-applications: learning
# material, scaffolding, and libraries that are not themselves deployable.
EXCLUDE_TOKENS = [
    "awesome", "tutorial", "course", "learning", "example", "examples",
    "demo", "sample", "playground", "boilerplate", "starter", "template",
    "scaffold", "skeleton", "seed", "cookiecutter", "workshop", "book",
    "roadmap", "interview", "cheatsheet", "study", "clone of",
]

# Libraries/SDKs are excluded too, but only on a whole-word description match,
# to avoid dropping an application that merely mentions its SDK.
EXCLUDE_PHRASES = [
    "a library", "this library", "sdk for", "client library", "orm for",
    "framework for building", "python package", "npm package", "gem for",
    "plugin for", "extension for", "wrapper for", "bindings for",
]

# ------------------------------------------------------------- plumbing ----


def gh_api(path, retries=6):
    """Call the GitHub REST API through gh. Returns parsed JSON or None."""
    for attempt in range(retries):
        p = subprocess.run(
            ["gh", "api", "-H", "Accept: application/vnd.github+json", path],
            capture_output=True, text=True,
        )
        if p.returncode == 0:
            try:
                return json.loads(p.stdout)
            except json.JSONDecodeError:
                return None
        err = (p.stderr or "").lower()
        if "422" in err or "validation failed" in err:
            return None
        if "404" in err:
            return None
        # The code-search bucket is 10 requests per rolling minute. Once it is
        # empty, anything shorter than a full minute just burns another call,
        # so wait the window out instead of backing off in small steps.
        wait = 65 if "rate limit" in err else 10 * (attempt + 1)
        print(f"    waiting {wait}s ({err.strip()[:70]})", flush=True)
        time.sleep(wait)
    return None


def repo_search(query):
    """Paginated repository search."""
    out, page = [], 1
    while page <= 10:
        q = urllib.parse.quote(query, safe="")
        res = gh_api(f"search/repositories?q={q}&per_page=100&page={page}&sort=stars")
        if not res or not res.get("items"):
            break
        out.extend(res["items"])
        if len(res["items"]) < 100:
            break
        page += 1
        time.sleep(2.5)  # search limit is 30/min
    return out


_last_code_search = [0.0]


def code_search(query):
    """Code search, throttled to the authenticated limit of 10 requests/min."""
    gap = time.time() - _last_code_search[0]
    if gap < 7.0:  # 10/min bucket; 7s leaves headroom for clock skew
        time.sleep(7.0 - gap)
    _last_code_search[0] = time.time()
    q = urllib.parse.quote(query, safe="")
    res = gh_api(f"search/code?q={q}&per_page=30")
    if res is None:
        return None
    return [i["path"] for i in res.get("items", [])]


# ------------------------------------------------------------ screening ----


def excluded(repo):
    """Phase 2. Returns a reason string, or None to keep the repo."""
    name = (repo.get("name") or "").lower()
    full = (repo.get("full_name") or "").lower()
    desc = (repo.get("description") or "").lower()
    topics = [t.lower() for t in repo.get("topics") or []]
    hay = f"{name} {desc} {' '.join(topics)}"

    for tok in EXCLUDE_TOKENS:
        if tok in name.split("-") or tok in name.split("_") or f" {tok} " in f" {hay} ":
            return f"excluded-token:{tok}"
    for phrase in EXCLUDE_PHRASES:
        if phrase in desc:
            return f"excluded-phrase:{phrase}"
    if full.endswith("/docs") or "documentation" in name:
        return "excluded:docs"
    return None


# -------------------------------------------------------------- probing ----

# Paths that indicate a hit is incidental rather than the subject's own
# tenancy implementation: translations, docs, and third-party connectors.
NOISE_MARKERS = (
    "/i18n/", "/locales/", "/docs/", "/doc/", "/website/", "/translation",
    "/pieces/community/", "/integrations/", ".mdx", ".md", "/examples/",
    "/__tests__/", ".spec.", ".test.",
)

SCHEMA_MARKERS = (
    "migration", "migrations", "schema", "/db/", "/sql/", ".sql",
    "/prisma/", "/alembic/", "/entity/", "/entities/", "/models/",
)


def signal_paths(paths):
    """Split probe hits into substantive (schema/migration code) and noise."""
    if not paths:
        return [], []
    real = [p for p in paths if not any(m in p.lower() for m in NOISE_MARKERS)]
    strong = [p for p in real if any(m in p.lower() for m in SCHEMA_MARKERS)]
    return strong, [p for p in paths if p not in strong]


def classify(probes):
    """Assign an isolation strategy from the probe evidence."""
    rls_strong, _ = signal_paths(probes.get("rls") or [])
    sch_strong, _ = signal_paths(probes.get("schema_per_tenant") or [])
    ten_strong, ten_weak = signal_paths(probes.get("tenant_column") or [])

    if rls_strong:
        return "A: database-enforced (RLS)"
    if sch_strong and (probes.get("schema_per_tenant") or []):
        return "B: schema-per-tenant (needs manual confirmation)"
    if ten_strong:
        return "C: application-only"
    if probes.get("rls"):
        return "C: application-only (RLS hits were incidental)"
    if ten_weak:
        return "C: application-only (weak tenancy evidence)"
    return "D: no tenant boundary found - not multi-tenant"


def probe_repo(full_name, cache):
    """Three code searches per repo, cached."""
    if full_name in cache and cache[full_name].get("complete"):
        return cache[full_name]

    rec = cache.get(full_name, {})
    print(f"  probing {full_name}", flush=True)

    if "rls" not in rec:
        rec["rls"] = code_search(f'repo:{full_name} "ROW LEVEL SECURITY"')
    if "tenant_column" not in rec:
        rec["tenant_column"] = code_search(
            f"repo:{full_name} tenant_id OR workspace_id OR organization_id"
        )
    if "schema_per_tenant" not in rec:
        if not (signal_paths(rec.get("rls") or [])[0]):
            rec["schema_per_tenant"] = code_search(f'repo:{full_name} "CREATE SCHEMA"')
        else:
            rec["schema_per_tenant"] = []

    rec["complete"] = all(rec.get(k) is not None for k in
                          ("rls", "tenant_column", "schema_per_tenant"))
    cache[full_name] = rec
    (DATA / "probes.json").write_text(json.dumps(cache, indent=1))
    return rec


# ----------------------------------------------------------------- main ----


def main():
    started = datetime.now(timezone.utc).isoformat()

    # Phase 1
    print("Phase 1: discovery", flush=True)
    seen = {}
    for q in DISCOVERY_QUERIES:
        items = repo_search(q)
        print(f"  {len(items):4d}  {q}", flush=True)
        for it in items:
            seen.setdefault(it["full_name"], it)
    print(f"  {len(seen)} distinct repositories", flush=True)

    # Phase 2
    print("Phase 2: screening", flush=True)
    kept, dropped = [], []
    for full, repo in seen.items():
        reason = excluded(repo)
        (dropped if reason else kept).append(
            {"full_name": full,
             "stars": repo["stargazers_count"],
             "description": repo.get("description"),
             "topics": repo.get("topics") or [],
             "language": repo.get("language"),
             "pushed_at": repo.get("pushed_at"),
             "reason": reason}
        )
    kept.sort(key=lambda r: -r["stars"])
    print(f"  kept {len(kept)}, dropped {len(dropped)}", flush=True)

    (DATA / "population.json").write_text(json.dumps(
        {"generated": started, "rule": {
            "min_stars": MIN_STARS, "pushed_since": PUSHED_SINCE,
            "queries": DISCOVERY_QUERIES,
            "exclude_tokens": EXCLUDE_TOKENS,
            "exclude_phrases": EXCLUDE_PHRASES},
         "kept": kept, "dropped": dropped}, indent=1))

    # Phase 3
    print(f"Phase 3: probing {len(kept)} repositories "
          f"(~{len(kept) * 3 * 6.5 / 60:.0f} min)", flush=True)
    cache_path = DATA / "probes.json"
    cache = json.loads(cache_path.read_text()) if cache_path.exists() else {}

    results = []
    for i, repo in enumerate(kept, 1):
        print(f"[{i}/{len(kept)}]", end=" ", flush=True)
        probes = probe_repo(repo["full_name"], cache)
        strategy = classify(probes)
        rls_strong, rls_noise = signal_paths(probes.get("rls") or [])
        results.append({**repo,
                        "strategy": strategy,
                        "rls_paths": rls_strong,
                        "rls_incidental": rls_noise[:5],
                        "schema_paths": signal_paths(
                            probes.get("schema_per_tenant") or [])[0][:5],
                        "tenant_paths": signal_paths(
                            probes.get("tenant_column") or [])[0][:5]})
        (DATA / "results.json").write_text(json.dumps(
            {"generated": started, "results": results}, indent=1))

    print("\ndone", flush=True)
    counts = {}
    for r in results:
        counts[r["strategy"]] = counts.get(r["strategy"], 0) + 1
    for k, v in sorted(counts.items()):
        print(f"  {v:3d}  {k}", flush=True)


if __name__ == "__main__":
    sys.exit(main())
