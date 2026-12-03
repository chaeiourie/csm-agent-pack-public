#!/usr/bin/env python3
"""Replay the green-churn watch on past renewals (docs/GREEN_CHURN.md section 7.1 and 7.2).

  python3 scripts/backtest_watch.py --exports <dir> --outcomes <outcomes.csv> [--cutoffs 240,180,120]
                                    [--variants current,Q-13,Q-14,Q-15,Q-16,Q-17,all] [--out <json>] [--workers n] [--keep <dir>]

--exports   dated export folders, one per snapshot date, named day-YYYY-MM-DD (or YYYY-MM-DD): the layout scripts/ingest.py reads
--outcomes  account_id, renewal_date, outcome (renewed | churned | downsized); downsized counts as churn

For each account with an outcome and each cutoff (days before its renewal), the cutoff date is snapped to the nearest export date on or
before it. For every distinct snapped date the replay builds ONE throwaway copy of this repository (never data/ or the history store of the
real copy), ingests the exports dated on or before that date, in order, runs the pipeline to the watch (every candidate confirmed, as the
risk-sentinel would on a clean day) and reads each account's status and watch. Exports dated after the cutoff are never opened: the
folder list is cut at the cutoff before anything is ingested, and the history store is checked for any later row before it is read.

A variant is a way of counting: `current` is Q-01..Q-12; `current+Q-13` .. `current+Q-17` count one shadow sign as if promoted; `all` counts
the five (quiet_risk.py --count-shadow). Variants share one copy per date. A shadow sign whose field is not in the exports is "not assessed"
and the variant says so; a quiet_risk.py without --count-shadow makes every shadow variant "not assessed: ...".

Report (all arithmetic here, none by hand), per variant and cutoff: green churners at the cutoff (the base), watched among them (recall),
watched accounts that renewed (false watches), precision, lift over the base rate, median lead time, calibration by watch weight, and for
each account the record. Small numbers are counts first, rates second. A second table splits the accounts by renewal date and shows the later
half (section 7.3's promotion rule reads it).
"""
import argparse, bisect, csv, json, os, re, shutil, statistics, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

def count_noun(n, word):
    """'1 file', '2 files' (this script stands alone, so it does not import common.plural)."""
    return f"{n} {word}" + ("" if n == 1 else ("es" if word.endswith(("s", "x", "ch", "sh")) else "s"))

ROOT = Path(__file__).resolve().parents[1]
SHADOW = ["Q-13", "Q-14", "Q-15", "Q-16", "Q-17"]
DEFAULT_CUTOFFS = [240, 180, 120]
OUTCOMES = ("renewed", "churned", "downsized")
CHURN = ("churned", "downsized")
GREEN = ("green", "green_expansion")
BUCKETS = [(0, 0, "0"), (1, 2, "1-2"), (3, 5, "3-5"), (6, 7, "6-7"), (8, 9, "8-9"), (10, None, "10+")]
SKIP_PREFIXES = ("data/inbox", "data/dummy", "site/", "evals/runs/", "reviews/", "deck/", ".claude/worktrees/")

# ---------------------------------------------------------------- small readers
def parse_day(s):
    try: return date.fromisoformat(str(s).strip()[:10])
    except ValueError: return None

def load_outcomes(path):
    """[{account_id, renewal_date (date), outcome}] from outcomes.csv. Raises ValueError with every problem named, so a bad file is never half read."""
    text = Path(path).read_bytes().decode("utf-8-sig")
    rows = list(csv.DictReader(text.splitlines()))
    if not rows and "account_id" not in text.lower(): raise ValueError("outcomes file has no header (account_id, renewal_date, outcome)")
    out, seen, bad = [], set(), []
    for n, r in enumerate(rows, start=2):
        r = {re.sub(r"[^a-z_]", "", (k or "").strip().lower().replace(" ", "_")): (v or "").strip() for k, v in r.items()}
        if not any(r.values()): continue
        miss = [k for k in ("account_id", "renewal_date", "outcome") if k not in r]
        if miss: raise ValueError(f"outcomes file lacks {count_noun(len(miss), 'column')}: {', '.join(miss)}")
        d, o = parse_day(r["renewal_date"]), r["outcome"].lower()
        if not r["account_id"]: bad.append(f"line {n}: account_id is blank")
        elif r["account_id"] in seen: bad.append(f"line {n}: {r['account_id']} appears twice")
        elif d is None: bad.append(f"line {n}: renewal_date {r['renewal_date']!r} is not YYYY-MM-DD")
        elif o not in OUTCOMES: bad.append(f"line {n}: outcome {r['outcome']!r} is not one of {', '.join(OUTCOMES)}")
        else:
            seen.add(r["account_id"]); out.append({"account_id": r["account_id"], "renewal_date": d, "outcome": o})
    if bad: raise ValueError("outcomes file: " + "; ".join(bad[:10]) + (f" (and {len(bad) - 10} more)" if len(bad) > 10 else ""))
    return out

