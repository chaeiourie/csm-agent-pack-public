#!/usr/bin/env python3
"""A status tuning shows what it will change before it changes it (WI-58), in a throwaway copy of the repository.
Lists every account that would change, flags the ones that contradict a recorded CSM call, keeps accounts with the CSM's own
override on the CSM's call, needs --reason on --apply, records who/how/why, rebuilds the board and shows "moved by tuning on <date>".
Run: python3 tests/test_tune_apply.py
"""
import json, re, shutil, subprocess, sys, tempfile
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
for s in (["scripts/ingest.py"], ["scripts/compute_metrics.py"], ["scripts/compute_risk.py", "score"], ["scripts/rank_actions.py"], ["scripts/health_status.py"], ["scripts/build_board.py"]):
    rc, out = run(*s)
    if rc: check("setup " + " ".join(s), False, out[-300:]); sys.exit(1)
day = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["today_override"]
h = json.loads((tmp / f"state/health/{day}.json").read_text(encoding="utf-8"))["accounts"]
by = {v["account_name"]: k for k, v in h.items()}
adoption = sorted(n for n, k in by.items() if h[k]["status"] == "yellow" and h[k]["reasons"] == ["adoption"])
risky = sorted(n for n, k in by.items() if h[k]["status"] == "yellow" and h[k]["reasons"] == ["risk"])
check("the demo has accounts that are yellow on adoption alone, and some yellow on risk", len(adoption) >= 5 and len(risky) >= 5, f"{adoption} {risky}")
keep, over, greens = adoption[0], adoption[1], adoption[2:]      # two the CSM called yellow, one called red (an override), the rest green
calls = [(keep, "yellow"), (over, "red")] + [(n, "green") for n in greens] + [(n, "yellow") for n in risky[:6]]
calls[0], calls[1] = (adoption[0], "yellow"), (adoption[1], "red")
for n, c in calls:
    rc, out = run("scripts/status_feedback.py", by[n], c, "my call")
    if rc: check("record " + n, False, out); sys.exit(1)
rc, out = run("scripts/tune_status.py")
prof = tmp / "config/status_profile.json"
check("preview: lists every account that would change, before anything is applied", "WOULD CHANGE" in out and all(f"- {n}: Yellow -> Green" in out for n in greens), out[-900:])
check("preview: an account the CSM called yellow is flagged as contradicting the call", re.search(rf"- {re.escape(keep)}: Yellow -> Green\s+CONTRADICTS your recorded call: you called it Yellow", out) is not None, out[-900:])
check("preview: an account with the CSM's own override is kept on the CSM's call", re.search(rf"- {re.escape(over)}: Yellow -> Green\s+KEPT on your call", out) is not None, out[-900:])
check("preview: nothing was written", not prof.is_file() and "Nothing was changed" in out)

rc, out = run("scripts/tune_status.py", "--apply")
check("--apply without --reason is refused", rc != 0 and "--reason" in out and not prof.is_file(), out[-300:])
rc, out = run("scripts/tune_status.py", "--apply", "--reason", "adoption alone is not yellow for us")
check("--apply outside a terminal without the CSM's confirmation is refused, and writes nothing", rc != 0 and "REFUSED" in out and "--confirmed" in out and not prof.is_file(), out[-300:])
rc, out = run("scripts/tune_status.py", "--apply", "--confirmed", "--reason", "adoption alone is not yellow for us")
check("--apply with a reason and the CSM's confirmation applies and rebuilds risk, status and the board", rc == 0 and "Applied" in out and out.count(": ok") == 3, out[-500:])
p = json.loads(prof.read_text(encoding="utf-8")); e = p["history"][-1]
check("the history records who, how, why, the date and which accounts moved", e["by"] and e["via"] == "chat" and e["reason"] == "adoption alone is not yellow for us" and e["date"] == day
      and {m["name"] for m in e["moved"]} == set(adoption) and any(m["name"] == keep and m["call"] == "yellow" for m in e["moved"]) and any(m["name"] == over and m["pinned"] for m in e["moved"]), str(e)[:400])
h2 = json.loads((tmp / f"state/health/{day}.json").read_text(encoding="utf-8"))["accounts"]
check("the status was recomputed with the new lines", all(h2[by[n]]["status"] == "green" for n in adoption))
page = (tmp / "site/board.html").read_text(encoding="utf-8")
data = json.loads(re.search(r'<script type="application/json" id="data">(.*?)</script>', page, re.S).group(1))
check("the board was rebuilt: it shows the new status and 'moved by tuning on <date>' on each moved card", all(data["accounts"][by[n]]["status"] == "green" and "moved by tuning on" in data["accounts"][by[n]]["tuned"] for n in adoption) and "moved by tuning on" in page)
rc, out = run("scripts/why.py", keep)
check("/why shows 'moved by tuning on <date>'", rc == 0 and "moved by tuning on" in out, out[:400])
rc, out = run("scripts/why.py", over)
check("the CSM's override survives the tuning: tuning never moves an account the CSM called", "Red (your call" in out and "moved by tuning on" in out, out[:500])

print(f"\n{fails} failed" if fails else "\nall passed"); sys.exit(1 if fails else 0)
