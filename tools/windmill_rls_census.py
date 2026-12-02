#!/usr/bin/env python3
"""
Complete census of row-level-security statements across every up-migration in
windmill's history.

Motivation: GitHub code search caps results and does not index every file, so
a search for "ROW LEVEL SECURITY" returned 19 files and cannot be trusted as
the whole set -- a migration that only runs CREATE POLICY, or only ALTER
POLICY, would not match that phrase at all. This fetches every
backend/migrations/*.up.sql and reads them locally.

Reads file content through the GitHub contents API only. Never clones the
repository and never executes anything from it: the SQL is parsed as text.

Output: data/windmill_rls_census.json  +  data/windmill_rls_census.md
"""
import base64
import json
import pathlib
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORK = ROOT / ".work" / "windmill-migrations"
DATA = ROOT / "data"
WORK.mkdir(parents=True, exist_ok=True)
DATA.mkdir(exist_ok=True)

REPO = "windmill-labs/windmill"
PATHS = (ROOT / ".work" / "wm-all-migrations.txt").read_text().split()

# -------------------------------------------------------------- fetching ----


def fetch(path):
    dest = WORK / path.split("/")[-1]
    if dest.exists():
        return dest, None
    p = subprocess.run(["gh", "api", f"repos/{REPO}/contents/{path}"],
                       capture_output=True, text=True)
    if p.returncode != 0:
        return dest, (p.stderr or "error").strip()[:80]
    try:
        body = base64.b64decode(json.loads(p.stdout)["content"]).decode("utf-8", "replace")
    except Exception as exc:  # noqa: BLE001
        return dest, f"decode: {exc}"
    dest.write_text(body)
    return dest, None


# --------------------------------------------------------------- parsing ----

PATTERNS = {
    "enable_rls":  re.compile(r"ENABLE\s+ROW\s+LEVEL\s+SECURITY", re.I),
    "disable_rls": re.compile(r"DISABLE\s+ROW\s+LEVEL\s+SECURITY", re.I),
    "force_rls":   re.compile(r"(?<!NO )FORCE\s+ROW\s+LEVEL\s+SECURITY", re.I),
    "no_force_rls": re.compile(r"NO\s+FORCE\s+ROW\s+LEVEL\s+SECURITY", re.I),
    "create_policy": re.compile(r"CREATE\s+POLICY", re.I),
    "drop_policy": re.compile(r"DROP\s+POLICY", re.I),
    "alter_policy": re.compile(r"ALTER\s+POLICY", re.I),
    "bypassrls": re.compile(r"BYPASSRLS", re.I),
    "security_invoker": re.compile(r"security_invoker", re.I),
    "security_definer": re.compile(r"SECURITY\s+DEFINER", re.I),
    "grant_role": re.compile(r"\bGRANT\b", re.I),
}

# Does a policy body constrain the tenant column?
WORKSPACE_PRED = re.compile(r"workspace_id\s*=", re.I)
GUC = re.compile(r"current_setting\(\s*'([^']+)'\s*(,\s*(true|false))?\s*\)", re.I)
# Policy names appear bare (windmill) or double-quoted (Supabase-style, Subject A),
# so both spellings must parse or one codebase silently yields zero policies.
POLICY_STMT = re.compile(
    r'CREATE\s+POLICY\s+(?:"([^"]+)"|(\w+))\s+ON\s+([\w".]+)(.*?)'
    r"(?=CREATE\s+POLICY|ALTER\s+TABLE|CREATE\s+INDEX|CREATE\s+OR\s+REPLACE|"
    r"DROP\s+|\$\$|;\s*\n\s*\n|\Z)",
    re.I | re.S)


