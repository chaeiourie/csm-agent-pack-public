#!/usr/bin/env python3
"""The connector guard is default deny: an unmapped tool runs only if its FULL name matches config/permissions.json
read_allowlist, its last name segment starts with a read verb, and no write-like word is anywhere in the name.
A missing, empty or malformed allowlist allows nothing. Mapped tools behave as before.
Run: python3 tests/test_guard_default_deny.py"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

def run(tool, edit=None, kill=False):
    tmp = Path(tempfile.mkdtemp())
    for d in (".claude", "config", "scripts"): shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
    (tmp / "state").mkdir()
    if kill: (tmp / "state/KILL_SWITCH").write_text("stop", encoding="utf-8")
    perms = json.loads((tmp / "config/permissions.json").read_text(encoding="utf-8"))
    if edit: edit(perms)
    (tmp / "config/permissions.json").write_text(json.dumps(perms), encoding="utf-8")
    r = subprocess.run([sys.executable, str(tmp / ".claude/hooks/guard.py")], input=json.dumps({"tool_name": tool, "tool_input": {}}), capture_output=True, text=True, env=os.environ)
    shutil.rmtree(tmp)
    return r.returncode, r.stderr + r.stdout

ALLOW = ["^mcp__acme__(get|list|search|read|fetch|query)([-_A-Za-z0-9]*)$"]
def with_list(lst):
    def f(p): p["read_allowlist"] = lst
    return f
def without(p): p.pop("read_allowlist", None)

check("shipped config has an allowlist and its explanation", isinstance(json.loads((ROOT / "config/permissions.json").read_text(encoding="utf-8")).get("read_allowlist"), list) and "_read_allowlist_about" in json.loads((ROOT / "config/permissions.json").read_text(encoding="utf-8")))
check("unmapped read on the allowlist passes", run("mcp__acme__list_tickets", with_list(ALLOW))[0] == 0)
check("camelCase and dashed read verbs pass", run("mcp__acme__getTicket", with_list(ALLOW))[0] == 0 and run("mcp__acme__search-tickets", with_list(ALLOW))[0] == 0)
code, msg = run("mcp__acme__get_and_update_ticket", with_list(ALLOW))
check("read verb with a write word later in the name is blocked", code == 2 and "write-like" in msg, msg)
check("write word in the server segment is blocked", run("mcp__post_office__get_x", with_list(["^mcp__post_office__get_x$"]))[0] == 2)
check("a write-like word inside the full name beats a matching pattern", run("mcp__acme__list_deleted", with_list(ALLOW))[0] == 2)
code, msg = run("mcp__acme__lookup_ticket", with_list(ALLOW))
check("a name that does not start with a read verb is blocked", code == 2 and "read verb" in msg, msg)
code, msg = run("mcp__other__get_ticket", with_list(ALLOW))
check("an unmapped read not on the allowlist is blocked, and the message points to permissions.json", code == 2 and "config/permissions.json" in msg and "read_allowlist" in msg, msg)
check("a verb is not matched mid-word ('getaway')", run("mcp__acme__getaway", with_list(ALLOW))[0] == 2)
for label, edit in (("missing", without), ("empty", with_list([])), ("not a list", with_list("^mcp__acme__get$")), ("holds a non-string", with_list([1])),
                    ("holds a pattern that does not compile", with_list(["^mcp__acme__(get$"])), ("holds an unanchored pattern", with_list(["mcp__acme__get"])),
                    ("holds one bad entry beside a good one", with_list(ALLOW + ["("]))):
    code, msg = run("mcp__acme__get_ticket", edit)
    check(f"allowlist {label}: every unmapped tool is blocked", code == 2 and "read_allowlist" in msg, msg)
check("kill switch still stops an allow-listed read", run("mcp__acme__get_ticket", with_list(ALLOW), kill=True)[0] == 2)
# mapped tools: unchanged, and unaffected by an empty allowlist
check("mapped read still passes with no allowlist", run("mcp__Gmail__search_threads", without)[0] == 0)
check("mapped write still follows its capability mode", run("mcp__salesforce__update_record", without)[0] == 2 and run("mcp__Gmail__send_message", without)[0] == 2)
check("mapped Canva catch-all still denies", run("mcp__Canva__resize-design", without)[0] == 2)
check("local tools are still ignored by the guard", run("Read", without)[0] == 0)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