def export_folders(exports):
    """[(date, path)] of the dated folders in an exports directory, oldest first."""
    out = []
    for p in Path(exports).iterdir():
        m = re.fullmatch(r"(?:day-)?(\d{4}-\d{2}-\d{2})", p.name)
        if p.is_dir() and m and parse_day(m.group(1)): out.append((parse_day(m.group(1)), p))
    return sorted(out)

def snap(dates, exact):
    """The latest export date on or before `exact`, or None. `dates` is sorted."""
    i = bisect.bisect_right(dates, exact)
    return dates[i - 1] if i else None

def plan_cutoffs(outcomes, dates, cutoffs):
    """({snapped date: [(account_id, cutoff)]}, {(account_id, cutoff): {exact, snapped, gap_days, missing}}). Never plans a date after the exact cutoff."""
    jobs, info = {}, {}
    for o in outcomes:
        for c in cutoffs:
            exact = o["renewal_date"] - timedelta(days=c)
            s = snap(dates, exact)
            assert s is None or s <= exact, "snap must never go past the cutoff"
            info[(o["account_id"], c)] = {"exact": exact.isoformat(), "snapped": s.isoformat() if s else None, "gap_days": (exact - s).days if s else None,
                                          "missing": None if s else f"no export on or before {exact.isoformat()}"}
            if s: jobs.setdefault(s, []).append((o["account_id"], c))
    return jobs, info

def variant_name(v):
    v = v.strip()
    if v in ("current", "all"): return v
    m = re.fullmatch(r"(?:current\+)?(Q-1[3-7])", v)
    if not m: raise ValueError(f"unknown variant {v!r}: use current, Q-13 .. Q-17 or all")
    return "current+" + m.group(1)

def variant_ids(v):
    return [] if v == "current" else list(SHADOW) if v == "all" else [v.split("+", 1)[1]]

def parse_variants(s):
    out = []
    for v in (s or "").split(","):
        if v.strip() and variant_name(v) not in out: out.append(variant_name(v))
    return out or ["current"]

# ---------------------------------------------------------------- the throwaway copy
def sh(repo, *a, env=None, timeout=900):
    r = subprocess.run([sys.executable, *map(str, a)], cwd=repo, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", **(env or {})}, capture_output=True, text=True, timeout=timeout)
    return r.returncode, r.stdout + r.stderr

def make_copy(dst):
    """Copy the repository's tracked files (working-tree versions, so this copy runs the scripts you have) minus inboxes, sites and old runs; empty signal folders."""
    dst = Path(dst); dst.mkdir(parents=True, exist_ok=True)
    try: names = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout.decode().split("\0")
    except (OSError, subprocess.CalledProcessError): names = [str(p.relative_to(ROOT)) for p in ROOT.rglob("*") if p.is_file() and ".git" not in p.parts]
    for n in names:
        if not n or n.startswith(SKIP_PREFIXES) or not (ROOT / n).is_file(): continue
        t = dst / n; t.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(ROOT / n, t)
    for k in ("adoption", "risk", "expansion", "trend", "wins", "quiet"):
        shutil.rmtree(dst / "signals" / k, ignore_errors=True)
    for k in ("adoption", "risk", "expansion"): (dst / "signals" / k).mkdir(parents=True, exist_ok=True)
    return dst

def supports_shadow(repo):
    try: return "--count-shadow" in (Path(repo) / "scripts/quiet_risk.py").read_text(encoding="utf-8")
    except OSError: return False

def jl(p): return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()] if Path(p).is_file() else []
def jf(p):
    try: return json.loads(Path(p).read_text(encoding="utf-8")) if Path(p).is_file() else {}
    except ValueError: return {}

