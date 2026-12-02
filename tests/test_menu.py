#!/usr/bin/env python3
"""The slash-command menu: CSM entry points first, every other command marked as advanced or used by /scan, plain
descriptions under about 80 characters, internal skills hidden from the menu, /start's hint names a file, the README
warns against the built-in /init, and the plugin's init and update run without a permission prompt for the commands
they name (update's exact command, so --guards still asks).
Run: python3 tests/test_menu.py   (reads the repository only)"""
import re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)
def front(t):
    m = re.match(r"---\n(.*?)\n---\n", t, re.S)
    out = {}
    for line in (m.group(1).splitlines() if m else []):
        if ":" in line:
            k, v = line.split(":", 1); out[k.strip()] = v.strip()
    return out

CMD = ROOT / ".claude/commands"
files = {p.stem: p.read_text(encoding="utf-8") for p in sorted(CMD.glob("*.md"))}
ENTRY = {"setup", "scan", "prep", "review", "feedback", "today", "why", "start", "profile", "connect", "log", "week", "update", "pause", "resume"}
desc = {n: front(t).get("description", "") for n, t in files.items()}

check("every command description is one non-empty line", all(desc.values()))
long = {n: len(d) for n, d in desc.items() if len(d) > 80}
check("every command description is 80 characters or fewer", not long, str(long))
words = re.compile(r"\b(signals?|gatekeeper|orchestrator|ingest|scribe|pipeline)\b", re.I)
jargon = [n for n, d in desc.items() if words.search(d)]
check("no command description uses pipeline words", not jargon, str(jargon))
others = [n for n in files if n not in ENTRY]
unmarked = [n for n in others if not re.match(r"\((advanced|used by /scan)\) ", desc[n])]
check(f"every other command ({len(others)}) starts '(advanced)' or '(used by /scan)'", not unmarked, str(unmarked))
check("the feedback command says it is the pack's own way to say a call was wrong, not Claude Code's", "Claude Code's /feedback" in desc["feedback"] and "wrong" in desc["feedback"])
check("the entry points are all present", ENTRY <= set(files), str(sorted(ENTRY - set(files))))
check("no command file was deleted or renamed (old names still exist)", all((CMD / f"{n}.md").is_file() for n in ["daily-scan", "weekly-plan", "account-prep", "qbr-prep", "renewal-review", "onboard-account", "maintain", "learn-from-reviews", "graduate", "accept-lesson", "feedback", "tune-status", "connect", "leave-behind", "meeting-deck"]))
hint = front(files["start"]).get("argument-hint", "")
check("/start's hint names a customer-list file, not a folder", "customer-list.csv" in hint and "folder" not in hint, hint)

# internal skills: hidden from the menu unless a CSM asks for them by name
KEEP = {"glossary", "troubleshooting", "first-week"}
bad = []
for p in sorted((ROOT / ".claude/skills").glob("*/SKILL.md")):
    fm = front(p.read_text(encoding="utf-8"))
    if p.parent.name in KEEP:
        if fm.get("user-invocable", "true") != "true": bad.append(p.parent.name)
    elif fm.get("user-invocable") != "false":
        bad.append(p.parent.name)
check("every internal skill is hidden from the menu (user-invocable: false); glossary, troubleshooting and first-week stay", not bad, ", ".join(bad))

readme = (ROOT / "README.md").read_text(encoding="utf-8")
check("the README says never to run the built-in /init here, and to answer No", "built-in `/init`" in readme and "answer No" in readme)

# plugin commands: no permission prompt for the exact command they run, and no wildcard that would also allow --guards
for c in ("init", "update"):
    t = (ROOT / f"plugin/commands/{c}.md").read_text(encoding="utf-8")
    at = front(t).get("allowed-tools", "")
    check(f"plugin /{c} declares allowed-tools", at.startswith("Bash("), at)
    check(f"plugin /{c} allows the plugin_install.py {c} call it makes", f'plugin_install.py" {c} --into "$PWD")' in at, at)
check("plugin /update allows no --guards form (the CSM must say yes first)", "--guards" not in front((ROOT / "plugin/commands/update.md").read_text(encoding="utf-8")).get("allowed-tools", ""))
for c in ("init", "update"):
    at = front((ROOT / f"plugin/commands/{c}.md").read_text(encoding="utf-8")).get("allowed-tools", "")
    check(f"plugin /{c} allowed-tools has no wildcard and names the plugin's own script (no extra arguments or other paths pre-approved)", "*" not in at and '"${CLAUDE_PLUGIN_ROOT}/scripts/plugin_install.py"' in at, at)
check("plugin /init also allows the doctor check it runs", "Bash(python3 scripts/doctor.py)" in front((ROOT / "plugin/commands/init.md").read_text(encoding="utf-8")).get("allowed-tools", ""))

print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
