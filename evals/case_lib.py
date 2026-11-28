"""Helpers shared by the seeded-case builders for the verifier and the gatekeeper evals."""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import draft_lib
from common import company, load_json, accounts

CSM = company()["csm"]["name"]
SIG = f"\n\n{CSM}\nCustomer Success, Tallyroot"
RES = {r["id"]: r for r in load_json("config/resources.json")["resources"]}

def by_name(name):
    return next(a for a in accounts().values() if a["name"] == name)

def contact(a, title="Service Manager", status="Active"):
    return next(c for c in a["contacts"] if c["title"] == title and (c.get("status") or "Active") == status)

def fid(sheet, *needles, kind=None):
    """Id of the first fact whose text contains every needle."""
    for f in sheet["facts"]:
        if all(n.lower() in f["text"].lower() for n in needles) and (kind is None or f["kind"] == kind): return f["id"]
    raise KeyError(f"no fact with {needles} for {sheet['account_name']}")

def fact(sheet, *needles, kind=None):
    i = fid(sheet, *needles, kind=kind)
    return next(f for f in sheet["facts"] if f["id"] == i)

def write_draft(folder, name, a, to, subject, body, play, facts, sheet, deck=None, must=None, segment=None, extra=None):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{a['account_id']}.facts.json").write_text(json.dumps(sheet, indent=1) + "\n", encoding="utf-8")
    h = {"to": to, "cc": [], "subject": subject, "account_id": a["account_id"], "action_ids": [f"act-{a['account_id']}-case"], "segment": segment or a["segment"],
         "play": play, "message_class": f"{play}/v1/en", "deck": deck, "facts_used": facts, "web_facts": [], "assumptions": [], "csm_must_check": must or [], **(extra or {})}
    p = folder / f"{a['account_id']}-{name}.md"
    p.write_text("```json\n" + json.dumps(h, indent=2) + "\n```\n---\n" + body.strip() + "\n", encoding="utf-8")
    return p, h
