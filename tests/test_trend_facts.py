#!/usr/bin/env python3
"""Trend facts on the fact sheet, the trend-claim check (D23) and the History sections of the agent briefs.
Run: python3 tests/test_trend_facts.py    (works in a throwaway copy of the repository; writes nothing in the repository)
"""
import json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

tmp = Path(tempfile.mkdtemp()); work = tmp / "repo"
shutil.copytree(ROOT, work, ignore=shutil.ignore_patterns(".git", "__pycache__", "worktrees", "dist", "site"))
os.environ["CSM_TODAY"] = "2026-11-14"
sys.path.insert(0, str(work / "scripts"))
import draft_lib
assert Path(draft_lib.__file__).resolve().is_relative_to(work), "must test the copy"
from common import accounts

aid = next(i for i, a in accounts().items() if a["segment"] == "scale" and any((c.get("status") or "Active") == "Active" for c in a.get("contacts") or []))
acct = accounts()[aid]; contact = next(c for c in acct["contacts"] if (c.get("status") or "Active") == "Active")
tfile = work / "data/trends" / f"{aid}.json"; tfile.parent.mkdir(parents=True, exist_ok=True)
def series(first, last, points=13, gaps=(), snap=0, label="derived"):
    return {"status": "assessed", "label": label, "points": points, "span_days": 84, "first": {"date": first[0], "value": first[1]}, "last": {"date": last[0], "value": last[1]},
            "gaps": list(gaps), "origin": {"source": points - snap, "snapshot": snap}, "evidence": []}
def write_trend(**over):
    s = {"activation_pct": series(("2026-08-21", 90.1), ("2026-11-13", 78.0)),
         "active_30d_pct": series(("2026-08-21", 80.0), ("2026-11-13", 70.5)),
         "licensed": series(("2026-08-21", 1300), ("2026-11-13", 1300)),
         "tickets_opened": series(("2026-08-15", 2), ("2026-11-13", 6), points=3),
         "health_score": series(("2026-08-21", 80), ("2026-11-13", 72)),
         "nps": {"status": "not assessed: 2 points"}}
    s.update(over)
    tfile.write_text(json.dumps({"account_id": aid, "as_of": "2026-11-14", "history": "on", "series": s, "direction": "worsening", "direction_why": "x"}), encoding="utf-8")

# ---- without a trend file
if tfile.exists(): tfile.unlink()
base = draft_lib.fact_sheet(aid)["facts"]
check("no trend file: no fact of kind trend", not any(f["kind"] == "trend" for f in base))
old = subprocess.run(["git", "show", "HEAD:scripts/draft_lib.py"], cwd=ROOT, capture_output=True, text=True)
if old.returncode == 0 and "TREND_WORDS" not in old.stdout:
    (work / "scripts/draft_lib_old.py").write_text(old.stdout, encoding="utf-8")
    import draft_lib_old
    check("no trend file: the sheet is identical to the one before this package", draft_lib_old.fact_sheet(aid)["facts"] == base)
else:
    check("no trend file: the sheet is identical to the one before this package (skipped: HEAD already has the change)", True)

# ---- with a trend file
write_trend()
facts = draft_lib.fact_sheet(aid)["facts"]; tr = [f for f in facts if f["kind"] == "trend"]
check("trend file: one trend fact per assessed series (five; nps not assessed gives none)", len(tr) == 5, str([f["text"] for f in tr]))
REVIEW = ("success_plan", "success_objective", "success_status", "success_owner", "monthly", "support_summary", "review_error", "deck_names") + __import__("decision_facts").KINDS      # review-deck facts come after everything (scripts/review_facts.py); the decision facts (scripts/decision_facts.py) follow them
nb = [f for f in base if f["kind"] != "ticket" and f["kind"] not in REVIEW]      # ticket facts come last, after trend and win facts
check("trend facts come after every existing fact and existing ids do not change", facts[:len(nb)] == nb and [f["id"] for f in tr] == [f"F{len(nb) + i + 1}" for i in range(5)])
enr = next(f for f in tr if f["series"] == "activation_pct")
check("activation trend fact is written in full with both dates as words",
      enr["text"] == "Activation was 90.1% on 21 August 2026 and 78.0% on 13 November 2026 (13 snapshots).", enr["text"])
safe = {f["series"]: f["customer_safe"] for f in tr}
check("activation, active share and licensed are customer-safe; health score and tickets are not",
      safe == {"activation_pct": True, "active_30d_pct": True, "licensed": True, "tickets_opened": False, "health_score": False}, str(safe))
