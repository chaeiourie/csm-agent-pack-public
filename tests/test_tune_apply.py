#!/usr/bin/env python3
"""A status tuning shows what it will change before it changes it (WI-58), in a throwaway copy of the repository.
Lists every account that would change, flags the ones that contradict a recorded CSM call, and applies only at a terminal, with
--reason, --list <code> and (for contradictions) --over-my-calls; records who/why, rebuilds the board, shows "moved by tuning on <date>".
Run: python3 tests/test_tune_apply.py   (applying needs a terminal: the test gives the script a pseudo-terminal)
"""
import json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))

tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "schemas", "signals", "playbooks", "data/inbox"):
    shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
def run(*args):
    r = subprocess.run([sys.executable, *args], cwd=tmp, capture_output=True, text=True, stdin=subprocess.DEVNULL); return r.returncode, r.stdout + r.stderr
def run_tty(*args):
    """Run a script as a person at their own terminal (WI-15): the first run shows a one-time code there and stops (exit 3);
    the person runs the same command again with --code. A run refused before the gate returns at once."""
    sys.path.insert(0, str(Path(__file__).resolve().parent)); import person_tty
    rc, out, seen = person_tty.run([sys.executable, *args], cwd=tmp)
    if rc != 3 or "one-time code" not in out: return rc, out
    rc, out, _ = person_tty.run([sys.executable, *args, "--code", person_tty.code_in(seen)], cwd=tmp); return rc, out
for s in (["scripts/ingest.py"], ["scripts/compute_metrics.py"], ["scripts/compute_risk.py", "score"], ["scripts/rank_actions.py"], ["scripts/health_status.py"], ["scripts/build_board.py"]):
    rc, out = run(*s)
    if rc: check("setup " + " ".join(s), False, out[-300:]); sys.exit(1)
day = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["today_override"]
def health(): return json.loads((tmp / f"state/health/{day}.json").read_text(encoding="utf-8"))["accounts"]
h = health(); by = {v["account_name"]: k for k, v in h.items()}
adoption = sorted(n for n, k in by.items() if h[k]["status"] == "yellow" and h[k]["reasons"] == ["adoption"])
risky = sorted(n for n, k in by.items() if h[k]["status"] == "yellow" and h[k]["reasons"] == ["risk"])
check("the demo has accounts that are yellow on adoption alone, and some yellow on risk", len(adoption) >= 5 and len(risky) >= 4, f"{adoption} {risky}")
keep, over, greens = adoption[0], adoption[1], adoption[2:]      # one the CSM called yellow, one called red (an override), the rest green
calls = [(keep, "yellow"), (over, "red")] + [(n, "green") for n in greens] + [(n, "yellow") for n in risky[:6]]
for n, c in calls:
    rc, out = run("scripts/status_feedback.py", by[n], c, "my call", "--confirm")
    if rc: check("record " + n, False, out); sys.exit(1)
rc, out = run("scripts/tune_status.py")
prof = tmp / "config/status_profile.json"
m_ = re.search(r"List code: (\w{8})", out); code = m_.group(1) if m_ else ""
check("preview: lists every account that would change, before anything is applied", "WOULD CHANGE" in out and all(f"- {n}: Yellow -> Green" in out for n in greens), out[-900:])
check("preview: an account the CSM called yellow is flagged as contradicting the call", re.search(rf"- {re.escape(keep)}: Yellow -> Green\s+CONTRADICTS your recorded call: you called it Yellow", out) is not None, out[-900:])
check("preview: an overridden account is flagged, and says the computed status moves while the call stays shown", re.search(rf"- {re.escape(over)}: Yellow -> Green\s+CONTRADICTS your override: you called it Red\. The computed status would move; your call stays shown beside it", out) is not None, out[-900:])
check("preview: names the list code and the --over-my-calls requirement; nothing was written", code and "--over-my-calls" in out and not prof.is_file() and "Nothing was changed" in out)
for flag in (["--bogus"], ["--apply", "--reason"], ["--apply", "--reason", "--over-my-calls"]):
    rc, out = run("scripts/tune_status.py", *flag)
    check(f"{' '.join(flag)}: usage and exit before anything is read or written", rc != 0 and "Usage:" in out and not prof.is_file(), out[:200])
rc, out = run("scripts/tune_status.py", "--help"); check("--help prints usage and exits 0", rc == 0 and "Usage:" in out)

