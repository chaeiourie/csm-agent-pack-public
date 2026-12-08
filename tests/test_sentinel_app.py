#!/usr/bin/env python3
"""The brief engine in apps/sentinel: the boundary, the contract, the registry comparison, an offline replay of the demo market.

Nothing here uses the network, a key or a model. The replay works in a temporary state folder and the test checks
that it wrote nothing in the repository. The engine's own regression suite is run by apps/sentinel/tests/run_tests.py and,
here, as one check.

Run: python3 tests/test_sentinel_app.py
"""
import ast, contextlib, copy, io, json, os, re, shutil, subprocess, sys, tempfile, warnings
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "apps/sentinel"
sys.path.insert(0, str(ROOT / "scripts"))
import fetch_brief, brief_match, sync_competitors, compare_briefs, common
from common import company, normalise_brief

fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))

ENV = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLOUDFLARE_API_TOKEN", "SENTINEL_STATE", "SENTINEL_HOME")}
ENV["PYTHONDONTWRITEBYTECODE"] = "1"
def sh(*args, env=None, cwd=ROOT):
    p = subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True, env=env or ENV, cwd=cwd)
    return p.returncode, p.stdout + p.stderr
def tree():
    """Every file in the repository with its size and mtime, leaving out git's own folder and bytecode."""
    out = {}
    for dp, dn, fn in os.walk(ROOT):
        dn[:] = [d for d in dn if d not in (".git", "__pycache__")]
        for f in fn:
            if f.endswith(".pyc"): continue
            p = Path(dp) / f; s = p.stat(); out[str(p.relative_to(ROOT))] = (s.st_size, s.st_mtime_ns)
    return out

# ---------------------------------------------------------------- the app is where the plan says, and nothing outward is in it
need = ["engine/run_cycle.sh", "engine/sentinel_paths.py", "engine/week_json.py", "engine/market.py", "discover_sources.py", "src/build_site.py", "src/safe_publish.py", "run.py",
        "tests/run_tests.py", "seed/latest_ingest.json", "contract/week-of-2026-11-16.week.json", "replay/sitecustomize.py"]
check("the app has its engine, market reader, site build, tests, seed and contract, and the market file is at config/market.json",
      all((APP / f).is_file() for f in need) and (ROOT / "config/market.json").is_file(), str([f for f in need if not (APP / f).is_file()]))
left_out = ["engine/archive", "engine/alerts", "engine/llm/cache", "alerts", "archive", "llm/cache", "store/manager", "dist", "state", "src/deploy.py", "src/access_setup.py", "engine/llm/usage_ledger.jsonl", "seed/llm/usage_ledger.jsonl"]
tracked = subprocess.run(["git", "ls-files", "apps/sentinel"], cwd=ROOT, capture_output=True, text=True).stdout.split() or [str(p.relative_to(ROOT)) for p in APP.rglob("*") if p.is_file()]
check("what the plan leaves behind is not in the app: archive, built site, alerts, model cache, manager pages, ledgers, run state, the deploy step",
      not [f for f in tracked if re.search(r"/(archive|alerts|dist|state|cache|manager)/|usage_ledger|/deploy\.py$|/access_setup\.py$|/last_run\.out$|/latest_alert\.md$", f)], str([f for f in tracked if re.search(r"/(archive|alerts|dist|state|cache|manager)/|usage_ledger|deploy\.py", f)][:5]))
check("run state is git-ignored", subprocess.run(["git", "check-ignore", "-q", "apps/sentinel/state/x"], cwd=ROOT).returncode == 0 and "apps/sentinel/state/" in (ROOT / ".gitignore").read_text(encoding="utf-8"))
code = {p: p.read_text(encoding="utf-8") for p in list(APP.rglob("*.py")) + list(APP.rglob("*.sh")) if "state" not in p.relative_to(APP).parts[:1] and "__pycache__" not in p.parts}
def parse(text):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return ast.parse(text)
def workspace_refs():
    """/workspace in executable code: string constants that are not docstrings, and shell lines that are not comments."""
    out = []
    for p, t_ in code.items():
        if p.name == "run_tests.py": continue      # the engine's own suite holds the pattern it looks for, as a regular expression
        if p.suffix == ".sh":
            out += [p.name for l in t_.splitlines() if "/workspace" in l and not l.strip().startswith("#")]
            continue
        tree_ = parse(t_)
        doc = {id(n.body[0].value) for n in ast.walk(tree_) if getattr(n, "body", None) and isinstance(n.body, list) and n.body and isinstance(n.body[0], ast.Expr)}
        out += [p.name for n in ast.walk(tree_) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in doc and "/workspace" in n.value]
    return out
check("no /workspace path and no sync step remain in the app's code", not workspace_refs() and not (APP / "engine/sync.py").exists() and not (APP / "sync.py").exists(), str(workspace_refs()[:4]))
rc, out = sh(APP / "run.py")
check("run.py has no full mode and no deploy: without --check-only it refuses", rc == 2 and "--check-only" in out, out[:120])
wf_raw = (ROOT / ".github/workflows/sentinel-weekly.yml").read_text(encoding="utf-8"); wf = re.sub(r"(?m)^\s*#.*$", "", wf_raw)
check("the weekly workflow can run offline (a manual choice), runs check-only, and has no deploy step, no push of code and no secret but the model key and the owner's no-trace terms",
      "offline" in wf and "run.py --check-only" in wf and not re.search(r"deploy\.py|wrangler|git push|CLOUDFLARE_API_TOKEN", wf) and "upload-artifact" in wf and "week-of-*.week.json" in wf
      and set(re.findall(r"secrets\.([A-Z_]+)", wf)) == {"MODEL_API_KEY", "NO_TRACE_TERMS"})

# ---------------------------------------------------------------- the boundary
scripts_py = {p.stem: p for p in (ROOT / "scripts").glob("*.py")}
app_py = {p: parse(t) for p, t in code.items() if p.suffix == ".py"}
app_names = {p.stem for p in app_py}
def imported(tree_):
    for n in ast.walk(tree_):
        if isinstance(n, ast.Import):
            for a in n.names: yield a.name.split(".")[0]
        elif isinstance(n, ast.ImportFrom) and n.module and not n.level: yield n.module.split(".")[0]
        elif isinstance(n, ast.Call) and getattr(n.func, "id", getattr(n.func, "attr", "")) in ("__import__", "import_module") and n.args \
                and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str): yield n.args[0].value.split(".")[0]
bad = sorted({f"{p.relative_to(APP)} imports {m}" for p, t in app_py.items() for m in imported(t) if m == "scripts" or (m in scripts_py and m not in app_names)})
check("nothing under apps/sentinel imports from scripts/", not bad, "; ".join(bad[:4]))
PATHISH = re.compile(r"^(\.\./)*(data|reviews|signals|drafts|actions|config|scripts|decks|outbox|evals|handoff|schemas|playbooks|plugin|state|site)/")
SANCTIONED = {"config/market.json"}      # the one file the engine reads from outside its own folder (engine/sentinel_paths.py: MARKET)
hits = []
for p, t in app_py.items():
    depth = len(p.relative_to(APP).parts)
    for n in ast.walk(t):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and "\n" not in n.value and len(n.value) < 200 and ((PATHISH.match(n.value) and n.value not in SANCTIONED) or "csm-agent-pack" in n.value):
            hits.append(f"{p.relative_to(APP)}: {n.value!r}")
        if isinstance(n, ast.Subscript) and isinstance(n.value, ast.Attribute) and n.value.attr == "parents" and isinstance(n.slice, ast.Constant) \
                and isinstance(n.slice.value, int) and n.slice.value >= depth:
            hits.append(f"{p.relative_to(APP)}: parents[{n.slice.value}] leaves the app folder")
check("nothing under apps/sentinel opens the agent pack's data/, state/, reviews/, signals/, drafts/ or actions/ (the one sanctioned outside read is config/market.json)", not hits, "; ".join(hits[:4]))
_sp = (APP / "engine/sentinel_paths.py").read_text(encoding="utf-8")
check("the engine finds the market file at config/market.json (or SENTINEL_MARKET) and nothing else outside its folder", "SENTINEL_MARKET" in _sp and '"config" / "market.json"' in _sp and "REPO_ROOT = HOME.parent.parent" in _sp)
bad = sorted({f"{p.name} imports {m}" for p in (ROOT / "scripts").glob("*.py") for m in imported(parse(p.read_text(encoding="utf-8"))) if m == "apps" or (m in app_names and m not in scripts_py)})
path_hacks = sorted({p.name for p in (ROOT / "scripts").glob("*.py") if re.search(r"sys\.path\.(insert|append)\([^)]*apps", p.read_text(encoding="utf-8"))})
check("nothing in scripts/ imports from apps/sentinel", not bad and not path_hacks, "; ".join(bad[:4] + path_hacks))
names = []
with open(ROOT / "data/inbox/salesforce/accounts.csv", newline="", encoding="utf-8") as fh:
    import csv; names = [r["Name"] for r in csv.DictReader(fh) if r.get("Name")]
