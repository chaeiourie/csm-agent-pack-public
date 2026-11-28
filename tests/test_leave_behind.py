#!/usr/bin/env python3
"""Leave-behind decks (WP8): the leave-behind skill, /prep <account> leave-behind, the drafter's own section and the renderer's readable-alone rules.

Checks: the skill, the command, /prep and the drafter agree; a leave-behind is three to six slides, opens with a title slide, every other slide has
body text, nothing points at notes or a presenter, a meeting is retold only with recap_source "csm" (refused otherwise, and recap_source is refused on other
kinds); K1 carries the same rules; the renderer makes the PDF on its own for this kind; no script reads the skill (no template); the published sample,
if any, has the agent's plan, a pass verdict and no CSM copy.
Reads files and runs the renderer's checks in memory (and one render in a temporary folder); writes nothing in the repository.
Run: python3 tests/test_leave_behind.py
"""
import json, re, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import render_deck as R, deck_checks as K
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{str(detail)[:400]}]"))

skill = (ROOT / ".claude/skills/leave-behind/SKILL.md").read_text(encoding="utf-8")
cmd = (ROOT / ".claude/commands/leave-behind.md").read_text(encoding="utf-8")
prep = (ROOT / ".claude/commands/prep.md").read_text(encoding="utf-8")
drafter = (ROOT / ".claude/agents/engagement-drafter.md").read_text(encoding="utf-8")

import render_deck as _RD
check("the skill tells the drafter the renderer's own shape words, so a pattern name is never put in the deck's shape field",
      all(f"`{w}`" in skill for w in _RD.SHAPES) and "must be one of the renderer's seven words" in skill, sorted(_RD.SHAPES))
check("the skill says kind leave_behind, three to six slides, a PDF, nothing sent, the CSM sends it", all(w in skill for w in ('"kind": "leave_behind"', "Three to six slides", "PDF", "Nothing schedules one and nothing sends one", "the CSM sends the PDF themselves")))
check("the skill tells the drafter there is no record of meetings and names recap_source", "does not invent a meeting" in skill and '"recap_source": "csm"' in skill and "we discussed" in skill)
check("the skill keeps commercial wording, status wording and competitor claims out", "No price, discount, contract term, renewal date, roadmap date" in skill and "no status, health score or risk wording" in skill and "competitor" in skill)
check("the skill separates a leave-behind from a meeting deck and a review deck", "not a meeting deck" in skill and "review deck" in skill)
check("the skill has one worked example and says it is guidance (D27)", skill.count("Worked example") == 1 and "D27" in skill)
check("the command calls the engagement-drafter and the evidence-verifier and no new agent", "**engagement-drafter** agent" in cmd and "**evidence-verifier** agent" in cmd and not [a for a in re.findall(r"\*\*([a-z]+(?:-[a-z]+)+)\*\* agent", cmd) if a not in ("engagement-drafter", "evidence-verifier")])
check("the command renders, verifies, never sends and keeps the CSM copy out", "render_deck.py" in cmd and "nothing is sent" in cmd and ".csm.pptx" in cmd and "never goes to the customer" in cmd)
check("the command passes the CSM's account of a meeting unchanged and says it is the only source", "covered:" in cmd and "the CSM's account of the meeting" in cmd and "only source" in cmd)
check("/prep routes leave-behind to the command and keeps its other procedures", ".claude/commands/leave-behind.md" in prep and all(w in prep for w in ("account-prep.md", "qbr-prep.md", "meeting-deck.md", "## deck mode (attended")))
check("/prep deck mode places a leave-behind in Canva too", "leave-behind (3 to 6)" in prep)
check("the drafter has a marked leave-behind section, apart from the others, and reads the skill", "# Leave-behind deck (requested with /prep <account> leave-behind)" in drafter and "leave-behind section: WP8" in drafter and "leave-behind for a requested leave-behind deck" in drafter)
sec = drafter.split("# Leave-behind deck (requested", 1)[1].split("\n# ", 1)[0]
proc = skill.split("## Drafter procedure", 1)[1]
check("the drafter points at the skill's procedure, which keeps it unsent, the plan's four parts, no invented meeting and no commercial wording", "Drafter procedure" in sec and "Never send" in proc and "D26" in proc and "recap_source" in proc and "no price" in proc.lower() and "no record of meetings" in proc)
check("the section does not let the request force a deck", "decline in the plan" in sec)
check("D27b also guards the leave-behind skill's example", "leave-behind" in (ROOT / "scripts/draft_lib.py").read_text(encoding="utf-8"))
loaders = [p.name for p in (ROOT / "scripts").glob("*.py") if ".claude/skills/leave-behind" in p.read_text(encoding="utf-8") and p.name not in ("package_plugin.py", "draft_lib.py")]
check("no script writes from the skill (it is guidance for the agent, not a template)", not loaders, loaders)

