#!/usr/bin/env python3
"""Hook-health gate (29 Nov 2026): the path guard leaves a time stamp; scripts/guard_proof.py reads it; the scribe of a real run refuses to write
without a fresh one; guard_check.py says when `python3` is missing for the hooks.
Run: python3 tests/test_guard_proof.py   (works in throwaway copies; the repository is not written)"""
import json, os, shutil, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "playbooks", "schemas", "data/accounts", "data/metrics", "data/inbox", "signals", "evals/runs", ".claude"):
    shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
(tmp / "state").mkdir()
for f in ("capabilities.json", "capabilities.md"): shutil.copy(ROOT / "state" / f, tmp / "state" / f)
for d in ("risk", "health"):
    if (ROOT / "state" / d).is_dir(): shutil.copytree(ROOT / "state" / d, tmp / "state" / d)
HB = tmp / "state/guard_heartbeat.json"
GENUINE = {"hook_event_name": "PreToolUse", "session_id": "test-session", "transcript_path": "/tmp/test-session.jsonl"}   # what Claude Code sends (WI-15: only this stamps)
def hook(call, genuine=True):
    call = {**GENUINE, **call} if genuine else call
    r = subprocess.run([sys.executable, str(tmp / ".claude/hooks/path_guard.py")], input=json.dumps(call), capture_output=True, text=True, cwd=tmp, env={**os.environ, "CLAUDE_PROJECT_DIR": str(tmp)})
    return r.returncode, r.stderr
def py(*args, cwd=tmp):
    r = subprocess.run([sys.executable, *args], cwd=cwd, capture_output=True, text=True); return r.returncode, r.stdout + r.stderr

# 1. the hook leaves a stamp
check("no stamp before any hook ran", not HB.exists())
rc, _ = hook({"tool_name": "Bash", "tool_input": {"command": "echo SECRET-CUSTOMER-TEXT"}, "cwd": str(tmp)})
st = json.loads(HB.read_text(encoding="utf-8")) if HB.exists() else {}
check("a main-session Bash call leaves a stamp and is still allowed", rc == 0 and st.get("hook") == "path_guard" and st.get("epoch"), str(st))
check("the stamp holds the time only: no command, path or customer text", set(st) == {"hook", "epoch", "at"} and "SECRET" not in HB.read_text(encoding="utf-8"))
first = st.get("epoch")
hook({"tool_name": "Bash", "tool_input": {"command": "ls"}, "cwd": str(tmp)})
check("a second call within 20 seconds does not rewrite the file", json.loads(HB.read_text(encoding="utf-8")).get("epoch") == first)
HB.write_text(json.dumps({"hook": "path_guard", "epoch": time.time() - 60, "at": "x"}), encoding="utf-8")
hook({"tool_name": "Write", "tool_input": {"file_path": str(tmp / "drafts/a.md")}, "cwd": str(tmp), "agent_type": "engagement-drafter", "agent_id": "z"})
check("an agent's allowed call refreshes it", json.loads(HB.read_text(encoding="utf-8")).get("epoch") > time.time() - 30)
HB.write_text(json.dumps({"hook": "path_guard", "epoch": time.time() - 60, "at": "x"}), encoding="utf-8")
rc, msg = hook({"tool_name": "Write", "tool_input": {"file_path": str(tmp / "config/x.json")}, "cwd": str(tmp), "agent_type": "risk-sentinel", "agent_id": "z"})
check("a blocked call also refreshes it, and is still blocked", rc == 2 and json.loads(HB.read_text(encoding="utf-8")).get("epoch") > time.time() - 30)
# WI-15 (UAT EC Top 2): hand-run hook input never stamps, and a stamp that is not a real time is refused
HB.unlink(missing_ok=True)
rc, _ = hook({"tool_name": "Bash", "tool_input": {"command": "ls"}, "cwd": str(tmp)}, genuine=False)
check("JSON piped in by hand (no session id, no transcript, no event name) is checked but leaves no stamp", rc == 0 and not HB.exists())
for missing in ("session_id", "transcript_path", "hook_event_name"):
    rc, _ = hook({**{k: v for k, v in GENUINE.items() if k != missing}, "tool_name": "Bash", "tool_input": {"command": "ls"}, "cwd": str(tmp)}, genuine=False)
    check(f"hook input without {missing} leaves no stamp", not HB.exists())
rc, _ = hook({"tool_name": "Bash", "tool_input": {"command": "ls"}, "cwd": str(tmp), "session_id": "  "})
check("a blank session id leaves no stamp", not HB.exists())
HB.unlink(missing_ok=True); (tmp / "state").rename(tmp / "state.off"); (tmp / "state").write_text("a file where the folder should be", encoding="utf-8")
rc, _ = hook({"tool_name": "Bash", "tool_input": {"command": "ls"}, "cwd": str(tmp)})
check("when the stamp cannot be written the hook still allows an allowed call (it never blocks on its own bookkeeping)", rc == 0)
(tmp / "state").unlink(); (tmp / "state.off").rename(tmp / "state")
rc, _ = hook({"tool_name": "Write", "tool_input": {"file_path": str(tmp / "state/guard_heartbeat.json")}, "cwd": str(tmp), "agent_type": "systems-scribe", "agent_id": "z"})
check("an agent may not write the stamp itself", rc == 2)
rc, _ = hook({"tool_name": "Bash", "tool_input": {"command": "echo {} > state/guard_heartbeat.json"}, "cwd": str(tmp), "agent_type": "systems-scribe", "agent_id": "z"})
check("nor redirect into it in the shell", rc == 2)

