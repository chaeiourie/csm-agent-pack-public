#!/usr/bin/env python3
"""Win candidates (docs/WINS.md section 2), on synthetic store files in a throwaway copy.
Run: python3 tests/test_wins.py   (the repository itself is not written)

Same set-up as tests/test_trends.py: scripts/ and config/ are copied, the store sits in its own temp directory (CSM_HISTORY_DIR)
and the run date is pinned to 2026-11-14. Trend files come from the real compute_trends.py; metrics, memory and risk files are
written directly.
"""
import re, json, os, shutil, subprocess, sys, tempfile
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:300]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

TMP = Path(tempfile.mkdtemp())
REPO, HIST = TMP / "repo", TMP / "hist"
for d in ("scripts", "config"): shutil.copytree(ROOT / d, REPO / d, ignore=shutil.ignore_patterns("__pycache__"))
for d in ("data/accounts", "data/metrics", "data/memory", "signals/risk", "signals/wins"): (REPO / d).mkdir(parents=True)
(HIST / "accounts").mkdir(parents=True)
ENV = {**os.environ, "CSM_TODAY": "2026-11-14", "CSM_HISTORY": "1", "CSM_HISTORY_DIR": str(HIST)}
def run(script, *args):
    r = subprocess.run([sys.executable, f"scripts/{script}", *args], cwd=REPO, capture_output=True, text=True, env=ENV)
    return r.returncode, r.stdout + r.stderr

END = date(2026, 11, 13)
WEEKS = [END - timedelta(days=7 * (12 - i)) for i in range(13)]
DAYS30 = [END - timedelta(days=29 - i) for i in range(30)]
iso = lambda d: d.isoformat()
def steps(a, b, n=13): return [round(a + (b - a) * i / (n - 1), 1) for i in range(n)]

def tel_rows(pcts, licensed=1300, dates=None, lic=None):
    out = []
    for i, (p, d) in enumerate(zip(pcts, dates or WEEKS)):
        L = lic[i] if lic else licensed
        e = round(p * L / 100)
        out.append({"date": iso(d), "licensed": L, "activated": e, "active_30d": round(e * 0.8), "origin": "source", "date_source": "export"})
    return out

def counts(enr, lic): return tel_rows([100 * e / L for e, L in zip(enr, lic)], lic=lic)

def make(aid, tel, scores=None, tickets=None, nps=None, risk=None, memory=None, stale=False):
    rec = {"account_id": aid, "name": f"Fictional {aid}", "segment": "scale", "segment_source": "export", "contract_start": "2025-01-01",
           "telemetry": {"history": []}, "tickets": [], "timeline": [], "gainsight": None, "features": None, "opportunities": None}
    (REPO / "data/accounts" / f"{aid}.json").write_text(json.dumps(rec), encoding="utf-8")
    sf = {"account_id": aid, "series": {"telemetry": tel, "scores": scores or [], "features": [], "commercial": []},
          "events": {"tickets": tickets or [], "tasks": [], "notes": []}, "excluded": {"ai_tagged": 0}}
    (HIST / "accounts" / f"{aid}.json").write_text(json.dumps(sf), encoding="utf-8")
    m = {"account_id": aid, "as_of": "2026-11-14", "telemetry_stale": stale}
    if nps is not None: m["nps"] = nps
    (REPO / "data/metrics" / f"{aid}.json").write_text(json.dumps(m), encoding="utf-8")
    if memory is not None: (REPO / "data/memory" / f"{aid}.json").write_text(json.dumps({"account_id": aid, "tasks_done": memory}), encoding="utf-8")
    if risk: RISK.append({"signal_id": f"risk-{aid}", "account_id": aid, "severity": risk[0], "status": risk[1], "trigger_id": "R-07"})

RISK = []
tk = lambda i, d: {"id": f"T{i}", "created": d, "status": "Closed", "closed": d, "first_seen": "2026-11-14"}
nps_scores = lambda vals: [{"date": iso(d), "health_score": 70, "nps": v, "origin": "snapshot"} for d, v in zip(WEEKS, vals)]
task = lambda tid, b, a, name="Roll out SCIM", closed="2026-08-20": {"id": tid, "name": name, "closed": closed, "label": "derived",
                          "at_close": {"activation_pct": b, "snapshot_date": "2026-08-21"}, "after": {"target_date": "2026-10-15", "activation_pct": a, "snapshot_date": "2026-10-16"}}

