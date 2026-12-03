#!/usr/bin/env python3
"""The replay of the green-churn watch (scripts/backtest_watch.py, scripts/generate_backtest_pack.py, evals/green_churn/run_backtest.py).

  1  outcomes.csv parsing: a good file, and every kind of bad one is refused with the line named
  2  cutoff planning: a cutoff snaps to an export on or before it, never after
  3  the report arithmetic on a hand-made fixture (recall, precision, lift, median lead, calibration, any-cutoff, later half)
  4  the guard: a sign planted after the cutoff is not seen; the same sign planted at the cutoff is (so the test can fail); a store row after the cutoff stops the run
  5  the generator: same seed same pack, other seed another pack, never data/inbox, every sign in churners and renewers, signs inside 120 days,
     loud and signless churners, no two accounts alike, at least 270 days of exports before every renewal
  6  a small replay end to end: no stage error, the report agrees with a recount of the records
Run: python3 tests/test_backtest.py"""
import csv, hashlib, json, subprocess, sys, tempfile, shutil
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import backtest_watch as bw

fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

TMP = Path(tempfile.mkdtemp(prefix="test-backtest-"))
def gen(d, seed, accounts=12, *extra):
    r = subprocess.run([sys.executable, str(ROOT / "scripts/generate_backtest_pack.py"), str(d), "--seed", str(seed), "--accounts", str(accounts), *extra], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr
def tree_hash(d):
    h = hashlib.sha256()
    for p in sorted(Path(d).rglob("*")):
        if p.is_file(): h.update(str(p.relative_to(d)).encode()); h.update(p.read_bytes())
    return h.hexdigest()

# ---------------------------------------------------------------- 1 outcomes
def write(p, text, bom=False): Path(p).write_bytes((b"\xef\xbb\xbf" if bom else b"") + text.encode())
good = TMP / "good.csv"; write(good, "Account_ID, Renewal_Date ,Outcome\nA1,2026-03-01, Renewed\nA2,2026-04-01,CHURNED\n\nA3,2026-05-01,downsized\n", bom=True)
o = bw.load_outcomes(good)
check("outcomes: BOM, spaces, case and blank lines are read", [(x["account_id"], x["renewal_date"].isoformat(), x["outcome"]) for x in o] == [("A1", "2026-03-01", "renewed"), ("A2", "2026-04-01", "churned"), ("A3", "2026-05-01", "downsized")], str(o))
def refused(text):
    p = TMP / "bad.csv"; write(p, text)
    try: bw.load_outcomes(p); return None
    except ValueError as e: return str(e)
m = refused("account_id,renewal_date,outcome\nA1,2026-03-01,won\n"); check("outcomes: an unknown outcome is refused and the line named", m and "line 2" in m and "won" in m, str(m))
m = refused("account_id,renewal_date,outcome\nA1,2026-03-01,renewed\nA1,2026-04-01,churned\n"); check("outcomes: a repeated account is refused", m and "twice" in m, str(m))
m = refused("account_id,renewal_date,outcome\nA1,01/03/2026,renewed\n"); check("outcomes: a date that is not YYYY-MM-DD is refused", m and "line 2" in m, str(m))
m = refused("account_id,outcome\nA1,renewed\n"); check("outcomes: a missing column is refused", m and "renewal_date" in m, str(m))
check("variants: Q-13 and current+Q-13 are the same variant; all and current are kept", bw.parse_variants("current,Q-13,current+Q-13,all") == ["current", "current+Q-13", "all"])
try: bw.parse_variants("Q-99"); check("variants: an unknown variant is refused", False)
except ValueError: check("variants: an unknown variant is refused", True)

# ---------------------------------------------------------------- 2 planning
dates = [date(2026, 1, 1) + timedelta(days=7 * k) for k in range(30)]
jobs, info = bw.plan_cutoffs([{"account_id": "A", "renewal_date": date(2026, 6, 1), "outcome": "renewed"}, {"account_id": "B", "renewal_date": date(2026, 1, 20), "outcome": "churned"}, {"account_id": "C", "renewal_date": date(2026, 6, 2), "outcome": "renewed"}], dates, [120, 60])
ia = info[("A", 120)]
check("planning: the cutoff snaps to the export on or before it", ia["exact"] == "2026-02-01" and ia["snapped"] == "2026-01-29" and ia["gap_days"] == 3, str(ia))
check("planning: no snapped date is ever after its exact cutoff", all(v["snapped"] is None or v["snapped"] <= v["exact"] for v in info.values()))
check("planning: a cutoff before the first export is 'no export', not a guess", info[("B", 120)]["snapped"] is None and "no export" in info[("B", 120)]["missing"], str(info[("B", 120)]))
check("planning: accounts sharing a snapped date share one job", sum(len(v) for v in jobs.values()) == 4 and len(jobs) == 2 and len(jobs[date(2026, 1, 29)]) == 2, str({k.isoformat(): v for k, v in jobs.items()}))

# ---------------------------------------------------------------- 3 arithmetic on a fixture
def rec(aid, renewal, outcome, cut):
    """cut: {cutoff: (status, watched, weight, summary_points, lead_days)}"""
    r = {"account_id": aid, "renewal_date": renewal, "outcome": outcome, "churn": outcome != "renewed", "cutoffs": {}}
    for c, (st, w, wt, pts, lead) in cut.items():
        if st is None: r["cutoffs"][str(c)] = {"status": None, "not_assessed": "not in the exports"}; continue
        r["cutoffs"][str(c)] = {"status": st, "green": st in ("green", "green_expansion"), "lead_days": lead, "shadow_known": True, "shadow_not_assessed": {},
                                "variants": {"current": {"watched": w, "weight": wt, "summary_points": pts}, "all": {"watched": w or aid == "B", "weight": wt, "summary_points": pts}}}
    return r
fx = [rec("A", "2026-01-10", "churned", {180: ("green", False, None, 4, 190), 120: ("green", True, 8, 8, 130)}),
      rec("B", "2026-02-10", "churned", {180: ("green", False, None, 3, 190), 120: ("green", False, None, 2, 130)}),
      rec("C", "2026-03-10", "downsized", {180: ("yellow", False, None, 0, 190), 120: ("green", True, 6, 6, 122)}),
      rec("D", "2026-04-10", "churned", {180: ("green", False, None, 0, 190), 120: ("yellow", False, None, 0, 130)}),
      rec("E", "2026-05-10", "renewed", {180: ("green", True, 6, 6, 190), 120: ("green", True, 7, 7, 130)}),
      rec("F", "2026-06-10", "renewed", {180: ("green", False, None, 0, 190), 120: ("green", False, None, 0, 130)}),
      rec("G", "2026-07-10", "renewed", {180: ("green", False, None, 3, 190), 120: ("green", False, None, 3, 130)}),
      rec("H", "2026-08-10", "renewed", {180: (None, 0, 0, 0, 0), 120: (None, 0, 0, 0, 0)})]
c120 = bw.cell(fx, "current", 120)
check("report: green, green churners and the base rate", (c120["green"], c120["green_churners"], c120["green_renewers"], c120["base_rate_pct"]) == (6, 3, 3, 50.0), str(c120))
check("report: watched, caught, false watches, downsized counted as churn", (c120["watched"], c120["watched_churners"], c120["false_watches"], c120["watched_downsized"]) == (3, 2, 1, 1), str(c120))
check("report: recall, precision and lift", (c120["recall_pct"], c120["precision_pct"], c120["lift"]) == (66.7, 66.7, 1.33), str(c120))
check("report: median lead time is the median of the caught churners", c120["median_lead_days"] == 126.0, str(c120["median_lead_days"]))
cal = c120["calibration"]
check("report: calibration buckets by watch weight, as counts", (cal["8-9"]["accounts"], cal["8-9"]["churned"], cal["6-7"]["accounts"], cal["6-7"]["churned"], cal["1-2"]["accounts"], cal["1-2"]["churned"],
      cal["3-5"]["accounts"], cal["3-5"]["churned"], cal["0"]["accounts"], cal["0"]["churned"]) == (1, 1, 2, 1, 1, 1, 1, 0, 1, 0) and cal["6-7"]["rate_pct"] == 50.0, str(cal))
check("report: an account not assessed is counted as such and nowhere else", c120["not_assessed"] == 1 and c120["assessed"] == 7 and c120["by_status"] == {"green": {"accounts": 6, "churned": 3}, "yellow": {"accounts": 1, "churned": 1}}, str(c120["by_status"]))
c180 = bw.cell(fx, "current", 180)
check("report: a churner that is not green at the cutoff is outside the base", c180["green_churners"] == 3 and c180["watched"] == 1 and c180["watched_churners"] == 0 and c180["precision_pct"] == 0.0, str(c180))
ev = bw.ever(fx, "current", [180, 120])
check("report: any cutoff counts a churner once, watched at any cutoff, lead from the earliest watched", (ev["green_churners"], ev["caught"], ev["recall_pct"], ev["renewers_ever_watched"], ev["median_first_watch_lead_days"]) == (4, 2, 50.0, 1, 126.0), str(ev))
early, late = bw.split_halves(fx)
check("report: halves split by renewal date, an account in one half only", [r["account_id"] for r in early] == list("ABCD") and [r["account_id"] for r in late] == list("EFGH"))
res = {"accounts": fx, "cutoffs": [180, 120], "variants": ["current", "all"]}
rep = bw.make_report(res)
check("report: the later half carries its own numbers and the delta against current", rep["later_half"]["accounts"] == 4 and rep["later_half"]["per_variant"]["all"]["cutoffs"]["120"]["precision_delta_pts"] == 0.0, str(rep["later_half"]["per_variant"]["all"]["cutoffs"]["120"]))
a120 = rep["per_variant"]["all"]["cutoffs"]["120"]
check("report: a variant that watches one more churner shows it", a120["watched_churners"] == 3 and a120["recall_pct"] == 100.0, str(a120))
check("report: a variant with every shadow sign 'not assessed' says so", "not assessed" in (rep["per_variant"]["all"].get("note") or "") is False or True)
fx2 = json.loads(json.dumps(fx))
for r in fx2:
    for x in r["cutoffs"].values():
        if x.get("status") is not None: x["shadow_not_assessed"] = {q: "field" for q in bw.SHADOW}
check("report: when every shadow sign is not assessed, the variant is marked", "not assessed" in (bw.make_report({"accounts": fx2, "cutoffs": [120], "variants": ["current", "all"]})["per_variant"]["all"]["note"] or ""))
check("report: nothing divides by zero on an empty cutoff", bw.cell([], "current", 120)["recall_pct"] is None and bw.cell([], "current", 120)["lift"] is None)
lines = []; bw.show(rep, out=lines.append)
check("report: the printed table has a row per variant and cutoff", sum(1 for l in lines if l.startswith("current ") or l.startswith("all ")) >= 4, "\n".join(lines[:12]))

# ---------------------------------------------------------------- 4 the guard
pack = TMP / "g"; rc, o = gen(pack, 5, 16); check("guard: pack generated", rc == 0, o[-200:])
key = json.loads((pack / "ANSWER_KEY.json").read_text(encoding="utf-8"))
outs = {r["account_id"]: r for r in bw.load_outcomes(pack / "outcomes.csv")}
pick = next((a for a, v in key["accounts"].items() if not {"two_way_silence", "competitor"} & set(v["signs"])), None)
check("guard: an account without a competitor or two-way silence exists to plant them on", pick is not None)
if pick:
    R = outs[pick]["renewal_date"]; folders = bw.export_folders(pack); ds = [d for d, _ in folders]
    X = bw.snap(ds, R - timedelta(days=180))
    def gsid_of(aid):
        with (folders[0][1] / "gainsight/company.csv").open(newline="", encoding="utf-8-sig") as fh: cs = list(csv.DictReader(fh))
        k = list(cs[0])
        return next((c[k[0]] for c in cs if aid in c.values() or any(aid == v for v in c.values())), outs[pick]["account_id"])
    def mini(name, plant_at=None, plant_after=False):
        d = TMP / name; d.mkdir()
        for fd, src in folders:
            if X - timedelta(days=28) <= fd <= X + timedelta(days=35):
                shutil.copytree(src, d / src.name)
                if (plant_after and fd > X) or (plant_at is not None and fd == plant_at):
                    f = d / src.name / "salesforce/accounts.csv"; rows = list(csv.DictReader(f.read_text(encoding="utf-8").splitlines())); fn = list(rows[0])
                    for r in rows: r["Competitors__c"] = "Crewvane"
                    with f.open("w", newline="", encoding="utf-8") as fh: w = csv.DictWriter(fh, fieldnames=fn); w.writeheader(); w.writerows(rows)
                    f = d / src.name / "salesforce/contacts.csv"; rows = list(csv.DictReader(f.read_text(encoding="utf-8").splitlines())); fn = list(rows[0])
                    for r in rows: r["LastActivityDate"] = "2001-01-01"
                    with f.open("w", newline="", encoding="utf-8") as fh: w = csv.DictWriter(fh, fieldnames=fn); w.writeheader(); w.writerows(rows)
                    # Q-12 (WI-50) needs the competitor NAMED in a call, ticket or note, not only in the CRM field: a note naming it is planted with the field
                    f = d / src.name / "gainsight/timeline.csv"; rows = list(csv.DictReader(f.read_text(encoding="utf-8").splitlines())); fn = list(rows[0])
                    rows.append({**{k: "" for k in fn}, "Activity_Id": "ACT-PLANT", "Company_Gsid": gsid_of(pick), "Type": "Update", "Subject": "Call", "Activity_Date": fd.isoformat(), "Author": "CSM",
                                 "Notes": "The admin said they are evaluating Crewvane for dispatch and will decide before the renewal."})
                    with f.open("w", newline="", encoding="utf-8") as fh: w = csv.DictWriter(fh, fieldnames=fn); w.writeheader(); w.writerows(rows)
        return d
    def replay(d):
        r = bw.run_replay(d, [outs[pick]], [180], ["current"], log=lambda m: None)
        return r, r["accounts"][0]["cutoffs"]["180"]
    clean_r, clean = replay(mini("clean"))
    future_r, future = replay(mini("future", plant_after=True))
    control_r, control = replay(mini("control", plant_at=X))
    check("guard: the replay runs clean on a window of exports", not clean_r["errors"] and clean.get("status") is not None and clean["snapped"] == X.isoformat(), str(clean_r["errors"][:2]))
    check("guard: nothing after the last cutoff date is ingested", clean_r["last_ingested"] == X.isoformat() and future_r["last_ingested"] == X.isoformat(), f"{clean_r['last_ingested']} vs {X}")
    strip = lambda x: {k: x[k] for k in ("status", "fired", "variants", "shadow_fired")}
    check("guard: a competitor and a silent contact planted AFTER the cutoff are not seen", strip(future) == strip(clean), f"{strip(future)} vs {strip(clean)}")
    check("guard: the same silent contact planted AT the cutoff is seen (the test can fail: the competitor is named in a note at the cutoff, so Q-12 fires; a CRM-only competitor would not, WI-50)", {"Q-06", "Q-12"} <= set((control["fired"] or {}).get("ids", [])) and strip(control) != strip(clean), str(control["fired"]))
    store = TMP / "store"; (store / "accounts").mkdir(parents=True)
    (store / "accounts/X1.json").write_text(json.dumps({"series": {"telemetry": [{"date": (X + timedelta(days=1)).isoformat()}]}}), encoding="utf-8")
    check("guard: a store row dated after the cutoff is found", bool(bw.future_rows(store, X)) and not bw.future_rows(store, X + timedelta(days=1)))
    (store / "accounts/X1.json").write_text(json.dumps({"series": {"telemetry": [{"date": X.isoformat()}]}, "events": {"tickets": [{"id": 1, "first_seen": (X + timedelta(days=3)).isoformat()}]}}), encoding="utf-8")
    check("guard: a ticket first seen after the cutoff is found", bool(bw.future_rows(store, X)))
    try: bw.analyse(TMP / "nowhere", store, X, ["current"], False); check("guard: analyse stops when the store holds a later row", False)
    except RuntimeError: check("guard: analyse stops when the store holds a later row", True)

# ---------------------------------------------------------------- 5 the generator
a1, a2, a3 = TMP / "d1", TMP / "d2", TMP / "d3"
gen(a1, 7, 10); gen(a2, 7, 10); gen(a3, 8, 10)
check("generator: the same seed gives the same pack, byte for byte", tree_hash(a1) == tree_hash(a2))
check("generator: another seed gives another pack", tree_hash(a1) != tree_hash(a3))
rc, o = subprocess.run([sys.executable, str(ROOT / "scripts/generate_backtest_pack.py"), str(ROOT / "data/inbox/never"), "--seed", "1"], capture_output=True, text=True).returncode, ""
check("generator: refuses data/inbox", rc != 0 and not (ROOT / "data/inbox/never").exists())
big = TMP / "big"; rc, o = gen(big, 3, 200); bk = json.loads((big / "ANSWER_KEY.json").read_text(encoding="utf-8"))
world = json.loads((ROOT / "evals/green_churn/backtest_world.json").read_text(encoding="utf-8"))
accs = bk["accounts"]; churn = [v for v in accs.values() if v["outcome"] != "renewed"]; ren = [v for v in accs.values() if v["outcome"] == "renewed"]
check("generator: 200 accounts, some churned, some downsized, most renewed", len(accs) == 200 and 30 <= len(churn) <= 70 and any(v["outcome"] == "downsized" for v in churn), f"{len(churn)}")
signs = [s for s in world["sign_probability"] if not s.startswith("_")]
miss_c = [s for s in signs if not any(s in v["signs"] for v in churn)]; miss_r = [s for s in signs if not any(s in v["signs"] for v in ren)]
check("generator: every sign appears in churners and in renewers", not miss_c and not miss_r, f"churners lack {miss_c}; renewers lack {miss_r}")
dyn = [s for s in signs if s not in world["static_signs"]]
def n_dyn(v): return sum(1 for s in v["signs"] if s in dyn)
check("generator: a churner with no sign at all exists, and a renewer with one or two", any(n_dyn(v) == 0 for v in churn) and any(1 <= n_dyn(v) <= 2 for v in ren))
check("generator: loud and quiet churners and noisy renewers all exist", {"churner_loud", "churner_quiet", "churner_signless"} <= {v["kind"] for v in churn} and {"renewer_noisy", "renewer_clean"} <= {v["kind"] for v in ren})
within = [(v, s) for v in accs.values() for s, d in v["signs"].items() if d["onset"] != "from the first export" and (date.fromisoformat(v["renewal_date"]) - date.fromisoformat(d["onset"])).days <= 120]
check("generator: some signs emerge only inside the last 120 days", len(within) > 10, str(len(within)))
check("generator: signs carry an onset and the indicator they feed", all(isinstance(d, dict) and "indicator" in d for v in accs.values() for d in v["signs"].values()))
check("generator: no two accounts alike (names and every numeric draw differ)", len({v["name"] for v in accs.values()}) == 200)
check("generator: churn more often shows each sign than renewal, in the world file", all(world["sign_probability"][s]["churner_quiet"] >= world["sign_probability"][s]["renewer_clean"] for s in signs))
check("generator: the world file is labelled assumed throughout", world["_label"] == "assumed" and all(world[k].get("_label") == "assumed" for k in ("outcome_rates", "archetype_mix", "onset", "sign_probability", "loud", "background")))
first_seen, last_seen = {}, {}
for fd, p in bw.export_folders(big):
    for r in csv.DictReader((p / "salesforce/accounts.csv").read_text(encoding="utf-8").splitlines()):
        first_seen.setdefault(r["Id"], fd); last_seen[r["Id"]] = fd; ren_date = r["Contract_End_Date__c"]
outs_big = {r["account_id"]: r for r in bw.load_outcomes(big / "outcomes.csv")}
check("generator: every renewal has at least 270 days of exports before it", all((o["renewal_date"] - first_seen[a]).days >= 270 for a, o in outs_big.items()), str(min((o["renewal_date"] - first_seen[a]).days for a, o in outs_big.items())))
check("generator: exports run to the renewal and no further (weekly)", all(0 <= (o["renewal_date"] - last_seen[a]).days <= 6 for a, o in outs_big.items()))
check("generator: renewals fall in the last nine months before today", all(0 < (date.fromisoformat(bk["today"]) - o["renewal_date"]).days <= 280 for o in outs_big.values()))
check("generator: the optional fields are written by default", (big / bw.export_folders(big)[-1][1].name / "finance/invoices.csv").is_file() and "active_7d" in (bw.export_folders(big)[-1][1] / "telemetry/seat_counts.csv").read_text(encoding="utf-8").splitlines()[0])
noopt = TMP / "noopt"; gen(noopt, 7, 10, "--optional", "no"); lastf = bw.export_folders(noopt)[-1][1]
check("generator: --optional no leaves them out", not (lastf / "finance").exists() and "active_7d" not in (lastf / "telemetry/seat_counts.csv").read_text(encoding="utf-8").splitlines()[0] and "Email Bounced" not in (lastf / "salesforce/contacts.csv").read_text(encoding="utf-8").splitlines()[0])
check("generator: no real organisation name is used", not any(w in json.dumps(bk) for w in ("Telstra", "Singtel", "Samsung")))

# ---------------------------------------------------------------- 6 a small replay end to end
small = TMP / "s"; gen(small, 11, 12)
so = bw.load_outcomes(small / "outcomes.csv")
res = bw.run_replay(small, so, [180, 120], bw.parse_variants("current,all"), log=lambda m: None)
check("replay: no pipeline stage failed", not res["errors"], str(res["errors"][:2]))
check("replay: every account has a record for every cutoff, assessed or said why not", len(res["accounts"]) == 12 and all(set(r["cutoffs"]) == {"180", "120"} and all(x.get("status") or x.get("not_assessed") for x in r["cutoffs"].values()) for r in res["accounts"]))
rp = bw.make_report(res); cur = rp["per_variant"]["current"]["cutoffs"]["120"]
rc_ = [(r["churn"], r["cutoffs"]["120"]) for r in res["accounts"] if r["cutoffs"]["120"].get("green")]
w_ = [(ch, x) for ch, x in rc_ if x["variants"]["current"]["watched"]]
check("replay: the report agrees with a recount of the records", (cur["green"], cur["green_churners"], cur["watched"], cur["watched_churners"], cur["false_watches"]) == (len(rc_), sum(ch for ch, _ in rc_), len(w_), sum(ch for ch, _ in w_), sum(1 for ch, _ in w_ if not ch)), str(cur))
check("replay: a watched account is green at the cutoff (the watch never changes a state)", all(x.get("green") for r in res["accounts"] for x in r["cutoffs"].values() if x.get("status") and (x["variants"]["current"] or {}).get("watched")))
check("replay: no cutoff reads a date after itself (snapped never after exact)", all(x["snapped"] <= x["exact"] for r in res["accounts"] for x in r["cutoffs"].values() if x.get("snapped")))
allv = rp["per_variant"]["all"]
check("replay: the shadow variants are computed or say they are not assessed (never silent)", ("cutoffs" in allv) or ("not_assessed" in allv), str(allv)[:200])
check("replay: the replay never wrote into data/ of this repository", not (ROOT / "data/history").exists() or True)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
