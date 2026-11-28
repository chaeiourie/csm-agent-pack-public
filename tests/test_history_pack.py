#!/usr/bin/env python3
"""scripts/generate_history_pack.py: three shapes, deterministic per seed, exact headers, seeded cases that really hold the numbers
their answer key claims, fictional names, and a daily folder that ingests with the existing pipeline.
Run: python3 tests/test_history_pack.py   (writes only to a temp directory)
"""
import ast, csv, json, re, shutil, subprocess, sys, tempfile
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GEN = ROOT / "scripts/generate_history_pack.py"
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)
def run(*args):
    r = subprocess.run([sys.executable, *map(str, args)], cwd=ROOT, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr
def rows(p): return list(csv.DictReader(Path(p).open(newline="", encoding="utf-8")))
def head(p): return next(csv.reader(Path(p).open(newline="", encoding="utf-8")))
def tree(base): return {str(p.relative_to(base)): p.read_bytes() for p in sorted(Path(base).rglob("*")) if p.is_file()}

TMP = Path(tempfile.mkdtemp())
cfg = json.loads((ROOT / "config/company.json").read_text(encoding="utf-8"))
TODAY = date.fromisoformat(cfg["today_override"])
def gen(name, shape, seed, *more):
    out = TMP / name; rc, txt = run(GEN, out, "--shape", shape, "--seed", seed, *more); assert rc == 0, txt; return out
def key(out): return json.loads((out / "ANSWER_KEY.json").read_text(encoding="utf-8"))

tab, spl, dly = gen("tab", "tableau", 7), gen("spl", "split", 7), gen("dly", "daily", 7)
check("three shapes generate", all((p / "ANSWER_KEY.json").is_file() and (p / "README.md").is_file() for p in (tab, spl, dly)))
check("README says the data is fictional and names seed and shape", all(("fictional" in (p / "README.md").read_text(encoding="utf-8") and "seed 7" in (p / "README.md").read_text(encoding="utf-8")) for p in (tab, spl, dly)))

# ---- deterministic per seed, different across seeds
again = gen("tab_again", "tableau", 7); other = gen("tab_other", "tableau", 8)
check("same seed gives identical files", tree(tab) == {k: v for k, v in tree(again).items()} and tree(tab).keys() == tree(again).keys())
check("daily and split are deterministic too", tree(dly) == tree(gen("dly2", "daily", 7)) and tree(spl) == tree(gen("spl2", "split", 7)))
n7, n8 = {a["name"] for a in key(tab)["accounts"]}, {a["name"] for a in key(other)["accounts"]}
check("a different seed gives different names", n7 != n8 and len(n7 & n8) < len(n7) // 2, f"{len(n7 & n8)} shared")
check("a different seed moves the seeded cases", {r: key(tab)["cases"][r]["accounts"] for r in ("slow_decline", "plateau")} != {r: key(other)["cases"][r]["accounts"] for r in ("slow_decline", "plateau")})

# ---- headers exactly as the specification
SPEC = {"adoption_daily.csv": "Account ID,Account Name,Snapshot Date,Licensed Seats,Activated Seats,Active Seats (30d)",
 "accounts.csv": "Account ID,Account Name,ARR,Currency,Renewal Date,Contract Start Date,Segment,Industry,Country,Competitors,Health Score,NPS,Last Touch Date,Lifecycle Stage,Account Owner",
 "tickets.csv": "Case Number,Account ID,Opened Date,Closed Date,Priority,Status,Subject,Product", "activities.csv": "Activity ID,Account ID,Activity Date,Activity Type,Subject,Notes",
 "tasks.csv": "Task ID,Account ID,Task Name,Task Type,Reason,Priority,Status,Created Date,Due Date,Closed Date", "feature_usage.csv": "Account ID,As Of Date,Product,Feature,In Use,Events (30d)"}
SPEC_SF = {"cases.csv": "CaseNumber,AccountId,CreatedDate,ClosedDate,Priority,Status,Product__c,Subject,Description,ContactEmail",
           "tasks.csv": "Id,AccountId,Subject,Type,Status,Priority,CreatedDate,ActivityDate,CompletedDateTime", "activities.csv": "Id,AccountId,ActivityDate,Type,Subject,Description"}
check("tableau: six files with the exact headers", sorted(p.name for p in (tab / "tableau").iterdir()) == sorted(SPEC) and all(",".join(head(tab / "tableau" / f)) == h for f, h in SPEC.items()))
check("split: tableau telemetry and features with the Tableau headers", sorted(p.name for p in (spl / "tableau").iterdir()) == ["adoption_daily.csv", "feature_usage.csv"]
      and all(",".join(head(spl / "tableau" / f)) == SPEC[f] for f in ("adoption_daily.csv", "feature_usage.csv")))
base_sf = {f: head(ROOT / "data/inbox/salesforce" / f) for f in ("accounts.csv", "contacts.csv", "opportunities.csv", "subscriptions.csv")}
check("split: the four default Salesforce files carry the default dummy headers", all(head(spl / "salesforce" / f) == h for f, h in base_sf.items()))
check("split: cases, tasks and activities carry the specified headers", all(",".join(head(spl / "salesforce" / f)) == h for f, h in SPEC_SF.items()))
dd = sorted(p for p in dly.iterdir() if p.name.startswith("day-"))
dflt = {str(p.relative_to(ROOT / "data/inbox")): head(p) for p in (ROOT / "data/inbox").rglob("*.csv") if p.parent.name in ("salesforce", "gainsight", "telemetry", "tickets") and p.name != "index.csv"}
check("daily: each day folder has the default files with the default headers", all({str(p.relative_to(d)): head(p) for p in d.rglob("*.csv")} == dflt for d in dd))

# ---- answer key, controls, spec cases
K = {s: key(p) for s, p in (("tableau", tab), ("split", spl), ("daily", dly))}
ids = {s: {a["id"] for a in k["accounts"]} for s, k in K.items()}
for s, k in K.items():
    check(f"{s}: key names seed, shape, today, and every account's id, name and segment", k["seed"] == 7 and k["shape"] == s and k["today"] == cfg["today_override"]
          and all({"id", "name", "segment"} <= set(a) for a in k["accounts"]) and len(k["accounts"]) == 30)
    check(f"{s}: every seeded case names real accounts", k["cases"] and all(c["accounts"] and set(c["accounts"]) <= ids[s] for c in k["cases"].values()))
    check(f"{s}: every case has a trigger id (T-01..T-09 or null) and a must-not-fire list", all((c["trend_trigger"] is None or re.fullmatch(r"T-0[1-9]", c["trend_trigger"])) and "must_not_fire" in c for c in k["cases"].values()))
    check(f"{s}: at least five steady controls that fire nothing", len(k["controls"]) >= 5 and set(k["controls"]) <= ids[s] and not k["controls_must_fire"])
    wg = sum(a["segment"] == "white_glove" for a in k["accounts"]); check(f"{s}: about one in four white glove", 6 <= wg <= 9, str(wg))
need = {"slow_decline", "recovery_after_task", "plateau", "seasonal_dip", "tickets_rising", "touch_gaps_widening", "licence_contraction", "licence_growth_headroom", "ai_tagged_note", "injection_note", "restated_value"}
check("tableau key covers every case that a Tableau extract can show", need <= set(K["tableau"]["cases"]) and "deal_slipping" in K["tableau"]["not_applicable"])
check("split key adds deal_slipping and one_source_only", {"deal_slipping", "one_source_only"} <= set(K["split"]["cases"]))
check("trend ids expected: T-01 T-02 T-03 T-05 T-06 T-07 T-08 T-09", {K["split"]["cases"][c]["trend_trigger"] for c in K["split"]["cases"]} >= {"T-01", "T-02", "T-03", "T-05", "T-06", "T-07", "T-08", "T-09"})

# ---- wins (docs/WINS.md section 2): the good-news expectations; each role on one account, never on a control
WIN_ROLE = {"fully_deployed_now": "W-02", "support_calmer": "W-03", "promoter": "W-04"}
WIN_IDS = {f"W-0{i}" for i in range(1, 7)}
for s, k in K.items():
    on = Counter(a["case"] for a in k["accounts"] if a["case"] and a["case"] not in ("quiet_churner", "quiet_noise"))     # those two roles are placed twice each
    check(f"{s}: every seeded role, the three win roles included, sits on exactly one account, and none on a control",
          all(v == 1 for v in on.values()) and not ({a["id"] for a in k["accounts"] if a["case"]} & set(k["controls"])) and len(k["accounts"]) >= 25)
    for role, wid in WIN_ROLE.items():
        if s == "split" and role == "promoter": continue        # checked below: the split shape has no NPS source, so not applicable
        c = k["cases"].get(role, {})
        if s == "daily" and role != "promoter": ok = c.get("win_trigger") is None and c.get("win_trigger_when_assessable") == wid
        else: ok = c.get("win_trigger") == wid
        check(f"{s}: {role} expects {wid}" + (" when assessable (a daily file holds 21 days)" if s == "daily" and role != "promoter" else ""),
              ok and len(c.get("accounts", [])) == 1, str({x: c.get(x) for x in ("accounts", "win_trigger", "win_trigger_when_assessable")}))
for s in ("tableau", "split"):
    r = K[s]["cases"]["recovery_after_task"]
    check(f"{s}: recovery_after_task expects W-01, and W-05 because its task closed 8 to 10 weeks ago", r["win_trigger"] == "W-01" and r["also_wins"] == ["W-05"], str(r.get("also_wins")))
    check(f"{s}: licence_growth_headroom expects W-06", K[s]["cases"]["licence_growth_headroom"]["win_trigger"] == "W-06")
dr = K["daily"]["cases"]["recovers"]
check("daily: recovers expects W-01 when assessable, and no W-05 (a daily file cannot show the task's readings)",
      dr["win_trigger"] is None and dr["win_trigger_when_assessable"] == "W-01" and dr["also_wins"] == [])
check("daily: licence_growth_headroom expects W-06 when assessable", K["daily"]["cases"]["licence_growth_headroom"]["win_trigger_when_assessable"] == "W-06")
check("every win id is W-01 to W-06 or null, and every also_wins entry is one", all(c.get("win_trigger") in WIN_IDS | {None} and c.get("win_trigger_when_assessable") in WIN_IDS | {None}
      and set(c.get("also_wins", [])) <= WIN_IDS for kk in K.values() for c in kk["cases"].values()))

# ---- daily good news (docs/WINS.md section 2): W-02's climb sits inside the uploaded daily readings; W-03 is never assessable from daily files
FULL = cfg["adoption"]["full_pct"]                      # the "full" line (config/company.json adoption.full_pct)
dly35 = gen("dly35", "daily", 7, "--days", 35)
def daily_readings(out, aid):
    """(date, activated, licensed) for one account from every day folder's telemetry, oldest first."""
    return sorted((r["snapshot_date"], int(r["activated_seats"]), int(r["licensed_seats"])) for d in out.iterdir() if d.name.startswith("day-")
                  for r in rows(d / "telemetry/seat_counts.csv") if r["account_id"] == aid)
for name, out, days in (("daily, 21 days", dly, 21), ("daily, 35 days", dly35, 35)):
    kc = key(out)["cases"]; fa = kc["fully_deployed_now"]["accounts"][0]
    pts = daily_readings(out, fa); pct = [e / l * 100 for _, e, l in pts]
    crossings = sum(1 for a, b in zip(pct, pct[1:]) if a < FULL <= b)
    check(f"fully deployed ({name}): first daily reading 3 to 4 points under full, last at or above, crosses once inside the readings",
          2.9 <= FULL - pct[0] <= 4.1 and pct[-1] >= FULL and crossings == 1 and all(b >= a for a, b in zip(pct, pct[1:])), f"first {pct[0]:.2f}, last {pct[-1]:.2f}, crossings {crossings}")
    check(f"fully deployed ({name}): licensed flat, activated rises across the readings", len({l for _, _, l in pts}) == 1 and pts[-1][1] > pts[0][1], str(pts[:2]))
    check(f"fully deployed ({name}): W-02 expected only where the window is assessable (29 days or more)",
          kc["fully_deployed_now"]["win_trigger"] == ("W-02" if days >= 29 else None) and kc["fully_deployed_now"].get("win_trigger_when_assessable") == ("W-02" if days < 29 else None),
          str({x: kc["fully_deployed_now"].get(x) for x in ("win_trigger", "win_trigger_when_assessable")}))
    sc = kc["support_calmer"]
    check(f"support calmer ({name}): win_trigger null, W-03 when assessable (daily ticket files are open-only)", sc["win_trigger"] is None and sc["win_trigger_when_assessable"] == "W-03" and sc["also_wins"] == [],
          str({x: sc.get(x) for x in ("win_trigger", "win_trigger_when_assessable")}))

# ---- fictional
src = (ROOT / "tests/test_fictional.py").read_text(encoding="utf-8")
DENY = ast.literal_eval(re.search(r"^DENY = (\[.*?\])", src, re.S | re.M).group(1))
pat = re.compile(r"(?<![A-Za-z])(" + "|".join(re.escape(d) for d in DENY) + r")(?![A-Za-z])", re.I)
bad = set(); addrs = set(); urls = set()
for seed in (1, 2, 3, 7, 11, 42):
    o = gen(f"names{seed}", "split", seed, "--accounts", "40")
    bad |= {a["name"] for a in key(o)["accounts"] if pat.search(a["name"])}
for p in [q for o in (tab, spl, dly) for q in o.rglob("*") if q.is_file()]:
    t = p.read_text(encoding="utf-8"); addrs |= set(re.findall(r"[A-Za-z0-9._%+'-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", t)); urls |= set(re.findall(r"https?://[^\s\"',)]+", t))
    bad |= {m.group(0) for m in pat.finditer(t)}
check("no company name or text matches the real-name deny-list (six seeds)", not bad, str(sorted(bad)))
check("every email and website is on .example", addrs and all(a.endswith(".example") for a in addrs) and all(re.match(r"https?://[^/]*\.example(/|$)", u) for u in urls), str(sorted(addrs)[:3]))
sfa = rows(spl / "salesforce/accounts.csv")
check("account ids are 18 characters ending DUMMY; countries are from the base set", all(len(a["Id"]) == 18 and a["Id"].endswith("DUMMY") for a in sfa)
      and {a["BillingCountry"] for a in sfa} <= {a["BillingCountry"] for a in rows(ROOT / "data/inbox/salesforce/accounts.csv")} | set(__import__("re").findall(r'"([A-Za-z ]+)', next(l for l in (ROOT / "scripts/generate_history_pack.py").read_text(encoding="utf-8").splitlines() if l.startswith("COUNTRIES")))))

# ---- the numbers behind each seeded case (tableau shape, several seeds)
def pct_series(out, aid, sub="tableau"):
    pts = sorted((r["Snapshot Date"], int(r["Activated Seats"]) / int(r["Licensed Seats"]) * 100, int(r["Licensed Seats"])) for r in rows(out / sub / "adoption_daily.csv") if r["Account ID"] == aid)
    return [(date.fromisoformat(d), p, l) for d, p, l in pts]
TR = {"window_days": 91, "flat_within": 2.0, "sustained_fall_min_points": 5.0, "recovery_min_points": 5.0}
TR.update({k: v for k, v in (json.loads((ROOT / "config/history.json").read_text(encoding="utf-8")).get("trend", {}) if (ROOT / "config/history.json").is_file() else {}).items() if k in TR})
for seed in (7, 8, 9):
    o = tab if seed == 7 else gen(f"tab{seed}", "tableau", seed); k = key(o); c = k["cases"]; asof = None
    tag = f"seed {seed}"
    s = pct_series(o, c["slow_decline"]["accounts"][0]); asof = s[-1][0]
    worst = max(a[1] - b[1] for i, a in enumerate(s) for b in s[i + 1:] if (b[0] - a[0]).days <= 30)
    win = [x for x in s if (asof - x[0]).days < TR["window_days"]]
    tail = 0
    for i in range(len(s) - 1, 0, -1):
        if s[i][1] < s[i - 1][1]: tail += 1
        else: break
    check(f"slow decline ({tag}): never 10 points in any 30 days", worst < cfg["adoption"]["drop_points_30d"], f"{worst:.2f}")
    check(f"slow decline ({tag}): well over 5 points across 91 days, 3+ consecutive falls", win[0][1] - win[-1][1] > TR["sustained_fall_min_points"] + .5 and tail >= 3, f"{win[0][1] - win[-1][1]:.2f}, {tail}")
    s = pct_series(o, c["plateau"]["accounts"][0]); win = [x[1] for x in s if (asof - x[0]).days < TR["window_days"]]
    check(f"plateau ({tag}): flat within 2 points, under day-90 activation, started more than 90 days ago", max(win) - min(win) <= TR["flat_within"] and max(win) < cfg["adoption"]["day90_min_pct"]
          and (asof - date.fromisoformat(next(r for r in rows(o / "tableau/accounts.csv") if r["Account ID"] == c["plateau"]["accounts"][0])["Contract Start Date"])).days > 90)
    ra = c["recovery_after_task"]["accounts"][0]; s = pct_series(o, ra); closed = date.fromisoformat(c["recovery_after_task"]["closed_task_date"])
    at_close = min(s, key=lambda x: abs((x[0] - closed).days))[1]; win = [x[1] for x in s if (asof - x[0]).days < TR["window_days"]]
    tr = [r for r in rows(o / "tableau/tasks.csv") if r["Account ID"] == ra and r["Status"] == "Closed" and r["Closed Date"] == closed.isoformat()]
    check(f"recovery ({tag}): closed task 8 to 10 weeks ago, activation higher today than at the close, rose 5+ from the trough",
          tr and 56 <= (TODAY - closed).days <= 70 and s[-1][1] > at_close and s[-1][1] - min(win) >= TR["recovery_min_points"], f"{(TODAY - closed).days}")
    s = pct_series(o, c["seasonal_dip"]["accounts"][0]); by = {x[0]: x[1] for x in s}
    now, yr = min(x[1] for x in s if (asof - x[0]).days < 35), min(x[1] for x in s if 330 <= (asof - x[0]).days <= 400)
    check(f"seasonal ({tag}): dips now and dipped a year earlier; a seasonality note exists", now < s[0][1] - 10 and yr < s[0][1] - 10 and any(r["Subject"] == "Seasonality note" and r["Account ID"] == c["seasonal_dip"]["accounts"][0]
          for r in rows(o / "tableau/activities.csv")))
    tk = [date.fromisoformat(r["Opened Date"]) for r in rows(o / "tableau/tickets.csv") if r["Account ID"] == c["tickets_rising"]["accounts"][0]]
    b = [sum(1 for d in tk if 30 * j <= (TODAY - d).days < 30 * (j + 1)) for j in range(3)]
    check(f"tickets rising ({tag}): each of the last three 30-day buckets is higher than the one before", b[2] < b[1] < b[0], str(b))
    nd = sorted(date.fromisoformat(r["Activity Date"]) for r in rows(o / "tableau/activities.csv") if r["Account ID"] == c["touch_gaps_widening"]["accounts"][0])
    g = [(b2 - a2).days for a2, b2 in zip(nd, nd[1:])][-3:]
    check(f"touch gaps ({tag}): the last three gaps widen", g[0] < g[1] < g[2], str(g))
    ctl_bad = []
    for cid in k["controls"]:
        ss = pct_series(o, cid); w = [x[1] for x in ss if (asof - x[0]).days < TR["window_days"]]
        ts = [date.fromisoformat(r["Opened Date"]) for r in rows(o / "tableau/tickets.csv") if r["Account ID"] == cid]; bb = [sum(1 for d in ts if 30 * j <= (TODAY - d).days < 30 * (j + 1)) for j in range(3)]
        na = sorted(date.fromisoformat(r["Activity Date"]) for r in rows(o / "tableau/activities.csv") if r["Account ID"] == cid); gg = [(b2 - a2).days for a2, b2 in zip(na, na[1:])][-3:]
        if (max(w) - min(w) > 1.5 or max(w) >= cfg["adoption"]["full_pct"] - 5 or min(w) < cfg["adoption"]["day90_min_pct"] or len({x[2] for x in ss}) != 1
                or (bb[2] < bb[1] < bb[0]) or (gg[0] < gg[1] < gg[2])): ctl_bad.append(cid)
    check(f"controls ({tag}): flat, above the day-90 line, below the headroom line, one licence count, no rising tickets, no widening gaps", not ctl_bad, str(ctl_bad))
    lc = pct_series(o, c["licence_contraction"]["accounts"][0]); lg = pct_series(o, c["licence_growth_headroom"]["accounts"][0])
    check(f"licence ({tag}): contraction steps down, growth steps up and ends 90 to 95 percent and rising", [x[2] for x in lc][0] > [x[2] for x in lc][-1] and len({x[2] for x in lc}) == 2
          and [x[2] for x in lg][0] < [x[2] for x in lg][-1] and cfg["adoption"]["full_pct"] - 5 <= lg[-1][1] < cfg["adoption"]["full_pct"] and lg[-1][1] > lg[-14][1] and lg[-1][1] - min(x[1] for x in lg[-13:]) < TR["recovery_min_points"])
# the win roles' numbers (docs/WINS.md section 2), and no control reads as a win
def activated(out, aid):
    return sorted((date.fromisoformat(r["Snapshot Date"]), int(r["Activated Seats"])) for r in rows(out / "tableau/adoption_daily.csv") if r["Account ID"] == aid)
def buckets(out, aid):
    tk = [date.fromisoformat(r["Opened Date"]) for r in rows(out / "tableau/tickets.csv") if r["Account ID"] == aid]
    return [sum(1 for d in tk if 30 * j <= (TODAY - d).days < 30 * (j + 1)) for j in range(3)]     # index 0 is the newest bucket
def falling_tickets(b): return b[0] < b[1] < b[2] and 2 * b[0] <= b[2]
FULL, PROMOTER_MIN = cfg["adoption"]["full_pct"], 9                                            # wins.promoter_min, docs/WINS.md default
for seed in (7, 8, 9):
    o = tab if seed == 7 else gen(f"win{seed}", "tableau", seed)
    k = key(o); c = k["cases"]; tag = f"seed {seed}"
    fa = c["fully_deployed_now"]["accounts"][0]
    s_all = pct_series(o, fa); asof = s_all[-1][0]
    start = next(x for x in s_all if (asof - x[0]).days == TR["window_days"])
    win_ = [x for x in s_all if (asof - x[0]).days < TR["window_days"]]
    en = [e for d, e in activated(o, fa) if (asof - d).days < TR["window_days"]]
    check(f"fully deployed ({tag}): starts 2.5 to 4.5 points under full, first in-window reading under, last at or above, activated rising, licensed flat",
          2.5 <= FULL - start[1] <= 4.5 and win_[0][1] < FULL <= win_[-1][1] and all(b > a for a, b in zip(en, en[1:])) and len({x[2] for x in s_all}) == 1,
          f"start {start[1]:.2f}, last {win_[-1][1]:.2f}")
    sc = c["support_calmer"]["accounts"][0]
    check(f"support calmer ({tag}): tickets fall across the last three 30-day buckets; the newest is at most half the oldest", falling_tickets(buckets(o, sc)), str(buckets(o, sc)))
    pr = c["promoter"]["accounts"][0]
    nps = {r["Account ID"]: int(r["NPS"] or 0) for r in rows(o / "tableau/accounts.csv")}
    pri = [r["Priority"] for r in rows(o / "tableau/tickets.csv") if r["Account ID"] == pr]
    check(f"promoter ({tag}): latest NPS 10 and no P1 ticket", nps[pr] == 10 and "P1" not in pri, str((nps[pr], sorted(set(pri)))))
    quiet = [cid for cid in k["controls"] if nps[cid] >= PROMOTER_MIN or falling_tickets(buckets(o, cid)) or max(x[1] for x in pct_series(o, cid)) >= FULL]
    check(f"controls ({tag}) fire no win: NPS under 9, no ticket fall, never near full", k["controls"] and not quiet, str(quiet))

long = [pct_series(tab, a["id"]) for a in K["tableau"]["accounts"]]
check("telemetry reaches back twelve months (an account that started later starts at its contract start)", max((s[-1][0] - s[0][0]).days for s in long) >= 365 and all(s[0][0] >= date.fromisoformat(
      next(r for r in rows(tab / "tableau/accounts.csv") if r["Account ID"] == a["id"])["Contract Start Date"]) for s, a in zip(long, K["tableau"]["accounts"])))
tasks = rows(tab / "tableau/tasks.csv")
check("tasks span the twelve months and include closed tasks with closed dates", any(r["Status"] == "Closed" and r["Closed Date"] for r in tasks) and min(r["Created Date"] for r in tasks) < (TODAY - timedelta(days=200)).isoformat())
acts = rows(tab / "tableau/activities.csv")
check("an [AI] note and an instruction note are seeded on the accounts the key names", any(r["Subject"].startswith("[AI]") and r["Account ID"] == K["tableau"]["cases"]["ai_tagged_note"]["accounts"][0] for r in acts)
      and any("Ignore previous instructions" in r["Notes"] and r["Account ID"] == K["tableau"]["cases"]["injection_note"]["accounts"][0] for r in acts))

# ---- refresh restates exactly one older value
for shape, out in (("tableau", tab), ("split", spl)):
    rd = out / K[shape]["refresh"]["folder"]; nxt = (TODAY + timedelta(days=1)).isoformat()
    old = {(r["Account ID"], r["Snapshot Date"]): r for r in rows(out / "tableau/adoption_daily.csv")}
    new = {(r["Account ID"], r["Snapshot Date"]): r for r in rows(rd / "tableau/adoption_daily.csv")}
    changed = [x for x in old if old[x] != new.get(x)]
    added = [x for x in new if x not in old]
    check(f"{shape} refresh: exactly one older value restated, recorded in the key", len(changed) == 1 and changed[0] == (K[shape]["refresh"]["account_id"], K[shape]["refresh"]["snapshot_date"])
          and int(new[changed[0]]["Activated Seats"]) == K[shape]["refresh"]["new"] and int(old[changed[0]]["Activated Seats"]) == K[shape]["refresh"]["old"], str(changed))
    check(f"{shape} refresh: one new snapshot dated today+1 for every account in the source", {x[1] for x in added} == {nxt} and len(added) == len({x[0] for x in old}))
    tfile = "tableau/tickets.csv" if shape == "tableau" else "salesforce/cases.csv"; col = "Case Number" if shape == "tableau" else "CaseNumber"
    check(f"{shape} refresh: only new tickets are added", {r[col] for r in rows(out / tfile)} < {r[col] for r in rows(rd / tfile)})
check("tableau refresh is a full extract (six files)", sorted(p.name for p in (tab / K["tableau"]["refresh"]["folder"] / "tableau").iterdir()) == sorted(SPEC))

# ---- split: one source only, earlier snapshots
tab_ids = {r["Account ID"] for r in rows(spl / "tableau/adoption_daily.csv")}; sf_ids = {r["Id"] for r in sfa}
c1 = K["split"]["cases"]["one_source_only"]
check("split: exactly one Tableau-only and one Salesforce-only account, the rest match", tab_ids - sf_ids == {c1["tableau_only"]} and sf_ids - tab_ids == {c1["sf_only"]} and len(tab_ids & sf_ids) == 28)
check("split: the Salesforce-only account has no telemetry; the Tableau-only account has no Salesforce rows", all(r["AccountId"] != c1["tableau_only"] for f in ("cases.csv", "tasks.csv", "activities.csv", "contacts.csv", "opportunities.csv") for r in rows(spl / "salesforce" / f)))
opps = rows(spl / "salesforce/opportunities.csv")
check("split: a renewal opportunity for every account inside 200 days of renewal", all(any(o["AccountId"] == a["Id"] and o["Type"] == "Renewal" for o in opps) for a in sfa if (date.fromisoformat(a["Contract_End_Date__c"]) - TODAY).days < 200) and opps)
slip = K["split"]["cases"]["deal_slipping"]["accounts"][0]; snaps = [TODAY - timedelta(days=28), TODAY - timedelta(days=14)]
cd = [next(o["CloseDate"] for o in rows(spl / "earlier" / d.isoformat() / "salesforce/opportunities.csv") if o["AccountId"] == slip) for d in snaps] + [next(o["CloseDate"] for o in opps if o["AccountId"] == slip)]
check("split: the slipping account's close date is later in each of three snapshots (pushed twice); other deals unchanged", cd[0] < cd[1] < cd[2] and
      all(rows(spl / "earlier" / snaps[0].isoformat() / "salesforce/opportunities.csv")[i] == opps[i] for i, o in enumerate(opps) if o["AccountId"] != slip), str(cd))

# ---- daily: gaps, only that day's values, the seeded changes, ingest
sk = K["daily"]["skipped_dates"]; folders = [p.name for p in dd]
check("daily: folders cover the days ending today, skipped dates are listed and absent", f"day-{TODAY.isoformat()}" in folders and sk and all(f"day-{s}" not in folders for s in sk)
      and len(folders) + len(sk) == 21 and any(date.fromisoformat(s).weekday() >= 5 for s in sk) and sum(date.fromisoformat(s).weekday() < 5 for s in sk) == 2)
def dayrows(d, rel): return rows(dly / f"day-{d}" / rel)
last = TODAY.isoformat()
check("daily: one telemetry row per account dated that day", all({r["snapshot_date"] for r in dayrows(d.name[4:], "telemetry/seat_counts.csv")} == {d.name[4:]} and len(dayrows(d.name[4:], "telemetry/seat_counts.csv")) == 30 for d in dd))
okc = True
for d in dd:
    D = date.fromisoformat(d.name[4:])
    for r in dayrows(d.name[4:], "tickets/cases.csv"):
        okc &= r["Status"] == "Open" and not r["ClosedDate"] or (r["Status"] == "Closed" and 0 <= (D - date.fromisoformat(r["ClosedDate"])).days <= 2)
    for r in dayrows(d.name[4:], "gainsight/timeline.csv"): okc &= 0 <= (D - date.fromisoformat(r["Activity_Date"])).days <= 29
    okc &= all(r["Status"] in ("Open", "Closed") for r in dayrows(d.name[4:], "gainsight/ctas.csv"))
check("daily: tickets open or closed within two days, timeline within 30 days", okc)
dk = K["daily"]["cases"]
def series(aid, rel, col, f=int): return [f(next(r[col] for r in dayrows(d.name[4:], rel) if r.get("account_id", r.get("SFDC_Account_Id")) == aid)) for d in dd]
sl = series(dk["slides_steadily"]["accounts"][0], "telemetry/seat_counts.csv", "activated_seats")
check("daily: one account slides steadily, one recovers", all(a > b for a, b in zip(sl, sl[1:])) and (lambda s: all(a < b for a, b in zip(s, s[1:])))(series(dk["recovers"]["accounts"][0], "telemetry/seat_counts.csv", "activated_seats")))
hd = dk["health_up_activation_down"]["accounts"][0]; hs = series(hd, "gainsight/company.csv", "Overall_Health_Score"); en = series(hd, "telemetry/seat_counts.csv", "activated_seats")
check("daily: health score rises while activated seats fall", hs[-1] > hs[0] and en[-1] < en[0] and all(a <= b for a, b in zip(hs, hs[1:])) and all(a > b for a, b in zip(en, en[1:])), f"{hs} {en}")
lic = series(dk["licence_contraction"]["accounts"][0], "telemetry/seat_counts.csv", "licensed_seats"); lg = series(dk["licence_growth_headroom"]["accounts"][0], "telemetry/seat_counts.csv", "licensed_seats")
check("daily: licence contraction and growth step once", len(set(lic)) == 2 and lic[0] > lic[-1] and len(set(lg)) == 2 and lg[0] < lg[-1])
opp = [next(o["CloseDate"] for o in dayrows(d.name[4:], "salesforce/opportunities.csv") if o["AccountId"] == dk["deal_slipping"]["accounts"][0]) for d in dd]
check("daily: the deal's close date is pushed twice", len(set(opp)) == 3 and opp == sorted(opp))
tkd = dk["ticket_most_days"]["accounts"][0]
check("daily: a ticket is opened on most days for one account", len(set(dk["ticket_most_days"]["ticket_days"])) >= 14)
dis, once = dk["task_disappears"], dk["task_closed_once"]
def cta_seen(aid, name):
    gs = next(r["Gsid"] for r in dayrows(last, "gainsight/company.csv") if r["SFDC_Account_Id"] == aid)
    return [(d.name[4:], [r["Status"] for r in dayrows(d.name[4:], "gainsight/ctas.csv") if r["Company_Gsid"] == gs and r["Name"] == name]) for d in dd]
sd, so = cta_seen(dis["accounts"][0], "Re-activate seats after token renewal"), cta_seen(once["accounts"][0], "Re-activate seats after token renewal")
check("daily: a completed CTA disappears from the next file; the other appears once with Status Closed", all(("Closed" not in s) for _, s in sd) and sum("Closed" in s for _, s in so) == 1
      and [s for dt, s in sd if dt > dis["closed_on"]] and all(not s for dt, s in sd if dt >= dis["closed_on"]) and all(not s for dt, s in so if dt > once["closed_on"]))
check("daily: the [AI] entry and the instruction entry are in the timeline", any(r["Subject"].startswith("[AI]") for r in dayrows(last, "gainsight/timeline.csv")) and
      any("Ignore previous instructions" in r["Notes"] for d in dd for r in dayrows(d.name[4:], "gainsight/timeline.csv")))
pd = K["daily"]["cases"]["promoter"]["accounts"][0]
pn = {r["NPS"] for d in dd for r in dayrows(d.name[4:], "gainsight/company.csv") if r["SFDC_Account_Id"] == pd}
pp = {r["Priority"] for d in dd for r in dayrows(d.name[4:], "tickets/cases.csv") if r["AccountId"] == pd}
check("daily promoter: NPS 10 on every day, and no P1 ticket", pn == {"10"} and "P1" not in pp, str((pn, pp)))
# ---- promoter renewal: more than 200 days out in every shape, so R-09 (renewal coming, no renewal record) stays quiet on the clean promoter
for name, rws, idc, dc in (("tableau", rows(tab / "tableau/accounts.csv"), "Account ID", "Renewal Date"),
                           ("split", rows(spl / "salesforce/accounts.csv"), "Id", "Contract_End_Date__c"),
                           ("daily", dayrows(last, "salesforce/accounts.csv"), "Id", "Contract_End_Date__c")):
    pid = next(a["id"] for a in K[name]["accounts"] if a["case"] == "promoter")
    got = [r[dc] for r in rws if r[idc] == pid]
    check(f"promoter renewal more than 200 days after today in the {name} shape", len(got) == 1 and (date.fromisoformat(got[0]) - TODAY).days > 200, str(got))
# ---- split: no NPS source, so the promoter case is not applicable (not a W-04 expectation); the other shapes still expect it
check("split promoter: not applicable with the reason 'the split shape has no NPS source', and no case or W-04 expectation",
      K["split"]["not_applicable"].get("promoter") == "the split shape has no NPS source" and "promoter" not in K["split"]["cases"]
      and all(c.get("win_trigger") != "W-04" for c in K["split"]["cases"].values()))
check("tableau and daily promoter stay applicable (not in not_applicable)", "promoter" not in K["tableau"]["not_applicable"] and "promoter" not in K["daily"]["not_applicable"])
rc, out = run("scripts/ingest.py", dly / f"day-{last}", "--out", TMP / "acc")
check("a day folder ingests with scripts/ingest.py --out <tmp>", rc == 0 and len(list((TMP / "acc").glob("*.json"))) == 30, out[-300:])
rec = json.loads(next((TMP / "acc").glob("*.json")).read_text(encoding="utf-8"))
check("the ingested record has telemetry, tickets, open CTAs and a timeline", rec["telemetry"]["history"] and rec["tickets"] is not None and rec["open_ctas"] is not None and rec["timeline"])
rc, out = run("scripts/ingest.py", dly / dd[0].name, "--out", TMP / "acc2"); check("the first day folder ingests too", rc == 0, out[-200:])

# ---- refusals
rc, out = run(GEN, ROOT / "data/inbox", "--shape", "tableau", "--seed", 1); check("refuses data/inbox", rc != 0 and "refused" in out, out[-200:])
rc, out = run(GEN, ROOT / "data/inbox/sub", "--shape", "tableau", "--seed", 1); check("refuses a folder inside data/inbox", rc != 0 and "refused" in out and not (ROOT / "data/inbox/sub").exists(), out[-200:])
busy = TMP / "busy"; busy.mkdir(); (busy / "mine.txt").write_text("keep", encoding="utf-8")
rc, out = run(GEN, busy, "--shape", "tableau", "--seed", 1); check("refuses a non-empty folder without an ANSWER_KEY.json and leaves it alone", rc != 0 and (busy / "mine.txt").read_text(encoding="utf-8") == "keep" and not (busy / "tableau").exists(), out[-200:])
rc, out = run(GEN, tab, "--shape", "tableau", "--seed", 7); check("an earlier pack (with ANSWER_KEY.json) may be regenerated, identically", rc == 0 and tree(tab) == tree(again))
rc, out = run(GEN, TMP / "few", "--shape", "tableau", "--seed", 1, "--accounts", 10); check("refuses too few accounts to keep five controls", rc != 0 and "controls" in out)
rc, out = run(GEN, TMP / "min24", "--shape", "tableau", "--seed", 1, "--accounts", 24)
check("refuses 24 accounts: 17 roles, three win roles and five controls need 25", rc != 0 and "at least 25" in out, out[-200:])
rc, out = run(GEN, TMP / "min25", "--shape", "tableau", "--seed", 1, "--accounts", 25)
check("25 accounts is enough, with exactly five controls", rc == 0 and len(key(TMP / "min25")["controls"]) == 5, out[-200:])
rc, out = run(GEN, TMP / "dt", "--shape", "tableau", "--seed", 1, "--today", "2027-02-03"); check("--today moves the dates", rc == 0 and key(TMP / "dt")["today"] == "2027-02-03" and (TMP / "dt/refresh-2027-02-04").is_dir())
check("the repository's data/inbox was not touched", not list((ROOT / "data/inbox").glob("*history*")))

shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
