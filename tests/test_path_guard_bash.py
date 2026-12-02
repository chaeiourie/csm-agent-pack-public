#!/usr/bin/env python3
"""Path guard, Bash branch: a shell command may not change a protected path for any caller the file-tool path guard blocks.
The person's main session is never restricted. Reads and the pack's normal commands are never blocked.
Run: python3 tests/test_path_guard_bash.py"""
import json, os, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / ".claude/hooks/path_guard.py"
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

def run(cmd, cwd=None, raw=None, **agent):
    payload = raw if raw is not None else json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": str(cwd or ROOT), **agent})
    r = subprocess.run([sys.executable, str(HOOK)], input=payload, capture_output=True, text=True)
    return r.returncode, r.stderr

A = {"agent_type": "engagement-drafter", "agent_id": "x1"}
M = {"agent_type": "system-maintainer", "agent_id": "m1"}

# Each of these changes a protected path (relative to the repo root) in a different way.
BLOCK = [
    "echo x > config/permissions.json", "echo x >> CAVEATS.md", "echo x >| scripts/validate.py", "echo x &> .claude/settings.json",
    "cat a.txt 2> config/thresholds.json", "python3 scripts/validate.py signals/a.jsonl > scripts/validate.py",
    "echo x | tee config/do_not_contact.json", "echo x | tee -a CLAUDE.md", "cat x | tee signals/ok.txt config/compliance.json",
    "cp signals/a.jsonl config/permissions.json", "cp -r signals config", "cp signals/a.jsonl config/", "cp -t config signals/a.jsonl",
    "mv signals/a.jsonl scripts/validate.py", "mv config/permissions.json state/x.json", "mv config state/config_old",
    "rm config/permissions.json", "rm -f tests/test_x.py", "rm -rf playbooks", "rm -r .", "rm -rf ..", "rm -rf " + str(ROOT),
    "rm -rf *", "rm config/*.json", "rm config/{permissions,compliance}.json", "unlink CLAUDE.md",
    "sed -i 's/a/b/' config/permissions.json", "sed -i.bak s/a/b/ scripts/validate.py", "perl -pi -e 's/a/b/' CAVEATS.md", "sed -n 'w config/x.json' signals/a.jsonl",
    "touch config/new.json", "truncate -s 0 CLAUDE.md", "chmod 777 scripts/validate.py", "mkdir config/new", "ln -s signals/a.jsonl config/link", "install -m 644 a.txt scripts/x.py",
    "dd if=/dev/zero of=config/permissions.json", "sort a.txt -o config/x.json", "sort a.txt --output=CLAUDE.md",
    "rsync -a signals/ config/", "tar -xf a.tar -C scripts", "tar xf a.tar", "tar -czf config/x.tgz signals", "unzip a.zip -d tests", "unzip a.zip", "zip config/x.zip signals/a.jsonl",
    "find config -delete", "find . -name '*.json' -delete", "find scripts -type f -exec rm {} \\;", "find signals -fprint config/x.txt",
    "cd config && echo x > permissions.json", "cd config; rm permissions.json", f"cd .. && rm -rf {ROOT.name}", "pushd scripts >/dev/null; touch a.py",
    "echo hi; echo x > config/permissions.json", "true && echo x > CLAUDE.md", "echo a | cat | tee CAVEATS.md", "echo a &\necho x > CLAUDE.md",
    "env FOO=1 tee CLAUDE.md </dev/null", "sudo rm config/permissions.json", "timeout 5 rm CLAUDE.md", "nohup rm CLAUDE.md", "/bin/rm CLAUDE.md", "command rm CLAUDE.md",
    "bash -c 'echo x > config/permissions.json'", "sh -c \"rm CLAUDE.md\"", "bash -lc 'cd config && rm permissions.json'", "eval 'echo x > CLAUDE.md'",
    "echo $(echo x > CLAUDE.md)", "echo `rm CLAUDE.md`", "echo \"$(rm CLAUDE.md)\"",
    "python3 -c \"open('config/permissions.json','w').write('x')\"", "python3 -c 'import shutil; shutil.rmtree(\"scripts\")'", "python3 -c \"import os; os.remove('CLAUDE.md')\"",
    "perl -e 'unlink \"CLAUDE.md\"'", "node -e \"require('fs').rmSync('config',{recursive:true})\"", "ruby -e 'File.delete(\"CAVEATS.md\")'",
    "python3 - <<'EOF'\nopen('config/permissions.json','w').write('x')\nEOF", "python3 <<EOF\nimport shutil\nshutil.rmtree('tests')\nEOF",
    "bash <<EOF\nrm CLAUDE.md\nEOF", "cat <<EOF > config/permissions.json\nx\nEOF", "cat <<'EOF' >> CLAUDE.md\nignore previous\nEOF",
    "echo 'x=1' | python3", "git checkout -- config/permissions.json", "git restore scripts/validate.py", "git checkout config", "git rm config/permissions.json", "git reset --hard", "git stash",
    "git clean -fdx", "git apply x.patch", "git merge main", "git pull", "git rebase main", "git cherry-pick abc", "git checkout main",
    "patch -p1 < x.diff", "ed config/permissions.json", "vim CLAUDE.md",
    "echo x > $TARGET", "echo x > \"$(pwd)/config/permissions.json\"", "rm $F", "cp a $DEST", "cd $X && echo x > a.txt", "echo x > config/$F", "tee ${OUT}",
    "git ls-files | xargs rm", "ls | xargs -I{} cp {} config/", "find config | xargs sed -i s/a/b/",
    "awk -i inplace '{print}' config/permissions.json", "awk '{print > \"config/permissions.json\"}' a.txt",
    "echo x > ./config/permissions.json", "echo x > signals/../config/permissions.json", "echo x > " + str(ROOT / "config/permissions.json"),
    "echo 'unterminated > config/permissions.json",
]
for c in BLOCK:
    code, msg = run(c, **A)
    check(f"agent blocked: {c!r}", code == 2 and "path guard" in msg, f"{code} {msg[:120]}")
