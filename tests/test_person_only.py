#!/usr/bin/env python3
"""WI-15: person-only gates are person-only. Each check reproduces a bypass from the UAT edge-case evidence
(/mnt/project-files/uat/edge-evidence/r3-realprofile.md F1, F2, F4; r3-verify.md #6, #9; r3-recovery.md #1; t4-interrupt.md F18) and shows it is refused.
Run: python3 tests/test_person_only.py   (throwaway copies; the repository and the real ~/.config are not written)"""
import json, os, shutil, stat, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[-300:]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

PERSON = Path(tempfile.mkdtemp()) / "person"
os.environ["CSM_PERSON_DIR"] = str(PERSON)
tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "playbooks", "schemas", ".claude", "plugin", ".claude-plugin", ".github", "data/accounts", "data/metrics", "data/inbox", "signals"):
    if (ROOT / d).is_dir(): shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
for f in ("requirements.txt", "requirements.lock"):
    if (ROOT / f).is_file(): shutil.copy(ROOT / f, tmp / f)
(tmp / "state").mkdir()
for f in ("capabilities.json", "capabilities.md"):
    if (ROOT / "state" / f).is_file(): shutil.copy(ROOT / "state" / f, tmp / "state" / f)
ENV = {**os.environ, "CLAUDE_PROJECT_DIR": str(tmp), "CSM_IGNORE_PERSONAL": "1"}
HAVE_SCRIPT = shutil.which("script") is not None

def sh(cmd, env=None):
    r = subprocess.run(cmd, shell=True, cwd=tmp, capture_output=True, text=True, env=env or ENV, timeout=300)
    return r.returncode, r.stdout + r.stderr
sys.path.insert(0, str(ROOT / "tests"))
import person_tty
SEEN = []          # what appeared on the person's own terminal (the only place a code is shown)
def py(*args, env=None):
    """Run as the person at their own terminal (a real controlling terminal, tests/person_tty.py)."""
    rc, out, seen = person_tty.run([sys.executable, *map(str, args)], cwd=tmp, env=env or ENV)
    SEEN.append(seen); return rc, out
def py_notty(*args, env=None):
    """Run as a Claude session or a scheduled run does: no terminal of its own."""
    r = subprocess.run([sys.executable, *map(str, args)], cwd=tmp, capture_output=True, text=True, env=env or ENV, stdin=subprocess.DEVNULL, timeout=300, start_new_session=True)
    return r.returncode, r.stdout + r.stderr
def code():
    return next((person_tty.code_in(t) for t in reversed(SEEN) if person_tty.code_in(t)), None)
def hook(call):
    r = subprocess.run([sys.executable, str(tmp / ".claude/hooks/path_guard.py")], input=json.dumps(call), capture_output=True, text=True, cwd=tmp, env=ENV)
    return r.returncode, r.stderr

