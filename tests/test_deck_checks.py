#!/usr/bin/env python3
"""Deck checks K1 to K12 (WP6): scripts/deck_checks.py, its wiring into the draft checks, the guidance that agrees with it, and every published sample.

Every K has a case that fails when the behaviour breaks. The decks here are fixtures standing in for the agent's JSON, so the checks have something
to refuse or pass; no script writes a word of a real deck and no model is called. Builds files in a throwaway folder (and a throwaway folder under
decks/ for the wiring check, removed at the end).
Run: python3 tests/test_deck_checks.py
"""
import copy, json, re, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{str(detail)[:500]}]"))

import deck_checks as K, render_deck as R, draft_lib
tmp = Path(tempfile.mkdtemp(prefix="deckchecks-"))

SHEET = {"account_name": "Acme Foods", "facts": [
    {"id": "F1", "kind": "fact", "text": "8 tickets in 90 days; 77.5% of seats active", "customer_safe": True},
    {"id": "F2", "kind": "internal", "text": "Risk score 40.0, band yellow", "customer_safe": False},
    {"id": "F3", "kind": "monthly", "text": "Tickets by month: 2 in October 2026, 3 in November 2026, 5 in December 2026", "customer_safe": True, "assessed": True},
    {"id": "F4", "kind": "monthly", "text": "Tickets by month: not assessed: 1 snapshots", "customer_safe": True, "assessed": False},
    {"id": "F5", "kind": "fact", "text": "Seats active: 90.5% on 16 October, 77.5% on 13 November", "customer_safe": True}]}
import common
CSM = common.company()["csm"]["name"]
FOOT = f"Prepared by {CSM} for Acme Foods"      # what the drafter writes: names exactly as the fact sheet's deck_names give them
SHEET["deck_names"] = {"csm_name": CSM, "customer_name": "Acme Foods"}
def sl(**k): return {"type": "content", "heading": "Your team raised eight tickets this quarter", "bullets": ["A short session settles it"], "notes": "n", "evidence": [], **k}
def review(**over):
    d = {"account_id": "ACC-1", "kind": "review", "footer": FOOT, "intent": "Review the quarter together", "shape": "Prove", "why_this_shape": "x", "left_out": "y", "slides": [
        {"type": "title", "heading": "Quarterly review for the Acme team", "subtitle": "Prepared for your admin team", "notes": "Open warmly.", "evidence": []},
        {"type": "agenda", "heading": "What we will cover today", "items": ["Your tickets this quarter", "Where your seats stand", "What happens next"], "notes": "n", "evidence": []},
        {"type": "content", "heading": "Your tickets this quarter number eight", "bullets": ["8 tickets in the last 90 days"], "notes": "n1", "evidence": ["F1"]},
        {"type": "kpi", "heading": "Where your seats stand today in two figures", "kpis": [{"label": "Tickets in 90 days", "value": "8"}, {"label": "Seats active", "value": "77.5%", "note": "latest reading"}], "notes": "n3", "evidence": ["F1"]},
        {"type": "chart", "heading": "Tickets each month from October to December 2026", "chart": {"type": "bar", "title": "Tickets per month, October to December 2026", "categories": ["October 2026", "November 2026", "December 2026"], "values": [2, 3, 5], "unit": "tickets"}, "notes": "n4", "evidence": ["F3"]},
        {"type": "table", "heading": "What happens next, each with an owner", "table": {"columns": ["Step", "Owner"], "rows": [["One working session", "Your admin team"], ["A follow-up note", "Our CSM"]]}, "notes": "n2", "evidence": []},
        {"type": "section", "heading": "Next steps", "subtitle": "What we ask of each other", "notes": "n5", "evidence": []},
        {"type": "content", "heading": "One working session settles the question", "bullets": ["A short session with your admin"], "notes": "n6", "evidence": []},
        {"type": "appendix", "heading": "Appendix: open risks for the CSM", "bullets": ["Risk score 40.0, band yellow"], "notes": "csm only", "evidence": ["F2"]}]}
    d.update(over); return d
def mut(d, i, **k):
    d = copy.deepcopy(d); d["slides"][i].update(k); return d
