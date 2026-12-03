#!/usr/bin/env python3
"""Agents run without stalling on permission prompts (WI-13).
1. No agent, command or skill file shows an example Bash command the allow list (Bash(python3 scripts/*)) would not pass: no shell
   tools (cd, cat, head, ls, echo, grep ...), no pipe into a shell tool, no ; && || chain, no heredoc or -c Python, no redirect.
2. Every agent with Bash carries the short Tools rule once; the orchestrators (/start, /daily-scan, /scan) run the analysts in the
   foreground and check each one wrote its file with review_check.py.
3. The scripts the agents used to improvise: account_records.py (one account in one read), append_rows.py (add rows, validate,
   put back on failure, refuse other kinds and paths), review_check.py (DONE / PARTIAL / NOT RUN, recorded and shown on the board).
4. doctor.py says whether .claude/settings.json allows Bash(python3 scripts/*).
Run: python3 tests/test_agent_bash.py   (scripts run in a throwaway copy; the repository is not written)
"""
import json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))

# 1. example command shapes ---------------------------------------------------------------------------------------------------
SHELL = r"(?:cd|cat|head|tail|ls|echo|grep|rg|find|sed|awk|wc|sort|jq|xargs|tee|bash|sh|printf|mkdir|cp|mv|rm)"
def bad_shape(cmd):
    """Why this example command would not pass Bash(python3 scripts/*) as one call, or None. <...> and [...] are placeholders."""
    s = cmd.strip(); s2 = s
    while True:      # nested placeholders such as <drafts/<day>/<id>.md> collapse from the inside out
        n2 = re.sub(r"<[^<>]*>|\[[^\[\]]*\]", "X", s2)
        if n2 == s2: break
        s2 = n2
    if re.match(SHELL + r"\s", s) or re.match(r"(for \w+ in|while) ", s): return "a shell tool"
    if not re.match(r"python3?\s", s): return None
    if re.search(r"\|\s*(" + SHELL + r"|python3?)\b", s2): return "a pipe"
    if re.search(r";\s*(python3?|" + SHELL + r")\b|&&|\|\|", s2): return "a chain"
    if re.search(r"<<|\bpython3? -c\b|\bpython3? -\s", s2): return "heredoc or -c Python"
    if re.search(r"(?<![<\-])>\s*\S", s2): return "a redirect"
    return None
for good in ("python3 scripts/today.py", "python3 scripts/llm_read.py plan | show --account <id>", "python3 scripts/record_decision.py <t> <sent_unchanged|discarded>"):
    check(f"the shape check passes a plain script call: {good}", bad_shape(good) is None, bad_shape(good))
for bad in ("python3 scripts/today.py | head", "cd /tmp", "cat data/accounts/x.json", "python3 scripts/a.py ; python3 scripts/b.py", "python3 scripts/a.py && ls",
            "python3 - <<'E'", "python3 -c 'print(1)'", "python3 scripts/a.py > out.txt"):
    check(f"the shape check catches: {bad}", bad_shape(bad) is not None)
files = sorted((ROOT / ".claude/agents").glob("*.md")) + sorted((ROOT / ".claude/commands").glob("*.md")) + sorted((ROOT / ".claude/skills").glob("*/SKILL.md"))
found = []
for f in files:
    for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
        if re.search(r"\b[Nn]ever\b", line): continue      # a line that forbids a shell tool names it; that is not an example to run
        spans = re.findall(r"`([^`]+)`", line) + [m.group(1) for m in [re.match(r"\s*(python3? .*)$", line)] if m]
        found += [f"{f.relative_to(ROOT)}:{i}: {why}: {s[:80]}" for s in spans for why in [bad_shape(s)] if why]
check(f"no example command in {len(files)} agent, command and skill files breaks the one-script-per-call rule", not found, "; ".join(found[:8]))

