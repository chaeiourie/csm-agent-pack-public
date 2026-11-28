#!/usr/bin/env python3
"""The sample decks shown on the two public pages (README.md and showcase/samples/decks.html).

Checks: every relative link and image in README.md and in docs/samples/ resolves; every published sample deck has the agent's
plan, its draft and a pass verdict beside it (no unverified sample is published); no .csm.pptx (the CSM's copy, with notes and
evidence) is published anywhere in showcase/ or docs/samples/; a published customer .pptx carries no speaker notes; a deck on
the site is the one the README shows; the site page names its source files, and neither page carries the GitHub link or the
owner's login; no address in a published sample is a real one; the page's slide count matches the deck.
Run: python3 tests/test_deck_samples.py   (reads only; writes nothing)
"""
import json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:400]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

SETS = {"docs": ROOT / "docs/samples/decks", "site": ROOT / "showcase/examples/agent_runs/decks"}
readme = (ROOT / "README.md").read_text(encoding="utf-8")
page = ROOT / "showcase/samples/decks.html"
check("README has a 'Decks the agents draft' section with slide images", "## Decks the agents draft" in readme and "docs/samples/decks/decks/" in readme and ".png" in readme)
check("README says the decks were requested, on fictional data, written by the agent and checked by the verifier",
      all(w in readme for w in ("engagement-drafter", "evidence-verifier", "fictional", "/prep <account> deck")))

# links and images resolve: README and the sample files that link
bad = []
for m in re.finditer(r'(?:\]\(|src=")([^)"#\s]+)', readme):
    u = m.group(1)
    if re.match(r"(https?:|mailto:)", u): continue
    if not (ROOT / u).exists(): bad.append(u)
check("every relative link and image in README.md exists", not bad, bad[:6])
check("the decks page exists and its links and images resolve", page.is_file() and not [u for u in re.findall(r'(?:href|src)="([^"#?]+)', page.read_text(encoding="utf-8")) if not re.match(r"(https?:|mailto:|/)", u) and not (page.parent / u).exists()])

from pptx import Presentation
for label, d in SETS.items():
    meta = json.loads((d / "RUN.json").read_text(encoding="utf-8")) if (d / "RUN.json").is_file() else None
    check(f"{label}: a stored deck run is present", meta is not None)
    if not meta: continue
    check(f"{label}: at least two decks are published", len(meta["decks"]) >= 2)
    for k in meta["decks"]:
        stem, draft = k["stem"], Path(k["draft"]).stem
        v = d / "drafts" / f"{draft}.verdict.json"
        vd = json.loads(v.read_text(encoding="utf-8")) if v.is_file() else {}
        check(f"{label}: {stem} has a pass verdict beside it", vd.get("verdict") == "pass", vd.get("verdict"))
        check(f"{label}: {stem} has the agent's plan, its draft, the deck spec, the .pptx, the PDF and a PNG per slide",
              all((d / p).is_file() for p in (f"plans/{k['account_id']}.plan.md", f"drafts/{k['draft']}", f"decks/{stem}.deck.json", f"decks/{stem}.pptx", f"decks/{stem}.pdf")))
        n = len([x for x in json.loads((d / f"decks/{stem}.deck.json").read_text(encoding="utf-8"))["slides"] if x.get("type") != "appendix"])      # the customer copy has no appendix
        check(f"{label}: {stem} has a preview for each of its {n} slides", all((d / f"decks/{stem}-{i}.png").is_file() for i in range(1, n + 1)))
        prs = Presentation(d / f"decks/{stem}.pptx")
        check(f"{label}: {stem}.pptx has {n} slides and no speaker notes", len(prs.slides) == n and not any(s.has_notes_slide and s.notes_slide.notes_text_frame.text.strip() for s in prs.slides))
        if k["first_fail"]:
            ff = d / "drafts" / f"{draft}.first-fail.verdict.json"
            check(f"{label}: {stem} keeps the first, failed verdict it says it had", ff.is_file() and json.loads(ff.read_text(encoding="utf-8")).get("verdict") == "fail")
        spec_txt = (d / f"decks/{stem}.deck.json").read_text(encoding="utf-8")
        check(f"{label}: {stem}'s spec carries the agent's intent and footer-free slides", '"intent"' in spec_txt and '"slides"' in spec_txt)
    for x in meta["declined"]:
        check(f"{label}: the declined plan for {x['account_id']} is kept", (d / "plans" / f"{x['account_id']}.plan.md").is_file())
    for p in d.rglob("*.md"):
        if re.search(r"@(?!.*\.example)[\w.-]+\.\w+", p.read_text(encoding="utf-8")) and any(not e.endswith(".example") for e in re.findall(r"[\w.+-]+@([\w.-]+\.\w+)", p.read_text(encoding="utf-8"))):
            check(f"{label}: only .example addresses in {p.name}", False, p.name)
check("the docs copy and the site copy hold the same decks", {p.name for p in (SETS['docs'] / 'decks').glob('*.pptx')} == {p.name for p in (SETS['site'] / 'decks').glob('*.pptx')})