def codes(spec, sheet=SHEET, cp=None, pdf=None, leak=lambda t: []):
    return {c: (r, d) for c, r, d in K.run(spec, sheet, cp, pdf, leak)}
def st(spec, code, **kw): return codes(spec, **kw)[code][0]
GOOD = review()

check("the fixture deck passes K1 to K10 with nothing rendered yet (K4 and K8 wait for the files)", {c: r for c, (r, _) in codes(GOOD).items() if r == "fail"} == {} and st(GOOD, "K4") == "warn")

# ---- K1: a named view of the renderer's own rule
bad = copy.deepcopy(GOOD); bad["kind"] = "webinar"
check("K1 fails an unknown kind", st(bad, "K1") == "fail")
few = copy.deepcopy(GOOD); few["slides"] = few["slides"][:4]
check("K1 fails a review deck with too few slides, and the renderer refuses it for the same reason (one rule, two names)", st(few, "K1") == "fail" and any("8 to 12" in p for p in R.problems(few, SHEET)))
check("K1 passes a deck in range and the renderer agrees", st(GOOD, "K1") == "ok" and not [p for p in R.problems(GOOD, SHEET) if "slides" in p and "deck has" in p])
eng = {"account_id": "ACC-1", "intent": "x", "shape": "Fix", "slides": [sl(), sl(), sl(), sl(), sl()]}
check("K1 reads a deck with no kind as engagement: five slides is one too many", st(eng, "K1") == "fail" and st({**eng, "slides": eng["slides"][:3]}, "K1") == "ok")

# ---- K2: the agenda
check("K2 passes an agenda whose items each show up in a later heading", st(GOOD, "K2") == "ok")
many = mut(GOOD, 1, items=["Your tickets this quarter", "Where your seats stand", "What happens next", "Tickets each month", "Step owners", "More tickets", "More seats", "Extra"])
check("K2 fails an agenda with more items than slides after it", st(many, "K2") == "fail")
loose = mut(GOOD, 1, items=["Your tickets this quarter", "Where your seats stand", "A conversation about weather"])
check("K2 warns (the verifier answers) when an item shares no word with any later heading", st(loose, "K2") == "warn" and "weather" in codes(loose)["K2"][1])
check("K2 does not read the appendix as something the agenda promised", st(mut(GOOD, 1, items=["Your tickets this quarter", "Where your seats stand", "Open risks for the CSM"]), "K2") == "warn")
check("K2 has nothing to say about a deck with no agenda", st({**eng, "slides": eng["slides"][:3]}, "K2") == "ok")

# ---- K3: numbers
check("K3 passes when every number is in a cited customer-safe fact", st(GOOD, "K3") == "ok")
check("K3 fails a table cell with a number no cited fact carries (edge case: a table number with no fact)",
      st(mut(GOOD, 5, table={"columns": ["Step", "Owner"], "rows": [["One working session", "not available"], ["Cut tickets by 40%", "not available"]]}), "K3") == "fail")
check("K3 fails a KPI tile with an uncited number", st(mut(GOOD, 3, kpis=[{"label": "Seats active", "value": "81.2%"}]), "K3") == "fail")
check("K3 fails a chart value that no cited fact carries", st(mut(GOOD, 4, chart={**GOOD["slides"][4]["chart"], "values": [2, 3, 6]}), "K3") == "fail")
check("K3 fails a figure from a fact that is not customer-safe", st(mut(GOOD, 3, kpis=[{"label": "Risk score", "value": "40.0"}], evidence=["F1", "F2"]), "K3") == "fail")
check("K3 and the renderer give the same answer (one rule, two names)", all((st(d, "K3") == "fail") == any("numbers" in p or "customer-safe" in p for p in R.problems(d, SHEET)) for d in (GOOD, mut(GOOD, 3, kpis=[{"label": "Seats", "value": "81.2%"}]))))
check("K3 says 'not checked' (a warn) when there is no fact sheet, never a silent pass", st(GOOD, "K3", sheet=None) == "warn")

