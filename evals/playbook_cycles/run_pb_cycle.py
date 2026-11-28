#!/usr/bin/env python3
"""Playbook cycles: random portfolios with seeded wins and traps, run end to end, checked against invariants (docs/WINS.md).

  python3 evals/playbook_cycles/run_pb_cycle.py --cycle <n> --runs <k> --seed <s> [--keep <dir>]
      -> evals/runs/playbook_cycles/cycle<n>.json ; with --keep, each run's working copy stays in <dir>/run<i> for agent threads

Each run: a random shape (tableau, split, daily 35 days) from scripts/generate_history_pack.py, then traps:
  licence_cut   a control account's licensed count drops by a quarter half-way through, activated unchanged (the % rises: not a win)
  p1_on_win     an open P1 ticket on one seeded win account (its win must be held, never open)
  p1_on_promoter an open P1 on the promoter (W-04 must not fire, or must be held)
The whole pipeline runs with a simulated review (every candidate confirmed), then:
  I13 seeded wins are detected on accounts no trap touched           I14 no open win on an account with a high risk or gated band
  I15 every win and every action names a playbook that exists        I16 states are identical with and without the wins file
  I17 a licence cut never produces W-01                              I18 W-04 never fires (or is held) with an open P1
  I19 the digest has "Good news" exactly when a win is in the digest  I20 no win summary claims a cause
  I21 every recommended play of every reviewed signal has a playbook I22 no crash anywhere
  I23 no win fires on an account whose telemetry is stale
  I25 rerunning the same day gives the same wins                    I26 the next day does not repeat yesterday's digest wins
  I24 advocacy asks stay scarce: at most max(3, accounts / 6) W-04 per portfolio
"""
import csv, json, os, random, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CAUSE = re.compile(r"\b(because of|thanks to|fixed|caused|led to|resulted in|due to (?:our|tallyroot))\b", re.I)

def flag(n, d=None): return sys.argv[sys.argv.index(n) + 1] if n in sys.argv else d
def sh(repo, *a, env=None):
    r = subprocess.run([sys.executable, *map(str, a)], cwd=repo, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", **(env or {})}, capture_output=True, text=True, timeout=900)
    return r.returncode, r.stdout + r.stderr
def rows(p):
    t = p.read_bytes().decode("utf-8-sig"); return list(csv.DictReader(t.splitlines()))
def write(p, rs, f):
    with open(p, "w", newline="", encoding="utf-8") as fh: w = csv.DictWriter(fh, fieldnames=f, extrasaction="ignore"); w.writeheader(); w.writerows(rs)
def jl(p): return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()] if Path(p).is_file() else []
def col(f, *keys):
    for k in f:
        n = re.sub(r"[^a-z]", "", k.lower())
        if all(x in n for x in keys): return k
    return None

def telemetry_files(pack):
    return sorted(pack.rglob("adoption_daily.csv")) + sorted(pack.rglob("seat_counts.csv"))
def ticket_files(pack):
    return [p for p in sorted(pack.rglob("*.csv")) if p.name in ("tickets.csv", "cases.csv")]