# W-01: climbs from a low first reading, count rises (licensed constant)
make("CLIMB", tel_rows(steps(64, 80, 30), dates=DAYS30))
# percentage rises only because licences fell: activated stays at 800
lics = [round(1250 + (1000 - 1250) * i / 29) for i in range(30)]
make("LICCUT", tel_rows([100 * 800 / L for L in lics], dates=DAYS30, lic=lics))
# W-02 (and W-06): crosses full inside the window
make("FULL", tel_rows(steps(90, 97)))
make("ALREADY_FULL", tel_rows(steps(96, 98)))
# W-06 alone: within 5 points of full, not across it
make("HEADROOM", tel_rows(steps(90, 93.6)))
# W-03: buckets 6, 4, 2 (oldest to newest)
make("QUIET", tel_rows([85, 85.5, 85, 84.8, 85.2, 85, 85.4, 85, 84.9, 85.3, 85, 85.2, 85]),
     tickets=[tk(i, d) for i, d in enumerate(["2026-08-17", "2026-08-20", "2026-08-25", "2026-09-01", "2026-09-05", "2026-09-10",
                                              "2026-09-20", "2026-09-25", "2026-10-01", "2026-10-10", "2026-10-20", "2026-11-01"])])
STEADY = [85, 85.5, 85, 84.8, 85.2, 85, 85.4, 85, 84.9, 85.3, 85, 85.2, 85]
# W-03 noise: buckets 3, 2, 1 fall to half or less but the first bucket is under wins.support_min_first_bucket (4): the trend series calls it flat
make("NOISE", tel_rows(STEADY), tickets=[tk(i, d) for i, d in enumerate(["2026-08-17", "2026-08-25", "2026-09-01", "2026-09-20", "2026-10-01", "2026-11-01"])])
# W-04
make("PROMO", tel_rows(STEADY), nps=10)
make("PROMO_SERIES", tel_rows(STEADY), nps=10, scores=nps_scores([9, 9, 10, 10, 9, 10, 10, 9, 10, 10, 9, 10, 10]))
make("PROMO_RISKY", tel_rows(STEADY), nps=10, risk=("medium", "candidate"))
make("PROMO_LOWRISK", tel_rows(STEADY), nps=10, risk=("low", "candidate"))
make("PROMO_DISMISSED", tel_rows(STEADY), nps=10, risk=("high", "dismissed"))
make("NPS8", tel_rows(STEADY), nps=8)
make("PROMO_DETRACTOR_BEFORE", tel_rows(STEADY), nps=10, scores=nps_scores([5, 7, 8, 9, 9, 10, 10, 9, 10, 10, 9, 10, 10]))
# W-05: activated and licensed both rise a little with the percentage level, so the counts at the task readings (2026-08-21, 2026-10-16) show a rising activated count
GROW = lambda: counts([round(p * (1300 + 10 * i) / 100) for i, p in enumerate(STEADY)], [1300 + 10 * i for i in range(13)])
make("PAID", GROW(), memory=[task("TSK-1", 60.0, 70.5), task("TSK-2", 60.0, 62.0)])
make("PAID_MISSING", tel_rows(STEADY), memory=[{**task("TSK-3", 60.0, 70.0), "after": {"target_date": "2026-10-15", "activation_pct": "not available: no snapshot within 10 days of 2026-10-15", "snapshot_date": None}}])
make("PAID_NOT_ASSESSED", tel_rows(STEADY), memory="not assessed: history is off or no store file for this account")
make("CONTROL", tel_rows(STEADY))
# finding 1: a licence cut. Licensed 1300 -> 975 (a quarter), activated up a little: 86.2% -> over 100%. Not "fully deployed", not headroom.
make("LICCUT_OVER", counts(steps(1120, 1130), steps(1300, 975)))
make("LICCUT_NEAR", counts(steps(1170, 1180), steps(1300, 1256)))          # 90.0% -> 93.9%, activated up, licensed down: no W-06
make("OVER100", counts(steps(1170, 1326), [1300] * 13))                    # licensed flat, activated passes 100%: over-licence (E-01), not W-02
make("LICFLAT_FULL", counts(steps(1170, 1260), [1300] * 13))               # licensed flat, activated rising to 96.9%: W-02 still fires
# finding 2: advocacy flood
make("PROMO_WORSENING", tel_rows(steps(90, 82)), nps=10)                    # activation falling: direction worsening
make("PROMO_LOW_ENR", tel_rows([70.0] * 13), nps=10)                       # below adoption.day90_min_pct (80)
make("PROMO_IMPROVING", tel_rows(steps(82, 88)), nps=10)                   # one promoter, improving account: still fires
make("STALE_FULL", tel_rows(steps(90, 97)), stale=True)                    # would be W-02 and W-06, but telemetry_stale is true
make("PROMO_NINE", tel_rows(STEADY), nps=9)                                # weakest promoter (NPS 9): first to be left out by a cap
make("PROMO_ONE_EIGHT", tel_rows(STEADY), nps=10, scores=nps_scores([8, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10]))   # one 8 in the window: not sustained
make("PROMO_COOL100", tel_rows(STEADY), nps=10)                            # W-04 confirmed 100 days ago: inside the 180-day cooldown
make("PROMO_COOL200", tel_rows(STEADY), nps=10)                            # W-04 confirmed 200 days ago: outside it
# finding 4: W-05 task filter
make("PAID_UNRELATED", tel_rows(STEADY), memory=[task("TSK-4", 60.0, 70.5, name="Schedule executive sponsor call")])
make("PAID_OLD", tel_rows(STEADY), memory=[task("TSK-5", 60.0, 70.5, closed="2026-02-10")])
make("PAID_RECENT", GROW(), memory=[task("TSK-6", 60.0, 70.5, name="Onboarding wave 2", closed="2026-09-15")])
make("PAID_TWO", GROW(), memory=[task("TSK-7", 60.0, 70.5, name="Activate seats", closed="2026-08-10"), task("TSK-8", 61.0, 71.5, name="Activate seats", closed="2026-08-20")])
# finding 1: licensed down a quarter, activated unchanged: the percentage after the task rose by 8 points but no seat was activated
make("PAID_LICCUT", counts([1100] * 13, steps(1300, 975)), memory=[task("TSK-10", 84.6, 96.0, name="Activate seats", closed="2026-08-20")])
make("PAID_WORSENING", tel_rows(steps(90.7, 83.2)), memory=[task("TSK-9", 60.0, 70.5)])
(REPO / "signals/risk/2026-11-14.jsonl").write_text("".join(json.dumps(r) + "\n" for r in RISK), encoding="utf-8")
HC = REPO / "config/history.json"; hc = json.loads(HC.read_text(encoding="utf-8"))
hc["wins"]["advocacy_max_per_run"] = 50; HC.write_text(json.dumps(hc), encoding="utf-8")      # the cap has its own test below; the rest of this file runs uncapped