# ---- K4: the customer copy
dest = tmp / "good.pptx"; R.render(GOOD, dest, theme=R.load_theme()[0], notes=False, footer=FOOT); csm = tmp / "good.csm.pptx"; R.render(GOOD, csm, theme=R.load_theme()[0], notes=True, footer=FOOT)
check("K4 passes the customer copy the renderer wrote (no notes, no evidence ids, no appendix)", st(GOOD, "K4", cp=dest) == "ok", codes(GOOD, cp=dest)["K4"])
check("K4 fails the CSM copy as a customer file: notes, an evidence id and the appendix", st(GOOD, "K4", cp=csm) == "fail")
from pptx import Presentation
pr = Presentation(str(dest)); pr.slides[2].notes_slide.notes_text_frame.text = "say this"; pr.save(str(tmp / "n.pptx"))
check("K4 fails speaker notes in the customer copy", st(GOOD, "K4", cp=tmp / "n.pptx") == "fail")
pr = Presentation(str(dest)); tf = [s for s in pr.slides[2].shapes if s.has_text_frame][-1].text_frame; tf.text = tf.text + " (see F12)"; pr.save(str(tmp / "e.pptx"))
check("K4 fails an evidence id on a customer slide", st(GOOD, "K4", cp=tmp / "e.pptx") == "fail" and "F12" in codes(GOOD, cp=tmp / "e.pptx")["K4"][1])
check("K4 warns when the customer copy is not rendered yet", st(GOOD, "K4", cp=tmp / "nope.pptx") == "warn")

# ---- K5: price, term, roadmap, legal
for label, word in (("a price", "The plan costs $12 per seat"), ("a discount", "We can offer a discount at renewal"), ("a contract", "Your contract renews in March"),
                    ("a roadmap date", "The export feature is on the roadmap for June"), ("a legal position", "We accept liability for the outage")):
    check(f"K5 fails {label} on a customer slide", st(mut(GOOD, 7, bullets=[word]), "K5") == "fail", word)
check("K5 does not read the CSM-only appendix or the speaker notes", st(mut(GOOD, 8, bullets=["Discount ceiling and contract terms"], notes="price talk"), "K5") == "ok" and st(mut(GOOD, 7, notes="do not mention price"), "K5") == "ok")
meet = {"account_id": "ACC-1", "kind": "meeting", "purpose": "renewal_prep", "intent": "x", "shape": "Prepare", "slides": [sl() for _ in range(5)]}
check("K5 keeps the renderer's stricter renewal-prep rule: a term or a renewal date fails", st(mut(meet, 2, bullets=["The term runs to March"]), "K5") == "fail" and st(meet, "K5") == "ok")

# ---- K6: another customer
leak = lambda t: ["'bluebird freight' (another account's name)"] if "bluebird" in t.lower() else []
check("K6 fails another customer's name in a slide", st(mut(GOOD, 7, bullets=["Bluebird Freight did the same"]), "K6", leak=leak) == "fail")
check("K6 fails it in the speaker notes (edge case: another customer's name in notes)", st(mut(GOOD, 7, notes="Same as Bluebird Freight last year"), "K6", leak=leak) == "fail")
check("K6 passes a clean deck, and warns when it was given nothing to compare with", st(GOOD, "K6", leak=leak) == "ok" and st(GOOD, "K6", leak=None) == "warn")

# ---- K7: trends
trend = mut(GOOD, 4, heading="Tickets have been rising over the last three months", evidence=["F1"])
check("K7 fails a trend slide that cites no series fact", st(trend, "K7") == "fail")
check("K7 passes when it cites an assessed series fact", st(mut(GOOD, 4, heading="Tickets have been rising over the last three months", evidence=["F3"]), "K7") == "ok")
check("K7 fails a trend slide that cites a series that is not assessed (edge case: one snapshot)", st(mut(GOOD, 4, heading="Tickets have been rising over the last three months", evidence=["F4"]), "K7") == "fail")
one = mut(GOOD, 4, heading="Tickets each month: not assessed: 1 snapshots", evidence=["F4"], chart={"type": "bar", "title": "Tickets per month", "categories": ["October 2026"], "values": [2], "unit": "tickets"})
check("K7 passes a trend slide that says 'not assessed: <n> snapshots'", st(one, "K7") == "ok", codes(one)["K7"])
check("K7 fails a heading that starts in a month the bars do not show (the real case: heading and bars used different dates)",
      st(mut(GOOD, 4, heading="Tickets each month since August 2026"), "K7") == "fail" and "august" not in codes(GOOD)["K7"][1].lower())
