#!/usr/bin/env python3
"""Direction beside the status, the /why trajectory, the board sparkline and the watcher's seventh reason (docs/HISTORY.md H6),
over synthetic trend files in throwaway copies of the repository.
Run: python3 tests/test_direction.py   (the repository itself is not written)

The trend files are written by this test in the format of docs/HISTORY.md section 5; compute_trends.py is not needed.
A trend only adds information beside the state: the state of every account must equal what it is without trend files.
"""
import json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)
def run(repo, *args):
    r = subprocess.run([sys.executable, *map(str, args)], cwd=repo, capture_output=True, text=True, env={**os.environ, "CSM_KEEP_FINAL": "1"})   # change_watch plan rebuilds candidates, which now moves the day's reviewed file aside; the stored sample is this test's starting decisions (as in test_watch.py)
    return r.returncode, r.stdout + r.stderr
TMP = Path(tempfile.mkdtemp())
DAY1, DAY2 = "2026-11-14", "2026-11-15"

def copy(src, name):
    dst = TMP / name
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns(".git", "__pycache__", "evals", "outbox", "drafts", "decks", "actions"))
    for d in ("state/watch", "state/review_plan", "state/health", "state/risk", "data/trends", "signals/trend"):
        if src == ROOT and (dst / d).exists(): shutil.rmtree(dst / d)
    return dst
def set_text(p, old, new):
    t = p.read_text(encoding="utf-8"); assert old in t, (p, old); p.write_text(t.replace(old, new, 1), encoding="utf-8")
def set_day(repo, day): set_text(repo / "config/company.json", f'"today_override": "{json.loads((repo / "config/company.json").read_text(encoding="utf-8"))["today_override"]}"', f'"today_override": "{day}"')
def js(repo, rel): return json.loads((repo / rel).read_text(encoding="utf-8"))
def steps(repo, *cmds):
    for c in cmds:
        rc, out = run(repo, *c); assert rc == 0, (c, out[-800:])

def trend(repo, aid, direction, why, first=90.1, last=78.0):
    """A trend file in the section 5 format: activation_pct assessed, health_score not assessed."""
    (repo / "data/trends").mkdir(exist_ok=True)
    s = {"status": "assessed", "label": "derived", "unit": "points", "points": 5, "span_days": 84, "first": {"date": "2026-08-21", "value": first}, "last": {"date": "2026-11-13", "value": last},
         "change": round(last - first, 1), "direction": "falling", "gaps": [{"from": "2026-09-04", "to": "2026-10-09", "days": 35}], "origin": {"source": 5, "snapshot": 0},
         "spark": [first, 88.0, 85.5, 82.0, last], "evidence": []}
    (repo / f"data/trends/{aid}.json").write_text(json.dumps({"account_id": aid, "as_of": "2026-11-13", "history": "on", "series": {"activation_pct": s, "health_score": {"status": "not assessed: 2 points over 3 days (needs 4 over 28)"}},
                                                               "direction": direction, "direction_why": why}), encoding="utf-8")
def cand(repo, day, rows):
    d = repo / "signals/trend"; d.mkdir(parents=True, exist_ok=True)
    (d / f"{day}.candidates.jsonl").write_text("".join(json.dumps({"signal_id": f"trend-{a}-{t}-{day}", "account_id": a, "trigger_id": t, "severity": sev, "status": "candidate", "agent": "trend-script",
                                                                     "for": "adoption", "shadow": True, "summary": f"{t} test summary for {a}"}) + "\n" for a, t, sev in rows), encoding="utf-8")

ids = sorted(p.stem for p in (ROOT / "data/accounts").glob("*.json"))
A, B, C = ids[0], ids[1], ids[2]            # A and B get trend files; C has none

