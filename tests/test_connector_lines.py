#!/usr/bin/env python3
"""A blocked unmapped read tells the person the exact line to add; set-up prints the lines for each chosen connector.
Nothing here lets an agent write config/permissions.json: scripts/connector_lines.py only prints.
Run: python3 tests/test_connector_lines.py"""
import json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

import connector_lines as CL
perms = json.loads((ROOT / "config/permissions.json").read_text(encoding="utf-8"))

def guard_msg(tool, allow=None):
    tmp = Path(tempfile.mkdtemp())
    for d in (".claude", "config", "scripts"): shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
    (tmp / "state").mkdir()
    p = json.loads((tmp / "config/permissions.json").read_text(encoding="utf-8"))
    if allow is not None: p["read_allowlist"] = allow
    (tmp / "config/permissions.json").write_text(json.dumps(p), encoding="utf-8")
    r = subprocess.run([sys.executable, str(tmp / ".claude/hooks/guard.py")], input=json.dumps({"tool_name": tool, "tool_input": {}}), capture_output=True, text=True)
    shutil.rmtree(tmp)
    return r.returncode, r.stderr

def lines_in(msg): return re.findall(r'"(\^[^"]+\$)"', msg)

# 1. the block message gives the exact pattern
code, msg = guard_msg("mcp__hubspot__search_companies")
ls = lines_in(msg)
check("an unmapped read is blocked and the message gives two anchored lines: that tool, and its whole server", code == 2 and len(ls) == 2, msg)
check("the first line matches that tool and no other tool", re.search(ls[0], "mcp__hubspot__search_companies") and not re.search(ls[0], "mcp__hubspot__search_companies_x") and not re.search(ls[0], "mcp__hubspot__get_company"), ls)
check("the second line matches the server's read tools and not its write tools", re.search(ls[1], "mcp__hubspot__get_company") and not re.search(ls[1], "mcp__other__get_company") and not re.search(ls[1], "mcp__hubspot__lookup_company"), ls)
check("the message says a person edits config/permissions.json and agents cannot, and to re-run", "config/permissions.json" in msg and "agents cannot edit" in msg and "re-run" in msg.lower(), msg)
check("a line from the message, once added to the allowlist, lets the tool run", all(guard_msg("mcp__hubspot__search_companies", allow=[l])[0] == 0 for l in ls))
check("the server line does not let a write tool run", guard_msg("mcp__hubspot__get_and_update_company", allow=[ls[1]])[0] == 2 and guard_msg("mcp__hubspot__update_company", allow=[ls[1]])[0] == 2)
code, msg = guard_msg("mcp__hubspot__create_note")
check("a write-like tool is told it cannot be allow-listed, to be mapped in tool_map, and no allowlist line is offered", code == 2 and "tool_map" in msg and "'create'" in msg and not lines_in(msg), msg)
code, msg = guard_msg("mcp__hubspot__lookup_company")
check("a tool with no read verb is told to be mapped in tool_map", code == 2 and "tool_map" in msg and not lines_in(msg), msg)
code, msg = guard_msg("mcp__we-ird.srv__get_x")
check("a server name with odd characters gives an escaped pattern that still matches it", code == 2 and all(re.search(l, "mcp__we-ird.srv__get_x") for l in lines_in(msg)) and not re.search(lines_in(msg)[0], "mcp__weXird.srv__get_x"), msg)
code, msg = guard_msg("mcp__hubspot__search_companies", allow=[])
check("an empty allowlist still blocks and still names the lines to add", code == 2 and len(lines_in(msg)) == 2, msg)

# 2. the helper script prints, and only prints
before = (ROOT / "config/permissions.json").read_bytes()
def run(*a):
    r = subprocess.run([sys.executable, str(ROOT / "scripts/connector_lines.py"), *a], capture_output=True, text=True); return r.returncode, r.stdout + r.stderr
