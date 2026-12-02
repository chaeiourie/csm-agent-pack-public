#!/usr/bin/env python3
"""The customer deck must carry no speaker notes (case P21, check D24). Runs in a throwaway copy; never writes the repository."""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import draft_lib
from pptx import Presentation
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))

tmp = Path(tempfile.mkdtemp(prefix="decknotes-"))
try:
    for d in ("scripts", "config"): shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
    cyc = ROOT / "evals/runs/history_cycles/cycle3"; day = "2026-11-14"; stem = "001LR17300000DUMMY-activation-plan"
    (tmp / f"drafts/{day}").mkdir(parents=True); (tmp / f"decks/{day}").mkdir(parents=True)
    shutil.copy(cyc / "drafts/001LR17300000DUMMY.facts.json", tmp / f"drafts/{day}/")
    spec = tmp / f"decks/{day}/{stem}.deck.json"; shutil.copy(cyc / f"decks/{stem}.deck.json", spec)
    sp = json.loads(spec.read_text(encoding="utf-8"))      # a stored fixture may predate the drafter-written footer: give it a clean one naming the CSM and the customer
    import common; sp["footer"] = "Prepared by " + common.company()["csm"]["name"] + " for " + json.loads((tmp / f"drafts/{day}/001LR17300000DUMMY.facts.json").read_text(encoding="utf-8"))["account_name"]
    spec.write_text(json.dumps(sp), encoding="utf-8"); check("the fixture deck has notes and evidence", all(s.get("notes") and s.get("evidence") for s in sp["slides"]))
    r = subprocess.run([sys.executable, "scripts/render_deck.py", str(spec)], cwd=tmp, capture_output=True, text=True)
    check("render_deck.py succeeds and names both files", r.returncode == 0 and f"{stem}.pptx" in r.stdout and f"{stem}-INTERNAL.csm.pptx" in r.stdout and "customer copy" in r.stdout and "CSM copy" in r.stdout, r.stdout + r.stderr)
    cust, csm = spec.with_name(f"{stem}.pptx"), spec.with_name(f"{stem}-INTERNAL.csm.pptx")
    notes = lambda p: [(s.notes_slide.notes_text_frame.text if s.has_notes_slide else "") for s in Presentation(p).slides]
    texts = lambda p: " ".join(sh.text_frame.text for s in Presentation(p).slides for sh in s.shapes if sh.has_text_frame)
    check("the customer copy has no notes on any slide", len(notes(cust)) == len(sp["slides"]) and not any(n.strip() for n in notes(cust)))
    check("the customer copy has no Evidence text on its slides or notes", "Evidence:" not in texts(cust) and "Evidence:" not in " ".join(notes(cust)))
    check("the CSM copy has the notes and the Evidence line on every slide", all(n.strip() and "Evidence:" in n for n in notes(csm)))
    check("same slide count in both copies", len(Presentation(cust).slides) == len(Presentation(csm).slides) == len(sp["slides"]))
    check("D24 passes on the freshly rendered customer deck", draft_lib.deck_notes_check(cust)[0] == "ok")
    check("D24 does not accept the CSM copy as the customer copy", draft_lib.deck_notes_check(csm)[0] == "fail" and "D24 the customer deck carries speaker notes: re-render it with scripts/render_deck.py" in draft_lib.deck_notes_check(csm)[1])
    check("D24 is a warn when the customer deck is not rendered yet", draft_lib.deck_notes_check(tmp / "nope.pptx")[0] == "warn")
    shutil.copy(csm, cust)                                                   # a deck attached as the CSM copy
    st, why = draft_lib.deck_notes_check(cust); check("D24 fails a draft whose customer deck has notes", st == "fail" and why.startswith("D24 the customer deck carries speaker notes"), why)
    subprocess.run([sys.executable, "scripts/render_deck.py", str(spec)], cwd=tmp, capture_output=True, text=True)
    check("D24 passes again after re-rendering", draft_lib.deck_notes_check(cust)[0] == "ok")
finally: shutil.rmtree(tmp, ignore_errors=True)
print("all passed" if not fails else f"{fails} failed"); sys.exit(1 if fails else 0)
