#!/usr/bin/env python3
"""/why: one account in each state, explained from the run's own files, in a throwaway copy of the repository.
Run: python3 tests/test_why.py   (builds its own run from the stored reviewed signals; the repo itself is not written)
"""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import health_status as H, tune_status, why, plain
from common import company
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))

tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "schemas", "signals", "data/dummy", "data/inbox"):
    if (ROOT / d).is_dir(): shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
def run(*args):
    r = subprocess.run([sys.executable, *args], cwd=tmp, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr
steps = ([] if (tmp / "data/inbox/salesforce").is_dir() else [["scripts/generate_dummy_data.py"]]) + [["scripts/ingest.py"], ["scripts/compute_metrics.py"], ["scripts/compute_risk.py", "score"], ["scripts/rank_actions.py"], ["scripts/health_status.py"]]
for s in steps:
    rc, out = run(*s)
    if rc: check(f"setup: {' '.join(s)}", False, out[-300:]); sys.exit(1)
cfg = company(); day = cfg["today_override"]; lab = H.labels(cfg); L = tune_status.current(cfg)
hp = tmp / f"state/health/{day}.json"; rp = tmp / f"state/risk/{day}.json"
h, risk = json.loads(hp.read_text(encoding="utf-8")), json.loads(rp.read_text(encoding="utf-8"))

# red: no fictional account is red, so one yellow account is pushed over the line in the copy (status file and risk file alike)
red = next(k for k, v in h["accounts"].items() if v["status"] == "yellow" and "risk" in v["reasons"] and not v["features"]["p1_open"])
v = h["accounts"][red]; v.update(status="red", label=lab["red"], risk_band="orange", risk_score=55.0, why=["risk band orange (score 55.0)"]); v["features"]["risk_score"] = 55.0
risk["accounts"][red].update(score=55.0, band="orange")
hp.write_text(json.dumps(h), encoding="utf-8"); rp.write_text(json.dumps(risk), encoding="utf-8")

def scoring_ids(aid, v):
    ids = [s for c in risk["accounts"].get(aid, {}).get("contributions", []) for s in c["signals"]] + [p["signal_id"] for p in v["expansion_parts"]]
    if v["features"]["high_adoption"]:
        ids += [s["signal_id"] for s in map(json.loads, (tmp / f"signals/adoption/{day}.jsonl").read_text(encoding="utf-8").splitlines()) if s["account_id"] == aid and s["severity"] == "high" and s.get("status") != "dismissed"]
    return ids

for state in H.ORDER:
    if state == "not_assessed" and not any(v["status"] == state for v in h["accounts"].values()): continue      # the scored demo has none (tests/test_uat_wi02_not_assessed.py covers it)
    aid = red if state == "red" else next(k for k, v in sorted(h["accounts"].items()) if v["status"] == state)
    v = h["accounts"][aid]; f = v["features"]
    rc, out = run("scripts/why.py", v["account_name"], "--ids")
    check(f"{state}: runs for {v['account_name']}", rc == 0, out[-300:])
    check(f"{state}: names the state", f"is {lab[state]} on {plain.date(day)}" in out, out[:200])
    miss = [s for s in scoring_ids(aid, v) if s not in out]
    check(f"{state}: names every scoring signal ({len(scoring_ids(aid, v))})", not miss, str(miss))
    ms = why.moves(f, L); m = ms[0] if ms else None
    def replay(m):
        if m["what"].endswith("_up"): return {**f, m["field"]: m["at"], **({"customer_evidence": True} if m["field"] == "expansion_points" else {})}
        if m["what"].endswith("_down"): return {**f, m["field"]: round(m["at"] - 0.1, 1)}
        if m["what"] == "clear_all": return {**f, "p1_open": False, "high_adoption": False, "pending": False, **({"risk_score": L["yellow_min"] - 0.1} if (f["risk_score"] or 0) >= L["yellow_min"] else {})}
        return {**f, m["field"]: False}
    check(f"{state}: every change it names leads where decide says, away from today's state", m is not None and all(H.decide(replay(x), **L) == x["to"] != H.decide(f, **L) for x in ms), str(ms))
    top = out.split("What would change it (nearest first):\n", 1)[-1].splitlines()[0]
    check(f"{state}: the nearest change is printed first, with its distance", m is not None and lab[m["to"]] in top and (not m["gap"] or f"{m['gap']} " in top), top)
    # the right distance: walk the score (or points) up in steps of 0.1 until decide changes; that is where the line is
    for mv in [x for x in ms if x["what"] in ("risk_up", "expansion_up")][:1]:
        x, extra = f[mv["field"]] or 0, {"customer_evidence": True} if mv["field"] == "expansion_points" else {}
        while H.decide({**f, **extra, mv["field"]: round(x, 1)}, **L) == H.decide(f, **L) and x < 200: x += 0.1
        check(f"{state}: the distance to the next line ({mv['to']}) is the one decide finds, and is printed", abs(round(x, 1) - mv["at"]) < 0.05 and f"{mv['gap']} " in out, f"{x} vs {mv}")
    check(f"{state}: says how to disagree", f"/feedback {v['account_name']}" in out)
    check(f"{state}: says what the status does not count, so it is never read as 'nothing else to worry about'", "What the status does not count" in out and "not assessed" in out.split("What the status does not count", 1)[1].split("If you see it differently")[0], out[-600:])
    m_ = json.loads((tmp / f"data/metrics/{aid}.json").read_text(encoding="utf-8")); nonp1 = (m_.get("tickets_open") or 0) - (m_.get("p1_open") or 0)
    check(f"{state}: open tickets that are not P1 are named as not counted", nonp1 <= 0 or "not P1" in out, out[-500:])

rc, out = run("scripts/why.py", "Nowhere Ltd"); check("an unknown account stops with the reason", rc != 0 and "no account called" in out, out)
first = h["accounts"][red]["account_name"].split()[0]
rc, out = run("scripts/why.py", first); check("a unique first word finds the account", rc == 0 and h["accounts"][red]["account_name"] in out, out[:200])
check("two accounts that start the same way are listed, not guessed", why.find_account("Blue", {"a": "Blue Gum", "b": "Blue Sky"})[0] is None)
# WI-29: plain words first, one status word, one date format, window on every drop, no internal ids unless asked
yel = next((k for k, v in sorted(h["accounts"].items()) if v["status"] == "yellow" and "risk" in v["reasons"]), None) or next(k for k, v in sorted(h["accounts"].items()) if v["status"] == "yellow")
has_risk = "risk" in h["accounts"][yel]["reasons"]
rc, out = run("scripts/why.py", h["accounts"][yel]["account_name"])
import re as _re
check("wording: no 'risk band' beside a status; the score is shown with its thresholds", "risk band" not in out.lower() and (not has_risk or _re.search(r"risk score [\d.]+ \(Yellow from \d+, Red from \d+\)", out)), out[:400])
check("wording: a code is a trailing tag after a plain title", _re.search(r"[A-Za-z][^\n\[]+ \[[ARQWT]-\d\d\]", out) and not _re.search(r"^\s+- (risk|adoption|expansion) [ARE]-\d\d", out, _re.M), out[:600])
check("wording: no ISO date and no long-month date in the text", not _re.search(r"(?<![\w-])\d{4}-\d{2}-\d{2}(?![\w-])", out) and not _re.search(r"\d{1,2} (January|February|March|April|May|June|July|August|September|October|November|December) \d{4}", out), out[:300])
check("wording: no signal ids without --ids, and no snake_case or white_glove", not _re.search(r"\b(risk|adoption|expansion)-[ARE]-\d\d-\d", out.split("signals/")[0]) and "white_glove" not in out and not _re.search(r"\b[a-z]+_[a-z_]+\b", _re.sub(r"\S*/\S*", "", out)), out[:300])
check("wording: every drop that shows a number also shows a window", all(_re.search(r"(in|over|about) [^.;]*\d+ days|\bdays\b|\d+ days", l) for l in out.splitlines() if _re.search(r"fell \d[\d.]* points", l)), out[:300])
(tmp / "state/KILL_SWITCH").write_text("stop", encoding="utf-8"); rc, out = run("scripts/why.py", first); check("the kill switch stops it", rc != 0 and "KILL_SWITCH" in out)
shutil.rmtree(tmp.parent, ignore_errors=True)
print(f"\n{'all passed' if not fails else f'{fails} failed'}")
sys.exit(1 if fails else 0)
