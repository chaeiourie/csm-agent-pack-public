#!/usr/bin/env python3
"""Compare the market file's vendors (config/market.json) with this repository's competitor list, both ways.

  python3 scripts/sync_competitors.py [--registry <market.json | vendor_registry.json>] [--check]
  python3 scripts/sync_competitors.py [--registry <file>] --add-pillar-vendors [--dry-run]

One source of truth for what the brief watches: `vendors` in config/market.json (the brief engine in apps/sentinel reads it).
The pack recognises a vendor in a call, ticket or brief card only if it is on `competitors` in config/company.json.
The two lists drift. This script shows the drift and prints the lines a person would add. The market file proposes; the
the competitor list in config/company.json decides, by a person. Without --add-pillar-vendors it never edits either list, never changes
config/company.json and uses no network.

--add-pillar-vendors (a person's, or the orchestrator's monthly step; never the market-sentinel agent) appends to "competitors"
in config/company.json every vendor in group A that sits in one of the market file's pillars, in the line format --check
proposes. Vendors in no pillar (or in a pillar called "community") are not added. A vendor in "excluded_vendors" is never
proposed or added. Existing entries are never removed, reordered or changed; the file's formatting is kept (new lines are
inserted before the list's closing bracket). Aliases and exact_case_aliases are copied from the market file; a name that is
also an ordinary English word goes in exact_case_aliases when the market file gives none (ORDINARY_WORDS below; extend it
when one slips through). "competes_with" is read from the vendor in the market file; when it gives none, it is guessed from the
other vendors in the same pillar (check it). --dry-run prints what would be added and writes nothing.

An "excluded_vendors" entry is a plain name (permanent) or {"name", "since", "until": "next_monthly_sweep", "why"}. For a
time-limited entry, --add-pillar-vendors asks the run registry (apps/sentinel/state/vendor_registry.json, written by every run
of the brief engine; read from the sentinel-state branch when that holds a newer one) whether the vendor is still an active
source whose last_signal is LATER than "since": if so the exclusion is lifted (the entry is removed and the vendor added to
competitors, so its brief cards show); if not it stays excluded. --check reports what the next monthly run would do and writes nothing.

  A  in the market file, not recognised by the competitor list: calls and tickets that name them are not picked up.
  B  on the competitor list, not in the market file: the brief will never carry a card about them.

Which vendors: --registry (a file shaped like config/market.json, with "vendors", or like the run registry, with "sources"),
else config/market.json. The first line of the output says which one was used. What it counts: vendors whose role is
competitor (the default). Publications, the platforms you build on (role platform, brief_match.platform_names) and your
own company are left out. Recognition uses the same function the brief matcher uses (brief_match.canonical: the name or any alias).
--check exits 1 when either list has a difference (for automation); otherwise the exit code is 0. Exit 2: no vendor list found.
"""
import json, re, sys
from pathlib import Path
from common import ROOT, company, load_json, update_company
import brief_match

MARKET_FILE = "config/market.json"
RUN_REGISTRY = "apps/sentinel/state/vendor_registry.json"      # written by every run of the brief engine (state is git-ignored)
DEFAULT_BRANCH_PATH = RUN_REGISTRY
NOT_VENDOR_ROLES = {"platform", "publication", "self", "news"}   # a platform you build on, a news site, your own company: not a competitor
COMMUNITY = {"", "community", "?"}                               # a pillar id that is not a market pillar: --add-pillar-vendors skips it
# vendor names that are also ordinary English words: searched with their capitals kept, like "Fleet" and "Wigeon"
ORDINARY_WORDS = {"muster", "trestle", "fleet", "wigeon", "jump", "santa", "workshop", "alloy", "anchor", "apex",
                  "arc", "atlas", "beacon", "bridge", "canvas", "cloud", "compass", "core", "crown", "dash", "echo", "edge", "ember", "field",
                  "flow", "forge", "fusion", "gate", "glass", "guard", "harbor", "hive", "horizon", "island", "kernel", "key", "lantern", "level", "lift",
                  "link", "mesh", "mint", "nest", "node", "orbit", "patch", "pilot", "pivot", "pulse", "relay", "ridge", "rocket", "shield", "signal",
                  "spark", "spring", "stack", "stream", "summit", "swift", "thread", "tide", "tower", "vault", "wave", "wing", "zero"}