# the renderer's rules
# these fixtures have no fact sheet, so the footer's customer name (set by code from the sheet) is not what they test: the footer rules are in test_render_deck_kinds.py and test_deck_checks.py
nofoot = lambda ps: [x for x in ps if "customer's company name is not available" not in x]
import common; CSM = common.company()["csm"]["name"]
def deck(n=4, texts=None, recap=None, kind="leave_behind", **over):
    sl = [{"type": "title", "heading": "Where the Acme rollout stands and what could come next", "subtitle": "Prepared on 27 November", "evidence": []}]
    sl += [{"heading": (texts or {}).get(i, "Two steps would make the reports easier to use"), "bullets": ["Ask your admin to open the shared reports", "Try one report with the whole team"], "evidence": []} for i in range(n - 1)]
    d = {"account_id": "ACC-1", "kind": kind, "footer": "Prepared by " + CSM + " for the Acme team", "intent": "Leave the customer a summary they can read alone", "shape": "Prepare", "slides": sl}
    if recap: d["recap_source"] = recap
    d.update(over); return d
pr = lambda d: nofoot(R.problems(d))
check("a clean four-slide leave-behind passes", pr(deck()) == [], pr(deck()))
check("three and six slides pass; two and seven are refused", pr(deck(3)) == [] and pr(deck(6)) == [] and any("3 to 6" in p for p in pr(deck(2))) and any("3 to 6" in p for p in pr(deck(7))))
check("a leave-behind has no appendix slide", any("no appendix" in p for p in pr(deck(slides=deck()["slides"] + [{"type": "appendix", "heading": "Open risks for the CSM", "bullets": ["x"], "evidence": []}]))))
nt = deck(); nt["slides"][0] = {"heading": "Where the Acme rollout stands now", "bullets": ["One"], "evidence": []}
check("a leave-behind must open with a title slide", any("opens with a title slide" in p for p in pr(nt)), pr(nt))
hd = deck(); hd["slides"][2] = {"heading": "Two steps would make the reports easier", "evidence": []}
check("a slide with only a heading is refused (it needs a presenter)", any("slide 3" in p and "body text" in p for p in pr(hd)), pr(hd))
tb = deck(); tb["slides"][2] = {"type": "table", "heading": "Where each report stands today", "table": {"columns": ["Report", "State"], "rows": [["Usage", "not available"]]}, "evidence": []}
check("a table, tiles or a chart count as body", pr(tb) == [], pr(tb))
for w in ("See the notes for the detail", "As I said earlier we will begin", "Let me walk you through the figures", "I will talk about this"):
    check(f"presenter wording is refused: {w}", any("no presenter" in p for p in pr(deck(texts={0: w}))), w)
check("presenter wording in the footer is refused too, so it cannot get in through the footer", any("no presenter" in p for p in pr(deck(footer="Prepared by " + CSM + " for Acme, see the notes"))))
for w in ("We discussed the reports on our call", "You told us the rollout slipped", "As discussed, the next step is a session", "We agreed two steps today", "Following today's meeting here are the steps"):
    check(f"retelling a meeting without recap_source is refused: {w}", any("retell a meeting" in p for p in pr(deck(texts={0: w}))), w)
    check(f"the same words pass when the CSM supplied the account: {w}", pr(deck(texts={0: w}, recap="csm")) == [], pr(deck(texts={0: w}, recap="csm")))
check("a plain proposal is not retelling a meeting", pr(deck(texts={0: "We suggest a working session next week"})) == [])
check("recap_source must be csm", any('"csm"' in p for p in pr(deck(recap="agent"))))
check("recap_source is refused on any other kind", all(any("recap_source is for a leave-behind" in p for p in pr(deck(kind=k, n=n, recap="csm"))) for k, n in (("engagement", 3), ("meeting", 5), ("review", 8))))
check("K1 carries the leave-behind rules and passes a clean deck", [r for r in K.run(deck(), None) if r[0] == "K1"][0][1] == "ok" and [r for r in K.run(deck(texts={0: "We discussed this on our call"}), None) if r[0] == "K1"][0][1] == "fail")
check("K5 still refuses commercial wording in a leave-behind", [r for r in K.run(deck(texts={0: "A discount applies to the price"}), None) if r[0] == "K5"][0][1] == "fail")

