#!/usr/bin/env python3
"""Cycle 4, wording and interview (fixer i2): the measure that fired decides licence or allowance words; one plural rule; list answers without hedges;
the Red sentence from config; sentence-initial exact-case names; add-on keywords from the add-on's own line; channel answers; keyword groups.
Run: python3 tests/test_cycle4_wording.py"""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import common, check_playbooks, setup_interview as si, keyword_hits as kh, why, plain, rank_actions
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:500]}]" if detail and not ok else ""))
    if not ok: fails.append(name)
cfg = json.loads((ROOT / "config/company.json").read_text(encoding="utf-8"))

# ---- hybrid pricing: seats AND a volume with an allowance
H = {"usage": {"value_basis": "both", "has_allowance": True, "volume_unit": "events ingested"}}
check("licence_words: a seat overage is always licence, a volume overage allowance (or commit with none)",
      common.licence_words(H, "units")[0] == "licence" and common.licence_words(H, "volume")[0] == "allowance"
      and common.licence_words({"usage": {"value_basis": "both", "has_allowance": False}}, "volume")[0] == "commit")
check("licence_words: no measure on a hybrid company names both; seats-only stays licence",
      common.licence_words(H)[0] == "licence or allowance" and common.licence_words({"usage": {}})[0] == "licence")
hc = {**cfg, **H}
titles = {m: check_playbooks.load("licence-true-up", cfg=hc, measure=m)["text"].splitlines()[0] for m in ("units", "volume", None)}
check("play title follows the measure: 'Activated over licence' / 'Events ingested over allowance'", titles["units"].endswith("over licence") and titles["volume"].endswith("Events ingested over allowance")
      and "licence or allowance" in titles[None], titles)
check("check_playbooks reads both wordings of a seats-and-volume company", check_playbooks.problems()[0] == [])
check("signal_measure: an id ending -usage is the volume signal", common.signal_measure({"signal_id": "expansion-E-01-a-2026-01-01-usage"}) == "volume" and common.signal_measure({"signal_id": "expansion-E-01-a-2026-01-01"}) == "units")
plain._U.update(H["usage"]); plain.VOLUME = "events ingested"
check("plain.over_words: seats -> licence true-up; volume -> the allowance in the volume's name; none known -> both",
      plain.over_words("units") == "the licence true-up" and plain.over_words("volume") == "use over the events ingested allowance" and "licence" in plain.over_words() and "events ingested allowance" in plain.over_words())
check("the AE step says both when a seat and a volume overage share an action", "licence" in rank_actions.true_up_step(None, "Sam") and "events ingested" in rank_actions.true_up_step(None, "Sam"))
plain._U["has_allowance"] = False
check("no allowance: never the word allowance for a volume (agreed volume)", "allowance" not in plain.over_words("volume") and plain.over_words("volume").endswith("agreed events ingested"))
check("thresholds line for a hybrid company names the licence and the allowance",
      "licence" in si.over_words({"value_basis": "both", "volume_name": "events ingested", "volume_allowance": True})["over"] and "allowance" in si.over_words({"value_basis": "both", "volume_name": "events ingested", "volume_allowance": True})["over"])

# ---- plurals once
check("plural_word never doubles a plural", common.plural_word("widgets") == "widgets" and common.plural_word("widget") == "widgets" and common.plural_word("agent widget") == "agent widgets"
      and common.plural_word("box") == "boxes" and common.plural_word("entity") == "entities" and si.plural("widgets") == "widgets")
check("a unit typed as 'agent widgets' is stored singular 'agent widget', plural 'agent widgets'", si.p_unit("agent widgets", {}) == {"singular": "agent widget", "plural": "agent widgets"} and si.p_unit("widget", {}) == {"singular": "widget", "plural": "widgets"})
check("singular_word", common.singular_word("agent widgets") == "agent widget" and common.singular_word("entities") == "entity" and common.singular_word("status") == "status")
src = (ROOT / "scripts/setup_interview.py").read_text(encoding="utf-8")
check("the spend line reads 'The most the brief may spend'", "The most the brief may spend" in src and "- Most the brief" not in src)

# ---- list answers
check("'none really' and 'no, not at the moment' are no entries", si.as_list("none really") == [] and si.as_list("no, not at the moment") == [])
check("hedges are stripped from list entries", si.as_list("yeah Starter, Growth, Enterprise I think") == ["Starter", "Growth", "Enterprise"], si.as_list("yeah Starter, Growth, Enterprise I think"))
check("real names survive", si.as_list("Wrenchly, Crewvane") == ["Wrenchly", "Crewvane"])

# ---- channel
check("channel: partners -> partner_led, some through partners -> mixed, direct -> direct", si.p_channel("partners", {}) == "partner_led" and si.p_channel("some through partners", {}) == "mixed" and si.p_channel("direct", {}) == "direct")

# ---- add-on keywords
kw = si.keywords_from_line("Suggests replies and answers questions using AI", ["Helpwell", "Helpwell Copilot"])
check("add-on keywords come from its line, never the company or product name or 'questions'", kw and not {"helpwell", "copilot", "questions"} & set(kw), kw)
check("a derived category never gets 'questions'", "questions" not in si.derive_keywords("Identity Graph questions"))

# ---- Red sentence
S = common.red_sentence()
check("the Red sentence is built from config and matches the README", S in (ROOT / "README.md").read_text(encoding="utf-8"), S)
check("why: a Red account names its risk score (no colour word of its own) and the Red sentence", "risk score 61.0 (Yellow from 20, Red from 50)" in why.cause_text("risk", {"risk_band": "orange", "risk_score": 61.0, "status": "red"}, cfg)
      and S in why.cause_text("risk", {"risk_band": "orange", "risk_score": 61.0, "status": "red"}, cfg))

# ---- names that are also words
ex = {"Junction"}
check("an exact-case vendor name that starts a sentence is a review hint, not a hit by itself", kh.sentence_initial_only(["Junction"], "Junction table is missing a column", ex)
      and kh.sentence_initial_only(["Junction"], "It broke. Junction table is gone", ex) and not kh.sentence_initial_only(["Junction"], "we are moving to Junction", ex))

# ---- keyword groups
pats = kh.patterns(cfg)
def groups(t): return {g for g, p in pats.items() if g != "injection" and any(x.search(t) for x in (p if isinstance(p, tuple) else (p,)))}
check("'head of support Dana left last month' is a champion change", "champion_change" in groups("Our head of support Dana left last month"))
check("'review all software spend ... may reduce agents' is budget pressure", "budget" in groups("Finance asked us to review all software spend before renewal, we may reduce agents"))
check("an ordinary ticket is neither", not groups("The export button is greyed out on the reports page"))
print(f"\n{len(fails)} failed" if fails else "\nall passed"); sys.exit(1 if fails else 0)