def parse_policies(text, tenant_pred):
    """Yield one record per CREATE POLICY. tenant_pred is a compiled regex that
    matches a predicate binding the policy to the tenant column."""
    out = []
    for m in POLICY_STMT.finditer(text):
        name = m.group(1) or m.group(2)
        table, body = m.group(3).strip('"'), m.group(4)
        out.append({
            "name": name,
            "table": table,
            "command": (re.search(r"\bFOR\s+(ALL|SELECT|INSERT|UPDATE|DELETE)",
                                  body, re.I) or [None, "ALL"])[1].upper(),
            "roles": re.findall(r"\bTO\s+(\w+)", body, re.I),
            "constrains_workspace": bool(tenant_pred.search(body)),
            "using_true": bool(re.search(r"USING\s*\(\s*true\s*\)", body, re.I)),
            "subselect": bool(re.search(r"\bSELECT\b", body, re.I)),
            "helper_fns": sorted(set(re.findall(r"\b(?:public\.|auth\.)\w+\(", body))),
            "gucs": sorted({g.group(1) for g in GUC.finditer(body)}),
        })
    return out


def analyse(text):
    rec = {k: len(p.findall(text)) for k, p in PATTERNS.items()}
    rec["gucs"] = sorted({m.group(0) for m in GUC.finditer(text)})
    rec["policies"] = parse_policies(text, WORKSPACE_PRED)
    return rec


# ------------------------------------------------------------------ main ----


def main():
    print(f"fetching {len(PATHS)} migrations", flush=True)
    errors = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for i, (dest, err) in enumerate(pool.map(fetch, PATHS), 1):
            if err:
                errors.append((dest.name, err))
            if i % 100 == 0:
                print(f"  {i}/{len(PATHS)}", flush=True)
    print(f"fetched, {len(errors)} errors", flush=True)

    census, touching = {}, []
    for path in PATHS:
        name = path.split("/")[-1]
        f = WORK / name
        if not f.exists():
            continue
        text = f.read_text()
        rec = analyse(text)
        rel = sum(rec[k] for k in ("enable_rls", "disable_rls", "force_rls",
                                   "create_policy", "drop_policy", "alter_policy"))
        if rel:
            census[name] = rec
            touching.append(name)

    totals = {}
    for k in PATTERNS:
        totals[k] = sum(r[k] for r in census.values())
    all_policies = [p for r in census.values() for p in r["policies"]]
    totals["policies_parsed"] = len(all_policies)
    totals["policies_constraining_workspace"] = sum(
        1 for p in all_policies if p["constrains_workspace"])
    totals["policies_using_true"] = sum(1 for p in all_policies if p["using_true"])
    totals["migrations_total"] = len(PATHS)
    totals["migrations_touching_rls"] = len(touching)
    totals["fetch_errors"] = len(errors)

    out = {"repo": REPO, "totals": totals, "errors": errors,
           "migrations": census}
    (DATA / "windmill_rls_census.json").write_text(json.dumps(out, indent=1))

    lines = [f"# windmill RLS census", "",
             f"Every `backend/migrations/*.up.sql` in `{REPO}` read as text.", "",
             "| metric | value |", "| --- | --- |"]
    for k, v in totals.items():
        lines.append(f"| {k.replace('_', ' ')} | {v} |")
    lines += ["", "## Migrations touching RLS", "",
              "| migration | enable | disable | force | create policy | drop policy |",
              "| --- | --- | --- | --- | --- | --- |"]
    for name in sorted(touching):
        r = census[name]
        lines.append(f"| {name.replace('.up.sql','')} | {r['enable_rls']} | "
                     f"{r['disable_rls']} | {r['force_rls']} | "
                     f"{r['create_policy']} | {r['drop_policy']} |")
    lines += ["", "## Policies that constrain workspace_id", ""]
    hits = [p for p in all_policies if p["constrains_workspace"]]
    if hits:
        for p in hits:
            lines.append(f"- `{p['name']}` on `{p['table']}` "
                         f"({p['command']}, roles={p['roles'] or ['-']})")
    else:
        lines.append("None.")
    (DATA / "windmill_rls_census.md").write_text("\n".join(lines) + "\n")

    print(json.dumps(totals, indent=1), flush=True)


if __name__ == "__main__":
    main()
