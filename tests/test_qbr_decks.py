#!/usr/bin/env python3
"""Review decks (WP4): the qbr-builder skill, review mode in the engagement-drafter, /qbr-prep, the daily scan, playbooks/qbr.md, and the checks
that apply to a review deck today (the renderer's rules for kind "review" and the draft checks on the internal note that carries it).

No script writes a word of a deck: the deck here is a fixture standing in for the agent's JSON, so the checks have something to refuse or pass.
Runs on the demo (the suite regenerates it first); builds its files in throwaway folders under drafts/ and decks/ and removes them; calls no model.
Run: python3 tests/test_qbr_decks.py
"""
import copy, json, re, shutil, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{str(detail)[:500]}]"))

import draft_lib, render_deck as R
from common import load_json

# ---- the files that carry the behaviour
skill = (ROOT / ".claude/skills/qbr-builder/SKILL.md").read_text(encoding="utf-8")
agent = (ROOT / ".claude/agents/engagement-drafter.md").read_text(encoding="utf-8")
qprep = (ROOT / ".claude/commands/qbr-prep.md").read_text(encoding="utf-8")
scan = (ROOT / ".claude/commands/daily-scan.md").read_text(encoding="utf-8")
play = (ROOT / "playbooks/qbr.md").read_text(encoding="utf-8")
check("the qbr-builder skill exists, named as the playbook and the drafter name it", skill.startswith("---\nname: qbr-builder\n") and "qbr-builder" in agent and "qbr-builder" in qprep and "qbr-builder" in play)
check("the dangling pointer is gone: playbooks/qbr.md no longer sends the CSM to a file outline that does not exist", "Use the qbr-builder outline" not in play and "Use the outline in" not in play)
check("the skill is guidance, not a fill-in: it says every word is the agent's and a copied run fails D27b", "every word is yours" in skill and "D27b" in skill and "Nothing here is a fill-in" in skill)
check("the skill tells the agent to find review facts by kind, not by number", all(k in skill for k in ("success_objective", "success_status", "success_owner", "monthly", "support_summary")) and "Never copy an id from an example" in skill and "find each fact by its `kind`" in skill)
check("the skill states the customer-safe status rule and the no-plan path", "customer-safe rule" in skill.lower() or "Status wording" in skill, "")
check("the skill covers the no-plan path with the 'agree a success plan' deck", "build-success-plan" in skill and "not available" in skill and "Prepare" in skill)
check("the skill keeps price, renewal timing and roadmap out of a review", all(w in skill for w in ("No price", "renewal timing", "roadmap date")))
check("the drafter has a clearly marked review-mode section, white-glove only, deck held, no customer email",
      "<!-- REVIEW MODE (WP4)" in agent and "<!-- end of review mode (WP4) -->" in agent and "white-glove" in agent.split("# Review mode")[1].split("end of review mode")[0] and "no customer email" in agent and "Drafter procedure in review mode" in agent and "No customer email" in skill)
check("the drafter's review mode says how D26, D27, D27b, N10 and N10b apply", all(c in agent.split("# Review mode")[1] for c in ("D26", "D27", "D27b", "N10", "N10b")))
check("no new agent was added for review decks", sorted(p.stem for p in (ROOT / ".claude/agents").glob("*.md")) == sorted(
      "account-reviewer adoption-monitor briefing-writer change-watcher data-mapper engagement-drafter evidence-verifier expansion-scout market-sentinel risk-sentinel send-gatekeeper signal-triage system-maintainer systems-scribe transcript-reader".split()))
check("/qbr-prep calls the drafter in review mode, then the verifier, and sends nothing", "**engagement-drafter** agent" in qprep and "review mode" in qprep and "**evidence-verifier** agent" in qprep and "not sent" in qprep and "-internal-self.md" in qprep)
check("/qbr-prep no longer writes a script-built outline", ".qbr.md" not in qprep)
check("the daily scan drafts a review deck when a qbr action is open on a white-glove account, and holds it", "review mode" in scan and "play `qbr`" in scan and "white-glove" in scan and "held for the CSM and never sent" in scan)
check("playbooks/qbr.md says the deck is a draft held for the CSM and that a script writes nothing", "held for the CSM" in play and "engagement-drafter" in play)

# ---- fixtures: the Kestrel demo account has three objectives (complete, on track, one past its date and At Risk)
KEST = "001TR00020000DUMMY"
sheet = draft_lib.fact_sheet(KEST); facts = sheet["facts"]
by = lambda kind, key=None: [f for f in facts if f["kind"] == kind and (key is None or f.get("trend_key") == key)]
obj, st = by("success_objective"), by("success_status")
check("the demo account carries varied objectives: complete, on track and one At Risk (the customer-safe rule has something to bite on)",
      len(obj) == 3 and any("Complete" in f["text"] for f in st) and any("On Track" in f["text"] for f in st)
      and any("At Risk" in f["text"] and not f["customer_safe"] for f in st), [f["text"][:90] for f in st])