# ---- the state never changes
base = copy(ROOT, "base")
steps(base, ["scripts/ingest.py"], ["scripts/compute_metrics.py"], ["scripts/change_watch.py", "plan"], ["scripts/compute_risk.py", "score"])
rc, out0 = run(base, "scripts/health_status.py"); assert rc == 0, out0
h0 = js(base, f"state/health/{DAY1}.json")
check("no trend files: every account says not assessed, no trend file", all(v["direction"] == "not assessed" and v["direction_why"] == "no trend file" for v in h0["accounts"].values()))
check("no trend files: the stored file still has its top-level keys", set(h0) == {"date", "counts", "notes", "accounts"})
check("no trend files: the printed output says not assessed and keeps the counts line last", "not assessed" in out0 and "status counts:" in out0.splitlines()[-1 if "note:" not in out0 else -2])
trend(base, A, "worsening", "activation fell 12.1 points over 84 days (5 snapshots)")
trend(base, B, "improving", "activation rose 4.0 points over 60 days (5 snapshots)", first=70.0, last=74.0)
cand(base, DAY1, [(A, "T-01", "medium")])
rc, out1 = run(base, "scripts/health_status.py", "--md"); assert rc == 0, out1
h1 = js(base, f"state/health/{DAY1}.json")
same = lambda k: {a: v[k] for a, v in h0["accounts"].items()} == {a: v[k] for a, v in h1["accounts"].items()}
check("with trend files: the state of every account is exactly what it was", same("status") and same("label") and same("reasons") and same("why") and same("features") and same("risk_band"))
check("with trend files: the counts and notes are unchanged", h0["counts"] == h1["counts"] and h0["notes"] == h1["notes"])
check("direction and direction_why are stored per account, copied from the trend file",
      h1["accounts"][A]["direction"] == "worsening" and h1["accounts"][A]["direction_why"] == "activation fell 12.1 points over 84 days (5 snapshots)" and h1["accounts"][B]["direction"] == "improving")
check("an account with no trend file stays not assessed", h1["accounts"][C]["direction"] == "not assessed" and h1["accounts"][C]["direction_why"] == "no trend file")
check("--md has a Direction column and the account's direction", "| Direction |" in out1 and re.search(rf"\| {re.escape(h1['accounts'][A]['account_name'])} \| \w+ \| worsening \|", out1) is not None, out1[:300])
hist = js(base, "state/health/history.json")
check("the status history is untouched (same keys per entry; `watch` only where the quiet-risk watch has an entry)", all(set(r) - {"watch", "stale_hold"} == {"date", "status", "reasons", "score", "points", "sources"} for v in hist.values() for r in v["runs"]), str({tuple(sorted(r)) for v in hist.values() for r in v["runs"]}))
trend(base, A, "sideways", "x")
steps(base, ["scripts/health_status.py"]); check("an unknown direction word is shown as not assessed", js(base, f"state/health/{DAY1}.json")["accounts"][A]["direction"] == "not assessed")
trend(base, A, "worsening", "activation fell 12.1 points over 84 days (5 snapshots)")
steps(base, ["scripts/health_status.py"])

# ---- /why
name = lambda a: h1["accounts"][a]["account_name"]
rc, out = run(base, "scripts/why.py", name(A))
check("why: runs and still names the state", rc == 0 and "on 14 Nov 2026." in out, out[-300:])
check("why: Trajectory section with the direction sentence", "Longer trend" in out and "direction: worsening: activation fell 12.1 points over 84 days (5 snapshots)" in out, out[-900:])
check("why: one line per assessed series with first and last value and date, points and gaps",
      "activation: 90.1 on 21 Aug 2026 to 78.0 on 13 Nov 2026, 5 readings, gaps: 4 Sep 2026 to 9 Oct 2026 (35 days)" in " ".join(out.split()), out[-900:])      # long lines are wrapped at about 100 characters (WI-25)
check("why: the candidates line and the candidate", "Trend candidates are context for the analysts; they do not change the status." in out and "test summary for" in out and "[T-01] (medium)" in out)
check("why: the series that are not assessed carry their reason", "health score: not assessed: 2 points over 3 days" in out)
check("why: the existing sections come before the trajectory", out.index("What would change it") < out.index("Longer trend"))
rc, out = run(base, "scripts/why.py", name(B))
check("why: an account with no candidates today says so, without the candidates line", "Trend candidates today: none." in out and "Trend candidates are context" not in out)
rc, out = run(base, "scripts/why.py", name(C))
check("why: no trend file gives the not-assessed line", "Longer trend: not assessed (no trend file; say /scan in this chat)" in out, out[-300:])

# ---- the board
rc, out = run(base, "scripts/build_board.py"); page = (base / "site/board.html").read_text(encoding="utf-8")
check("board: builds with trend files", rc == 0, out[-300:])
item = lambda a: re.search(rf'<tr class="item"[^>]*data-account="{re.escape(a)}".*?</tr>', page, re.S).group(0)
check("board: an assessed account has an SVG polyline with a title giving first and last value and dates",
      "<polyline" in item(A) and "<title>Activation 90.1% on 2026-08-21 to 78.0% on 2026-11-13 (line scaled to its own range, not 0 to 100)</title>" in item(A) and "Trend (context only): worsening" in item(A))