R = "adoption alone is not yellow for us"
rc, out = run_tty("scripts/tune_status.py", "--apply", "--list", code, "--over-my-calls")
check("--apply without --reason is refused", rc != 0 and "--reason" in out and not prof.is_file(), out[-300:])
rc, out = run("scripts/tune_status.py", "--apply", "--reason", R, "--list", code, "--over-my-calls")
check("--apply outside a terminal is refused whatever flags it gets (there is no --confirmed path)", rc != 0 and "REFUSED" in out and not prof.is_file(), out[-300:])
rc, out = run("scripts/tune_status.py", "--apply", "--confirmed", "--reason", R)
check("--confirmed is not a flag any more", rc != 0 and "unknown argument" in out and not prof.is_file(), out[-200:])
rc, out = run_tty("scripts/tune_status.py", "--apply", "--reason", R, "--over-my-calls")
check("at a terminal, --apply without the list code is refused", rc != 0 and "--list" in out and not prof.is_file(), out[-300:])
rc, out = run_tty("scripts/tune_status.py", "--apply", "--reason", R, "--list", "deadbeef", "--over-my-calls")
check("at a terminal, --apply with a code for a different list is refused", rc != 0 and "REFUSED" in out and not prof.is_file(), out[-300:])
rc, out = run_tty("scripts/tune_status.py", "--apply", "--reason", R, "--list", code)
check("at a terminal, --apply that moves accounts against recorded calls is refused without --over-my-calls; nothing changes", rc != 0 and "--over-my-calls" in out and not prof.is_file()
      and health()[by[keep]]["status"] == "yellow", out[-300:])

rc, out = run_tty("scripts/tune_status.py", "--apply", "--reason", R, "--list", code, "--over-my-calls")
check("at a terminal, with the code and --over-my-calls: applies and rebuilds risk, status and the board", rc == 0 and "Applied" in out and out.count(": ok") == 3, out[-500:])
p = json.loads(prof.read_text(encoding="utf-8")); e = p["history"][-1]
check("the history records who, why, the list code, the date and which accounts moved", e["by"] and e["via"] == "terminal" and e["reason"] == R and e["date"] == day and e["list_code"] == code and e["over_my_calls"]
      and {m["name"] for m in e["moved"]} == set(adoption) and any(m["name"] == keep and m["call"] == "yellow" for m in e["moved"]) and any(m["name"] == over and m["override"] for m in e["moved"]), str(e)[:400])
h2 = health()
check("the computed status really moved for every listed account, the ones the CSM called included", all(h2[by[n]]["status"] == "green" for n in adoption))
page = (tmp / "site/board.html").read_text(encoding="utf-8")
data = json.loads(re.search(r'<script type="application/json" id="data">(.*?)</script>', page, re.S).group(1))
check("the board was rebuilt: it shows the new status and 'moved by tuning on <date>' on each moved card", all(data["accounts"][by[n]]["status"] == "green" and "moved by tuning on" in data["accounts"][by[n]]["tuned"] for n in adoption) and "moved by tuning on" in page)
cl = data["accounts"][by[over]]
check("the CSM's override still shows beside the moved computed status", cl["call"] and cl["call"]["status"] == "red" and "Green (computed) · Red (your call" in cl["call_text"], str(cl["call_text"]))
rc, out = run("scripts/why.py", keep)
check("/why shows 'moved by tuning on <date>'", rc == 0 and "moved by tuning on" in out, out[:400])
rc, out = run("scripts/why.py", over)
check("/why for the overridden account: your call and the tuning move, side by side", "Green (computed) · Red (your call" in out and "moved by tuning on" in out, out[:500])

# a failed rebuild step: exit non-zero, say NOT rebuilt, leave the lines as they were
prof.unlink(); (tmp / "scripts/build_board.py").write_text("import sys; sys.exit(1)\n", encoding="utf-8")
run("scripts/health_status.py")
rc, out = run("scripts/tune_status.py"); m_ = re.search(r"List code: (\w{8})", out); code2 = m_.group(1) if m_ else ""
rc, out = run_tty("scripts/tune_status.py", "--apply", "--reason", R, "--list", code2, "--over-my-calls")
check("a failed rebuild step exits non-zero, says NOT rebuilt and undoes the change", rc != 0 and "NOT rebuilt" in out and not prof.is_file(), out[-400:])

print(f"\n{fails} failed" if fails else "\nall passed"); sys.exit(1 if fails else 0)
