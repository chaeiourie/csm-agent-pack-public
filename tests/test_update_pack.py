#!/usr/bin/env python3
"""WI-37: updating a set-up clone must not break (scripts/update_pack.py, /update).

A temp repository pair: an upstream (the shipped demo) and a clone that the CSM set up (interview answered, apply run, so company.json and
more are rewritten and the demo data moved to demo/). Upstream then changes config/company.json (a new key and one threshold) and adds a script.
A plain pull would stop. Checked: --check writes nothing; --yes brings the new version, keeps the CSM's company, name and answers, brings the new
key and the new threshold, refreshes the demo archive, keeps the CSM's own edit to another file, saves a backup; a copy with its own commits
and a folder that is not a clone stop with a plain message and change nothing; the /update commands and the docs exist.
Run: python3 tests/test_update_pack.py   (the repository itself is never written)
"""
import json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:2500]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

SKIP = {".git", "__pycache__", "state", "dist", "worktrees", "demo", "actions", "drafts", "decks", "outbox", "reviews"}
SKIP_REL = {"data/accounts", "data/metrics", "data/history", "data/trends", "data/memory", "apps/sentinel/state", "data/inbox_brief_pack", "evals/runs", "site/weekly.html"}
ANS = {"company": "Pellmoor Payroll", "csm_name": "Ada Brook", "csm_email": "ada.brook@pellmoor.example", "timezone": "Europe/Berlin",
       "core_product": json.dumps({"name": "Pellmoor Core", "what": "Payroll runs and payslips for mid-size employers", "words": ["payroll", "payslip"]}),
       "addons": "none", "bundles": "none", "value_basis": "units", "channel": "direct", "date_order": "skip", "unit": "employee", "core_features": "pay runs, payslips, time off",
       "quiet_periods": "none", "expiring": "none", "bundling_suites": "none", "platform_phrases": "none", "thresholds": "none",
       "pillars": json.dumps([{"name": "Payroll software", "scope": "Payroll runs and payslips", "keywords": ["payroll", "payslip"]}]),
       "competitors": "Tandemly, Quillpay", "platforms": "none", "publications": "none", "own_site": "none", "feeds": "none", "positioning": "none",
       "ai_approval": "no", "connect": "later", "voice": "none", "brand": "default", "confirm": "yes"}
tmpd = Path(tempfile.mkdtemp(prefix="update-pack-")); up = tmpd / "upstream"; cl = tmpd / "clone"
(tmpd / "no_feeds.json").write_text("{}", encoding="utf-8")
env = {**os.environ, "CSM_TODAY": "2026-11-14", "SETUP_DISCOVER_FIXTURE": str(tmpd / "no_feeds.json"), "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
       "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}
def vc(cwd, *a): return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, env=env)
def py(cwd, *a):
    r = subprocess.run([sys.executable, *map(str, a)], cwd=cwd, capture_output=True, text=True, env=env); return r.returncode, r.stdout + r.stderr
def ignore(d, names):
    rel = Path(d).relative_to(ROOT); return {n for n in names if n in SKIP or (rel / n).as_posix() in SKIP_REL}
shutil.copytree(ROOT, up, ignore=ignore)
vc(up, "init", "-q", "-b", "main"); vc(up, "add", "-A"); vc(up, "commit", "-q", "-m", "shipped demo")
vc(tmpd, "clone", "-q", str(up), str(cl))
S = "scripts/setup_interview.py"
py(cl, S, "choose", "setup")
for _ in range(80):
    rc, out = py(cl, S, "next")
    try: q = json.loads(out)
    except ValueError: break
    if not isinstance(q, dict) or "id" not in q: break
    for raw in [ANS.get(q["id"], "yes"), "yes", "none", "skip", "units", "direct", "later"]:
        if py(cl, S, "answer", q["id"], raw)[0] == 0: break
rc, out = py(cl, S, "apply"); check("the clone is set up (apply wrote Pellmoor)", rc == 0 and "WRITE" in out, out[-800:])
__import__("sys").path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1] / "scripts"))
cj = lambda root: __import__("common").load_company_raw(root)
check("the clone's company.json is the CSM's", cj(cl)["company"] == "Pellmoor Payroll" and cj(cl)["profile"] != "dummy")
own = cl / "scripts/doctor.py"; own.write_text(own.read_text(encoding="utf-8") + "\n# my own note\n", encoding="utf-8")      # the CSM's own edit to a file set-up does not own