# 2. guard_proof reads it
sys.path.insert(0, str(tmp / "scripts"))
os.chdir(tmp); import guard_proof
HB.unlink(missing_ok=True)
check("missing stamp: a reason", "does not exist" in (guard_proof.problem() or ""))
HB.write_text("not json", encoding="utf-8"); check("unreadable stamp: a reason", "cannot be read" in (guard_proof.problem() or ""))
HB.write_text(json.dumps({"epoch": time.time() - 3600}), encoding="utf-8"); check("an hour old: a reason with the age", "60 minutes ago" in (guard_proof.problem() or ""), str(guard_proof.problem()))
HB.write_text(json.dumps({"epoch": time.time() + 3600}), encoding="utf-8"); check("dated in the future: a reason", "future" in (guard_proof.problem() or ""))
HB.write_text(json.dumps({"epoch": time.time() - 30}), encoding="utf-8"); check("30 seconds old: fine", guard_proof.problem() is None)
for bad in ('"nan"', '"NaN"', '"inf"', '"-inf"', 'NaN', 'Infinity'):
    HB.write_text('{"hook": "path_guard", "epoch": %s}' % bad, encoding="utf-8")
    check(f"an epoch of {bad} is refused (not a finite number)", "not a finite number" in (guard_proof.problem() or "") or "cannot be read" in (guard_proof.problem() or ""), str(guard_proof.problem()))
HB.write_text(json.dumps({"epoch": time.time() - 30}), encoding="utf-8")
check("the message says what to run and what to install", all(w in guard_proof.stop_message("x") for w in ("guard_check.py", "plugin", "Nothing was written")))
rc, out = py("scripts/guard_proof.py"); check("the command exits 0 with a fresh stamp", rc == 0 and out.startswith("OK"), out)
HB.write_text(json.dumps({"epoch": time.time() - 3600}), encoding="utf-8"); rc, out = py("scripts/guard_proof.py"); check("and exits 1 with STOP when stale", rc == 1 and out.startswith("STOP"), out)

# 3. the scribe of a real run needs it
day = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["today_override"]
rc, out = py("scripts/run_cost.py", "record", "--agent", "risk-sentinel", "--model", "m", "--tokens", "1000", "--seconds", "10")
py("scripts/rank_actions.py")
rc, out = py("scripts/scribe.py", "--dry")
check("the demo profile: the scribe needs no stamp (fictional data never leaves the repository)", "guards have not shown" not in out, out[-300:])
rc, out = py("scripts/scribe.py")
check("the demo profile, a full run: no guard stop either", "guards have not shown" not in out, out[-300:])
for f, key, val in (("config/company.json", "profile", "live"), ("config/permissions.json", "profile", "live")):
    d = json.loads((tmp / f).read_text(encoding="utf-8")); d[key] = val; (tmp / f).write_text(json.dumps(d), encoding="utf-8")
HB.unlink(missing_ok=True)
rc, out = py("scripts/scribe.py")
check("a real profile with no stamp: the scribe stops and writes nothing", rc != 0 and "STOP: the guards have not shown they are running" in out and "Nothing was written" in out, out[-400:])
before = sorted(p.name for p in (tmp / "state").rglob("*") if p.is_file())
rc, out = py("scripts/scribe.py", "--plan"); check("--plan is allowed without a stamp (it writes nothing)", "guards have not shown" not in out, out[-300:])
rc, out = py("scripts/scribe.py", "--dry"); check("--dry is allowed without a stamp", "guards have not shown" not in out, out[-300:])
HB.write_text(json.dumps({"epoch": time.time() - 30}), encoding="utf-8")
rc, out = py("scripts/scribe.py")
check("a real profile with a fresh stamp: the guard stop does not appear", "guards have not shown" not in out, out[-400:])

# 4. guard_check
HB.unlink(missing_ok=True)
rc, out = py("scripts/guard_check.py")
check("guard_check's canned hook calls do not stamp the heartbeat (it opened the scribe's gate: UAT EC Top 2)", not HB.exists())
rc2, out2 = py("scripts/guard_proof.py"); check("so guard_proof still says STOP after guard_check", rc2 == 1 and out2.startswith("STOP"), out2)
check("guard_check reports the stamp state in plain words", "NOTE:" in out and "guard hook" in out, out[-400:])
import guard_check
settings = json.loads((tmp / ".claude/settings.json").read_text(encoding="utf-8"))
real_which = shutil.which
shutil.which = lambda n, *a, **k: None
try: missing = guard_check.command_findings(settings)
finally: shutil.which = real_which
check("guard_check: no python3 on the path is a NOT ACTIVE finding that says what to install", len(missing) == 1 and "python3" in missing[0] and "python.org" in missing[0], str(missing))
shutil.which = lambda n, *a, **k: "/usr/bin/python3"
try: found = guard_check.command_findings(settings)
finally: shutil.which = real_which
check("guard_check: with python3 found there is no such finding", found == [])
shutil.rmtree(tmp.parent)
print(f"\n{len(fails)} failed" if fails else "\nall passed"); sys.exit(1 if fails else 0)
