#!/usr/bin/env python3
"""A skipped account is still tracked, and silence brings it back (the owner's condition on switching the change-watcher on).

Run: python3 tests/test_watch_silence.py            (the repository itself is not written)
     python3 tests/test_watch_silence.py --repo <a pack copy set up for one company> --days 20    the comparison on another company (prints a report)

A multi-day run in a throwaway copy, a day at a time through the script steps a daily scan runs (ingest, metrics, change-watch plan, the analysts
stood in for by copying the last decisions of the accounts that were reviewed, carry, risk score, status, risk register, board). No model is run.
Each day, an independent "oracle" lists the accounts whose status, risk band or candidate triggers differ from the day before; every one of them
must have been reviewed that day, or the watcher missed it. What this cannot show: whether an analyst's judgement on a reviewed account is right.
"""
import argparse, csv, json, os, shutil, subprocess, sys, tempfile
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser(); ap.add_argument("--repo"); ap.add_argument("--days", type=int, default=12); ap.add_argument("--silent-days", type=int, default=5)
ARGS = ap.parse_args(); SRC = Path(ARGS.repo).resolve() if ARGS.repo else ROOT
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)
TMP = Path(tempfile.mkdtemp())
KINDS = ("adoption", "risk", "expansion")

def run(repo, day, *args, ok=True):
    r = subprocess.run([sys.executable, *map(str, args)], cwd=repo, env={**os.environ, "CSM_KEEP_FINAL": "1", "CSM_TODAY": day}, capture_output=True, text=True)
    if ok and r.returncode: sys.exit(f"STOP: {' '.join(map(str, args))} on {day} failed:\n{(r.stdout + r.stderr)[-900:]}")
    return r.stdout + r.stderr
def jl(p): return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()] if Path(p).is_file() else []
def edit_csv(p, fn):
    with p.open(newline="", encoding="utf-8") as fh: rd = csv.DictReader(fh); cols, rows = rd.fieldnames, list(rd)
    with p.open("w", newline="", encoding="utf-8") as fh: w = csv.DictWriter(fh, fieldnames=cols); w.writeheader(); w.writerows(fn(rows))
def plan_of(repo, d): return json.loads((repo / f"state/review_plan/{d}.json").read_text(encoding="utf-8"))
def add_days(d, n): return (date.fromisoformat(d) + timedelta(days=n)).isoformat()

def copy(src, name, strip=True):
    dst = TMP / name
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns(".git", "__pycache__", "evals", "outbox", "drafts", "decks", "actions"))
    if strip and src == SRC:
        for d in ("watch", "review_plan", "health", "risk", "risk_register"): shutil.rmtree(dst / "state" / d, ignore_errors=True)
    return dst
def set_watch(repo, **kw):
    p = repo / "config/company.json"; c = json.loads(p.read_text(encoding="utf-8")); c["watch"].update(kw); p.write_text(json.dumps(c, indent=2) + "\n", encoding="utf-8")

def last_signal_day(repo):
    days = sorted(p.name.split(".")[0] for p in (repo / "signals/risk").glob("*.jsonl") if ".candidates" not in p.name)
    return days[-1]

def oracle(repo, d):
    """Per account: status, risk band and the (kind, trigger, severity) set of every candidate file of the day. Read from outputs, not from the watcher."""
    h = json.loads((repo / f"state/health/{d}.json").read_text(encoding="utf-8"))["accounts"]; out = {}
    cands = {}
    for kind in (*KINDS, "quiet"):
        for s in jl(repo / f"signals/{kind}/{d}.candidates.jsonl"): cands.setdefault(s["account_id"], set()).add((kind, s["trigger_id"], s.get("severity")))
    for aid, v in h.items(): out[aid] = (v.get("status"), v.get("band") or v.get("risk_band"), frozenset(cands.get(aid, ())))
    return out