blob = "\n".join(p.read_text(errors="ignore", encoding="utf-8") for p in APP.rglob("*") if p.is_file() and p.suffix in (".py", ".sh", ".json", ".md", ".yml") and "state" not in p.relative_to(APP).parts[:1])
check("no account name from the agent pack's records appears anywhere in the app (the market side knows nothing about customers)", names and not [n for n in names if n.lower() in blob.lower()], str([n for n in names if n.lower() in blob.lower()][:3]))

# Boundary, both directions: the market side never reaches the agent pack's customer data, and the brief carries none of it.
OTHER_PATHS = ("data/accounts", "data/inbox", "data/metrics", "signals/", "drafts/", "actions/", "reviews/")
def literals(p, t):      # string literals that are not docstrings (py), or the whole text (sh, yml)
    if p.suffix != ".py": return [t]
    tree_ = parse(t); doc = {id(n.value) for n in ast.walk(tree_) if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant)}
    return [n.value for n in ast.walk(tree_) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in doc]
reach = sorted({f"{p.relative_to(APP)} mentions {c}" for p, t in code.items() if p.suffix in (".py", ".sh", ".yml", ".yaml") and p.relative_to(APP).parts[0] != "tests"
                for c in OTHER_PATHS if any(c in lit for lit in literals(p, t))})
check("boundary: no code or workflow under apps/sentinel names data/accounts, data/inbox, data/metrics, signals/, drafts/, actions/ or reviews/ of the agent pack", not reach, "; ".join(reach[:4]))
check("boundary: nothing under apps/sentinel reads the agent pack's state/ (its own state is apps/sentinel/state)", not [p.name for p, t in code.items() if p.suffix in (".py", ".sh") and re.search(r"[\"'](\.\./)+state/|[\"']state/(capabilities|risk|brief|weekly|shadow)", t)])
ids, cust = set(), set()
with open(ROOT / "data/inbox/salesforce/accounts.csv", newline="", encoding="utf-8") as fh:
    for r in csv.DictReader(fh): ids.add(r["Id"]); cust.add(r["Name"])
for f in (ROOT / "data/accounts").glob("*.json"):
    a = json.loads(f.read_text(encoding="utf-8")); ids.add(a["account_id"]); cust.add(a["name"])
wk = [ROOT / "data/inbox/brief/week.json"] + sorted((APP / "contract").glob("*.week.json")) + sorted((APP / "state/store").glob("*.week.json") if (APP / "state/store").is_dir() else [])
txt = {f.name if f.parent.name != "brief" else "brief/week.json": f.read_text(encoding="utf-8") for f in wk if f.is_file()}
leak = [(n, x) for n, t in txt.items() for x in sorted(ids | cust) if x and x.lower() in t.lower()]
check(f"boundary: brief/week.json (and the {len(txt) - 1} contract and store week files) contain no account id or account name from the agent pack's records", "brief/week.json" in txt and not leak, str(leak[:3]))
check("the named-accounts hook stays empty: no account_watchlist.json is seeded or committed under apps/sentinel", not [f for f in tracked if f.endswith("account_watchlist.json")])
# ---------------------------------------------------------------- the contract
cdir = APP / "contract"; pat = "week-of-*.week.json"; fixtures = sorted(cdir.glob(pat)); schema = common.load_json("config/adapters.json")["sources"]["brief"]["schema"]
check("two week.json files of the demo market are kept as the contract fixture, the newest is week 2026-11-16", len(fixtures) >= 2 and fetch_brief.newest(cdir, pat).name == "week-of-2026-11-16.week.json")
for f in fixtures:
    w = json.loads(f.read_text(encoding="utf-8")); nb = normalise_brief(w)
    items = brief_match.items(nb)
    check(f"{f.name}: fetch_brief validation accepts it, normalise_brief adapts it, brief_match reads {len(items)} items",
          fetch_brief.problems(w, schema) == [] and w["week"] in f.name and nb["cards"] and all(c["id"] and c["modules"] is not None for c in nb["cards"])
          and any(i["kind"] == "card" for i in items) and any(i["kind"] == "risk_line" for i in items) and any(i["kind"] == "win_line" for i in items), str(fetch_brief.problems(w, schema)))
w = json.loads(fixtures[-1].read_text(encoding="utf-8")); cfg = company()
vend = {i["vendor"] for i in brief_match.items(normalise_brief(w)) if i.get("vendor")}
check("brief_match runs on the fixture: a vendor on the competitor list is matched to an account that lists it",
      any(brief_match.match(c, {"competitors_present": [c["vendor"]], "products_owned": []}, cfg) == "vendor" for c in normalise_brief(w)["cards"] if brief_match.competitor(c["vendor"], cfg)) and vend)
check("a changed shape is caught: a wrong schema, a card without tests and a bad week date are all reported",
      len(fetch_brief.problems({**w, "schema": "sentinel.week/2"}, schema)) == 1 and any("lacks tests" in p for p in fetch_brief.problems({**w, "cards": [{"vendor": "x", "title": "t", "modules": []}]}, schema))
      and any("not a date" in p for p in fetch_brief.problems({**w, "week": "soon"}, schema)))

# fetch_brief reads the local engine output and says which source it used (run in a temporary copy of the repository)
base = Path(tempfile.mkdtemp(prefix="fetch-brief-")); root = base / "repo"
for d in ("config", "scripts"): shutil.copytree(ROOT / d, root / d, ignore=shutil.ignore_patterns("__pycache__"))
ad = json.loads((root / "config/adapters.json").read_text(encoding="utf-8"))
ad["sources"]["brief"].pop("state_branch", None); (root / "config/adapters.json").write_text(json.dumps(ad), encoding="utf-8")      # a temporary copy has no sentinel-state branch to read
def fb(*flags, local=None):
    for d in ("apps", "data"): shutil.rmtree(root / d, ignore_errors=True)
    if local is not None:
        where = root / "apps/sentinel/state/store"; where.mkdir(parents=True, exist_ok=True)
        for f in local: shutil.copy(cdir / f, where / f)
    return sh(root / "scripts/fetch_brief.py", *flags, cwd=root)
old, new = "week-of-2026-11-09.week.json", "week-of-2026-11-16.week.json"
rc, out = fb("--check", local=[new])
check("fetch_brief: the local engine output is read and the report says so", rc == 0 and "source: the local sentinel output" in out and "week 2026-11-16" in out, out[:300])
rc, out = fb("--check", local=[old, new])
check("fetch_brief: with two weeks stored, the newest is used, and the report names no other repository, checkout or original", rc == 0 and "week 2026-11-16" in out and "week 2026-11-09" not in out and not re.search(r"original|checkout|WARNING", out), out[:300])
rc, out = fb("--check", local=[old])
check("fetch_brief: a single older week is used as it is", rc == 0 and "week 2026-11-09" in out, out[:300])
rc, out = fb("--check", local=[])
check("fetch_brief: an empty local folder is NOT CONNECTED", rc == 1 and "NOT CONNECTED" in out)
rc, out = fb("--check")
check("fetch_brief: with no local output it says NOT CONNECTED, names the folder and how to build a week, and exits 1 when the inbox has no brief",
      rc == 1 and "NOT CONNECTED" in out and "No brief in the inbox either" in out and "apps/sentinel/state/store" in out and "run.py --check-only" in out, out[:300])
rc, out = fb("--write", local=[new])
check("fetch_brief: --write copies the local week into the inbox, unchanged", rc == 0 and (root / "data/inbox/brief/week.json").read_bytes() == (cdir / new).read_bytes())
shutil.rmtree(base, ignore_errors=True)

# ---------------------------------------------------------------- the vendor comparison: config/market.json against config/company.json
# One source of truth for what the brief watches is `vendors` in config/market.json. The fixture config below is the repository config
# narrowed to the vendors the market file lists, so the real list may grow without breaking these checks.
market = json.loads((ROOT / "config/market.json").read_text(encoding="utf-8"))
MARKET_NAMES = {v["name"] for v in market["vendors"] if (v.get("role") or "competitor") == "competitor"}
fx_cfg = copy.deepcopy(cfg); fx_cfg["competitors"] = [c for c in fx_cfg["competitors"] if c["name"] in MARKET_NAMES]
registry = market; live = sync_competitors.compare(registry, cfg)
def mv(name, pillar, tier="watch", **kw): return {"name": name, "pillar": pillar, "tier": tier, "sources": [{"kind": "rss", "url": f"https://{name.lower().replace(' ', '')}.example/feed"}], **kw}
check("sync_competitors: compares the market file's vendors with the agent pack's competitors on the repository's own files",
      len(live[0]) >= 12 and isinstance(live[1], dict) and isinstance(live[2], list) and sync_competitors.compare(registry, fx_cfg)[1] == {} and sync_competitors.compare(registry, fx_cfg)[2] == [])