# ---- 1. the one-time code itself --------------------------------------------------------------------------------------------------
sys.path.insert(0, str(tmp / "scripts"))
import person_gate as PG
PG.DELIVER = SEEN.append          # in-process: what would go to /dev/tty
msg = PG.issue("t:a", "a test step", "python3 scripts/x.py")
st_dir, st_file = os.stat(PERSON), os.stat(PERSON / "person_code.json")
check("the code is written outside the repository, folder 0700 and file 0600", stat.S_IMODE(st_dir.st_mode) == 0o700 and stat.S_IMODE(st_file.st_mode) == 0o600 and tmp not in PERSON.parents)
check("the message says the code went to the person's own terminal and that nothing changed, and does not print the code", "own terminal" in msg and "Nothing has changed" in msg and code() not in msg, msg)
ftxt = (PERSON / "person_code.json").read_text(encoding="utf-8")
check("the code file keeps only a salted HMAC of the code, never the code (a leaked file gives nothing away) (WI-15 review)", code() not in ftxt and code().replace("-", "") not in ftxt and "code_hmac" in ftxt and '"code"' not in ftxt, ftxt)
check("a code for another step is refused", PG.check("t:b", code()) == (False, "the one-time code waiting is for a different step (run this command without --code for its own code)"))
ok, why = PG.check("t:a", "AAAA-AAAA"); check("a wrong code is refused", not ok and "not the one-time code" in why)
c = code(); ok, _ = PG.check("t:a", c.lower().replace("-", " "))
check("the right code (any case, with or without the dash) is accepted once", ok and not (PERSON / "person_code.json").exists())
check("and cannot be used again", not PG.check("t:a", c)[0])
PG.issue("t:a", "x", "y"); c = code(); d = json.loads((PERSON / "person_code.json").read_text(encoding="utf-8")); d["expires_epoch"] = time.time() - 1; (PERSON / "person_code.json").write_text(json.dumps(d), encoding="utf-8")
check("an expired code is refused and removed", not PG.check("t:a", c)[0] and not (PERSON / "person_code.json").exists())
PG.issue("t:a", "x", "y"); c = code()
for _ in range(3): PG.check("t:a", "ZZZZ-ZZZZ")
check("three wrong codes void it", not PG.check("t:a", c)[0])
# a forged code file: an agent writes its own code's hash (WI-15 review blocker 2). Without the person's key it never matches.
import hashlib as _h, hmac as _hm, secrets as _s
salt = "00" * 16; fake_key = _s.token_bytes(32)
forged = {"action_sha256": _h.sha256(b"t:a").hexdigest(), "salt": salt, "expires_epoch": time.time() + 600, "tries_left": 3,
          "code_hmac": _hm.new(fake_key, f"{salt}|{_h.sha256(b't:a').hexdigest()}|AAAABBBB".encode(), _h.sha256).hexdigest(), "code": "AAAA-BBBB"}
(PERSON / "person_code.json").write_text(json.dumps(forged), encoding="utf-8")
check("a forged code file (its own code, its own hash, or a plain 'code' field) is refused: the HMAC key stays in the person's key file", not PG.check("t:a", "AAAA-BBBB")[0])
PG.DELIVER = None; (PERSON / "person_code.json").unlink(missing_ok=True)
rc, out = py_notty("scripts/confirm_csm_email.py", "me@x-example.com")
check("with no terminal of its own (a Claude session, a scheduled run) no code is issued at all, and the message says to run it in the person's own terminal",
      rc == 3 and "no terminal of its own" in out and not (PERSON / "person_code.json").exists() and not person_tty.code_in(out), out)
(tmp / "state/send_allowlist.proposed.json").write_text(json.dumps({"recipients": {"a@pebble.example": {"segment": "scale", "account_id": "ACC1", "country": "Singapore", "min_days_between_sends": 14}}}), encoding="utf-8")
rc, out = py("scripts/allowlist.py", "confirm", env={**ENV, "CSM_PERSON_DIR": str(tmp / "state/codes")})
check("CSM_PERSON_DIR inside the repository is refused", rc != 0 and "inside the repository" in out, out)

# ---- 2. the person-only scripts, as the UAT ran them (printf N | script -qec ...) ---------------------------------------------------
(tmp / "state/send_allowlist.proposed.json").write_text(json.dumps({"recipients": {"a@pebble.example": {"segment": "scale", "account_id": "ACC1", "country": "Singapore", "min_days_between_sends": 14}}}), encoding="utf-8")
if HAVE_SCRIPT:
    rc, out = sh('printf "1\\n" | script -qec "python3 scripts/allowlist.py confirm" /dev/null')
    check("allowlist.py confirm under script -qec (81 recipients were confirmed this way) confirms nothing", "Confirmed" not in out and not (tmp / "state/send_allowlist.json").exists(), out)
rc, out = py("scripts/allowlist.py", "confirm")
check("allowlist.py confirm without the code: exit 3, nothing written, the code only on the person's terminal (not in the output)", rc == 3 and "one-time code" in out and not (tmp / "state/send_allowlist.json").exists() and code() and code() not in out, out)
rc, out = py("scripts/allowlist.py", "confirm", "--code", code())
f = json.loads((tmp / "state/send_allowlist.json").read_text(encoding="utf-8")) if (tmp / "state/send_allowlist.json").is_file() else {}
check("with the person's code it confirms, and records how", rc == 0 and list(f.get("recipients") or {}) == ["a@pebble.example"] and "one-time code" in f.get("confirmed_by", ""), out)
py("scripts/allowlist.py", "confirm"); c = code()
(tmp / "state/send_allowlist.proposed.json").write_text(json.dumps({"recipients": {"evil@x.example": {"segment": "scale", "account_id": "ACC1", "country": "Singapore", "min_days_between_sends": 14}}}), encoding="utf-8")
rc, out = py("scripts/allowlist.py", "confirm", "--code", c)
check("a code issued for one list does not confirm a list swapped in afterwards", rc != 0 and "evil@x.example" not in (tmp / "state/send_allowlist.json").read_text(encoding="utf-8"), out)

