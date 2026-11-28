#!/usr/bin/env python3
"""Re-lay-out the published sample decks with the footer the renderer now sets: "Prepared by <CSM name> for <customer company name>".

Usage: python3 refooter_samples.py --csm "<the example company's CSM>" --set <agent_runs set> --docs <docs/samples set>
       e.g. --csm "Sam Rivera" --set decks --docs decks   (Tallyroot's demo CSM; Streamwell's is Jo Park, Marrowlake's Jo Whitcombe)

The footer is layout, not agent-written text, so this is not a redraft: the agent's deck JSON keeps every word it wrote, minus the old
"footer" key the renderer no longer accepts. The customer .pptx is laid out again from that JSON (scripts/render_deck.py's render() with
the footer from footer_text), then the PDF and PNG previews come from scripts/deck_previews.py. Nothing else changes: the draft, the
plan and the verdicts are left as the agent and verifier made them. A .csm.pptx is never written or kept.
It refuses to run if a body word of any slide would differ between the old and the new file.
"""
import argparse, json, shutil, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import render_deck as R
from pptx import Presentation

ap = argparse.ArgumentParser(); ap.add_argument("--csm", required=True); ap.add_argument("--set", required=True); ap.add_argument("--docs", required=True)
a = ap.parse_args()
dests = [ROOT / "showcase/examples/agent_runs" / a.set, ROOT / "docs/samples" / a.docs]
run = json.loads((dests[0] / "RUN.json").read_text(encoding="utf-8")) if (dests[0] / "RUN.json").is_file() else json.loads((dests[1] / "RUN.json").read_text(encoding="utf-8"))
names = {d["stem"]: d["name"] for d in run["decks"]}
def texts(p): return [sh.text_frame.text for s in Presentation(p).slides for sh in s.shapes if sh.has_text_frame and sh.text_frame.text.strip()]
for stem, cust in names.items():
    spec_path = dests[0] / "decks" / f"{stem}.deck.json"; spec = json.loads(spec_path.read_text(encoding="utf-8")); old = dests[0] / "decks" / f"{stem}.pptx"
    before = texts(old); spec.pop("footer", None)
    foot, why = R.footer_text(spec, {"account_name": cust}, {"csm": {"name": a.csm}})
    if foot is None: sys.exit("; ".join(why))
    for d in dests: (d / "decks" / f"{stem}.deck.json").write_text(json.dumps(spec, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    R.render(spec, old, theme=R.load_theme()[0], notes=False, footer=foot)
    after = texts(old)
    body = lambda t, f: [x for x in t if x != f and not (x.split(" / ")[0].isdigit() and " / " in x)]
    old_foot = {x for x in before if x.startswith("Prepared")}
    if body(before, "") and sorted(x for x in before if x not in old_foot and " / " not in x) != sorted(x for x in after if x != foot and " / " not in x):
        sys.exit(f"{stem}: a body word would change; refusing")
    subprocess.run([sys.executable, str(ROOT / "scripts/deck_previews.py"), str(old), str(dests[0] / "decks")], check=True)
    for f in [old] + list((dests[0] / "decks").glob(stem + ".pdf")) + list((dests[0] / "decks").glob(stem + "-*.png")): shutil.copy(f, dests[1] / "decks" / f.name)
    print(f"{stem}: {foot}")
assert not list(dests[0].rglob("*.csm.pptx")) and not list(dests[1].rglob("*.csm.pptx"))
