#!/usr/bin/env python3
"""Meeting decks (WP5): the meeting-deck skill, /prep <account> meeting <purpose>, the drafter's own section, and the renderer's purpose rules.

Checks: the skill describes each of the five purposes as questions with one worked example and the shared rules; the purposes the skill,
the command, /prep and the renderer name are the same five; /prep reaches the command and reads `meeting renewal` as a purpose, not as the
renewal procedure; the drafter's meeting section is its own marked block; a meeting deck is five to eight slides; `purpose` is refused on
any other kind and when unknown; a renewal-prep deck refuses price, discount, contract, term, quote, a renewal date and currency, in a
slide or the footer, and the other purposes are not caught by that rule; the skill gives the drafter no wording to copy as a template.
Reads files and runs the renderer's checks in memory; writes nothing.
Run: python3 tests/test_meeting_deck.py
"""
import re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import render_deck as R
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{str(detail)[:400]}]"))

skill = (ROOT / ".claude/skills/meeting-deck/SKILL.md").read_text(encoding="utf-8")
cmd = (ROOT / ".claude/commands/meeting-deck.md").read_text(encoding="utf-8")
prep = (ROOT / ".claude/commands/prep.md").read_text(encoding="utf-8")
drafter = (ROOT / ".claude/agents/engagement-drafter.md").read_text(encoding="utf-8")

check("the renderer knows exactly five purposes", set(R.PURPOSES) == {"kickoff", "success_plan_review", "renewal_prep", "exec_reconnect", "onboarding_check"})
heads = re.findall(r"^### (.+)$", skill, re.M)
check("the skill has one section per purpose, in the CSM's words", len(heads) == 5, heads)
for h in heads:
    body = skill.split(f"### {h}\n", 1)[1].split("\n### ", 1)[0].split("\n## ", 1)[0]
    check(f"skill, {h}: questions, facts to find, a shape and one worked example", all(w in body for w in ("Questions", "Facts", "Shape:", "Worked example")) and body.count("Worked example") == 1)
check("the skill names every renderer purpose", all(p in skill for p in R.PURPOSES))
check("the skill says kind meeting, five to eight slides, no appendix, and that a slide asks a question for the customer", all(w in skill for w in ('"kind": "meeting"', "Five to eight slides", "no appendix", "a question put to the customer")))
check("the skill says nothing is sent and the CSM asks for it", "nothing sends one" in skill and "/prep <account> meeting <purpose>" in skill)
check("the skill keeps price, discount, term and roadmap out, and renewal-prep carries no commercial terms", "No price, discount, contract term, roadmap date" in skill and "no commercial terms" in skill.lower())
check("the skill tells the drafter the examples are guidance not text (D27) and to find facts by kind", "D27" in skill and "by its `kind`" in skill)
check("the skill separates a meeting deck from a review deck", "not a review deck" in skill)

# the command and /prep
check("the command maps each CSM word to a renderer purpose", all(m in cmd.replace("`", "") for m in ("kickoff -> kickoff", "success-plan -> success_plan_review", "renewal -> renewal_prep", "exec-reconnect -> exec_reconnect", "onboarding -> onboarding_check")))
check("the command renders with a PDF, verifies, never sends and keeps the CSM copy out", "render_deck.py" in cmd and "--pdf" in cmd and "evidence-verifier" in cmd and "nothing is sent" in cmd and ".csm.pptx" in cmd)
check("the command calls the engagement-drafter and no new agent", "**engagement-drafter** agent" in cmd and not [a for a in re.findall(r"\*\*([a-z]+(?:-[a-z]+)+)\*\* agent", cmd) if a not in ("engagement-drafter", "evidence-verifier")])
check("/prep routes `meeting <purpose>` to the command and reads the second-to-last word first", ".claude/commands/meeting-deck.md" in prep and "second-to-last word" in prep and "(so `renewal` there is a purpose" in prep)
check("/prep keeps its other procedures and the attended Canva deck mode", all(w in prep for w in ("account-prep.md", "qbr-prep.md", "onboard-account.md", "renewal-review.md", "## deck mode (attended")))

