#!/usr/bin/env python3
"""The set-up interview shapes the weekly brief: delivery day and time reach the weekly schedule, the layout question reaches
the market file, the printed spend cap is the stored one, and a product with no customer wording is called out (not silent).
Runs in a throwaway copy; no network, no model. Run: python3 tests/test_brief_setup.py"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import setup_interview as si
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:600]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

# schedule: one hour before the CSM's own delivery time, in UTC, with the weekday moved when the zone says so
c = si.schedule_for({"day": "friday", "time": "09:00"}, "Asia/Singapore", "2026-11-02")[0]
check("friday 09:00 Singapore is cron 0 0 * * 5", c == "0 0 * * 5", c)
c = si.schedule_for({"day": "monday", "time": "07:30"}, "Asia/Singapore", "2026-11-02")[0]
check("monday 07:30 Singapore moves back to Sunday 22:30 UTC", c == "30 22 * * 0", c)
c = si.schedule_for({"day": "monday", "time": "07:30"}, "UTC", "2026-11-02")[0]
check("monday 07:30 UTC is Monday 06:30 UTC", c == "30 6 * * 1", c)

# layout answers
check("layout: yes keeps 8 cards and every section", si.p_layout("yes", {}) == {"cards": 8, "sections": {s: True for s in si.SECTIONS}})
l = si.p_layout("5 cards, without: wins, battlecards", {})
check("layout: cards and sections left out", l["cards"] == 5 and not l["sections"]["wins"] and not l["sections"]["battlecards"] and l["sections"]["headline"], l)
for bad in ("22 cards", "0", "5 cards without nonsense"):
    try: si.p_layout(bad, {}); check(f"layout: {bad!r} is refused", False)
    except si.Bad: check(f"layout: {bad!r} is refused", True)
check("brief_layout is reopen-only like tone and spend", "brief_layout" in si.DEFAULTED and "brief_layout" in si.QBY)

# the key note carries the stored cap
n0 = "\n".join(si.key_note_for({"brief_spend": 0})); n9 = "\n".join(si.key_note_for({"brief_spend": 9}))
check("spend cap 0 is said as never running, not as 5 USD", "5 USD" not in n0 and "never runs" in n0, n0)
check("spend cap 9 is printed as 9 USD", "9 USD" in n9 and "5 USD" not in n9, n9)

# a real apply in a throwaway copy
tmpd = Path(tempfile.mkdtemp()); tmp = tmpd / "repo"
SKIP = {".git", "__pycache__", "state", "dist", "worktrees", "demo", "actions", "drafts", "decks", "outbox"}
SKIP_REL = {"data/accounts", "data/metrics", "data/history", "data/trends", "data/memory", "apps/sentinel/state", "data/inbox_brief_pack", "evals/runs"}
shutil.copytree(ROOT, tmp, ignore=lambda d, names: {n for n in names if n in SKIP or (Path(d).relative_to(ROOT) / n).as_posix() in SKIP_REL})
env = {**os.environ, "CSM_TODAY": "2026-11-02", "CSM_IGNORE_PERSONAL": "1"}
def run(*a):
    r = subprocess.run([sys.executable, "scripts/setup_interview.py", *map(str, a)], cwd=tmp, capture_output=True, text=True, env=env); return r.returncode, r.stdout + r.stderr
ANS = [("company", "Kestrel Freight"), ("csm_name", "Lee Tan"), ("csm_email", "skip"), ("timezone", "Asia/Singapore"), ("date_order", "skip"), ("customer_countries", "Singapore"), ("customer_languages", "skip"),
       ("core_product", json.dumps({"name": "Kestrel Route", "what": "Plans delivery routes for fleets"})), ("addons", "none"), ("plan_tiers", "none"), ("bundles", "none"),
       ("unit", "vehicle"), ("live", "active"), ("value_basis", "units"), ("telemetry_cadence", "weekly"), ("channel", "direct"), ("segment", "top 3"), ("speaker_marker", "none"),
       ("core_features", "route planning, driver app"), ("ticket_categories", "yes"), ("quiet_periods", "none"), ("expiring", "none"), ("bundling_suites", "none"), ("thresholds", "yes"),
       ("pillars", json.dumps([{"name": "Route planning", "scope": "Fleet routing", "keywords": ["routing"]}])), ("competitors", "Vanturo (vanturo.example)"), ("competitor_details", "yes"),
       ("platforms", "none"), ("publications", "none"), ("own_site", "none"), ("feeds", "none"), ("positioning", "none"), ("brief_delivery", "friday 9am, me and my manager"),
       ("brief_layout", "5 cards, without: wins"), ("brief_spend", "0"), ("brief_regulated", "no"),
       ("ai_approval", "no"), ("connect", json.dumps({"status": "later"})), ("voice", "skip"), ("edit_capture", "no"), ("spend_cap", "none"), ("brand", "default"), ("confirm", "yes")]
ok = True
for qid, raw in ANS:
    rc, out = run("answer", qid, raw)
    if rc or out.startswith("REJECTED"): check(f"answer {qid}", False, out); ok = False; break
    if qid == "core_product": check("a product with no customer words is called out when answered", "no words customers use" in out, out)
check("all answers stored", ok)
rc, summ = run("summary")
check("the summary says which product still needs customer wording and how to add it", "Still to add" in summ and "Kestrel Route" in summ, summ[-900:])
check("the summary shows the layout and the default flag only when not asked", "up to 5 cards, without wins" in summ, summ[-900:])
rc, out = run("apply"); check("apply succeeds", rc == 0, out[-800:])
check("apply says what is still to add", "STILL TO ADD" in out and "Kestrel Route" in out, out[-1500:])
check("apply prints the schedule it set", "Weekly brief schedule: Friday 00:00 UTC" in out and "0 0 * * 5" in out, out[-2500:])
wf = (tmp / ".github/workflows/sentinel-weekly.yml").read_text(encoding="utf-8")
check("the weekly workflow's cron is the CSM's delivery slot, not Monday 06:00", '- cron: "0 0 * * 5"' in wf and "0 6 * * 1" not in wf, wf[:900])
check("apply prints the stored spend cap, never the 5 USD default", "capped at 0 USD" in out and "5 USD" not in out, out[-2500:])
m = json.loads((tmp / "config/market.json").read_text(encoding="utf-8"))["brief"]
check("market.json carries layout, audience, delivery and cap", m["max_cards"] == 5 and m["sections"]["wins"] is False and m["sections"]["headline"] is True
      and m["audience"] == "csm_and_manager" and m["delivery"] == {"day": "friday", "time": "09:00", "timezone": "Asia/Singapore"} and m["monthly_spend_cap_usd"] == 0, m)
check("the repository's own workflow was never written", '- cron: "0 6 * * 1"' in (ROOT / ".github/workflows/sentinel-weekly.yml").read_text(encoding="utf-8"))
shutil.rmtree(tmpd, ignore_errors=True)
print("\nall passed" if not fails else f"\n{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)
