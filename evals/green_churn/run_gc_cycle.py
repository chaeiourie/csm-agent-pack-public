#!/usr/bin/env python3
"""Green-churn cycles: random portfolios with seeded quiet churners, noisy healthy controls, outliers and random data faults,
run end to end, checked against the invariants in docs/GREEN_CHURN.md section 5.

  python3 evals/green_churn/run_gc_cycle.py --cycle <n> --runs <k> --seed <s> [--keep <dir>] [--save] [--shapes tableau,split,daily]
      -> prints the result; with --save writes evals/runs/green_churn/cycle<n>.json; with --keep each copy stays in <dir>/run<i>

Each run: a random shape (tableau, split, daily) from scripts/generate_history_pack.py --outliers, then random faults:
  role_case     a churner's contact roles in odd case and spacing ("  economic BUYER ")      (still watched)
  churner_p1    an open P1 on one churner: it turns yellow, so it must NOT be watched          (G4)
  blank_dates   a noise account's contacts lose their last_activity                         (not assessed, not watched)
  dup_contacts  a noise account's contact rows are duplicated                                  (still not watched)
The pipeline runs with a simulated review (every candidate confirmed), then:
  G1 every seeded churner no fault removed is watched           G2 no quiet_noise control is watched
  G3 the watch changes no account's state                        G4 only green / green_expansion accounts are watched
  G5 every quiet candidate validates and has dated evidence      G6 no crash; outliers' missing fields are not fires
  G7 an account younger than the minimum is never watched        G8 a watched churner has its renewal more than 120 days away
  G9 every watch names a playbook that exists                    G10 the digest shows at most quiet.per_day watched accounts
  G11 rerunning the same day gives the same watch list
  G12 no steady control or outlier is watched unless three or more families are quiet (precision)
"""
import csv, json, os, random, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

def flag(n, d=None): return sys.argv[sys.argv.index(n) + 1] if n in sys.argv else d
def sh(repo, *a, env=None):
    r = subprocess.run([sys.executable, *map(str, a)], cwd=repo, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", **(env or {})}, capture_output=True, text=True, timeout=900)
    return r.returncode, r.stdout + r.stderr
def rows(p):
    t = p.read_bytes().decode("utf-8-sig"); return list(csv.DictReader(t.splitlines()))
def write(p, rs, f):
    with open(p, "w", newline="", encoding="utf-8") as fh: w = csv.DictWriter(fh, fieldnames=f, extrasaction="ignore"); w.writeheader(); w.writerows(rs)
def jl(p): return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()] if Path(p).is_file() else []
def jf(p): return json.loads(Path(p).read_text(encoding="utf-8")) if Path(p).is_file() else {}
def norm(k): return re.sub(r"[^a-z]", "", k.lower())
def col(f, *keys):
    for k in f:
        if all(x in norm(k) for x in keys): return k
    return None

def contact_files(pack):
    """Every CSV in the pack that holds contact rows: it has an email column and a role column."""
    out = []
    for p in sorted(pack.rglob("*.csv")):
        rs = rows(p)
        if rs and col(rs[0], "email") and (col(rs[0], "role") or col(rs[0], "title")): out.append(p)
    return out

def edit_contacts(pack, aid, fn):
    for p in contact_files(pack):
        rs = rows(p); f = list(rs[0]); ida = col(f, "account", "id") or col(f, "account")
        if not ida: continue
        new = []
        for r in rs:
            new.extend(fn(r, f) if r.get(ida, "").strip() == aid else [r])
        write(p, new, f)

def add_p1(pack, aid, today, days=None):
    files = [d / "tickets/cases.csv" for d in days[-3:]] if days else [p for p in sorted(pack.rglob("*.csv")) if p.name in ("tickets.csv", "cases.csv")]
    for p in files:
        if not p.is_file(): continue
        rs = rows(p)
        if not rs: continue
        f = list(rs[0]); new = {k: "" for k in f}
        for k in f:
            n = norm(k)
            if n in ("casenumber", "id", "ticketid"): new[k] = "77" + str(abs(hash(aid)) % 10**6)
            elif "account" in n: new[k] = aid
            elif n in ("createddate", "openeddate", "created"): new[k] = today
            elif n == "priority": new[k] = "P1"
            elif n == "status": new[k] = "Open"
            elif n == "subject": new[k] = "Technicians not logging in after update"
            elif "product" in n: new[k] = "Tallyroot Dispatch"
        rs.append(new); write(p, rs, f)