check("board: an unassessed account shows no trend yet and no polyline", "no trend yet" in item(C) and "<polyline" not in item(C) and "Trend (context only): not assessed" in item(C))
dc = {k: sum(1 for v in js(base, f"state/health/{DAY1}.json")["accounts"].values() if v["direction"] == k) for k in ("worsening", "improving", "steady", "mixed", "not assessed")}
check("board: the direction counts are shown", all(re.search(rf"{k} <b>{n}</b>", page) for k, n in dc.items()) and dc["worsening"] == 1 and dc["improving"] == 1, str(dc))
check("board: the agree and disagree controls and the data block are still there", 'id="agree"' in page and 'id="dis"' in page and page.count("</script>") == 2)
shutil.rmtree(base / "data/trends"); shutil.rmtree(base / "signals/trend")
steps(base, ["scripts/health_status.py"]); rc, out = run(base, "scripts/build_board.py"); page = (base / "site/board.html").read_text(encoding="utf-8")
check("board: still builds with no data/trends at all, every account no trend yet", rc == 0 and "<polyline" not in page and page.count("no trend yet") >= len(ids) and "not assessed <b>" in page, out[-300:])

# ---- the watcher's seventh reason
def d2(repo0, mod=None, day=DAY2):
    repo = copy(repo0, f"d2_{len(list(TMP.iterdir()))}"); set_day(repo, day)
    if mod: mod(repo)
    steps(repo, ["scripts/ingest.py"], ["scripts/compute_metrics.py"])
    rc, out = run(repo, "scripts/change_watch.py", "plan"); check(f"plan runs on {day}", rc == 0, out[-500:])
    return js(repo, f"state/review_plan/{day}.json"), out, repo
rs = lambda p, r: {a for a, e in p["accounts"].items() if r in e["reasons"]}
def day1(mod=None):
    repo = copy(ROOT, f"t{len(list(TMP.iterdir()))}")
    if mod: mod(repo)
    steps(repo, ["scripts/ingest.py"], ["scripts/compute_metrics.py"], ["scripts/change_watch.py", "plan"], ["scripts/compute_risk.py", "score"], ["scripts/health_status.py"])
    return repo

# first run with trend candidates: the previous snapshot has no trend entry
p, out, rp = d2(base, lambda r: cand(r, DAY2, [(A, "T-01", "medium"), (B, "T-02", "low")]))
check("first run with trend candidates: no account is reviewed for trend", rs(p, "trend") == set())
check("first run with trend candidates: the summary says there is nothing to compare, once", out.count("nothing to compare") == 1 and "nothing to compare" in " ".join(p["notes"]), out[-500:])
check("first run with trend candidates: not everything is reviewed", p["counts"]["carried"] > 0, p["summary"])
check("first run with trend candidates: today's set is stored for the next run", js(rp, f"state/watch/{DAY2}.json")["trend"] == {A: {"T-01": "medium"}, B: {"T-02": "low"}})
p, out, rp = d2(base)
check("no trend file for today: no trend reason, no trend note, and no trend entry stored", rs(p, "trend") == set() and "nothing to compare" not in out and "trend" not in js(rp, f"state/watch/{DAY2}.json"))

t1 = day1(lambda r: cand(r, DAY1, [(A, "T-01", "medium")]))
check("day 1 stores the trend candidates in the watch snapshot", js(t1, f"state/watch/{DAY1}.json").get("trend") == {A: {"T-01": "medium"}})
p, out, rp = d2(t1, lambda r: cand(r, DAY2, [(A, "T-01", "medium")]))
check("unchanged set: no account is reviewed for trend", rs(p, "trend") == set() and "nothing to compare" not in out)
p, out, rp = d2(t1, lambda r: cand(r, DAY2, [(A, "T-01", "medium"), (B, "T-01", "high")]))
check("a new candidate on day 2: exactly that account is reviewed for trend", rs(p, "trend") == {B}, str(rs(p, "trend")))
check("the reason text names what changed", "trend: T-01 new" in p["accounts"][B]["why"] and p["accounts"][B]["changes"]["trend"] == ["T-01 new"], json.dumps(p["accounts"][B])[:300])
check("an account whose set did not change is not flagged", "trend" not in p["accounts"][A]["reasons"])
p, out, rp = d2(t1, lambda r: cand(r, DAY2, [(A, "T-01", "high")]))
check("a severity change is a change", rs(p, "trend") == {A} and p["accounts"][A]["changes"]["trend"] == ["T-01 medium to high"])
p, out, rp = d2(t1, lambda r: cand(r, DAY2, []))
check("a candidate that is gone is a change", rs(p, "trend") == {A} and p["accounts"][A]["changes"]["trend"] == ["T-01 gone"])
check("an empty file for today still stores an empty set", js(rp, f"state/watch/{DAY2}.json").get("trend") == {})
check("the docstring counts the reasons", "eleven reasons" in (ROOT / "scripts/change_watch.py").read_text(encoding="utf-8"))

shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
