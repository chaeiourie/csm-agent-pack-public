#!/usr/bin/env python3
"""WP7, deck delivery: decks are counted by kind, the board and weekly page say "<kind> deck ready" only for a deck the evidence-verifier passed,
a deck's PDF is offered beside its .pptx, the CSM's copy (<name>.csm.pptx) is never counted or linked, and the attended Canva flow places up to
12 pages and names every slide it did not place. Throwaway copies of the repository. Run: python3 tests/test_deck_delivery.py
"""
import json, re, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "playbooks", "schemas", "data/accounts", "data/metrics", "data/inbox", "signals", "evals/runs"):
    shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
(tmp / "state").mkdir()
for f in ("capabilities.json", "capabilities.md"): shutil.copy(ROOT / "state" / f, tmp / "state" / f)
def run(*a):
    r = subprocess.run([sys.executable, *a], cwd=tmp, capture_output=True, text=True); return r.returncode, r.stdout + r.stderr
day = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["today_override"]
AID = "A1"; dk = tmp / f"decks/{day}"; dr = tmp / f"drafts/{day}"; dk.mkdir(parents=True); dr.mkdir(parents=True)

def slides(n, appendix=0):
    return [{"type": "content", "heading": f"h{i}", "bullets": ["x"]} for i in range(n)] + [{"type": "appendix", "heading": "csm only"} for _ in range(appendix)]
def deck(slug, kind, n, appendix=0, pdf=False):
    spec = {"account_id": AID, "slides": slides(n, appendix)}
    if kind: spec["kind"] = kind
    (dk / f"{AID}-{slug}.deck.json").write_text(json.dumps(spec), encoding="utf-8"); (dk / f"{AID}-{slug}.pptx").write_bytes(b"PK customer")
    (dk / f"{AID}-{slug}.csm.pptx").write_bytes(b"PK csm")
    if pdf: (dk / f"{AID}-{slug}.pdf").write_bytes(b"%PDF")
def note(slug, verdict):
    """An internal note naming the deck, with a verdict file; verdict None = no verdict file."""
    p = dr / f"{AID}-{slug}.md"; p.write_text('```json\n' + json.dumps({"kind": "internal_note", "deck": f"decks/{day}/{AID}-{slug}.deck.json"}) + '\n```\n---\nbody\n', encoding="utf-8")
    if verdict:
        sys.path.insert(0, str(tmp / "scripts")); import draft_lib
        (dr / f"{AID}-{slug}.verdict.json").write_text(json.dumps({"verdict": verdict, "draft": f"drafts/{day}/{p.name}", "draft_sha256": draft_lib.sha(p)}), encoding="utf-8")
        sys.path.pop(0)
    return p

deck("review", "review", 10, appendix=2, pdf=True); note("review", "pass")
deck("meeting", "meeting", 6); note("meeting", "fail")
deck("engage", None, 3); note("engage", None)

code = f"""
import sys, json; sys.path.insert(0, 'scripts'); import plain
print(json.dumps(plain.decks_for({day!r}, {AID!r})))
"""
r = subprocess.run([sys.executable, "-c", code], cwd=tmp, capture_output=True, text=True)
ds = {d["kind"]: d for d in json.loads(r.stdout)} if r.returncode == 0 else {}
check("decks_for: three decks, the CSM copies are never listed", len(ds) == 3 and not any(".csm." in d["pptx"] for d in ds.values()), r.stdout + r.stderr)
rv = ds.get("review", {})
check("a verified review deck says 'Review deck ready', has its numbered slide count (appendix not counted) and its PDF", rv.get("label") == "Review deck ready" and rv.get("ready") and rv.get("slides") == 10 and rv.get("pdf", "").endswith("-review.pdf"), str(rv))
check("a deck that failed the check is never 'ready'", ds.get("meeting", {}).get("ready") is False and ds["meeting"]["label"] == "Meeting deck: failed check", str(ds.get("meeting")))
check("a deck with no verdict is 'not checked yet', and a spec with no kind is an engagement deck", ds.get("engagement", {}).get("label") == "Deck: not checked yet" and ds["engagement"]["pdf"] is None, str(ds.get("engagement")))
p = dr / f"{AID}-review.md"; p.write_text(p.read_text(encoding="utf-8") + "\nedited after the check\n", encoding="utf-8")
r = subprocess.run([sys.executable, "-c", code], cwd=tmp, capture_output=True, text=True)
check("a note edited after its check no longer shows its deck as ready", {d["kind"]: d for d in json.loads(r.stdout)}["review"]["label"] == "Review deck: not checked yet", r.stdout)
note("review", "pass")

rc, out = run("scripts/deliver.py")
check("deliver.py counts decks by kind, how many passed and how many have a PDF; the CSM copies are not counted",
      rc == 0 and "(3 decks: 1 engagement, 1 review, 1 meeting)" in out and "1 of 3 passed the evidence check; 1 with a PDF" in out and "no deck is sent" in out, out)
dj = json.loads((tmp / f"state/delivery/{day}.json").read_text(encoding="utf-8"))["counts"]
check("state/delivery carries the same counts", dj["decks"] == 3 and dj["decks_by_kind"] == {"engagement": 1, "review": 1, "meeting": 1, "leave_behind": 0} and dj["decks_pdf"] == 1 and dj["decks_checked"] == 1, str(dj))
sys.path.insert(0, str(tmp / "scripts"))

# the board and the weekly page show the review deck as ready, with its PDF; the CSM copy is never linked
sd = ROOT / "scripts"; txt = (sd / "build_board.py").read_text(encoding="utf-8")
check("the board shows each deck's own label, slide count and PDF link, and says it is held, never sent", "k.label" in txt and "k.slides" in txt and "k.pdf" in txt and "Held for you: never sent" in txt and ".csm." not in txt)
check("the weekly page links each deck by its label", 'e(k["label"])' in (sd / "weekly_page.py").read_text(encoding="utf-8"))

# the attended Canva flow: up to 12 pages, names what it did not place, never the appendix or notes
prep = (ROOT / ".claude/commands/prep.md").read_text(encoding="utf-8"); i = prep.index("## deck mode")
flow = prep[i:]
check("the Canva flow covers review decks, places up to 12 pages and names every slide it did not place", "up to 12 pages" in flow and "name each slide that was not placed" in flow and "review (8 to 12" in flow, flow[:300])
check("the Canva flow never places the appendix or invents a page, and stays attended", "appendix" in flow and "never invent a page" in flow and "Never in a scheduled run" in flow)
check("the scribe's digest names a deck's kind and PDF without any Canva call", "pdf_exists" in (sd / "scribe.py").read_text(encoding="utf-8") and "mcp__Canva" not in (sd / "scribe.py").read_text(encoding="utf-8"))
print(f"\n{len(fails)} failing" if fails else "\nall passed"); sys.exit(1 if fails else 0)
