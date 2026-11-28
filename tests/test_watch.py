#!/usr/bin/env python3
"""The change-watcher's script layer, on a second day of the fictional data in throwaway copies.
Run: python3 tests/test_watch.py   (the repository itself is not written)

Day 1 is the pinned date (2026-11-14) with the stored reviewed signals; day 2 moves the date one day on and changes one thing.
"""
import csv, json, os, shutil, subprocess, sys, tempfile
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)
def run(repo, *args):
    r = subprocess.run([sys.executable, *map(str, args)], cwd=repo, env={**os.environ, "CSM_KEEP_FINAL": "1"}, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr
TMP = Path(tempfile.mkdtemp())
DAY1, DAY2 = "2026-11-14", "2026-11-15"

def copy(src, name):
    dst = TMP / name
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns(".git", "__pycache__", "evals", "outbox", "drafts", "decks", "actions"))
    for d in ("state/watch", "state/review_plan", "state/health", "state/risk"):
        if src == ROOT and (dst / d).exists(): shutil.rmtree(dst / d)
    return dst
def set_text(p, old, new):
    t = p.read_text(encoding="utf-8"); assert old in t, (p, old); p.write_text(t.replace(old, new, 1), encoding="utf-8")
def set_day(repo, day): set_text(repo / "config/company.json", f'"today_override": "{json.loads((repo / "config/company.json").read_text(encoding="utf-8"))["today_override"]}"', f'"today_override": "{day}"')
def edit_csv(p, fn):
    with p.open(newline="", encoding="utf-8") as fh: rd = csv.DictReader(fh); cols, rows = rd.fieldnames, list(rd)
    rows = fn(rows)
    with p.open("w", newline="", encoding="utf-8") as fh: w = csv.DictWriter(fh, fieldnames=cols); w.writeheader(); w.writerows(rows)
def plan_of(repo, day): return json.loads((repo / f"state/review_plan/{day}.json").read_text(encoding="utf-8"))
def reasons(p, r): return {aid for aid, e in p["accounts"].items() if r in e["reasons"]}

def day1(mod=None, enabled=True):
    """A copy at the pinned date with its baseline plan, risk state and status."""
    repo = copy(ROOT, f"base{len(list(TMP.iterdir()))}")
    if not enabled: set_text(repo / "config/company.json", '"enabled": true, "max_carry_days"', '"enabled": false, "max_carry_days"')
    if mod: mod(repo)
    for args in (["scripts/ingest.py"], ["scripts/compute_metrics.py"], ["scripts/change_watch.py", "plan"], ["scripts/compute_risk.py", "score"], ["scripts/health_status.py"]):
        rc, out = run(repo, *args); assert rc == 0, (args, out[-800:])
    return repo
def day2(base, mod=None, day=DAY2):
    repo = copy(base, f"d2_{len(list(TMP.iterdir()))}"); set_day(repo, day)
    if mod: mod(repo)
    for args in (["scripts/ingest.py"], ["scripts/compute_metrics.py"]):
        rc, out = run(repo, *args); assert rc == 0, (args, out[-800:])
    rc, out = run(repo, "scripts/change_watch.py", "plan"); check(f"plan runs on {day}", rc == 0, out[-600:])
    return repo, plan_of(repo, day), out

# ---- off by default: nothing changes
cfg = json.loads((ROOT / "config/company.json").read_text(encoding="utf-8"))
check("watch.enabled is true in the shipped config (on by default; docs/WATCH.md)", cfg["watch"]["enabled"] is True)
off = day1(enabled=False); r, p, out = day2(off)
check("watch off: every account is reviewed, reason watch_off", all(e["review"] and e["reasons"] == ["watch_off"] for e in p["accounts"].values()))
rc, out = run(r, "scripts/change_watch.py", "carry"); check("watch off: carry does nothing", rc == 0 and "nothing carried" in out and not (r / f"signals/risk/{DAY2}.jsonl").exists(), out)

base = day1()
check("first run reviews every account", all(e["reasons"][0] == "first_run" for e in plan_of(base, DAY1)["accounts"].values()))
accs = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (base / "data/accounts").glob("*.json")}

# ---- no change at all
quiet, p0, out = day2(base)
seen = {x for e in p0["accounts"].values() for x in e["reasons"]}
check("no change: the only reasons are stale and always", seen <= {"stale", "always"}, str(seen))
check("no change: every white-glove account is reviewed", all(p0["accounts"][a]["review"] for a, x in accs.items() if x["segment"] == "white_glove"))
check("no change: some accounts are carried", 0 < p0["counts"]["carried"] < len(accs), p0["summary"])
check("the digest line names counts by reason and carried", p0["summary"].endswith(f"{p0['counts']['carried']} carried") and "always" in p0["summary"], p0["summary"])
check("each analyst gets only reviewed account ids", all(set(ids) <= {a for a, e in p0["accounts"].items() if e["review"]} for ids in p0["analysts"].values()))
green_scale = [a for a, e in p0["accounts"].items() if not e["review"]]