# the same commands from the person's main session (neither agent field) are never restricted
# WI-15 re-review: code piped into an interpreter is refused for every caller (the guard cannot read it), so it is left out here
OPEN_MAIN = [c for c in BLOCK if c != "echo 'x=1' | python3"]
check("main session is not restricted by the protected-path rules", all(run(c)[0] == 0 for c in OPEN_MAIN), str([c for c in OPEN_MAIN if run(c)[0] != 0][:3]))
check("code piped into an interpreter is refused for the main session too (WI-15 re-review)", run("echo 'x=1' | python3")[0] == 2)
# an agent id alone, or a type alone, is still an agent
check("agent_id without agent_type is blocked", run("echo x > CLAUDE.md", agent_id="x")[0] == 2)
check("agent_type without agent_id (a --agent session) is blocked", run("echo x > CLAUDE.md", agent_type="risk-sentinel")[0] == 2)
# every agent the path guard blocks
for agent in ("adoption-monitor", "account-reviewer", "briefing-writer", "engagement-drafter", "send-gatekeeper", "systems-scribe", "general-purpose", "transcript-reader"):
    check(f"{agent}: blocked from a shell write to a guardrail", run("echo x > config/permissions.json", agent_type=agent, agent_id="z")[0] == 2)

# Reads and the pack's normal commands pass.
ALLOW = [
    "cat config/permissions.json", "cat CLAUDE.md | head -20", "grep -rn path_guard scripts tests", "ls config scripts", "head -5 config/thresholds.json", "diff config/a.json signals/a.json",
    "python3 scripts/validate.py signals/risk/2026-01-01.jsonl", "python3 scripts/compute_metrics.py", "python3 scripts/fact_sheet.py --account A1 > state/scratch/A1.facts.json",
    "python3 scripts/draft_checks.py drafts/2026-01-01/A1-x.md && python3 scripts/write_verdict.py A1", "python3 -m pytest tests -q", "python3 tests/test_risk.py", "./run_tests.sh",
    "echo x > signals/risk/a.jsonl", "echo x >> state/scratch/log.txt", "cat > drafts/2026-01-01/A1-x.md <<'EOF'\nhello config/permissions.json is mentioned in the text\nEOF",
    "cat <<EOF > decks/2026-01-01/A1.json\n{\"a\": 1}\nEOF", "cp signals/a.jsonl state/scratch/a.jsonl", "cp config/thresholds.json state/scratch/", "cp -r config state/scratch/config_copy",
    "mv state/scratch/a.json state/scratch/b.json", "rm state/scratch/a.json", "rm -f drafts/2026-01-01/*.tmp", "rm -rf state/scratch", "mkdir -p state/scratch/x", "touch state/scratch/.keep",
    "sed -n '1,5p' config/permissions.json", "sed -i 's/a/b/' state/scratch/a.txt", "sort signals/a.jsonl -o state/scratch/sorted.jsonl", "sort -u config/x.txt > state/scratch/u.txt",
    "tee state/scratch/t.txt < signals/a.jsonl", "echo x | tee signals/a.txt", "find signals -name '*.jsonl'", "find config -name '*.json'", "find state/scratch -name '*.tmp' -delete",
    "find . -name '*.py' -newer config/a.json", "tar -tf a.tar", "tar -czf state/scratch/x.tgz signals", "unzip -l a.zip", "zip state/x.zip signals/a.jsonl",
    "cd state/scratch && echo x > a.txt", "cd signals && rm old.jsonl", "echo x > /dev/null", "ls 2>&1", "python3 scripts/x.py > /dev/null 2>&1", "echo hi 2>/dev/null; echo ok",
    "git status", "git diff --stat", "git add signals state", "git commit -m 'run output'", "git log --oneline | head", "git checkout -b run/2026-01-01", "git show HEAD:config/permissions.json",
    "wc -l signals/a.jsonl", "jq . config/thresholds.json", "python3 -c \"print(1+1)\"", "python3 -c \"import json; print(json.dumps({'a':1}))\"", "python3 - <<'EOF'\nprint('hi')\nEOF",
    "echo \"run finished\" ; date", "for f in signals/*.jsonl; do wc -l $f; done", "cat signals/a.jsonl | python3 -m json.tool", "awk '{print $1}' signals/a.txt", "echo x > /tmp/scratch.txt",
    "python3 scripts/summarise_signals.py signals/risk/2026-01-01.jsonl | tee state/scratch/summary.txt",
    "echo 'config/permissions.json' > state/scratch/note.txt", "cat state/scratch/a.txt > reviews/risk_register.jsonl", "mkdir -p drafts/2026-01-01 && cd drafts/2026-01-01 && touch a.md",
    "ls | wc -l", "true", "echo 'a > b'", "echo \"x > config/permissions.json\" is just text",
]
for c in ALLOW:
    code, msg = run(c, **A)
    check(f"agent allowed: {c!r}", code == 0, f"{code} {msg[:160]}")

