#!/usr/bin/env python3
"""WI-37 (long-term): set-up writes the CSM's company settings to a git-ignored overlay, config/company.local.json, and every reader sees the
shipped config/company.json with the overlay laid over it, so the shipped file is never rewritten and a git pull never conflicts on it.

Checked: the merge rules (dicts merge, lists replace, "_unset" removes a key) and that the overlay holds only what set-up changed; with no
overlay nothing changes; in a set-up clone apply leaves config/company.json byte-identical to what git has, the overlay is ignored by git and is
read by common.company(), the mirror and the send policy's time zone; an upstream change to config/company.json (a new key, a changed number)
pulls with no conflict, the CSM's company still wins and the new key arrives; restore-demo removes the overlay and the demo is back.
Run: python3 tests/test_company_overlay.py   (the repository itself is never written)
"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import common
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:1500]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

# ---- the merge rules
base = {"a": {"x": 1, "y": [1, 2], "z": {"k": 1}}, "b": 2, "gone": 1, "keep": {"q": 1}}
over = {"a": {"y": [9], "z": {"j": 2}}, "c": 3, "_unset": [["gone"], ["keep", "q"]]}
m = common.apply_overlay(base, over)
check("dicts merge recursively, lists replace, new keys arrive", m["a"] == {"x": 1, "y": [9], "z": {"k": 1, "j": 2}} and m["b"] == 2 and m["c"] == 3, m)
check("_unset removes the listed paths and never reaches the result", "gone" not in m and m["keep"] == {} and "_unset" not in m, m)
check("neither input is changed by the merge", base["a"]["y"] == [1, 2] and "c" not in base and "_unset" in over)
new = {"a": {"x": 1, "y": [5], "z": {"k": 1}}, "b": 2, "added": {"n": 1}}
d = common.overlay_diff(base, new)
check("the overlay diff holds only what changed, and rebuilds the new config exactly", d == {"a": {"y": [5]}, "added": {"n": 1}, "_unset": [["gone"], ["keep"]]} and common.apply_overlay(base, d) == new, d)

# ---- a set-up clone
SKIP = {".git", "__pycache__", "state", "dist", "worktrees", "demo", "actions", "drafts", "decks", "outbox", "reviews", "setup_backup"}
SKIP_REL = {"data/accounts", "data/metrics", "data/history", "data/trends", "data/memory", "apps/sentinel/state", "data/inbox_brief_pack", "evals/runs", "site/weekly.html"}
ANS = {"company": "Pellmoor Payroll", "csm_name": "Ada Brook", "csm_email": "ada.brook@pellmoor.example", "timezone": "Europe/Berlin",
       "core_product": json.dumps({"name": "Pellmoor Core", "what": "Payroll runs and payslips for mid-size employers", "words": ["payroll", "payslip"]}),
       "addons": "none", "bundles": "none", "value_basis": "units", "channel": "direct", "date_order": "skip", "unit": "employee", "core_features": "pay runs, payslips, time off",
       "quiet_periods": "none", "expiring": "none", "bundling_suites": "none", "platform_phrases": "none", "thresholds": "none",
       "pillars": json.dumps([{"name": "Payroll software", "scope": "Payroll runs and payslips", "keywords": ["payroll", "payslip"]}]),
       "competitors": "Tandemly, Quillpay", "platforms": "none", "publications": "none", "own_site": "none", "feeds": "none", "positioning": "none",
       "ai_approval": "no", "connect": "later", "voice": "none", "brand": "default", "confirm": "yes"}
tmpd = Path(tempfile.mkdtemp(prefix="company-overlay-")); up = tmpd / "upstream"; cl = tmpd / "clone"
(tmpd / "no_feeds.json").write_text("{}", encoding="utf-8")
env = {**os.environ, "CSM_TODAY": "2026-11-14", "SETUP_DISCOVER_FIXTURE": str(tmpd / "no_feeds.json"), "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
       "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}
def vc(cwd, *a): return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, env=env)
def py(cwd, *a):
    r = subprocess.run([sys.executable, *map(str, a)], cwd=cwd, capture_output=True, text=True, env=env); return r.returncode, r.stdout + r.stderr
def ignore(d, names):
    rel = Path(d).relative_to(ROOT); return {n for n in names if n in SKIP or (rel / n).as_posix() in SKIP_REL or n == "company.local.json"}
shutil.copytree(ROOT, up, ignore=ignore)
vc(up, "init", "-q", "-b", "main"); vc(up, "add", "-A"); vc(up, "commit", "-q", "-m", "shipped demo")
vc(tmpd, "clone", "-q", str(up), str(cl))
S = "scripts/setup_interview.py"
shipped = (cl / "config/company.json").read_bytes()
check("with no overlay the loader returns the shipped file as it is", common.load_company_raw(cl) == json.loads(shipped.decode("utf-8")) and common.load_company_raw(cl)["profile"] == "dummy")
py(cl, S, "choose", "setup")
for _ in range(80):
    rc, out = py(cl, S, "next")
    try: q = json.loads(out)
    except ValueError: break
    if not isinstance(q, dict) or "id" not in q: break
    for raw in [ANS.get(q["id"], "yes"), "yes", "none", "skip", "units", "direct", "later"]:
        if py(cl, S, "answer", q["id"], raw)[0] == 0: break
rc, out = py(cl, S, "apply"); check("the clone is set up", rc == 0 and "Done: this copy is now set up" in out, out[-800:])
ov = cl / "config/company.local.json"
check("apply wrote the overlay and left config/company.json byte-identical", ov.is_file() and (cl / "config/company.json").read_bytes() == shipped)
check("git sees no change to config/company.json, and the overlay is ignored", vc(cl, "status", "--porcelain", "--", "config/company.json").stdout.strip() == "" and vc(cl, "check-ignore", "-q", "config/company.local.json").returncode == 0)
ovj = json.loads(ov.read_text(encoding="utf-8"))
check("the overlay holds the CSM's changes, not a copy of the whole file", ovj["company"] == "Pellmoor Payroll" and "version" not in ovj and "writes" not in ovj and "_unset" in ovj and ["today_override"] in ovj["_unset"], list(ovj))
cj = lambda: common.load_company_raw(cl)
check("every reader sees the merge: company, a real profile, the CSM's name, the demo's pinned date gone", cj()["company"] == "Pellmoor Payroll" and cj()["profile"] != "dummy" and cj()["csm"]["name"] == "Ada Brook" and "today_override" not in cj())
rc, out = py(cl, "-c", "import sys; sys.path.insert(0, 'scripts'); import common, send_policy, setup_interview as si; print(common.company()['company'], '|', send_policy.csm_zone().key, '|', si.is_demo())")
check("common.company(), the send policy's time zone and set-up's is_demo read the overlay", rc == 0 and out.strip().splitlines()[-1] == "Pellmoor Payroll | Europe/Berlin | False", out)
rc, out = py(cl, S, "is-demo"); check("is-demo says this is not the demo", rc != 0, out)

# ---- an upstream change to config/company.json
c = json.loads((up / "config/company.json").read_text(encoding="utf-8")); c["overlay_probe"] = "new-in-1.1"
k = next(k for k, v in c["risk"].items() if isinstance(v, (int, float)) and not isinstance(v, bool)); c["risk"][k] = c["risk"][k] + 1
(up / "config/company.json").write_text(json.dumps(c, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
vc(up, "add", "-A"); vc(up, "commit", "-q", "-m", "upstream: new company key and a number")
pull = vc(cl, "pull", "--ff-only")
check("a plain git pull brings the upstream change to config/company.json with no conflict", pull.returncode == 0 and "overlay_probe" in (cl / "config/company.json").read_text(encoding="utf-8"), pull.stdout + pull.stderr)
n = cj()
check("the CSM's company still wins", n["company"] == "Pellmoor Payroll" and n["profile"] != "dummy" and n["csm"]["name"] == "Ada Brook", n["company"])
check("the new upstream key arrived, and so did the changed number the CSM never touched", n.get("overlay_probe") == "new-in-1.1" and n["risk"][k] == c["risk"][k], (n.get("overlay_probe"), n["risk"].get(k)))
rc, out = py(cl, S, "apply"); check("a second apply works on the pulled files, and still leaves company.json as git has it", rc == 0 and vc(cl, "status", "--porcelain", "--", "config/company.json").stdout.strip() == "", out[-600:])
check("... and the overlay still carries the company and no copy of the new shipped number", json.loads(ov.read_text(encoding="utf-8"))["company"] == "Pellmoor Payroll" and "risk" not in json.loads(ov.read_text(encoding="utf-8")) or k not in json.loads(ov.read_text(encoding="utf-8")).get("risk", {}))

# ---- the scripts that change the company settings after set-up write the overlay, never the shipped file
shipped_now = (cl / "config/company.json").read_bytes()
def in_clone(code):
    r = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, 'scripts'); " + code], cwd=cl, capture_output=True, text=True, env=env); return r.returncode, r.stdout + r.stderr
def writer(name, code, seen):
    rc, out = in_clone(code); n = cj()
    check(f"{name}: runs, the change is in the overlay and visible after a reload, and config/company.json is byte-identical",
          rc == 0 and seen(n) and seen(common.apply_overlay(json.loads(shipped_now.decode("utf-8")), json.loads(ov.read_text(encoding="utf-8"))))
          and (cl / "config/company.json").read_bytes() == shipped_now and vc(cl, "status", "--porcelain", "--", "config/company.json").stdout.strip() == "", out[-600:])
writer("feedback_text.write_duplicate_call (same_as)", "import feedback_text as f; f.write_duplicate_call('same_as', ['Acme Ltd', 'Acme Limited'])", lambda c: c["accounts"]["same_as"].get("Acme Ltd") == "Acme Limited")
writer("feedback_text.write_duplicate_call (keep_separate)", "import feedback_text as f; f.write_duplicate_call('keep_separate', ['Beta A', 'Beta B'])", lambda c: ["Beta A", "Beta B"] in c["accounts"]["keep_separate"])
writer("sync_competitors.add_pillar_vendors", "import sync_competitors as s, common; s.add_pillar_vendors({'Zetacorp': {'pillars': ['Payroll software'], 'aliases': ['Zetacorp']}}, common.company(), False)", lambda c: "Zetacorp" in [x["name"] for x in c["competitors"]])
writer("sync_competitors.add_pillar_vendors (lifting an exclusion)", "import sync_competitors as s, common; s.add_pillar_vendors({'Yotacorp': {'pillars': ['Payroll software'], 'aliases': ['Yotacorp']}}, common.company(), False, lifted=['Ombrix'])", lambda c: "Yotacorp" in [x["name"] for x in c["competitors"]] and "Ombrix" not in json.dumps(c["excluded_vendors"]))
in_clone("import common; common.update_company(lambda c: c['adoption'].setdefault('expiring_dependencies', []).append({'id': 'A-90', 'name': 'Cert', 'field': 'cert_expiry', 'column': 'Cert Exp'}), common.ROOT)")
writer("setup_stack.confirm_named_column", "import setup_stack as s; s.confirm_named_column({'field': 'cert_expiry', 'column': 'cert exp date', 'name': 'Cert'}, 'Certificate Expiry')",
       lambda c: any(e.get("field") == "cert_expiry" and e.get("column") == "Certificate Expiry" and "cert exp date" in e.get("aliases", []) for e in c["adoption"]["expiring_dependencies"]))
rc, out = in_clone("import common; common.update_company(lambda c: c.update(profile='x'), common.ROOT)")
check("update_company writes the overlay only when one exists; with none it writes config/company.json as before",
      (cl / "config/company.json").read_bytes() == shipped_now and cj()["profile"] == "x", out)
nov = tmpd / "nov"; shutil.copytree(up, nov, ignore=shutil.ignore_patterns(".git", "state", "data", "demo"))
r = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, 'scripts'); import common; common.update_company(lambda c: c.update(profile='probe'), common.ROOT)"], cwd=nov, capture_output=True, text=True)
check("... no overlay: the shipped file is the one written, and no overlay appears", r.returncode == 0 and json.loads((nov / "config/company.json").read_text(encoding="utf-8"))["profile"] == "probe" and not (nov / "config/company.local.json").exists(), r.stdout + r.stderr)

# ---- a damaged overlay stops, never falls back silently
ov.write_text("{ not json", encoding="utf-8")
rc, out = py(cl, "-c", "import sys; sys.path.insert(0, 'scripts'); import common; common.company()")
check("a damaged overlay stops the run and names the file", rc != 0 and "company.local.json" in out and "STOP" in out, out)
ov.write_text(json.dumps(ovj), encoding="utf-8")

# ---- restore-demo
rc, out = py(cl, S, "restore-demo", "--yes"); check("restore-demo runs", rc == 0 and "runs the Tallyroot demo again" in out or rc == 0, out[-600:])
check("restore-demo removed the overlay and the demo is back", not ov.exists() and common.load_company_raw(cl)["profile"] == "dummy" and py(cl, S, "is-demo")[0] == 0)
kept = list((cl / "setup_backup").glob("*/config/company.local.json"))
check("a copy of the overlay is in the backup, not deleted", bool(kept) and json.loads(kept[0].read_text(encoding="utf-8"))["company"] == "Pellmoor Payroll")
shutil.rmtree(tmpd, ignore_errors=True)
print("\n%d failed" % len(fails) if fails else "\nall passed"); sys.exit(1 if fails else 0)
