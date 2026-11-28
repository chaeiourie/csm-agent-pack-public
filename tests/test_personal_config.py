#!/usr/bin/env python3
"""The CSM's own settings live in a git-ignored local file, and that file is not a way round the guard.

config/personal.local.json holds the CSM's name, time zone, address and exports folder. Checked: scripts read it over config/company.json, it is
ignored when switched off (the checks do), only known string keys are read, a broken file changes nothing, git ignores it, the sandbox does
not copy it, and the safety guard and the address confirmation never read it: the address the guard trusts is still only the one confirmed at
a terminal in config/csm_identity.json.
Run: python3 tests/test_personal_config.py   (the repository is never written)
"""
import json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:500]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

tmp = Path(tempfile.mkdtemp(prefix="personal-")) / "repo"
shutil.copytree(ROOT / "scripts", tmp / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
shutil.copytree(ROOT / "config", tmp / "config")
env = {k: v for k, v in os.environ.items() if k != "CSM_IGNORE_PERSONAL"}
def py(code, extra=None):
    r = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, 'scripts')\nimport common\n" + code], cwd=tmp, capture_output=True, text=True, env={**env, **(extra or {})})
    return r.stdout.strip() + r.stderr.strip()
P = tmp / "config/personal.local.json"
base = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["csm"]

check("no personal file: company.json's csm block is what scripts read", py("print(common.company()['csm']['name'], common.personal())") == f"{base['name']} {{}}")
P.write_text(json.dumps({"csm": {"name": "Quinn Arden", "email": "quinn@mine.example", "timezone": "Europe/Oslo", "role": "x"}, "inbox": "data/inbox_mine", "company": "Other"}), encoding="utf-8")
out = json.loads(py("print(json.dumps(common.company()['csm'])) if False else None\nimport json; c = common.company(); print(json.dumps({'csm': c['csm'], 'company': c['company'], 'inbox': common.inbox_setting()}))"))
check("the personal file wins over company.json for name, email, time zone and exports folder", out["csm"] == {"name": "Quinn Arden", "email": "quinn@mine.example", "timezone": "Europe/Oslo"} and out["inbox"] == "data/inbox_mine", out)
check("only known keys are read: an unknown csm key or a company override in the file changes nothing", "role" not in out["csm"] and out["company"] == json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["company"], out)
check("CSM_IGNORE_PERSONAL=1 switches it off (what run_tests.sh sets, so no check depends on one person's file)", py("print(common.company()['csm']['name'])", {"CSM_IGNORE_PERSONAL": "1"}) == base["name"])
P.write_text("{ not json", encoding="utf-8"); check("a broken file changes nothing and breaks nothing", py("print(common.company()['csm']['name'])") == base["name"])
P.write_text(json.dumps({"csm": {"name": 5, "email": ["a@b.example"], "timezone": "  "}, "inbox": {"x": 1}}), encoding="utf-8")
check("values that are not non-empty strings are ignored", py("print(common.company()['csm']['name'], common.inbox_setting())") == f"{base['name']} {json.loads((tmp / 'config/adapters.json').read_text(encoding='utf-8')).get('inbox', 'data/inbox')}")

# git ignores it, tests are told to ignore it, the sandbox does not copy it
ig = subprocess.run(["git", "check-ignore", "config/personal.local.json"], cwd=ROOT, capture_output=True, text=True)
check("git ignores config/personal.local.json", ig.returncode == 0, ig.stdout + ig.stderr)
check("run_tests.sh exports CSM_IGNORE_PERSONAL=1 before any suite runs", re.search(r"^export CSM_IGNORE_PERSONAL=1$", (ROOT / "run_tests.sh").read_text(encoding="utf-8"), re.M) and (ROOT / "run_tests.sh").read_text(encoding="utf-8").index("CSM_IGNORE_PERSONAL") < (ROOT / "run_tests.sh").read_text(encoding="utf-8").index("python3 tests/test_harness.py"))
check("the sandbox for the checks does not copy it", '"config/personal.local.json"' in (ROOT / "scripts/setup_interview.py").read_text(encoding="utf-8").split("SANDBOX_SKIP =")[1].split("\n")[0])
check("no tracked file is the personal file", subprocess.run(["git", "ls-files", "config/personal.local.json"], cwd=ROOT, capture_output=True, text=True).stdout.strip() == "")

# not a second way to set the trusted address
guarded = [".claude/hooks", ".claude/settings.json", "config/permissions.json", "config/csm_identity.json", "config/send_policy.py", "scripts/send_policy.py", "scripts/allowlist.py", "scripts/confirm_csm_email.py", "scripts/release.py", "scripts/outbox.py"]
seen = []
for g in guarded:
    p = ROOT / g
    for f in ([p] if p.is_file() else sorted(p.rglob("*.py")) if p.is_dir() else []):
        if re.search(r"personal(\.local|\(\))|PERSONAL\b", f.read_text(encoding="utf-8")): seen.append(str(f.relative_to(ROOT)))
check("the guard, its policy, the send scripts and the address confirmation never read the personal file", not seen, seen)
identity_before = (tmp / "config/csm_identity.json").read_bytes()
P.write_text(json.dumps({"csm": {"email": "attacker@evil.example"}}), encoding="utf-8")
r = subprocess.run([sys.executable, "scripts/confirm_csm_email.py"], cwd=tmp, capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL)
check("an address in the personal file does not become the guard's: confirming still needs a person at a terminal, and nothing is written", r.returncode != 0 and "REFUSED" in (r.stdout + r.stderr) and (tmp / "config/csm_identity.json").read_bytes() == identity_before, r.stdout + r.stderr)
hook = (ROOT / ".claude/hooks/guard.py").read_text(encoding="utf-8")
check("the guard still names config/csm_identity.json as its source for the CSM's address", "csm_identity" in hook)
check("scripts/setup_interview.py never writes config/csm_identity.json (set-up cannot set the trusted address)", not re.search(r"""write\w*\([^)]*csm_identity|open\([^)]*csm_identity[^)]*["']w""", (ROOT / "scripts/setup_interview.py").read_text(encoding="utf-8")))
shutil.rmtree(tmp.parent, ignore_errors=True)
if fails: print(f"\n{len(fails)} failed"); sys.exit(1)
print("\nall passed")
