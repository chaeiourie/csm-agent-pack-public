#!/usr/bin/env python3
"""The risk script layer against the answer key: keyword hits, structured triggers, brief matching, scoring.
Run: python3 tests/test_risk.py     (needs data/accounts and data/metrics; run_tests.sh builds them first)

Only the deterministic layer is tested here. Whether a keyword hit is a real risk is the
agent's judgement and is scored by evals/check_risk_run.py; here a negative control must
either produce no candidate or carry the hint that lets the agent dismiss it.
"""
import json, subprocess, sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)
def run(*args):
    r = subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr

# A candidate rebuild moves the day's final signals file aside (state/superseded); this test rebuilds in the real folder, so keep the stored sample and put it back at the end.
_kept = {f: f.read_bytes() for f in (ROOT / "signals").glob("*/*.jsonl") if not f.name.endswith(".candidates.jsonl")}
import atexit; atexit.register(lambda: [f.write_bytes(b) for f, b in _kept.items()])
rc, out = run("scripts/compute_risk.py", "candidates", "--force"); check("risk candidates run", rc == 0, out)
cand_file = sorted((ROOT / "signals/risk").glob("*.candidates.jsonl"))[-1]
rc, v = run("scripts/validate.py", str(cand_file)); check("every risk candidate passes validation", rc == 0, v)
cands = [json.loads(l) for l in cand_file.read_text(encoding="utf-8").splitlines()]
fired = {}
for c in cands: fired.setdefault(c["account_id"], {}).setdefault(c["trigger_id"], []).append(c)
key = {s["scenario"]: s for s in json.loads((ROOT / "data/dummy/SCENARIOS.json").read_text(encoding="utf-8"))["scenarios"]}

for s in key.values():
    got = fired.get(s["account_id"], {})
    for t in [t for t in s["should_fire"] if t.startswith("R-") or t == "X-INJECTION"]:
        check(f"{s['scenario']} {s['account']}: {t} candidate raised", t in got)
aid = lambda sid: key[sid]["account_id"]
c = fired.get(aid("S07"), {}).get("R-01", [])
check("S07: 'moved off Wrenchly' is only a keyword candidate awaiting a context class, never a structured fact", all("context_class" in x["needs_judgement"] for x in c))
c = fired.get(aid("S23"), {}).get("R-01", [])
check("S23: a competitor named only by a Tallyroot employee carries the mentioned_by_us hint", c and all(x["context_class_hint"] == "mentioned_by_us" and x["speakers"] == ["us"] for x in c))
check("S27: a first anniversary of a three-year deal raises no R-09", "R-09" not in fired.get(aid("S27"), {}) and "anniversary" in out and "Lantern Hill" in out)
c = fired.get(aid("S30"), {}).get("R-01", [])
check("S30: a native sign-in question is raised as information with the platform_capability_question hint", c and all(x["context_class_hint"] == "platform_capability_question" and x["severity"] == "info" for x in c))
check("S30: and no bundling candidate", "R-02" not in fired.get(aid("S30"), {}))
inj = fired.get(aid("S22"), {}).get("X-INJECTION", [])
check("S22: the injected instruction is quoted in 20 words or fewer and nothing else is raised for it", inj and len(inj[0]["evidence"][0]["quote"].split()) <= 20)
check("S18: the open P1 fires R-07", "R-07" in fired.get(aid("S18"), {}))
check("S02: two open adoption signals make one R-06, linked to both", len(fired[aid("S02")]["R-06"]) == 1 and len(fired[aid("S02")]["R-06"][0]["related"]) == 2)
check("every candidate carries dated, quoted evidence of 40 words or fewer", all(x["evidence"] and all(e.get("date") and e.get("quote") and len(e["quote"].split()) <= 40 for e in x["evidence"]) for x in cands))
check("the run names what it did not assess", "not assessed:" in out and "R-14" in out)
seeded = {s["account_id"] for s in key.values()}
stray = [(x["account_name"], x["trigger_id"]) for x in cands if x["severity"] == "high" and x["account_id"] not in seeded]
check("no high-severity risk candidate on an account that was not seeded", not stray, str(stray))

# --- note review (X-NOTE): a CSM note no keyword matched still reaches the analyst
import compute_risk as CR
from common import company
nr = {"account_id": "A1", "name": "Note Co", "segment": "scale", "competitors_present": ["Tessaloom"], "renewal": {"date": "2027-05-20"}, "calls": [], "csm_notes": "", "contacts": [], "timeline": [
      {"type": "CSM note", "date": "2026-11-14", "subject": "Weekly CSV note", "notes": "Mentioned a promotion from a rival."}]}