# the drafter's own section
check("the drafter has a clearly marked meeting-deck section, apart from the deck sections", "# Meeting deck (requested with /prep <account> meeting <purpose>)" in drafter and "meeting-deck section: WP5" in drafter)
sec = drafter.split("# Meeting deck (requested", 1)[1].split("\n# ", 1)[0]
proc = skill.split("## Drafter procedure", 1)[1]
check("the drafter points at the skill's procedure and the procedure keeps the deck unsent, the plan's four parts, and no price or renewal date", "Drafter procedure" in sec and "Never send" in proc and "D26" in proc and "renewal date" in proc and "price" in proc)
check("the section does not let the request force a deck", "decline in the plan" in sec)

# the renderer's purpose rules
# these fixtures have no fact sheet, so the footer's customer name (set by code from the sheet) is not what they test: the footer rules are in test_render_deck_kinds.py and test_deck_checks.py
nofoot = lambda ps: [x for x in ps if "customer's company name is not available" not in x]
import common; CSM = common.company()["csm"]["name"]
def deck(purpose="renewal_prep", n=5, kind="meeting", texts=None, **over):
    sl = [{"type": "title", "heading": "Looking back and ahead with the Acme team", "subtitle": "A working conversation", "evidence": []}]
    sl += [{"heading": (texts or {}).get(i, "A question for the room about what comes next"), "bullets": ["What would help most next year?"], "evidence": []} for i in range(n - 1)]
    d = {"account_id": "ACC-1", "kind": kind, "purpose": purpose, "footer": "Prepared by " + CSM + " for the Acme team", "intent": "Run the conversation", "shape": "Prepare", "slides": sl}
    d.update(over); return d
probs = lambda d: nofoot(R.problems(d))
check("a clean renewal-prep meeting deck of five slides passes", probs(deck()) == [], probs(deck()))
check("eight slides pass and nine are refused", probs(deck(n=8)) == [] and any("5 to 8" in p for p in probs(deck(n=9))))
check("four slides are refused for a meeting deck", any("5 to 8" in p for p in probs(deck(n=4))))
check("every purpose is accepted on a meeting deck", all(probs(deck(p)) == [] for p in R.PURPOSES if p != "renewal_prep"))
check("an unknown purpose is refused", any("purpose must be one of" in p for p in probs(deck("webinar"))))
check("a purpose on any other kind is refused", all(any("purpose is for a meeting deck" in p for p in probs(deck(kind=k, n=n))) for k, n in (("review", 8), ("engagement", 3), ("leave_behind", 4))))
check("a deck with no purpose is still valid (the field is optional in the file)", probs({k: v for k, v in deck().items() if k != "purpose"}) == [])
for label, word in (("price", "What price would you pay next year?"), ("discount", "Whether a discount applies"), ("pricing", "How pricing is set"), ("a contract", "Your contract this year"),
                    ("a term", "A new term of two years"), ("a quote", "We will send a quote"), ("an invoice", "Last invoice"), ("the renewal date", "The renewal date is close"),
                    ("a currency", "A saving of $500"), ("an uplift", "No uplift this time")):
    check(f"renewal-prep: {label} on a slide is refused", any("no commercial terms" in p for p in probs(deck(texts={0: word}))), word)
check("renewal-prep: commercial wording in the footer is refused too, so it cannot get in through the footer", any("no commercial terms" in p for p in probs(deck(footer="Prepared by " + CSM + " for Acme, ahead of the contract talks"))))
check("renewal-prep: commercial wording in a table cell is refused", any("no commercial terms" in p for p in probs(deck(slides=[{"type": "title", "heading": "Looking back and ahead", "evidence": []}] + [{"type": "table", "heading": "Each topic has an owner we can name", "table": {"columns": ["Topic", "Note"], "rows": [["Fees", "to discuss"]]}, "evidence": []}] * 4))))
check("the same wording is not caught on the other purposes (the rule is about renewal talks)", probs(deck("onboarding_check", texts={0: "Your first contract with us is the term we set up"})) == [])
check("renewal-prep: plain look-back wording passes", probs(deck(texts={0: "Most vehicles were reporting by midsummer", 1: "What do you need the system to do next year?"})) == [])