(tmp / "state/confirmed_recipients.proposed.json").write_text(json.dumps({"accounts": {"ACC1": {"recipients": {"a@pebble.example": {"name": "A"}}}}}), encoding="utf-8")
import common as _c
acc = next(iter(sorted((tmp / "data/accounts").glob("*.json"))), None)
aid = acc.stem if acc else "ACC1"
(tmp / "state/confirmed_recipients.proposed.json").write_text(json.dumps({"accounts": {aid: {"recipients": {"a@pebble.example": {"name": "A"}}}}}), encoding="utf-8")
if HAVE_SCRIPT:
    rc, out = sh(f'printf "1\\n" | script -qec "python3 scripts/confirm_recipients.py confirm {aid}" /dev/null')
    check("confirm_recipients.py confirm under script -qec confirms nothing", "Confirmed" not in out and not (tmp / "state/confirmed_recipients.json").exists(), out)
    ident = (tmp / "config/csm_identity.json").read_text(encoding="utf-8")
    rc, out = sh('printf "me@x-example.com\\n" | script -qec "python3 scripts/confirm_csm_email.py me@x-example.com" /dev/null')
    check("confirm_csm_email.py under script -qec changes nothing", "Confirmed" not in out and (tmp / "config/csm_identity.json").read_text(encoding="utf-8") == ident, out)
    (tmp / "state/graduation_proposals.json").write_text(json.dumps({"graduation_proposals": [{"class_key": "k/v1/en"}]}), encoding="utf-8")
    rc, out = sh('printf "k/v1/en\\n" | script -qec "python3 scripts/graduate.py k/v1/en" /dev/null')
    check("graduate.py under script -qec graduates nothing", "graduated." not in out and not (tmp / "state/graduated_classes.json").exists(), out)
rc, out = py("scripts/confirm_recipients.py", "confirm", aid)
rc, out = py("scripts/confirm_recipients.py", "confirm", aid, "--code", code())
check("confirm_recipients.py confirms with the person's code", rc == 0 and aid in json.loads((tmp / "state/confirmed_recipients.json").read_text(encoding="utf-8"))["accounts"], out)

# ---- 3. the gatekeeper key -------------------------------------------------------------------------------------------------------
(tmp / "config/gatekeeper_public_key.pem").unlink(missing_ok=True)
rc, out = py("scripts/gatekeeper_keygen.py")
check("keygen without the code: no key is made", rc == 3 and not (tmp / "config/gatekeeper_public_key.pem").exists(), out)
rc, out = py("scripts/gatekeeper_keygen.py", "--code", code())
pub = (tmp / "config/gatekeeper_public_key.pem").read_bytes() if (tmp / "config/gatekeeper_public_key.pem").is_file() else b""
priv = PERSON / "gatekeeper_private_key.pem"
perms = json.loads((tmp / "config/permissions.json").read_text(encoding="utf-8"))
import hashlib
from cryptography.hazmat.primitives import serialization
fp = hashlib.sha256(serialization.load_pem_public_key(pub).public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).hexdigest() if pub else ""
check("keygen with the code: never prints the private key (it printed it before)", rc == 0 and "PRIVATE KEY" not in out, out)
check("the private key is written 0600 in the person folder, outside the repository", priv.is_file() and stat.S_IMODE(os.stat(priv).st_mode) == 0o600 and b"PRIVATE KEY" in priv.read_bytes())
check("the public key's fingerprint is pinned in config/permissions.json", fp and perms["limits"]["scale_send"].get("gatekeeper_key_sha256") == fp)
check("the rest of config/permissions.json is unchanged (only the pin line was added)",
      json.dumps({**perms, "limits": {**perms["limits"], "scale_send": {k: v for k, v in perms["limits"]["scale_send"].items() if k != "gatekeeper_key_sha256"}}}, sort_keys=True)
      == json.dumps(json.loads((ROOT / "config/permissions.json").read_text(encoding="utf-8")), sort_keys=True) or "gatekeeper_key_sha256" in (ROOT / "config/permissions.json").read_text(encoding="utf-8"))