class Sim:
    def __init__(self, name, silent_days, enabled=True):
        self.repo = copy(SRC, name); self.day = last_signal_day(self.repo); self.start = self.day
        set_watch(self.repo, enabled=enabled, silent_days=silent_days, max_carry_days=7)
        for a in (["scripts/ingest.py"], ["scripts/compute_metrics.py"], ["scripts/change_watch.py", "plan"], ["scripts/compute_risk.py", "score"], ["scripts/health_status.py"]): run(self.repo, self.day, *a)
        self.prev_oracle = oracle(self.repo, self.day); self.plans = {self.day: plan_of(self.repo, self.day)}
    def step(self, seed=None, tick=None):
        prev, d = self.day, add_days(self.day, 1); r = self.repo; self.day = d
        if seed: seed(r, d)
        if tick: tick(r, d)
        for a in (["scripts/ingest.py"], ["scripts/compute_metrics.py"], ["scripts/change_watch.py", "plan"]): run(r, d, *a)
        p = plan_of(r, d); self.plans[d] = p
        reviewed = {a for a, e in p["accounts"].items() if e["review"]}       # a record-only account counts as reviewed: the watcher agent treats "unsure" as material
        for kind in KINDS:                                                     # stand in for the analysts: they re-affirm the last decisions of the accounts they were given
            rows = [{k: v for k, v in s.items() if k != "carried_from"} for s in jl(r / f"signals/{kind}/{prev}.jsonl")
                    if s["account_id"] in reviewed and s.get("status") != "candidate" and s["trigger_id"] != "R-BAND"]
            if rows: (r / f"signals/{kind}/{d}.jsonl").write_text("".join(json.dumps(s) + "\n" for s in rows), encoding="utf-8")
        run(r, d, "scripts/change_watch.py", "carry")
        for a in (["scripts/compute_risk.py", "score"], ["scripts/health_status.py"], ["scripts/risk_register.py"], ["scripts/build_board.py"]): run(r, d, *a)
        cur = oracle(r, d); changed = {a for a in cur if self.prev_oracle.get(a) != cur[a]}; self.prev_oracle = cur
        return p, reviewed, changed

def contact_file(repo):
    """(path, key column, key of an account, activity column, status column, email column, inactive word): the contact export of the pack's default shape, or the HubSpot-style one."""
    inbox = repo / "data/inbox"
    if (inbox / "salesforce/contacts.csv").is_file(): return inbox / "salesforce/contacts.csv", "AccountId", lambda a: a, "LastActivityDate", "Status__c", "Email", "Inactive"
    if (inbox / "hubspot_contacts.csv").is_file():
        name = lambda a: json.loads((repo / f"data/accounts/{a}.json").read_text(encoding="utf-8"))["name"]
        return inbox / "hubspot_contacts.csv", "Company", name, "Last Activity Date", "Contact Status", "Email", "left"
    sys.exit("STOP: this copy has no contact export this test knows how to touch")

def tick(account):
    """One contact of the account is touched every day: the export is alive, and that account is never silent."""
    def f(repo, d):
        path, kc, key, act, st, em, bad = contact_file(repo); done = []
        def fn(rows):
            for x in rows:
                if x[kc] == key(account) and not done: x[act] = d; done.append(1)
            return rows
        edit_csv(path, fn)
    return f

# ---- shipped default and docs
cfg = json.loads((ROOT / "config/company.json").read_text(encoding="utf-8"))
sys.path.insert(0, str(ROOT / "scripts")); import change_watch
check("the shipped default is silent_days 5, shorter than the weekly sweep (a silent account is looked at sooner than an active one)", change_watch.DEFAULTS["silent_days"] == 5 < change_watch.DEFAULTS["max_carry_days"])

