#!/usr/bin/env python3
"""Error messages that say what to do: the shared require() and read_json_or_stop() helpers, STOPs instead of tracebacks in the
scripts the edge-case report named, the demo history's way out (history.py clear-demo), /why's case-insensitive match with
suggestions, the plugin-route advice of fetch_brief, and a check that every script which prints a STOP has a troubleshooting entry.
Run: python3 tests/test_errors.py   (works in throwaway copies; the repository is not written)"""
import json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)
def run(cwd, *a):
    env = {**os.environ, "CSM_IGNORE_PERSONAL": "1"}
    r = subprocess.run([sys.executable, *a], cwd=cwd, capture_output=True, text=True, timeout=300, env=env)
    return r.returncode, r.stdout + r.stderr
tmp = Path(tempfile.mkdtemp())

# 1. the shared helpers
import common
code, out = run(ROOT, "-c", "import sys; sys.path.insert(0,'scripts'); import common; common.require('state/nope.json', 'python3 scripts/ingest.py')")
check("require() stops and names the missing file and the command that makes it", code == 1 and "STOP: state/nope.json is missing" in out and "python3 scripts/ingest.py" in out and "Traceback" not in out, out[-300:])
bad = tmp / "broken.json"; bad.write_text('{"a": [1, 2', encoding="utf-8")
code, out = run(ROOT, "-c", f"import sys; sys.path.insert(0,'scripts'); import common; common.read_json_or_stop({str(bad)!r}, 'run the step again')")
check("read_json_or_stop() names the file, says it is not valid JSON with the line, and gives the way out", code == 1 and "not valid JSON (line 1, column" in out and "Way out: run the step again" in out and "Traceback" not in out, out[-300:])
good = tmp / "good.json"; good.write_text('{"ok": true}', encoding="utf-8")
check("read_json_or_stop() returns the data of a valid file", common.read_json_or_stop(good) == {"ok": True})

# 2. scripts that used to throw tracebacks now stop with a message
code, out = run(ROOT, "scripts/adoption_triggers.py", "--caps", str(tmp / "no-such-capabilities.json"))
check("adoption_triggers with no capabilities file stops, no traceback", code != 0 and "STOP:" in out and "Traceback" not in out and "ingest.py" in out, out[-300:])
req = tmp / "one.send_request.json"; req.write_text("{not json", encoding="utf-8")
code, out = run(ROOT, "scripts/send_checks.py", str(req))
check("send_checks on a corrupt request stops and names that file, no traceback", code != 0 and "STOP:" in out and str(req) in out and "Traceback" not in out, out[-300:])
code, out = run(ROOT, "scripts/render_deck.py", str(tmp / "missing.deck.json"))
check("render_deck on a missing deck stops and says what to do, no traceback", code != 0 and "STOP:" in out and "Traceback" not in out, out[-300:])
dated = tmp / "decks" / "no-date" / "x.deck.json"; dated.parent.mkdir(parents=True); dated.write_text("{}", encoding="utf-8")
code, out = run(ROOT, "scripts/render_deck.py", str(dated))
check("render_deck with no date folder names where the deck should be", code != 0 and "dated folder" in out and "decks/<run date>/" in out, out[-300:])

# 3. /why: any part of the name, any case, and suggestions when nothing matches
import why
accts = {"A-001": "Sandlewood Property Ltd", "A-002": "Quay Fire Protection", "A-003": "Quay Lines"}
check("/why matches any part of a name, ignoring case", why.find_account("SANDLEWOOD", accts) == ("A-001", None) and why.find_account("property", accts) == ("A-001", None))
check("/why reports a name that matches two accounts, without choosing one", why.find_account("quay", accts)[0] is None and "matches 2 accounts" in why.find_account("quay", accts)[1])
miss = why.find_account("Sandlewod Property", accts)[1]
check("/why suggests the closest name when nothing matches", "Did you mean 'Sandlewood Property Ltd'?" in miss, miss)
check("/why still matches an exact id", why.find_account("a-003", accts) == ("A-003", None))

