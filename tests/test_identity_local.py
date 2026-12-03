#!/usr/bin/env python3
"""WI-45: the address the safety guard trusts is per person. confirm_csm_email.py writes config/csm_identity.local.json (git-ignored),
the guard hook reads it before the tracked config/csm_identity.json, and agents can write it by no route (settings deny, path guard).
Run: python3 tests/test_identity_local.py   (throwaway copies; the repository and the real ~/.config are not written)"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[-300:]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

PERSON = Path(tempfile.mkdtemp()) / "person"
os.environ["CSM_PERSON_DIR"] = str(PERSON)
tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", ".claude", "plugin", "data/accounts"):
    if (ROOT / d).is_dir(): shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
(tmp / "state").mkdir()
(tmp / "config/csm_identity.local.json").unlink(missing_ok=True)
ENV = {**os.environ, "CLAUDE_PROJECT_DIR": str(tmp), "CSM_IGNORE_PERSONAL": "1"}
TRACKED, LOCAL = tmp / "config/csm_identity.json", tmp / "config/csm_identity.local.json"
tracked_before = TRACKED.read_bytes()

# 1. the guard hook prefers the per-person file
def hold_only(addr):
    perms = json.loads((tmp / "config/permissions.json").read_text(encoding="utf-8"))
    perms["profile"] = "test"; perms["capabilities"]["calendar.hold_self"] = "auto"
    (tmp / "config/permissions.json").write_text(json.dumps(perms), encoding="utf-8")
    r = subprocess.run([sys.executable, str(tmp / ".claude/hooks/guard.py")], input=json.dumps({"tool_name": "mcp__Google_Calendar__create_event", "tool_input": {"attendees": [addr]}}),
                       capture_output=True, text=True, env=ENV, cwd=tmp)
    return r.returncode
demo = json.loads(tracked_before)["email"]
check("with no personal file, the tracked (demo) address is the guard's fallback", hold_only(demo) == 0)
LOCAL.write_text(json.dumps({"email": "ada@pellmoor.example", "confirmed_at": "2026-12-03T00:00:00Z"}), encoding="utf-8")
check("with a personal file, the guard trusts its address", hold_only("ada@pellmoor.example") == 0)
check("with a personal file, the tracked demo address no longer counts as the CSM's own", hold_only(demo) == 2)
for copy in ("plugin/guards/hooks/guard.py", "plugin/guards/hooks/path_guard.py"):
    check(f"{copy} is still a byte-for-byte copy of the project hook", (ROOT / copy).read_bytes() == (ROOT / ".claude/hooks" / Path(copy).name).read_bytes())
sys.path.insert(0, str(ROOT / "scripts"))
import common
check("common.csm_identity reads the personal file first", common.csm_identity(tmp)["email"] == "ada@pellmoor.example" and common.identity_path(tmp) == LOCAL)
LOCAL.unlink()
check("common.csm_identity falls back to the tracked file", common.csm_identity(tmp)["email"] == demo)

# 2. no agent route writes it
deny = json.loads((ROOT / ".claude/settings.json").read_text(encoding="utf-8"))["permissions"]["deny"]
check("settings.json denies agent Edit and Write of config/csm_identity.local.json", "Edit(config/csm_identity.local.json)" in deny and "Write(config/csm_identity.local.json)" in deny)
def path_hook(call):
    r = subprocess.run([sys.executable, str(tmp / ".claude/hooks/path_guard.py")], input=json.dumps(call), capture_output=True, text=True, cwd=tmp, env=ENV)
    return r.returncode
check("the path guard refuses an agent's Write of the personal identity file", path_hook({"agent_type": "engagement-drafter", "agent_id": "a1", "tool_name": "Write", "tool_input": {"file_path": str(LOCAL), "content": "{}"}}) == 2)
check("the path guard refuses an agent's shell redirect into it", path_hook({"agent_type": "engagement-drafter", "agent_id": "a1", "tool_name": "Bash", "tool_input": {"command": "echo '{}' > config/csm_identity.local.json"}}) == 2)
ig = subprocess.run(["git", "check-ignore", "-q", "config/csm_identity.local.json"], cwd=ROOT).returncode
check("git ignores config/csm_identity.local.json, so it is never committed or shared with the team", ig == 0)

# 3. confirming writes the personal file only, and only for a person with the code
sys.path.insert(0, str(ROOT / "tests"))
import person_tty
seen = []
def py(*args):
    rc, out, s = person_tty.run([sys.executable, *map(str, args)], cwd=tmp, env=ENV); seen.append(s); return rc, out
r = subprocess.run([sys.executable, "scripts/confirm_csm_email.py", "ada@pellmoor.example"], cwd=tmp, capture_output=True, text=True, env=ENV, stdin=subprocess.DEVNULL, start_new_session=True)
check("without a terminal, nothing is confirmed", r.returncode != 0 and not LOCAL.exists(), r.stdout + r.stderr)
py("scripts/confirm_csm_email.py", "ada@pellmoor.example")
c = next((person_tty.code_in(t) for t in reversed(seen) if person_tty.code_in(t)), None)
rc, out = py("scripts/confirm_csm_email.py", "ada@pellmoor.example", "--code", c or "none")
check("a person with the one-time code confirms into the personal file", rc == 0 and json.loads(LOCAL.read_text(encoding="utf-8"))["email"] == "ada@pellmoor.example", out)
check("the tracked config/csm_identity.json is left exactly as it was", TRACKED.read_bytes() == tracked_before)

shutil.rmtree(tmp.parent, ignore_errors=True); shutil.rmtree(PERSON.parent, ignore_errors=True)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
