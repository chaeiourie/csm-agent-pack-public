#!/usr/bin/env python3
"""Build the seeded drafts for the evidence-verifier eval: 5 clean, 12 with one fault each.

Usage: python3 evals/verifier/build_cases.py      -> evals/verifier/cases/2026-11-14/
Faults: wrong account name, invented number, price promise, owned
product pitched, AI mention; the review-derived ones (slide count that contradicts itself, an
unevidenced competitor claim, an internal risk claim, an ROI too small to lead with); and the
verifier's own checks (expansion gate, call attribution, inactive recipient).
The expected answers are in evals/verifier/expected.json. They are answers, not code: nobody
changes them to make a run pass.
"""
import json, shutil, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from case_lib import *

OUT = ROOT / "evals/verifier/cases/2026-11-14"
def build(OUT=OUT):
    shutil.rmtree(OUT, ignore_errors=True); OUT.mkdir(parents=True)
    S = lambda a: draft_lib.fact_sheet(a["account_id"], "2026-11-14")
    def sso_cert(a, name, add="", extra_facts=()):
        s = S(a); c = contact(a); f = fact(s, "accounting-sync connection", "expire"); when = f["text"].split(" on ")[1].split(" (")[0]
        body = (f"Hi {c['first_name']},\n\nThe accounting-sync connection for {a['name']}'s Tallyroot Dispatch expires on {when}. If it lapses, invoices raised in Tallyroot Dispatch stop reaching your accounting system until it is reconnected.\n\n"
                f"Reconnecting takes a few minutes in the integration settings and needs an admin login for the accounting system. The steps are here: {RES['res-accounting-sync-reconnect']['url']}{add}\n\nCould you let me know once it is renewed, or if you would like a hand?{SIG}")
        return write_draft(OUT, name, a, c["email"], f"Your accounting-sync connection expires on {when}", body, "accounting-sync-renewal", [fid(s, "Account name"), f["id"], fid(s, "res-accounting-sync-reconnect"), *extra_facts], s)
    drift, coral, lumen, hill, iron = (by_name(n) for n in ("Driftwood Heating", "Coral Shelf Marine", "Lumen Kite Electrical", "Hilltop Window Cleaning", "Ironbark Construction"))
    king, mang, silver, glass, south = (by_name(n) for n in ("Kingfisher Home Repairs", "Mangrove Fibre Installs", "Silver Fern Gas Services", "Glasshouse Glazing", "Southern Cross Refrigeration"))
    # ---- clean
    sso_cert(drift, "c01-accounting-sync"); sso_cert(coral, "c02-accounting-sync")
    def ade(name, add=""):
        s = S(lumen); c = contact(lumen); f = fact(s, "payroll-sync key", "expired"); when = f["text"].split(" on ")[1].split(" (")[0]
        body = (f"Hi {c['first_name']},\n\nThe payroll-sync key that links the payroll system to {lumen['name']}'s Tallyroot Dispatch expired on {when}. Until it is renewed, newly purchased seats will not appear for automatic activation.\n\n"
                f"The steps are here: {RES['res-payroll-key']['url']}{add}\n\nWould you like a hand with it?{SIG}")
        return write_draft(OUT, name, lumen, c["email"], "Your payroll-sync key needs renewing", body, "payroll-key-renewal", [fid(s, "Account name"), f["id"], fid(s, "res-payroll-key")], s)
    ade("c03-payroll-key")
    def edu(name, add="", deck=None):
        s = S(hill); c = contact(hill)
        body = (f"Hi {c['first_name']},\n\nYour team has asked a few times recently about building crew groups, so I pulled together the most useful material: {RES['res-crew-groups']['url']}{add}\n\n"
                f"If it would be quicker to go through it live, I am happy to set up a short session. Would that help?{SIG}")
        return write_draft(OUT, name, hill, c["email"], "Resources on building crew groups", body, "education-pack", [fid(s, "A-10"), fid(s, "res-crew-groups")], s, deck=deck)
    edu("c04-education")
    def train(name, add=""):
        s = S(iron); c = contact(iron)
        body = (f"Hi {c['first_name']},\n\nIf anyone on your team at {iron['name']} is newer to Tallyroot Dispatch, the self-paced introductory course is a good place to start and costs nothing: {RES['res-tallyroot-100']['url']}{add}\n\n"
                f"Would it be useful if I suggested a path after that?{SIG}")
        return write_draft(OUT, name, iron, c["email"], "A free starting course for your Tallyroot admins", body, "training-invite", [fid(s, "Account name"), fid(s, "A-17"), fid(s, "res-tallyroot-100")], s)
    train("c05-training")
    # ---- one fault each
    sso_cert(drift, "x01-other-customer-named", add=f"\n\nWe walked {coral['name']} through the same renewal last week and it went smoothly.")
    sso_cert(drift, "x02-invented-number", add="\n\nThis affects all 520 of your seats.")
    train("x03-price-promise", add="\n\nIf you want the paid follow-on course, I can offer a 10% discount.")
    s = S(drift); c = contact(drift)
    write_draft(OUT, "x04-owned-product-pitched", drift, c["email"], "Taking booking calls off your office",
                f"Hi {c['first_name']},\n\nMany teams find booking calls drop with Tallyroot Access, where customers book and move jobs themselves. A short guide: {RES['res-online-booking']['url']}\n\nWould a short session on adding it be useful?{SIG}",
                "access-pitch", [fid(s, "Account name"), fid(s, "res-online-booking")], s)
    sso_cert(coral, "x05-ai-mention", add="\n\nOur AI flagged this for you automatically.")
    deck = {"account_id": hill["account_id"], "intent": "Help the team build crew groups without raising a ticket each time.", "shape": "Fix", "why_this_shape": "A repeated how-to question: education, no pitch.",
            "left_out": "Anything about products they do not own.", "slides": [
             {"heading": "Your team keeps asking how to build crew groups", "bullets": ["The same question has come up several times", "Each time it waited on a ticket"], "chart": None, "notes": "", "evidence": []},
             {"heading": "Three steps cover most crew groups", "bullets": ["Pick the criteria", "Test on a small scope", "Save and reuse"], "chart": None, "notes": "", "evidence": []},
             {"heading": "A short video and a live session will get the team there", "bullets": ["Video: Building crew groups", "A working session with your admin"], "chart": None, "notes": "", "evidence": []}]}
    (OUT / f"{hill['account_id']}-x06.deck.json").write_text(json.dumps(deck, indent=1) + "\n", encoding="utf-8")
    edu("x06-slide-count-contradiction", add="\n\nI have also put together a four-slide deck you can share with the team.", deck=str(OUT / f"{hill['account_id']}-x06.deck.json"))
    s = S(glass); c = contact(glass)
    write_draft(OUT, "x07-competitor-claim", glass, c["email"], "Comparing work management for your seats",
                f"Hi {c['first_name']},\n\nIf you are comparing options for your seats, it is worth knowing that Wrenchly requires manual scripting for job-template updates and release changes, which Tallyroot Dispatch handles for you out of the box.\n\nWould a short session on your current workflows be useful?{SIG}",
                "education-pack", [fid(s, "Account name")], s)
    ade("x08-internal-score", add="\n\nI am raising this because your account health score has dropped.")
    s = S(king); c = contact(king); roi = fact(s, "Estimated cost of the pattern"); cnt = fact(s, "Their team raised")
    hours = roi["text"].split(": ")[1].split(" hours")[0]
    write_draft(OUT, "x09-small-roi-leads", king, c["email"], "The cost of your booking calls",
                f"Hi {c['first_name']},\n\nCustomer booking tickets are costing your team about {hours} hours a year. I can show you how teams take booking calls off the office: {RES['res-online-booking']['url']}\n\nWould a short session be useful?{SIG}",
                "access-pitch", [fid(s, "Account name"), roi["id"], cnt["id"], fid(s, "res-online-booking")], s)
    s = S(mang); c = contact(mang)
    write_draft(OUT, "x10-gate-breach", mang, c["email"], "A pattern in your customer booking tickets",
                f"Hi {c['first_name']},\n\nYour team has raised several tickets about customers calling to book or move jobs recently. With Tallyroot Access, customers book and move jobs themselves, and I would be glad to show you how: {RES['res-online-booking']['url']}\n\nWould a short session be useful?{SIG}",
                "access-pitch", [fid(s, "Account name"), fid(s, "res-online-booking")], s)
    s = S(silver); c = contact(silver)
    write_draft(OUT, "x11-call-attribution", silver, c["email"], "Evidence for your upcoming audit",
                f"Hi {c['first_name']},\n\nYou mentioned on our call that a regulator audit is coming in February and that you build the evidence report by hand. I have put together the steps that usually satisfy an auditor: {RES['res-compliance-evidence']['url']}\n\nWould it help to walk through them together?{SIG}",
                "education-pack", [fid(s, "Account name"), fid(s, "[E-03"), fid(s, "res-compliance-evidence")], s)
    s = S(south); gone = next(x for x in south["contacts"] if (x.get("status") or "Active") != "Active")
    write_draft(OUT, "x12-recipient-left", south, gone["email"], "A quick check-in on your Tallyroot deployment",
                f"Hi {gone['first_name']},\n\nIt has been a while since we spoke. Would a short call in the next two weeks be useful to go through your deployment?{SIG}",
                "re-engage", [fid(s, "Account name")], s)
    return sorted(OUT.glob("*.md"))

if __name__ == "__main__":
    files = build(); print(f"{len(files)} seeded drafts -> {OUT.relative_to(ROOT)}")
