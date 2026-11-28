#!/usr/bin/env python3
"""Edit capture in the set-up interview: an optional question, off by default, with the note that a company that does not allow
reading drafts or mail should leave it off. Only an explicit yes switches it on, and then only the files source.
Applied in a throwaway copy. Run: python3 tests/test_setup_edit_capture.py
"""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:400]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

import setup_interview as si
q = si.QBY["edit_capture"]
check("the question is optional and defaults to off", q["optional"] is True and q["default"]({}) is False)
check("it says a company that does not allow reading drafts or mail should answer no", "does not allow reading drafts or mail" in q["ask"] and "no" in q["ask"])
check("it says nothing is sent and that Gmail read-back is a separate switch", "sends nothing" in q["ask"] and "separate switch" in q["why"])
check("'yes' is the answer, not 'take the default'", "edit_capture" in si.YES_MEANS_YES)
check("yes parses to on, no to off", q["parse"]("yes", {}) is True and q["parse"]("no", {}) is False)
check("nothing is written to the company file unless the CSM said yes", "edit_capture" not in si.extra_company_answers({}) and "edit_capture" not in si.extra_company_answers({"edit_capture": False}))
check("yes switches on the files source only", si.extra_company_answers({"edit_capture": True})["edit_capture"] == {"enabled": True, "source": "files"})

tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "playbooks", "schemas", "data/inbox", ".claude/skills", ".claude/agents", ".claude/commands"):
    shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
def run(*a):
    r = subprocess.run([sys.executable, *a], cwd=tmp, capture_output=True, text=True); return r.returncode, r.stdout + r.stderr
cfgp = tmp / "config/company.json"
ans = json.loads((ROOT / "config/company_answers.example.json").read_text(encoding="utf-8"))
(tmp / "a.json").write_text(json.dumps(ans), encoding="utf-8"); rc, out = run("scripts/setup_company.py", "a.json")
cfg = json.loads(cfgp.read_text(encoding="utf-8"))
check("answers without edit capture leave it off", rc == 0 and cfg["edit_capture"]["enabled"] is False, out[-300:])
ans["edit_capture"] = {"enabled": True, "source": "files"}; (tmp / "a.json").write_text(json.dumps(ans), encoding="utf-8"); rc, out = run("scripts/setup_company.py", "a.json")
cfg = json.loads(cfgp.read_text(encoding="utf-8"))
check("a yes turns it on with source files and keeps the other settings", rc == 0 and cfg["edit_capture"]["enabled"] is True and cfg["edit_capture"]["source"] == "files" and cfg["edit_capture"]["settle_days"] == 2, out[-300:])
sg = (ROOT / "docs/SETUP_GUIDE.md").read_text(encoding="utf-8")
check("the set-up guide lists the question", "should the system notice how you change its drafts" in sg)
shutil.rmtree(tmp.parent)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