def licence_cut(pack, aid):
    for p in telemetry_files(pack):
        rs = rows(p)
        if not rs: continue
        f = list(rs[0]); ida, lic, dat = col(f, "account", "id") or "account_id", col(f, "licensed"), col(f, "date")
        mine = sorted((r for r in rs if r[ida].strip() == aid), key=lambda r: r[dat])
        for r in mine[len(mine) // 2:]: r[lic] = str(int(float(r[lic]) * 0.75))
        if p.parent.name.startswith("day-") or "day-" in str(p):     # daily: one row per file; cut from the middle day on
            pass
        write(p, rs, f)

def licence_cut_daily(days, aid):
    for d in days[len(days) // 2:]:
        p = d / "telemetry/seat_counts.csv"; rs = rows(p); f = list(rs[0])
        for r in rs:
            if r["account_id"] == aid: r["licensed_seats"] = str(int(float(r["licensed_seats"]) * 0.75))
        write(p, rs, f)

def add_p1(pack, aid, today, days=None):
    for p in ticket_files(pack) if not days else [d / "tickets/cases.csv" for d in days[-3:]]:
        rs = rows(p)
        if not rs: continue
        f = list(rs[0]); new = {k: "" for k in f}
        for k in f:
            n = re.sub(r"[^a-z]", "", k.lower())
            if n in ("casenumber", "id", "ticketid"): new[k] = "99" + str(abs(hash(aid)) % 10**6)
            elif "account" in n: new[k] = aid
            elif n in ("createddate", "openeddate", "created"): new[k] = today
            elif n == "priority": new[k] = "P1"
            elif n == "status": new[k] = "Open"
            elif n == "subject": new[k] = "Technicians not logging in after update"
            elif "product" in n: new[k] = "Tallyroot Dispatch"
        rs.append(new); write(p, rs, f)

def one(cycle, i, seed, keep):
    rnd = random.Random(seed * 100 + i); shape = rnd.choice(["tableau", "split", "daily"]); gseed = rnd.randrange(1, 99999)
    base = Path(keep) / f"run{i}" if keep else Path(tempfile.mkdtemp(prefix=f"pb{cycle}-{i}-"))
    if base.exists(): shutil.rmtree(base)
    repo = base / "repo"; repo.mkdir(parents=True)
    subprocess.run(f"git archive HEAD | tar -x -C '{repo}'", shell=True, cwd=ROOT, check=True)
    shutil.rmtree(repo / "data/inbox")
    for k in ("adoption", "risk", "expansion", "trend", "wins"): shutil.rmtree(repo / "signals" / k, ignore_errors=True)
    for k in ("adoption", "risk", "expansion"): (repo / "signals" / k).mkdir(parents=True)
    pack = base / "pack"
    rc, o = sh(repo, "scripts/generate_history_pack.py", pack, "--shape", shape, "--seed", gseed, *(["--days", "35"] if shape == "daily" else []))
    if rc: return {"run": i, "shape": shape, "error": o[-500:]}
    key = json.loads((pack / "ANSWER_KEY.json").read_text(encoding="utf-8")); today = key["today"]
    wins = {(c.get("win_trigger"), a) for c in key["cases"].values() for a in c.get("accounts", []) if c.get("win_trigger")}
    wins |= {(w, a) for c in key["cases"].values() for a in c.get("accounts", []) for w in c.get("also_wins", [])}
    controls = list(key.get("controls", [])); traps = {}; days = sorted(p for p in pack.iterdir() if p.name.startswith("day-"))
    if controls:
        traps["licence_cut"] = rnd.choice(controls)
        (licence_cut_daily(days, traps["licence_cut"]) if days else licence_cut(pack, traps["licence_cut"]))
    win_accounts = sorted({a for _, a in wins})
    promoter = next((c["accounts"][0] for c in key["cases"].values() if c.get("win_trigger") == "W-04"), None)
    others = [a for a in win_accounts if a != promoter]
    if others: traps["p1_on_win"] = rnd.choice(others); add_p1(pack, traps["p1_on_win"], today, days or None)
    if promoter and rnd.random() < 0.5: traps["p1_on_promoter"] = promoter; add_p1(pack, promoter, today, days or None)
    seat_wins = sorted({a for w, a in wins if w in ("W-01", "W-02", "W-06")} - set(traps.values()))
    if seat_wins and rnd.random() < 0.6:       # stale: the account's usage rows stop three weeks before the run date
        traps["stale_win"] = rnd.choice(seat_wins); cut = (__import__("datetime").date.fromisoformat(today) - __import__("datetime").timedelta(days=21)).isoformat()
        for p in ([d / "telemetry/seat_counts.csv" for d in days] if days else telemetry_files(pack)):
            rs = rows(p)
            if not rs: continue
            f = list(rs[0]); ida, dat = col(f, "account", "id") or "account_id", col(f, "date")
            keep = [r for r in rs if not (r[ida].strip() == traps["stale_win"] and ((p.parent.parent.name[4:] if days else r[dat]) > cut))]
            write(p, keep, f)
    store = base / "store"; env = lambda d: {"CSM_HISTORY": "1", "CSM_HISTORY_DIR": str(store), "CSM_TODAY": d}
    outs = []
    def run(*a, day=today):
        rc, o = sh(repo, *a, env=env(day)); outs.append((" ".join(map(str, a)), rc, o)); return rc, o
    stack = {"tableau": ["--stack", "tableau"], "split": ["--stack", "tableau-salesforce"], "daily": []}[shape]
    if days:
        for d in days:
            run("scripts/ingest.py", d, day=d.name[4:]); run("scripts/compute_metrics.py", day=d.name[4:])
        today = days[-1].name[4:]
    else:
        if shape == "split":
            for e in sorted((pack / "earlier").iterdir()):
                tmp = base / f"inbox-{e.name}"; shutil.copytree(pack, tmp, ignore=shutil.ignore_patterns("earlier", "refresh-*"))
                shutil.copy(e / "salesforce/opportunities.csv", tmp / "salesforce/opportunities.csv"); run("scripts/ingest.py", tmp, *stack, day=e.name)
        run("scripts/ingest.py", pack, *stack); run("scripts/compute_metrics.py")
    for a in (["scripts/adoption_triggers.py"], ["scripts/compute_trends.py"], ["scripts/trend_triggers.py"], ["scripts/account_history.py"], ["scripts/compute_risk.py", "candidates", "--force"]):
        run(*a)
    for k in ("adoption", "risk"):        # the simulated analyst: every candidate confirmed as it stands
        c = repo / f"signals/{k}/{today}.candidates.jsonl"
        (repo / f"signals/{k}/{today}.jsonl").write_text("".join(json.dumps(dict(r, status="confirmed")) + "\n" for r in jl(c)), encoding="utf-8")
    run("scripts/compute_risk.py", "score"); run("scripts/cluster_tickets.py", "prelabel"); run("scripts/expansion_triggers.py", "--force")
    ec = repo / f"signals/expansion/{today}.candidates.jsonl"
    (repo / f"signals/expansion/{today}.jsonl").write_text("".join(json.dumps(dict(r, status="confirmed")) + "\n" for r in jl(ec)), encoding="utf-8")
    run("scripts/win_triggers.py")
    wc = repo / f"signals/wins/{today}.candidates.jsonl"
    (repo / f"signals/wins/{today}.jsonl").write_text("".join(json.dumps(dict(r, status="confirmed")) + "\n" for r in jl(wc)), encoding="utf-8")
    run("scripts/validate.py", f"signals/wins/{today}.jsonl")
    run("scripts/rank_actions.py"); run("scripts/health_status.py"); run("scripts/build_board.py"); rc, dg = run("scripts/scribe.py", "--dry")
    q_first = json.loads((repo / "actions/queue.json").read_text(encoding="utf-8")) if (repo / "actions/queue.json").is_file() else {}
    run("scripts/win_triggers.py"); run("scripts/rank_actions.py")          # a rerun the same day must give the same wins
    q_again = json.loads((repo / "actions/queue.json").read_text(encoding="utf-8")) if (repo / "actions/queue.json").is_file() else {}
    # ---- invariants
    P = []
    pick = lambda q: [(w["account_id"], w["trigger_id"], w.get("state"), w.get("in_digest")) for w in q.get("wins", [])]
    if pick(q_first) != pick(q_again): P.append(("I25", f"rerunning the same day changed the wins: {pick(q_first)[:3]} -> {pick(q_again)[:3]}"))
    for cmd, rc, o in outs:
        if "Traceback" in o: P.append(("I22", f"{cmd} crashed: {o.strip().splitlines()[-1][:200]}"))
    fired = {}
    for r in jl(wc): fired.setdefault(r["account_id"], set()).add(r["trigger_id"])
    touched = set(traps.values())
    capped = any("left out by the cap" in o for c, _, o in outs if "win_triggers" in c)      # promoters beyond the per-run cap stay eligible later
    for w, a in sorted(wins):
        if w == "W-04" and capped: continue
        if a not in touched and w not in fired.get(a, set()): P.append(("I13", f"{w} expected on {a} ({shape}), fired {sorted(fired.get(a, set())) or 'nothing'}"))
    q = json.loads((repo / "actions/queue.json").read_text(encoding="utf-8")) if (repo / "actions/queue.json").is_file() else {}
    risk = json.loads((repo / f"state/risk/{today}.json").read_text(encoding="utf-8")) if (repo / f"state/risk/{today}.json").is_file() else {}
    cfg = json.loads((repo / "config/company.json").read_text(encoding="utf-8")); gated = set(cfg["expansion"]["gate"]["bands"])
    high = {a["account_id"] for a in q.get("actions", []) if a.get("agent") == "risk-sentinel" and a.get("severity") == "high"}
    for w in q.get("wins", []):
        band = (risk.get(w["account_id"]) or {}).get("band")
        if w.get("state") == "open" and (w["account_id"] in high or band in gated): P.append(("I14", f"open win {w['trigger_id']} on {w['account_id']} with high risk or band {band}"))
        if not w.get("playbook_found"): P.append(("I15", f"win {w['trigger_id']} play {w.get('play')} has no playbook"))
        if CAUSE.search(w.get("summary", "")): P.append(("I20", f"win summary claims a cause: {w['summary'][:120]}"))
    for a in q.get("actions", []):
        if a.get("play") and not a.get("playbook_found"): P.append(("I15", f"action {a['trigger_id']} play {a['play']} has no playbook"))
    for k in ("adoption", "risk", "expansion", "wins"):
        for r in jl(repo / f"signals/{k}/{today}.jsonl"):
            pl = r.get("recommended_play")
            if pl and not (repo / "playbooks" / f"{pl}.md").is_file(): P.append(("I21", f"{k} {r['trigger_id']} recommends '{pl}', which has no playbook"))
    h1 = json.loads((repo / f"state/health/{today}.json").read_text(encoding="utf-8")) if (repo / f"state/health/{today}.json").is_file() else {}
    wf = repo / f"signals/wins/{today}.jsonl"; aside = wf.with_suffix(".aside"); wf.rename(aside)
    sh(repo, "scripts/health_status.py", env=env(today)); h2 = json.loads((repo / f"state/health/{today}.json").read_text(encoding="utf-8"))
    aside.rename(wf); sh(repo, "scripts/health_status.py", env=env(today))
    acc1 = h1.get("accounts", h1); acc2 = h2.get("accounts", h2)
    diff = [a for a in acc1 if isinstance(acc1[a], dict) and (acc1[a].get("state") or acc1[a].get("status")) != ((acc2.get(a) or {}).get("state") or (acc2.get(a) or {}).get("status"))]
    if diff: P.append(("I16", f"wins changed the state of {len(diff)} account(s): {diff[:3]}"))
    lc = traps.get("licence_cut")
    if lc and fired.get(lc, set()) & {"W-01", "W-02", "W-05", "W-06"}: P.append(("I17", f"licence cut on {lc} produced {sorted(fired[lc] & {'W-01', 'W-02', 'W-05', 'W-06'})}"))
    adv = sum(1 for v in fired.values() if "W-04" in v); n_acc = len(list((repo / "data/accounts").glob("*.json")))
    if adv > max(3, n_acc // 6): P.append(("I24", f"{adv} advocacy asks (W-04) in a portfolio of {n_acc}: too many to be a signal"))
    pr = traps.get("p1_on_promoter")
    if pr and "W-04" in fired.get(pr, set()) and any(w["account_id"] == pr and w["trigger_id"] == "W-04" and w.get("state") == "open" for w in q.get("wins", [])):
        P.append(("I18", f"W-04 open on {pr} with an open P1"))
    in_dg = [w for w in q.get("wins", []) if w.get("in_digest")]
    if bool(in_dg) != ("Good news" in dg): P.append(("I19", f"digest 'Good news' {'missing' if in_dg else 'shown with no win'}"))
    for aid, ws in fired.items():
        m = json.loads((repo / f"data/metrics/{aid}.json").read_text(encoding="utf-8")) if (repo / f"data/metrics/{aid}.json").is_file() else {}
        if m.get("telemetry_stale") and ws & {"W-01", "W-02", "W-06"}: P.append(("I23", f"seat win {sorted(ws)} on {aid} with stale telemetry"))
    st = traps.get("stale_win")
    if st and fired.get(st, set()) & {"W-01", "W-02", "W-06"}: P.append(("I23", f"stale account {st} still got seat win(s) {sorted(fired[st] & {'W-01', 'W-02', 'W-06'})}"))
    # I26 the next day: the same wins are in cooldown, not in the digest again (tableau and split have a refresh extract)
    rf = key.get("refresh")
    if rf and not days and in_dg:
        # the next day runs in its own copy, so the day-one copy kept for agent threads still shows day one
        repo1 = repo; repo = base / "repo-next-day"; shutil.copytree(repo1, repo, dirs_exist_ok=True)
        store2 = base / "store-next-day"; shutil.copytree(store, store2, dirs_exist_ok=True)
        env = lambda d: {"CSM_HISTORY": "1", "CSM_HISTORY_DIR": str(store2), "CSM_TODAY": d}
        sent = repo / "state/alerts_sent.json"; d2 = rf["new_snapshot_date"]
        (repo / "state").mkdir(exist_ok=True); (repo / "state/run_costs.jsonl").open("a", encoding="utf-8").write(json.dumps({"date": today, "agent": "cycle", "model": "m", "tokens": 1, "seconds": 1}) + "\n")      # the scribe refuses a day with no cost record
        sh(repo, "scripts/scribe.py", env=env(today))           # the real (not dry) scribe records what was surfaced, as the daily run does
        src = pack / rf["folder"]
        if shape == "split":
            tmp = base / "inbox-refresh"; shutil.copytree(pack, tmp, ignore=shutil.ignore_patterns("earlier", "refresh-*"), dirs_exist_ok=True); shutil.copytree(src, tmp, dirs_exist_ok=True); src = tmp
        for a in (["scripts/ingest.py", src, *stack], ["scripts/compute_metrics.py"], ["scripts/compute_trends.py"], ["scripts/trend_triggers.py"], ["scripts/account_history.py"]): run(*a, day=d2)
        for k in ("adoption", "risk", "expansion"):
            prev = repo / f"signals/{k}/{today}.jsonl"
            if prev.is_file(): shutil.copy(prev, repo / f"signals/{k}/{d2}.jsonl")
        run("scripts/win_triggers.py", day=d2)
        (repo / f"signals/wins/{d2}.jsonl").write_text("".join(json.dumps(dict(r, status="confirmed")) + "\n" for r in jl(repo / f"signals/wins/{d2}.candidates.jsonl")), encoding="utf-8")
        run("scripts/rank_actions.py", day=d2)
        q2 = json.loads((repo / "actions/queue.json").read_text(encoding="utf-8"))
        again = [(w["account_id"], w["trigger_id"]) for w in q2.get("wins", []) if w.get("in_digest") and (w["account_id"], w["trigger_id"]) in {(x["account_id"], x["trigger_id"]) for x in in_dg}]
        if again: P.append(("I26", f"the next day repeated {len(again)} win(s) in the digest: {again[:3]}"))
        repo = repo1
    res = {"run": i, "shape": shape, "generator_seed": gseed, "today": today, "traps": traps, "seeded_wins": sorted(f"{w}:{a}" for w, a in wins),
           "fired": {a: sorted(v) for a, v in fired.items()}, "wins_ranked": [{k: w.get(k) for k in ("account_id", "trigger_id", "play", "state", "in_digest")} for w in q.get("wins", [])],
           "problems": [{"invariant": a, "detail": b} for a, b in P], "repo": str(repo) if keep else None}
    if not keep: shutil.rmtree(base, ignore_errors=True)
    return res

if __name__ == "__main__":
    cyc, runs, seed, keep = int(flag("--cycle", "1")), int(flag("--runs", "3")), int(flag("--seed", "1")), flag("--keep")
    res = [one(cyc, i, seed, keep) for i in range(runs)]
    out = ROOT / f"evals/runs/playbook_cycles/cycle{cyc}.json"; out.parent.mkdir(parents=True, exist_ok=True); out.write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    bad = 0
    for r in res:
        if "error" in r: print(f"run {r['run']} ({r['shape']}): ERROR {r['error'][-300:]}"); bad += 1; continue
        print(f"run {r['run']} ({r['shape']}, seed {r['generator_seed']}): traps {r['traps']}; wins fired {sum(len(v) for v in r['fired'].values())}; ranked {len(r['wins_ranked'])}; "
              + ("clean" if not r["problems"] else f"{len(r['problems'])} problem(s)"))
        for p in r["problems"]: print(f"   {p['invariant']} {p['detail']}")
        bad += bool(r["problems"])
    print(f"\ncycle {cyc}: {runs - bad} of {runs} runs clean -> {out.relative_to(ROOT)}")
    sys.exit(1 if bad else 0)