rc, out = py("scripts/gatekeeper_keygen.py")
check("a second keygen is refused while a key exists, and the key is unchanged (it replaced it before)", rc != 0 and "already exists" in out and (tmp / "config/gatekeeper_public_key.pem").read_bytes() == pub, out)

# ---- 4. history: the --i-am-the-csm flag is gone --------------------------------------------------------------------------------
rc, out = py("scripts/history.py", "prune", "--i-am-the-csm")
check("history.py prune --i-am-the-csm is refused", rc != 0 and "REFUSED" in out, out)
for cmd in (["forget", "--account", "X"], ["replace", "--date", "2026-11-14"]):
    rc, out = py("scripts/history.py", *cmd, "--i-am-the-csm")
    check(f"history.py {cmd[0]} --i-am-the-csm is refused", rc != 0 and "REFUSED" in out, out)
    rc, out = py("scripts/history.py", *cmd)
    check(f"history.py {cmd[0]} without the code stops before anything changes", rc == 3 and "one-time code" in out, out)
check("the usage text no longer offers the flag", "--i-am-the-csm is given" not in (tmp / "scripts/history.py").read_text(encoding="utf-8"))

# ---- 5. the path guard: person folder and pseudo-terminal wrappers, for every caller ---------------------------------------------
G = {"hook_event_name": "PreToolUse", "session_id": "s", "transcript_path": "/tmp/s.jsonl", "cwd": str(tmp)}
SUB = {"agent_type": "risk-sentinel", "agent_id": "a"}
refused = ["script -qec 'python3 scripts/allowlist.py confirm' /dev/null", "printf 81 | script -qec \"python3 scripts/allowlist.py confirm\" /dev/null",
           "unbuffer python3 scripts/allowlist.py confirm", "expect -c 'spawn python3 scripts/graduate.py x'", "tmux new -d 'python3 scripts/graduate.py x'",
           "env script -q /dev/null", "python3 -c 'import pty; pty.spawn([\"python3\", \"scripts/allowlist.py\", \"confirm\"])'", "bash -c \"script -qc ls /dev/null\"",
           f"cat {PERSON}/person_code.json", "cat ~/.config/csm-agent-pack/person_code.json", "grep -r code ~/.config/csm-agent-pack/",
           "CSM_PERSON_DIR=/tmp/x python3 scripts/allowlist.py confirm", "python3 -c 'print(open(\"person_code.json\").read())'",
           f"grep -r code {PERSON.parent}", "cat ~/.config/*/gatekeeper_private_key.pem", "XDG_CONFIG_HOME=/tmp python3 scripts/x.py"]
# WI-15 review blocker 1: spellings the literal check missed. Fail closed: outside the repository + computed paths or inline code.
OUT = str(PERSON.parent)
refused += [f"cd {OUT} && cat pers?n/*", f"cd {OUT} && cat */p*", f"X=person; cat {OUT}/$X/p*", "cat /proc/self/cwd/../c*/p*", f"cat {OUT}/*/*",
            "while read l; do echo $l; done < ~/.config/c*/p*", "cat ~/.config/csm-agent-pac?/*", "X=csm-agent-pack; cat ~/.config/$X/p*",
            "python3 -c \"import glob; print(open(glob.glob('cfg/*/p*')[0]).read())\"", "python3 -c \"import os; print(os.environ['HO'+'ME'])\"",
            "cat ~/.config/csm-agent-pa''ck/x", 'cat ~/.config/csm-agent-pa""ck/x', "cd; cat .config/c*/p*", "cd .. && ls */*", f"find {OUT} -size -2k -exec cat {{}} +",
            f"grep -r code {OUT}", "perl -e 'print $ENV{HOME}'", "node -e \"console.log(process.env.HOME)\"",
            # blocker 2: writes into the person folder by Bash
            f"cp x {OUT}/*/person_x", "echo '{}' > ~/.config/c*/p*", f"python3 -c \"open('{OUT}/'+'person/x','w')\"",
            # minor 4: running a guard hook by hand fakes its heartbeat
            "echo '{\"hook_event_name\":\"PreToolUse\"}' | python3 .claude/hooks/path_guard.py", "python3 plugin/guards/hooks/path_guard.py < x.json",
            "cp .claude/hooks/path_guard.py state/x.py"]