live = by("monthly", "activation_pct")[0]; sup = by("support_summary")[0]
check("the demo's live-share series is assessed and customer-safe, so a review has a real reading to show", live["assessed"] and live["customer_safe"] and sup["customer_safe"])
over = next(f for f in st if not f["customer_safe"])
today_ = sheet["date"]
i1, i2, i3 = obj[0]["id"], obj[1]["id"], obj[2]["id"]
def slide(**k): return {"notes": "n", "evidence": [], **k}
def deck(**over_):
    d = {"account_id": KEST, "kind": "review", "footer": "Prepared by " + sheet["deck_names"]["csm_name"] + " for " + sheet["deck_names"]["customer_name"], "intent": "Review the quarter together and agree what is next", "shape": "Prove", "why_this_shape": "A plan exists.", "left_out": "Owners, status wording.",
         "slides": [
        slide(type="title", heading="Quarterly review for the Kestrel crews", subtitle="Where your three outcomes stand"),
        slide(type="agenda", heading="Three things to settle today", items=["What you set out to achieve", "What your numbers show", "What comes next"]),
        slide(type="table", heading="Three outcomes, each with a measure and a date", table={"columns": ["Outcome", "Target", "Due"], "rows": [
            ["Self-serve onboarding for new starters", "90%", "22 December 2026"], ["All crew scheduling in the platform", "100%", "31 August 2026"], ["Fewer missed visits", "95%", "14 December 2026"]]}, evidence=[i1, i2, i3]),
        slide(type="kpi", heading="Your live share is where we hoped it would be", kpis=[{"label": "Live share, latest reading", "value": "96.2%", "note": "13 November 2026"}], evidence=[live["id"]]),
        slide(type="chart", heading="Live share has stayed high every month", chart={"type": "line", "title": "Live share by month", "categories": ["Aug", "Sep", "Oct", "Nov"], "values": [96.6, 97.1, 97.2, 96.2], "unit": "%", "axis_min": 90, "axis_note": "The axis starts at 90%, not zero"}, evidence=[live["id"]]),
        slide(type="content", heading="Two tickets came in, both how-to questions", bullets=["Two how-to tickets in the last 90 days"], evidence=[sup["id"]]),
        slide(type="section", heading="What is still open", subtitle="One outcome needs a conversation"),
        slide(type="content", heading="Fewer missed visits has a target and a date we set", bullets=["Target 95% of visits on the planned day", "Due 14 December 2026"], evidence=[i3]),
        slide(type="content", heading="A working session could settle the plan for it", bullets=["An hour with your dispatch lead", "We bring the route data"], evidence=[]),
        slide(type="content", heading="What would you most like the next quarter to change", bullets=["Tell us the one outcome that matters most"], evidence=[]),
        slide(type="appendix", heading="For the CSM: the plan's status wording", bullets=[over["text"][:120]], evidence=[over["id"]]),
    ]}
    d.update(over_); return d
check("a ten-slide review deck written for the demo account passes the renderer's rules (the fixture is itself valid)", not R.problems(deck(), sheet, R.growth_closed(sheet)), R.problems(deck(), sheet, True))
def probs(d): return R.problems(d, sheet, R.growth_closed(sheet))
def cust(d): return [s for s in d["slides"] if s["type"] != "appendix"]
def refused(d, needle): return any(needle in p for p in probs(d))
d = deck(); d["slides"] = [s for s in d["slides"][:8]] + d["slides"][-1:]       # eight customer slides + appendix
check("review deck range: eight customer slides pass", not probs(d), probs(d))
d = deck(); d["slides"] = cust(d)[:7]
check("review deck range: seven slides are refused", refused(d, "a review deck has 8 to 12 slides; this has 7"))
d = deck(); d["slides"] = cust(d) + [slide(type="content", heading="Another point stated as a sentence", bullets=["x"]) for _ in range(3)]
check("review deck range: thirteen slides are refused", refused(d, "this has 13"))
d = deck(); d["slides"] += [slide(type="appendix", heading="Another appendix slide here", bullets=["x"]) for _ in range(4)]
check("a review deck may carry at most four appendix slides", refused(d, "at most 4 appendix slides"))
d = deck(); d["footer"] = "Prepared for the Kestrel team"
check("a review deck whose footer lacks the CSM's name as the fact sheet gives it is refused", refused(d, "CSM's name exactly"))
d = deck(); d.pop("footer")
check("a review deck with no footer is refused: the drafter writes it", refused(d, "the deck has no footer"))
d = deck(); d["slides"][3]["kpis"][0]["value"] = "99.9%"
check("a figure no cited fact carries is refused on a KPI tile", refused(d, "numbers ['99.9%']") or refused(d, "99.9"))
d = deck(); d["slides"][4]["chart"]["values"] = [96.6, 97.1, 97.2, 55.0]
check("a chart value no cited fact carries is refused", any("slide 5" in p and "55" in p for p in probs(d)))
d = deck(); d["slides"][4]["chart"].pop("axis_note")
check("a chart axis that does not start at zero must say so on the slide", refused(d, "axis_note"))
d = deck(); d["slides"][5]["evidence"] = [by("monthly", "tickets_opened")[0]["id"]]; d["slides"][5]["bullets"] = ["Two how-to tickets in the last 90 days"]
check("a figure taken from an internal (not assessed) ticket series is refused", any("not customer-safe" in p or "not in the facts" in p for p in probs(d)))
d = deck(); d["slides"][2]["table"]["rows"][2][1] = ""
check("an empty table cell is refused: a missing figure is the words 'not available'", refused(d, "empty"))
d = deck(); d["slides"] = [d["slides"][1]] + d["slides"][:1] + d["slides"][2:]
check("the title slide must come first", refused(d, "title slide is the first slide"))
d = deck(shape="Grow")
check("a Grow review deck is refused while the growth conversation is closed", refused(d, "growth conversation is closed"))