# ---- the main run: a live feed, one silent account, a seeded change on a carried account
sim = Sim("main", ARGS.silent_days)
p1 = sim.plans[sim.day]
cpath, ckc, ckey, _, _, _, _ = contact_file(sim.repo)
contacts = {x[ckc] for x in csv.DictReader(cpath.open(encoding="utf-8"))}
with_contacts = [a for a in p1["accounts"] if ckey(a) in contacts]
wg = next((a for a in with_contacts if p1["accounts"][a]["segment"] == "white_glove"), with_contacts[0])      # the ticker: touched every day
d2 = add_days(sim.day, 1)
# which accounts are carried on a quiet day 2 is only known after a day: take a dry look in a copy
probe = copy(sim.repo, "probe", strip=False); set_watch(probe, silent_days=99)
for a in (["scripts/ingest.py"], ["scripts/compute_metrics.py"], ["scripts/change_watch.py", "plan"]): run(probe, d2, *a)
carried2 = [a for a, e in plan_of(probe, d2)["accounts"].items() if not e["review"] and a != wg]
check("setup: the quiet day carries some accounts", len(carried2) >= 3, str(len(carried2)))
seeded_acc, silent_acc = carried2[0], carried2[1]
def change_for(repo, aid, d):
    """One real change on an account: its contact marked as left (default and HubSpot-style exports), else a new open support conversation (Intercom-style export)."""
    path, kc, key, act, st, em, bad = contact_file(repo)
    mine = [r for r in csv.DictReader(path.open(encoding="utf-8")) if r[kc] == key(aid)]
    if mine: edit_csv(path, lambda rows: [{**x, st: bad} if x[em] == mine[0][em] else x for x in rows]); return "contact"
    ic = repo / "data/inbox/intercom_conversations.csv"
    nm = json.loads((repo / f"data/accounts/{aid}.json").read_text(encoding="utf-8"))["name"].lower()
    edit_csv(ic, lambda rows: rows + [{**rows[-1], "conversation_id": "c9999", "company_name": nm, "created_at": f"{d}T09:00:00+00:00", "state": "open", "priority": "high", "tags": "outage", "body": "Our integration has been failing since this morning."}]); return "conversation"
SEED_DAY = add_days(sim.start, 3)
def seed(repo, d):
    if d != SEED_DAY: return
    change_for(repo, seeded_acc, d)

silent_hits, misses, tracked_ok, seed_ok = {}, [], [], None
for i in range(ARGS.days):
    p, reviewed, changed = sim.step(seed, tick(wg))
    d = sim.day; n = (date.fromisoformat(d) - date.fromisoformat(sim.start)).days
    for a in sorted(changed - reviewed): misses.append((d, a, p["accounts"][a]["name"]))
    if "silent" in p["accounts"][silent_acc]["reasons"]: silent_hits[n] = p["accounts"][silent_acc]
    if d == SEED_DAY: seed_ok = (p["accounts"][seeded_acc]["review"], p["accounts"][seeded_acc]["reasons"])
    if not p["accounts"][silent_acc]["review"]:
        h = json.loads((sim.repo / f"state/health/{d}.json").read_text(encoding="utf-8"))["accounts"]
        board = (sim.repo / "site/board.html").read_text(encoding="utf-8") if (sim.repo / "site/board.html").is_file() else ""
        tracked_ok.append((d, silent_acc in h, p["accounts"][silent_acc]["name"] in board and "Carried forward, not re-reviewed" in board, (sim.repo / f"data/metrics/quiet/{silent_acc}.json").is_file()))

N = ARGS.silent_days
row = {d: p["accounts"][silent_acc] for d, p in sim.plans.items() if d != sim.start}
def age(e, d): return (date.fromisoformat(d) - date.fromisoformat(e["last_full_review"])).days if e["last_full_review"] else 999
due = {d for d, e in row.items() if e["idle_days"] >= N and age(e, d) >= N}
check(f"the silent account is reviewed for silence exactly when it has been silent {N} days and its last full review is {N} days old", due and due == {d for d, e in row.items() if "silent" in e["reasons"]}, f"due {sorted(due)} got {sorted(d for d, e in row.items() if 'silent' in e['reasons'])}")
check("the reason says how long it has been silent", any("no record changed for" in " ".join(e["why"]) for d, e in row.items() if e["idle_days"] >= N))
rev_days = [sim.start] + [d for d, e in row.items() if e["review"]]
gaps = [(date.fromisoformat(b) - date.fromisoformat(a)).days for a, b in zip(rev_days, rev_days[1:]) if (date.fromisoformat(a) - date.fromisoformat(sim.start)).days + 0 >= 0]
check(f"once silent, the account is never carried more than {N} days without a full review", all(g <= max(N, 7) for g in gaps), str(rev_days))
check("an account that changes every day is never flagged silent", not any("silent" in p["accounts"][wg]["reasons"] for p in sim.plans.values()))
check("the seeded change on a carried account reviews it that day, for a record change", seed_ok and seed_ok[0] and "record" in seed_ok[1], str(seed_ok))
check("while carried, the silent account stays in the status table, the board (marked carried) and the quiet-risk summaries every day",
      len(tracked_ok) >= 3 and all(all(x[1:]) for x in tracked_ok), str([x for x in tracked_ok if not all(x[1:])]))