code, out = run("compute_trends.py")
check("compute_trends ran", code == 0, out)
OUTF = REPO / "signals/wins/2026-11-14.candidates.jsonl"
code, out = run("win_triggers.py"); out0 = out
check("win_triggers ran and printed a summary", code == 0 and "win candidates" in out and "W-01" in out, out)
rows = [json.loads(l) for l in OUTF.read_text(encoding="utf-8").splitlines() if l.strip()]
fired = {(r["account_id"], r["trigger_id"]) for r in rows}
has = lambda a, t: (a, t) in fired
by = lambda a: sorted(t for x, t in fired if x == a)

check("W-01 fires on a climb with a rising activated count", has("CLIMB", "W-01"), by("CLIMB"))
check("W-01 does not fire when the percentage rose only because licences fell", not has("LICCUT", "W-01"), by("LICCUT"))
check("W-02 fires when full is crossed inside the window", has("FULL", "W-02"), by("FULL"))
check("W-02 does not fire for an account already above full at the start", not has("ALREADY_FULL", "W-02"), by("ALREADY_FULL"))
check("W-06 fires on headroom closing with a rising count", has("HEADROOM", "W-06") and has("FULL", "W-06"), (by("HEADROOM"), by("FULL")))
check("W-06 does not fire for a steady account", not has("CONTROL", "W-06"), by("CONTROL"))
check("W-03 fires when tickets fell across three buckets to half or less", has("QUIET", "W-03"), by("QUIET"))
check("W-03 does not fire on 3, 2, 1 (first bucket under support_min_first_bucket)", not has("NOISE", "W-03"), by("NOISE"))
check("W-03 still fires on 6, 4, 2", has("QUIET", "W-03"), by("QUIET"))
check("W-04 fires for NPS 10 with no risk open", has("PROMO", "W-04") and has("PROMO_SERIES", "W-04") and has("PROMO_LOWRISK", "W-04"), (by("PROMO"), by("PROMO_SERIES"), by("PROMO_LOWRISK")))
check("W-04 does not fire with an open medium risk", not has("PROMO_RISKY", "W-04"), by("PROMO_RISKY"))
check("W-04 ignores a dismissed risk", has("PROMO_DISMISSED", "W-04"), by("PROMO_DISMISSED"))
check("W-04 does not fire for NPS 8", not has("NPS8", "W-04"), by("NPS8"))
check("W-04 does not fire with a detractor reading inside the window", not has("PROMO_DETRACTOR_BEFORE", "W-04"), by("PROMO_DETRACTOR_BEFORE"))
check("W-05 fires for the task whose readings rose by 5 points or more, and only that one",
      has("PAID", "W-05") and sum(1 for r in rows if r["account_id"] == "PAID" and r["trigger_id"] == "W-05") == 1, by("PAID"))
