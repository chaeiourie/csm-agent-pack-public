#!/usr/bin/env python3
"""Lay out again, from the footer the drafter wrote, sample decks whose verifier pass cannot be re-run in this repository.

Usage: python3 relayout_samples.py --set <agent_runs set> --docs <docs/samples set> --stem <deck stem> ... [--from <working copy> --date <run date>]

Some published samples were drafted on example-company data that is not in this repository (or on run state that no longer matches), so the
evidence-verifier cannot be run on them again here. Their footer is still written by the engagement-drafter (in the deck JSON, quoted in the draft's
csm_must_check); this script only copies that JSON and draft into both sample folders, lays the customer .pptx out again with the footer exactly as
written (scripts/render_deck.py's render(), which has no fallback), and makes the PDF and PNG previews. It writes no word, refuses a deck with no
footer, refuses if a body word changed, and keeps the earlier verdict untouched: the verdict is the one the verifier gave the earlier version,
and the sample pages say so. A .csm.pptx is never written.
"""
import argparse, json, shutil, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import render_deck as R
ap = argparse.ArgumentParser(); ap.add_argument("--set", required=True); ap.add_argument("--docs", required=True); ap.add_argument("--stem", nargs="+", required=True)
ap.add_argument("--from", dest="src"); ap.add_argument("--date")
a = ap.parse_args()
dests = [ROOT / "showcase/examples/agent_runs" / a.set, ROOT / "docs/samples" / a.docs]
meta = json.loads((dests[0] / "RUN.json").read_text(encoding="utf-8"))
body = lambda spec: [R.slide_texts(s) for s in spec["slides"]]
for k in meta["decks"]:
    stem = k["stem"]
    if stem not in a.stem: continue
    pub = dests[0] / "decks" / f"{stem}.deck.json"; old = json.loads(pub.read_text(encoding="utf-8"))
    if a.src:
        new_p = Path(a.src) / "decks" / a.date / f"{stem}.deck.json"; draft_src = Path(a.src) / "drafts" / a.date / k["draft"]
    else: new_p = pub; draft_src = dests[0] / "drafts" / k["draft"]
    spec = json.loads(new_p.read_text(encoding="utf-8"))
    if not str(spec.get("footer") or "").strip(): sys.exit(f"{stem}: the deck has no footer; the drafter writes it, no script does")
    if body(spec) != body(old): sys.exit(f"{stem}: a body word differs from the published deck; only the footer may change")
    if spec["footer"] not in draft_src.read_text(encoding="utf-8"): sys.exit(f"{stem}: the draft's csm_must_check does not quote the footer")
    for d in dests:
        if new_p != d / "decks" / pub.name: shutil.copy(new_p, d / "decks" / pub.name)
        if draft_src != d / "drafts" / draft_src.name: shutil.copy(draft_src, d / "drafts" / k["draft"])
    pptx = dests[0] / "decks" / f"{stem}.pptx"
    R.render(spec, pptx, theme=R.load_theme()[0], notes=False)
    subprocess.run([sys.executable, str(ROOT / "scripts/deck_previews.py"), str(pptx), str(dests[0] / "decks")], check=True)
    for f in [pptx] + list((dests[0] / "decks").glob(stem + ".pdf")) + list((dests[0] / "decks").glob(stem + "-*.png")): shutil.copy(f, dests[1] / "decks" / f.name)
    print(f"{stem}: laid out with the drafter's footer: {spec['footer']}")
assert not list(dests[0].rglob("*.csm.pptx")) and not list(dests[1].rglob("*.csm.pptx"))