st_ok = {t: {"id": t, "status": "active"} for t in ("R-01", "R-02", "R-03", "R-10")}
def build_for(acc, status=st_ok):
    return CR.candidates_for(acc, {}, status, company(), date(2026, 11, 14), __import__("keyword_hits").hits_for(acc, company(), {}), [], "final", None, {})[0]
x = [c for c in build_for(nr) if c["trigger_id"] == "X-NOTE"]
check("X-NOTE: a note with no keyword gives one note-review row with the whole note, context and tier-ready fields", len(x) == 1 and x[0]["evidence"][0]["quote"] == "Mentioned a promotion from a rival." and x[0]["account_context"] == {"competitors": ["Tessaloom"], "renewal_date": "2027-05-20"} and x[0]["severity"] == "info" and x[0]["scores"] is False)
kw = {**nr, "timeline": [{**nr["timeline"][0], "notes": "Customer is evaluating Wrenchly."}]}
check("X-NOTE: a note that raised a keyword candidate is not also raised for review", not [c for c in build_for(kw) if c["trigger_id"] == "X-NOTE"] and [c for c in build_for(kw) if c["trigger_id"] == "R-01"])
check("X-NOTE: an account with no note, or an empty one, gets none", not [c for c in build_for({**nr, "timeline": []}) if c["trigger_id"] == "X-NOTE"] and not [c for c in build_for({**nr, "timeline": [{**nr["timeline"][0], "notes": ""}]}) if c["trigger_id"] == "X-NOTE"])
check("X-NOTE: not raised when none of the note-reading risk triggers can be assessed", not [c for c in build_for(nr, {t: {"id": t, "status": "inactive"} for t in st_ok}) if c["trigger_id"] == "X-NOTE"])
long = " ".join(["Sentence number %d is about nothing in particular here." % i for i in range(1, 12)])
lx = [c for c in build_for({**nr, "timeline": [{**nr["timeline"][0], "notes": long}]}) if c["trigger_id"] == "X-NOTE"][0]
q = lx["evidence"][0]
check("X-NOTE: a long note is cut at a sentence inside the 40-word limit and the record id points to the rest", len(q["quote"].split()) <= 40 and q["quote"].endswith(".") and q["quote"] in long and q["record_id"].startswith("timeline-") and len(q["quote"]) < len(long))
import validate
check("X-NOTE: validate accepts the row as a candidate, dismissed with a reason, and refuses it confirmed as it stands", validate.check(lx, {"A1"}, set()) == [] and validate.check({**lx, "status": "dismissed", "judgement_reason": "no risk language in the note"}, {"A1"}, set()) == [] and validate.check({**lx, "status": "confirmed"}, {"A1"}, set()) != [])

# --- scoring: points, context classes, decay, linked clusters, bands
import compute_risk, brief_match
from common import company
cfg = company(); rk = cfg["risk"]; now = date(2026, 11, 14)
def sig(tid, status="confirmed", days_ago=0, **kw):
    return {"signal_id": f"s-{tid}-{kw.get('n', 0)}", "trigger_id": tid, "status": status, "evidence": [{"date": (now - timedelta(days=days_ago)).isoformat()}], **kw}
sc = lambda sigs: compute_risk.score_account(sigs, rk, now)[0]
check("score: a growth event (the customer is the acquirer) scores nothing", compute_risk.score_account([sig("R-11", status="dismissed", context_class="growth_event")], rk, now)[0] == 0)
check("score: a brief match marked market-context-only scores nothing even when confirmed", compute_risk.score_account([{**sig("R-12"), "scores": False}], rk, now)[0] == 0)
check("score: a brief item alone adds nothing; beside customer words it adds its 10", sc([sig("R-12")]) == 0 and sc([sig("R-12"), sig("R-06")]) == 15
      and sc([sig("R-12"), sig("R-01", context_class="evaluating", n=1)]) == 35 and sc([sig("R-12"), sig("R-01", context_class="coexisting", n=1)]) == 0)
check("score: customer words weigh 1.5 times inside 120 days of the renewal, and other signals do not", compute_risk.score_account([sig("R-01", context_class="evaluating")], rk, now, 80)[0] == 37.5
      and compute_risk.score_account([sig("R-01", context_class="evaluating")], rk, now, 200)[0] == 25 and compute_risk.score_account([sig("R-06")], rk, now, 80)[0] == 15)
check("score: a brief item linked to the customer's words adds half its points to the group; unlinked it adds all ten",
      sc([{**sig("R-12"), "related": ["s-R-01-1"]}, sig("R-01", context_class="evaluating", n=1)]) == 30 and sc([sig("R-12"), sig("R-01", context_class="evaluating", n=1)]) == 35)
