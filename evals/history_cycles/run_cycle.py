#!/usr/bin/env python3
"""One history cycle on a random sample portfolio, in a throwaway copy of the repository (docs/HISTORY.md).

  python3 evals/history_cycles/run_cycle.py prepare --cycle 1 --shape tableau --seed 4711 --work <dir> [--days 42]
  python3 evals/history_cycles/run_cycle.py finish  --cycle 1 --work <dir>      after the analysts have reviewed
  python3 evals/history_cycles/run_cycle.py refresh --cycle 1 --work <dir>      the next day's extract (tableau, split)

prepare  copies the repository at HEAD into <dir>/repo, clears the stored fictional run, generates a pack with the seed,
         records the CSM's choice of where history lives (cycle 2: the runtime branch; cycles 1 and 3: a folder outside
         the copy), ingests (tableau: once; split: the two earlier deal snapshots, then today; daily: every day folder in
         order), computes metrics, candidates, trends, shadow trend candidates and account memory, and scores the trend
         candidates against the pack's answer key.
finish   scores risk, ranks, builds the status table and the board, and collects sample outputs.
refresh  moves the date one day on and ingests the refreshed extract: the restated value must be logged.

Nothing is written to the repository except evals/runs/history_cycles/cycle<N>/ (the scorecard and sample outputs).
"""
import json, os, shutil, subprocess, sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