def branch_registry(repo=None):
    """(parsed run registry, 'origin/sentinel-state:<path>') read from the sentinel-state branch with `git show`, or (None, '') when absent.
    Uses fetch_brief's branch reader and the ref and path in config/adapters.json (sources.brief.state_branch). Never fetches."""
    import fetch_brief
    spec = (load_json("config/adapters.json") or {}).get("sources", {}).get("brief") or {}
    if "state_branch" not in spec: return None, ""
    rel = spec["state_branch"].get("registry", DEFAULT_BRANCH_PATH)
    text = fetch_brief.branch_text(spec, rel, repo=repo)
    if text is None: return None, ""
    try: return json.loads(text), f"{spec['state_branch']['ref']}:{rel}"
    except ValueError: return None, ""


def find_registry(arg, repo=None):
    """(parsed vendor list or None, label, how, error). --registry, else config/market.json. `repo` is accepted for the tests and unused."""
    p = Path(arg) if arg else ROOT / MARKET_FILE
    if arg and not p.is_file(): return None, str(p), "given with --registry", "not a file"
    if not p.is_file(): return None, MARKET_FILE, "the market file", "not found"
    return _read(p, "given with --registry" if arg else "the market file, the one source of truth for the brief")


def _read(p, how):
    try: reg = json.loads(p.read_text(encoding="utf-8"))
    except ValueError as e: return None, str(p), how, f"not valid JSON ({e})"
    try: shown = str(p.relative_to(ROOT))
    except ValueError: shown = str(p)
    return reg, shown, how, None


def rows(doc):
    """Normalised vendor rows from either shape: config/market.json ("vendors") or the run registry ("sources").
    Each row: vendor, role, pillar, tier, active, last_signal, aliases, exact_case_aliases, competes_with."""
    out = []
    for v in doc.get("vendors") or []:
        out.append({"vendor": v.get("name") or "", "role": (v.get("role") or "competitor").lower(), "pillar": v.get("pillar") or "", "tier": v.get("tier") or "",
                    "active": bool(v.get("sources")) if "sources" in v else True, "last_signal": None, "aliases": v.get("aliases"),
                    "exact_case_aliases": v.get("exact_case_aliases"), "competes_with": v.get("competes_with")})
    for s in doc.get("sources") or []:
        out.append({"vendor": (s.get("vendor") or "").strip(), "role": (s.get("role") or "competitor").lower(), "pillar": s.get("pillar") or "", "tier": s.get("tier") or "",
                    "active": s.get("active", True) is not False, "last_signal": s.get("last_signal"), "aliases": None, "exact_case_aliases": None, "competes_with": None})
    return out


def market_vendors():
    """The vendors of config/market.json as rows ([] when the file is absent)."""
    return rows(load_json(MARKET_FILE) or {})


def tracked(registry, cfg):
    """{display name: {'pillars': set, 'roles': set, 'sources': n, 'aliases', 'exact_case_aliases', 'competes_with'}} for vendors worth comparing."""
    co = cfg["company"].lower(); out = {}
    for s in rows(registry):
        name = s["vendor"]
        if not name or not s["active"] or s["role"] in NOT_VENDOR_ROLES: continue
        if co in name.lower() or brief_match.norm(name) in brief_match.platform_names(cfg): continue
        v = out.setdefault(name, {"pillars": set(), "roles": set(), "sources": 0, "aliases": None, "exact_case_aliases": None, "competes_with": None})
        v["pillars"].add(s["pillar"] or "?"); v["roles"].add(s["role"]); v["sources"] += 1
        for k in ("aliases", "exact_case_aliases", "competes_with"):
            if s[k] is not None and v[k] is None: v[k] = list(s[k])
    return out


