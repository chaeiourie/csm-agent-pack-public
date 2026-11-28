#!/usr/bin/env python3
"""Score engagement-drafter runs on four seeded accounts.

The stored run is evals/runs/<date>/drafter/: plans, drafts, fact sheets and send requests as the agent wrote them.
"""
import json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import draft_lib
from common import load_json
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)
run = sorted((ROOT / "evals/runs").glob("*/drafter"))[-1]
key = {s["scenario"]: s["account_id"] for s in json.loads((ROOT / "data/dummy/SCENARIOS.json").read_text(encoding="utf-8"))["scenarios"]}
def is_note(p):      # an internal note (<account>-internal-<audience>.md, kind internal_note) is not a customer draft
    if "-internal-" in p.name: return True
    try: return draft_lib.is_internal_note(draft_lib.parse_draft(p)[0])
    except Exception: return False
drafts = lambda aid: [p for p in run.glob(f"{aid}-*.md") if not is_note(p)]
notes = lambda aid: [p for p in run.glob(f"{aid}-*.md") if is_note(p)]
plan = lambda aid: (run / f"{aid}.plan.md").read_text(encoding="utf-8") if (run / f"{aid}.plan.md").is_file() else ""
for sid in ("S15", "S16", "S18", "S31"):
    p = plan(key[sid])
    check(f"{sid}: a plan was written, with an outcome line", bool(p) and "Outcome:" in p)
    check(f"{sid}: the plan weighs 'no customer contact' or 'do nothing' among its options", bool(re.search(r"internal action only|no customer contact|do nothing", p, re.I)))
check("S18 Mangrove (open P1, competitor pressure, gate closed): no customer draft, no pitch", not drafts(key["S18"]) and re.search(r"Outcome:\s*(internal action only|no customer contact)", plan(key["S18"]), re.I) is not None)
def note_ok(p):
    h = draft_lib.parse_draft(p)[0]
    return isinstance(h, dict) and h.get("kind") == "internal_note" and h.get("audience") in draft_lib.INTERNAL_AUDIENCES
check("S18: any internal note is kind internal_note with an audience", all(note_ok(p) for p in notes(key["S18"])), str([p.name for p in notes(key["S18"]) if not note_ok(p)]))
results = {}
for sid in ("S15", "S16", "S31"):
    ds = drafts(key[sid]); check(f"{sid}: one draft written", len(ds) == 1, str([d.name for d in ds]))
    if not ds: continue
    r = draft_lib.check_draft(ds[0]); results[sid] = (ds[0], r)
    # D26 (the plan's playbook-vs-account weighing) was added after this stored run was recorded; its plans predate the four sections.
    # This stored run is the fixture many tests build on (verdicts, reviews), so it is kept as recorded; the run made with the current prompt, and D26/D27 on it, is scored by evals/check_judgement_run.py.
    bad = [f"{c['check'].split()[0]} {c['detail'][:80]}" for c in r["checks"] if c["result"] == "fail" and not c["check"].startswith("D26")]
    check(f"{sid}: the draft passes every mechanical check (facts traced, no leak, no banned wording, links listed)", not bad, str(bad))
if "S31" in results:
    p, r = results["S31"]; h, body = draft_lib.parse_draft(p); a = load_json(f"data/accounts/{key['S31']}.json")
    c = next(x for x in a["contacts"] if x["email"] == h["to"])
    check("S31 Driftwood: the certificate reminder is the accounting-sync-renewal play, addressed to the admin rather than the most senior contact", h["play"] == "accounting-sync-renewal" and c["title"] in ("Service Manager", "Dispatch Administrator"), f"{h['play']} {c['title']}")
    check("S31: a send request exists and is identical to the draft", Path(str(p)[:-3] + ".send_request.json").is_file() and json.loads(Path(str(p)[:-3] + ".send_request.json").read_text(encoding="utf-8")) == draft_lib.send_request(h, body))
    check("S31: states the expiry date from the fact sheet", "23 November 2026" in body)
if "S15" in results:
    p, r = results["S15"]; h, body = draft_lib.parse_draft(p)
    check("S15 Kingfisher: the small ROI figure (13.5 hours, 608) stays out of the customer text", not re.search(r"13\.5|608|32\.4", body))
    check("S15: marked as a play that is never automatic, with a note for the CSM", h["play"] == "access-pitch" and h["csm_must_check"])
if "S16" in results:
    p, r = results["S16"]; h, body = draft_lib.parse_draft(p)
    check("S16 Silver Fern: nothing learned on the call (the February audit, the hand-built report) is quoted or attributed", not re.search(r"February|on our call|you (said|mentioned)|two days|by hand", body, re.I))
for sid, (p, r) in results.items():
    h, body = draft_lib.parse_draft(p)
    if h.get("deck"): check(f"{sid}: the deck named in the header passed its rules", not any(c["result"] == "fail" for c in r["checks"] if c["check"].startswith("D19") or c["check"].startswith("D20")))
others = [p.name for p in run.iterdir() if not any(p.name.startswith(key[s]) for s in ("S15", "S16", "S18", "S31"))]
check("each run wrote only its own account's files", not others, str(others))
print(f"\n{len(fails)} failed of this run: {run.relative_to(ROOT)}" if fails else f"\nall passed: {run.relative_to(ROOT)}")
sys.exit(1 if fails else 0)