rc, out = run("hubspot", "mcp__zendesk__get_ticket")
check("a server name gets its server line, a tool name its exact line", rc == 0 and '"^mcp__hubspot__(get|list|search|read|fetch|query)([-_A-Za-z0-9]*)$"' in out and '"^mcp__zendesk__get_ticket$"' in out, out)
check("the output tells the CSM that agents cannot edit the file and who pastes the lines", "Agents cannot edit that file" in out and "paste" in out, out)
rc, out = run("support", "telemetry")
check("a server the shipped allowlist already covers needs nothing", rc == 0 and out.count("nothing to add") == 2, out)
rc, out = run("gong")
check("a server whose tools are already in tool_map needs no allowlist line", "already in tool_map" in out and "^mcp__gong" not in out, out)
rc, out = run("mcp__hubspot__create_note")
check("a write tool is refused an allowlist line (exit 1) and pointed at tool_map", rc == 1 and "tool_map" in out and "^mcp__hubspot__create_note" not in out, out)
rc, out = run("bad server!")
check("a name that is neither a server nor a tool is refused", rc == 1 and "not a server name" in out, out)
rc, out = run("--stack", "hubspot")
check("--stack reads the servers a stack file lists under connectors.read", rc == 0 and "mcp__hubspot__" in out, out)
rc, out = run("hubspot", "hubspot")
check("a repeated server is printed once", out.count("add to") == 1, out)
check("running it changed no file", (ROOT / "config/permissions.json").read_bytes() == before)
src = (ROOT / "scripts/connector_lines.py").read_text(encoding="utf-8")
check("the script holds no code that writes a file", not re.search(r"write_text|write_bytes|open\([^)]*['\"][wa]", src))
ph = subprocess.run([sys.executable, str(ROOT / ".claude/hooks/path_guard.py")], input=json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(ROOT / "config/permissions.json")}, "cwd": str(ROOT), "agent_type": "risk-sentinel", "agent_id": "x"}), capture_output=True, text=True)
check("an agent still cannot write config/permissions.json (path guard blocks it; set-up only prints lines)", ph.returncode == 2 and "Write(config/permissions.json)" in (ROOT / ".claude/settings.json").read_text(encoding="utf-8"))

# 3. set-up prints the lines for the chosen connectors
tmp = Path(tempfile.mkdtemp()); inbox = tmp / "inbox"; shutil.copytree(ROOT / "data/inbox", inbox)
name = "zz-test-connector-lines"; sf = ROOT / "config/stacks" / f"{name}.json"
def setup(*extra):
    r = subprocess.run([sys.executable, "scripts/setup_stack.py", str(inbox), "--name", name, *extra], cwd=ROOT, capture_output=True, text=True); return r.returncode, r.stdout + r.stderr
try:
    rc, out = setup("--force")
    check("set-up on exports alone prints no connector block (nothing to add)", rc == 0 and "Connectors:" not in out, out[-300:])
    d = json.loads(sf.read_text(encoding="utf-8")); d["connectors"] = {"read": ["mcp__hubspot__* search and get tools", "mcp__support__* ticket reads"], "write": []}; sf.write_text(json.dumps(d), encoding="utf-8")
    rc, out = setup("--force")
    check("with connectors in the stack, set-up prints the exact line for each one that is still blocked, and none for one already allowed",
          rc == 0 and "Connectors:" in out and "^mcp__hubspot__(get|list|search|read|fetch|query)" in out and "^mcp__support__" not in out, out[-900:])
    check("the set-up lines say agents cannot edit the file", "Agents cannot edit" in out, out[-900:])
finally:
    sf.unlink(missing_ok=True); shutil.rmtree(tmp, ignore_errors=True)
# 4. /connect tells the agent to show the lines, and not to edit the file
cmd = (ROOT / ".claude/commands/connect.md").read_text(encoding="utf-8")
check("/connect runs connector_lines.py before the first connector read and shows it word for word", "scripts/connector_lines.py <server>" in cmd and "word for word" in cmd)
check("the command reference skill lists the command", "scripts/connector_lines.py" in (ROOT / ".claude/skills/command-reference/SKILL.md").read_text(encoding="utf-8"))
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
