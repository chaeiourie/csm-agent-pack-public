#!/usr/bin/env python3
"""WI-26: the first-message greeting comes from a hook, so it cannot be skipped (scripts/greet_hook.py, .claude/settings.json).

- the hook is wired as UserPromptSubmit in .claude/settings.json and points at scripts/greet_hook.py;
- first message of a session in the demo: the greeting is injected once, with three numbered options and "answer in the same reply";
- the second message of the same session gets nothing; a new session is greeted again until a choice is recorded;
- after a choice (choose demo) nothing is injected; half-done set-up injects the RESUME line instead;
- bad input (no session id, not JSON) prints nothing and exits 0: the hook never blocks a message;
- a set-up or quick-start copy with no saved name gets setup_interview.NAME_LINE once per session; a saved name gets nothing.
Run: python3 tests/test_greet_hook.py"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:300]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

def make():
    tmp = Path(tempfile.mkdtemp()) / "repo"
    for d in ("scripts", "config", "schemas", "playbooks"): shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
    return tmp
def hook(tmp, payload):
    e = {k: v for k, v in os.environ.items() if k not in ("CSM_IGNORE_PERSONAL", "CLAUDE_PROJECT_DIR")}
    r = subprocess.run([sys.executable, "scripts/greet_hook.py"], cwd=tmp, input=payload if isinstance(payload, str) else json.dumps(payload),
                       capture_output=True, text=True, env=e)
    return r.returncode, r.stdout
def ctx(out):
    try: return json.loads(out)["hookSpecificOutput"]["additionalContext"]
    except Exception: return ""

s = json.loads((ROOT / ".claude/settings.json").read_text(encoding="utf-8"))
ups = [h["command"] for e in s.get("hooks", {}).get("UserPromptSubmit", []) for h in e.get("hooks", [])]
check("settings.json runs scripts/greet_hook.py on UserPromptSubmit", any("scripts/greet_hook.py" in c for c in ups), ups)

tmp = make()
rc, out = hook(tmp, {"session_id": "s1", "prompt": "what's at risk this week?"})
c = ctx(out)
check("first message in the demo: the greeting is injected", rc == 0 and json.loads(out)["hookSpecificOutput"]["hookEventName"] == "UserPromptSubmit" and "demo" in c, out)
check("it lists three numbered options (set up, quick start, demo)", all(f"  {n}. " in c for n in (1, 2, 3)) and "/setup" in c and "/start <file.csv>" in c, c)
check("it says to answer the question in the same reply and not to run greet again", "same reply" in c and "Do not run `setup_interview.py greet` yourself" in c, c)
rc, out = hook(tmp, {"session_id": "s1", "prompt": "and the next one?"})
check("the second message of the same session gets nothing", rc == 0 and out.strip() == "", out)
rc, out = hook(tmp, {"session_id": "s2", "prompt": "hi"})
check("a new session is greeted again while no choice is recorded", "  1. " in ctx(out), out)
subprocess.run([sys.executable, "scripts/setup_interview.py", "choose", "demo"], cwd=tmp, capture_output=True)
rc, out = hook(tmp, {"session_id": "s3", "prompt": "hi"})
check("after a choice nothing is injected", rc == 0 and out.strip() == "", out)

tmp = make()
st = tmp / "state/setup"; st.mkdir(parents=True)
(st / "status.json").write_text(json.dumps({"choice": "setup", "at": "2026-01-01T00:00:00"}), encoding="utf-8")
(st / "answers.json").write_text(json.dumps({"answers": {"company": {"value": "Pellmoor Payroll", "raw": "Pellmoor Payroll"}}}), encoding="utf-8")
rc, out = hook(tmp, {"session_id": "r1"})
c = ctx(out)
check("half-done set-up: the RESUME line is injected once", "not finished" in c and "/setup" in c and "  1. " not in c, out)

for bad in ("not json", "{}", json.dumps({"session_id": "../../etc"})):
    rc, out = hook(make(), bad)
    check(f"bad or odd input never blocks a message ({bad[:20]})", rc == 0, out)
rc, out = hook(make(), {"session_id": "../../x"})
check("a session id cannot write outside state/setup/greeted", not (tmp.parent / "x").exists())

# WI-45: a set-up copy with no saved name gets one extra line after NO GREETING; the first-line contract is unchanged
def greet_in(tmp, env_extra=None):
    e = {k: v for k, v in os.environ.items() if k not in ("CSM_IGNORE_PERSONAL", "CLAUDE_PROJECT_DIR")}
    return subprocess.run([sys.executable, "scripts/setup_interview.py", "greet"], cwd=tmp, capture_output=True, text=True, env=e).stdout.strip().splitlines()
tmp = make()
co = json.loads((tmp / "config/company.json").read_text(encoding="utf-8")); co["profile"] = "custom"; co["company"] = "Pellmoor Payroll"
(tmp / "config/company.json").write_text(json.dumps(co), encoding="utf-8")
(tmp / "config/personal.local.json").unlink(missing_ok=True)
o = greet_in(tmp)
check("set-up copy, no name: NO GREETING first, then the one name line", len(o) == 2 and o[0].startswith("NO GREETING") and "set my name to <name> (/setup personal)" in o[1] and "demo name" in o[1], o)
sys.path.insert(0, str(ROOT / "scripts")); import setup_interview as _si
rc, out = hook(tmp, {"session_id": "n1"})
c = ctx(out)
check("set-up copy, no name: the hook injects the name line on the first message", rc == 0 and c.endswith("\n\n" + _si.NAME_LINE)
      and c.startswith("FIRST MESSAGE OF THIS SESSION (from the pack's greeting hook, not from the CSM).")
      and "Do not run `setup_interview.py greet` yourself" in c and "NO GREETING" not in c and "Pellmoor" not in c, out)
check("it is injected once: only the NAME_LINE constant appears, one time", c.count(_si.NAME_LINE) == 1, c)
rc, out = hook(tmp, {"session_id": "n1"})
check("the second message of the same session gets nothing", rc == 0 and out.strip() == "", out)
(tmp / "config/personal.local.json").write_text(json.dumps({"csm": {"name": "Ada Brook"}}), encoding="utf-8")
o = greet_in(tmp)
check("with a saved name only NO GREETING is printed", len(o) == 1 and o[0].startswith("NO GREETING"), o)
rc, out = hook(tmp, {"session_id": "n2"})
check("with a saved name the hook injects nothing", rc == 0 and out.strip() == "", out)
tq = make()
co = json.loads((tq / "config/company.json").read_text(encoding="utf-8")); co["profile"] = "quick_start"
(tq / "config/company.json").write_text(json.dumps(co), encoding="utf-8")
(tq / "config/personal.local.json").unlink(missing_ok=True)
rc, out = hook(tq, {"session_id": "q1"})
check("quick-start copy, no name: the name line is injected once", ctx(out).endswith(_si.NAME_LINE), out)
rc, out = hook(tq, {"session_id": "q1"})
check("quick-start copy: the second message of the session gets nothing", rc == 0 and out.strip() == "", out)
tmp = make(); (tmp / "config/personal.local.json").unlink(missing_ok=True)
o = greet_in(tmp)
check("the demo's greeting is not given the name line", o[0] == "GREET" and not any("set my name" in l for l in o), o)
rc, out = hook(tmp, {"session_id": "d1"})
c = ctx(out)
check("demo GREET from the hook is unchanged (three options, no name line)", "This copy still runs the demo" in c and all(f"  {n}. " in c for n in (1, 2, 3)) and "set my name" not in c, c)

cl = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
check("CLAUDE.md says the hook brings the greeting and that agents never greet", "greet_hook" in cl and "agent" in cl.split("## First message")[1].split("##")[0].lower(), "")

print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