cfg2 = copy.deepcopy(fx_cfg); cfg2["competitors"] = [c for c in cfg2["competitors"] if c["name"] != "Wrenchly"] + [{"name": "Zorbex", "aliases": ["Zorbex"], "competes_with": ["Tallyroot Dispatch"]}]
reg2 = copy.deepcopy(registry)
reg2["vendors"] += [mv("Quillport", "assurance", aliases=["Quillport"], competes_with=["Tallyroot Assure"]), mv("Dormant Co", "field_ops", sources=[]), mv("Reviewco", "community")]
reg2["sources"] = [{"vendor": "Vanecrew", "role": "competitor", "pillar": "field_ops", "tier": "primary", "url": "u", "kind": "rss", "active": True}]
trk, a, b = sync_competitors.compare(reg2, cfg2)
check("sync_competitors A: a vendor in the market file that the agent pack cannot recognise is listed; a vendor with no source, a publication, a platform and your own company are not",
      {"Quillport", "Reviewco", "Wrenchly"} <= set(a) and "Dormant Co" not in a and "Field Ops Weekly" not in trk and "Arbolux" not in trk and "Tallyroot" not in trk, str(sorted(a)))
check("sync_competitors A: a vendor known by an alias is recognised (Vanecrew is the agent pack's Crewvane, wrench lee is Wrenchly)", "Vanecrew" not in a and "Crewvane" not in a
      and "Wrench Lee" not in sync_competitors.compare({"sources": [{"vendor": "Wrench Lee", "pillar": "field_ops"}]}, fx_cfg)[1])
check("sync_competitors B: an agent-pack competitor the market file does not list is listed (a vendor added to the agent pack list only)", [c["name"] for c in b] == ["Zorbex"], str([c["name"] for c in b]))
tmp = Path(tempfile.mkdtemp()); (tmp / "r.json").write_text(json.dumps(reg2), encoding="utf-8")
before = {p: p.read_bytes() for p in (ROOT / "config/company.json", ROOT / "config/market.json", tmp / "r.json")}
rc, out = sh(ROOT / "scripts/sync_competitors.py", "--registry", tmp / "r.json")
rc_check, _ = sh(ROOT / "scripts/sync_competitors.py", "--registry", tmp / "r.json", "--check")
rc_none, out_none = sh(ROOT / "scripts/sync_competitors.py", "--registry", tmp / "missing.json")
agree = {"sources": [{"vendor": c["name"], "role": "competitor", "pillar": "field_ops", "url": "u", "kind": "rss", "tier": "primary"} for c in cfg["competitors"]]}
(tmp / "ok.json").write_text(json.dumps(agree), encoding="utf-8"); rc_ok, out_ok = sh(ROOT / "scripts/sync_competitors.py", "--registry", tmp / "ok.json", "--check")
check("sync_competitors: prints the lines a person would add, exits 0 by default, 1 with --check when the lists differ, 2 with no vendor list, 0 when they agree",
      rc == 0 and '{"name": "Quillport", "aliases": ["Quillport"], "competes_with": ["Tallyroot Assure"]}' in out and rc_check == 1 and rc_none == 2 and "NO REGISTRY" in out_none and rc_ok == 0 and "the two lists agree" in out_ok, f"{rc} {rc_check} {rc_none} {rc_ok}")
check("sync_competitors writes nothing: neither list, nor the file given, is changed", all(p.read_bytes() == v for p, v in before.items()))
shutil.rmtree(tmp, ignore_errors=True)
rc, out = sh(ROOT / "scripts/sync_competitors.py")
check("sync_competitors runs on the repository as it is and names the vendor list it used (config/market.json)", rc == 0 and "vendor list: config/market.json" in out and "nothing was written" in out, out[:200])

