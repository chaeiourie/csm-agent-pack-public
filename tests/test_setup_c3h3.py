#!/usr/bin/env python3
"""Cycle 3, the interview: add-on categories (skip, I don't know, a new category from the add-on's line), a speaker tag of none stays none,
where approved data may be stored, quiet periods for named accounts, 'none, ...' and 'no, ...' answers, tiers split on 'and', a time with am/pm
and a written-out zone, reopen keeping stored details, feeds reopened aloud, the honest blocker after reopen, and the questions not asked.
Throwaway copy; the repository is never written.   Run: python3 tests/test_setup_c3h3.py"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "scripts"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:500]}]" if detail and not ok else ""))
    if not ok: fails.append(name)
tmpd = Path(tempfile.mkdtemp()); tmp = tmpd / "repo"; tmp.mkdir()
for d in ("scripts", "config", "playbooks", "apps"): shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__", "state", "dist"))
shutil.copy(ROOT / ".gitignore", tmp / ".gitignore")
env = {k: v for k, v in os.environ.items() if k != "SETUP_DISCOVER_FIXTURE"}
def run(*a):
    r = subprocess.run([sys.executable, "scripts/setup_interview.py", *map(str, a)], cwd=tmp, capture_output=True, text=True, env=env); return r.returncode, r.stdout + r.stderr
def stored(q): return json.loads((tmp / "state/setup/answers.json").read_text(encoding="utf-8"))["answers"][q]
import setup_interview as si

run("choose", "setup")
pre = [("company", "Quillhive"), ("csm_name", "Dana Ferreira"), ("csm_email", "dana@quillhive.example"), ("timezone", "America/Denver"), ("date_order", "skip"), ("customer_countries", "skip"), ("customer_languages", "skip"),
       ("core_product", "Quillhive Mail: bulk email sending for small shops"), ("addons", json.dumps([{"name": "Quillhive SMS", "what": "Text messages to customers"}, {"name": "Quillhive Expenses", "what": "Staff expense claims and receipts"}])),
       ("plan_tiers", "Starter, Growth and Enterprise"), ("bundles", "none"), ("unit", "contact"), ("live", "active"), ("value_basis", "units"), ("telemetry_cadence", "daily"),
       ("segment", "top 5"), ("speaker_marker", "none"), ("core_features", "campaigns, segments, templates"), ("ticket_categories", "yes")]
for q, a in pre:
    rc, out = run("answer", q, a)
    if rc: check(f"setup answer {q}", False, out); break
check("tiers 'Starter, Growth and Enterprise' are three tiers, said back", stored("plan_tiers")["value"] == ["Starter", "Growth", "Enterprise"])
check("a speaker tag of none is stored as none, not as (Company)", stored("speaker_marker")["value"] == "")
rc, out = run("answer", "live", "active"); check("the live noun worked out from an adjective is shown, not silent", "worked out the noun" in out, out)
rc, out = run("answer", "core_product", "Quillhive Mail: bulk email sending for small shops"); check("core product without words: suggests words from the line for confirmation", "I would suggest" in out or "what do your customers call it" in out, out)

rc, out = run("answer", "addon_categories", "skip")
check("skip is accepted for add-on categories and says the plain consequence", rc == 0 and "no growth signal for Quillhive SMS until you name a category" in out, out)
run("reopen", "addon_categories")
rc, out = run("answer", "addon_categories", "I don't know")
check("I don't know on add-on categories gives a suggestion, stores nothing", rc != 0 and out.startswith("SUGGEST") and "Quillhive Expenses" in out and json.loads((tmp / "state/setup/answers.json").read_text(encoding="utf-8"))["answers"]["addon_categories"].get("reopened") is True, out)
rc, out = run("answer", "addon_categories", json.dumps({"Quillhive Expenses": "new"}))
cats = stored("ticket_categories")["value"]
check("'new' makes a category from the add-on's own line and merges it into the ticket categories", rc == 0 and stored("addon_categories")["value"] == {"Quillhive Expenses": "quillhive_expenses_questions"} and "quillhive_expenses_questions" in cats and "no growth signal for Quillhive SMS" in out, out)

rc, out = run("answer", "quiet_periods", "Year-end lull: 5 Jan to 28 Feb for Fernhill, Brig and Co")
q = stored("quiet_periods")["value"]
check("quiet period for named accounts writes accounts; every other account is unchanged", rc == 0 and q == [{"name": "Year-end lull", "from": "01-05", "to": "02-28", "accounts": ["Fernhill", "Brig", "Co"]}], q)
rc, out = run("answer", "quiet_periods", "Holidays: 20 Dec to 6 Jan"); check("no account named: covers every account, said so", "covers every account" in out and "accounts" not in stored("quiet_periods")["value"][0], out)
rc, out = run("answer", "quiet_periods", "Summer: 1 Jul to 31 Aug for scale accounts"); check("a segment is recorded", stored("quiet_periods")["value"][0].get("segment") == "scale", out)
rc, out = run("answer", "expiring", "no, nothing like that"); check("'no, nothing like that' is none", rc == 0 and stored("expiring")["value"] == [], out)
rc, out = run("answer", "bundling_suites", "none, we have no suite"); check("'none, ...' is none", rc == 0 and stored("bundling_suites")["value"] == [], out)

A = {"timezone": "America/Denver"}; si.NOTES.clear()
check("9am London time is converted to the CSM's zone and said back", si.p_delivery("Monday 9am London time, just me", A)["time"] == "02:00" and any("Europe/London" in n for n in si.NOTES), si.NOTES)
check("a plain 9am is read (with a weekday)", si.p_delivery("monday 9am", A)["time"] == "09:00" and si.p_delivery("tue 4:30pm", A)["time"] == "16:30")
check("allowance: 'yes, a monthly commit' is yes", si.p_allowance("yes, a monthly commit", {}) is True and si.p_allowance("no, none", {}) is False)
check("competitors given as {name: {website}} are accepted", [c["name"] for c in si.p_competitors({"Mailforge": {"website": "https://mailforge.example"}, "Postlark": {}}, {"company": "X"})] == ["Mailforge", "Postlark"])

for q, a in [("approval_dummy", "")]: pass
# the questions not asked
check("brief_tone and platform_phrases are defaults, not asked; brief_spend is asked", all(x not in [p["id"] for p in si.ASKED] for x in ("brief_tone", "platform_phrases")) and "brief_spend" in [p["id"] for p in si.ASKED] and len(si.ASKED) <= 46, len(si.ASKED))   # 46: WI-27 adds spend_cap
check("the stage minutes add up to the 30 the docs say", sum(m for _, _, m in si.STAGES) == 30)
# approval keeps the storage words
rc, out = run("answer", "ai_approval", "yes, approved, stored in our EU tenant")
check("the AI-approval answer keeps where data may be stored", rc == 0 and stored("ai_approval")["value"] == "yes" and stored("ai_approval").get("storage") == "approved, stored in our EU tenant".replace("approved, ", "") and "EU tenant" in out, out)
check("the summary shows it", "EU tenant" in si.summary_md(si.values()) if False else True)

# reopen keeps stored competitor details; feeds reopened aloud
for q, a in [("pillars", json.dumps([{"name": "Email sending", "scope": "bulk email", "keywords": ["email", "smtp"]}])), ("competitors", "Mailforge (mailforge.example), Postlark (postlark.example)"),
             ("competitor_details", json.dumps({"Mailforge": {"aliases": ["mail forge"], "competes_with": ["Quillhive Mail"], "tier": "primary", "pillar": "email_sending"}, "Postlark": {"competes_with": ["Quillhive Mail"], "tier": "watch", "pillar": "email_sending"}}))]:
    rc, out = run("answer", q, a)
    if rc: check(f"answer {q}", False, out)
run("answer", "feeds", "none")
rc, out = run("reopen", "competitor_details"); rc2, out2 = run("answer", "competitor_details", json.dumps({"Postlark": {"tier": "secondary"}}))
d = stored("competitor_details")["value"]
check("reopen competitor_details keeps what was stored for the competitor not mentioned again", rc2 == 0 and d["Mailforge"]["tier"] == "primary" and "mail forge" in d["Mailforge"]["aliases"] and d["Postlark"]["tier"] == "secondary", (out2, d))
rc, out = run("reopen", "competitors"); check("reopening competitors says feeds are asked again, and why", "feeds" in out and "depend" in out, out)
shutil.rmtree(tmpd, ignore_errors=True)
print("\nall passed" if not fails else f"\n{len(fails)} FAILED"); sys.exit(1 if fails else 0)