check("W-05 does not fire when a reading is missing or the memory is not assessed", not has("PAID_MISSING", "W-05") and not has("PAID_NOT_ASSESSED", "W-05"), (by("PAID_MISSING"), by("PAID_NOT_ASSESSED")))
check("finding 1: a licence cut that lifts activation over 100% is not W-02, and fires no W-06", not has("LICCUT_OVER", "W-02") and not has("LICCUT_OVER", "W-06"), by("LICCUT_OVER"))
check("finding 1: licensed down with activated up gives no W-06 (near-miss)", not has("LICCUT_NEAR", "W-06"), by("LICCUT_NEAR"))
check("finding 1: activation over 100% with licensed flat is not W-02", not has("OVER100", "W-02"), by("OVER100"))
check("finding 1 control: licensed flat and activated rising to under 100% still fires W-02", has("LICFLAT_FULL", "W-02"), by("LICFLAT_FULL"))
check("finding 2: a promoter on a worsening account gets no W-04", not has("PROMO_WORSENING", "W-04"), by("PROMO_WORSENING"))
check("finding 2: a promoter with activation under day90_min_pct gets no W-04", not has("PROMO_LOW_ENR", "W-04"), by("PROMO_LOW_ENR"))
check("finding 2 control: one promoter with an improving account still fires W-04", has("PROMO_IMPROVING", "W-04"), by("PROMO_IMPROVING"))
check("finding 4: an unrelated task (executive sponsor call) gives no W-05", not has("PAID_UNRELATED", "W-05"), by("PAID_UNRELATED"))
check("finding 4: an adoption task closed nine months ago gives no W-05", not has("PAID_OLD", "W-05"), by("PAID_OLD"))
check("finding 4 control: an onboarding task closed 60 days ago fires W-05", has("PAID_RECENT", "W-05"), by("PAID_RECENT"))
check("finding 4: two same-name tasks closed ten days apart give one W-05, for the most recent",
      [json.loads(l)["dedupe_key"] for l in OUTF.read_text(encoding="utf-8").splitlines() if '"PAID_TWO"' in l and '"W-05"' in l] == ["PAID_TWO:W-05:TSK-8"], by("PAID_TWO"))
check("a licence cut (licensed down a quarter, activated unchanged) lifts the percentage but gives no W-05", not has("PAID_LICCUT", "W-05"), by("PAID_LICCUT"))
check("W-05 does not fire on an account whose trend direction is worsening", not has("PAID_WORSENING", "W-05"), by("PAID_WORSENING"))
check("stale telemetry: no W-01, W-02 or W-06 for an account marked telemetry_stale (its twin FULL still fires)", not by("STALE_FULL") and has("FULL", "W-02"), by("STALE_FULL"))
check("stale telemetry: the summary counts the seat wins not assessed", "seat wins not assessed: telemetry stale" in out0, out0)
check("finding 2b: one reading below the promoter line in the window (an 8 after 10s) is not a sustained promoter; all 9 and 10 still is", not has("PROMO_ONE_EIGHT", "W-04") and has("PROMO_SERIES", "W-04"), by("PROMO_ONE_EIGHT"))
# the cap: 2 per run, strongest first
hc["wins"]["advocacy_max_per_run"] = 2; HC.write_text(json.dumps(hc), encoding="utf-8")
code, out = run("win_triggers.py")
capped = [json.loads(l)["account_id"] for l in OUTF.read_text(encoding="utf-8").splitlines() if '"W-04"' in l]
check("finding 2b: W-04 is capped at wins.advocacy_max_per_run, the summary says how many were left out, NPS 9 goes first",
      code == 0 and len(capped) == 2 and "PROMO_NINE" not in capped and "left out by the cap of 2" in out and f"{sum(1 for r in rows if r['trigger_id'] == 'W-04') - 2} promoter(s)" in out, (capped, out))
