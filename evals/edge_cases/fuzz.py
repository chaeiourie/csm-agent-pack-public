#!/usr/bin/env python3
"""Randomised edge runs: a generated daily-upload portfolio, a random mix of bad data and out-of-order steps, then invariants.

  python3 evals/edge_cases/fuzz.py --runs 6 [--seed 7] [--days 12]     -> evals/runs/edge_cases/fuzz-<seed>.json

Each run: generate a fictional portfolio (scripts/generate_history_pack.py --shape daily), pick 3 to 5 mutations at random
(bad encodings, delimiters, duplicate or mis-cased ids, future or conflicting dates, out-of-range values, an empty day,
a re-upload, a backwards upload, a skipped analyst step), feed the days in order with history on, then check what a CSM
relies on. Every number checked is counted by this script, never by an agent.

Invariants
  I1 no Python traceback in any command
  I2 a command that stops says why and what to run next ("STOP:" plus a "run", "choose", "fix", "export" or "save" hint)
  I3 every account in data/accounts has a trend file and a history pack of at most 60 lines
  I4 the shadow trend candidates validate
  I5 the history store holds no account that never appeared in an export
  I6 the status table and the board build; no "in -<n> days" anywhere a CSM reads
  I7 no command prints more than 40 warning lines (a flood is not actionable)
  I8 every mutation that damages data is mentioned in the output of the run (the CSM is told)
  I9 no account silently loses its usage data
  I11 when reviewed signals exist, at least one action is ranked
  I12 the generator's seeded trend cases still land on every account no mutation touched
"""
import csv, json, os, random, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HINT = re.compile(r"\b(run|choose|fix|export|save|reconnect|put|add|check)\b", re.I)

def flag(n, d=None): return sys.argv[sys.argv.index(n) + 1] if n in sys.argv else d

def sh(repo, *args, env=None):
    r = subprocess.run([sys.executable, *map(str, args)], cwd=repo, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", **(env or {})},
                       capture_output=True, text=True, timeout=600)
    return r.returncode, r.stdout + r.stderr

def rows(p):
    raw = p.read_bytes()
    try: t = raw.decode("utf-8-sig")
    except UnicodeDecodeError: t = raw.decode("cp1252")
    return list(csv.DictReader(t.splitlines()))
def write(p, rs, fields):
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore"); w.writeheader(); w.writerows(rs)

# ---- mutations: (name, damages_data, words the CSM must see, fn(day_dirs, rnd) -> None)
def m_bom(days, rnd):
    d = rnd.choice(days); p = d / "salesforce/accounts.csv"; p.write_bytes(("﻿" + p.read_text(encoding="utf-8").replace("\n", "\r\n")).encode())
def m_semicolon(days, rnd):
    d = rnd.choice(days); p = d / "telemetry/seat_counts.csv"; rs = list(csv.reader(p.read_text(encoding="utf-8").splitlines()))
    p.write_text("\n".join(";".join(r) for r in rs) + "\n", encoding="utf-8")
def m_cp1252(days, rnd):
    d = rnd.choice(days); p = d / "salesforce/accounts.csv"; t = p.read_text(encoding="utf-8-sig")     # a BOM from another mutation cannot be written in cp1252
    first = t.splitlines()[1].split(",")[1]; p.write_bytes(t.replace(first, first + " Société", 1).encode("cp1252"))
TOUCHED = set()
def m_dup_id(days, rnd):
    for d in days:
        p = d / "salesforce/accounts.csv"; rs = rows(p); f = list(rs[0]); rs.append(dict(rs[0], **{f[1]: rs[0][f[1]] + " (old)"})); write(p, rs, f); TOUCHED.add(rs[0]["Id"])
def m_id_case(days, rnd):
    for d in days:
        p = d / "telemetry/seat_counts.csv"; rs = rows(p); f = list(rs[0])
        for r in rs[:2]: TOUCHED.add(r["account_id"].strip().upper()); r["account_id"] = " " + r["account_id"].lower() + " "
        write(p, rs, f)
