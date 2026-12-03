#!/usr/bin/env python3
"""WI-45: one company set-up shared by several CSMs.

In a throwaway copy: the interview is answered once, then setup_company.py is run on the interview's own answers.json (it must accept it and set the real
profile); scripts/personal_set.py puts a second CSM's own name in config/personal.local.json and every output that reads company() signs with it
(the shared company file still names the first CSM); a bad name or zone is refused; a tracked team cap (config/team_cap.json) applies with no
personal file, a CSM's own cap can only lower it, and run_profile says so; doctor.py notes a set-up copy with no personal settings. docs/TEAM_ROLLOUT.md
and the /setup personal mode exist.
Run: python3 tests/test_team_rollout.py   (the repository itself is never written)
"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:700]}]" if detail and not ok else ""))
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
tmpd = Path(tempfile.mkdtemp(prefix="team-rollout-")); cp = tmpd / "copy"
(tmpd / "no_feeds.json").write_text("{}", encoding="utf-8")
env = {k: v for k, v in os.environ.items() if k not in ("CSM_IGNORE_PERSONAL", "CSM_RUN_PROFILE")}
env.update({"CSM_TODAY": "2026-11-14", "SETUP_DISCOVER_FIXTURE": str(tmpd / "no_feeds.json")})
def py(*a):
    r = subprocess.run([sys.executable, *map(str, a)], cwd=cp, capture_output=True, text=True, env=env); return r.returncode, r.stdout + r.stderr
def ignore(d, names):
    rel = Path(d).relative_to(ROOT); return {n for n in names if n in SKIP or (rel / n).as_posix() in SKIP_REL}
shutil.copytree(ROOT, cp, ignore=ignore)
S = "scripts/setup_interview.py"
py(S, "choose", "setup")
for _ in range(80):
    rc, out = py(S, "next")
    try: q = json.loads(out)
    except ValueError: break
    if not isinstance(q, dict) or "id" not in q: break
    for raw in [ANS.get(q["id"], "yes"), "yes", "none", "skip", "units", "direct", "later"]:
        if py(S, "answer", q["id"], raw)[0] == 0: break

# the interview's own format, no apply: the admin's scripted route
rc, out = py("scripts/setup_company.py", "state/setup/answers.json", "--check")
check("setup_company --check accepts the interview's own answers.json", rc == 0 and "Pellmoor Payroll" in out, out[-600:])
rc, out = py("scripts/setup_company.py", "state/setup/answers.json")
__import__("sys").path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1] / "scripts"))
cfg = __import__("common").load_company_raw(cp)
check("setup_company writes it and sets the real profile, with the demo's pinned date gone", rc == 0 and cfg["company"] == "Pellmoor Payroll" and cfg["profile"] == "own" and "today_override" not in cfg, out[-600:])
check("the shared company file names the admin as the CSM (the problem a second CSM has)", cfg["csm"]["name"] == "Ada Brook")
rc, out = py("scripts/setup_company.py", "config/company_answers.example.json", "--check")
check("the small example format still works", rc == 0, out[-300:])
(cp / "bad.json").write_text(json.dumps({"answers": {"company": {"value": "X"}}}), encoding="utf-8")
rc, out = py("scripts/setup_company.py", "bad.json")
check("an incomplete interview file stops and names the open question, nothing written", rc != 0 and "STOP" in out and "has no answer" in out, out[-300:])

# a second CSM
name = lambda: py("-c", "import sys; sys.path.insert(0, 'scripts'); import common; c = common.company()['csm']; print(c['name'], '|', c.get('email'), '|', c['timezone'])")[1].strip()
check("before personal settings, outputs read the shared name", name().startswith("Ada Brook"), name())
rc, out = py("scripts/doctor.py")
check("doctor notes that no personal settings exist, and says /setup personal", "no personal settings" in out and "/setup personal" in out, out)
rc, out = py("scripts/personal_set.py", "--name", "Ben Okafor", "--email", "ben.okafor@pellmoor.example", "--timezone", "America/Chicago")
check("personal_set saves name, address and zone", rc == 0 and "Ben Okafor" in out, out)
check("every output that reads company() now signs with the second CSM", name() == "Ben Okafor | ben.okafor@pellmoor.example | America/Chicago", name())
check("the shared company file is unchanged by it", __import__("common").load_company_raw(cp)["csm"]["name"] == "Ada Brook")
check("doctor no longer notes missing personal settings", "no personal settings" not in py("scripts/doctor.py")[1])
check("the guard's identity file is not touched", not (cp / "config/csm_identity.json").is_file() or "Ben Okafor" not in (cp / "config/csm_identity.json").read_text(encoding="utf-8"))
before = (cp / "config/personal.local.json").read_text(encoding="utf-8")
for bad in (["--name", "Eve <script>"], ["--timezone", "Atlantis/Nowhere"], ["--email", "not-an-address"], ["--name", "x" * 200]):
    rc, out = py("scripts/personal_set.py", *bad)
    check(f"personal_set refuses {bad[0]} {bad[1][:20]!r}, nothing saved", rc != 0 and "Nothing was saved" in out and (cp / "config/personal.local.json").read_text(encoding="utf-8") == before, out)

# the team cap
caps = lambda: json.loads(py("-c", "import sys, json; sys.path.insert(0, 'scripts'); import common; print(json.dumps(common.run_choice()['cap']))")[1].strip().splitlines()[-1])
check("no team cap and no own cap: none", caps() == {}, caps())
(cp / "config/team_cap.json").write_text(json.dumps({"cap": {"max_tokens": 1000000, "max_agent_calls": 50}}), encoding="utf-8")
check("a team cap applies with no personal cap at all", caps() == {"max_tokens": 1000000, "max_agent_calls": 50}, caps())
rc, out = py("scripts/run_profile.py", "cap", "--tokens", "400000")
check("an own cap below the team's wins", caps() == {"max_tokens": 400000, "max_agent_calls": 50}, caps())
rc, out = py("scripts/run_profile.py", "cap", "--tokens", "9000000", "--calls", "10")
check("an own cap above the team's cannot raise it, and the CSM is told", caps() == {"max_tokens": 1000000, "max_agent_calls": 10} and "team's cap is lower" in out, (caps(), out))
rc, out = py("scripts/run_profile.py", "cap", "--clear")
check("clearing the own cap leaves the team's, and says so", caps() == {"max_tokens": 1000000, "max_agent_calls": 50} and "team's cap" in out, (caps(), out))
(cp / "config/team_cap.json").write_text("not json", encoding="utf-8")
check("a broken team cap file is ignored, not a crash", caps() == {}, caps())
check("the shipped team cap file sets no cap", json.loads((ROOT / "config/team_cap.json").read_text(encoding="utf-8")).get("cap") == {})

import doctor, types
fake = lambda rc: (lambda a: types.SimpleNamespace(returncode=rc))
check("doctor notes a local edit of config/team_cap.json (the admin's file)", any("team_cap.json differs" in w for l, w, f in doctor.team_cap_check(str(ROOT), fake(1))))
check("doctor says nothing when the team cap is as committed, or when version control is unavailable", doctor.team_cap_check(str(ROOT), fake(0)) == [] and doctor.team_cap_check(str(ROOT), lambda a: 1 / 0) == [])
doc = (ROOT / "docs/TEAM_ROLLOUT.md").read_text(encoding="utf-8")
check("TEAM_ROLLOUT.md covers the interview once, /setup personal, the cap, and the per-user identity file as left", all(k in doc for k in ("/setup personal", "setup_company.py", "team_cap.json", "csm_identity.json", "personal.local.json")))
check("/setup has a personal mode", "`personal`" in (ROOT / ".claude/commands/setup.md").read_text(encoding="utf-8"))
shutil.rmtree(tmpd, ignore_errors=True)
print("\n%d failed" % len(fails) if fails else "\nall passed"); sys.exit(1 if fails else 0)
