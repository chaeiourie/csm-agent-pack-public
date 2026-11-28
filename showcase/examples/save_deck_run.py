#!/usr/bin/env python3
"""Keep the sample decks the engagement-drafter wrote, with what stands behind them, so the README and the site can show them.

Usage: python3 save_deck_run.py <run date> --requested <account id> ... --declined <account id> ... [--first-fail <draft stem>=<verdict json> ...]
       [--from <folder>] [--name <set>]
--from reads drafts/, decks/ and data/accounts/ of another copy of the pack (a throwaway set up for an example company) instead of this
one; --name keeps the set under agent_runs/<set>/ and docs/samples/<set with hyphens>/ (default "decks"), so a second set (the meeting
deck, built on an example company) is stored beside the first without replacing it. Each kept deck records its kind, purpose and company.

Run from the pack root after the daily-scan steps on the demo (profile "dummy"): the engagement-drafter wrote
drafts/<date>/ and decks/<date>/, scripts/render_deck.py laid the decks out, the evidence-verifier passed them.
For every deck whose draft has a pass verdict this keeps the customer copy only (.pptx, a PDF and PNG previews made by
scripts/deck_previews.py, plus the deck spec), the draft, the plan and the verdict. It never keeps a .csm.pptx (the CSM's
copy, with notes and evidence). Plans of the accounts where the drafter chose email only (--declined) are kept too.
Writes the same set to showcase/examples/agent_runs/decks/ (what showcase/build.py reads) and docs/samples/decks/ (the README's copy).
Nothing here writes or edits words: every file is copied as the agent or script made it.
"""
import argparse, json, re, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ap = argparse.ArgumentParser()
ap.add_argument("date"); ap.add_argument("--requested", nargs="*", default=[]); ap.add_argument("--declined", nargs="*", default=[])
ap.add_argument("--first-fail", nargs="*", default=[], help="<draft stem>=<verdict json of the first, failed check>")
ap.add_argument("--from", dest="src", default=None, help="another copy of the pack to read from (default: this one)")
ap.add_argument("--name", default="decks", help="the set's name (default: decks)")
a = ap.parse_args()
SRC = Path(a.src).resolve() if a.src else ROOT
drafts, decks = SRC / "drafts" / a.date, SRC / "decks" / a.date
firsts = dict(x.split("=", 1) for x in a.first_fail)
dests = [ROOT / "showcase/examples/agent_runs" / a.name, ROOT / "docs/samples" / a.name.replace("_", "-")]
company = json.loads((SRC / "config/company.json").read_text(encoding="utf-8")).get("company")
company = company.get("name") if isinstance(company, dict) else company
for d in dests:
    if d.exists(): shutil.rmtree(d)
    for sub in ("decks", "drafts", "plans"): (d / sub).mkdir(parents=True)
kept = []
name = lambda acc: json.loads((SRC / "data/accounts" / f"{acc}.json").read_text(encoding="utf-8"))["name"]
for deck in sorted(decks.glob("*.deck.json")):
    stem = deck.name[:-len(".deck.json")]
    draft = None
    for p in sorted(drafts.glob("*.md")):
        if p.name.endswith((".plan.md", ".prep.md")): continue
        m = re.match(r"^```json\s*(\{.*?\})\s*```", p.read_text(encoding="utf-8"), re.S)
        if m and (json.loads(m.group(1)).get("deck") or "").endswith(deck.name): draft = p
    if not draft: sys.exit(f"no draft points at {deck.name}")
    verdict = drafts / (draft.stem + ".verdict.json")
    v = json.loads(verdict.read_text(encoding="utf-8")) if verdict.is_file() else {}
    if v.get("verdict") != "pass": sys.exit(f"{draft.name}: no pass verdict (found {v.get('verdict')!r}); a deck is published only when the verifier passed it")
    spec = json.loads(deck.read_text(encoding="utf-8")); acc = spec["account_id"]
    for d in dests:
        shutil.copy(deck, d / "decks" / deck.name)
        shutil.copy(decks / (stem + ".pptx"), d / "decks" / (stem + ".pptx"))
        shutil.copy(draft, d / "drafts" / draft.name)
        shutil.copy(verdict, d / "drafts" / verdict.name)
        if draft.stem in firsts: shutil.copy(firsts[draft.stem], d / "drafts" / f"{draft.stem}.first-fail.verdict.json")
        shutil.copy(drafts / f"{acc}.plan.md", d / "plans" / f"{acc}.plan.md")
    subprocess.run([sys.executable, str(ROOT / "scripts/deck_previews.py"), str(decks / (stem + ".pptx")), str(dests[0] / "decks")], check=True)
    for f in dests[0].joinpath("decks").glob(stem + ".pdf"): shutil.copy(f, dests[1] / "decks" / f.name)
    for f in dests[0].joinpath("decks").glob(stem + "-*.png"): shutil.copy(f, dests[1] / "decks" / f.name)
    kept.append({"stem": stem, "account_id": acc, "draft": draft.name, "name": name(acc), "requested": acc in a.requested, "first_fail": draft.stem in firsts,
                 "kind": spec.get("kind") or "engagement", "purpose": spec.get("purpose"), "company": company})
for acc in a.declined:
    for d in dests: shutil.copy(drafts / f"{acc}.plan.md", d / "plans" / f"{acc}.plan.md")
meta = {"run_date": a.date, "decks": kept, "declined": [{"account_id": x, "name": name(x)} for x in a.declined]}
for d in dests: (d / "RUN.json").write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")
for d in dests: assert not list(d.rglob("*.csm.pptx"))
print(f"kept {len(kept)} deck(s) and {len(a.declined)} declined plan(s) in", ", ".join(str(d.relative_to(ROOT)) for d in dests))