def confirm_all(repo, kind, d):
    c = Path(repo) / f"signals/{kind}/{d}.candidates.jsonl"
    Path(repo, f"signals/{kind}").mkdir(parents=True, exist_ok=True)
    Path(repo, f"signals/{kind}/{d}.jsonl").write_text("".join(json.dumps(dict(r, status="confirmed")) + "\n" for r in jl(c)), encoding="utf-8")

def future_rows(store, cutoff):
    """Every dated row in the history store that is later than the cutoff: the guard against reading the future. [] when the store is clean."""
    bad = []
    for f in sorted((Path(store) / "accounts").glob("*.json")) if (Path(store) / "accounts").is_dir() else []:
        a = jf(f)
        for key, rows in (a.get("series") or {}).items():
            for r in rows if isinstance(rows, list) else []:
                d = parse_day((r or {}).get("date"))
                if d and d > cutoff: bad.append(f"{f.stem} series.{key} {d.isoformat()}")
        for t in (a.get("events") or {}).get("tickets") or []:
            d = parse_day((t or {}).get("first_seen"))
            if d and d > cutoff: bad.append(f"{f.stem} ticket {t.get('id')} first seen {d.isoformat()}")
    return bad

# ---------------------------------------------------------------- one date
def analyse(repo, store, d, variants, shadow_ok):
    """Run the pipeline to the watch in a copy that holds exports up to date d. Returns {account_id: {status, variants: {...}, shadow...}} and the stage errors."""
    ds = d.isoformat(); env = {"CSM_HISTORY": "1", "CSM_HISTORY_DIR": str(store), "CSM_TODAY": ds}
    errs = []
    def run(*a):
        rc, o = sh(repo, *a, env=env)
        if rc or "Traceback" in o: errs.append(f"{' '.join(map(str, a))}: {o.strip().splitlines()[-1][:200] if o.strip() else 'no output'}")
        return rc, o
    bad = future_rows(store, d)
    if bad: raise RuntimeError(f"the history store holds a row dated after the cutoff {ds}: {bad[:3]}")
    for a in (["scripts/adoption_triggers.py"], ["scripts/compute_trends.py"], ["scripts/trend_triggers.py"], ["scripts/account_history.py"], ["scripts/compute_risk.py", "candidates"]):
        run(*a)
    for k in ("adoption", "risk"): confirm_all(repo, k, ds)
    run("scripts/compute_risk.py", "score"); run("scripts/win_triggers.py"); confirm_all(repo, "wins", ds)
    res = {}
    for v in variants:
        ids = variant_ids(v)
        if ids and not shadow_ok: continue
        run("scripts/quiet_risk.py", *(["--count-shadow", "all" if v == "all" else ",".join(ids)] if ids else []))
        confirm_all(repo, "quiet", ds)
        run("scripts/health_status.py")
        h = jf(Path(repo) / f"state/health/{ds}.json").get("accounts", {})
        for aid, row in h.items():
            if not isinstance(row, dict): continue
            s = jf(Path(repo) / f"data/metrics/quiet/{aid}.json")
            w = row.get("watch") if isinstance(row.get("watch"), dict) else None
            rec = res.setdefault(aid, {"status": row.get("status"), "variants": {}, "fired": {}, "shadow_fired": s.get("shadow_fired") or [], "shadow_not_assessed": s.get("shadow_not_assessed") or {},
                                       "shadow_known": "shadow_fired" in s or "shadow_not_assessed" in s})
            if v == "current":
                rec["status"] = row.get("status"); rec["fired"] = {"ids": s.get("fired") or [], "not_assessed": s.get("not_assessed") or {}}
                rec["shadow_fired"] = s.get("shadow_fired") or []; rec["shadow_not_assessed"] = s.get("shadow_not_assessed") or {}; rec["shadow_known"] = "shadow_fired" in s or "shadow_not_assessed" in s
                rec["eligible_by_age"] = s.get("eligible_by_age"); rec["account_age_days"] = s.get("account_age_days")
            rec["variants"][v] = {"watched": bool(w), "weight": (w or {}).get("points") if w else None, "areas": (w or {}).get("families") if w else None,
                                  "signs": (w or {}).get("indicators") if w else None, "summary_points": s.get("points"), "summary_families": s.get("families")}
    return res, errs