def product_guess(v, cfg):
    """The owned products a vendor competes with. The vendor's own `competes_with` in config/market.json when it gives one; otherwise a guess from the
    other vendors in the market file that sit in the same pillar (the products most of them compete with). Only products in config/company.json."""
    known = [cfg["core_product"]] + list((cfg.get("products") or {}).get("addons") or [])
    if v.get("competes_with") is not None: return [p for p in v["competes_with"] if p in known] or list(v["competes_with"])
    by_pillar = {}
    for m in market_vendors():
        if m["role"] in NOT_VENDOR_ROLES or not m["competes_with"]: continue
        by_pillar.setdefault(m["pillar"], []).append(tuple(m["competes_with"]))
    for p in sorted(v["pillars"]):
        votes = by_pillar.get(p) or []
        if votes:
            best = max(sorted(set(votes)), key=votes.count)
            return [x for x in best if x in known] or list(best)
    return []


def without_feeds(registry):
    """[{name, role, website}] named in the market file's "_without_feeds": named during set-up, no feed confirmed yet. Watched in calls and tickets, not by the brief."""
    return [x for x in (registry.get("_without_feeds") or []) if isinstance(x, dict) and x.get("name")]


def compare(registry, cfg):
    trk = tracked(registry, cfg)
    a = {n: v for n, v in sorted(trk.items()) if brief_match.competitor(n, cfg) is None and not brief_match.is_excluded(n, cfg)}
    seen = {c["name"] for n in trk for c in [brief_match.competitor(n, cfg)] if c}
    waiting = {brief_match.norm(x["name"]) for x in without_feeds(registry)}
    b = [c for c in cfg["competitors"] if c["name"] not in seen and brief_match.norm(c["name"]) not in waiting]      # watched-without-a-source is not missing
    return trk, a, b


def is_pillar_vendor(v):
    return any((p or "").lower() not in COMMUNITY for p in v["pillars"])


def competitor_line(name, v, cfg):
    """The line --check proposes, as a dict in the key order the file uses (name, aliases, [exact_case_aliases], competes_with)."""
    exact = v.get("exact_case_aliases")
    word = len(name.split()) == 1 and name.lower() in ORDINARY_WORDS and not v.get("aliases") and not exact
    aliases = list(v["aliases"]) if v.get("aliases") is not None else ([] if word else [name])
    if word: exact = [name]
    e = {"name": name, "aliases": aliases}
    if exact: e["exact_case_aliases"] = list(exact)
    e["competes_with"] = product_guess(v, cfg)       # a pillar with no competing product (service desk): an empty list
    return e


def add_text(text, lines):
    """Insert JSON lines at the end of the "competitors" array of config/company.json's text, touching nothing else."""
    m = re.search(r'"competitors"\s*:\s*\[\n', text)
    if not m: raise ValueError('no "competitors": [ array found in config/company.json')
    end = text.index("\n  ]", m.end())          # the array's closing bracket, two spaces in, as the file is laid out
    head = text[:end].rstrip()
    if not head.endswith(","): head += ","
    return head + "\n" + ",\n".join("    " + json.dumps(e) for e in lines) + text[end:]


def sweep_outcome(registry, cfg):
    """[(entry, last_signal or None, lifted)] for every excluded_vendors entry with until 'next_monthly_sweep'.
    Lifted: the registry lists the vendor as an active competitor source in a pillar whose last_signal is later than 'since'."""
    from datetime import date
    out = []; reg_rows = rows(registry)
    for e in brief_match.excluded_entries(cfg):
        if e.get("until") != "next_monthly_sweep": continue
        try: since = date.fromisoformat(e["since"])
        except (KeyError, ValueError): since = None
        last = None
        for s in reg_rows:
            if not s["active"] or brief_match.norm(s["vendor"]) != brief_match.norm(e["name"]): continue
            if s["role"] in NOT_VENDOR_ROLES or (s["pillar"] or "").lower() in COMMUNITY: continue
            ls = s.get("last_signal")
            try: d = date.fromisoformat(ls) if ls else None
            except ValueError: d = None
            if d and (last is None or d > last): last = d
        out.append((e, last.isoformat() if last else None, bool(since and last and last > since)))
    return out