# ---------------------------------------------------------------- the run registry on the state branch, --add-pillar-vendors, excluded vendors
import brief_match
def git_sh(repo, *a): return subprocess.run(["git", *a], cwd=repo, capture_output=True, text=True, env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"})
fake = Path(tempfile.mkdtemp(prefix="sc-live-")); git_sh(fake, "init", "-q")
run_reg = {"schema": "sentinel.registry/1", "sources": [{"vendor": "Quillport", "role": "competitor", "pillar": "assurance", "tier": "watch", "kind": "rss", "url": "https://t.invalid/rss", "active": True, "last_signal": "2026-11-12"}]}
(fake / "apps/sentinel/state").mkdir(parents=True); (fake / "apps/sentinel/state/vendor_registry.json").write_text(json.dumps(run_reg), encoding="utf-8")
git_sh(fake, "add", "-A"); git_sh(fake, "commit", "-q", "-m", "x"); git_sh(fake, "update-ref", "refs/remotes/origin/sentinel-state", "HEAD")
got, label = sync_competitors.branch_registry(repo=fake)
check("sync_competitors: reads the run registry from the sentinel-state branch with git show (same ref fetch_brief uses)", got and any(x["vendor"] == "Quillport" for x in got["sources"]) and label == "origin/sentinel-state:apps/sentinel/state/vendor_registry.json", str(label))
empty = Path(tempfile.mkdtemp(prefix="sc-empty-")); git_sh(empty, "init", "-q")
none_reg, _ = sync_competitors.branch_registry(repo=empty); fb_reg, fb_label, fb_how, fb_err = sync_competitors.find_registry(None, repo=empty)
check("sync_competitors: with no branch the vendor list is still config/market.json, and the first line says so", none_reg is None and fb_reg is not None and fb_label == "config/market.json" and "market file" in fb_how, f"{fb_label} {fb_how}")
check("sync_competitors: --registry still wins over the market file", sync_competitors.find_registry(str(ROOT / "config/market.json"), repo=fake)[2] == "given with --registry"
      and sync_competitors.run_registry({"sources": []})[1] == "the registry given")
shutil.rmtree(fake, ignore_errors=True); shutil.rmtree(empty, ignore_errors=True)

# excluded vendors: never proposed; the brief matcher leaves their cards out and says so in one line
cfg0 = copy.deepcopy(fx_cfg); cfg0.pop("excluded_vendors", None)      # the repository config without the owner's exclusion
cfgx = copy.deepcopy(fx_cfg)                                          # excludes Ombrix, as the repository config does
regx = copy.deepcopy(registry)
regx["vendors"] += [mv("Ombrix", "field_ops"), mv("Marrowgate", "assurance", aliases=["Marrowgate", "Marrow Gate"]), mv("Tickwell", "service_desk", competes_with=[]),
                    mv("Mesh", "bookings"), mv("Reviewonly", "community")]
_, ax, _ = sync_competitors.compare(regx, cfgx)
check("excluded vendor: never proposed in group A, while other new vendors still are", "Ombrix" not in ax and {"Marrowgate", "Tickwell", "Mesh", "Reviewonly"} <= set(ax), str(sorted(ax)))
_, ay, _ = sync_competitors.compare(regx, cfg0)
check("excluded vendor: without the exclusion the same vendor list does propose it (the list is what hides it)", "Ombrix" in ay)
lines = [sync_competitors.competitor_line(n, v, cfgx) for n, v in ax.items() if sync_competitors.is_pillar_vendor(v)]
byname = {e["name"]: e for e in lines}
check("--add-pillar-vendors lines: pillar vendors only (a vendor in no market pillar is skipped), aliases copied from the market file, product read from competes_with or guessed from the pillar's other vendors, an empty list where none applies, an ordinary word goes in exact_case_aliases",
      "Reviewonly" not in byname and byname["Marrowgate"] == {"name": "Marrowgate", "aliases": ["Marrowgate", "Marrow Gate"], "competes_with": ["Tallyroot Assure"]}
      and byname["Tickwell"]["competes_with"] == [] and byname["Mesh"] == {"name": "Mesh", "aliases": [], "exact_case_aliases": ["Mesh"], "competes_with": ["Tallyroot Access"]}, str(byname))
sandbox = Path(tempfile.mkdtemp(prefix="sc-add-")); (sandbox / "config").mkdir(); orig_text = (ROOT / "config/company.json").read_text(encoding="utf-8"); (sandbox / "config/company.json").write_text(orig_text, encoding="utf-8")
_m = re.search(r'"competitors"\s*:\s*\[\n', orig_text); last_comp = orig_text[:orig_text.index("\n  ]", _m.end())].splitlines()[-1]       # the line the comma goes on
real_root = sync_competitors.ROOT; sync_competitors.ROOT = sandbox
try:
    with contextlib.redirect_stdout(io.StringIO()) as o1: dry = sync_competitors.add_pillar_vendors(ax, cfgx, True)
    unchanged_after_dry = (sandbox / "config/company.json").read_text(encoding="utf-8") == orig_text
    with contextlib.redirect_stdout(io.StringIO()) as o2: added = sync_competitors.add_pillar_vendors(ax, cfgx, False)
    with contextlib.redirect_stdout(io.StringIO()) as o3: again = sync_competitors.add_pillar_vendors(sync_competitors.compare(regx, json.loads((sandbox / "config/company.json").read_text(encoding="utf-8")))[1], json.loads((sandbox / "config/company.json").read_text(encoding="utf-8")), False)
finally: sync_competitors.ROOT = real_root
new_text = (sandbox / "config/company.json").read_text(encoding="utf-8"); new_cfg = json.loads(new_text); old_cfg = json.loads(orig_text)
n_old = len(old_cfg["competitors"])
check("--add-pillar-vendors: --dry-run writes nothing; the real run appends exactly the printed entries", unchanged_after_dry and [e["name"] for e in added] == [e["name"] for e in dry] and new_cfg["competitors"][n_old:] == added
      and "would add" in o1.getvalue() and "added 3" in o2.getvalue() and all(json.dumps(e) in o2.getvalue() for e in added), o2.getvalue()[:300])
check("--add-pillar-vendors: existing entries unchanged and in order, every other key and the file's formatting kept (the diff is only inserted lines plus one comma)",
      new_cfg["competitors"][:n_old] == old_cfg["competitors"] and {k: v for k, v in new_cfg.items() if k != "competitors"} == {k: v for k, v in old_cfg.items() if k != "competitors"}
      and [l for l in new_text.splitlines() if l not in orig_text.splitlines()] == [last_comp + ","] + ["    " + json.dumps(e) + ("," if i < len(added) - 1 else "") for i, e in enumerate(added)],
      new_text[:600])
check("--add-pillar-vendors: Ombrix (excluded) is never added, and running it again adds nothing", "Ombrix" not in [c["name"] for c in new_cfg["competitors"]] and again == [] and "nothing to add" in o3.getvalue())
tmp = Path(tempfile.mkdtemp()); (tmp / "r.json").write_text(json.dumps(regx), encoding="utf-8"); before = (ROOT / "config/company.json").read_bytes()
rc_c, out_c = sh(ROOT / "scripts/sync_competitors.py", "--registry", tmp / "r.json", "--check"); rc_d, out_d = sh(ROOT / "scripts/sync_competitors.py", "--registry", tmp / "r.json", "--add-pillar-vendors", "--dry-run")
check("--check stays read-only and exits 1; --add-pillar-vendors --dry-run prints what it would add and changes nothing", rc_c == 1 and "nothing was written" in out_c and rc_d == 0 and "would add" in out_d and "Reviewonly" in out_d.split("not added")[-1]
      and (ROOT / "config/company.json").read_bytes() == before, out_d[-300:])
shutil.rmtree(tmp, ignore_errors=True); shutil.rmtree(sandbox, ignore_errors=True)
check("the add mode is not in the agent: market-sentinel stays report-only and names the orchestrator's monthly step",
      "--add-pillar-vendors" in (ROOT / ".claude/agents/market-sentinel.md").read_text(encoding="utf-8") and "orchestrator" in (ROOT / ".claude/agents/market-sentinel.md").read_text(encoding="utf-8") and "scripts/sync_competitors.py --check" in (ROOT / ".claude/agents/market-sentinel.md").read_text(encoding="utf-8"))

wk = {"week": "2026-11-16", "cards": [{"vendor": "Ombrix", "title": "t", "tests": ["replace"], "modules": ["Dispatch"]}, {"vendor": "Keypost ID", "title": "o", "tests": ["reduce"], "modules": ["Access"]}],
      "risks": [{"vendor": "Ombrix", "line": "x", "modules": ["Dispatch"]}], "wins": []}
nw = normalise_brief(wk)
check("brief_match: a card whose vendor is excluded is dropped from the matchable items; others stay", [i["vendor"] for i in brief_match.items(nw, cfgx)] == ["Keypost ID"] and len(brief_match.items(nw, cfg0)) == 3)
check("brief_match: says so in one line", brief_match.excluded_line(brief_match.excluded_items(nw, cfgx)) == "2 cards about an excluded vendor (Ombrix) were left out"
      and brief_match.excluded_line(brief_match.excluded_items({"cards": wk["cards"]}, cfgx)) == "1 card about an excluded vendor (Ombrix) was left out")
by = brief_match.by_vendor(cfgx, nw, {}); check("brief_match --by-vendor: an excluded vendor does not appear as 'not on your competitor list'", [v["vendor"] for v in by] == ["Keypost ID"])
check("config/company.json: Ombrix is excluded, with a note, and is not a competitor", "Ombrix" in brief_match.excluded_label(cfg) and cfg.get("_excluded_vendors_note") and "Ombrix" not in [c["name"] for c in cfg["competitors"]])

# ---------------------------------------------------------------- an offline replay of the demo market produces a week.json the agent pack accepts
state = Path(tempfile.mkdtemp(prefix="sentinel-replay-")); snap = tree()
(state / "store").mkdir(); shutil.copy(cdir / "week-of-2026-11-09.week.json", state / "store")       # an earlier stored week, so the built site holds both weeks
rc, out = sh(APP / "run.py", "--check-only", "--offline", "--state", state)
after = tree()
produced = state / "store" / "week-of-2026-11-16.week.json"
check("replay: finishes with no Python traceback, says nothing was deployed, and the publish check passed", "Traceback" not in out and "nothing was deployed" in out and rc == 0 and "publish check: PASSED" in out, out[-400:])
locks = re.findall(r"^\s+FAIL\s+\[(\w+)\]\s+(.*?):", out, re.M)
check("replay: no lock failed (no `FAIL [group] label: detail` line, and no known exception is allowed)", not locks and "0 blocking failure(s)" in out, str(locks))
check("replay: produces week.json for the stored week and the agent pack's fetch_brief validation accepts it", produced.is_file() and fetch_brief.problems(json.loads(produced.read_text(encoding="utf-8")), schema) == [], out[-300:])
wj = json.loads(produced.read_text(encoding="utf-8")) if produced.is_file() else {"cards": []}
check("replay: no model ran (every card carries template text, the model step says it was skipped) and the replay reports what it blocked",
      wj["cards"] and all(c.get("text_source") == "template" for c in wj["cards"]) and str((wj.get("model") or {}).get("status", "")).startswith("model step skipped")
      and "network attempts blocked during the replay" in out)
nb = normalise_brief(wj) if wj["cards"] else None
check("replay: the agent pack reads it (normalise_brief, brief_match.items)", nb and len(brief_match.items(nb)) >= len(wj["cards"]))
check("replay: the build and the check left no file behind in the repository (state stayed in the temporary folder)", snap == after, str(sorted(set(after) ^ set(snap))[:5]))
ref = json.loads((cdir / "week-of-2026-11-16.week.json").read_text(encoding="utf-8"))
r = compare_briefs.compare(ref, wj) if wj["cards"] else {"verdict": "none", "structure": []}
check("replay vs the stored fixture for the same week: EQUIVALENT (same week, same card vendors, same risk and win vendors, same tests on every card)", r["verdict"] == "EQUIVALENT", str(r["structure"]))
check("replay: the fixture and the replay are both template text, so no written line differs and none is model against template", r.get("text_differ", 0) == 0 and r.get("text_model_vs_template", 0) == 0, str(r))
check("replay: the demo market's prose is about the demo market (field-team work management), with the demo vendors and no other company named",
      {c["vendor"] for c in wj["cards"]} <= {v["name"] for v in market["vendors"]} | {market["company"]} and wj.get("company") == market["company"])

# ---------------------------------------------------------------- compare_briefs
tmp = Path(tempfile.mkdtemp()); A = tmp / "a.week.json"; shutil.copy(cdir / "week-of-2026-11-16.week.json", A)
def run_cmp(mut):
    w = json.loads(A.read_text(encoding="utf-8")); mut(w); B = tmp / "b.week.json"; B.write_text(json.dumps(w), encoding="utf-8"); return sh(ROOT / "scripts/compare_briefs.py", A, B)
rc, out = run_cmp(lambda w: None)
check("compare_briefs: a file against itself is EQUIVALENT with no line differing", rc == 0 and "verdict: EQUIVALENT" in out and re.search(r"text: 0 of \d+ written lines differ", out), out[-300:])
def reword(w): w["cards"][0]["why_it_matters"] = "changed"; w["headline"] = "changed"; w["risks"][0]["line"] = "changed"
rc, out = run_cmp(reword)
check("compare_briefs: reworded lines are counted but do not change the verdict", rc == 0 and "verdict: EQUIVALENT" in out and "3 of " in out, out[-300:])
rc, out = run_cmp(lambda w: w["cards"][1].update(tests=["grow"]))
check("compare_briefs: a different test on a card is a DIFFERENCE and exits 1", rc == 1 and "tests differ on the" in out and "verdict: DIFFERENT" in out, out[-300:])
rc, out = run_cmp(lambda w: w["cards"].pop())
check("compare_briefs: a missing card is a DIFFERENCE that names the vendor", rc == 1 and "card vendors differ" in out and "only in A" in out, out[-300:])
rc, out = run_cmp(lambda w: w.update(week="2026-11-09"))
check("compare_briefs: a different week is a DIFFERENCE", rc == 1 and "week differs" in out)
rc, out = run_cmp(lambda w: w["wins"].reverse() if len({x["vendor"] for x in w["wins"]}) > 1 else w["wins"].pop())
check("compare_briefs: different risk or win vendors are a DIFFERENCE", rc == 1 and "wins vendors differ" in out, out[-300:])
rc, out = run_cmp(lambda w: w["cards"].reverse())
check("compare_briefs: the same cards in another order is a note, not a difference", rc == 0 and "note: the cards are the same vendors in a different order" in out, out[-300:])
(tmp / "bad.json").write_text("{not json", encoding="utf-8")
rc, out = sh(ROOT / "scripts/compare_briefs.py", A, tmp / "bad.json")
rc2, _ = sh(ROOT / "scripts/compare_briefs.py", A)
check("compare_briefs: an unreadable file exits 2 with a message, and so does the wrong number of arguments", rc == 2 and "cannot read" in out and rc2 == 2)
shutil.rmtree(tmp, ignore_errors=True)

# ---------------------------------------------------------------- the agent
ag = (ROOT / ".claude/agents/market-sentinel.md").read_text(encoding="utf-8"); head = ag.split("---")[1]
check("market-sentinel agent: Haiku, Read Grep Glob Bash only, runs the two checks and reports five lines",
      re.search(r"^model: haiku$", head, re.M) and re.search(r"^tools: Read, Grep, Glob, Bash$", head, re.M) and "name: market-sentinel" in head
      and "scripts/fetch_brief.py --check" in ag and "scripts/sync_competitors.py --check" in ag and "Five lines" in ag and "state/KILL_SWITCH" in ag
      and "never edit" in ag.lower().replace("you never edit", "never edit"))

# ---------------------------------------------------------------- the mirror of the built brief (site/brief), the scheduled workflow, the state branch
import hashlib, importlib.util
try: import yaml
except ImportError: yaml = None
sys.path.insert(0, str(ROOT / "scripts")); import mirror_brief
MIRROR = ROOT / "site/brief"
manifest = json.loads((MIRROR / "MIRROR.json").read_text(encoding="utf-8"))
def sha256(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def mtext(p): return mirror_brief.visible_text(Path(p).read_bytes())
BAD = re.compile(r"-manager\.html$|(^|/)meetings\.html$|(^|/)_worker\.js$|(^|/)store/manager/")

on_disk = sorted(p.relative_to(MIRROR).as_posix() for p in MIRROR.rglob("*") if p.is_file() and p.name != "MIRROR.json")
listed = sorted(f["path"] for f in manifest["files"])
check("site/brief holds the dashboard, the months index, each month hub, each week page (9 and 16 November 2026) and the stylesheet",
      {"index.html", "months.html", "assets/site.css", "2026/11/index.html", "2026/11/week-of-09-november.html", "2026/11/week-of-16-november.html"} <= set(on_disk), str(on_disk))
check("no manager page, meetings page, worker script or store/manager file is in site/brief (disk, manifest, and anything named like one)",
      not [f for f in on_disk + listed if BAD.search(f)] and not (MIRROR / "store").exists() and not list(MIRROR.rglob("*manager*")), str(on_disk))
check("MIRROR.json lists every mirrored file, and each recorded hash matches the file on disk",
      on_disk == listed and all(sha256(MIRROR / f["path"]) == f["mirrored_sha256"] for f in manifest["files"])
      and all(f["mode"] in ("copied_unchanged", "links_rewritten") for f in manifest["files"])
      and all((f["mode"] == "copied_unchanged") == (f["source_sha256"] == f["mirrored_sha256"]) for f in manifest["files"]))
check("MIRROR.json names the source folder (this repository's own engine output, never a URL or a credential), when it was mirrored and the newest published week",
      manifest["source"]["repository"] == "apps/sentinel/state" and not re.search(r"https?:|github|@", json.dumps(manifest["source"]))
      and re.match(r"\d{4}-\d{2}-\d{2}T", manifest["mirrored_at"]) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", manifest["newest_published_week"])
      and manifest["newest_published_week"] in manifest["published_weeks"] and manifest["published_weeks"] == ["2026-11-09", "2026-11-16"])
diffs = [f["path"] for f in manifest["files"] if mtext(MIRROR / f["path"]) != mtext(state / f["source"]) or sha256(state / f["source"]) != f["source_sha256"]]
check("every mirrored page equals the page the engine builds today from the contract weeks (offline replay in a temporary folder), text and hash", not diffs, str(diffs))
ad = json.loads((ROOT / "config/adapters.json").read_text(encoding="utf-8"))
check("config/adapters.json: brief_page source is mirror, with a comment saying what mirror and own mean; the brief's only local source is the engine's store, with no extra checkout folder",
      ad["brief_page"]["source"] == "mirror" and "mirror" in ad["brief_page"]["comment"] and "own" in ad["brief_page"]["comment"]
      and ad["sources"]["brief"]["local_dirs"] == ["apps/sentinel/state/store"] and "checkout_dirs" not in ad["sources"]["brief"])
# a synthetic source: root-absolute links, a manager page, meetings, a worker, store/manager, and a state week ahead of dist
def fake_source(root, state_week="2026-11-16"):
    d = root / "dist"
    pages = {
        "index.html": '<html><body><a href="/months.html">Months</a> <a href="/2026/11/week-of-09-november.html">Week</a> <a href="https://x.example/p">ext</a> <a href="meetings.html">Meetings</a></body></html>',
        "months.html": '<html><head><link rel="stylesheet" href="/assets/site.css?v=1"></head><body><a href="/2026/11/index.html">Nov</a><p>Months &amp; weeks</p></body></html>',
        "2026/11/index.html": '<html><body><a href="/index.html">Home</a><a href="/2026/11/week-of-09-november.html">W</a><img src="/assets/x.png"></body></html>',
        "2026/11/week-of-09-november.html": '<html><body><h1>Week of 09 November 2026</h1><a href="/">top</a> <a href="//cdn.example/x">cdn</a> <a href="../../2026/11/week-of-09-november-manager.html">mgr</a></body></html>',
        "2026/11/week-of-09-november-manager.html": "<html><body>MANAGER ONLY</body></html>",
        "meetings.html": "<html><body>MEETINGS</body></html>", "404.html": "<html></html>", "robots.txt": "User-agent: *\nDisallow: /\n",
        "_worker.js": "export default {}", "assets/site.css": "body{background:url(/assets/bg.png)}",
    }
    for rel, txt in pages.items(): (d / rel).parent.mkdir(parents=True, exist_ok=True); (d / rel).write_text(txt, encoding="utf-8")
    (root / "store/manager").mkdir(parents=True); (root / "store/manager/2026-11-09.html").write_text("MANAGER", encoding="utf-8")
    (root / "store/week-of-2026-11-09.week.json").write_text('{"week": "2026-11-09"}', encoding="utf-8")
    (root / "pipeline/sentinel").mkdir(parents=True); (root / "pipeline/sentinel/week.json").write_text(json.dumps({"week": state_week}), encoding="utf-8")
    return root
def mir(*args, src, to):
    return sh(ROOT / "scripts/mirror_brief.py", "--from", src, "--to", to, *args)

tmp = Path(tempfile.mkdtemp(prefix="mirror_"))
src = fake_source(tmp / "orig"); to = tmp / "out"
rc0, out0 = mir("--check", src=src, to=to)
check("mirror_brief --check on an empty mirror says it is not current and writes nothing", rc0 == 1 and "NOT CURRENT" in out0 and not to.exists(), out0[:200])
rc, out = mir(src=src, to=to)
mf = json.loads((to / "MIRROR.json").read_text(encoding="utf-8")); modes = {f["path"]: f["mode"] for f in mf["files"]}
got = sorted(p.relative_to(to).as_posix() for p in to.rglob("*") if p.is_file() and p.name != "MIRROR.json")
check("the mirror takes only the CSM-facing pages: dashboard, months, hub, week page, stylesheet; never manager, meetings, worker, store/manager, 404 or robots",
      rc == 0 and got == ["2026/11/index.html", "2026/11/week-of-09-november.html", "assets/site.css", "index.html", "months.html"], str(got))
wp = (to / "2026/11/week-of-09-november.html").read_text(encoding="utf-8")
check("root-absolute links are rewritten to work from a sub-folder (prefix only); protocol-relative and relative links stay",
      'href="./months.html"' in (to / "index.html").read_text(encoding="utf-8") and 'href="./2026/11/week-of-09-november.html"' in (to / "index.html").read_text(encoding="utf-8")
      and 'href="meetings.html"' in (to / "index.html").read_text(encoding="utf-8") and 'href="https://x.example/p"' in (to / "index.html").read_text(encoding="utf-8")
      and 'href="../../index.html"' in (to / "2026/11/index.html").read_text(encoding="utf-8") and 'src="../../assets/x.png"' in (to / "2026/11/index.html").read_text(encoding="utf-8")
      and 'href="./assets/site.css?v=1"' in (to / "months.html").read_text(encoding="utf-8") and 'href="//cdn.example/x"' in wp and 'href="../../"' in wp
      and 'href="../../2026/11/week-of-09-november-manager.html"' in wp and "url(../assets/bg.png)" in (to / "assets/site.css").read_text(encoding="utf-8")
      and modes["index.html"] == "links_rewritten" and modes["assets/site.css"] == "links_rewritten")
check("with rewritten links the visible text of every page is still identical to its source (tags stripped)",
      all(mirror_brief.visible_text((to / r).read_bytes()) == mirror_brief.visible_text((src / "dist" / r).read_bytes()) for r in got if r.endswith(".html"))
      and "Months &amp; weeks" not in mirror_brief.visible_text((to / "months.html").read_bytes()) and "Months & weeks" in mirror_brief.visible_text((to / "months.html").read_bytes()))
check("the manifest records each source hash and whether the file was copied unchanged or had links rewritten",
      all(f["source_sha256"] == sha256(src / f["source"]) and f["mirrored_sha256"] == sha256(to / f["path"]) for f in mf["files"])
      and modes["2026/11/week-of-09-november.html"] == "links_rewritten" and modes["2026/11/index.html"] == "links_rewritten")
rc, out = mir("--check", src=src, to=to)
check("mirror_brief --check: current mirror exits 0, and says plainly that the newer week in the source's state has NOT been published",
      rc == 0 and "CURRENT" in out and "NOT PUBLISHED" in out and "2026-11-16" in out and "2026-11-09" in out and "wrote nothing" in out, out[-400:])
before = {p: sha256(p) for p in to.rglob("*") if p.is_file()}
mir("--check", src=src, to=to)
check("--check writes nothing", before == {p: sha256(p) for p in to.rglob("*") if p.is_file()})
(src / "dist/months.html").write_text((src / "dist/months.html").read_text(encoding="utf-8") + "<p>new line</p>", encoding="utf-8")
rc, out = mir("--check", src=src, to=to)
check("--check says NOT CURRENT when the source's page changed since the mirror", rc == 1 and "NOT CURRENT" in out and "months.html" in out, out[:300])
(to / "index.html").write_text("altered", encoding="utf-8")
rc, out = mir("--check", src=src, to=to)
check("--check also catches a mirrored file that was edited by hand", rc == 1 and "index.html" in out)
rc, out = mir(src=src, to=to)
check("re-mirroring repairs it, and removes nothing but files it had mirrored", rc == 0 and mir("--check", src=src, to=to)[0] == 0 and (to / "MIRROR.json").is_file())
caught = fake_source(tmp / "caught", state_week="2026-11-09")
mir(src=caught, to=tmp / "out2"); rc, out = mir("--check", src=caught, to=tmp / "out2")
check("when the source's state week is published there is no NOT PUBLISHED line", rc == 0 and "NOT PUBLISHED" not in out and "is published" in out, out[-300:])
rc, out = sh(ROOT / "scripts/mirror_brief.py", "--from", tmp / "nowhere", "--to", tmp / "out3")
check("no source: exit 2, says so, writes nothing", rc == 2 and "NO SOURCE" in out and not (tmp / "out3").exists())
tamper = fake_source(tmp / "tamper"); (tamper / "dist/2026/11/week-of-09-november.html").write_text('<a href="/x.html">a</a>', encoding="utf-8")
rc, out = mir(src=tamper, to=tmp / "out4")
check("a page whose root-absolute link is the only thing rewritten still keeps its text (the refusal path is not taken)", rc == 0 and 'href="../../x.html"' in (tmp / "out4/2026/11/week-of-09-november.html").read_text(encoding="utf-8"))
nt = fake_source(tmp / "notrace"); (nt / "dist/2026/11/week-of-09-november.html").write_text('<h1>Week</h1><p>News from Zqxwidget.example</p>', encoding="utf-8")
rc, out = sh(ROOT / "scripts/mirror_brief.py", "--from", nt, "--to", tmp / "out5", env={**ENV, "CSM_NO_TRACE_TERMS": "zqxwidget"})
check("a brief page carrying one of the owner's no-trace terms is refused: nothing mirrored, the report gives its place, never the term",
      rc == 2 and "REFUSED" in out and "no-trace term 1" in out and "zqxwidget" not in out.lower() and not (tmp / "out5").exists(), out[-300:])

# the unpublished-week case, on the replay's own state folder (a temporary one, never the repository's)
rc, out = sh(ROOT / "scripts/mirror_brief.py", "--check", "--from", state)
check("--check on the replay's build: the committed mirror is current, and says the newest week is published",
      rc == 0 and "CURRENT" in out and "NOT CURRENT" not in out and "newest published week: 2026-11-16" in out and "newest week in the source's state: 2026-11-16" in out and "NOT PUBLISHED" not in out, out[-500:])
shutil.copy(cdir / "week-of-2026-11-16.week.json", state / "store/week-of-2026-11-23.week.json")
rc, out = sh(ROOT / "scripts/mirror_brief.py", "--check", "--from", state)
check("--check reports the unpublished newer week when the state is ahead of dist (a copy stored as week 2026-11-23)", "NOT PUBLISHED" in out and "2026-11-23" in out and "newest published week is" in out, out[-500:])
(state / "store/week-of-2026-11-23.week.json").unlink()
rc, out = sh(ROOT / "scripts/mirror_brief.py", "--check", "--from", state)
check("and says nothing is unpublished once the extra week is gone", "NOT PUBLISHED" not in out)
shutil.rmtree(state, ignore_errors=True)
shutil.rmtree(tmp, ignore_errors=True)

# ---------------------------------------------------------------- the workflows
def load_wf(name):
    raw = (ROOT / ".github/workflows" / name).read_text(encoding="utf-8"); body = re.sub(r"(?m)^\s*#.*$", "", raw)
    return raw, body, (yaml.safe_load(raw) if yaml else None)
wk_raw, wk_body, wk_y = load_wf("sentinel-weekly.yml"); pg_raw, pg_body, pg_y = load_wf("pages.yml")
if yaml:
    check("both new workflow files parse as YAML", isinstance(wk_y, dict) and isinstance(pg_y, dict) and "jobs" in wk_y and "jobs" in pg_y)
    crons = [c["cron"] for c in wk_y[True]["schedule"]]; trig = set(wk_y[True]); ptrig = set(pg_y[True])
else:
    check("both new workflow files have jobs and an on: block (no yaml module: read as text)", "jobs:" in wk_body and "jobs:" in pg_body and re.search(r"(?m)^on:", wk_body) and re.search(r"(?m)^on:", pg_body))
    crons = re.findall(r'cron:\s*"([^"]+)"', wk_body); trig = set(re.findall(r"(?m)^  (schedule|workflow_dispatch|push|pull_request):", wk_body)); ptrig = set(re.findall(r"(?m)^  (schedule|workflow_dispatch|push|pull_request|workflow_run):", pg_body))
check("sentinel-weekly: one cron line (Monday 06:00 UTC, weekly, no monthly line) and a manual trigger with a mode and force_refresh",
      crons == ["0 6 * * 1"] and "workflow_dispatch" in trig and "force_refresh:" in wk_body and "mode:" in wk_body)
check("sentinel-weekly: a check-only sweep (live or offline), never a deploy, no deploy token, MODEL_API_KEY and NO_TRACE_TERMS (the owner's no-trace terms) the only secrets",
      "run.py --check-only $flag" in wk_body and "--live" in wk_body and "--offline" in wk_body and "--force-refresh" in wk_body
      and not re.search(r"deploy\.py|wrangler|pages-action|CLOUDFLARE|SENTINEL_MANAGER_PASSWORD|deploy-pages", wk_body)
      and set(re.findall(r"secrets\.([A-Z_]+)", wk_body)) == {"MODEL_API_KEY", "NO_TRACE_TERMS"})
check("sentinel-weekly: the agent pack's fetch_brief --check is written to the job summary; no mirror, compare or sync step, no registry changelog, no checkout of another repository",
      "scripts/fetch_brief.py --check" in wk_body and "GITHUB_STEP_SUMMARY" in wk_body and not re.search(r"compare_briefs|mirror_brief|sync_competitors|registry_changelog", wk_body)
      and wk_body.count("actions/checkout") == 1 and not re.search(r"repository:\s*\S", wk_body))
check("sentinel-weekly: artifacts (week.json, built brief pages without manager pages), state saved to the sentinel-state branch, contents: write, the publish step continues on error",
      "upload-artifact" in wk_body and "week-of-*.week.json" in wk_body and "!apps/sentinel/state/dist/**/*-manager.html" in wk_body
      and "state_branch.sh save" in wk_body and "state_branch.sh restore" in wk_body and re.search(r"contents:\s*write", wk_body) and "git push" not in wk_body
      and re.search(r"continue-on-error: true", wk_body))
if yaml:
    steps = wk_y["jobs"]["weekly"]["steps"]; names = [s.get("name", s.get("uses", "")) for s in steps]
    pub = next(i for i, s in enumerate(steps) if s.get("id") == "publish"); last = steps[-1]
    check("sentinel-weekly: a failed publish check does not stop the reports, artifacts or state save; the job fails only in its last step",
          steps[pub].get("continue-on-error") is True and all(s.get("if", "").startswith("always()") for s in steps[pub + 1:-1]) and "failure" in last.get("if", "") and "exit 1" in last["run"]
          and "steps.publish.outcome" in last["if"])
check("pages.yml: workflow_dispatch only (no push, no schedule, nothing else), uploads site/ and deploys with the Pages actions, pages and id-token write",
      ptrig == {"workflow_dispatch"} and "actions/upload-pages-artifact" in pg_body and "actions/deploy-pages" in pg_body and re.search(r"path:\s*site\s*$", pg_body, re.M)
      and re.search(r"pages:\s*write", pg_body) and re.search(r"id-token:\s*write", pg_body) and not re.search(r"\bpush\b|schedule|cron|CLOUDFLARE|npm|pip |build_|run:", pg_body))
pg_head = re.sub(r"\s*\n#\s*", " ", pg_raw.split("\nname:")[0])
check("pages.yml: the comment block warns that Pages is public on plans below Enterprise Cloud and that Pages must be enabled with source GitHub Actions",
      "GitHub Enterprise Cloud" in pg_head and "PUBLIC to anyone with the link, even when the repository is private" in pg_head and 'source "GitHub Actions"' in pg_head and "plan" in pg_head)
check("site/.nojekyll exists, so Pages serves the folder as it is", (ROOT / "site/.nojekyll").is_file())

# ---------------------------------------------------------------- run.py: live and force-refresh
spec = importlib.util.spec_from_file_location("sentinel_run", APP / "run.py"); srun = importlib.util.module_from_spec(spec); spec.loader.exec_module(srun)
saved = dict(os.environ)
try:
    os.environ.update(ANTHROPIC_API_KEY="k-test", ANTHROPIC_AUTH_TOKEN="t-test", CLOUDFLARE_API_TOKEN="c", GITHUB_TOKEN="g", GH_TOKEN="g", SENTINEL_MANAGER_PASSWORD="p",
                      OTHER_API_KEY="o", SOME_SECRET="s", HTTPS_PROXY="http://p")
    live, off, plain = srun.clean_env(False, True), srun.clean_env(True), srun.clean_env(False)
    os.environ["ANTHROPIC_API_KEY"] = ""
    nokey = srun.clean_env(False, True)
finally:
    os.environ.clear(); os.environ.update(saved)
SECRETISH = ("_TOKEN", "_SECRET", "_PASSWORD", "_API_KEY")
check("run.py --live passes the model key (ANTHROPIC_API_KEY, ANTHROPIC_AUTH_TOKEN) and nothing else that is secret: every other *_TOKEN, *_SECRET, *_PASSWORD and *_API_KEY is dropped; offline and plain runs pass no key; an empty key is no key",
      live.get("ANTHROPIC_API_KEY") == "k-test" and live.get("ANTHROPIC_AUTH_TOKEN") == "t-test"
      and not [k for k in live if k.endswith(SECRETISH) and k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")]
      and not {"CLOUDFLARE_API_TOKEN", "GITHUB_TOKEN", "GH_TOKEN", "SENTINEL_MANAGER_PASSWORD", "OTHER_API_KEY", "SOME_SECRET"} & set(live)
      and not [k for k in off if k.endswith(SECRETISH)] and not [k for k in plain if k.endswith(SECRETISH)]
      and "HTTPS_PROXY" not in off and "HTTPS_PROXY" in live and not nokey.get("ANTHROPIC_API_KEY"))
rc, out = sh(APP / "run.py", "--check-only", "--live", "--offline")
rc2, out2 = sh(APP / "run.py", "--check-only", "--force-refresh")
check("run.py: --live with --offline, and --force-refresh without --live, are refused (exit 2) before anything runs", rc == 2 and rc2 == 2 and "--live" in out2, out + out2)
run_src = (APP / "run.py").read_text(encoding="utf-8")
check("run.py: no deploy call exists", "deploy.py" not in re.sub(r'"""[\s\S]*?"""', "", run_src).replace("no deploy step", ""))

# ---------------------------------------------------------------- the state branch: a state folder round-trips through a bare repository
SB = APP / "state_branch.sh"
gt = Path(tempfile.mkdtemp(prefix="statebranch_"))
def g(*a, cwd=None, env=None): return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, env={**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_TERMINAL_PROMPT": "0"} if env is None else env)
def sb(*a, cwd, extra=None):
    e = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_TERMINAL_PROMPT": "0", "REPO": str(cwd), **(extra or {})}
    assert str(gt) in g("remote", "get-url", "origin", cwd=cwd).stdout, "the test must only ever push to its own temporary repository"
    p = subprocess.run(["bash", str(SB), *a], cwd=cwd, capture_output=True, text=True, env=e); return p.returncode, p.stdout + p.stderr
g("init", "-q", "--bare", str(gt / "remote.git"))
g("init", "-q", "-b", "main", str(gt / "work")); w = gt / "work"
g("config", "user.email", "t@example.com", cwd=w); g("config", "user.name", "t", cwd=w); g("remote", "add", "origin", str(gt / "remote.git"), cwd=w)
(w / "README").write_text("code\n", encoding="utf-8"); g("add", ".", cwd=w); g("commit", "-q", "-m", "code", cwd=w); g("push", "-q", "origin", "main", cwd=w)
st = gt / "state"; (st / "store").mkdir(parents=True); (st / "dist").mkdir(); (st / "feeds").mkdir()
(st / "findings_store.json").write_text('{"a": 1}', encoding="utf-8"); (st / "store/week-of-2026-11-16.week.json").write_text('{"week": "2026-11-16"}', encoding="utf-8"); (st / "dist/index.html").write_text("built", encoding="utf-8"); (st / "feeds/x").write_text("f", encoding="utf-8")
rc, out = sb("restore", str(gt / "r0"), cwd=w)
check("state_branch: restore with no saved branch changes nothing and says the run starts from the seed", rc == 0 and "no 'sentinel-state' branch" in out and not (gt / "r0").exists(), out)
rc, out = sb("save", str(st), cwd=w)
tree_ = g("ls-tree", "-r", "--name-only", "sentinel-state", cwd=gt / "remote.git").stdout.split()
check("state_branch: save creates the orphan branch holding only apps/sentinel/state (no dist, no code), with one commit",
      rc == 0 and sorted(tree_) == sorted(["apps/sentinel/state/STATE_FORMAT", "apps/sentinel/state/findings_store.json", "apps/sentinel/state/store/week-of-2026-11-16.week.json", "apps/sentinel/state/feeds/x"])
      and g("rev-list", "--count", "sentinel-state", cwd=gt / "remote.git").stdout.strip() == "1" and g("rev-list", "--max-parents=0", "sentinel-state", cwd=gt / "remote.git").stdout.split()
      and g("merge-base", "main", "sentinel-state", cwd=gt / "remote.git").returncode != 0, out + str(tree_))
check("state_branch: the code branch, its working tree and its index are untouched by a save",
      g("status", "--porcelain", cwd=w).stdout.strip() == "" and g("rev-parse", "main", cwd=w).stdout == g("rev-parse", "main", cwd=gt / "remote.git").stdout
      and g("branch", "--list", "sentinel-state", cwd=w).stdout.strip() == "" and g("worktree", "list", cwd=w).stdout.count("\n") == 1 and not (w / "apps").exists())
rc, out = sb("save", str(st), cwd=w)
check("state_branch: saving an unchanged state makes no commit", rc == 0 and "nothing changed" in out and g("rev-list", "--count", "sentinel-state", cwd=gt / "remote.git").stdout.strip() == "1", out)
(st / "findings_store.json").write_text('{"a": 2}', encoding="utf-8"); (st / "new.txt").write_text("n", encoding="utf-8"); (st / "feeds/x").unlink()
rc, out = sb("save", str(st), cwd=w)
check("state_branch: a changed state is a second commit on the same branch (an added file is added, a removed file is removed)",
      rc == 0 and g("rev-list", "--count", "sentinel-state", cwd=gt / "remote.git").stdout.strip() == "2" and "apps/sentinel/state/new.txt" in g("ls-tree", "-r", "--name-only", "sentinel-state", cwd=gt / "remote.git").stdout
      and "feeds/x" not in g("ls-tree", "-r", "--name-only", "sentinel-state", cwd=gt / "remote.git").stdout, out)
g("clone", "-q", str(gt / "remote.git"), str(gt / "fresh"), cwd=gt); fresh = gt / "fresh"      # a fresh runner: a new checkout of the code branch
rc, out = sb("restore", str(gt / "restored"), cwd=fresh)
back = {p.relative_to(gt / "restored").as_posix(): p.read_text(encoding="utf-8") for p in (gt / "restored").rglob("*") if p.is_file()}
check("state_branch: restore on a fresh checkout returns the saved state exactly (what was saved, nothing from dist)",
      rc == 0 and back == {"findings_store.json": '{"a": 2}', "store/week-of-2026-11-16.week.json": '{"week": "2026-11-16"}', "new.txt": "n", "STATE_FORMAT": "sentinel-state/1\n"}, out + str(back))
# a branch of the same name that this script did not save (a stray push) is ignored on restore and replaced by the next save
g("init", "-q", "--bare", str(gt / "stray.git")); g("init", "-q", "-b", "main", str(gt / "w2")); w2 = gt / "w2"
g("config", "user.email", "t@example.com", cwd=w2); g("config", "user.name", "t", cwd=w2); g("remote", "add", "origin", str(gt / "stray.git"), cwd=w2)
(w2 / "README").write_text("code\n", encoding="utf-8"); g("add", ".", cwd=w2); g("commit", "-q", "-m", "code", cwd=w2); g("push", "-q", "origin", "main", cwd=w2)
g("checkout", "-q", "--orphan", "junk", cwd=w2); (w2 / "apps/sentinel/state").mkdir(parents=True); (w2 / "apps/sentinel/state/junk.txt").write_text("junk", encoding="utf-8")
g("add", ".", cwd=w2); g("commit", "-q", "-m", "stray", cwd=w2); g("push", "-q", "origin", "junk:sentinel-state", cwd=w2); g("checkout", "-q", "main", cwd=w2)
rc, out = sb("restore", str(gt / "r_stray"), cwd=w2)
rc2, out2 = sb("save", str(st), cwd=w2)
tip = g("ls-tree", "-r", "--name-only", "sentinel-state", cwd=gt / "stray.git").stdout
check("state_branch: a stray branch of the same name is ignored on restore, and the next save replaces its contents",
      rc == 0 and "not saved by this script" in out and not any((gt / "r_stray").rglob("junk.txt")) and rc2 == 0 and "junk.txt" not in tip and "STATE_FORMAT" in tip, out + out2 + tip)
rc, out = sb("save", str(st), cwd=w, extra={"BRANCH": "main"})
rc2, out2 = sb("save", str(st), cwd=w, extra={"BRANCH": "master"})
check("state_branch: it refuses to write state to main, master or the checked-out branch", rc == 2 and rc2 == 2 and "code branch" in out and g("rev-list", "--count", "main", cwd=gt / "remote.git").stdout.strip() == "1")
rc, out = sb("save", str(gt / "missing"), cwd=w)
check("state_branch: saving a state folder that does not exist fails with a message", rc == 1 and "no state folder" in out, out)
shutil.rmtree(gt, ignore_errors=True)

ag = (ROOT / ".claude/agents/market-sentinel.md").read_text(encoding="utf-8"); head = ag.split("---")[1]
check("market-sentinel: Haiku; weekly job is fetch_brief --check, mirror_brief --check, and compare_briefs when both files exist; monthly adds sync_competitors --check and time-limited exclusions; it reads the local engine, not another repository",
      re.search(r"^model: haiku$", head, re.M) and "python3 scripts/fetch_brief.py --check" in ag and "python3 scripts/mirror_brief.py --check" in ag and "compare_briefs.py" in ag
      and "Only if both week files exist" in ag and "Monthly job" in ag and "python3 scripts/sync_competitors.py --check" in ag.split("Monthly job")[1] and "config/market.json" in ag
      and "NOT PUBLISHED" in ag and not re.search(r"registry_changelog|added_vendors|removed_vendors|extra store", ag))
check("market-sentinel: reports only; never edits a list, publishes, mirrors without --check, or runs the sweep",
      "Never run mirror_brief.py without --check" in ag and "never publish and never run the sweep" in ag and "never edit config/company.json" in ag.lower().replace("you never edit", "never edit") and "Write" not in head.split("tools:")[1].split("\n")[0])

# ---------------------------------------------------------------- generic guidance fields are optional for old weeks, present for new ones
GUIDE = ("why_it_matters", "talk_track", "customer_question", "next_step")
neww = json.loads((APP / "contract/week-of-2026-11-16.week.json").read_text(encoding="utf-8"))
oldw = copy.deepcopy(neww)       # a stored week from before the guidance fields: the same week with them taken out
for row in oldw["cards"] + oldw["risks"] + oldw["wins"]:
    for f in GUIDE + ("field_sources", "text_source"): row.pop(f, None)
check("contract: a stored week from before the guidance fields (no field_sources, no guidance on risks or wins) still passes fetch_brief's check and normalises",
      fetch_brief.problems(oldw, "sentinel.week/1") == [] and not any("field_sources" in c for c in oldw["cards"]) and not any("talk_track" in r for r in oldw["risks"])
      and len(normalise_brief(oldw)["cards"]) == len(oldw["cards"]))
check("contract: brief_match.battle_card gives None for field_sources on an old card and the value on a new one",
      brief_match.battle_card(oldw["cards"][0])["field_sources"] is None
      and brief_match.battle_card({**oldw["cards"][0], "field_sources": {"talk_track": "template"}})["field_sources"] == {"talk_track": "template"})
check("contract: the stored week carries the new fields on every card, risk and win, and passes the same check",
      all(all(f in row for f in GUIDE) and isinstance(row.get("field_sources"), dict) for row in neww["cards"] + neww["risks"] + neww["wins"]) and fetch_brief.problems(neww, "sentinel.week/1") == [])
rc, out = sh(ROOT / "scripts/fetch_brief.py", "--check")
check("contract: fetch_brief --check on the repository as it is reports no PROBLEM", "PROBLEM" not in out, out[:300])

# ---------------------------------------------------------------- the engine's own suite
rc, out = sh(APP / "tests/run_tests.py")
last = out.strip().splitlines()[-1] if out.strip() else ""
m = re.search(r"REGRESSION (PASSED|FAILED): (\d+) of (\d+) tests", out)
check("the engine's regression suite, run from its place in this repository: every test passes (at least 120)", rc == 0 and m and m.group(1) == "PASSED" and m.group(2) == m.group(3) and int(m.group(3)) >= 120, last)


# ---------------------------------------------------------------- a publication is a source, never a vendor
sys.path.insert(0, str(APP / "engine"))
import collect as _collect, market as _market
_m = _market.load()
named = _collect.attribute({"role": "publication", "vendor": "Field Ops Weekly", "title": "Orbitask raises new funding to expand its dispatch platform"}, _m)
unnamed = _collect.attribute({"role": "publication", "vendor": "Field Ops Weekly", "title": "Crews are asking for shorter shifts, a survey finds"}, _m)
check("collect.attribute: an article that names a tracked vendor is filed under that vendor, citing the publication",
      named["vendor"] == "Orbitask" and named["reported_by"] == "Field Ops Weekly")
check("collect.attribute: an article naming no vendor is filed under Industry news, never under the publication",
      unnamed["vendor"] == "Industry news" and unnamed["reported_by"] == "Field Ops Weekly")
check("collect.attribute: a competitor's own item is left alone", _collect.attribute({"vendor": "Wrenchly", "title": "Wrenchly news", "role": "competitor"}, _m)["vendor"] == "Wrenchly")

print(f"\n{fails} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