# one render in a temporary folder: the PDF is made without asking, and the customer copy has no notes
import shutil
fx = Path(tempfile.mkdtemp()); sys.path.pop(0)
try:
    d = deck(); d["slides"][1]["notes"] = "CSM only: do not raise the open ticket"
    for s in d["slides"]: s.setdefault("evidence", [])
    spec = fx / "decks/2026-11-27/ACC-1-leave-behind.deck.json"; spec.parent.mkdir(parents=True); spec.write_text(json.dumps(d), encoding="utf-8")
    check("the renderer's main makes the PDF for a leave-behind without --pdf", 'want_pdf or kind_of(spec) == "leave_behind"' in (ROOT / "scripts/render_deck.py").read_text(encoding="utf-8"))
    from pptx import Presentation
    R.render(d, fx / "x.pptx", theme=R.load_theme()[0], notes=False, footer="Prepared by Sam Rivera for Acme Foods")
    check("the customer copy has no speaker notes", not any(s.has_notes_slide and s.notes_slide.notes_text_frame.text.strip() for s in Presentation(fx / "x.pptx").slides))
finally: shutil.rmtree(fx, ignore_errors=True)

# the published sample (when there is one): the agent's plan, a pass verdict, the PDF, no CSM copy
S = ROOT / "docs/samples/leave-behind"; W = ROOT / "showcase/examples/agent_runs/leave_behind"
if (S / "RUN.json").is_file():
    meta = json.loads((S / "RUN.json").read_text(encoding="utf-8"))
    check("the docs and site copies hold the same sample set", {p.name for p in S.rglob("*") if p.is_file()} == {p.name for p in W.rglob("*") if p.is_file()})
    for d in meta["decks"]:
        stem = d["stem"]; spec = json.loads((S / f"decks/{stem}.deck.json").read_text(encoding="utf-8"))
        check(f"{stem}: a leave-behind valid under the renderer, a PDF and one preview per slide", spec["kind"] == "leave_behind" and [x for x in nofoot(R.problems(spec)) if "CSM's name exactly" not in x] == [] and (S / f"decks/{stem}.pdf").is_file() and all((S / f"decks/{stem}-{i}.png").is_file() for i in range(1, len(spec["slides"]) + 1)), nofoot(R.problems(spec)))
        v = json.loads((S / f"drafts/{Path(d['draft']).stem}.verdict.json").read_text(encoding="utf-8"))
        check(f"{stem}: a pass verdict and the agent's plan with D26's four parts", v["verdict"] == "pass" and all(h in (S / f"plans/{d['account_id']}.plan.md").read_text(encoding="utf-8") for h in ("Playbook suggestion", "My read of the account", "Sources weighed", "Decision:")))
    check("no .csm.pptx is published for the leave-behind", not list(S.rglob("*.csm.pptx")) and not list(W.rglob("*.csm.pptx")) and not list((ROOT / "showcase/samples/leave_behind_files").rglob("*.csm.pptx")))
    page = (ROOT / "showcase/samples/leave-behind.html").read_text(encoding="utf-8"); readme = (ROOT / "README.md").read_text(encoding="utf-8")
    check("the site page shows the first fail, links its files, and carries neither the GitHub link nor the owner's login", "First check: fail" in page and "leave_behind_files/decks/" in page and "github.com" not in page and ("owner-" + "login") not in page and "<script" not in page)
    check("the README shows the leave-behind and every file it links exists", "## A leave-behind the agent drafts" in readme and all((ROOT / u).exists() for u in re.findall(r"\]\((docs/samples/leave-behind/[^)]+)\)", readme)))
    check("the site serves the same files, customer copy only", {p.name for p in (ROOT / "showcase/samples/leave_behind_files/decks").glob("*.pptx")} == {p.name for p in (S / "decks").glob("*.pptx")})
    check("the page is linked from the samples index and the decks page", all("leave-behind.html" in (ROOT / "showcase/samples" / f).read_text(encoding="utf-8") for f in ("index.html", "decks.html")))
print("\nall passed" if not fails else f"\n{fails} FAILED")
sys.exit(1 if fails else 0)
