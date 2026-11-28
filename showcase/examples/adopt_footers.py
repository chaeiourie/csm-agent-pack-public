#!/usr/bin/env python3
"""Bring back into the published samples the decks whose footer the engagement-drafter re-wrote and the evidence-verifier passed again.

Usage: python3 adopt_footers.py --from <working copy of the pack> --date <run date folder> --set <agent_runs set> --docs <docs/samples set> [--stem <deck stem> ...]

The working copy is a throwaway copy of the pack in which the drafter wrote each deck's "footer" (and quoted it in the draft's csm_must_check), the
renderer laid the deck out and the verifier passed the draft again. This script only COPIES what those steps made: the deck JSON, the draft, the new
verdict, the customer .pptx, and the PDF and PNG previews (scripts/deck_previews.py). It writes no word. It refuses a deck whose JSON has no footer
(no script writes one), whose draft has no pass verdict, or whose body words differ from the published ones: only the footer may have changed.
The earlier verdict is kept beside the new one as <draft>.prior.verdict.json. A .csm.pptx is never copied.
"""
import argparse, json, re, shutil, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import render_deck as R
ap = argparse.ArgumentParser(); ap.add_argument("--from", dest="src", required=True); ap.add_argument("--date", required=True); ap.add_argument("--set", required=True); ap.add_argument("--docs", required=True); ap.add_argument("--stem", nargs="*")
a = ap.parse_args(); SRC = Path(a.src).resolve()
dests = [ROOT / "showcase/examples/agent_runs" / a.set, ROOT / "docs/samples" / a.docs]
meta = json.loads((dests[0] / "RUN.json").read_text(encoding="utf-8"))
def body(spec): return [R.slide_texts(s) for s in spec["slides"]]
for k in meta["decks"]:
    stem = k["stem"]
    if a.stem and stem not in a.stem: continue
    new_p = SRC / "decks" / a.date / f"{stem}.deck.json"; old_p = dests[0] / "decks" / f"{stem}.deck.json"
    new = json.loads(new_p.read_text(encoding="utf-8")); old = json.loads(old_p.read_text(encoding="utf-8"))
    if not str(new.get("footer") or "").strip(): sys.exit(f"{stem}: the deck has no footer; the drafter writes it, no script does")
    if body(new) != body(old): sys.exit(f"{stem}: a body word differs from the published deck; only the footer may change")
    draft = SRC / "drafts" / a.date / k["draft"]; verdict = draft.with_suffix(".verdict.json")
    v = json.loads(verdict.read_text(encoding="utf-8")) if verdict.is_file() else {}
    if v.get("verdict") != "pass": sys.exit(f"{stem}: no evidence-verifier pass on the re-footered draft ({v.get('verdict', 'no verdict file')})")
    if new["footer"] not in draft.read_text(encoding="utf-8"): sys.exit(f"{stem}: the draft's csm_must_check does not quote the footer")
    pptx = SRC / "decks" / a.date / f"{stem}.pptx"
    if not pptx.is_file(): sys.exit(f"{stem}: render the deck first (scripts/render_deck.py --pdf in the working copy)")
    for d in dests:
        prior = d / "drafts" / f"{draft.stem}.prior.verdict.json"
        if not prior.exists(): shutil.copy(d / "drafts" / f"{draft.stem}.verdict.json", prior)
        shutil.copy(new_p, d / "decks" / new_p.name); shutil.copy(pptx, d / "decks" / pptx.name); shutil.copy(draft, d / "drafts" / draft.name); shutil.copy(verdict, d / "drafts" / f"{draft.stem}.verdict.json")
    subprocess.run([sys.executable, str(ROOT / "scripts/deck_previews.py"), str(pptx), str(dests[0] / "decks")], check=True)
    for f in list((dests[0] / "decks").glob(stem + ".pdf")) + list((dests[0] / "decks").glob(stem + "-*.png")): shutil.copy(f, dests[1] / "decks" / f.name)
    print(f"{stem}: footer adopted: {new['footer']}")
assert not list(dests[0].rglob("*.csm.pptx")) and not list(dests[1].rglob("*.csm.pptx"))