def sweep_line(e, last, lifted, would=False):
    if lifted:
        return f"{e['name']} found again by the monthly sweep (last signal {last}): exclusion lifted, added to competitors; its brief cards will now show."
    return f"{e['name']} still excluded: not found again since {e.get('since', 'not available')}."


def remove_excluded(text, names):
    """Remove the named entries from the "excluded_vendors" array of config/company.json's text, touching nothing else."""
    m = re.search(r'"excluded_vendors"\s*:\s*', text)
    arr, end = json.JSONDecoder().raw_decode(text, m.end())
    keep = [x for x in arr if brief_match.norm(x["name"] if isinstance(x, dict) else x) not in {brief_match.norm(n) for n in names}]
    return text[:m.end()] + json.dumps(keep) + text[end:]


def add_pillar_vendors(a, cfg, dry, lifted=()):
    """Group A restricted to pillar vendors, appended to config/company.json. Returns the lines added."""
    todo = {n: v for n, v in a.items() if is_pillar_vendor(v)}
    skipped = [n for n in a if n not in todo]
    new = [competitor_line(n, v, cfg) for n, v in todo.items()]
    if lifted and not dry:
        def text_edit(t):
            out = remove_excluded(t, lifted)
            return add_text(out, new) if new else out
        def mutate(c):
            gone = {brief_match.norm(n) for n in lifted}
            c["excluded_vendors"] = [x for x in c.get("excluded_vendors") or [] if brief_match.norm(x["name"] if isinstance(x, dict) else x) not in gone]
            c.setdefault("competitors", []).extend(new)
        update_company(mutate, ROOT, legacy_text=text_edit)
        print(f"--add-pillar-vendors: exclusion lifted for {', '.join(lifted)}; removed from \"excluded_vendors\"." + (f" Added {len(new)} to \"competitors\" (check competes_with):" if new else ""))
        for e in new: print("   " + json.dumps(e) + ",")
        if skipped: print(f"   not added (no pillar in the market file): {', '.join(skipped)}")
        return new
    if not new:
        print("--add-pillar-vendors: nothing to add (every pillar vendor is already recognised or excluded)." + (f" Community-only, not added: {', '.join(skipped)}." if skipped else "")); return []
    print(f"--add-pillar-vendors: {'would add' if dry else 'added'} {len(new)} to \"competitors\" in config/company.json (check competes_with):")
    for e in new: print("   " + json.dumps(e) + ",")
    if skipped: print(f"   not added (no pillar in the market file): {', '.join(skipped)}")
    if dry: print("--dry-run: nothing was written.")
    else: update_company(lambda c: c.setdefault("competitors", []).extend(new), ROOT, legacy_text=lambda t: add_text(t, new))
    return new


def run_registry(doc, repo=None):
    """The registry that carries last_signal for the monthly exclusion check: the file given with --registry when it is a run registry,
    else the local run's copy, else the sentinel-state branch's. Returns (registry, label), or ({}, 'none') when there is none."""
    if doc.get("sources") is not None: return doc, "the registry given"
    p = ROOT / RUN_REGISTRY
    if p.is_file():
        try: return json.loads(p.read_text(encoding="utf-8")), RUN_REGISTRY + " (a local run's copy)"
        except ValueError: pass
    reg, label = branch_registry(repo)
    return (reg, label) if reg is not None else ({}, "none")