# no word on a slide comes from a script: the skill's examples are not loaded by any script
loaders = [p.name for p in (ROOT / "scripts").glob("*.py") if ".claude/skills/meeting-deck" in p.read_text(encoding="utf-8") and p.name not in ("package_plugin.py",)]
check("no script reads the meeting-deck skill (it is guidance for the agent, not a template)", not loaders, loaders)
# ---- the published sample: a meeting deck on an example company, as the agent wrote it, with its plan and verdicts
import json
from pptx import Presentation
S = ROOT / "docs/samples/meeting-decks"; W = ROOT / "showcase/examples/agent_runs/meeting_decks"
meta = json.loads((S / "RUN.json").read_text(encoding="utf-8"))
check("the docs and site copies hold the same sample set", {p.name for p in S.rglob("*") if p.is_file()} == {p.name for p in W.rglob("*") if p.is_file()})
check("the sample is requested meeting decks, at least three, at least one on a non-seat example company", all(d["kind"] == "meeting" and d["requested"] for d in meta["decks"]) and any(d["company"] != "Tallyroot" for d in meta["decks"]) and len(meta["decks"]) >= 3)
def sample_probs(spec, d):      # another example company's CSM is not this pack's configured CSM, so that one name check cannot be made here (its footer is checked with its own CSM in test_deck_samples.py)
    return [x for x in nofoot(R.problems(spec)) if not (d.get("company") != "Tallyroot" and "CSM's name exactly" in x)]
for d in meta["decks"]:
    stem = d["stem"]; spec = json.loads((S / f"decks/{stem}.deck.json").read_text(encoding="utf-8"))
    check(f"{stem}: the spec is a meeting deck of the stated purpose, valid under the renderer", spec["kind"] == "meeting" and spec["purpose"] == d["purpose"] and sample_probs(spec, d) == [], sample_probs(spec, d))
    check(f"{stem}: five to eight slides, a title slide first, a question slide, one preview per slide", 5 <= len(spec["slides"]) <= 8 and spec["slides"][0]["type"] == "title" and any("?" in " ".join(R.slide_texts(x)) for x in spec["slides"]) and all((S / f"decks/{stem}-{i}.png").is_file() for i in range(1, len(spec["slides"]) + 1)))
    v = json.loads((S / f"drafts/{Path(d['draft']).stem}.verdict.json").read_text(encoding="utf-8"))
    check(f"{stem}: a pass verdict, the agent's plan and the PDF beside it", v["verdict"] == "pass" and (S / f"plans/{d['account_id']}.plan.md").is_file() and (S / f"decks/{stem}.pdf").is_file())
    if d["first_fail"]: check(f"{stem}: keeps the first, failed verdict it says it had", json.loads((S / f"drafts/{Path(d['draft']).stem}.first-fail.verdict.json").read_text(encoding="utf-8"))["verdict"] == "fail")
    prs = Presentation(S / f"decks/{stem}.pptx")
    check(f"{stem}: the customer copy has the deck's slides and no speaker notes", len(prs.slides) == len(spec["slides"]) and not any(x.has_notes_slide and x.notes_slide.notes_text_frame.text.strip() for x in prs.slides))
    pt = (S / f"plans/{d['account_id']}.plan.md").read_text(encoding="utf-8")
    check(f"{stem}: the plan has D26's four parts", all(h in pt for h in ("Playbook suggestion", "My read of the account", "Sources weighed", "Decision:")))
check("no .csm.pptx is published for the meeting deck", not list(S.rglob("*.csm.pptx")) and not list(W.rglob("*.csm.pptx")) and not list((ROOT / "showcase/samples/meeting_deck_files").rglob("*.csm.pptx")))
page = (ROOT / "showcase/samples/meeting-deck.html").read_text(encoding="utf-8"); readme = (ROOT / "README.md").read_text(encoding="utf-8")
check("the site page says how it was requested, shows the first fail, links its files, and carries neither the GitHub link nor the owner's login", "/prep &lt;account&gt; meeting" in page and "First check: fail" in page and "meeting_deck_files/decks/" in page and "github.com" not in page and ("owner-" + "login") not in page and "<script" not in page)
check("the README shows the meeting deck and its files all exist", "## A meeting deck the agent drafts" in readme and all((ROOT / u).exists() for u in re.findall(r"\]\((docs/samples/meeting-decks/[^)]+)\)", readme)))
check("the site serves the same deck files, customer copy only", {p.name for p in (ROOT / "showcase/samples/meeting_deck_files/decks").glob("*.pptx")} == {p.name for p in (S / "decks").glob("*.pptx")})
check("the page is linked from the samples index and the decks page", all("meeting-deck.html" in (ROOT / "showcase/samples" / f).read_text(encoding="utf-8") for f in ("index.html", "decks.html")))
print("\nall passed" if not fails else f"\n{fails} FAILED")
sys.exit(1 if fails else 0)