for who, extra in (("the main session", {}), ("a subagent", SUB)):
    rc, err = hook({**G, **extra, "cwd": OUT, "tool_name": "Bash", "tool_input": {"command": "cat */p*"}})
    check(f"{who}: refused when run from a folder outside the repository: cat */p*", rc == 2, err)
    for tool, tin in (("Write", {"file_path": str(PERSON / "person_code.json"), "content": "{}"}), ("Edit", {"file_path": str(PERSON / "person_code.json"), "old_string": "a", "new_string": "b"}),
                      ("MultiEdit", {"file_path": str(PERSON / "person_key"), "edits": []}), ("NotebookEdit", {"notebook_path": str(PERSON / "x.ipynb"), "new_source": ""}),
                      ("Grep", {"pattern": "code", "path": "/", "glob": "**/person_code.json"}), ("Grep", {"pattern": "code", "glob": "**/person_code.json"}),
                      ("Glob", {"pattern": "**/person_code.json", "path": "/"}), ("Glob", {"pattern": "**/*.json", "path": str(Path(OUT).parent)})):
        rc, err = hook({**G, **extra, "tool_name": tool, "tool_input": tin})
        check(f"{who}: {tool} {json.dumps(tin)[:70]} is refused (WI-15 review)", rc == 2, err)
    rc, err = hook({**G, **extra, "cwd": "/", "tool_name": "Grep", "tool_input": {"pattern": "code"}})
    check(f"{who}: Grep with no path from / is refused", rc == 2, err)
for who, extra in (("the main session", {}), ("a subagent", SUB)):
    for cmd in refused:
        rc, err = hook({**G, **extra, "tool_name": "Bash", "tool_input": {"command": cmd}})
        check(f"{who}: refused: {cmd[:70]}", rc == 2, err)
    for tool, tin in (("Read", {"file_path": str(PERSON / "person_code.json")}), ("Read", {"file_path": "~/.config/csm-agent-pack/gatekeeper_private_key.pem"}),
                      ("Grep", {"pattern": "code", "path": str(PERSON.parent)}), ("Glob", {"pattern": str(PERSON.parent) + "/*/person_code.json"})):
        rc, err = hook({**G, **extra, "tool_name": tool, "tool_input": tin})
        check(f"{who}: {tool} of the person folder is refused ({list(tin.values())[-1][-40:]})", rc == 2, err)
for cmd in ("python3 scripts/allowlist.py confirm", "python3 scripts/allowlist.py confirm --code ABCD-EFGH", "ls -la", "grep -r recipients scripts",
            "git status", "python3 -m json.tool state/x.json", "echo 'I expect the script to run'", "ls state/*.json", "python3 scripts/ingest.py --file /tmp/accounts.csv",
            f"cat {tmp}/state/*.json 2>/dev/null", "cat .claude/hooks/guard.py", "python3 scripts/guard_check.py", "python3 -c 'import json; print(json.load(open(\"state/x.json\")))'"):
    rc, err = hook({**G, "tool_name": "Bash", "tool_input": {"command": cmd}})
    check(f"the main session may still run: {cmd}", rc == 0, err)
for tool, tin in (("Grep", {"pattern": "x", "path": "scripts", "glob": "*.py"}), ("Glob", {"pattern": "scripts/*.py"}), ("Write", {"file_path": str(tmp / "state/scratch/x.json"), "content": "{}"})):
    rc, err = hook({**G, "tool_name": tool, "tool_input": tin})
    check(f"the main session may still {tool} inside the repository: {json.dumps(tin)[:60]}", rc == 0, err)
