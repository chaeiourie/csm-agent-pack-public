#!/usr/bin/env python3
"""UAT fixes for the competitor stage of the set-up interview (findings 8, 10, F-11, F-12, F-15, F-17, F-18, F-19):
a wrong competitor list is questioned (own product, near-duplicate, platform, 'notion?'), correcting the list keeps the other
competitors' details (remove / rename answers, proposed_by), the spend cap is asked, an approval names where data is stored,
a failed feed check is retried, ordinary words are caught without a dictionary, and short aliases are refused.
No network, no model. Run: python3 tests/test_brief_setup_fixes.py"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import setup_interview as si
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:600]}]" if detail and not ok else ""))
    if not ok: fails.append(name)
def bad(fn, *a, word=""):
    try: fn(*a); return None
    except si.Bad as e: return str(e) if word.lower() in str(e).lower() else None

A = {"company": "Harbourline", "core_product": {"name": "Harbourline Payroll", "what": "runs payroll"}, "addons": [{"name": "Harbourline Time", "what": "time tracking"}], "bundles": ["Harbourline Complete"]}

# ---- finding 8: the competitor list is questioned
check("own main product typed as a competitor is refused, with the reason", bad(si.p_competitors, "Harbourline Payroll, Gusto", A, word="your own product"))
check("own bundle typed as a competitor is refused", bad(si.p_competitors, "Harbourline Complete (harbourline.example)", A, word="your own product"))
check("own company is still refused", bad(si.p_competitors, "Harbourline", A, word="own"))
r = bad(si.p_competitors, "Ostrava Payroll, Ostrava Payrol", A, word="same vendor")
check("a near-duplicate spelling is asked about, not stored twice", r and "one letter apart" in r, r)
r = bad(si.p_competitors, "Gusto (gusto.example), Deel (www.gusto.example/x)", A, word="same vendor")
check("two names with the same website are flagged", r and "same website" in r, r)
ok = si.p_competitors([{"name": "Ostrava Payroll", "distinct": True}, {"name": "Ostrava Payrol", "distinct": True}], A)
check("the CSM can confirm two near names are different vendors", [o["name"] for o in ok] == ["Ostrava Payroll", "Ostrava Payrol"], ok)
check("two short different names are not near-duplicates", len(si.p_competitors("Box, Bolt", A)) == 2)
r = bad(si.p_competitors, "Zapier integration, Gusto", A, word="platform you build on")
check("words that suggest an integration raise 'is this a platform you build on?'", r is not None, r)
check("...and the CSM can say it is a competitor after all", si.p_competitors([{"name": "Zapier", "competitor": True}], A)[0]["name"] == "Zapier")
r = bad(si.p_competitors, "notion?, Gusto", A, word="unsure")
check("'notion?' is asked about, never stored with its question mark", r and "'notion'" in r and "notion?'" in r, r)
r = bad(si.p_competitors, "maybe Rippling, Gusto", A, word="unsure")
check("'maybe Rippling' is asked about, not dropped silently", r and "Rippling" in r, r)
check("the clean name is accepted on the second answer", [o["name"] for o in si.p_competitors("Notion, Gusto", A)] == ["Notion", "Gusto"])

# ---- finding 8: remove / rename answers keep the rest of the list
B = {**A, "competitors": [{"name": "Gusto", "website": "https://gusto.example"}, {"name": "Deel", "website": "https://deel.example"}, {"name": "Rippling", "website": ""}]}
out = si.p_competitors("remove Deel", B)
check("'remove <name>' removes one and keeps the others with their websites", [c["name"] for c in out] == ["Gusto", "Rippling"] and out[0]["website"] == "https://gusto.example", out)
out = si.p_competitors("rename Rippling to Rippling HR (rippling.example); remove gusto", B)
check("'rename <old> to <new>' and 'remove' in one answer", [c["name"] for c in out] == ["Deel", "Rippling HR"] and out[1]["website"] == "https://rippling.example" and si.RENAMES == {"Rippling": "Rippling HR"}, (out, si.RENAMES))
check("remove of a name not in the list says so", bad(si.p_competitors, "remove Nobody", B, word="not in your competitor list"))
check("removing every competitor is refused", bad(si.p_competitors, "remove Gusto, Deel, Rippling", B, word="no competitor"))

# ---- F-19 short alias; proposed_by; yes keeps details
C = {**A, "competitors": [{"name": "Gusto", "website": ""}, {"name": "Deel", "website": ""}], "pillars": [{"id": "payroll", "name": "Payroll"}, {"id": "hr", "name": "HR"}]}
r = bad(si.p_comp_details, {"Gusto": {"aliases": ["TH"], "tier": "primary"}}, C, word="shorter than 3")
check("a 2-letter alias is refused with the reason", r is not None, r)
det = si.p_comp_details({"Gusto": {"aliases": ["Gusto Pay"], "tier": "primary", "pillar": "hr"}}, C)
check("details given by the CSM are recorded proposed_by csm; the rest claude", det["Gusto"]["proposed_by"] == "csm" and det["Deel"]["proposed_by"] == "claude", det)
det2 = si.p_comp_details({"Deel": {"proposed_by": "claude", "aliases": ["Deel HR"]}}, C)
check("a proposal the CSM confirmed can be recorded as claude's", det2["Deel"]["proposed_by"] == "claude" and "Deel HR" in det2["Deel"]["aliases"])
C2 = {**C, "competitor_details": det}
det3 = si.p_comp_details("yes", C2)
check("answering yes to the default does not reset stored details", det3["Gusto"]["tier"] == "primary" and det3["Gusto"]["pillar"] == "hr" and "Gusto Pay" in det3["Gusto"]["aliases"] and det3["Gusto"]["proposed_by"] == "csm", det3)
check("the default itself offers the stored details", si.d_comp_details(C2)["Gusto"]["tier"] == "primary")

# ---- F-17 ordinary words without a dictionary
for w in ("Monday", "Notion", "Slack", "Asana", "Box", "Zoom", "Teams", "Square", "Stripe", "March"):
    check(f"'{w}' is an ordinary word needing exact case", si.ordinary_word(w))
check("an invented vendor name is not an ordinary word", not si.ordinary_word("Fennuvo"))

# ---- F-18 add-ons
items = si.p_addons("Insights (reports on usage), Shield: sso and audit", A)
check("add-ons accept 'Name (description)' and 'Name: description'", [(i["name"], i["what"]) for i in items] == [("Insights", "reports on usage"), ("Shield", "sso and audit")], items)
D = {"company": "Acme", "core_product": {"name": "Acme Core", "what": "x"}, "addons": [{"name": "Zorblat", "what": "quantum flux weaving"}]}
v = si.p_addon_cats("new", D)
check("a bare 'new' is accepted as the SUGGEST text says", list(v) == ["Zorblat"] and v["Zorblat"] in si.NEW_CATS, v)
v = si.p_addon_cats("Zorblat: new", D)
check("'<add-on>: new' is accepted too", v["Zorblat"] in si.NEW_CATS, v)
check("the SUGGEST text names the forms that are accepted", "Zorblat: new" in si.addon_category_hint(D))

# ---- F-12 approval
for amb in ("Yes, the default", "yes", "Yes", "we have", "yes, approved", "yes please"):
    check(f"approval {amb!r} is re-asked (no storage location)", bad(si.p_approval, amb, {}, word="where the data may be stored"))
check("an explicit approval naming the place is accepted", si.p_approval("yes, approved, stored in our EU tenant", {}) == "yes")
check("no and I don't know still work", si.p_approval("no", {}) == "no" and si.p_approval("I don't know", {}) == "unknown")

# ---- F-15 discovery: a failure is retried, a reachable site without a feed says why
tmpd = Path(tempfile.mkdtemp())
si.DISC = tmpd / "discovery.json"
fx = tmpd / "fx.json"; os.environ["SETUP_DISCOVER_FIXTURE"] = str(fx)
AA = {"company": "Kestrel", "competitors": [{"name": "Vanturo", "website": "https://vanturo.example"}, {"name": "Presso", "website": "https://presso.example"}]}
fx.write_text(json.dumps({"https://presso.example": []}))
c1 = si.feed_candidates(AA, discover=True)
check("an unreachable site is reported as could not reach", si.feed_state(AA, AA["competitors"][0]).startswith("could not check"), si.feed_state(AA, AA["competitors"][0]))
cache = json.loads(si.DISC.read_text())
check("a site with a home page and no feed gets a reason", any("no news feed" in n for n in cache["https://presso.example"]["notes"]), cache)
check("...and feed_state says so", "no news feed" in si.feed_state(AA, AA["competitors"][1]))
fx.write_text(json.dumps({"https://presso.example": [], "https://vanturo.example": [{"kind": "rss", "url": "https://vanturo.example/feed", "dated": 3, "newest": "2026-10-01", "sample": "x"}]}))
c2 = si.feed_candidates(AA, discover=True)
check("a failure is not final: the next check retries the site and finds the feed", [c["url"] for c in c2["Vanturo"]] == ["https://vanturo.example/feed"], c2)
os.environ.pop("SETUP_DISCOVER_FIXTURE")
calls = []
real_run, real_home = si.subprocess.run, si.home_reachable
class R:  # a subprocess result that finds nothing
    stdout = json.dumps({"candidates": [], "notes": []})
si.subprocess.run = lambda *a, **k: (calls.append(1), R())[1]
si.home_reachable = lambda s: False
cands, notes = si.discover_one("X", "https://x.example")
check("discover_one: a site that does not answer says could not reach (so it is retried later)", si.failed_notes(notes), notes)
si.home_reachable = lambda s: True
cands, notes = si.discover_one("X", "https://x.example")
check("discover_one: a site that answers with no feed gets the reason", not si.failed_notes(notes) and any("no news feed" in n for n in notes), notes)
si.subprocess.run, si.home_reachable = real_run, real_home

# ---- feeds: newest-item age and the quiet marker
os.environ["CSM_TODAY"] = "2026-12-02"
check("age in days is computed by script", si.feed_age_days("2026-12-01") == 1 and si.feed_age_days("2026-09-03") == 90)
old = si.feed_view({"kind": "rss", "url": "u", "newest": "2025-06-01", "dated": 4})
new = si.feed_view({"kind": "rss", "url": "u", "newest": "2026-11-20", "dated": 4})
nod = si.feed_view({"kind": "rss", "url": "u", "dated": 0})
check("a feed whose newest item is older than 90 days is 'quiet, probably inactive'", "quiet, probably inactive" in old["status"] and old["newest_age_days"] == 549, old)
check("a recent feed shows its age and is not quiet", "quiet" not in new["status"] and new["newest_age_days"] == 12, new)
check("a feed with no date says so", "not available" in nod["status"], nod)
os.environ.pop("CSM_TODAY")

# ---- F-11 the spend cap is asked; status counts match what is asked
check("brief_spend is asked (not a silent default); tone and layout stay reopen-only", "brief_spend" in [q["id"] for q in si.ASKED] and "brief_spend" not in si.DEFAULTED)

# ---- finding 10 and F-11 end to end, in a throwaway copy
tmp = tmpd / "repo"
SKIP = {".git", "__pycache__", "state", "dist", "worktrees", "demo", "actions", "drafts", "decks", "outbox"}
SKIP_REL = {"data/accounts", "data/metrics", "data/history", "data/trends", "data/memory", "apps/sentinel/state", "data/inbox_brief_pack", "evals/runs"}
shutil.copytree(ROOT, tmp, ignore=lambda d, names: {n for n in names if n in SKIP or (Path(d).relative_to(ROOT) / n).as_posix() in SKIP_REL})
env = {**os.environ, "CSM_TODAY": "2026-11-02", "CSM_IGNORE_PERSONAL": "1"}; env.pop("SETUP_DISCOVER_FIXTURE", None)
def run(*a):
    r = subprocess.run([sys.executable, "scripts/setup_interview.py", *map(str, a)], cwd=tmp, capture_output=True, text=True, env=env); return r.returncode, r.stdout + r.stderr
def stored(qid): return json.loads((tmp / "state/setup/answers.json").read_text(encoding="utf-8"))["answers"].get(qid, {}).get("value")
for qid, raw in [("company", "Kestrel Freight"), ("core_product", json.dumps({"name": "Kestrel Route", "what": "Plans delivery routes for fleets"})), ("addons", "none"),
                 ("pillars", json.dumps([{"name": "Route planning", "scope": "Fleet routing", "keywords": ["routing"]}, {"name": "Telematics", "scope": "Vehicle data", "keywords": ["telematics"]}])),
                 ("competitors", "Vanturo (vanturo.example), Gridline (gridline.example), Hauler (hauler.example)")]:
    rc, out = run("answer", qid, raw); check(f"answer {qid}", rc == 0, out)
rc, out = run("answer", "competitor_details", json.dumps({"Vanturo": {"aliases": ["Vanturo Fleet"], "tier": "primary", "pillar": "telematics"}, "Gridline": {"aliases": ["Grid Line"], "tier": "watch"}}))
check("details stored", rc == 0 and stored("competitor_details")["Vanturo"]["tier"] == "primary", out)
rc, out = run("answer", "competitors", "remove Hauler")
check("remove: the list shrinks and the details of the others are kept", rc == 0 and [c["name"] for c in stored("competitors")] == ["Vanturo", "Gridline"] and stored("competitor_details")["Vanturo"]["tier"] == "primary" and "Hauler" not in stored("competitor_details"), out)
rc, out = run("answer", "competitors", "rename Gridline to Gridline Fleet")
cd = stored("competitor_details")
check("rename: the details move to the new name", rc == 0 and "Gridline Fleet" in cd and cd["Gridline Fleet"]["tier"] == "watch" and "Gridline" not in cd and "Grid Line" in cd["Gridline Fleet"]["aliases"] and "Gridline Fleet" in cd["Gridline Fleet"]["aliases"], (out, cd))
rc, out = run("reopen", "competitors")
rc, out = run("answer", "competitors", "Vanturo (vanturo.example), Gridline Fleet (gridline.example), Newco (newco.example)")
check("a new name after reopen: details of the others kept, the new one asked for", rc == 0 and stored("competitor_details") is None and "need details" in out, out)
rc, out = run("answer", "competitor_details", "yes"); cd = stored("competitor_details")
check("yes to the default keeps Vanturo's tier, category and aliases and gives Newco the proposal", rc == 0 and cd["Vanturo"]["tier"] == "primary" and cd["Vanturo"]["pillar"] == "telematics" and "Vanturo Fleet" in cd["Vanturo"]["aliases"]
      and cd["Gridline Fleet"]["tier"] == "watch" and cd["Newco"]["tier"] == "secondary" and cd["Newco"]["proposed_by"] == "claude" and cd["Vanturo"]["proposed_by"] == "csm", (out, cd))
rc, out = run("answer", "competitors", "Vanturo (vanturo.example), Vanturo Fleet (vanturo.example)")
check("a shared website is refused at the real answer", rc != 0 and "same vendor" in out, out)
rc, summ = run("summary")
check("the summary shows who proposed each competitor's details", "details proposed by csm" in summ or "details proposed by claude" in summ, summ[-1500:])
rc, st = run("status")
import re
m = re.search(r"c\. Your market and the weekly brief: (\d+) of (\d+) answered", st)
check("status counts only the questions asked in the stage (the spend cap is one of them)", m and int(m.group(2)) == sum(q["stage"] == "c" for q in si.ASKED), st)
rc, out = run("answer", "ai_approval", "Yes, the default")
check("an ambiguous approval is rejected at the real answer", rc != 0 and "where the data may be stored" in out and stored("ai_approval") is None, out)
shutil.rmtree(tmpd, ignore_errors=True)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