# ---------------------------------------------------------------- the whole replay
def run_replay(exports, outcomes, cutoffs=None, variants=None, keep=None, workers=None, log=lambda m: print(m, file=sys.stderr)):
    cutoffs = list(cutoffs or DEFAULT_CUTOFFS); variants = list(variants or parse_variants("current,Q-13,Q-14,Q-15,Q-16,Q-17,all"))
    folders = export_folders(exports); dates = [d for d, _ in folders]
    if not folders: raise ValueError(f"no dated export folders (day-YYYY-MM-DD) in {exports}")
    jobs, info = plan_cutoffs(outcomes, dates, cutoffs)
    base = Path(keep) if keep else Path(tempfile.mkdtemp(prefix="backtest-"));
    if keep and base.exists(): shutil.rmtree(base)
    repo, store = make_copy(base / "repo"), base / "store"
    shadow_ok = supports_shadow(repo)
    last = max(jobs) if jobs else None
    log(f"{len(outcomes)} outcomes, {len(dates)} export dates ({dates[0]} to {dates[-1]}), {len(jobs)} cutoff dates to replay, shadow counting {'on' if shadow_ok else 'unavailable (quiet_risk.py has no --count-shadow)'}")
    out, errors, futs = {}, [], {}
    pool = ThreadPoolExecutor(max_workers=workers or max(1, min(4, os.cpu_count() or 1)))
    t0 = time.time(); ingested = []
    try:
        for d, folder in folders:
            if last is None or d > last: break                      # nothing after the last cutoff date is ever opened
            assert d <= last
            env = {"CSM_HISTORY": "1", "CSM_HISTORY_DIR": str(store), "CSM_TODAY": d.isoformat()}
            rc, o = sh(repo, "scripts/ingest.py", folder, env=env)
            if rc: errors.append(f"ingest {folder.name}: {o.strip()[-200:]}")
            sh(repo, "scripts/compute_metrics.py", env=env); ingested.append(d)
            if d in jobs:
                at = base / f"at-{d.isoformat()}"; shutil.copytree(repo, at / "repo", symlinks=True); shutil.copytree(store, at / "store", symlinks=True) if store.is_dir() else (at / "store").mkdir()
                futs[d] = pool.submit(analyse, at / "repo", at / "store", d, variants, shadow_ok)
        for d, f in sorted(futs.items()):
            try: out[d], e = f.result(); errors += [f"{d}: {x}" for x in e]
            except Exception as ex: out[d] = {}; errors.append(f"{d}: {type(ex).__name__}: {ex}")
            if not keep: shutil.rmtree(base / f"at-{d.isoformat()}", ignore_errors=True)
    finally:
        pool.shutdown(wait=True)
        if not keep: shutil.rmtree(base, ignore_errors=True)
    log(f"replayed in {round(time.time() - t0)} s")
    records = build_records(outcomes, cutoffs, variants, jobs, info, out)
    return {"cutoffs": cutoffs, "variants": variants, "shadow_counting": shadow_ok, "export_dates": [dates[0].isoformat(), dates[-1].isoformat()], "exports_ingested": len(ingested),
            "last_ingested": ingested[-1].isoformat() if ingested else None, "errors": errors, "accounts": records, "runtime_s": round(time.time() - t0)}

def build_records(outcomes, cutoffs, variants, jobs, info, out):
    """One record per account with an outcome: its cutoffs, each with the status and every variant's watch (or why it was not assessed)."""
    recs = []
    for o in outcomes:
        r = {"account_id": o["account_id"], "renewal_date": o["renewal_date"].isoformat(), "outcome": o["outcome"], "churn": o["outcome"] in CHURN, "cutoffs": {}}
        for c in cutoffs:
            i = dict(info[(o["account_id"], c)]); snapped = parse_day(i["snapped"]) if i["snapped"] else None
            row = (out.get(snapped) or {}).get(o["account_id"]) if snapped else None
            if row is None:
                i["not_assessed"] = i["missing"] or f"not in the exports on {i['snapped']}"
                i["status"] = None
            else:
                i.update(status=row["status"], green=row["status"] in GREEN, fired=row.get("fired"), shadow_fired=row.get("shadow_fired"), shadow_not_assessed=row.get("shadow_not_assessed"), shadow_known=row.get("shadow_known"),
                         eligible_by_age=row.get("eligible_by_age"), account_age_days=row.get("account_age_days"), variants={v: row["variants"].get(v) for v in variants})
                i["lead_days"] = (o["renewal_date"] - snapped).days
            i.pop("missing", None); r["cutoffs"][str(c)] = i
        recs.append(r)
    return recs

