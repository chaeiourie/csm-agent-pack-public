#!/usr/bin/env python3
"""WI-44: the weekly page (site/weekly.html, state/weekly/<day>.page.json) carries the renewal forecast: renewals by month with ARR and
ARR at risk, every figure scripts/forecast.py's own, and "not available" where the forecast cannot say (an account with no ARR).
Run: python3 tests/test_weekly_forecast.py   (in a throwaway copy; the repository is not written)
"""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:700]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "schemas", "signals", "data/dummy", "data/inbox", "playbooks"):
    if (ROOT / d).is_dir(): shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
(tmp / "state").mkdir(exist_ok=True)
for f in ("capabilities.json", "capabilities.md"):
    if (ROOT / "state" / f).is_file(): shutil.copy(ROOT / "state" / f, tmp / "state" / f)
def run(*args):
    r = subprocess.run([sys.executable, *args], cwd=tmp, capture_output=True, text=True); return r.returncode, r.stdout + r.stderr
DAY = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["today_override"]
for s in ([] if (tmp / "data/inbox/salesforce").is_dir() else [["scripts/generate_dummy_data.py"]]) + [["scripts/ingest.py"], ["scripts/compute_metrics.py"], ["scripts/compute_risk.py", "score"], ["scripts/rank_actions.py"], ["scripts/health_status.py"]]:
    rc, out = run(*s)
    if rc: check(f"setup: {' '.join(s)}", False, out[-400:]); sys.exit(1)

def page():
    rc, out = run("scripts/weekly_page.py")
    d = json.loads((tmp / f"state/weekly/{DAY}.page.json").read_text(encoding="utf-8")) if rc == 0 else {}
    return rc, out, d, (tmp / "site/weekly.html").read_text(encoding="utf-8") if rc == 0 else ""
def fc():
    rc, out = run("scripts/forecast.py", "--json"); return json.loads(out)["forecast"] if rc == 0 else {}

rc, out, d, html = page(); f = fc()
fb = d.get("forecast") or {}
check("the weekly page builds and carries a forecast block", rc == 0 and fb.get("available"), out[-400:])
check("the page has a 'Renewal forecast' section with ARR and ARR at risk columns", "data-forecast" in html and "<th>ARR</th><th>ARR at risk</th>" in html, html[:300])
months = {m["month"]: m for m in fb.get("months") or []}
check("one row per month of the forecast, with its count", f and list(months) == list(f["renewals_by_month"]) and all(months[k]["count"] == v["count"] for k, v in f["renewals_by_month"].items()),
      (list(months), list((f or {}).get("renewals_by_month") or [])))
money = lambda t: ", ".join(f"{v:,.0f} {c}" for c, v in sorted(t.items())) or "0"
check("each month's ARR and ARR at risk are the forecast's own figures", all(months[k]["arr"] == money(v["arr"]) and months[k]["arr_at_risk"] == money(v["arr_at_risk"]) for k, v in f["renewals_by_month"].items()),
      [(k, months[k], v) for k, v in f["renewals_by_month"].items()][:2])
check("book ARR at risk on the page is the forecast's", fb.get("arr_at_risk") == money(f["arr_at_risk"]) and money(f["arr_at_risk"]) in html, (fb.get("arr_at_risk"), f.get("arr_at_risk")))
check("an at-risk month shows a non-zero ARR at risk", any(v["arr_at_risk"] for v in f["renewals_by_month"].values()) and any(m["arr_at_risk"] != "0" for m in months.values()), months)

# an account whose ARR is not on record: its month says "not available", nothing is guessed
p = sorted((tmp / "data/accounts").glob("*.json"))[0]; a = json.loads(p.read_text(encoding="utf-8")); a["arr"] = {"amount": None, "currency": None}
p.write_text(json.dumps(a), encoding="utf-8")
rc, out, d, html = page(); f = fc()
miss = [m for m in (d.get("forecast") or {}).get("months") or [] if "not available for 1 of" in m["arr"]]
check("a month with an account whose ARR is missing says 'not available for 1 of N'", rc == 0 and len(miss) == 1 and "not available for 1 of" in html, (d.get("forecast") or {}).get("months"))

shutil.rmtree(tmp.parent, ignore_errors=True)
print(f"\n{'all passed' if not fails else f'{len(fails)} failed'}")
sys.exit(1 if fails else 0)