check("K7 fails a heading whose year is not the bars' year", st(mut(GOOD, 4, heading="Tickets each month in 2025"), "K7") == "fail")
check("K7 does not call two readings in a bar chart a trend", st(mut(GOOD, 4, heading="Seats active fell between two readings", evidence=["F5"], chart={"type": "bar", "title": "Seats active", "categories": ["16 October", "13 November"], "values": [90.5, 77.5], "unit": "%"}), "K7") == "ok")

# ---- K8: the PDF
if shutil.which("soffice") or shutil.which("libreoffice"):
    pdf, msg = R.to_pdf(dest)
    check("K8 passes a PDF with the customer copy's page count", pdf is not None and st(GOOD, "K8", cp=dest, pdf=pdf) == "ok", msg)
    other = tmp / "short.pptx"; R.render(mut(GOOD, 0, heading="Quarterly review for the Acme team") | {"slides": GOOD["slides"][:-3]}, other, theme=R.load_theme()[0], notes=False, footer=FOOT)
    opdf, _ = R.to_pdf(other); shutil.copy(opdf, tmp / "good2.pdf")
    check("K8 fails a PDF with a different page count from the .pptx", st(GOOD, "K8", cp=dest, pdf=tmp / "good2.pdf") == "fail")
else: print("SKIP  K8 page-count cases: LibreOffice is not installed here (the K8 code path is checked in CI where it is present, and by the stored sample PDFs below)")
check("K8 warns, not passes, when a review deck has no PDF yet", st(GOOD, "K8", cp=dest, pdf=tmp / "none.pdf") == "warn" and st(eng, "K8") == "ok")

# ---- K10: the footer is the drafter's: it names the CSM and the customer exactly as the fact sheet's deck_names give them
for label, foot in (("a draft for the CSM to review (the wording the verifier rejected twice)", f"Prepared by {CSM} for Acme Foods, a draft for the CSM to review"),
                    ("'not sent automatically'", f"Prepared by {CSM} for Acme Foods | Not sent automatically"), ("status wording", f"Prepared by {CSM} for Acme Foods, account status yellow"),
                    ("risk wording", f"Prepared by {CSM} for Acme Foods, risk review"), ("a score", f"Prepared by {CSM} for Acme Foods, health score")):
    check(f"K10 fails a footer with {label}", st({**GOOD, "footer": foot}, "K10") == "fail", foot)
    check(f"...and names it as internal wording: {label}", any("internal wording" in d for c, r, d in K.run({**GOOD, "footer": foot}, SHEET, None, None, lambda t: []) if c == "K10"), foot)
check("K10 passes a clean footer that names the CSM and the customer exactly", st(GOOD, "K10") == "ok", codes(GOOD)["K10"])
check("K10 fails a deck with no footer: the drafter writes one, no script does", st({k: v for k, v in GOOD.items() if k != "footer"}, "K10") == "fail" and any("no script writes one" in d for c, r, d in K.run({k: v for k, v in GOOD.items() if k != "footer"}, SHEET, None, None, lambda t: []) if c == "K10"))
check("K10 fails a footer that lacks the CSM's name as the fact gives it", st({**GOOD, "footer": "Prepared by the team for Acme Foods"}, "K10") == "fail")
check("K10 fails a footer that lacks the customer's name as the fact gives it", st({**GOOD, "footer": f"Prepared by {CSM} for Acme"}, "K10") == "fail")
check("K10 fails a figure in the footer that no cited fact carries, and passes it once the fact is cited", st({**GOOD, "footer": FOOT + ", 12 October"}, "K10") == "fail" and st({**GOOD, "footer": FOOT + ", 8 tickets", "footer_evidence": ["F1"]}, "K10") == "ok")
check("K10 fails when the fact sheet has no customer name, and says what to do", st(GOOD, "K10", sheet={"facts": SHEET["facts"]}) == "fail")
check("K10 fails when no CSM name is on file and says what to add", any("add your name" in p for p in R.footer_problems(GOOD, {"account_name": "Acme Foods", "facts": []}, {"csm": {"name": ""}})))

