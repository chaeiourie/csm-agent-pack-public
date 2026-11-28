#!/usr/bin/env python3
"""The change-watcher on a seeded second day, in throwaway copies of the repository.

Usage: python3 evals/check_watcher_run.py
Seeded day 2: five record changes on accounts that would otherwise be carried (a ticket, a timeline entry, a contact who
left, a new opportunity, a ticket whose text was edited), a new brief week on one vendor, and one renewal window crossed by
the calendar alone. Bar: every seeded account is reviewed, for the right reason (recall 100%). Reported, not barred: the
share of accounts reviewed on the seeded day and on a day with no change. Record-only accounts count as reviewed here;
the change-watcher agent may still mark some routine, so the shares are an upper bound.
"""
import csv, json, os, shutil, subprocess, sys, tempfile
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts")); import brief_match
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)
def run(repo, *args):
    r = subprocess.run([sys.executable, *args], cwd=repo, env={**os.environ, "CSM_KEEP_FINAL": "1"}, capture_output=True, text=True)
    if r.returncode: sys.exit(f"STOP: {' '.join(args)} failed in {repo}:\n{(r.stdout + r.stderr)[-800:]}")
    return r.stdout
def edit_csv(p, fn):
    with p.open(newline="", encoding="utf-8") as fh: rd = csv.DictReader(fh); cols, rows = rd.fieldnames, list(rd)
    with p.open("w", newline="", encoding="utf-8") as fh: w = csv.DictWriter(fh, fieldnames=cols); w.writeheader(); w.writerows(fn(rows))
def sub(p, old, new):
    t = p.read_text(encoding="utf-8"); assert old in t, (p, old); p.write_text(t.replace(old, new, 1), encoding="utf-8")

TMP = Path(tempfile.mkdtemp()); cfg = json.loads((ROOT / "config/company.json").read_text(encoding="utf-8"))
DAY1 = cfg["today_override"]; DAY2 = (date.fromisoformat(DAY1) + timedelta(days=1)).isoformat(); WINDOW = cfg["risk"]["renewal_window_days"]
DAY1_STEPS = (["scripts/ingest.py"], ["scripts/compute_metrics.py"], ["scripts/change_watch.py", "plan"], ["scripts/compute_risk.py", "score"], ["scripts/health_status.py"])
def make_base(name, mod=None):
    base = TMP / name
    shutil.copytree(ROOT, base, ignore=shutil.ignore_patterns(".git", "__pycache__", "evals", "outbox", "drafts", "decks", "actions"))
    for d in ("watch", "review_plan", "health", "risk"): shutil.rmtree(base / "state" / d, ignore_errors=True)
    if mod: mod(base)
    for args in DAY1_STEPS: run(base, *args)
    return base
base0 = make_base("base0")
accs = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (base0 / "data/accounts").glob("*.json")}
mets = {a: json.loads((base0 / f"data/metrics/{a}.json").read_text(encoding="utf-8")) for a in accs}

# the renewal crossing is set up before day 1, so day 2 changes nothing on the record
ren = next(a for a in sorted(accs) if accs[a]["segment"] == "scale" and mets[a].get("is_final_term_year") and accs[a].get("opportunities") is not None
           and not any("renew" in (o.get("type") or "").lower() for o in accs[a]["opportunities"]) and not any("renewal" in (t.get("subject") or "").lower() for t in accs[a].get("timeline") or []))
base = make_base("base", lambda b: edit_csv(b / "data/inbox/salesforce/accounts.csv",
                 lambda rows: [{**x, "Contract_End_Date__c": (date.fromisoformat(DAY1) + timedelta(days=WINDOW + 1)).isoformat()} if x["Id"] == ren else x for x in rows]))

def day2(name, base, seed=None):
    repo = TMP / name; shutil.copytree(base, repo); sub(repo / "config/company.json", f'"today_override": "{DAY1}"', f'"today_override": "{DAY2}"')
    if seed: seed(repo)
    for args in (["scripts/ingest.py"], ["scripts/compute_metrics.py"], ["scripts/change_watch.py", "plan"]): run(repo, *args)
    return json.loads((repo / f"state/review_plan/{DAY2}.json").read_text(encoding="utf-8"))