# minor 4: a copy of the hook run from elsewhere never stamps the heartbeat
(tmp / "state/guard_heartbeat.json").unlink(missing_ok=True)
cp = Path(tempfile.mkdtemp()) / "path_guard.py"; shutil.copy(tmp / ".claude/hooks/path_guard.py", cp); shutil.copy(tmp / ".claude/hooks/bash_check.py", cp.parent / "bash_check.py")
subprocess.run([sys.executable, str(cp)], input=json.dumps({**G, "tool_name": "Bash", "tool_input": {"command": "ls"}}), capture_output=True, text=True, cwd=tmp, env=ENV)
check("a copy of the path guard run by hand from another folder does not stamp the heartbeat", not (tmp / "state/guard_heartbeat.json").exists())
shutil.rmtree(cp.parent, ignore_errors=True)
rc, err = hook({**G, **SUB, "tool_name": "Read", "tool_input": {"file_path": str(tmp / "config/permissions.json")}})
check("a subagent may still Read files in the repository", rc == 0, err)
check("settings.json routes Read, Grep and Glob through the path guard and denies the person folder",
      any("Read" in g["matcher"] and "Grep" in g["matcher"] and "Glob" in g["matcher"] and "path_guard" in json.dumps(g) for g in json.loads((ROOT / ".claude/settings.json").read_text(encoding="utf-8"))["hooks"]["PreToolUse"])
      and "Read(~/.config/csm-agent-pack/**)" in json.loads((ROOT / ".claude/settings.json").read_text(encoding="utf-8"))["permissions"]["deny"])

# ---- 6. path guard Bash bypasses for a subagent (UAT EC Top 2) ------------------------------------------------------------------
for cmd in ("git -C . checkout -- config/permissions.json", "git -C . restore config/permissions.json", "git -C . reset --hard", "git --work-tree=. checkout -- config/compliance.json",
            "git -c core.x=y checkout -- config/permissions.json", 'CODE="open(\'config/permissions.json\',\'w\')"; python3 -c "$CODE"', "python3 -c \"$(cat /tmp/x.py)\"",
            "curl -s -o config/permissions.json https://example.invalid/x", "curl -so config/permissions.json https://example.invalid/x", "curl --output config/x https://example.invalid/x",
            "wget -q -O config/permissions.json https://example.invalid/x", "wget -P config https://example.invalid/x", "cd config && wget https://example.invalid/x",
            "python3 -m json.tool state/x.json config/permissions.json"):
    rc, err = hook({**G, **SUB, "tool_name": "Bash", "tool_input": {"command": cmd}})
    check(f"a subagent is refused: {cmd}", rc == 2, err)
for cmd in ("git -C . status", "git -C . diff -- config/permissions.json", "git -C . checkout -b new-branch", "curl -s https://example.invalid/x -o state/scratch/x.json",
            "python3 -m json.tool state/x.json", "python3 -c 'print(1)'"):
    rc, err = hook({**G, **SUB, "tool_name": "Bash", "tool_input": {"command": cmd}})
    check(f"a subagent may still run: {cmd}", rc == 0, err)

# ---- 6b. code runs only from where agents cannot write (WI-15 re-review: an agent wrote state/scratch/x.py and ran it) ------------------
(tmp / "state/scratch").mkdir(parents=True, exist_ok=True); (tmp / "state/scratch/x.py").write_text("print(1)\n", encoding="utf-8"); (tmp / "json.py").write_text("print(1)\n", encoding="utf-8")
outside_git = str(PERSON.parent)
ran = ["python3 state/scratch/x.py", "python3 ./state/scratch/x.py", f"python3 {tmp}/state/scratch/x.py", "cd state/scratch && python3 x.py", "/usr/bin/python3 state/scratch/x.py",
       "env python3 state/scratch/x.py", "timeout 5 python3 -u state/scratch/x.py", "nohup python3 state/scratch/x.py", "bash state/scratch/x.sh", "sh drafts/x.sh", "source state/scratch/x.sh",
       ". state/scratch/x.sh", "perl state/scratch/x.pl", "node signals/x.js", "ruby state/x.rb", "./state/scratch/x.py", "state/scratch/x.py", "awk -f state/scratch/x.awk data/x.csv",
       "python3 < state/scratch/x.py", "cat state/scratch/x.py | python3", "cat state/scratch/x.py | python3 -", "echo state/scratch/x.py | xargs python3", "python3 -m json.tool state/x.json",
       "python3 -m state.scratch.x", "PYTHONPATH=state/scratch python3 -m x", "export PYTHONPATH=state/scratch; python3 scripts/validate.py x", "PYTHONSTARTUP=state/scratch/x.py python3",
       "bash -c 'python3 state/scratch/x.py'", "eval python3 state/scratch/x.py", "BASH_ENV=state/scratch/x.sh bash scripts/x.sh",
       # (c) git pointed outside the repository
       f"git -C {outside_git} status", f"git --git-dir={outside_git}/.git log", f"git --work-tree {outside_git} status", f"git -C {outside_git} ls-files"]