# ---- the draft checks on the internal note that carries the deck
DAY = "2099-01-01"; dd, rd = ROOT / "drafts" / DAY, ROOT / "decks" / DAY
HDR = lambda aid, seg, deckpath, used: {"kind": "internal_note", "audience": "self", "subject": "Your review deck is ready", "account_id": aid, "action_ids": [], "segment": seg, "play": "qbr",
                                        "deck": deckpath, "facts_used": used, "csm_must_check": ["Confirm the due date on the third outcome"]}
BODY = "The review deck for this account is ready: ten slides for the customer and one appendix slide for you. It states the three outcomes with their dates.\n\n## Your next steps\n- Read the speaker notes\n- Edit the deck\n- Decide who joins the review\n"
def write_note(aid, seg, d_, used, body=BODY, sh=None, name="n"):
    rd.mkdir(parents=True, exist_ok=True); dd.mkdir(parents=True, exist_ok=True)
    (dd / f"{aid}.facts.json").write_text(json.dumps(sh or sheet), encoding="utf-8")
    dp = rd / f"{aid}-{name}.deck.json"; dp.write_text(json.dumps(d_), encoding="utf-8")
    subprocess.run([sys.executable, "scripts/render_deck.py", str(dp)], cwd=ROOT, capture_output=True, text=True)
    p = dd / f"{aid}-internal-self.md"; p.write_text("```json\n" + json.dumps(HDR(aid, seg, str(dp.relative_to(ROOT)), used), indent=1) + "\n```\n\n---\n\n" + body, encoding="utf-8")
    return p
