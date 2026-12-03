#!/usr/bin/env python3
"""scripts/forecast.py: renewals by month, ARR by status and band, ARR at risk, change since an earlier snapshot, ONE renewal list with
renewals inside 30 days first, and a five-line VP summary. Run in a throwaway copy (needs the demo's run state).
Run: python3 tests/test_forecast.py
"""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:600]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "playbooks", "schemas", "data/accounts", "data/metrics", "signals"):
    shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
for d in ("risk", "health"):
    shutil.copytree(ROOT / "state" / d, tmp / "state" / d)
DAY = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["today_override"]
def run(*args, env=None):
    import os
    r = subprocess.run([sys.executable, *args], cwd=tmp, capture_output=True, text=True, env={**os.environ, **(env or {})})
    return r.returncode, r.stdout + r.stderr

accts = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (tmp / "data/accounts").glob("*.json")}
mets = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (tmp / "data/metrics").glob("*.json")}
total = round(sum(a["arr"]["amount"] for a in accts.values()), 2)

rc, out = run("scripts/forecast.py", "--json")
check("it runs", rc == 0, out[-300:])
j = json.loads(out); f = j["forecast"]
check("total ARR is the sum of every account's ARR (one currency)", f["arr_total"] == {"USD": total}, f["arr_total"])
check("renewals by month add up to every account", sum(e["count"] for e in f["renewals_by_month"].values()) == len(accts), f["renewals_by_month"])
check("ARR by status adds up to the total", round(sum(sum(v["arr"].values()) for v in f["arr_by_status"].values()), 2) == total)
check("ARR by band adds up to the total", round(sum(sum(v["arr"].values()) for v in f["arr_by_band"].values()), 2) == total)
health = json.loads((tmp / f"state/health/{DAY}.json").read_text(encoding="utf-8"))["accounts"]
risky = round(sum(accts[a]["arr"]["amount"] for a, h in health.items() if h["status"] in ("red", "yellow")), 2)
check("ARR at risk is the ARR of Red and Yellow accounts", f["arr_at_risk"] == {"USD": risky}, (f["arr_at_risk"], risky))
check("with no earlier snapshot the change says not available", f["change"]["available"] is False and "not available" in f["change"]["text"], f["change"])
check("GRR and NRR are said to be not available, never estimated", f["grr_nrr"].startswith("not available"))

soon = {aid for aid, m in mets.items() if m.get("days_to_renewal") is not None and m["days_to_renewal"] <= 180}
lst = j["renewals"]
check("the list holds every account inside 180 days, including the ones with a renewal in 1 and 18 days", {r["account_id"] for r in lst} == soon and min(r["days"] for r in lst) <= 1 and any(r["days"] == 18 for r in lst), sorted(r["days"] for r in lst))
days = [r["days"] for r in lst]
check("soonest first", days == sorted(days))
rc, out = run("scripts/forecast.py", "--renewals", "--no-write")
lines = out.splitlines()
inside = [r["name"] for r in lst if r["days"] <= 30]
check("renewals inside 30 days come under their own heading, at the top", lines[0].startswith("-- Inside 30 days") and all(n in "\n".join(lines[1:1 + len(inside)]) for n in inside), lines[:4])
check("a multi-year account that is not in its last year is marked an anniversary, not a renewal", any("anniversary" in l for l in lines) == any(m.get("is_final_term_year") is False and m["days_to_renewal"] <= 180 for m in mets.values()))

rc, out = run("scripts/forecast.py", "--summary", "--no-write")
check("the VP summary is exactly five lines", len([l for l in out.splitlines() if l.strip()]) == 5, out)
check("the VP summary states the one-CSM scope", "one CSM" in out.splitlines()[0])

# change since an earlier snapshot: run once (writes the snapshot), age it a week with different numbers, run again
rc, out = run("scripts/forecast.py"); check("a plain run writes today's snapshot", rc == 0 and (tmp / f"state/forecast/{DAY}.json").is_file(), out[-200:])
snap = json.loads((tmp / f"state/forecast/{DAY}.json").read_text(encoding="utf-8"))
snap["arr_total"] = {"USD": round(total - 1000, 2)}; snap["arr_at_risk"] = {"USD": round(risky - 500, 2)}
some = next(iter(snap["status_of"])); snap["status_of"][some] = "red" if snap["status_of"][some] != "red" else "green"
(tmp / f"state/forecast/{DAY}.json").unlink(); (tmp / f"state/forecast/{DAY}.md").unlink()
(tmp / "state/forecast/2026-11-07.json").write_text(json.dumps(snap), encoding="utf-8")
rc, out = run("scripts/forecast.py", "--json", "--no-write"); ch = json.loads(out)["forecast"]["change"]
check("with an earlier snapshot the change is worked out by the script", ch.get("available") and ch["since"] == "2026-11-07" and ch["arr_total_change"] == {"USD": 1000.0} and ch["arr_at_risk_change"] == {"USD": 500.0} and len(ch["status_moves"]) == 1, ch)

# the two command files copy this one list
t = (ROOT / ".claude/commands/weekly-plan.md").read_text(encoding="utf-8")
check("/weekly-plan takes its renewal list from forecast.py --renewals", "scripts/forecast.py --renewals" in t)
t = (ROOT / ".claude/commands/renewal-review.md").read_text(encoding="utf-8")
check("/renewal-review shows the forecast (forecast.py and --summary)", "scripts/forecast.py" in t and "--summary" in t)
check("the weekly plan no longer says the forecast is not built", "forecast: not available (not built)" not in (ROOT / ".claude/commands/weekly-plan.md").read_text(encoding="utf-8"))
check("the renewal review no longer says forecast.py is not built", "is not built" not in (ROOT / ".claude/commands/renewal-review.md").read_text(encoding="utf-8"))
check("docs/TEAM_LEADS.md states the one-CSM scope", "one CSM" in (ROOT / "docs/TEAM_LEADS.md").read_text(encoding="utf-8"))

rc, out = run("scripts/forecast.py", "--no-write"); check("the change heading names the snapshot date it compares with", "## Change since 2026-11-07" in out, out[:60])
rc, out = run("scripts/forecast.py", "--renewals", "--no-write"); n_before = len(list((tmp / "state/forecast").glob("*.json")))
rc, out = run("scripts/forecast.py", "--renewals"); check("--renewals writes no snapshot", len(list((tmp / "state/forecast").glob("*.json"))) == n_before)


# ONE renewal list: the weekly plan's list (forecast.py --renewals) and the renewal review (renewal_review.py / renewals_ahead.py) hold the same accounts
(tmp / "actions").mkdir(exist_ok=True); shutil.copytree(ROOT / "actions", tmp / "actions", dirs_exist_ok=True)
rc, out = run("scripts/forecast.py", "--json", "--no-write"); weekly = {r["name"] for r in json.loads(out)["renewals"] if r["days"] <= 90}
rc, rev = run("scripts/renewal_review.py", "--print")
ahead = [l for l in rev.split("## Renewals in the next 30, 60 and 90 days")[1].split("## Forecast")[0].splitlines() if l.startswith("- ")] if rc == 0 else []
review = {n for n in weekly if any(l.split(": ", 1)[1].startswith(n) for l in ahead if ": " in l)}
check("the weekly plan's renewals inside 90 days are exactly the renewal review's", rc == 0 and ahead and review == weekly and len(ahead) == len(weekly), (len(ahead), len(weekly), sorted(weekly - review)))
check("the renewal review ends with the forecast summary", "Book as of" in rev and "Forecast: not available (scripts/forecast.py is not built)" not in rev)

print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