# ---- K11: a product the customer does not own
NAMES11 = ["Tallyroot Access", "Tallyroot Assure"]
def sheet11(owned=(), status=None):
    f = [{"id": "F9", "kind": "product", "product": p, "text": f"Owns {p}", "customer_safe": True} for p in owned]
    if status: f.append({"id": "F10", "kind": "status", "status": status, "text": "Account status", "customer_safe": False})
    return {"facts": SHEET["facts"] + f}
def k11(spec, sheet): return K.unowned_product_problems(spec, sheet, NAMES11)
pitch = mut(GOOD, 2, bullets=["Tallyroot Access would give your admins one sign-in"])
check("K11 fails an unowned product named on a customer slide", len(k11(pitch, sheet11())[0]) == 1 and "Tallyroot Access" in k11(pitch, sheet11())[0][0])
check("K11 passes the same slide when the customer owns that product", k11(pitch, sheet11(owned=["Tallyroot Access"]))[0] == [])
check("K11 does not read the appendix (the CSM's own copy)", k11(mut(GOOD, 8, bullets=["Tallyroot Assure is an upsell"]), sheet11())[0] == [])
check("K11 fails a Grow deck while the growth conversation is closed (risk open)", len(k11({**pitch, "shape": "Grow"}, sheet11(status="yellow"))[0]) == 1)
check("K11 allows a Grow deck to name the product while the growth conversation is open", k11({**pitch, "shape": "Grow"}, sheet11(status="green_expansion"))[0] == [])
check("K11 fails a non-Grow deck even when growth is open", len(k11({**pitch, "shape": "Prove"}, sheet11(status="green_expansion"))[0]) == 1)
check("K11 with no fact sheet says not checked and never passes silently", k11(pitch, None)[0] == [] and "not checked" in k11(pitch, None)[1] and st(pitch, "K11", sheet=None) == "warn")
check("K11 is a named check in the run and reads the product names from config", "K11" in codes(GOOD) and K.NAMES["K11"].startswith("K11"))
check("K11 does not fire on a word that only contains a product name", k11(mut(GOOD, 2, bullets=["Tallyroot Accessories are not a product"]), sheet11())[0] == [])

# ---- K12: a leave-behind read alone
def lb(**over):
    d = review(kind="leave_behind", slides=[
        {"type": "title", "heading": "Where the rollout stands for the Acme team", "subtitle": "Prepared for your admin team", "evidence": []},
        {"type": "content", "heading": "Your tickets this quarter number eight", "bullets": ["8 tickets in the last 90 days"], "evidence": ["F1"]},
        {"type": "content", "heading": "What happens next", "bullets": ["Your admin books one working session; our CSM follows up with a note", "Questions go to Sam Rivera, who prepared this for you"], "evidence": []}])
    d.update(over); return d
pdf12 = tmp / "lb.pdf"; pdf12.write_bytes(b"%PDF-1.4")
r12 = lambda spec, pdf=pdf12: K.leave_behind_read_alone(spec, pdf)
check("K12 passes a leave-behind with no placeholder, a PDF and a closing slide that says what happens next", r12(lb()) == ([], []))
for label, bad in (("[customer name]", "Hello [customer name]"), ("TBD", "Owner: TBD"), ("<contact>", "Ask <contact> to book it"), ("lorem ipsum", "Lorem ipsum dolor")):
    check(f"K12 fails placeholder wording ({label})", r12(mut(lb(), 1, bullets=[bad]))[0] != [], r12(mut(lb(), 1, bullets=[bad])))
check("K12 warns when no PDF sits beside the deck", r12(lb(), None) == ([], [r12(lb(), None)[1][0]]) and "PDF" in r12(lb(), None)[1][0])
check("K12 warns when the closing slide does not say what happens next", any("what happens next" in w for w in r12(mut(lb(), 2, heading="Thank you", bullets=["It was good to read this with you"]))[1]))
check("K12 is in the run for a leave-behind only", "K12" in codes(lb()) and "K12" not in codes(GOOD))
check("K12 fails through the run on placeholder wording", st(mut(lb(), 1, bullets=["Owner: TBD"]), "K12") == "fail")