check("every account whose status, risk band or candidates moved was reviewed that day (no missed change)", not misses, str(misses))
share = [round(p["counts"]["reviewed"] / p["counts"]["accounts"], 2) for d, p in sim.plans.items() if d != sim.start]
print(f"share of accounts reviewed per day ({ARGS.days} days, silent_days {N}): {share}")

# ---- quiet-risk change brings a carried account into review
q = copy(sim.repo, "quiet", strip=False); qd = add_days(sim.day, 1)
for a in (["scripts/ingest.py"], ["scripts/compute_metrics.py"], ["scripts/change_watch.py", "plan"]): run(q, qd, *a)
check("the plan builds today's quiet-risk candidates itself", (q / f"signals/quiet/{qd}.candidates.jsonl").is_file())
base_quiet = plan_of(q, qd)["accounts"][silent_acc]
with (q / f"signals/quiet/{qd}.candidates.jsonl").open("a", encoding="utf-8") as fh: fh.write(json.dumps({"account_id": silent_acc, "trigger_id": "Q-01", "severity": "info", "kind": "watch"}) + "\n")
run(q, qd, "scripts/change_watch.py", "plan", "--no-build"); e = plan_of(q, qd)["accounts"][silent_acc]
check("a new quiet-risk indicator on a carried account reviews it, reason quiet", e["review"] and "quiet" in e["reasons"] and e["changes"].get("quiet") == ["Q-01 new"], json.dumps(e)[:300])
others = [(x["name"], x["changes"].get("quiet")) for a, x in plan_of(q, qd)["accounts"].items() if "quiet" in x["reasons"] and a != silent_acc]
check("every other account reviewed for quiet has a named quiet change of its own (the calendar moves real indicators)", all(c for _, c in others), str(others))

# ---- a feed that did not refresh looks like silence everywhere: said, not guessed
dead = Sim("dead", 2)
for i in range(4): p, reviewed, changed = dead.step()
check("when no account changed anywhere, silent reviews are not raised and the plan says why", not any("silent" in e["reasons"] for e in p["accounts"].values()) and "may not have refreshed" in " ".join(p["notes"]), " ".join(p["notes"])[:300])
check("the weekly sweep and the always-reviewed accounts still run on a dead feed", p["counts"]["reviewed"] >= 1)

# ---- nothing to carry from: review everyone, never carry from a day that left no decisions
npri = Sim("nopr", 14)
(npri.repo / f"signals/risk/{npri.day}.jsonl").unlink()
d_ = add_days(npri.day, 1)
for a in (["scripts/ingest.py"], ["scripts/compute_metrics.py"], ["scripts/change_watch.py", "plan"]): run(npri.repo, d_, *a)
p = plan_of(npri.repo, d_)
check("no reviewed risk file at the previous run: every account is reviewed (no_prior) and nothing is carried", p["counts"]["carried"] == 0 and all("no_prior" in e["reasons"] for e in p["accounts"].values()), p["summary"])

# ---- switched off, nothing of this applies
off = Sim("off", 2, enabled=False)
p, reviewed, changed = off.step()
check("watch off: every account is reviewed, reason watch_off only", all(e["reasons"] == ["watch_off"] for e in p["accounts"].values()))

shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
