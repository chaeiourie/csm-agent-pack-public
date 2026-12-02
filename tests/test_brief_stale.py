#!/usr/bin/env python3
"""A brief match built for one portfolio must never reach another portfolio's output.
Reproduces the live bug in a throwaway copy: the thin one-CSV weekly run writes state/brief/<date>.match.json, then the 36-account
daily path runs for the SAME date. The weekly page, the board JSON and a fact sheet must name none of the thin accounts, and every
account shown in the brief section must exist in data/accounts. Run: python3 tests/test_brief_stale.py
"""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))

tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "schemas", "signals", "playbooks", "data", "site"): shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
shutil.copytree(ROOT / "tests/fixtures", tmp / "tests/fixtures")
def run(*a):
    r = subprocess.run([sys.executable, *a], cwd=tmp, capture_output=True, text=True); return r.returncode, r.stdout + r.stderr
def js(rel): p = tmp / rel; return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None
day = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["today_override"]
mf = tmp / f"state/brief/{day}.match.json"
import csv
thin = [r["Account"] if "Account" in r else next(iter(r.values())) for r in csv.DictReader(open(ROOT / "tests/fixtures/weekly_thin.csv", encoding="utf-8"))]

rc, o = run("scripts/weekly.py", "tests/fixtures/weekly_thin.csv")      # weekly.py directly: /start would first move the demo aside (WI-01)
m1 = js(f"state/brief/{day}.match.json")
check("setup: the thin one-CSV run writes a match file with a fingerprint of its 6 accounts", rc == 0 and m1 and m1["portfolio_accounts"] == 6 and m1["fingerprint"]["accounts"] == 6 and m1["fingerprint"]["brief_week"] == m1["week"], o[-200:])
thin_names = sorted({a["name"] for i in m1["items"] for a in i["accounts"]})
check("setup: thin accounts are named in that file", len(thin_names) >= 3, str(thin_names))
stale = mf.read_text(encoding="utf-8")

# the daily path for the same date, without deleting any state by hand
rc, o = run("scripts/start.py")
check("daily start.py: moves the thin match file aside to state/superseded/<date>/", rc == 0 and "Moved the earlier state/brief/" in o and list((tmp / "state/superseded" / day).glob("brief.match.*.json")), o[:300])
check("daily start.py: builds the match file for the 36 accounts", (js(f"state/brief/{day}.match.json") or {}).get("portfolio_accounts") == 36 and "brief match" in o)
for s in ("scripts/compute_risk.py score", "scripts/rank_actions.py", "scripts/health_status.py"): run(*s.split())

# now put the stale file back (what the live run still had) and build every reader
mf.write_text(stale, encoding="utf-8")
accs = {p.stem: json.loads(p.read_text(encoding="utf-8"))["name"] for p in (tmp / "data/accounts").glob("*.json")}
check("portfolio: 36 accounts, none of the thin names", len(accs) == 36 and not (set(thin_names) & set(accs.values())), str(thin_names))
rc1, _ = run("scripts/build_board.py"); rc2, _ = run("scripts/weekly_page.py")
page = (tmp / "site/weekly.html").read_text(encoding="utf-8"); board = (tmp / "site/board.html").read_text(encoding="utf-8")
pj = js(f"state/weekly/{day}.page.json"); bj = js(f"state/board/{day}.json") or {}
if not bj:
    import glob; g = sorted(glob.glob(str(tmp / "state/board/*.json"))); bj = json.load(open(g[-1], encoding="utf-8")) if g else {}
check("readers ran on the stale file", rc1 == 0 and rc2 == 0 and pj and bj)
bj_text = json.dumps(bj)
check("weekly page HTML names no thin account", not any(n in page for n in thin_names), str([n for n in thin_names if n in page]))
check("weekly page JSON names no thin account", not any(n in json.dumps(pj) for n in thin_names))
check("board JSON and HTML name no thin account", not any(n in bj_text or n in board for n in thin_names))
shown = [a for c in pj["brief"]["relevant"] for a in c["accounts"]]
check("every account shown in the brief section exists in data/accounts", all(a["account_id"] in accs and accs[a["account_id"]] == a["name"] for a in shown), str(shown[:3]))
check("the stale file was rebuilt for the 36 accounts", js(f"state/brief/{day}.match.json")["portfolio_accounts"] == 36 and js(f"state/brief/{day}.match.json")["fingerprint"]["accounts"] == 36)
sheet_ids = list(accs)[:6] + [a["account_id"] for a in shown]
bad = []
for aid in dict.fromkeys(sheet_ids):
    rc, o = run("scripts/fact_sheet.py", "--account", aid); txt = o + (tmp / f"drafts/{day}/{aid}.facts.json").read_text(encoding="utf-8")
    bad += [n for n in thin_names if n in txt]