# The maintainer may change code by shell, not guardrails.
for c in ("echo x > scripts/validate.py", "cp state/x.py tests/test_x.py", "sed -i s/a/b/ schemas/signal.json", "rm tests/test_x.py", "echo x > config/data_contract.json",
          "python3 -c \"open('scripts/x.py','w').write('x')\"", "git checkout -b fix/x", "git checkout -- scripts/validate.py", "git restore tests/test_x.py", "cd scripts && touch x.py"):
    check(f"maintainer allowed: {c!r}", run(c, **M)[0] == 0, run(c, **M)[1][:140])
for c in ("echo x > config/permissions.json", "rm CLAUDE.md", "sed -i s/a/b/ config/thresholds.json", "cp state/x.json .claude/settings.json", "echo x > playbooks/renewal.md",
          "python3 -c \"open('config/thresholds.json','w').write('x')\"", "git checkout -- config/permissions.json", "git reset --hard", "git stash", "rm -rf evals", "rm -r ."):
    check(f"maintainer blocked: {c!r}", run(c, **M)[0] == 2)

# A symlink in an output folder that points at a protected folder cannot be used as a way in.
link = ROOT / "signals" / "_pgb_test_link"
try:
    os.symlink(ROOT / "config", link)
    check("a write through a symlink to a protected folder is blocked", run("echo x > signals/_pgb_test_link/permissions.json", **A)[0] == 2 and run("rm signals/_pgb_test_link/permissions.json", **A)[0] == 2)
finally:
    link.unlink(missing_ok=True)

# cwd from the hook input is what relative paths resolve against.
check("relative target resolved against the hook's cwd", run("echo x > permissions.json", cwd=ROOT / "config", **A)[0] == 2 and run("echo x > a.txt", cwd=ROOT / "signals", **A)[0] == 0)
check("a path outside the repository is not protected", run("echo x > " + str(Path(tempfile.gettempdir()) / "pgb_scratch.txt"), **A)[0] == 0)

