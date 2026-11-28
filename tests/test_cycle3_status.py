#!/usr/bin/env python3
"""Cycle 3, area h2: status words, champion-left from text, silence that scores, open or closed unknown, plain days, R-10 first.
Run: python3 tests/test_cycle3_status.py   (the repository itself is not written)
"""
import json, re, shutil, subprocess, sys, tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

import status_words as sw, compute_risk as CR, plain, keyword_hits as KH
from common import company
cfg = company(); rk = cfg["risk"]; day = cfg["today_override"]; now = date.fromisoformat(day)

# 1. one reading of an export value, whatever its case or spacing
for v in ("Active", "active", " ACTIVE ", "Current"): check(f"contact status {v!r} is active", sw.contact_active({"status": v}))
for v in ("Left", "inactive", "Former employee", "left_company"): check(f"contact status {v!r} is not active", not sw.contact_active({"status": v}))
check("no status is active", sw.contact_active({"status": None}) and sw.contact_active({}))
check("role Executive_Sponsor / champion read as champion roles", sw.role_is_champion({"role": "Executive_Sponsor"}) and sw.role_is_champion({"role": " CHAMPION"}))
check("priority p1 / Sev 1 / Critical is P1", all(sw.is_p1(x) for x in ("p1", "P1 ", "Sev 1", "critical")) and not sw.is_p1("P2") and not sw.is_p1(None))
check("ticket status Closed/closed", not sw.ticket_is_open({"status": "CLOSED"}) and sw.ticket_is_open({"status": "open"}))
check("open state unknown with no status or closed column", not sw.open_state_known([{"id": "1", "status": None, "closed": None}]) and sw.open_state_known([{"status": "open"}]))

# 2. R-04 from a lowercase-active export raises nothing; from text it raises a labelled candidate
def one(contacts, timeline=None, tickets=None, segment="white_glove", m=None):
    a = {"account_id": "A1", "name": "Acme", "segment": segment, "contacts": contacts, "timeline": timeline or [], "tickets": tickets, "calls": [], "renewal": {"date": "2027-03-01", "source": "x"},
         "opportunities": [], "products_owned": [], "competitors_present": []}
    status = {u: {"status": "active"} for u in ("R-01", "R-02", "R-03", "R-04", "R-05", "R-07", "R-10")}
    pats = KH.patterns(cfg)
    hits = KH.hits_for(a, cfg, {"A1": tickets or []}, pats)
    out, _ = CR.candidates_for(a, m or {}, status, cfg, now, hits, [], "final", None, {"A1": tickets or []})
    return out
ch = {"role": "Champion", "status": "active", "email": "c@x.example", "last_activity": day}
check("a lowercase 'active' champion raises no R-04", not [s for s in one([ch]) if s["trigger_id"] == "R-04"])
left = one([{**ch, "status": "Left"}]); check("a champion with status Left raises R-04", any(s["trigger_id"] == "R-04" for s in left))
r4 = [s for s in one([ch], timeline=[{"date": day, "type": "Note", "subject": "Our champion left in December", "notes": ""}]) if s["trigger_id"] == "R-04"]
check("'champion left' in a timeline entry raises R-04 with its source label", len(r4) == 1 and r4[0]["evidence"][0].get("label") and "timeline" in r4[0]["summary"], str(r4)[:200])
r4t = [s for s in one([ch], tickets=[{"id": "9", "created": day, "subject": "Update: the champion has left the company", "description": "", "priority": "P3", "status": "Open"}]) if s["trigger_id"] == "R-04"]
check("'champion has left' in a ticket raises R-04", len(r4t) == 1)
txt, _ = CR.score_account([{"signal_id": "s", "account_id": "A1", "trigger_id": "R-04", "severity": "high", "status": "confirmed", "evidence": [{"source": "timeline", "date": day, "quote": "q"}]}], rk, now)
check("a confirmed R-04 from text scores its full points", txt == rk["triggers"]["R-04"]["points"], str(txt))

# 3. a white-glove silence longer than the decay window still scores
sig = [s for s in one([ch], m={"days_since_last_touch": 70}) if s["trigger_id"] == "R-05"]
check("R-05 for 70 days of silence is dated the run day (so decay does not zero it)", len(sig) == 1 and sig[0]["evidence"][0]["date"] == day, str(sig)[:200])
sc, _ = CR.score_account([{**sig[0], "status": "confirmed"}], rk, now) if sig else (0, None)
check("and it scores its points", sc == rk["triggers"]["R-05"]["points"], str(sc))