check("not-safe trend facts say why", {f["series"]: f["not_safe_because"] for f in tr if not f["customer_safe"]} == {"tickets_opened": "internal support count", "health_score": "internal score"})
check("a clean series has neither the gap sentence nor the daily-uploads sentence", "gaps" not in enr["text"] and "daily uploads" not in enr["text"])
write_trend(activation_pct=series(("2026-08-21", 90.1), ("2026-11-13", 78.0), gaps=[{"from": "2026-09-01", "to": "2026-09-22", "days": 21}]))
check("a gap adds 'The record has gaps.'", next(f for f in draft_lib.fact_sheet(aid)["facts"] if f.get("series") == "activation_pct")["text"].endswith(" The record has gaps."))
write_trend(activation_pct=series(("2026-08-21", 90.1), ("2026-11-13", 78.0), snap=5))
check("snapshot-origin points add 'Built from daily uploads.'", next(f for f in draft_lib.fact_sheet(aid)["facts"] if f.get("series") == "activation_pct")["text"].endswith(" Built from daily uploads."))
write_trend(activation_pct={"status": "not assessed: 3 snapshots, span 2 days"})
check("a series that is not assessed gives no trend fact", not any(f.get("series") == "activation_pct" for f in draft_lib.fact_sheet(aid)["facts"]))

# ---- the trend-claim check
write_trend()
day = "2026-11-14"; ddir = work / "drafts" / day; ddir.mkdir(parents=True, exist_ok=True)
sheet = draft_lib.fact_sheet(aid, day); (ddir / f"{aid}.facts.json").write_text(json.dumps(sheet), encoding="utf-8")
fid = lambda kind, **k: next(f["id"] for f in sheet["facts"] if f["kind"] == kind and all(f.get(a) == b for a, b in k.items()))
trend_id = fid("trend", series="activation_pct")
def draft(body, used, slug):
    hdr = {"to": contact["email"], "cc": [], "subject": "A quick note", "account_id": aid, "action_ids": ["x"], "segment": "scale", "play": "none", "message_class": "none/v1/en",
           "deck": None, "facts_used": used, "web_facts": [], "assumptions": [], "csm_must_check": []}
    p = ddir / f"{aid}-{slug}.md"; p.write_text("```json\n" + json.dumps(hdr) + "\n```\n---\n" + body + "\n", encoding="utf-8"); return p
d23 = lambda p: next((c for c in draft_lib.check_draft(p)["checks"] if c["check"].startswith("D23")), None)
p = draft("Hello,\n\nEnrollment has been falling steadily. Would a short call help?\n\nRegards", [], "t1"); c = d23(p)
check("'has been falling steadily' without a trend fact fails D23", c and c["result"] == "fail" and "trend fact with two dated points" in c["detail"] and "steadily" in c["detail"], str(c))
p = draft("Hello,\n\nEnrollment has been falling steadily. Would a short call help?\n\nRegards", [trend_id], "t2"); c = d23(p)
check("the same draft passes D23 once a trend fact is listed in facts_used", c and c["result"] == "ok", str(c))
p = draft("Hello,\n\nWould a short call about activation help?\n\nRegards", [], "t3")
check("a draft with no trend word has no D23 line", d23(p) is None)
phrases = ["consistently", "trending", "month over month", "for the third month", "over the last 6 weeks", "keeps falling", "again this quarter", "week-over-week", "a trend"]
check("each listed phrase is found", all(draft_lib.trend_phrases(f"x {ph} y") for ph in phrases))
check("ordinary words are not trend phrases", not draft_lib.trend_phrases("Your token expires soon. Please renew it over the next few weeks; this is a consistent format."))

# ---- agent briefs
need_shadow = {"adoption-monitor", "risk-sentinel", "expansion-scout", "engagement-drafter", "evidence-verifier", "send-gatekeeper", "change-watcher"}
def front(text): return text.split("---")[1] if text.startswith("---") else None
for n in sorted(need_shadow):
    s = (ROOT / f".claude/agents/{n}.md").read_text(encoding="utf-8"); m = re.search(r"^# History\n(.*?)(?=^# )", s, re.S | re.M)
    check(f"{n}: has a History section naming scripts/history_pack.py and 'shadow'", bool(m) and "scripts/history_pack.py" in m.group(1) and "shadow" in m.group(1))
    # The History work must not change the front matter. Compared with HEAD; while a merge is in progress the other parent counts too
    # (the merge legitimately takes the other line's front matter, for example a changed model or description).
    refs = ["HEAD"] + (["MERGE_HEAD"] if (ROOT / ".git/MERGE_HEAD").is_file() else [])
    fronts = []
    for ref in refs:
        h = subprocess.run(["git", "show", f"{ref}:.claude/agents/{n}.md"], cwd=ROOT, capture_output=True, text=True)
        if h.returncode == 0: fronts.append(front(h.stdout))
    check(f"{n}: front matter is unchanged compared with git HEAD", front(s) in fronts)
shutil.rmtree(tmp, ignore_errors=True)
print("\nall passed" if not fails else f"\n{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)