# ---------------------------------------------------------------- the report (pure: records in, numbers out)
def pct(n, d): return None if not d else round(100 * n / d, 1)
def median(xs): return None if not xs else (statistics.median(xs) if len(xs) % 2 == 0 else sorted(xs)[len(xs) // 2])

def bucket_of(points):
    p = int(points or 0)
    return next(lbl for lo, hi, lbl in BUCKETS if p >= lo and (hi is None or p <= hi))

def cell(recs, variant, cutoff):
    """The numbers for one variant at one cutoff over a list of account records."""
    c = str(cutoff); green, notass = [], 0
    for r in recs:
        x = r["cutoffs"].get(c) or {}
        if x.get("status") is None: notass += 1; continue
        v = (x.get("variants") or {}).get(variant)
        if v is None: continue                       # this variant could not be run for the account: not counted
        if x.get("green"): green.append((r, x, v))
    allseen = sum(1 for r in recs if (r["cutoffs"].get(c) or {}).get("status") is not None and ((r["cutoffs"][c].get("variants") or {}).get(variant) is not None))
    churn_g = [t for t in green if t[0]["churn"]]
    watched = [t for t in green if t[2].get("watched")]
    w_churn = [t for t in watched if t[0]["churn"]]
    w_ren = [t for t in watched if not t[0]["churn"]]
    base_rate = pct(len(churn_g), len(green))
    prec = pct(len(w_churn), len(watched))
    lift = round(prec / base_rate, 2) if prec is not None and base_rate else None
    cal = {}
    for lbl in (b[2] for b in BUCKETS): cal[lbl] = {"accounts": 0, "churned": 0}
    for r, x, v in green:
        b = cal[bucket_of(v.get("summary_points"))]; b["accounts"] += 1; b["churned"] += 1 if r["churn"] else 0
    for b in cal.values(): b["rate_pct"] = pct(b["churned"], b["accounts"])
    status_all = {}
    for r in recs:
        x = r["cutoffs"].get(c) or {}
        if x.get("status") is None or (x.get("variants") or {}).get(variant) is None: continue
        s = status_all.setdefault(x["status"], {"accounts": 0, "churned": 0}); s["accounts"] += 1; s["churned"] += 1 if r["churn"] else 0
    return {"assessed": allseen, "not_assessed": notass, "green": len(green), "green_churners": len(churn_g), "green_renewers": len(green) - len(churn_g),
            "base_rate_pct": base_rate, "watched": len(watched), "watched_churners": len(w_churn), "false_watches": len(w_ren),
            "recall_pct": pct(len(w_churn), len(churn_g)), "precision_pct": prec, "lift": lift,
            "median_lead_days": median([x["lead_days"] for r, x, v in w_churn]), "calibration": cal, "by_status": status_all,
            "watched_downsized": sum(1 for t in w_churn if t[0]["outcome"] == "downsized")}

def ever(recs, variant, cutoffs):
    """Across cutoffs: a churner green at some cutoff counts once, and is caught if watched at any; lead time is from the earliest watched cutoff."""
    g_churn = caught = false_w = g_ren = 0; leads = []
    for r in recs:
        xs = [(c, r["cutoffs"].get(str(c)) or {}) for c in cutoffs]
        xs = [(c, x) for c, x in xs if x.get("status") is not None and x.get("green") and (x.get("variants") or {}).get(variant) is not None]
        if not xs: continue
        w = [x for c, x in xs if x["variants"][variant].get("watched")]
        if r["churn"]:
            g_churn += 1
            if w: caught += 1; leads.append(max(x["lead_days"] for x in w))
        else:
            g_ren += 1; false_w += 1 if w else 0
    return {"green_churners": g_churn, "caught": caught, "recall_pct": pct(caught, g_churn), "green_renewers": g_ren, "renewers_ever_watched": false_w,
            "precision_pct": pct(caught, caught + false_w), "median_first_watch_lead_days": median(leads)}

def split_halves(recs):
    """(earlier, later) by renewal date; an account is in one half only. The middle renewal date goes to the earlier half."""
    ds = sorted(r["renewal_date"] for r in recs)
    if not ds: return [], []
    cut = ds[(len(ds) - 1) // 2]
    return [r for r in recs if r["renewal_date"] <= cut], [r for r in recs if r["renewal_date"] > cut]

def variant_assessed(recs, variant, cutoffs):
    """None when the variant counts only what is not there: every account's shadow signs are 'not assessed' (the field is not in the exports)."""
    ids = variant_ids(variant)
    if not ids: return True
    seen = 0
    for r in recs:
        for c in cutoffs:
            x = r["cutoffs"].get(str(c)) or {}
            if x.get("status") is None or not x.get("shadow_known"): continue
            na = x.get("shadow_not_assessed") or {}
            if any(i not in na for i in ids): seen += 1
    return bool(seen)

def make_report(result):
    recs, cutoffs, variants = result["accounts"], result["cutoffs"], result["variants"]
    early, late = split_halves(recs)
    rep = {"cutoffs": cutoffs, "variants": variants, "accounts_with_outcome": len(recs), "churn": sum(1 for r in recs if r["churn"]), "renewed": sum(1 for r in recs if not r["churn"]),
           "per_variant": {}, "later_half": {"accounts": len(late), "from_renewal_date": min((r["renewal_date"] for r in late), default=None), "per_variant": {}}}
    for v in variants:
        ran = any((x.get("variants") or {}).get(v) is not None for r in recs for x in r["cutoffs"].values())
        if not ran: rep["per_variant"][v] = {"not_assessed": "shadow counting is not available in this copy of quiet_risk.py" if variant_ids(v) else "no account could be run"}; continue
        na = None if variant_assessed(recs, v, cutoffs) else f"not assessed: {', '.join(variant_ids(v))} (the field is not in these exports, or this copy of quiet_risk.py does not report shadow signs); counts equal `current`"
        rep["per_variant"][v] = {"note": na, "cutoffs": {str(c): cell(recs, v, c) for c in cutoffs}, "any_cutoff": ever(recs, v, cutoffs)}
        rep["later_half"]["per_variant"][v] = {"cutoffs": {str(c): cell(late, v, c) for c in cutoffs}}
    cur = rep["later_half"]["per_variant"].get("current")
    if cur:
        for v, d in rep["later_half"]["per_variant"].items():
            if v == "current": continue
            for c, x in d["cutoffs"].items():
                b = cur["cutoffs"][c]
                x["recall_delta_pts"] = None if x["recall_pct"] is None or b["recall_pct"] is None else round(x["recall_pct"] - b["recall_pct"], 1)
                x["precision_delta_pts"] = None if x["precision_pct"] is None or b["precision_pct"] is None else round(x["precision_pct"] - b["precision_pct"], 1)
    cur_ran = "cutoffs" in rep["per_variant"].get("current", {})
    rep["churners_by_status"] = {str(c): rep["per_variant"]["current"]["cutoffs"][str(c)]["by_status"] for c in cutoffs} if cur_ran else {}
    rep["agreement_with_csm_calls"] = "not assessed: no status_feedback records exist for these dates in the replay copy"
    return rep

def show(rep, out=print):
    f = lambda x, s="": "n/a" if x is None else f"{x}{s}"
    sg = lambda x: "n/a" if x is None else f"{x:+} pts"
    out(f"Backtest of the green-churn watch: {rep['accounts_with_outcome']} accounts with an outcome ({rep['churn']} churned or downsized, {rep['renewed']} renewed)\n")
    for c in rep["cutoffs"]:
        st = rep["churners_by_status"].get(str(c)) or {}
        if st: out(f"Cutoff {c} days: status at cutoff (accounts / churned): " + ", ".join(f"{k} {v['accounts']}/{v['churned']}" for k, v in sorted(st.items())))
    out("")
    hdr = f"{'variant':<14}{'cutoff':>7}{'green':>7}{'g.churn':>8}{'watched':>8}{'caught':>7}{'false':>6}{'recall%':>8}{'prec%':>7}{'base%':>7}{'lift':>6}{'lead d':>7}"
    out(hdr); out("-" * len(hdr))
    for v, d in rep["per_variant"].items():
        if "cutoffs" not in d: out(f"{v:<14}  {d['not_assessed']}"); continue
        for c, x in d["cutoffs"].items():
            out(f"{v:<14}{c:>7}{x['green']:>7}{x['green_churners']:>8}{x['watched']:>8}{x['watched_churners']:>7}{x['false_watches']:>6}{f(x['recall_pct']):>8}{f(x['precision_pct']):>7}{f(x['base_rate_pct']):>7}{f(x['lift']):>6}{f(x['median_lead_days']):>7}")
        a = d["any_cutoff"]
        out(f"{'':<14}{'any':>7}{'':>7}{a['green_churners']:>8}{'':>8}{a['caught']:>7}{a['renewers_ever_watched']:>6}{f(a['recall_pct']):>8}{f(a['precision_pct']):>7}{'':>7}{'':>6}{f(a['median_first_watch_lead_days']):>7}")
        if d.get("note"): out(f"{'':<14}  {d['note']}")
    out("\nCalibration (green accounts by watch weight, current variant): accounts / churned (rate)")
    cur = rep["per_variant"].get("current")
    if cur and "cutoffs" in cur:
        for c, x in cur["cutoffs"].items():
            out(f"  cutoff {c}: " + "; ".join(f"{k}: {b['accounts']}/{b['churned']}" + (f" ({b['rate_pct']}%)" if b["rate_pct"] is not None else "") for k, b in x["calibration"].items()))
    late = rep["later_half"]
    out(f"\nLater half by renewal date ({late['accounts']} accounts, renewals after {late['from_renewal_date']}): recall and precision against current")
    for v, d in late["per_variant"].items():
        for c, x in d["cutoffs"].items():
            out(f"  {v:<14} cutoff {c}: caught {x['watched_churners']} of {x['green_churners']} green churners, {x['false_watches']} false; recall {f(x['recall_pct'], '%')}, precision {f(x['precision_pct'], '%')}"
                + ("" if v == "current" else f"; vs current: recall {sg(x.get('recall_delta_pts'))}, precision {sg(x.get('precision_delta_pts'))}"))
    out("\n" + rep["agreement_with_csm_calls"])

def main(argv=None):
    ap = argparse.ArgumentParser(description="Replay the green-churn watch on past renewals.")
    ap.add_argument("--exports", required=True); ap.add_argument("--outcomes", required=True); ap.add_argument("--cutoffs", default=",".join(map(str, DEFAULT_CUTOFFS)))
    ap.add_argument("--variants", default="current,Q-13,Q-14,Q-15,Q-16,Q-17,all"); ap.add_argument("--out"); ap.add_argument("--workers", type=int); ap.add_argument("--keep")
    a = ap.parse_args(argv)
    try:
        cutoffs = [int(x) for x in a.cutoffs.split(",") if x.strip()]; variants = parse_variants(a.variants); outcomes = load_outcomes(a.outcomes)
        if not cutoffs or any(c <= 0 for c in cutoffs): raise ValueError("--cutoffs must be positive whole numbers of days")
        result = run_replay(a.exports, outcomes, cutoffs, variants, keep=a.keep, workers=a.workers)
    except (ValueError, OSError) as e: sys.exit(f"STOP: {e}")
    rep = make_report(result); rep["errors"] = result["errors"]; rep["runtime_s"] = result["runtime_s"]; rep["shadow_counting"] = result["shadow_counting"]
    show(rep)
    if result["errors"]: print(f"\n{count_noun(len(result['errors']), 'stage error')}; first: {result['errors'][0]}")
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps({"report": rep, "accounts": result["accounts"]}, indent=1) + "\n", encoding="utf-8")
        print(f"\nwritten: {a.out}")

if __name__ == "__main__":
    main()