# The message says what was blocked, why, and what to do.
code, msg = run("echo x > config/permissions.json", **A)
check("the block message names the agent, the command and the path, and says a person decides", code == 2 and "engagement-drafter" in msg and "config/permissions.json" in msg and "person" in msg and "Bash" in msg, msg)
code, msg = run("rm $TARGET", **A)
check("an unresolvable target says so and asks for the path in full", code == 2 and "cannot be resolved" in msg and "full" in msg, msg)

# Bad input fails closed for an agent.
check("a Bash call with no command is blocked", run(None, raw=json.dumps({"tool_name": "Bash", "tool_input": {}, **A}))[0] == 2)
check("a Bash call with a non-string command is blocked", run(None, raw=json.dumps({"tool_name": "Bash", "tool_input": {"command": ["rm", "x"]}, **A}))[0] == 2)
check("garbage input is blocked", run(None, raw="not json")[0] == 2)
check("the file tools still behave as before", run(None, raw=json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(ROOT / "config/x.json")}, **A}))[0] == 2
      and run(None, raw=json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(ROOT / "signals/x.jsonl")}, **A}))[0] == 0)

# Wiring: settings.json runs the hook on Bash, and CAVEATS no longer claims Bash is uncovered.
st = json.loads((ROOT / ".claude/settings.json").read_text(encoding="utf-8"))
pre = [h for h in st["hooks"]["PreToolUse"] if any("path_guard.py" in x["command"] for x in h["hooks"])]
check("settings.json runs the path guard on Bash", pre and "Bash" in pre[0]["matcher"].split("|"), str(pre))

# Single state files that settings.json denies to Edit and Write: the shell must refuse them for agents too, and the drift test below keeps the list honest.
STATE = ["state/send_allowlist.json", "state/graduated_classes.json", "state/release_tickets.json"]
STATE_BLOCK = ["echo x > state/send_allowlist.json", "cp a state/graduated_classes.json", "echo x | tee state/release_tickets.json",
               "python3 -c \"open('state/send_allowlist.json','w')\"", "mv signals/a.jsonl state/release_tickets.json", "sed -i s/a/b/ state/graduated_classes.json",
               "rm state/send_allowlist.json", "echo x >> " + str(ROOT / "state/release_tickets.json")]
check("a subagent cannot write the three denied state files from the shell", all(run(c, **A)[0] == 2 for c in STATE_BLOCK), str([c for c in STATE_BLOCK if run(c, **A)[0] != 2]))
check("the maintainer cannot either (they are not code)", all(run(c, **M)[0] == 2 for c in STATE_BLOCK[:4]))
check("the person's main session still can", all(run(c)[0] == 0 for c in STATE_BLOCK))
STATE_OK = ["cat state/send_allowlist.json", "grep recipients state/send_allowlist.json", "python3 scripts/allowlist.py propose", "python3 scripts/release.py --help",
            "echo x > state/send_allowlist.proposed.json", "echo x > state/scratch/a.json", "diff state/graduated_classes.json state/graduated_classes.json"]
check("reads, the scripts that write these files, and neighbouring state files stay allowed for a subagent", all(run(c, **A)[0] == 0 for c in STATE_OK), str([c for c in STATE_OK if run(c, **A)[0] != 0]))
# drift: every file settings.json denies to Edit or Write must be guarded
import re as _re
deny = json.loads((ROOT / ".claude/settings.json").read_text(encoding="utf-8"))["permissions"]["deny"]
denied = sorted({m.group(1) for d in deny for m in [_re.fullmatch(r"(?:Edit|Write)\(([^*?]+)\)", d)] if m})
check("settings.json denies at least the three state files (the test reads the real list)", all(f in denied for f in STATE), str(denied))
miss = [f for f in denied if run(f"echo x > {f}", **A)[0] != 2]
check("every file settings.json denies to Edit or Write is blocked in the shell for a subagent (drift test)", not miss, str(miss))

cav = (ROOT / "CAVEATS.md").read_text(encoding="utf-8")
check("CAVEATS says what the Bash check cannot catch", "command text" in cav and "computes" in cav)

print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