# 4. R-07 with no status column says open or closed is not available, never 'None' or 'still open'
tk = [{"id": "1", "created": day, "priority": "P1", "status": None, "closed": None, "subject": "Sends failing"}, {"id": "2", "created": day, "priority": "p1", "status": None, "closed": None, "subject": "Down"}]
r7 = [s for s in one([ch], tickets=tk, m={"p1_90d": 2, "p1_open": 2, "oldest_open_ticket_days": 99}) if s["trigger_id"] == "R-07"]
txt7 = json.dumps(r7)
check("R-07 says open or closed: not available", len(r7) == 1 and "not available" in r7[0]["summary"] and "still open" not in txt7 and "None" not in txt7, txt7[:300])
tk2 = [{**t, "status": "Open"} for t in tk]
r7b = [s for s in one([ch], tickets=tk2, m={"p1_90d": 2, "p1_open": 2, "oldest_open_ticket_days": 99}) if s["trigger_id"] == "R-07"]
check("with a status column it still says still open", len(r7b) == 1 and "still open" in r7b[0]["summary"])

# 5. budget words and champion words reach the scan
for text, g in (("Owner asked for a cheaper plan", "budget"), ("the payroll manager left in December", "champion_change")):
    pat = KH.patterns(cfg)[g]; pat = pat if isinstance(pat, tuple) else (pat,)
    check(f"{g}: {text!r} is a keyword hit", any(p.search(text) for p in pat))

# 6. plain days
check("1 day, 2 days", plain.days(1) == "1 day" and plain.days(2) == "2 days" and plain.days(0) == "0 days")

# 7. compute_risk candidates refuses when reviewed decisions exist
tmp = Path(tempfile.mkdtemp()); cp = tmp / "r"
shutil.copytree(ROOT, cp, ignore=shutil.ignore_patterns(".git", "state", "__pycache__"), dirs_exist_ok=False)
env = {"PATH": "/usr/bin:/bin:/usr/local/bin", "HOME": str(tmp)}
def run(*a): p = subprocess.run([sys.executable, *a], cwd=cp, capture_output=True, text=True, env=env); return p.returncode, p.stdout + p.stderr
run("scripts/ingest.py"); run("scripts/compute_metrics.py")
fin = cp / f"signals/risk/{day}.jsonl"; fin.parent.mkdir(parents=True, exist_ok=True)
if not fin.is_file(): fin.write_text('{"signal_id":"x"}\n', encoding="utf-8")
rc, out = run("scripts/compute_risk.py", "candidates")
check("candidates refuses when a reviewed file exists and says why", rc != 0 and "--force" in out and fin.is_file() and not (cp / "state/superseded").exists(), out[-200:])
rc, out = run("scripts/compute_risk.py", "candidates", "--force")
check("--force moves it aside", rc == 0 and (cp / "state/superseded").exists(), out[-200:])
shutil.rmtree(tmp, ignore_errors=True)

# 8. exit language leads its account and is never queued behind another action
import copy, rank_actions as R
from common import accounts, today
sigs, _ = R.collect(today().isoformat()); accs = accounts()
ex = [x for x in sigs if x["trigger_id"] == "R-10" and x["severity"] != "low"]
if ex:
    aid = ex[0]["account_id"]; c2 = copy.deepcopy(cfg); c2["ranking"]["open_actions_per_account"] = {"white_glove": 1, "scale": 1}
    acts = R.build(sigs, accs, c2, today(), {}, {}); mine = [a for a in acts if a["account_id"] == aid]
    r10 = next(a for a in mine if a["trigger_id"] == "R-10")
    check("R-10 is open and first on its account even with a budget of one", r10["state"] == "open" and r10["rank"] == min(a["rank"] for a in mine))
    import check_playbooks
    check("its play is exit-risk-response once that playbook exists", r10["play"] == "exit-risk-response" or not check_playbooks.load("exit-risk-response"))
check("a volume company's true-up step is worded in its volume (no licence)", "licence" not in (plain.over_allowance_words() if plain.VOLUME else ""))
check("'Context not yet classified' is not shown to the CSM", "classified" not in plain.summary("Keyword hit (x) in tickets 1. Context not yet classified."))

print("\ncycle 3 status: all passed" if not fails else f"\n{len(fails)} failed")
sys.exit(1 if fails else 0)
