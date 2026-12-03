#!/usr/bin/env python3
"""Write the fact sheet for one account: every fact a draft may state, formatted and numbered.

Usage: python3 scripts/fact_sheet.py --account <id>     -> drafts/<today>/<id>.facts.json (and prints it)
The last facts (scripts/decision_facts.py) are what a CSM decides with: the renewal clock, the renewal opportunity, ticket age and reply, recent
closed tickets and timeline notes, seasonality, the source system's health score, CRM competitors, NPS, the customer's decision criterion and timing
from a call (internal), and each signal's caveats, which the drafter copies into csm_must_check.
The drafter copies figures and dates from here word for word and lists the fact ids it used in
the draft header (facts_used). The battle_cards list is the sentinel's card text for the prep sheet: market context, never a fact about the customer and never used in a customer draft (check D22).
A fact marked NOT customer-safe is for understanding the account,
never for the customer's eyes. Dates are already written out; nobody does date arithmetic.
"""
import json, sys
from common import ROOT, today, flag
import draft_lib, decision_facts
__import__("common").stop_if_killed()      # the shared kill-switch check (WI-15)

aid = flag(sys.argv, "--account")
if not aid: sys.exit("usage: fact_sheet.py --account <id>")
sheet = draft_lib.fact_sheet(aid)
out = ROOT / f"drafts/{sheet['date']}/{aid}.facts.json"; out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(sheet, indent=1) + "\n", encoding="utf-8")
print(f"Fact sheet for {sheet['account_name']} ({aid}), {sheet['segment']}, {sheet['date']} -> {out.relative_to(ROOT)}")
print(f"Run date: {sheet['weekday']}")
print(f"Public profile: {sheet['web_profile'] or 'not available (no web profile was fetched): write without business context and say so'}\n")
for f in sheet["facts"]:
    if f["kind"] == "resource": continue
    kind = f" [{f['kind']}]" if f["kind"] in ("trend", "win", "ticket") + decision_facts.KINDS or f["kind"].startswith("watch") else ""
    print(f"{f['id']:>4}{kind}  {'' if f['customer_safe'] else '[NOT customer-safe: ' + f['not_safe_because'] + '] '}{f['text']}")
_chk = [f for f in sheet["facts"] if f["kind"] == "signal_caveat"]
if _chk:
    print("\nCarry into csm_must_check (each line once, in your own words; WI-32):")
    for f in _chk: print(f"{f['id']:>4}  {f['text']}")
if sheet.get("battle_cards"):
    import battlecard
    print("\n" + battlecard.as_text(sheet["battle_cards"]))
    print("(Copy the section into the prep sheet word for word, text_source line included; for the CSM's preparation only, never customer text.)")
print("\nResources you may link (config/resources.json):")
_res = [f for f in sheet["facts"] if f["kind"] == "resource"]
for f in _res: print(f"{f['id']:>4}  {f['text']}  topics: {', '.join(f['topics'])}")
if not _res: print("  not available: config/resources.json has no link yet (the demo's were blanked at set-up). Write without a link and say so in csm_must_check; never write one from memory.")
