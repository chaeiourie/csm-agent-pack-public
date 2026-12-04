#!/usr/bin/env python3
"""Run without pausing, bill at the end: run_profile.py confirm, scan_plan.py --gate under each mode, run_cost.py bill, the command files and docs.
Run: python3 tests/test_bill_at_end.py   (throwaway copies; writes nothing in the repository)
"""
import json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))

tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "schemas", "playbooks", "data/inbox"): shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
(tmp / "state").mkdir()
for f in (tmp / "config").glob("*.local.json"): f.unlink()
def run(*args, env=None):
    e = {k: v for k, v in os.environ.items() if k not in ("CSM_IGNORE_PERSONAL", "CSM_RUN_PROFILE", "CSM_UNATTENDED", "CLAUDE_CODE_ENTRYPOINT")}; e.update(env or {})
    r = subprocess.run([sys.executable, *args], cwd=tmp, capture_output=True, text=True, env=e); return r.returncode, r.stdout + r.stderr
def read(rel): return (ROOT / rel).read_text(encoding="utf-8")
local = tmp / "config/run_profile.local.json"
GATE = ("scripts/scan_plan.py", "--gate", "--accounts", "50", "--white-glove", "5")

# the saved choice
rc, out = run("scripts/run_profile.py", "confirm"); check("no argument shows the default: ask", rc == 0 and "ask the cost question first" in out, out)
rc, out = run("scripts/run_profile.py", "confirm", "bill-at-end")
check("bill-at-end is refused without a cap, with a plain message naming /profile", rc != 0 and "needs a spending cap" in out and "/profile" in out and not local.exists(), out)
rc, out = run(*GATE); check("with no cap the gate asks, and offers the option", rc == 0 and "Run it?" in out and "don't ask again" in out and "Running now" not in out, out)
run("scripts/run_profile.py", "cap", "--usd", "10")
rc, out = run("scripts/run_profile.py", "confirm", "bill-at-end")
check("bill-at-end is accepted once a cap is set, and saved in the local file", rc == 0 and json.loads(local.read_text(encoding="utf-8"))["confirm"] == "bill-at-end", out)
rc, out = run("scripts/run_profile.py", "confirm"); check("the setting reads back", "without asking" in out and "bill at the end" in out, out)
rc, out = run("scripts/run_profile.py", "show"); check("/profile (show) lists it", "Before a scan: run without asking" in out, out)
rc, out = run("scripts/run_profile.py", "confirm", "sometimes"); check("an unknown value is refused", rc != 0 and "ask or bill-at-end" in out)
check("the cap is kept beside the setting", json.loads(local.read_text(encoding="utf-8"))["cap"] == {"max_usd": 10.0})

# the gate under each mode
rc, out = run(*GATE); out = " ".join(out.split())      # the printer wraps long lines
check("bill-at-end: cost lines still print, the question does not, the run-now line does",
      rc == 0 and "Cost of one scan" in out and "Cost of a week" in out and "Run it?" not in out and "Running now without asking (you chose: bill at the end; cap max_usd 10.0)." in out
      and "The bill comes when the run finishes. To be asked again: /profile confirm ask." in out, out)
run("scripts/pause.py", "pause"); rc, out = run(*GATE)
check("bill-at-end: a pause still stops the scan", rc == 2 and out.startswith("STOP") and "Running now" not in out, out); run("scripts/pause.py", "resume")
(tmp / "state/KILL_SWITCH").write_text("x", encoding="utf-8"); rc, out = run(*GATE)
check("bill-at-end: the kill switch still stops the scan", rc == 2 and out.startswith("STOP") and "Running now" not in out, out); (tmp / "state/KILL_SWITCH").unlink()
run("scripts/run_profile.py", "cap", "--clear"); rc, out = run(*GATE)
check("clearing the cap puts the question back", rc == 0 and "Run it?" in out and "Running now" not in out, out)
check("clearing the cap also resets the saved choice to ask", json.loads(local.read_text(encoding="utf-8")).get("confirm") == "ask")
local.write_text(json.dumps({"confirm": "bill-at-end"}), encoding="utf-8"); rc, out = run(*GATE)
check("a hand-edited bill-at-end with no cap falls back to asking and says why", rc == 0 and "Run it?" in out and "no spending cap is set" in out, out)
run("scripts/run_profile.py", "cap", "--usd", "10"); run("scripts/run_profile.py", "confirm", "ask"); rc, out = run(*GATE)
check("confirm ask: the question again, with the option", rc == 0 and re.search(r"Run it\? \(about \d+ to \d+ agent calls, about \$[\d.,]+ to \$[\d.,]+ estimated, about \d+ to \d+ minutes\)", out) and "yes, and don't ask again" in out and "Running now" not in out, out)