# 2. the rule in each agent, the orchestrators ---------------------------------------------------------------------------------
for f in sorted((ROOT / ".claude/agents").glob("*.md")):
    t = f.read_text(encoding="utf-8"); tools = re.search(r"^tools:(.*)$", t, re.M).group(1)
    if "Bash" not in tools: continue
    check(f"{f.stem}: one Tools rule (only python3 scripts/<name>.py, one per call; no cd, pipe, cat, heredoc)",
          t.count("# Tools\n") == 1 and "one script per call" in t and "heredoc" in t and "If a command is refused" in t)
for a in ("adoption-monitor", "risk-sentinel", "expansion-scout"):
    t = (ROOT / f".claude/agents/{a}.md").read_text(encoding="utf-8")
    check(f"{a}: names account_records.py and append_rows.py instead of shell loops", "account_records.py" in t and "append_rows.py" in t)
for c in ("start", "daily-scan", "scan"):
    t = (ROOT / f".claude/commands/{c}.md").read_text(encoding="utf-8")
    check(f"/{c}: analysts in the foreground and review_check.py after each", "foreground" in t and "review_check.py" in t and "review not run" in t)
check("the command-reference skill documents the allow list for unattended runs", "## Unattended runs" in (ROOT / ".claude/skills/command-reference/SKILL.md").read_text(encoding="utf-8"))

# 3. the scripts, in a throwaway copy ------------------------------------------------------------------------------------------
tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "schemas", "signals", "data/inbox", "playbooks"):
    shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
(tmp / ".claude").mkdir(); shutil.copy(ROOT / ".claude/settings.json", tmp / ".claude/settings.json")
def run(*args):
    r = subprocess.run([sys.executable, *args], cwd=tmp, capture_output=True, text=True); return r.returncode, r.stdout + r.stderr
for step in (["scripts/ingest.py"], ["scripts/compute_metrics.py"], ["scripts/adoption_triggers.py", "--force"]):
    rc, out = run(*step); check("set-up step runs: " + step[0], rc == 0, out[-300:])
D = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["today_override"]
cands = [json.loads(l) for l in (tmp / f"signals/adoption/{D}.candidates.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
aid = cands[0]["account_id"]; other = next(c["account_id"] for c in cands if c["account_id"] != aid)

rc, out = run("scripts/account_records.py", "--account", aid, "--kind", "adoption")
check("account_records.py: one account's notes, record, metrics and candidates in one read",
      rc == 0 and out.index("CSM notes") < out.index("Account record") and "Metrics" in out and f'"account_id": "{aid}"' in out, out[:300])
check("account_records.py: never prints another account's rows", other not in out)
rc, out = run("scripts/account_records.py", "--account", "../config/company")
check("account_records.py: refuses an id that is not an account file", rc == 1 and "STOP" in out, out)

day_file = tmp / f"signals/adoption/{D}.jsonl"
if day_file.exists(): day_file.unlink()
(tmp / "state/scratch").mkdir(parents=True, exist_ok=True)
row = {**cands[0], "status": "confirmed"}
for k in ("tier", "decision", "settled_by"): row.pop(k, None)
(tmp / "state/scratch/rows.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
rc, out = run("scripts/review_check.py", "adoption", "--reason", "a command was denied")
check("review_check.py: no reviewed file is NOT RUN, exit 1, recorded with the reason", rc == 1 and out.startswith("NOT RUN")
      and json.loads((tmp / f"state/review_gaps/{D}.json").read_text(encoding="utf-8"))["adoption"]["reason"] == "a command was denied", out)
sys.path.insert(0, str(tmp / "scripts")); os.chdir(tmp)
import importlib; rcmod = importlib.import_module("review_check")
check("review_check.py: the board line says 'Review not run' and the reason", any("Review not run" in l and "a command was denied" in l for l in rcmod.board_lines(D)))
rc, out = run("scripts/append_rows.py", f"signals/adoption/{D}.jsonl", "state/scratch/rows.jsonl")
check("append_rows.py: adds the rows and validates the file", rc == 0 and "valid" in out and day_file.is_file(), out)
rc, out = run("scripts/append_rows.py", f"signals/adoption/{D}.jsonl", "state/scratch/rows.jsonl")
check("append_rows.py: refuses a signal id already in the file, and writes nothing", rc == 1 and "already in" in out and len(day_file.read_text(encoding="utf-8").splitlines()) == 1, out)
for target, src, why in ((f"signals/risk/{D}.jsonl", "state/scratch/rows.jsonl", "a row of another kind"), ("config/company.json", "state/scratch/rows.jsonl", "a path outside signals/"),
                         (f"signals/adoption/{D}.candidates.jsonl", "state/scratch/rows.jsonl", "the candidates file"), (f"signals/adoption/2001-01-01.jsonl", "state/scratch/rows.jsonl", "another day"),
                         (f"signals/adoption/{D}.partB.jsonl", "config/company.json", "a rows file outside state/scratch/")):
    rc, out = run("scripts/append_rows.py", target, src)
    check(f"append_rows.py: refuses {why}", rc == 1 and ("STOP" in out or "NOT ADDED" in out), out)
bad = {**cands[1], "status": "dismissed"}; [bad.pop(k, None) for k in ("tier", "decision", "settled_by")]
(tmp / "state/scratch/bad.jsonl").write_text(json.dumps(bad) + "\n", encoding="utf-8")
before = day_file.read_text(encoding="utf-8")
rc, out = run("scripts/append_rows.py", f"signals/adoption/{D}.jsonl", "state/scratch/bad.jsonl")
check("append_rows.py: a batch that does not validate is not added, and the file is put back", rc == 1 and day_file.read_text(encoding="utf-8") == before, out[-300:])
rc, out = run("scripts/review_check.py", "adoption")
check("review_check.py: one row of many is PARTIAL", rc == 1 and out.startswith("PARTIAL") if len(cands) > 1 else True, out)
day_file.write_text("".join(json.dumps({**c, "status": "confirmed"}) + "\n" for c in cands), encoding="utf-8")
rc, out = run("scripts/review_check.py", "adoption")
check("review_check.py: every candidate reviewed is DONE and clears the gap", rc == 0 and out.startswith("DONE") and "adoption" not in json.loads((tmp / f"state/review_gaps/{D}.json").read_text(encoding="utf-8")), out)
for f in (tmp / "signals/expansion").glob(f"{D}*"): f.unlink()
rc, out = run("scripts/review_check.py", "expansion")
check("review_check.py: a missing expansion candidates file is NOT RUN (the scout builds it)", rc == 1 and "NOT RUN" in out, out)

# 4. doctor --------------------------------------------------------------------------------------------------------------------
doc = importlib.import_module("doctor")
check("doctor: the shipped settings allow Bash(python3 scripts/*)", doc.allow_list_check(str(ROOT))[0] == doc.OK)
s = json.loads((tmp / ".claude/settings.json").read_text(encoding="utf-8")); s["permissions"]["allow"] = [a for a in s["permissions"]["allow"] if a != "Bash(python3 scripts/*)"]
(tmp / ".claude/settings.json").write_text(json.dumps(s), encoding="utf-8")
lvl, what, fix = doc.allow_list_check(str(tmp))
check("doctor: a settings file without the rule is reported with the fix", lvl != doc.OK and "Bash(python3 scripts/*)" in what and fix, what)
(tmp / ".claude/settings.json").unlink()
check("doctor: no settings file is reported, not a crash", doc.allow_list_check(str(tmp))[0] != doc.OK)
rc, out = run("scripts/doctor.py")
check("doctor.py prints the allow-list line", "Bash(python3 scripts/*)" in out, out[-400:])

shutil.rmtree(tmp.parent, ignore_errors=True)
print("\nall passed" if not fails else f"\n{fails} failed"); sys.exit(1 if fails else 0)