def main(argv):
    if "-h" in argv or "--help" in argv: print(__doc__); return 0
    arg = argv[argv.index("--registry") + 1] if "--registry" in argv and argv.index("--registry") + 1 < len(argv) else None
    registry, shown, how, err = find_registry(arg)
    if registry is None:
        print("NO REGISTRY: " + (f"{shown}: {err}" if shown else "no vendor list found") + f". Expected {MARKET_FILE} or a file given with --registry. The two lists were not compared."); return 2
    cfg = company(); trk, a, b = compare(registry, cfg)
    n_active = sum(1 for s in rows(registry) if s["active"])
    print(f"vendor list: {shown} ({how}); {n_active} active vendors or sources, {len(trk)} vendors compared")
    print(f"competitors in config/company.json: {len(cfg['competitors'])} in config/company.json")
    ex = sorted(n for n in trk if brief_match.is_excluded(n, cfg))
    if cfg.get("excluded_vendors"): print(f"excluded by the owner (never proposed or added): {', '.join(brief_match.excluded_label(cfg))}" + (f"; in this list: {', '.join(ex)}" if ex else "; not in this list"))
    print(f"A. in the market file, not recognised by the competitor list: {len(a)}")
    for n, v in a.items():
        print(f"   - {n}  [{', '.join(sorted(v['roles']))}; {', '.join(sorted(v['pillars']))}; {v['sources']} entr{'y' if v['sources'] == 1 else 'ies'}]" + ("" if is_pillar_vendor(v) else " no pillar: --add-pillar-vendors skips it"))
    if a:
        print("   lines a person could add to \"competitors\" in config/company.json (not added; check competes_with):")
        for n, v in a.items():
            print("     " + json.dumps(competitor_line(n, v, cfg)) + ",")
    print(f"B. on the competitor list, not in the market file: {len(b)}")
    for c in b:
        print(f"   - {c['name']}  [competes with {', '.join(c.get('competes_with') or []) or 'not available'}; aliases {', '.join(c.get('aliases') or [])}]")
    if b:
        print(f"   to watch one, a person adds it to \"vendors\" in {MARKET_FILE} (name, aliases, pillar, tier, sources); the feed address is not available here.")
    c_ = [x for x in without_feeds(registry) if (x.get("role") or "competitor").lower() == "competitor"]
    if c_:
        print(f"C. named in set-up, no feed confirmed yet: {len(c_)} (watched in calls and tickets; the brief cannot carry cards about them, and its page says so)")
        for x in c_: print(f"   - {x['name']}  [website {x.get('website') or 'not available'}; to add a feed: python3 apps/sentinel/discover_sources.py --vendor \"{x['name']}\" --site <url>]")
    if not a and not b: print("the two lists agree." + (" (Those in C are not a difference: they are known, with no source yet.)" if c_ else ""))
    reg, reg_label = run_registry(registry)
    sweep = sweep_outcome(reg, cfg)
    adding = "--add-pillar-vendors" in argv and "--check" not in argv
    for e, last, lifted in sweep:
        print(("" if adding else "next monthly run: ") + sweep_line(e, last, lifted))
    if adding:
        names = [e["name"] for e, _, lifted in sweep if lifted]
        if names:       # lift in memory so the vendor is a group A candidate, with its pillar-guessed line
            cfg2 = dict(cfg); cfg2["excluded_vendors"] = [x for x in cfg["excluded_vendors"] if brief_match.norm(x["name"] if isinstance(x, dict) else x) not in {brief_match.norm(n) for n in names}]
            merged = {"vendors": registry.get("vendors") or [], "sources": (registry.get("sources") or []) + [s for s in (reg.get("sources") or []) if brief_match.norm(s.get("vendor") or "") in {brief_match.norm(n) for n in names}]}
            a = compare(merged, cfg2)[1]; cfg = cfg2
        add_pillar_vendors(a, cfg, "--dry-run" in argv, names); return 0
    print("nothing was written; config/company.json is unchanged.")
    return 1 if ("--check" in argv and (a or b)) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