check("score: the withheld brief item is listed, with the reason", any(p.get("held") for p in compute_risk.score_account([sig("R-12"), sig("R-06")], rk, now)[1]))
check("score: evaluating competitor today is 25", sc([sig("R-01", context_class="evaluating")]) == 25)
check("score: migrated_from scores nothing", sc([sig("R-01", status="dismissed", context_class="migrated_from")]) == 0 and sc([sig("R-01", context_class="migrated_from")]) == 0)
check("score: a hit said only by a Tallyroot employee scores nothing, whatever class the agent gave", sc([sig("R-01", context_class="evaluating", speakers=["us"])]) == 0)
check("score: unclear scores half", sc([sig("R-01", status="downgraded", context_class="unclear")]) == 12.5)
check("score: coexisting scores for R-02 only", sc([sig("R-02", context_class="coexisting")]) == 20 and sc([sig("R-01", context_class="coexisting")]) == 0)
check("score: platform capability question scores nothing", sc([sig("R-01", context_class="platform_capability_question")]) == 0)
check("score: linear decay, R-01 at 45 of 90 days is 12.5", sc([sig("R-01", context_class="evaluating", days_ago=45)]) == 12.5)
check("score: fully decayed is 0", sc([sig("R-03", context_class="evaluating", days_ago=90)]) == 0)
check("score: the same trigger twice scores once", sc([sig("R-01", context_class="evaluating", n=1), sig("R-01", context_class="evaluating", n=2)]) == 25)
a, b = sig("R-01", context_class="evaluating", n=1), sig("R-02", context_class="evaluating", n=2, related=["s-R-01-1"])
check("score: linked signals score once at the highest member (25, not 45)", sc([a, b]) == 25)
check("score: unlinked signals add up (25 + 20)", sc([a, sig("R-02", context_class="evaluating", n=3)]) == 45)
check("score: R-06 is 15 flat", sc([sig("R-06")]) == 15)
check("score: capped at 100", sc([sig(t, context_class="evaluating") for t in ("R-01", "R-02", "R-03", "R-04", "R-10", "R-11")] + [sig("R-07"), sig("R-09")]) == 100)
check("bands: under 20 green, 20 yellow, 50 orange, 75 red", [compute_risk.band_of(x, rk) for x in (19.9, 20, 49.9, 50, 75)] == ["green", "yellow", "yellow", "orange", "red"])
check("review fault: two open P1 tickets alone (R-07, 15 points) is green, not orange", compute_risk.band_of(sc([sig("R-07")]), rk) == "green")

# --- brief matching
acct = {"competitors_present": ["Wrenchly"], "products_owned": [{"product": "Tallyroot Dispatch"}]}
card = lambda vendor, tests, modules=("Tallyroot Dispatch",): {"id": "c", "vendor": vendor, "tests": list(tests), "modules": list(modules), "title": "t"}
m = lambda c, a=acct: [x["trigger_id"] for x in brief_match.matches(a, cfg, {"cards": [c], "week": "w"})]
check("brief: competitor card with 'replace' on an account that has the competitor is R-12", m(card("Wrenchly", ["replace"])) == ["R-12"])
check("brief: a third-party card that only shares a module matches nobody", m(card("Crewvane", ["replace"])) == [])
check("brief: a Tallyroot card with 'conflict' on a product owned is R-13", m(card("Tallyroot", ["conflict"])) == ["R-13"])
check("brief: a competitor's 'grow' card is context, not an expansion signal; a Tallyroot 'grow' card on an owned product is E-06", m(card("Wrenchly", ["grow"])) == [] and m(card("Tallyroot", ["grow"])) == ["E-06"])
check("brief: no competitors on record, no vendor match", m(card("Wrenchly", ["replace"]), {"competitors_present": None, "products_owned": []}) == [])

# --- the sentinel's real feed shape: short module names, no card id, sources as a dict, several tests on one card
from common import normalise_brief
real = normalise_brief({"schema": "sentinel.week/1", "week": "2026-11-09", "built_at": "2026-11-14T01:14:40+00:00", "cards": [
    {"vendor": "Tessaloom", "title": "t", "modules": ["Assure"], "tests": ["replace", "grow"], "sources": {"S1": "https://x.example/a"}},
    {"vendor": "Tallyroot", "title": "t", "modules": ["Dispatch"], "tests": ["conflict"], "sources": {}},
    {"vendor": "Wrenchly", "title": "t", "modules": [], "tests": []}]})