c = cj(up); c["update_probe"] = "new-in-1.1"
k = next(k for k, v in c["risk"].items() if isinstance(v, (int, float)) and not isinstance(v, bool)); old_val = c["risk"][k]; c["risk"][k] = old_val + 1
(up / "config/company.json").write_text(json.dumps(c, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
mk = json.loads((up / "config/market.json").read_text(encoding="utf-8")); mk["update_probe_market"] = "new-in-1.1"      # apply still rewrites market.json, so a plain pull still conflicts on it
(up / "config/market.json").write_text(json.dumps(mk, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
(up / "scripts/upstream_probe.py").write_text("print('hi')\n", encoding="utf-8")
vc(up, "add", "-A"); vc(up, "commit", "-q", "-m", "upstream: new config key and a threshold")

# the CSM's own run output and exports, none of it tracked or all of it carrying a demo file's name: it must all survive with identical bytes
demo_file = vc(up, "ls-files", "data/inbox/gainsight/company.csv").stdout.strip()
mine = {"signals/risk/csm-own.jsonl": b'{"account": "csm own signal"}\n', "site/brief/csm-page.html": b"<p>my own brief page</p>\n",
        demo_file: b"CSM export that has the same name as a demo file\n", "data/inbox/gainsight/csm-extra.csv": b"a,b\n1,2\n"}
for rel, data in mine.items(): (cl / rel).parent.mkdir(parents=True, exist_ok=True); (cl / rel).write_bytes(data)

pull = vc(cl, "pull", "--ff-only")
check("a plain pull in the set-up clone fails (the problem this fixes)", pull.returncode != 0, pull.stdout + pull.stderr)

head0 = vc(cl, "rev-parse", "HEAD").stdout.strip(); before = (cl / "config/company.json").read_bytes()
rc, out = py(cl, "scripts/update_pack.py", "--check")
check("--check says what would happen and changes nothing", rc == 0 and "newer change" in out and "Nothing was changed" in out and vc(cl, "rev-parse", "HEAD").stdout.strip() == head0 and (cl / "config/company.json").read_bytes() == before, out)
check("--check names the CSM's own edit as kept", "scripts/doctor.py" in out, out)
rc, out = py(cl, "scripts/update_pack.py", "--yes")
check("--yes succeeds", rc == 0 and "Updated:" in out, out)
check("the clone is at upstream's commit", vc(cl, "rev-parse", "HEAD").stdout.strip() == vc(up, "rev-parse", "HEAD").stdout.strip())
n = cj(cl)
check("the CSM's answers were applied again: still Pellmoor, a real profile, their name", n["company"] == "Pellmoor Payroll" and n["profile"] != "dummy" and n["csm"]["name"] == "Ada Brook", n["company"])
check("the new upstream key arrived", n.get("update_probe") == "new-in-1.1")
check("the new upstream threshold arrived", n["risk"][k] == old_val + 1, (n["risk"].get(k), old_val))
check("the new upstream script arrived", (cl / "scripts/upstream_probe.py").is_file())
check("the demo archive was refreshed from the new version", json.loads((cl / "demo/config/company.json").read_text(encoding="utf-8")).get("update_probe") == "new-in-1.1")
check("the demo's signals are out of the working copy again (the CSM's own file is not)", not any(f.name != "csm-own.jsonl" for f in (cl / "signals").rglob("*.jsonl")))
check("the CSM's own edit to another tracked file is kept", "# my own note" in own.read_text(encoding="utf-8"), out)
bk = sorted((cl / "state/update_backup").glob("*"))
check("a backup with the patch of every local change and the old company.json was saved", bool(bk) and (bk[-1] / "all-local-changes.patch").is_file() and (bk[-1] / "files/config/company.json").is_file())
rc, out = py(cl, "scripts/update_pack.py", "--yes")
check("running it again says nothing to do", rc == 0 and "Already up to date" in out, out)
check("the CSM's signal file, export (same name as a demo file), extra export and site/brief page all survive with identical bytes",
      all((cl / rel).is_file() and (cl / rel).read_bytes() == data for rel, data in mine.items()), [rel for rel, data in mine.items() if not (cl / rel).is_file() or (cl / rel).read_bytes() != data])

# upstream changes the demo file the CSM's export shares a name with: the pull is refused, everything is put back, the export is intact
(up / demo_file).write_text("upstream changed the demo file\n", encoding="utf-8"); vc(up, "add", "-A"); vc(up, "commit", "-q", "-m", "upstream: demo file changed")
h = vc(cl, "rev-parse", "HEAD").stdout.strip(); rc, out = py(cl, "scripts/update_pack.py", "--yes")
check("an upstream change to a path holding the CSM's export stops with everything put back", rc == 1 and "STOP" in out and vc(cl, "rev-parse", "HEAD").stdout.strip() == h, out)
check("the export is intact after that stop, and company.json is still Pellmoor",
      all((cl / rel).read_bytes() == data for rel, data in mine.items()) and cj(cl)["company"] == "Pellmoor Payroll", out)
vc(up, "revert", "--no-edit", "HEAD")

# guard files: listed with an impact note, need --guards, and the CSM's own conflicting edit stops and rolls back
def jedit(root, rel, key, val):
    t = (root / rel).read_text(encoding="utf-8"); (root / rel).write_text(t.rstrip("\n").rstrip("}") .rstrip() + (',"%s":%s}\n' % (key, json.dumps(val))), encoding="utf-8")
jedit(up, "config/permissions.json", "_update_probe", "x"); (up / "config/do_not_contact.json").write_text((up / "config/do_not_contact.json").read_text(encoding="utf-8").replace('"domains":[]', '"domains":["upstream.example"]'), encoding="utf-8")
vc(up, "add", "-A"); vc(up, "commit", "-q", "-m", "upstream: guard files"); h = vc(cl, "rev-parse", "HEAD").stdout.strip()
dnc = cl / "config/do_not_contact.json"; dnc.write_text(dnc.read_text(encoding="utf-8").replace('"domains":[]', '"domains":["csm-own.example"]'), encoding="utf-8")
rc, out = py(cl, "scripts/update_pack.py", "--check")
check("--check lists every upstream change to guard files with a one-line impact note", rc == 0 and "SAFETY GUARD" in out and "config/permissions.json:" in out and "config/do_not_contact.json:" in out and "never be contacted" in out and "--yes --guards" in out, out)
rc, out = py(cl, "scripts/update_pack.py", "--yes")
check("--yes alone stops when guard files change, and changes nothing", rc == 1 and "--guards" in out and vc(cl, "rev-parse", "HEAD").stdout.strip() == h, out)
before_dnc = dnc.read_bytes()
status = lambda: vc(cl, "status", "--porcelain", "--untracked-files=all", "--", ".", ":!state").stdout
st_before = status(); demo_before = (cl / "demo/config/company.json").read_bytes(); comp_before = (cl / "config/company.json").read_bytes()
rc, out = py(cl, "scripts/update_pack.py", "--yes", "--guards")
check("the CSM's own conflicting edit to a guard file stops the update and rolls back; the edit is not dropped",
      rc == 1 and "safety guard files" in out and vc(cl, "rev-parse", "HEAD").stdout.strip() == h and dnc.read_bytes() == before_dnc and cj(cl)["company"] == "Pellmoor Payroll" and all((cl / r).read_bytes() == d for r, d in mine.items()), out)
check("after that rollback the working copy, the index, config/company.json and demo/config are exactly as before", status() == st_before and (cl / "demo/config/company.json").read_bytes() == demo_before and (cl / "config/company.json").read_bytes() == comp_before, (st_before[:300], status()[:300]))
dnc.write_bytes(vc(cl, "show", "HEAD:config/do_not_contact.json").stdout.encode("utf-8"))
rc, out = py(cl, "scripts/update_pack.py", "--yes", "--guards")
check("with the CSM's conflicting edit gone, --yes --guards brings the guard change in", rc == 0 and "_update_probe" in (cl / "config/permissions.json").read_text(encoding="utf-8") and "upstream.example" in dnc.read_text(encoding="utf-8"), out)

(cl / "x.txt").write_text("own\n", encoding="utf-8"); vc(cl, "add", "x.txt"); vc(cl, "commit", "-q", "-m", "own commit")
(up / "y.txt").write_text("u\n", encoding="utf-8"); vc(up, "add", "-A"); vc(up, "commit", "-q", "-m", "more")
h = vc(cl, "rev-parse", "HEAD").stdout.strip(); rc, out = py(cl, "scripts/update_pack.py", "--yes")
check("a copy with its own commits stops in plain words and changes nothing", rc == 1 and re.search(r"\bcommits? of its own", out) and vc(cl, "rev-parse", "HEAD").stdout.strip() == h, out)
plain = tmpd / "plain"; shutil.copytree(cl, plain, ignore=shutil.ignore_patterns(".git")); rc, out = py(plain, "scripts/update_pack.py", "--yes")
check("a folder that is not a clone says to use the plugin update", rc == 1 and "/csm-agent-pack:update" in out, out)

ucmd = (ROOT / ".claude/commands/update.md").read_text(encoding="utf-8")
check("/update exists, is user-invoked only and runs --check then --yes", "disable-model-invocation: true" in ucmd and "update_pack.py --check" in ucmd and "update_pack.py --yes" in ucmd)
pcmd = (ROOT / "plugin/commands/update.md").read_text(encoding="utf-8")
check("the plugin update offers the same take-new-and-reapply for set-up files", "setup_interview.py apply" in pcmd and "personal.local.json" in pcmd)
inst = (ROOT / "docs/INSTALL.md").read_text(encoding="utf-8")
check("INSTALL.md has an Update after set-up section naming /update and the overlay as left", "## Update after set-up" in inst and "/update" in inst and "company.local.json" in inst)
shutil.rmtree(tmpd, ignore_errors=True)
# WI-51: apply regenerates docs/SETUP_GUIDE.md from the answers, so the update treats it as set-up's own file (shipped version, then
# apply again), never as one of the CSM's edits to put back with a patch that would fail on any upstream change to the guide.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts")); import update_pack as _up
check("docs/SETUP_GUIDE.md is one of the files set-up owns (APPLY_FILES)", "docs/SETUP_GUIDE.md" in _up.APPLY_FILES, _up.APPLY_FILES)
print("\n%d failed" % len(fails) if fails else "\nall passed"); sys.exit(1 if fails else 0)