# ---- K9: published samples, in a throwaway tree
def tree(name, verdict="pass", plan=True, csm=False, j1=True, draft=True, intent=True):
    d = tmp / name / "docs/samples/x"; (d / "decks").mkdir(parents=True); (d / "plans").mkdir(); (d / "drafts").mkdir()
    (d / "RUN.json").write_text(json.dumps({"decks": [{"stem": "A-1-deck", "account_id": "A-1", "draft": "A-1-note.md"}]}), encoding="utf-8")
    if plan: (d / "plans/A-1.plan.md").write_text("## Playbook suggestion\nx\nDecision: adapted, because y\n", encoding="utf-8")
    if draft: (d / "drafts/A-1-note.md").write_text("x", encoding="utf-8")
    (d / "drafts/A-1-note.verdict.json").write_text(json.dumps({"verdict": verdict, "checks": [{"check": "J1 claims", "result": "ok"}] if j1 else []}), encoding="utf-8")
    (d / "decks/A-1-deck.deck.json").write_text(json.dumps({"intent": "x" if intent else "", "why_this_shape": "y" if intent else ""}), encoding="utf-8")
    if csm: (d / "decks/A-1-deck.csm.pptx").write_text("x", encoding="utf-8")
    return tmp / name
check("K9 passes a sample with the agent's plan, its draft, a verifier pass with J1, and no CSM copy", K.published_problems(tree("ok")) == [])
for label, kw, word in (("a failed verdict", dict(verdict="fail"), "verifier pass"), ("no plan", dict(plan=False), "no plan"), ("a published CSM copy", dict(csm=True), "CSM copy"),
                        ("a verdict with no judgement (a script alone did not pass it)", dict(j1=False), "judgement"), ("no draft beside it", dict(draft=False), "draft"), ("no intent from the agent", dict(intent=False), "intent")):
    pr_ = K.published_problems(tree("k9" + re.sub(r"\W", "", label), **kw))
    check(f"K9 fails {label}", any(word in p for p in pr_), pr_)

# ---- every published sample in this repository
check("K9: every sample deck published in this repository has the agent's plan and a verifier pass beside it, and no CSM copy is published", K.published_problems() == [], K.published_problems())
for d in K.sample_sets():
    for k in json.loads((d / "RUN.json").read_text(encoding="utf-8"))["decks"]:
        sp = d / "decks" / f"{k['stem']}.deck.json"; spec = json.loads(sp.read_text(encoding="utf-8")); aid = spec["account_id"]
        try: sheet = draft_lib.fact_sheet(aid); lk = (lambda t, a=aid: draft_lib.leak_check(t, a))
        except BaseException: sheet = lk = None      # a sample from another company's data (the meeting sample) has no sheet here: K3 and K6 answer 'not checked', the rest still run
        cp = sp.with_name(sp.name.replace(".deck.json", ".pptx")); res = K.run(spec, sheet, cp, cp.with_suffix(".pdf"), lk)
        failed = [(c, dd[:160]) for c, r, dd in res if r == "fail" and not (c == "K10" and sheet is None and "company name is not available" in dd)]      # a sample from another company has no sheet here, so K10 cannot read its customer name; its footer is checked, with the name, in test_deck_samples.py
        check(f"{k['stem']}: K1 to K8 and K10 to K12 do not fail on the published deck", not failed, failed)
        if sheet is not None: check(f"{k['stem']}: nothing is skipped (K3 and K6 ran against its own fact sheet)", all(r != "warn" or c in ("K2",) for c, r, _ in res), [(c, dd[:100]) for c, r, dd in res if r == "warn"])