check("finding 2b: the cap leaves other triggers alone", sum(1 for l in OUTF.read_text(encoding="utf-8").splitlines() if '"W-04"' not in l) == sum(1 for r in rows if r["trigger_id"] != "W-04"))
check("finding 2b: the capped file carries no internal rank field", "_rank" not in OUTF.read_text(encoding="utf-8"))
hc["wins"]["advocacy_max_per_run"] = 50; HC.write_text(json.dumps(hc), encoding="utf-8"); run("win_triggers.py")
check("a steady account fires nothing", not by("CONTROL"), by("CONTROL"))

check("every candidate has the win shape", all(r["agent"] == "win-script" and r["kind"] == "win" and r["severity"] == "info" and r["confidence"] == 1.0 and r["status"] == "candidate"
                                                and r["recommended_play"] == {"W-01": "momentum-recognise", "W-02": "deployment-milestone", "W-03": "support-win", "W-04": "advocacy-ask",
                                                                              "W-05": "success-story", "W-06": "headroom-plan"}[r["trigger_id"]] for r in rows))
check("W-01 to W-03 and W-06 carry two dated evidence entries", all(sum(1 for e in r["evidence"] if e.get("date")) >= 2 for r in rows if r["trigger_id"] in ("W-01", "W-02", "W-03", "W-06")))
check("no summary claims a cause", not any(w in r["summary"].lower() for r in rows for w in ("because", "thanks to", "caused", "fixed", "due to")))
w1 = next(r for r in rows if r["account_id"] == "CLIMB" and r["trigger_id"] == "W-01")
check("W-04 says the response date is not in the export when the record has none", all("response date not in the export" in r["summary"] for r in rows if r["trigger_id"] == "W-04"), [r["summary"] for r in rows if r["trigger_id"] == "W-04"][:2])
check("W-04 keeps the export date only as the record date", all(e["date"] for r in rows if r["trigger_id"] == "W-04" for e in r["evidence"]))
check("W-01 summary states the dates and the activated counts", "2026-" not in w1["summary"] and "Activated seats went from" in w1["summary"] and "November 2026" in w1["summary"], w1["summary"])
#
check("every candidate carries a non-empty headline", all(r.get("headline") for r in rows), [r["signal_id"] for r in rows if not r.get("headline")][:3])
check("W-01 headline reads 'activation A% to B% (d Mon to d Mon yyyy)'", re.fullmatch(r"activation \d+(\.\d)?% to \d+(\.\d)?% \(\d{1,2} [A-Z][a-z]{2}( \d{4})? to \d{1,2} [A-Z][a-z]{2} \d{4}\)", w1["headline"]) is not None, w1["headline"])
w2 = next(r for r in rows if r["account_id"] == "FULL" and r["trigger_id"] == "W-02")
check("W-02 states the reading, never 'full threshold' or 'fully'", "full" not in w2["summary"].lower() and "crossing the" in w2["summary"] and "mark" in w2["summary"], w2["summary"])
w4s = [r for r in rows if r["trigger_id"] == "W-04"]
ser = next(r for r in w4s if r["account_id"] == "PROMO_SERIES")
check("W-04 with an NPS series names no series window from export dates; it counts the readings", "series from" not in ser["summary"] and re.search(r"The 13 NPS readings in the exports of the last 91 days were all at or above 9; response dates are not in the export\.", ser["summary"]), ser["summary"])
check("W-04 headline is 'NPS n (undated)' without a response date", ser["headline"] == "NPS 10 (undated)", ser["headline"])
# W-01 summary uses one start point. Recovery form: the counts are at the low and at the last reading (not at the window's first reading)
make("RECOVER", counts([1500, 1480, 1460, 1440, 1420, 1400, 1450, 1500, 1550, 1600, 1650, 1700, 1771], [2300] * 13))
code, out = run("compute_trends.py"); code, out = run("win_triggers.py")
rows = [json.loads(l) for l in OUTF.read_text(encoding="utf-8").splitlines() if l.strip()]
wr = next((r for r in rows if r["account_id"] == "RECOVER" and r["trigger_id"] == "W-01"), None)
low = [r for r in json.loads((REPO / "data/trends/RECOVER.json").read_text(encoding="utf-8"))["series"]["activation_pct"]["evidence"]]
trend = json.loads((REPO / "data/trends/RECOVER.json").read_text(encoding="utf-8"))["series"]["activation_pct"]
check("the recovery-form W-01 fires", wr is not None, [r["trigger_id"] for r in rows if r["account_id"] == "RECOVER"])
if wr:
    td, ld = trend["trough"]["date"], trend["last"]["date"]; fd = trend["first"]["date"]
    tq = trend["trough"]["quote"]
    import re as _re
    en, lc = _re.search(r"activated (\d+) of (\d+)", tq).groups()
    from datetime import date as _d
    ldt = lambda d: f"{_d.fromisoformat(d).day} {_d.fromisoformat(d).strftime('%B %Y')}"
    check("W-01 seat counts are at the low and the last reading, not the window's first", f"went from {en} to 1771 ({lc} licensed on {ldt(td)}, 2300 on {ldt(ld)})" in wr["summary"] and td != fd, wr["summary"])
    check("W-01 summary drops the readings count and span of the whole window", "readings over" not in wr["summary"], wr["summary"])