def flag(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default

def sh(repo, env, *args, check=True, quiet=False):
    r = subprocess.run([sys.executable, *map(str, args)], cwd=repo, env={**os.environ, **env}, capture_output=True, text=True)
    out = (r.stdout + r.stderr).strip()
    if not quiet: print(f"  $ {' '.join(map(str, args))}\n    " + "\n    ".join(out.splitlines()[-3:]))
    if check and r.returncode: sys.exit(f"STOP: {' '.join(map(str, args))} failed:\n{out[-2000:]}")
    return out

def jl(path):
    return [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()] if Path(path).is_file() else []

def pipeline(repo, env, inbox, stack, full=True):
    sh(repo, env, "scripts/ingest.py", inbox, *(["--stack", stack] if stack else []), quiet=not full)
    sh(repo, env, "scripts/compute_metrics.py", quiet=not full)
    if full:
        sh(repo, env, "scripts/adoption_triggers.py")
        sh(repo, env, "scripts/compute_risk.py", "candidates", "--force")
        sh(repo, env, "scripts/cluster_tickets.py", "prelabel", check=False)
        sh(repo, env, "scripts/expansion_triggers.py", check=False)
    sh(repo, env, "scripts/compute_trends.py", quiet=not full)
    sh(repo, env, "scripts/trend_triggers.py", quiet=not full)
    if full: sh(repo, env, "scripts/account_history.py")

def state(work):
    return json.loads((work / "cycle.json").read_text(encoding="utf-8"))

def score(repo, key, day):
    """The pack's answer key against today's shadow trend candidates and adoption candidates. Counting is done here, not by an agent."""
    trend = jl(repo / f"signals/trend/{day}.candidates.jsonl"); adopt = jl(repo / f"signals/adoption/{day}.candidates.jsonl")
    fired = {}
    for s in trend + adopt: fired.setdefault(s["account_id"], set()).add(s["trigger_id"])
    rows = []
    for case, c in key["cases"].items():
        want = c.get("trend_trigger"); later = c.get("trend_trigger_when_assessable")
        for aid in c["accounts"]:
            got = sorted(t for t in fired.get(aid, ()) if t.startswith("T-"))
            bad = sorted(t for t in c.get("must_not_fire", []) if t in fired.get(aid, ()))
            ok = (want in got if want else True) and not bad
            rows.append({"case": case, "account_id": aid, "expected": want, "expected_when_assessable": later, "fired": got, "must_not_fire_but_did": bad, "ok": ok})
    noisy = [{"account_id": a, "fired": sorted(t for t in fired.get(a, ()) if t.startswith("T-"))} for a in key.get("controls", [])
             if any(t.startswith("T-") for t in fired.get(a, ()))]
    return {"cases": rows, "cases_ok": sum(r["ok"] for r in rows), "cases_total": len(rows), "controls": len(key.get("controls", [])),
            "controls_with_a_trend_candidate": noisy, "trend_candidates": len(trend),
            "by_trigger": {t: sum(1 for s in trend if s["trigger_id"] == t) for t in sorted({s["trigger_id"] for s in trend})}}

def prepare():
    n, shape, seed = int(flag("--cycle")), flag("--shape"), int(flag("--seed")); work = Path(flag("--work")).resolve()
    days = int(flag("--days", "42"))
    if work.exists(): shutil.rmtree(work)
    repo = work / "repo"; repo.mkdir(parents=True)
    subprocess.run(f"git archive HEAD | tar -x -C '{repo}'", shell=True, cwd=ROOT, check=True)
    for d in ("signals/adoption", "signals/risk", "signals/expansion", "signals/trend", "state", "drafts", "decks", "actions", "outbox", "evals/runs"):
        shutil.rmtree(repo / d, ignore_errors=True)
    for d in ("signals/adoption", "signals/risk", "signals/expansion"): (repo / d).mkdir(parents=True)
    cfg = json.loads((repo / "config/company.json").read_text(encoding="utf-8")); today = cfg["today_override"]
    cfg["watch"]["enabled"] = True; (repo / "config/company.json").write_text(json.dumps(cfg, indent=1) + "\n", encoding="utf-8")
    pack = work / "pack"
    gen = ["scripts/generate_history_pack.py", pack, "--shape", shape, "--seed", seed] + (["--days", days] if shape == "daily" else [])
    print(f"cycle {n}: {shape}, seed {seed}"); sh(repo, {}, *gen)
    key = json.loads((pack / "ANSWER_KEY.json").read_text(encoding="utf-8"))
    # Where the history lives: the CSM's own choice, made through the same command a CSM would run.
    print(sh(repo, {}, "scripts/history.py", "status", quiet=True).split("\n\n")[0])
    if n == 2: sh(repo, {}, "scripts/history.py", "choose", "runtime_branch"); where = "runtime branch (data/history in the copy)"
    else: sh(repo, {}, "scripts/history.py", "choose", "folder", "--in-demo", work / "csm-own-folder"); where = "the CSM's own folder (outside the copy)"
    stack = {"tableau": "tableau", "split": "tableau-salesforce", "daily": None}[shape]
    progress = []
    brief = repo / "data/inbox/brief/week.json"
    def with_brief(inbox):
        if brief.is_file() and not (inbox / "brief/week.json").exists():
            (inbox / "brief").mkdir(exist_ok=True); shutil.copy(brief, inbox / "brief/week.json")
        return inbox
    if shape == "tableau":
        pipeline(repo, {}, with_brief(pack), stack)
    elif shape == "split":
        sh(repo, {}, "scripts/join_report.py", pack, "--stack", stack)
        for d in sorted(p.name for p in (pack / "earlier").iterdir()):          # the two earlier deal snapshots, as two earlier ingests
            tmp = work / f"inbox-{d}"; shutil.copytree(pack, tmp, ignore=shutil.ignore_patterns("earlier", "refresh-*"))
            shutil.copy(pack / "earlier" / d / "salesforce/opportunities.csv", tmp / "salesforce/opportunities.csv")
            print(f"  earlier ingest dated {d} (deal snapshot only differs)"); sh(repo, {"CSM_TODAY": d}, "scripts/ingest.py", tmp, "--stack", stack, quiet=True)
        pipeline(repo, {}, with_brief(pack), stack)
    else:
        folders = sorted(p for p in pack.iterdir() if p.name.startswith("day-"))
        for i, f in enumerate(folders):
            d = f.name[4:]; last = i == len(folders) - 1
            pipeline(repo, {"CSM_TODAY": d}, with_brief(f), None, full=last)
            tr = [json.loads(p.read_text(encoding="utf-8")) for p in (repo / "data/trends").glob("*.json")]
            ass = sum(1 for t in tr if t["series"].get("activation_pct", {}).get("status") == "assessed")
            progress.append({"day": d, "upload": i + 1, "accounts": len(tr), "activation_trend_assessed": ass,
                             "trend_candidates": len(jl(repo / f"signals/trend/{d}.candidates.jsonl")),
                             "example_reason": next((t["series"]["activation_pct"]["status"] for t in tr if t["series"].get("activation_pct", {}).get("status") != "assessed"), "assessed")})
        print(f"  {len(folders)} daily uploads ingested, {folders[0].name[4:]} to {folders[-1].name[4:]}")
    shutil.rmtree(repo / "data/inbox", ignore_errors=True)   # the copy's default inbox is the base fictional data: a stray "ingest.py" must fail, not replace the pack
    sh(repo, {}, "scripts/validate.py", f"signals/trend/{today}.candidates.jsonl")
    sh(repo, {}, "scripts/change_watch.py", "plan", check=False)
    status = sh(repo, {}, "scripts/history.py", "status", quiet=True)
    sc = score(repo, key, today)
    out = ROOT / f"evals/runs/history_cycles/cycle{n}"; shutil.rmtree(out, ignore_errors=True); out.mkdir(parents=True)
    card = {"cycle": n, "shape": shape, "seed": seed, "today": today, "accounts": len(key["accounts"]), "history_kept_in": where,
            "store_status": status.splitlines(), "score": sc, "not_applicable": key.get("not_applicable"), "daily_progress": progress,
            "skipped_dates": key.get("skipped_dates") or key.get("daily", {}).get("skipped_dates")}
    (out / "scorecard.json").write_text(json.dumps(card, indent=1) + "\n", encoding="utf-8")
    if (repo / "state/join_report.json").is_file(): shutil.copy(repo / "state/join_report.json", out / "join_report.json")
    (work / "cycle.json").write_text(json.dumps({"cycle": n, "shape": shape, "seed": seed, "today": today, "stack": stack, "out": str(out)}), encoding="utf-8")
    print(f"\nseeded cases landing: {sc['cases_ok']} of {sc['cases_total']}; controls with a trend candidate: {len(sc['controls_with_a_trend_candidate'])} of {sc['controls']}; "
          f"trend candidates {sc['by_trigger']}")
    for r in sc["cases"]:
        if not r["ok"]: print(f"  MISS {r['case']} {r['account_id']}: expected {r['expected']}, fired {r['fired']}, must-not {r['must_not_fire_but_did']}")
    print(f"scorecard -> {out / 'scorecard.json'}\nworking copy -> {repo}")

def finish():
    work = Path(flag("--work")).resolve(); st = state(work); repo = work / "repo"; out = Path(st["out"]); day = st["today"]
    for k in ("adoption", "risk", "expansion"):
        if (repo / f"signals/{k}/{day}.jsonl").is_file(): sh(repo, {}, "scripts/validate.py", f"signals/{k}/{day}.jsonl", check=False)
    sh(repo, {}, "scripts/compute_risk.py", "score", check=False)
    sh(repo, {}, "scripts/rank_actions.py", check=False)
    hs = sh(repo, {}, "scripts/health_status.py", "--md", check=False, quiet=True); (out / "status.md").write_text(hs + "\n", encoding="utf-8")
    sh(repo, {}, "scripts/build_board.py", check=False)
    if (repo / "site/board.html").is_file(): shutil.copy(repo / "site/board.html", out / "board.html")
    for sub in ("drafts", "decks"):
        if (repo / sub / day).is_dir(): shutil.copytree(repo / sub / day, out / sub, dirs_exist_ok=True)
    for k in ("adoption", "risk", "expansion", "trend"):
        for f in (repo / f"signals/{k}").glob(f"{day}*"): (out / "signals" / k).mkdir(parents=True, exist_ok=True); shutil.copy(f, out / "signals" / k / f.name)
    card = json.loads((out / "scorecard.json").read_text(encoding="utf-8"))
    card["status_counts"] = hs.splitlines()[-1] if hs else None
    (out / "scorecard.json").write_text(json.dumps(card, indent=1) + "\n", encoding="utf-8")
    print(f"outputs -> {out}")

def refresh():
    work = Path(flag("--work")).resolve(); st = state(work); repo = work / "repo"; out = Path(st["out"]); pack = work / "pack"
    key = json.loads((pack / "ANSWER_KEY.json").read_text(encoding="utf-8")); rf = key.get("refresh")
    if not rf: sys.exit("this shape has no refresh folder")
    d2 = rf["new_snapshot_date"]; env = {"CSM_TODAY": d2}
    src = pack / rf["folder"]
    if st["shape"] == "split":       # the refresh folder may hold only what changed: lay it over a copy of the pack
        tmp = work / "inbox-refresh"; shutil.copytree(pack, tmp, ignore=shutil.ignore_patterns("earlier", "refresh-*"), dirs_exist_ok=True)
        shutil.copytree(src, tmp, dirs_exist_ok=True); src = tmp
    sh(repo, env, "scripts/ingest.py", src, *(["--stack", st["stack"]] if st["stack"] else []))
    sh(repo, env, "scripts/compute_metrics.py"); sh(repo, env, "scripts/compute_trends.py"); sh(repo, env, "scripts/trend_triggers.py")
    plan = sh(repo, env, "scripts/change_watch.py", "plan", check=False)
    status = sh(repo, env, "scripts/history.py", "status", quiet=True)
    store = Path(next(l for l in status.splitlines() if "folder " in l).split("folder ")[-1].strip())
    man = json.loads((store / "manifest.json").read_text(encoding="utf-8")); rs = man.get("restatements", [])
    hit = [r for r in rs if rf["account_id"] in json.dumps(r) and rf["snapshot_date"] in json.dumps(r)]
    card = json.loads((out / "scorecard.json").read_text(encoding="utf-8"))
    card["refresh"] = {"date": d2, "expected_restatement": rf, "restatements_logged": rs[-5:], "restatement_found": bool(hit),
                       "watch_plan": plan.splitlines()[-3:], "store_status": status.splitlines()}
    (out / "scorecard.json").write_text(json.dumps(card, indent=1) + "\n", encoding="utf-8")
    print(f"restated value {'logged' if hit else 'NOT logged'}: {rf['account_id']} {rf['snapshot_date']} {rf['field']} {rf['old']} -> {rf['new']}")

if __name__ == "__main__":
    {"prepare": prepare, "finish": finish, "refresh": refresh}[sys.argv[1]]()