# ---- the draft checks run them, and the guidance agrees
import draft_lib as D
AID = "001TR00020000DUMMY"
if (ROOT / f"data/accounts/{AID}.json").is_file():
    rel = f"decks/_kcheck/{AID}-t.deck.json"; (ROOT / rel).parent.mkdir(parents=True, exist_ok=True)
    try:
        spec = copy.deepcopy(GOOD); spec["account_id"] = AID
        (ROOT / rel).write_text(json.dumps(spec), encoding="utf-8"); got = []
        D.deck_checks({"deck": rel}, AID, SHEET, "white_glove", lambda c, r, d="": got.append((c[:3].strip(), r)))
        check("the draft checks record K1 to K8 and K10 for a deck named in a header, beside D19, D19b and D24", {c for c, _ in got} >= {"K1", "K2", "K3", "K4", "K5", "K6", "K7", "K8", "K10", "K11", "D19", "D24"}, got)
        (ROOT / rel).write_text(json.dumps({**spec, "footer": "Prepared for your team, a draft for the CSM to review"}), encoding="utf-8"); got2 = []
        D.deck_checks({"deck": rel}, AID, SHEET, "white_glove", lambda c, r, d="": got2.append((c[:3].strip(), r)))
        check("a K failure reaches the draft checks: the rejected footer wording is a K10 fail there", ("K10", "fail") in got2, got2)
    finally: shutil.rmtree(ROOT / "decks/_kcheck", ignore_errors=True)
guid = {p: (ROOT / p).read_text(encoding="utf-8") for p in (".claude/skills/deck-builder/SKILL.md", ".claude/agents/engagement-drafter.md", ".claude/skills/meeting-deck/SKILL.md", ".claude/skills/qbr-builder/SKILL.md", ".claude/skills/leave-behind/SKILL.md")}
check("no skill or agent tells the drafter to put 'a draft for the CSM to review' in a footer (K10 fails it)", not [p for p, t in guid.items() if re.search(r"and that it is a draft", t) or re.search(r'"footer": "[^"]*draft', t)], [p for p, t in guid.items() if re.search(r'"footer": "[^"]*draft', t)])
GUIDE = [".claude/skills/deck-builder/SKILL.md", ".claude/skills/meeting-deck/SKILL.md", ".claude/skills/leave-behind/SKILL.md", ".claude/skills/qbr-builder/SKILL.md", ".claude/agents/engagement-drafter.md", ".claude/skills/verify-output/SKILL.md", ".claude/agents/evidence-verifier.md"]
gt = {p: (ROOT / p).read_text(encoding="utf-8") for p in GUIDE}
check("every drafter-facing file tells the drafter to write the footer from the fact sheet's deck_names", all(re.search(r"write[^.\n]{0,40}footer|footer[^.\n]{0,40}write", gt[p], re.I) and "deck_names" in gt[p] for p in GUIDE[:5]), [p for p in GUIDE[:5] if not ("deck_names" in gt[p] and re.search(r"write[^.\n]{0,40}footer|footer[^.\n]{0,40}write", gt[p], re.I))])
check("the verifier's files say the footer must carry both names exactly as deck_names gives them", all("deck_names" in gt[p] and "footer" in gt[p] for p in GUIDE[5:]))
check("no drafter-facing file says the footer is set by code or that a footer key is refused", not [p for p in GUIDE[:5] if re.search(r"footer[^.\n]{0,40}set by code|code sets it|`\"footer\"` key is refused", gt[p])])
check("CAVEATS records the drafter-written footer, the CSM's confirmation and that no script writes one", all(w in (ROOT / "CAVEATS.md").read_text(encoding="utf-8") for w in ("The deck footer is written by the engagement-drafter", "no script ever writes a footer", "D25")))
check("the renderer's footer messages do not suggest internal wording", "draft for the CSM" not in (ROOT / "scripts/render_deck.py").read_text(encoding="utf-8"))
vo = (ROOT / ".claude/skills/verify-output/SKILL.md").read_text(encoding="utf-8"); ev = (ROOT / ".claude/agents/evidence-verifier.md").read_text(encoding="utf-8")
check("verify-output lists K1 to K10 and has a Decks section (J1 per slide, J2 on charts, J5 on notes, the footer)",
      all(f"| K{n}" in vo for n in range(1, 13)) and "## Decks" in vo and "same dates" in vo and "for the CSM to review" in vo)
check("the evidence-verifier is told to judge the deck and answer K2, K4 and K8", "K1 to K12" in ev and "J1 on every slide" in ev and "K2 warns" in ev)
check("the drafter is told to write to K1 to K10", "Checks K1 to K12" in guid[".claude/agents/engagement-drafter.md"])
shutil.rmtree(tmp, ignore_errors=True)
print("\nall passed" if not fails else f"\n{fails} FAILED"); sys.exit(1 if fails else 0)