# the bill
day = "2026-12-04"
rc, out = run("scripts/run_cost.py", "bill", "--day", day); check("bill with nothing recorded says not available", rc == 0 and "not available" in out and "$" not in out, out)
run("scripts/run_cost.py", "record", "--agent", "risk-sentinel", "--model", "sonnet", "--tokens", "30000", "--seconds", "60", "--day", day)
run("scripts/run_cost.py", "record", "--agent", "expansion-scout", "--model", "sonnet", "--tokens", "20000", "--seconds", "30", "--day", day)
run("scripts/run_cost.py", "record", "--agent", "briefing-writer", "--model", "sonnet", "--tokens", "9000", "--seconds", "10", "--day", day, "--run", "weekly")
run("scripts/run_profile.py", "cap", "--clear")
rc, out = run("scripts/run_cost.py", "bill", "--day", day, "--run", "daily")
prices = json.loads(read("config/run_prices.json"))
check("bill: this run's calls, tokens, minutes and dollars, dollars marked estimated with the price date",
      rc == 0 and "2 agent calls" in out and "50,000 tokens" in out and "1.5 minutes" in out and "about $0.15 to $0.45 (estimated" in out and prices["taken_on"] in out, out)
check("bill: the weekly row is kept out of the daily bill", "59,000" not in out)
check("bill: shows the cap line", "Cap: none set." in out, out)
run("scripts/run_profile.py", "cap", "--calls", "2"); rc, out = run("scripts/run_cost.py", "bill", "--day", day, "--run", "daily")
check("bill: says when the cap was reached", "REACHED" in out, out)
run("scripts/run_profile.py", "cap", "--calls", "50"); rc, out = run("scripts/run_cost.py", "bill", "--day", day, "--run", "daily")
check("bill: says the cap was not reached", "not reached" in out, out)
rc, out = run("scripts/run_cost.py", "bill", "--day", day, "--run", "weekly"); check("bill --run weekly counts only the weekly call", "1 agent call" in out and "9,000 tokens" in out, out)
check("the bill reuses summary and the preview's helpers rather than its own maths", "scan_plan.money" in read("scripts/run_cost.py") and "summary(day, run)" in read("scripts/run_cost.py"))

# command files and docs
cmd = {n: read(f".claude/commands/{n}.md") for n in ("scan", "daily-scan", "weekly-plan", "renewal-review", "profile")}
check("daily, weekly and renewal command files end with the bill", "run_cost.py bill --run daily" in cmd["daily-scan"] and "run_cost.py bill --run weekly" in cmd["weekly-plan"] and "run_cost.py bill" in cmd["renewal-review"])
check("daily and weekly tell the assistant to go on without waiting, and what to run on 'don't ask again'", all("Running now without asking" in cmd[n] and "confirm bill-at-end" in cmd[n] and "do not wait" in cmd[n] for n in ("daily-scan", "weekly-plan")))
check("scan.md and profile.md describe the option", "don't ask again" in cmd["scan"] and "confirm bill-at-end" in cmd["profile"] and "never set it for them" in cmd["profile"])
ref = read(".claude/skills/command-reference/SKILL.md")
check("the command reference lists confirm and bill", "run_profile.py confirm [ask|bill-at-end]" in ref and "run_cost.py bill" in ref)
check("the update note and the cost caveat mention it", "don't ask again" in read("docs/UPDATES.md") and "bill-at-end" in read("CAVEATS.md"))
check("CLAUDE.md did not grow past its ceiling", len(read("CLAUDE.md").encode("utf-8")) <= 6500)
print(f"\n{'all passed' if not fails else f'{fails} failed'}")
sys.exit(1 if fails else 0)