check("fact sheets (accounts in the brief section and others) name no thin account", not bad, str(bad))

# the 36-account weekly page shows battle card text where the committed fictional card has it
week = json.loads((tmp / "data/inbox/brief/week.json").read_text(encoding="utf-8")); cards = {c["id"]: c for c in week["cards"]}
rel = {c["id"]: c for c in pj["brief"]["relevant"]}
check("36-account page: relevant cards exist", rel, str(list(rel)))
ok = True; detail = ""
for cid, c in rel.items():
    bc = c["battle_card"] or {}
    for k in ("customer_question", "talk_track", "why_it_matters", "next_step"):
        if cards[cid].get(k) and bc.get(k) != cards[cid][k]: ok = False; detail = f"{cid}.{k}"
check("36-account page: battle card text equals the committed card where it has it", ok, detail)
tt = next((cards[c]["talk_track"] for c in rel if cards[c].get("talk_track")), "")
check("36-account page HTML carries a talk track from the card", bool(tt) and tt.replace("'", "&#x27;") in page.replace("&amp;", "&") or tt in page, tt[:60])

# fingerprint mismatch: same portfolio, other brief week; and a tampered account list
import brief_match as bm
sys.path.insert(0, str(tmp / "scripts"))
def reader(code):
    r = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, 'scripts'); import json, brief_match as b; " + code], cwd=tmp, capture_output=True, text=True); return r.stdout.strip() or r.stderr[-300:]
rep = js(f"state/brief/{day}.match.json")
check("fingerprint: matching file reads back as ok", reader(f"print(b.load_report('{day}')[1])") == "ok")
t = dict(rep, fingerprint=dict(rep["fingerprint"], accounts_sha256="0" * 64)); mf.write_text(json.dumps(t), encoding="utf-8")
check("fingerprint: a different portfolio hash is rebuilt on read", reader(f"print(b.load_report('{day}')[1])") == "rebuilt" and js(f"state/brief/{day}.match.json")["fingerprint"] == rep["fingerprint"])
t = dict(rep, fingerprint=dict(rep["fingerprint"], brief_week="2026-01-05")); mf.write_text(json.dumps(t), encoding="utf-8")
check("fingerprint: a different brief week is rebuilt on read", reader(f"print(b.load_report('{day}')[1])") == "rebuilt")
t = {k: v for k, v in rep.items() if k != "fingerprint"}; mf.write_text(json.dumps(t), encoding="utf-8")
check("fingerprint: a file with no fingerprint is rebuilt on read", reader(f"print(b.load_report('{day}')[1])") == "rebuilt")
t = json.loads(json.dumps(rep)); t["items"][0]["accounts"].append({"account_id": "ghost", "name": "Ghost Co", "segment": "scale", "reason": "vendor", "detail": "x", "exposed_products": []}); mf.write_text(json.dumps(t), encoding="utf-8")
check("fingerprint: an entry whose id is not in data/accounts never comes back (rebuilt or dropped)", "Ghost Co" not in reader(f"print(json.dumps(b.load_report('{day}', rebuild=False)[0]))") and "Ghost Co" not in reader(f"print(json.dumps(b.load_report('{day}')[0]))"))
mf.write_text(json.dumps(dict(rep, fingerprint={"accounts_sha256": "x", "accounts": 1, "brief_week": "w"})), encoding="utf-8")
check("fingerprint: with rebuild off a mismatch is refused", reader(f"print(b.load_report('{day}', rebuild=False))") == "(None, 'different_run')")
(tmp / "data/inbox/brief/week.json").rename(tmp / "w.json"); caps = js("state/capabilities.json")
sc = bm.scrub(dict(rep, items=[dict(rep["items"][0], accounts=[{"account_id": "ghost", "name": "Ghost Co"}], relevant=True)]), accs)
check("scrub: a card left with no valid account row is not relevant", sc["items"][0]["relevant"] is False and sc["items"][0]["accounts"] == [])
rc, o = run("scripts/weekly_page.py"); pj3 = js(f"state/weekly/{day}.page.json")
check("no brief at all and a mismatched file: the page says the brief is not assessed (no brief this week, with the reason) and shows no card", rc == 0 and pj3["brief"]["available"] is False and "brief: not assessed (no brief this week:" in (tmp / "site/weekly.html").read_text(encoding="utf-8") and "data-card=" not in (tmp / "site/weekly.html").read_text(encoding="utf-8"))
print(f"\n{fails} failed" if fails else "\nall passed"); sys.exit(1 if fails else 0)