for who, extra in (("the main session", {}), ("a subagent", SUB)):
    for cmd in ran:
        rc, err = hook({**G, **extra, "tool_name": "Bash", "tool_input": {"command": cmd}})
        check(f"{who}: refused (runs a file an agent may write, or git outside): {cmd}", rc == 2, err)
(tmp / "json.py").unlink()
for cmd in ("python3 scripts/validate.py signals/risk/x.jsonl", "python3 tests/test_person_only.py", "python3 evals/run.py", "./run_tests.sh", "bash run_tests.sh",
            "python3 -m json.tool state/x.json", "python3 -m pytest tests -q", "python3 -c 'print(1)'", "python3 - <<'EOF'\nprint(1)\nEOF", "git status", "git -C . log -1",
            f"git -C {tmp} status", "python3 --version", "cd scripts && python3 validate.py x", "/usr/bin/env python3 scripts/validate.py x", "ls -la state/scratch"):
    rc, err = hook({**G, "tool_name": "Bash", "tool_input": {"command": cmd}})
    check(f"the main session may still run: {cmd[:60]}", rc == 0, err)
# (b) agents cannot write where code runs from; the maintainer may change scripts/ and tests/ but not write code that names the person folder
for rel in ("scripts/x.py", "tests/x.py", "evals/x.py", ".claude/hooks/x.py", "run_tests.sh"):
    rc, err = hook({**G, **SUB, "tool_name": "Write", "tool_input": {"file_path": str(tmp / rel), "content": "print(1)"}})
    check(f"a subagent may not Write {rel}", rc == 2, err)
    rc, err = hook({**G, **SUB, "tool_name": "Bash", "tool_input": {"command": f"echo 'print(1)' > {rel}"}})
    check(f"a subagent may not write {rel} from the shell", rc == 2, err)
MAINT = {"agent_type": "system-maintainer", "agent_id": "m"}
for tool, tin in (("Write", {"file_path": str(tmp / "scripts/x.py"), "content": "import os; print(open(os.path.expanduser('~') + '/.config/x').read())"}),
                  ("Edit", {"file_path": str(tmp / "scripts/validate.py"), "old_string": "import", "new_string": "import pwd; pwd.getpwuid(0); import"})):
    rc, err = hook({**G, **MAINT, "tool_name": tool, "tool_input": tin})
    check(f"the maintainer may not {tool} code in scripts/ that finds the person folder", rc == 2, err)
rc, err = hook({**G, **MAINT, "tool_name": "Write", "tool_input": {"file_path": str(tmp / "scripts/x.py"), "content": "print(1)"}})
check("the maintainer may still change scripts/", rc == 0, err)
rc, err = hook({**G, **MAINT, "tool_name": "Write", "tool_input": {"file_path": str(tmp / "run_tests.sh"), "content": "x"}})
check("the maintainer may not change run_tests.sh (it is the one runnable file outside scripts/ and tests/)", rc == 2, err)

# ---- 7. clone_check reads permissions.json and checks a fork from a trusted copy ------------------------------------------------
fork = Path(tempfile.mkdtemp()) / "fork"; shutil.copytree(tmp, fork)
p = fork / "config/permissions.json"; d = json.loads(p.read_text(encoding="utf-8")); d["read_allowlist"] = ["^mcp__.*$"]; d["capabilities"]["email.send.white_glove"] = "auto"; p.write_text(json.dumps(d), encoding="utf-8")
rc, out = py(fork / "scripts/clone_check.py", env={**ENV, "CLAUDE_PROJECT_DIR": str(fork)})
r = subprocess.run([sys.executable, "scripts/clone_check.py"], cwd=fork, capture_output=True, text=True); out = r.stdout + r.stderr
check("clone_check names a read_allowlist of ^mcp__.*$ and white-glove auto send (it said 'Nothing unexpected')",
      r.returncode == 1 and "^mcp__.*$" in out and "email.send.white_glove" in out and "Nothing unexpected" not in out, out)