def one(cycle, i, seed, keep):
    rnd = random.Random(seed * 100 + i); shape = rnd.choice((flag("--shapes") or "tableau,split,daily").split(",")); gseed = rnd.randrange(1, 99999)
    base = Path(keep) / f"run{i}" if keep else Path(tempfile.mkdtemp(prefix=f"gc{cycle}-{i}-"))
    if base.exists(): shutil.rmtree(base)
    repo = base / "repo"; repo.mkdir(parents=True)
    subprocess.run(f"git archive HEAD | tar -x -C '{repo}'", shell=True, cwd=ROOT, check=True)
    shutil.rmtree(repo / "data/inbox", ignore_errors=True)
    for k in ("adoption", "risk", "expansion", "trend", "wins", "quiet"): shutil.rmtree(repo / "signals" / k, ignore_errors=True)
    for k in ("adoption", "risk", "expansion"): (repo / "signals" / k).mkdir(parents=True)
    pack = base / "pack"
    rc, o = sh(repo, "scripts/generate_history_pack.py", pack, "--shape", shape, "--seed", gseed, "--outliers", *(["--days", "35"] if shape == "daily" else []))
    if rc: return {"run": i, "shape": shape, "error": o[-500:]}
    key = jf(pack / "ANSWER_KEY.json"); today = key["today"]
    churners = list(key.get("green_churn", [])); noise = list(key.get("quiet_noise", [])); outliers = dict(key.get("outliers", {}))
    days = sorted(p for p in pack.iterdir() if p.name.startswith("day-")); faults = {}
    if churners and rnd.random() < 0.7:
        a = rnd.choice(churners); faults["role_case"] = a
        def oddcase(r, f):
            k = col(f, "role")
            if k and r.get(k): r[k] = "  " + "".join(c.upper() if rnd.random() < .5 else c.lower() for c in r[k]) + " "
            return [r]
        edit_contacts(pack, a, oddcase)
    if len(churners) > 1 and rnd.random() < 0.6:
        a = rnd.choice([c for c in churners if c != faults.get("role_case")] or churners); faults["churner_p1"] = a; add_p1(pack, a, today, days or None)
    if noise and rnd.random() < 0.6:
        a = rnd.choice(noise); faults["blank_dates"] = a
        def blank(r, f):
            k = col(f, "last", "activ")
            if k: r[k] = ""
            return [r]
        edit_contacts(pack, a, blank)
    if noise and rnd.random() < 0.6:
        a = rnd.choice(noise); faults["dup_contacts"] = a; edit_contacts(pack, a, lambda r, f: [r, dict(r)])
    store = base / "store"; env = lambda d: {"CSM_HISTORY": "1", "CSM_HISTORY_DIR": str(store), "CSM_TODAY": d}
    outs = []
    def run(*a, day=None):
        rc, o = sh(repo, *a, env=env(day or today)); outs.append((" ".join(map(str, a)), rc, o)); return rc, o
    stack = {"tableau": ["--stack", "tableau"], "split": ["--stack", "tableau-salesforce"], "daily": []}[shape]
    if days:
        for d in days: run("scripts/ingest.py", d, day=d.name[4:]); run("scripts/compute_metrics.py", day=d.name[4:])
        today = days[-1].name[4:]
    else:
        if shape == "split":
            for e in sorted((pack / "earlier").iterdir()):
                tmp = base / f"inbox-{e.name}"; shutil.copytree(pack, tmp, ignore=shutil.ignore_patterns("earlier", "refresh-*"))
                shutil.copy(e / "salesforce/opportunities.csv", tmp / "salesforce/opportunities.csv"); run("scripts/ingest.py", tmp, *stack, day=e.name)
        run("scripts/ingest.py", pack, *stack); run("scripts/compute_metrics.py")
    for a in (["scripts/adoption_triggers.py", "--force"], ["scripts/compute_trends.py"], ["scripts/trend_triggers.py"], ["scripts/account_history.py"], ["scripts/compute_risk.py", "candidates", "--force"]):
        run(*a)
    def confirm(k):
        c = repo / f"signals/{k}/{today}.candidates.jsonl"
        (repo / f"signals/{k}").mkdir(parents=True, exist_ok=True)
        (repo / f"signals/{k}/{today}.jsonl").write_text("".join(json.dumps(dict(r, status="confirmed")) + "\n" for r in jl(c)), encoding="utf-8")
    for k in ("adoption", "risk"): confirm(k)
    run("scripts/compute_risk.py", "score"); run("scripts/cluster_tickets.py", "prelabel"); run("scripts/expansion_triggers.py", "--force"); confirm("expansion")
    run("scripts/win_triggers.py"); confirm("wins")
    run("scripts/health_status.py"); h0 = jf(repo / f"state/health/{today}.json")       # first pass: the state before any watch
    run("scripts/quiet_risk.py"); confirm("quiet")
    qc = repo / f"signals/quiet/{today}.candidates.jsonl"; qf = repo / f"signals/quiet/{today}.jsonl"
    rc_v, o_v = run("scripts/validate.py", qf)
    run("scripts/health_status.py"); run("scripts/rank_actions.py"); run("scripts/build_board.py"); _, dg = run("scripts/scribe.py", "--dry")
    h1 = jf(repo / f"state/health/{today}.json"); q = jf(repo / "actions/queue.json")
    run("scripts/quiet_risk.py"); confirm("quiet"); run("scripts/health_status.py"); run("scripts/rank_actions.py")
    q_again = jf(repo / "actions/queue.json")
    # ---- invariants
    P = []
    for cmd, rc, o in outs:
        if "Traceback" in o: P.append(("G6", f"{cmd} crashed: {o.strip().splitlines()[-1][:200]}"))
    acc0 = h0.get("accounts", {}); acc1 = h1.get("accounts", {})
    state = lambda d, a: (d.get(a) or {}).get("status")
    watched = {a for a, v in acc1.items() if isinstance(v, dict) and v.get("watch")}
    for a in acc1:
        if state(acc0, a) != state(acc1, a): P.append(("G3", f"{a} state {state(acc0, a)} -> {state(acc1, a)} after the watch"))
    for a in watched:
        if state(acc1, a) not in ("green", "green_expansion"): P.append(("G4", f"{a} is {state(acc1, a)} and watched"))
    for a in churners:
        if a == faults.get("churner_p1"):
            continue
        if state(acc1, a) not in ("green", "green_expansion"):
            P.append(("G1", f"churner {a} came out {state(acc1, a)}, not green: the seed is not a green churner ({shape})")); continue
        if a not in watched:
            s = jf(repo / f"data/metrics/quiet/{a}.json")
            P.append(("G1", f"churner {a} not watched ({shape}): points {s.get('points')}, families {s.get('families')}, fired {s.get('fired')}, not assessed {s.get('not_assessed')}, why not {s.get('why_not')}"))
    for a in noise:
        if a in watched:
            s = jf(repo / f"data/metrics/quiet/{a}.json"); P.append(("G2", f"noise control {a} watched ({shape}): fired {s.get('fired')}, families {s.get('families')}"))
    for a in sorted(watched - set(churners) - set(noise)):             # G12: a steady control or an outlier on watch is a false watch unless three or more families are quiet
        s = jf(repo / f"data/metrics/quiet/{a}.json")
        if len(s.get("families") or []) < 3: P.append(("G12", f"{outliers.get(a, 'control')} {a} watched ({shape}): fired {s.get('fired')}, families {s.get('families')}, points {s.get('points')}"))
    if rc_v: P.append(("G5", f"validate.py failed on the quiet file: {o_v.strip()[-200:]}"))
    for r in jl(qc):
        ev = r.get("evidence") or []
        if not ev or not all(e.get("source") and e.get("date") and (e.get("record_id") or e.get("id")) for e in ev):
            P.append(("G5", f"{r.get('trigger_id')} on {r.get('account_id')} lacks source, record id or date in its evidence")); break
    for a, kind in outliers.items():
        s = jf(repo / f"data/metrics/quiet/{a}.json")
        if kind in ("brand_new",) and a in watched: P.append(("G7", f"brand-new account {a} watched"))
        if kind == "no_contacts" and set(s.get("fired", [])) & {"Q-01", "Q-02", "Q-06"}: P.append(("G6", f"{a} has no contacts and still fired {sorted(set(s['fired']) & {'Q-01', 'Q-02', 'Q-06'})}: should be not assessed"))
        if kind == "no_nps" and "Q-05" in s.get("fired", []) and not s: pass
    cfg = jf(repo / "config/history.json").get("quiet", {}); mind = cfg.get("min_account_days", 120)
    for a in watched:
        m = jf(repo / f"data/metrics/{a}.json"); s = jf(repo / f"data/metrics/quiet/{a}.json")
        age = s.get("account_age_days", m.get("days_since_contract_start"))
        if age is not None and age < mind: P.append(("G7", f"{a} watched at {age} days old"))
        if a in churners and (m.get("days_to_renewal") is None or m["days_to_renewal"] <= 120): P.append(("G8", f"churner {a} watched only with renewal {m.get('days_to_renewal')} days away"))
    wl = q.get("watch", [])
    for w in wl:
        if not (repo / "playbooks" / f"{w.get('play')}.md").is_file(): P.append(("G9", f"watch on {w.get('account_id')} names '{w.get('play')}', which has no playbook"))
    if {w.get("account_id") for w in wl} != watched: P.append(("G9", f"queue watch list {sorted(w.get('account_id') for w in wl)} differs from status watch {sorted(watched)}"))
    shown = [w for w in wl if w.get("in_digest")]
    if len(shown) > cfg.get("per_day", 3): P.append(("G10", f"{len(shown)} watched accounts in the digest (cap {cfg.get('per_day', 3)})"))
    if shown and "watch" not in dg.lower(): P.append(("G10", "watched accounts in the digest list but no watch section in the digest"))
    pick = lambda qq: sorted((w.get("account_id"), w.get("play"), w.get("in_digest")) for w in qq.get("watch", []))
    if pick(q) != pick(q_again): P.append(("G11", f"rerun changed the watch list: {pick(q)[:3]} -> {pick(q_again)[:3]}"))
    res = {"run": i, "shape": shape, "generator_seed": gseed, "today": today, "faults": faults, "churners": churners, "noise": noise, "outliers": outliers,
           "watched": sorted(watched), "states": {a: state(acc1, a) for a in sorted(set(churners) | set(noise) | set(outliers))},
           "fired": {a: jf(repo / f"data/metrics/quiet/{a}.json").get("fired") for a in sorted(set(churners) | set(noise))},
           "problems": [{"invariant": a, "detail": b} for a, b in P], "repo": str(repo) if keep else None}
    if not keep: shutil.rmtree(base, ignore_errors=True)
    return res

if __name__ == "__main__":
    cyc, runs, seed, keep = int(flag("--cycle", "1")), int(flag("--runs", "3")), int(flag("--seed", "1")), flag("--keep")
    res = [one(cyc, i, seed, keep) for i in range(runs)]
    if "--save" in sys.argv:
        out = ROOT / f"evals/runs/green_churn/cycle{cyc}.json"; out.parent.mkdir(parents=True, exist_ok=True); out.write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    bad = 0
    for r in res:
        if "error" in r: print(f"run {r['run']} ({r['shape']}): ERROR {r['error'][-300:]}"); bad += 1; continue
        print(f"run {r['run']} ({r['shape']}, seed {r['generator_seed']}): faults {r['faults']}; churners {len(r['churners'])}, watched {len(r['watched'])}; "
              + ("clean" if not r["problems"] else f"{len(r['problems'])} problem(s)"))
        for p in r["problems"]: print(f"   {p['invariant']} {p['detail']}")
        bad += bool(r["problems"])
    print(f"\ncycle {cyc}: {runs - bad} of {runs} runs clean")
    sys.exit(1 if bad else 0)