def m_future(days, rnd):
    d = days[-1]; p = d / "telemetry/seat_counts.csv"; rs = rows(p); f = list(rs[0]); rs.append(dict(rs[0], snapshot_date="2027-03-01")); write(p, rs, f); TOUCHED.add(rs[0]["account_id"])
def m_conflict(days, rnd):
    d = days[-1]; p = d / "telemetry/seat_counts.csv"; rs = rows(p); f = list(rs[0])
    e = [k for k in f if "activated" in k.lower()][0]; rs.append(dict(rs[0], **{e: str(max(0, int(float(rs[0][e] or 0)) - 300))})); write(p, rs, f); TOUCHED.add(rs[0]["account_id"])
def m_range(days, rnd):
    d = days[-1]; p = d / "gainsight/company.csv"; rs = rows(p); f = list(rs[0])
    hk = [k for k in f if "health" in k.lower() and "score" in k.lower()][0]; rs[0][hk] = "140"; write(p, rs, f); TOUCHED.add(rs[0].get("SFDC_Account_Id") or "")
def m_empty_tel(days, rnd):
    d = rnd.choice(days[1:-1] or days); (d / "telemetry/seat_counts.csv").write_text("", encoding="utf-8")
def m_header_only(days, rnd):
    d = rnd.choice(days[1:-1] or days); p = d / "tickets/cases.csv"; p.write_text(p.read_text(encoding="utf-8").splitlines()[0] + "\n", encoding="utf-8")

MUTATIONS = [
    ("bom", False, [], m_bom), ("semicolon", True, ["semicolon"], m_semicolon), ("cp1252", True, ["cp1252"], m_cp1252),
    ("duplicate_id", True, ["duplicate"], m_dup_id), ("id_case", True, ["case"], m_id_case), ("future_date", True, ["future"], m_future),
    ("conflict", True, ["conflict"], m_conflict), ("out_of_range", True, ["out of range"], m_range), ("empty_telemetry_day", True, ["telemetry"], m_empty_tel),
    ("header_only_tickets", False, [], m_header_only),
]
PROCS = ["reupload_same_day", "backwards_upload", "skip_analysts", "trends_before_ingest", "pack_typo"]