code, out = run("validate.py", "signals/wins/2026-11-14.candidates.jsonl")
check("every candidate validates with scripts/validate.py", code == 0 and out.strip().endswith("valid"), out)

# validate.py rejects a win with the wrong kind, and a W- signal without kind
bad = dict(rows[0], kind="risk"); bad2 = {k: v for k, v in rows[0].items() if k != "kind"}
(REPO / "signals/wins/bad.jsonl").write_text(json.dumps(bad) + "\n" + json.dumps(bad2) + "\n", encoding="utf-8")
code, out = run("validate.py", "signals/wins/bad.jsonl")
# Only W- signals are held to "kind": "win"; other signal kinds keep whatever extra fields they carry (coordinator).
check("validate rejects a W- signal whose kind is not win, and one without kind", code == 1 and out.count('needs "kind"') == 2, out)
(REPO / "signals/wins/bad.jsonl").unlink()

# a second run is stable; a confirmed win inside the cooldown is not raised again
code, out2 = run("win_triggers.py")
check("a second run gives the same file", code == 0 and [json.loads(l)["signal_id"] for l in OUTF.read_text(encoding="utf-8").splitlines()] == [r["signal_id"] for r in rows])
(REPO / "signals/wins/2026-11-01.jsonl").write_text(json.dumps({"account_id": "CLIMB", "trigger_id": "W-01", "status": "confirmed"}) + "\n", encoding="utf-8")
(REPO / "signals/wins/2026-07-07.jsonl").write_text(json.dumps({"account_id": "PROMO_COOL100", "trigger_id": "W-04", "status": "confirmed"}) + "\n", encoding="utf-8")
(REPO / "signals/wins/2026-04-28.jsonl").write_text(json.dumps({"account_id": "PROMO_COOL200", "trigger_id": "W-04", "status": "confirmed"}) + "\n", encoding="utf-8")
(REPO / "signals/wins/2026-09-01.jsonl").write_text(json.dumps({"account_id": "FULL", "trigger_id": "W-02", "status": "confirmed"}) + "\n", encoding="utf-8")
code, out = run("win_triggers.py")
now_fired = {(json.loads(l)["account_id"], json.loads(l)["trigger_id"]) for l in OUTF.read_text(encoding="utf-8").splitlines() if l.strip()}
check("finding 2: W-04 confirmed 100 days ago is held by the 180-day advocacy cooldown, one confirmed 200 days ago is not", ("PROMO_COOL100", "W-04") not in now_fired and ("PROMO_COOL200", "W-04") in now_fired, sorted(now_fired))
check("a win confirmed 13 days ago is held by the cooldown, one confirmed 74 days ago is not", ("CLIMB", "W-01") not in now_fired and ("FULL", "W-02") in now_fired and "cooldown" in out, out)