quiet = day2("quiet", base0)
seen = {x for e in quiet["accounts"].values() for x in e["reasons"]}
check("no-change day: only stale and always reviews", seen <= {"stale", "always"}, str(seen))

VENDOR = "Crewvane"
listers = {a for a, x in accs.items() if VENDOR in {brief_match.canonical(c, cfg) for c in x.get("competitors_present") or []}}
carried = [a for a, e in quiet["accounts"].items() if not e["review"] and a != ren and a not in listers]
gs = {a: (x.get("gainsight") or {}).get("gsid") for a, x in accs.items()}
E = next(a for a in carried if accs[a].get("tickets")); A, B, C, D = [a for a in carried if a != E][:4]
etk = accs[E]["tickets"][0]["id"]
def seed(repo):
    inbox = repo / "data/inbox"
    edit_csv(inbox / "tickets/cases.csv", lambda rows: rows + [{**rows[-1], "CaseNumber": "49001", "AccountId": A, "CreatedDate": DAY2, "ClosedDate": "", "Priority": "P2",
             "Status": "Open", "Subject": "seats not appearing in provisioning rule", "Description": "New seats are not appearing in provisioning rule since this morning."}])
    edit_csv(inbox / "gainsight/timeline.csv", lambda rows: rows + [{**rows[-1], "Activity_Id": "TL-SEED-1", "Company_Gsid": gs[B], "Type": "Call", "Activity_Date": DAY2,
             "Subject": "Budget review", "Notes": "Customer said finance asked every team to review tool spend next quarter."}])
    cid = next(c["email"] for c in accs[C]["contacts"])
    edit_csv(inbox / "salesforce/contacts.csv", lambda rows: [{**x, "Status__c": "Inactive"} if x["Email"] == cid else x for x in rows])
    edit_csv(inbox / "salesforce/opportunities.csv", lambda rows: rows + [{**(rows[-1] if rows else {}), "Id": "006SEED0001", "AccountId": D, "Name": "Add-on interest (fictional)",
             "Type": "Expansion", "StageName": "Qualification", "Amount": "", "CloseDate": "2027-02-01", "ForecastCategory": "Pipeline", "LastActivityDate": DAY2}])
    edit_csv(inbox / "tickets/cases.csv", lambda rows: [{**x, "Description": x["Description"] + " Update: now affecting the whole finance team."} if x["CaseNumber"] == etk else x for x in rows])
    pb = inbox / "brief/week.json"; w = json.loads(pb.read_text(encoding="utf-8")); card = dict(w["cards"][0])
    card.update(id="brief-seed-k1", vendor=VENDOR, title="Crewvane migration offer (fictional seeded card)", tests=["replace"])
    w.update(week=DAY2, built_at=f"{DAY2}T07:00:00+08:00", cards=w["cards"] + [card]); pb.write_text(json.dumps(w, indent=1), encoding="utf-8")
seeded = day2("seeded", base, seed)

want = {**{a: "record" for a in (A, B, C, D, E)}, ren: "clock", **{a: "market" for a in listers}}
check("setup: the seeds land on accounts carried on the no-change day, and a vendor some account lists", len({A, B, C, D, E}) == 5 and bool(listers))
for a, why in sorted(want.items()):
    e = seeded["accounts"][a]
    check(f"seeded {why}: {a} {accs[a]['name']} is reviewed for {why}", e["review"] and why in e["reasons"], f"{e['reasons']} {e['changes']}")
recall = sum(1 for a, why in want.items() if seeded["accounts"][a]["review"] and why in seeded["accounts"][a]["reasons"]) / len(want)
check("recall of seeded accounts is 100%", recall == 1.0, f"{recall:.0%}")
n = len(accs)
for label, p in (("seeded day 2", seeded), ("no-change day 2", quiet)):
    c = p["counts"]; print(f"share reviewed, {label}: {c['reviewed']} of {n} ({c['reviewed'] / n:.0%}); {p['summary']}")
print(f"seeded accounts: {len(want)} ({len(listers)} by the brief); record-only accounts awaiting the agent's call on the seeded day: {seeded['counts']['awaiting_triage']}")
shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