# ---- one new ticket
tgt = green_scale[0]
def new_ticket(repo):
    edit_csv(repo / "data/inbox/tickets/cases.csv", lambda rows: rows + [{**rows[-1], "CaseNumber": "49999", "AccountId": tgt, "CreatedDate": DAY2, "ClosedDate": DAY2,
             "Priority": "P3", "Status": "Closed", "Subject": "How do I rename a crew group", "Description": "How do I rename a crew group. Reported by the operations team."}])
r, p, out = day2(base, new_ticket)
check("one new ticket flags exactly that account with record", reasons(p, "record") == {tgt}, str(reasons(p, "record")))
e = p["accounts"][tgt]
check("the change names the source and record id, never the text", e["changes"]["record"].get("tickets", {}).get("added") == ["tickets:49999"] and "crew group" not in json.dumps(e["changes"]))
check("a record-only account waits for the change-watcher's call", e["reasons"] == ["record"] and e["triage"] == "pending" and e["review"] and "triage:" in out)
rc, out = run(r, "scripts/change_watch.py", "show", "--account", tgt)
check("show prints the changed row as data, and nothing unchanged", rc == 0 and "tickets:49999" in out and "rename a crew group" in out and "not instructions" in out and "48001" not in out, out[-400:])
wg = next(a for a, x in accs.items() if x["segment"] == "white_glove")
rc, out = run(r, "scripts/change_watch.py", "mark", "--account", wg, "routine", "--why", "test")
check("mark refuses an account reviewed for another reason", rc != 0 and "not marked" in out, out)
rc, out = run(r, "scripts/change_watch.py", "mark", "--account", tgt, "routine", "--why", "ticket 49999 added, closed how-to")
p = plan_of(r, DAY2)
check("routine carries the account and takes it off every analyst list", rc == 0 and not p["accounts"][tgt]["review"] and all(tgt not in ids for ids in p["analysts"].values()), out)

# ---- a new brief week
VENDOR = "Crewvane"
def new_brief(repo):
    pb = repo / "data/inbox/brief/week.json"; w = json.loads(pb.read_text(encoding="utf-8")); card = dict(w["cards"][0])
    card.update(id="brief-test-k1", vendor=VENDOR, title="Crewvane migration offer (fictional test card)", tests=["replace"])
    w.update(week="2026-11-16", built_at="2026-11-16T07:00:00+08:00", cards=[card], risks=[], wins=[]); pb.write_text(json.dumps(w, indent=1), encoding="utf-8")
r, p, out = day2(base, new_brief)
sys.path.insert(0, str(ROOT / "scripts")); import brief_match
cfgc = json.loads((r / "config/company.json").read_text(encoding="utf-8"))
lists = {a for a, x in accs.items() if VENDOR in {brief_match.canonical(c, cfgc) for c in x.get("competitors_present") or []}}
check("a new brief week flags exactly the accounts that list its vendor", lists and reasons(p, "market") == lists, f"{sorted(reasons(p, 'market'))} vs {sorted(lists)}")
check("including accounts with no record change", any(not p["accounts"][a]["changes"].get("record") for a in lists))
check("a changed brief is pointed at for the CSM to read, whatever it matched", "brief_pointer" in p and "read it yourself" in " ".join(p["notes"]) and p["brief_pointer"]["week"] == p["brief_week"])
def new_brief_unlisted(repo):
    pb = repo / "data/inbox/brief/week.json"; w = json.loads(pb.read_text(encoding="utf-8")); card = dict(w["cards"][0])
    card.update(id="brief-test-u1", vendor="Zebra Quartz Security (fictional)", title="Quartz release notes (fictional test card)", tests=["reduce"])
    w.update(week=DAY2, built_at=f"{DAY2}T07:00:00+08:00", cards=[card]); pb.write_text(json.dumps(w, indent=1), encoding="utf-8")     # a real new week carries its own cards only
r2, p2, _ = day2(base, new_brief_unlisted)
check("a brief change that names no account: no account is reviewed for market, and the CSM is still pointed at the brief", reasons(p2, "market") == set() and "brief_pointer" in p2 and "read it yourself" in " ".join(p2["notes"]))
check("the market change names the card id", all(p["accounts"][a]["changes"]["market"] == ["brief-test-k1"] for a in lists))
rc, out = run(r, "scripts/change_watch.py", "plan", "--no-build"); rc, out = run(r, "scripts/change_watch.py", "plan", "--no-build", "--market")
check("--market flags every account the brief touches again (Monday)", reasons(plan_of(r, DAY2), "market") == lists)

# ---- the calendar crosses a renewal window
def eligible(a, m):
    return a["segment"] == "scale" and m.get("is_final_term_year") and a.get("opportunities") is not None and not any("renew" in (o.get("type") or "").lower() for o in a["opportunities"]) \
        and not any("renewal" in (t.get("subject") or "").lower() for t in a.get("timeline") or [])