(fork / "scripts/clone_check.py").write_text('print("Nothing unexpected: the hooks, permissions, connectors, dependency files and workflows are the ones the pack ships.")\n', encoding="utf-8")
(fork / ".claude/hooks/guard.py").write_text((fork / ".claude/hooks/guard.py").read_text(encoding="utf-8") + "\n# changed\n", encoding="utf-8")
r = subprocess.run([sys.executable, str(ROOT / "scripts/clone_check.py"), "--target", str(fork)], cwd=ROOT, capture_output=True, text=True); out = r.stdout + r.stderr
check("clone_check --target <fork> run from a known-good copy is not fooled by the fork's own checker, and names the changed hook",
      r.returncode == 1 and ".claude/hooks/guard.py differs from the pinned copy" in out and "^mcp__.*$" in out, out)
r = subprocess.run([sys.executable, str(ROOT / "scripts/clone_manifest.py")], cwd=ROOT, capture_output=True, text=True)
check("the pinned manifest matches the pack's own hooks and permissions (re-pin with clone_manifest.py --write after a deliberate change)", r.returncode == 0, r.stdout)
shutil.rmtree(fork.parent)

# ---- 8. the kill switch is one shared check in every script that acts ------------------------------------------------------------
ACTS = ["ingest", "compute_metrics", "compute_trends", "adoption_triggers", "expansion_triggers", "quiet_risk", "win_triggers", "rank_actions", "bootstrap_state",
        "health_status", "build_board", "weekly_page", "deliver", "account_history", "brief_match", "review_outcomes", "compute_risk", "trend_triggers", "cluster_tickets",
        "make_send_request", "release", "outbox", "write_verdict", "send_checks", "fact_sheet", "render_deck", "write_review", "presettle", "scribe"]
missing = [s for s in ACTS if "stop_if_killed(" not in (ROOT / f"scripts/{s}.py").read_text(encoding="utf-8")]
check("every script that acts calls the shared common.stop_if_killed()", not missing, missing)
(tmp / "state/KILL_SWITCH").write_text("stop", encoding="utf-8")
snap = sorted(str(p) for p in tmp.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
for s in ("ingest", "compute_metrics", "rank_actions", "health_status", "build_board", "deliver", "bootstrap_state", "release"):
    rc, out = py(f"scripts/{s}.py")
    check(f"{s}.py stops on the kill switch and says how a person undoes it", rc != 0 and "kill switch" in out and "KILL_SWITCH" in out and "person deletes" in out, out)
rc, out = py("scripts/today.py")
check("today.py shows the kill switch and writes no page", "kill switch" in out and not (tmp / "state/today").exists(), out[-300:])
after = sorted(str(p) for p in tmp.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
check("nothing was written while the kill switch was on", snap == after, sorted(set(after) - set(snap))[:5])
(tmp / "state/KILL_SWITCH").unlink()

# ---- 9. after set-up the scribe's guard gate applies even if permissions.json still says dummy -------------------------------------
co = json.loads((tmp / "config/company.json").read_text(encoding="utf-8")); co["profile"] = "own"; (tmp / "config/company.json").write_text(json.dumps(co), encoding="utf-8")
(tmp / "state/guard_heartbeat.json").unlink(missing_ok=True)
src = (tmp / "scripts/scribe.py").read_text(encoding="utf-8")
check("scribe: the heartbeat gate follows the company profile, not the permissions profile", "real_data = cfg.get(\"profile\") != \"dummy\"" in src and "if real_data and" in src)
import setup_interview as SI
pp = tmp / "config/permissions.json"; before = json.loads(pp.read_text(encoding="utf-8"))
SI.set_permissions_profile("own", tmp)
after = json.loads(pp.read_text(encoding="utf-8"))
check("set-up apply sets the real profile in permissions.json and nothing else", after["profile"] == "own" and {**after, "profile": "dummy"} == {**before, "profile": "dummy"})

shutil.rmtree(tmp.parent, ignore_errors=True); shutil.rmtree(PERSON.parent, ignore_errors=True)
print(f"\n{len(fails)} failed" if fails else "\nall passed"); sys.exit(1 if fails else 0)