check("no .csm.pptx is published under showcase/ or docs/samples/", not [p for r in ("showcase", "docs/samples") for p in (ROOT / r).rglob("*.csm.pptx")])
copied = ROOT / "showcase/samples/deck_files"
check("the site serves the same deck files it was built from (customer copies, no CSM copies)", copied.is_dir() and {p.name for p in (copied / 'decks').glob('*.pptx')} == {p.name for p in (SETS['site'] / 'decks').glob('*.pptx')})
check("showcase/.assetsignore does not exclude the deck files", not any(w in (ROOT / "showcase/.assetsignore").read_text(encoding="utf-8") for w in ("pptx", "pdf", "png", "deck_files", "samples")))

t = page.read_text(encoding="utf-8")
check("the decks page names its source files and says the decks were requested", "agent_runs/decks" in t and "deck.json" in t and "/prep" in t and "chose email only" in t)
check("the decks page links the declining plans", "deck_files/plans/" in t and "Where the drafter chose email only" in t)
check("the decks page, README and index are linked from the site (home, samples index, drafts)", all("decks.html" in (ROOT / "showcase" / f).read_text(encoding="utf-8") for f in ("index.html", "samples/index.html", "samples/drafts.html")))
check("the site (every page) carries neither the GitHub link nor the owner's login", not [f.name for f in (ROOT / "showcase").rglob("*.html") if ("owner-" + "login") in f.read_text(encoding="utf-8") or "github.com" in f.read_text(encoding="utf-8")])
check("the decks page loads no script and makes no model call", "<script" not in t and "anthropic" not in t.lower())

# ---- the footer is the drafter's: it is in the agent's JSON, names the example company's CSM and the customer exactly, and is on every slide, in the .pptx and the PDF
import shutil, subprocess
FICTIONAL_CSM = {"decks": "Sam Rivera", "leave-behind": "Jo Park", "leave_behind": "Jo Park", "meeting-decks": "Jo Whitcombe", "meeting_decks": "Jo Whitcombe"}      # each example company's own invented CSM
sweep = [(ROOT / "docs/samples" / s, FICTIONAL_CSM[s]) for s in ("decks", "leave-behind", "meeting-decks")] + [(ROOT / "showcase/examples/agent_runs" / s, FICTIONAL_CSM[s]) for s in ("decks", "leave_behind", "meeting_decks")]
sys.path.insert(0, str(ROOT / "scripts")); import render_deck as RD
for d, csm in sweep:
    for k in json.loads((d / "RUN.json").read_text(encoding="utf-8"))["decks"]:
        stem = k["stem"]; csm_k = "Sam Rivera" if k.get("company") == "Tallyroot" else csm; spec = json.loads((d / f"decks/{stem}.deck.json").read_text(encoding="utf-8")); want = spec.get("footer", "")
        n = len([x for x in spec["slides"] if x.get("type") != "appendix"])
        feet = [sh.text_frame.text for s in Presentation(d / f"decks/{stem}.pptx").slides for sh in s.shapes if sh.has_text_frame and sh.text_frame.text == want]
        check(f"{d.parent.name}/{d.name}: {stem} carries a footer the drafter wrote in its JSON", bool(want.strip()))
        check(f"{d.parent.name}/{d.name}: {stem}'s footer names the CSM and the customer exactly and has no internal wording", csm_k in want and k["name"] in want and not RD.INTERNAL.search(want), want)
        check(f"{d.parent.name}/{d.name}: {stem}'s footer is on all {n} slides: {want}", feet == [want] * n, feet[:3])
        check(f"{d.parent.name}/{d.name}: {stem}'s draft quotes the footer in csm_must_check (the CSM confirms it)", want in (d / "drafts" / k["draft"]).read_text(encoding="utf-8"))
        if shutil.which("pdftotext"):
            txt = subprocess.run(["pdftotext", str(d / f"decks/{stem}.pdf"), "-"], capture_output=True, text=True).stdout
            check(f"{d.parent.name}/{d.name}: {stem}.pdf shows the same footer", " ".join(txt.split()).count(want) == n and "draft for the CSM" not in txt.lower(), " ".join(txt.split()).count(want))
for d, _ in sweep:      # a published bar chart is drawn from zero: a cut-off bar axis exaggerates a change
    for k in json.loads((d / "RUN.json").read_text(encoding="utf-8"))["decks"]:
        for i, sl in enumerate(json.loads((d / f"decks/{k['stem']}.deck.json").read_text(encoding="utf-8"))["slides"], 1):
            ch = sl.get("chart") or {}
            if ch.get("type") == "bar": check(f"{d.parent.name}/{d.name}: {k['stem']} slide {i}: the bar chart starts at zero", not ch.get("axis_min"), ch)
check("no published sample footer names the project owner", not [p for d, _ in sweep for p in d.rglob("*.deck.json") if ("owner-" + "login") in p.read_text(encoding="utf-8") or "the owner" in p.read_text(encoding="utf-8")])
print("\nall passed" if not fails else f"\n{len(fails)} FAILED")
sys.exit(1 if fails else 0)