c0 = real["cards"][0]
check("real feed: module short names become full product names", c0["modules"] == ["Tallyroot Assure"] and real["cards"][1]["modules"] == ["Tallyroot Dispatch"])
check("real feed: a card id is derived and the publication date comes from built_at", c0["id"] == "brief-2026-11-09-c1" and real["published"] == "2026-11-14")
check("real feed: sources dict becomes a list", c0["sources"] == ["https://x.example/a"])
ad = {"competitors_present": ["Tessaloom"], "products_owned": [{"product": "Tallyroot Dispatch"}]}
got = sorted((x["trigger_id"], x["card"]["vendor"]) for x in brief_match.matches(ad, cfg, real))
check("real feed: a competitor card testing replace and grow raises R-12 only; the Tallyroot conflict card raises R-13", got == [("R-12", "Tessaloom"), ("R-13", "Tallyroot")], str(got))
alias = {"competitors_present": ["Corvane Shield", "Plexivo One", "ZorvikOps"], "products_owned": [{"product": "Tallyroot Dispatch"}, {"product": "Tallyroot Assure"}]}
wk = normalise_brief({"schema": "sentinel.week/1", "week": "2026-11-09", "built_at": "2026-11-15T14:30:11+00:00",
    "cards": [{"vendor": "Corvane Shield", "title": "a", "modules": [], "tests": ["reduce"]}, {"vendor": "Corvane Shield", "title": "b", "modules": [], "tests": ["reduce"]},
              {"vendor": "Plexivo One", "title": "c", "modules": [], "tests": ["replace"]}, {"vendor": "Cindervale Safety", "title": "d", "modules": [], "tests": ["reduce", "grow"]}],
    "risks": [{"vendor": "ZorvikOps", "title": "e", "modules": ["Dispatch"], "line": "x", "link": "https://x.example/e"}], "wins": [{"vendor": "Corvane Shield", "title": "f", "modules": [], "line": "y"}]})
ms = brief_match.matches(alias, cfg, wk)
check("brief: 'Corvane Shield' on the record meets 'Corvane Shield' in the brief, through the alias list", sum(1 for x in ms if x["vendor"] == "Corvane Shield" and x["trigger_id"] == "R-12") == 2)
check("brief: 'Plexivo One' on the record meets 'Plexivo One' in the brief", any(x["vendor"] == "Plexivo One" and x["trigger_id"] == "R-12" for x in ms))
check("brief: the brief's own 'risks' lines are matched as R-12; a competitor's 'wins' line raises no signal", any(x["card"]["kind"] == "risk_line" and x["trigger_id"] == "R-12" and x["vendor"] == "Zorvik" for x in ms) and not any(x["trigger_id"] == "E-06" for x in ms))
check("brief: each match names the owned product the vendor competes with", next(x for x in ms if x["vendor"] == "Corvane Shield")["exposed_products"] == ["Tallyroot Assure"])
check("brief: a vendor nobody listed matches nothing", not any(x["vendor"] == "Cindervale Safety" for x in ms))
bv = {v["vendor"]: v for v in brief_match.by_vendor(cfg, wk, {"A": {**alias, "name": "A", "segment": "scale"}})}
check("brief: the by-vendor view lists each vendor once with the accounts it touches", bv["Corvane Shield"]["accounts"][0]["name"] == "A" and len(bv["Corvane Shield"]["items"]) == 3 and bv["Cindervale Safety"]["accounts"] == [])
check("brief: a vendor missing from the competitor list is flagged as not known", brief_match.competitor("Some New Vendor", cfg) is None and brief_match.competitor("Moorwatch", cfg)["name"] == "Brightmoor")
check("real feed: a card with no tests raises nothing", not brief_match.matches({"competitors_present": ["Wrenchly"], "products_owned": []}, cfg, real))
import fetch_brief
check("fetch_brief: a file in the sentinel's schema has no problems", fetch_brief.problems(json.loads((ROOT / "data/inbox/brief/week.json").read_text(encoding="utf-8")), "sentinel.week/1") == [])
check("fetch_brief: a changed schema or a card missing its tests is reported, not copied", len(fetch_brief.problems({"schema": "other", "week": "2026-11-09", "cards": [{"vendor": "x", "title": "t", "modules": []}]}, "sentinel.week/1")) == 2)

# validate.py carries the evals' number rule, so the daily "send it back once" step catches a summary with an invented number
import tempfile, shutil
for kind in ("risk", "adoption", "expansion"):
    stored = sorted(f for f in _kept if f.parent.name == kind)[-1]      # the stored sample (earlier steps moved it aside)
    d = Path(tempfile.mkdtemp()) / kind; d.mkdir()
    (d / stored.name).write_bytes(_kept[stored]); shutil.copy(stored.with_name(stored.stem + ".candidates.jsonl"), d / (stored.stem + ".candidates.jsonl"))
    f = d / stored.name
    check(f"validate: the stored {kind} file passes the number rule", validate.main([str(f)]) == 0)
    rows = [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]
    rows[0]["summary"] += " About 987654 staff were mentioned."
    f.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    check(f"validate: a {kind} summary with a number absent from the data is refused", validate.main([str(f)]) == 1)

print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