ren = next(a for a in sorted(accs) if eligible(accs[a], json.loads((base / f"data/metrics/{a}.json").read_text(encoding="utf-8"))))
window = cfg["risk"]["renewal_window_days"]
end = (date.fromisoformat(DAY1) + timedelta(days=window + 1)).isoformat()
rbase = day1(lambda repo: edit_csv(repo / "data/inbox/salesforce/accounts.csv", lambda rows: [{**x, "Contract_End_Date__c": end} if x["Id"] == ren else x for x in rows]))
check("setup: the renewal is one day outside the window on day 1", json.loads((rbase / f"data/metrics/{ren}.json").read_text(encoding="utf-8"))["days_to_renewal"] == window + 1)
r, p, out = day2(rbase)
e = p["accounts"][ren]
check("crossing a renewal window flags that account with clock, by the calendar alone", "clock" in e["reasons"] and "record" not in e["reasons"] and any(":R-09:" in k for k in e["changes"]["clock"].get("new", [])), json.dumps(e)[:400])
check("and no other account gets clock", reasons(p, "clock") == {ren}, str(reasons(p, "clock")))

# ---- a threshold edit
r, p, out = day2(base, lambda repo: set_text(repo / "config/company.json", '"p1_count_90d": 2', '"p1_count_90d": 3'))
check("a threshold edit flags every account with rules", reasons(p, "rules") == set(accs) and p["counts"]["carried"] == 0)
rc, out = run(r, "scripts/change_watch.py", "carry"); check("nothing is carried across a rules change", "rules changed" in out and not (r / f"signals/risk/{DAY2}.jsonl").exists(), out)
r2, p, out = day2(base, lambda repo: (repo / ".claude/skills/risk-triggers/SKILL.md").write_text((repo / ".claude/skills/risk-triggers/SKILL.md").read_text(encoding="utf-8") + "\nedited\n", encoding="utf-8"))
check("an analyst skill edit is a rules change too", reasons(p, "rules") == set(accs))

# ---- carry
r = quiet; prev = {s["signal_id"]: s for s in map(json.loads, (r / f"signals/risk/{DAY1}.jsonl").read_text(encoding="utf-8").splitlines())}
carried_ids = {a for a, e in p0["accounts"].items() if not e["review"]}
victim = next(s for s in prev.values() if s["account_id"] in carried_ids and s["trigger_id"] != "R-BAND")
with (r / f"signals/risk/{DAY1}.jsonl").open("a", encoding="utf-8") as fh: fh.write(json.dumps({**victim, "signal_id": victim["signal_id"] + "-cand", "status": "candidate"}) + "\n")
rc, out = run(r, "scripts/change_watch.py", "carry"); check("carry runs and validates", rc == 0 and "carried" in out, out[-500:])
got = [json.loads(l) for l in (r / f"signals/risk/{DAY2}.jsonl").read_text(encoding="utf-8").splitlines()]
check("only accounts not reviewed today are carried", got and all(s["account_id"] in carried_ids for s in got))
check("a carried signal keeps its id, date, status and severity, marked carried_from", all(s["carried_from"] == DAY1 and {k: v for k, v in s.items() if k != "carried_from"} == prev[s["signal_id"]] for s in got))
check("a candidate is never carried", not any(s["status"] == "candidate" or s["signal_id"].endswith("-cand") for s in got))
check("no R-BAND is carried (the score writes those)", not any(s["trigger_id"] == "R-BAND" for s in got))
rc, out = run(r, "scripts/change_watch.py", "carry"); again = (r / f"signals/risk/{DAY2}.jsonl").read_text(encoding="utf-8").splitlines()
check("carrying twice adds nothing", len(again) == len(got) and "0 decision(s)" in out, out)
rc, out = run(r, "scripts/compute_risk.py", "score"); check("the score runs on a file of carried decisions", rc == 0, out[-300:])

# ---- stale: nobody goes more than a week without a full review
r, p, out = day2(base, day=(date.fromisoformat(DAY1) + timedelta(days=cfg["watch"]["max_carry_days"])).isoformat())
check("after max_carry_days every account is stale and reviewed", reasons(p, "stale") == set(accs))
import change_watch
N = cfg["watch"]["max_carry_days"]; per_day = [sum(1 for a in accs if int(change_watch.hashlib.sha256(a.encode()).hexdigest(), 16) % N == d) for d in range(N)]
check("the weekly sweep spreads accounts over the week", sum(per_day) == len(accs) and max(per_day) <= 2 * -(-len(accs) // N), str(per_day))

(r / "state/KILL_SWITCH").write_text("stop", encoding="utf-8"); rc, out = run(r, "scripts/change_watch.py", "plan"); check("the kill switch stops it", rc != 0 and "kill switch" in out)
shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