# contacts: with a contact source on record, W-04 needs an active contact; without a source it stays, with a note
def with_contacts(aid, cs):
    f = REPO / "data/accounts" / f"{aid}.json"; d = json.loads(f.read_text(encoding="utf-8")); d["contacts"] = cs; f.write_text(json.dumps(d), encoding="utf-8")
for aid in ("PROMO_HASC", "PROMO_NOC", "PROMO_LEFT"): make(aid, tel_rows(STEADY), nps=10)
with_contacts("PROMO_HASC", [{"email": "a@x.example", "status": "Active"}]); with_contacts("PROMO_NOC", []); with_contacts("PROMO_LEFT", [{"email": "b@x.example", "status": "Left"}])
code, out = run("compute_trends.py"); run("win_triggers.py")
nosrc = {json.loads(l)["account_id"]: json.loads(l) for l in OUTF.read_text(encoding="utf-8").splitlines() if '"W-04"' in l}
check("no contact source: W-04 stays and says so in uncertainty", "PROMO" in nosrc and "no contact source: confirm who would be asked" in nosrc["PROMO"]["uncertainty"], nosrc.get("PROMO"))
(REPO / "state").mkdir(exist_ok=True)
(REPO / "state/capabilities.json").write_text(json.dumps({"sources": {"contact": {"present": True, "rows": 3}}}), encoding="utf-8")
run("win_triggers.py")
withsrc = {json.loads(l)["account_id"]: json.loads(l) for l in OUTF.read_text(encoding="utf-8").splitlines() if '"W-04"' in l}
check("contact source present: W-04 fires with an active contact, and carries no contact note", "PROMO_HASC" in withsrc and "no contact" not in withsrc["PROMO_HASC"]["uncertainty"], withsrc.get("PROMO_HASC"))
check("contact source present: no contact on record, or only a contact who left, gives no W-04", "PROMO_NOC" not in withsrc and "PROMO_LEFT" not in withsrc, sorted(withsrc))
(REPO / "state/capabilities.json").unlink(); run("win_triggers.py")
# W-04 with a response date in the export: the summary has no "not in the export" wording and the evidence carries that date
make("PROMO_DATED", tel_rows(STEADY), nps=10)
fd = REPO / "data/accounts/PROMO_DATED.json"; dd = json.loads(fd.read_text(encoding="utf-8")); dd["gainsight"] = {"nps": 10, "nps_date": "2026-10-20"}; fd.write_text(json.dumps(dd), encoding="utf-8")
run("compute_trends.py"); run("win_triggers.py")
pd = next((json.loads(l) for l in OUTF.read_text(encoding="utf-8").splitlines() if '"PROMO_DATED"' in l and '"W-04"' in l), None)
check("W-04 with an NPS response date in the export uses it and omits the 'not in the export' wording", pd and "not in the export" not in pd["summary"] and pd["evidence"][-1]["date"] == "2026-10-20", pd)
# no risk file: W-04 is not assessed, the rest still runs
shutil.rmtree(REPO / "signals/wins"); (REPO / "signals/wins").mkdir()
(REPO / "signals/risk/2026-11-14.jsonl").unlink()
code, out = run("win_triggers.py")
no_risk = [json.loads(l) for l in OUTF.read_text(encoding="utf-8").splitlines() if l.strip()]
check("without a risk file W-04 does not fire and the summary says so", code == 0 and not any(r["trigger_id"] == "W-04" for r in no_risk) and "W-04 not assessed" in out and any(r["trigger_id"] == "W-01" for r in no_risk), out)

# an empty portfolio writes an empty file; a missing trends directory stops with the next step
shutil.rmtree(REPO / "data/trends")
code, out = run("win_triggers.py")
check("a missing trends directory stops with the next step", code != 0 and "compute_trends.py" in out and "STOP" in out, out)
(REPO / "data/trends").mkdir()
if OUTF.exists(): OUTF.unlink()
code, out = run("win_triggers.py")
check("an empty portfolio writes an empty file", code == 0 and OUTF.is_file() and OUTF.read_text(encoding="utf-8") == "" and "0 win candidates" in out, out)
for p in (REPO / "data/accounts").glob("*.json"): p.unlink()
code, out = run("compute_trends.py"); code, out = run("win_triggers.py")
check("a portfolio with no accounts writes an empty file", code == 0 and OUTF.read_text(encoding="utf-8") == "", out)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{'all passed' if not fails else str(len(fails)) + ' FAILED: ' + ', '.join(fails)}")
sys.exit(1 if fails else 0)