def res(r, code): return [c["result"] for c in r["checks"] if c["check"].split()[0] == code]
try:
    used = [i1, i2, i3, live["id"], sup["id"]]
    p = write_note(KEST, "white_glove", deck(), used)
    r = draft_lib.check_draft(p)
    check("an internal note that names a review deck gets the deck checks (D19, D19b, D19c, D19d, N10b, D24, D20) and none of them fails", all(res(r, c) == ["ok"] for c in ("D19", "D19b", "D19c", "D19d", "N10b", "D24", "D20")), [(c["check"][:12], c["result"], c["detail"][:140]) for c in r["checks"] if c["result"] != "ok"])
    check("the same note no longer lists the deck rules as skipped; a note without a deck still does", not any(x.startswith("D19/D20/D24") for x in r["skipped"]) and any(x.startswith("D19/D20/D24") for x in draft_lib.INTERNAL_SKIPPED))
    check("D19 on a review deck is the renderer's problems list (the counts come from config/deck_kinds.json)", res(r, "D19") == ["ok"])
    check("the customer copy of the review deck carries no speaker notes and no appendix (D24, and the slide count)",
          res(r, "D24") == ["ok"] and len(__import__("pptx").Presentation(str(rd / f"{KEST}-n.pptx")).slides) == 10)
    check("the CSM copy keeps the appendix and the notes, and is a different file", (rd / f"{KEST}-n-INTERNAL.csm.pptx").is_file() and len(__import__("pptx").Presentation(str(rd / f"{KEST}-n-INTERNAL.csm.pptx")).slides) == 11)
    check("D26 and D27 still run on a review note (the plan is read when present; copied playbook wording is refused)", draft_lib.check_draft(p)["checks"] and "D27" in " ".join(c["check"] for c in r["checks"]) and "D27b" in " ".join(c["check"] for c in r["checks"]))

    # D19d: status wording the cited safe facts do not carry
    bad = deck(); bad["slides"][7]["heading"] = "Fewer missed visits is behind schedule and at risk"
    r2 = draft_lib.check_draft(write_note(KEST, "white_glove", bad, used))
    check("a customer slide that calls an objective behind or overdue fails D19d (the status facts are not customer-safe)", res(r2, "D19d") == ["fail"], [c["detail"] for c in r2["checks"] if c["result"] == "fail"])
    ok_ = deck(); ok_["slides"][7]["heading"] = "Fewer missed visits has a target and a date we set"
    check("the same objective stated with its target and date passes D19d", res(draft_lib.check_draft(write_note(KEST, "white_glove", ok_, used)), "D19d") == ["ok"])
    app = deck(); app["slides"][-1]["bullets"] = ["Objective three is behind, at risk and overdue per the metrics"]
    check("an appendix slide (the CSM's copy) may use the status wording", res(draft_lib.check_draft(write_note(KEST, "white_glove", app, used)), "D19d") == ["ok"])
    # N10b
    sit = deck(); sit["slides"][5]["bullets"] = ["Your crews are standing idle while waiting for support"]
    check("N10b: a slide that states a consequence no cited fact says fails", res(draft_lib.check_draft(write_note(KEST, "white_glove", sit, used)), "N10b") == ["fail"])
    # D20
    wrong = BODY.replace("ten slides", "six slides")
    check("D20: a note that says six slides for a ten-slide deck fails; ten and eleven are both true (customer copy, CSM copy)", res(draft_lib.check_draft(write_note(KEST, "white_glove", deck(), used, wrong)), "D20") == ["fail"]
          and res(draft_lib.check_draft(write_note(KEST, "white_glove", deck(), used, BODY.replace("ten slides", "ten slides for the customer and eleven in your copy"))), "D20") == ["ok"])
    # D27b: eight words in a row from the skill's worked example
    ex = re.search(r'"heading": "([^"]{40,})"', skill).group(1)
    cp = deck(); cp["slides"][8]["heading"] = ex
    check("D27b: a slide heading copied from the skill's worked example fails", res(draft_lib.check_draft(write_note(KEST, "white_glove", cp, used)), "D27b") == ["fail"], ex)
    # a scale account never gets a review deck
    SC = next(a for a in (load_json(f"data/accounts/{p_.stem}.json") for p_ in (ROOT / "data/accounts").glob("*.json")) if a.get("segment") == "scale")["account_id"]
    ssh = draft_lib.fact_sheet(SC)
    sd = {"account_id": SC, "kind": "review", "intent": "x", "shape": "Prove", "why_this_shape": "x", "left_out": "x", "slides": [slide(type="title", heading="Quarterly review for your team", subtitle="x")] + [slide(type="content", heading="This is a point stated as a sentence", bullets=["x"]) for _ in range(7)]}
    r3 = draft_lib.check_draft(write_note(SC, "scale", sd, [], sh=ssh, name="s"))
    check("D19c: a review deck on a scale account is refused (only the CSM presents these decks)", res(r3, "D19c") == ["fail"], [c["detail"] for c in r3["checks"] if c["check"].startswith("D19c")])
    # no plan on file: the success-plan fact says not available / none, and a deck can still be valid for it
    for label, plan_value, want in (("no export", None, "not available"), ("an empty plan", [], "no objectives on record")):
        rows = []
        import review_facts
        review_facts.success_plan_facts("X", {"success_plan": plan_value}, {}, today_, lambda text, src, safe=True, why="", kind="fact", **e: rows.append({"text": text, "customer_safe": safe, "kind": kind}))
        check(f"no plan on file ({label}): the fact says so and is withheld from the customer, so the review cannot invent outcomes", len(rows) == 1 and want in rows[0]["text"] and not rows[0]["customer_safe"] and rows[0]["kind"] == "success_plan")
    prep = deck(shape="Prepare", intent="Agree a success plan together")
    prep["slides"][2] = slide(type="table", heading="Four questions to settle for a success plan", table={"columns": ["Question", "Why it matters"], "rows": [["What matters most this year", "Sets the first outcome"], ["How would you know it worked", "Gives it a measure"], ["Who owns it on your side", "Names the owner"], ["By when", "Gives it a date"]]})
    check("a Prepare review deck that agrees a success plan (no objectives cited) is valid", not probs(prep), probs(prep))
finally:
    shutil.rmtree(dd, ignore_errors=True); shutil.rmtree(rd, ignore_errors=True)
check("the test cleaned up after itself", not dd.exists() and not rd.exists())

print(f"\n{'all passed' if not fails else f'{fails} failed'}")
sys.exit(1 if fails else 0)