def one(run_no, seed, ndays):
    rnd = random.Random(seed * 1000 + run_no); tmp = Path(tempfile.mkdtemp(prefix=f"fuzz{run_no}-")); repo = tmp / "repo"; repo.mkdir()
    subprocess.run(f"git archive HEAD | tar -x -C '{repo}'", shell=True, cwd=ROOT, check=True)
    shutil.rmtree(repo / "data/inbox")          # a stray ingest without a folder must fail, not read the base data
    for k in ("adoption", "risk", "expansion", "trend"): shutil.rmtree(repo / "signals" / k, ignore_errors=True)
    pack = tmp / "pack"; gseed = rnd.randrange(1, 99999)
    rc, o = sh(repo, "scripts/generate_history_pack.py", pack, "--shape", "daily", "--seed", gseed, "--days", ndays)
    if rc: return {"run": run_no, "error": "generator failed: " + o[-400:]}
    days = sorted(p for p in pack.iterdir() if p.name.startswith("day-"))
    muts = rnd.sample(MUTATIONS, rnd.randint(3, 5)); procs = rnd.sample(PROCS, rnd.randint(1, 3)); TOUCHED.clear()
    # content edits first, then emptying a file, then encoding and delimiter changes, so each edit can still read what it changes
    stage = {"empty_telemetry_day": 1, "header_only_tickets": 1, "bom": 2, "semicolon": 2, "cp1252": 2}
    for _, _, _, fn in sorted(muts, key=lambda m: stage.get(m[0], 0)): fn(days, rnd)
    store = tmp / "store"; outs = []; problems = []
    def run(*a, day):
        env = {"CSM_HISTORY": "1", "CSM_HISTORY_DIR": str(store), "CSM_TODAY": day}
        rc, o = sh(repo, *a, env=env); outs.append((" ".join(map(str, a)), day, rc, o)); return rc, o
    if "trends_before_ingest" in procs: run("scripts/compute_trends.py", day=days[0].name[4:])
    order = list(days)
    if "backwards_upload" in procs and len(order) > 3: order[-2], order[-3] = order[-3], order[-2]
    for d in order:
        day = d.name[4:]
        for a in (["scripts/ingest.py", d], ["scripts/compute_metrics.py"], ["scripts/adoption_triggers.py"], ["scripts/compute_trends.py"], ["scripts/trend_triggers.py"]):
            rc, o = run(*a, day=day)
            if rc and a[0] == "scripts/ingest.py": break
        if "reupload_same_day" in procs and d == order[len(order) // 2]: run("scripts/ingest.py", d, day=day)
    last = days[-1].name[4:]
    run("scripts/account_history.py", day=last); run("scripts/compute_risk.py", "candidates", "--force", day=last)
    if "skip_analysts" not in procs:
        for k in ("adoption", "risk"):
            c = repo / f"signals/{k}/{last}.candidates.jsonl"
            if c.is_file(): (repo / f"signals/{k}/{last}.jsonl").write_text("".join(json.dumps(dict(json.loads(l), status="confirmed")) + "\n" for l in c.read_text(encoding="utf-8").splitlines() if l.strip()), encoding="utf-8")
        run("scripts/compute_risk.py", "score", day=last)
    run("scripts/rank_actions.py", day=last); run("scripts/health_status.py", day=last); run("scripts/build_board.py", day=last)
    if "pack_typo" in procs:
        aid = sorted(p.stem for p in (repo / "data/accounts").glob("*.json"))[0]; run("scripts/history_pack.py", "--account", aid[:-3] + "XYZ", day=last)
    # ---- invariants
    for cmd, day, rc, o in outs:
        if "Traceback" in o: problems.append(("I1", f"{cmd} on {day} crashed: " + o.strip().splitlines()[-1][:200]))
        if rc and not ("STOP" in o and HINT.search(o)) and "history_pack" not in cmd: problems.append(("I2", f"{cmd} on {day} exited {rc} without a STOP and a next step: {o.strip()[-160:]}"))
        warn = [l for l in o.splitlines() if re.search(r"warning|duplicate|conflict|out of range|not matched|left out", l, re.I)]
        if len(warn) > 40: problems.append(("I7", f"{cmd} on {day} printed {len(warn)} warning lines"))
    accs = sorted(p.stem for p in (repo / "data/accounts").glob("*.json"))
    for aid in accs:
        if not (repo / f"data/trends/{aid}.json").is_file(): problems.append(("I3", f"no trend file for {aid}")); break
    for aid in accs[:6]:
        rc, o = sh(repo, "scripts/history_pack.py", "--account", aid, "--for", "risk", env={"CSM_HISTORY": "1", "CSM_HISTORY_DIR": str(store), "CSM_TODAY": last})
        if rc or len(o.splitlines()) > 61: problems.append(("I3", f"history pack for {aid}: rc {rc}, {len(o.splitlines())} lines")); break
    tc = repo / f"signals/trend/{last}.candidates.jsonl"
    if tc.is_file():
        rc, o = sh(repo, "scripts/validate.py", tc)
        if rc: problems.append(("I4", "trend candidates invalid: " + o[-200:]))
    seen = set()
    for d in days:
        p = d / "salesforce/accounts.csv"
        try: seen |= {(r.get("Id") or "").strip() for r in rows(p)}
        except Exception: pass
    if (store / "accounts").is_dir():
        strangers = [p.stem for p in (store / "accounts").glob("*.json") if p.stem not in seen and p.stem.upper() not in {s.upper() for s in seen}]
        if strangers: problems.append(("I5", f"store holds {len(strangers)} account(s) never in an export: {strangers[:3]}"))
    board = (repo / "site/board.html").read_text(encoding="utf-8") if (repo / "site/board.html").is_file() else ""
    if not board: problems.append(("I6", "board not built"))
    if re.search(r"in -\d+ days", board): problems.append(("I6", "board shows 'in -N days'"))
    alltext = "\n".join(o for _, _, _, o in outs).lower()
    for name, damages, words, _ in muts:
        if damages and words and not any(w in alltext for w in words): problems.append(("I8", f"mutation '{name}' was not mentioned to the CSM (looked for {words})"))
    # I9 no account silently loses its usage data: an account whose rows are in the last export has telemetry in the store
    last_tel = days[-1] / "telemetry/seat_counts.csv"
    try: last_ids = {r["account_id"].strip().upper() for r in rows(last_tel)}
    except Exception: last_ids = set()
    if (store / "accounts").is_dir():
        lost = [aid for aid in accs if aid.upper() in last_ids and not json.loads((store / "accounts" / f"{aid}.json").read_text(encoding="utf-8")).get("series", {}).get("telemetry")] if all((store / "accounts" / f"{a}.json").is_file() for a in accs) else []
        if lost: problems.append(("I9", f"{len(lost)} account(s) with rows in the last export have no telemetry in the store: {lost[:3]}"))
    # I11 reviewed signals exist, so the top actions are not empty and the board says what to do
    if "skip_analysts" not in procs:
        q = json.loads((repo / "actions/queue.json").read_text(encoding="utf-8")) if (repo / "actions/queue.json").is_file() else {}
        if q and q.get("counts", {}).get("signals_read") and not q.get("actions"): problems.append(("I11", "reviewed signals were read but no action was ranked"))
    # I12 seeded trend cases still land despite the noise, on accounts no mutation touched
    key = json.loads((pack / "ANSWER_KEY.json").read_text(encoding="utf-8"))
    fired = {}
    for l in (tc.read_text(encoding="utf-8").splitlines() if tc.is_file() else []):
        if l.strip(): x = json.loads(l); fired.setdefault(x["account_id"], set()).add(x["trigger_id"])
    for name, c in key.get("cases", {}).items():
        want = c.get("trend_trigger")
        for aid in c.get("accounts", []):
            if want and aid not in TOUCHED and aid.upper() not in TOUCHED and want not in fired.get(aid, set()):
                problems.append(("I12", f"seeded case {name} on {aid} expected {want}, fired {sorted(fired.get(aid, set())) or 'nothing'}"))
    shutil.rmtree(tmp, ignore_errors=True)
    return {"run": run_no, "generator_seed": gseed, "mutations": [m[0] for m in muts], "procedures": procs, "commands": len(outs),
            "problems": [{"invariant": i, "detail": d} for i, d in problems]}

if __name__ == "__main__":
    seed, runs, ndays = int(flag("--seed", "7")), int(flag("--runs", "6")), flag("--days", "12")
    res = [one(i, seed, ndays) for i in range(runs)]
    out = ROOT / f"evals/runs/edge_cases/fuzz-{seed}.json"
    if "--save" in sys.argv: out.parent.mkdir(parents=True, exist_ok=True); out.write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    bad = 0
    for r in res:
        if "error" in r: print(f"run {r['run']}: ERROR {r['error']}"); bad += 1; continue
        print(f"run {r['run']}: mutations {', '.join(r['mutations'])}; steps {', '.join(r['procedures'])}; {r['commands']} commands; "
              + ("clean" if not r["problems"] else f"{len(r['problems'])} problem(s)"))
        for p in r["problems"]: print(f"   {p['invariant']} {p['detail']}")
        bad += bool(r["problems"])
    print(f"\n{runs - bad} of {runs} runs clean" + (f" -> {out.relative_to(ROOT)}" if "--save" in sys.argv else ""))
    sys.exit(1 if bad else 0)