# 4. demo history: the STOP names its way out, and clear-demo does it in a throwaway copy
cp = tmp / "copy"
shutil.copytree(ROOT, cp, ignore=shutil.ignore_patterns(".git", "worktrees", "__pycache__", "outbox", "site"))
hist = cp / "data/history"; hist.mkdir(parents=True, exist_ok=True)
(hist / "manifest.json").write_text(json.dumps({"profile": "dummy"}), encoding="utf-8")
code, out = run(cp, "scripts/history.py", "clear-demo")
moved = list((cp / "data").glob("history.demo-*"))
check("history clear-demo moves the demo's store aside and keeps it", code == 0 and not hist.exists() and len(moved) == 1, out[-300:])
(cp / "data/history").mkdir(); (cp / "data/history/manifest.json").write_text(json.dumps({"profile": "acme-real"}), encoding="utf-8")
code, out = run(cp, "scripts/history.py", "clear-demo")
check("history clear-demo refuses to move a store that is not the demo's", code != 0 and "REFUSED" in out and (cp / "data/history/manifest.json").is_file(), out[-200:])
hs_src = (ROOT / "scripts/history_store.py").read_text(encoding="utf-8")
check("the history STOP for the demo names clear-demo as the way out", "history.py clear-demo" in hs_src and "holds the demo's history" in hs_src)

# 5. fetch_brief: a plugin install (no git history) is never told to git fetch
code, out = run(cp, "scripts/fetch_brief.py")
if (cp / ".git").exists(): print("SKIP  plugin route (the copy has git)")
check("fetch_brief in a folder with no git history does not tell the CSM to git fetch", "git fetch" not in out, out[-300:])
if "NOT CONNECTED" in out: check("fetch_brief explains the plugin route when it is not connected", "installed as a plugin" in out and "data/inbox/brief/week.json" in out, out[-300:])

# 5b. api_pull and feedback_text: ordinary bad input is a STOP line with the way out, never a traceback, and nothing is changed
for nm, args in [("api_pull, a missing source file", ("scripts/api_pull.py", str(tmp / "nope.json"))),
                 ("api_pull, a corrupt source file", ("scripts/api_pull.py", str(bad))),
                 ("api_pull, a source that is a list", ("scripts/api_pull.py", str(tmp / "list.json"))),
                 ("api_pull, a source with no url", ("scripts/api_pull.py", str(tmp / "nourl.json"))),
                 ("feedback_text, a file it cannot read", ("scripts/feedback_text.py", "--file", str(tmp / "nope.txt"))),
                 ("feedback_text, a proposal that is a JSON list", ("scripts/feedback_text.py", "--interpret", "Hinoki is red", "--json", "[1]")),
                 ("feedback_text, an unknown proposal number", ("scripts/feedback_text.py", "--confirm", "999"))]:
    (tmp / "list.json").write_text("[1]", encoding="utf-8"); (tmp / "nourl.json").write_text('{"name": "x"}', encoding="utf-8")
    code, out = run(cp, *args)
    check(f"{nm}: a plain STOP or NOT RECORDED line, no traceback", code != 0 and ("STOP:" in out or "NOT RECORDED:" in out) and "Traceback" not in out, out[-300:])
code, out = run(cp, "scripts/api_pull.py", str(bad))
check("api_pull on a corrupt source names the file, the line and the way out", "not valid JSON (line 1" in out and "Way out:" in out and "has not been changed" in out, out[-300:])
(cp / "data/accounts").mkdir(parents=True, exist_ok=True); (cp / "data/accounts/zz-broken.json").write_text("{oops", encoding="utf-8")
code, out = run(cp, "scripts/feedback_text.py", "Hinoki is red", "--dry")
check("feedback_text with a damaged account record STOPs naming it, no traceback", code != 0 and "STOP:" in out and "zz-broken.json" in out and "Traceback" not in out, out[-300:])
(cp / "data/accounts/zz-broken.json").unlink()
code, out = run(cp, "scripts/api_pull.py")
check("api_pull with no arguments prints its usage and nothing else happens", code != 0 and "usage" in out.lower() and "Traceback" not in out, out[-200:])

# 6. every script that prints a STOP is named in the troubleshooting skill
ts = (ROOT / ".claude/skills/troubleshooting/SKILL.md").read_text(encoding="utf-8")
stoppers = sorted(p.name for p in (ROOT / "scripts").glob("*.py") if re.search(r"STOP", p.read_text(encoding="utf-8")))
missing = [n for n in stoppers if n not in ts]
check(f"every script with a STOP ({len(stoppers)}) has a troubleshooting entry", not missing, ", ".join(missing))

shutil.rmtree(tmp, ignore_errors=True)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
