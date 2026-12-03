#!/usr/bin/env python3
"""The account handover pack: everything the next person needs to pick one account up. No model; nothing is sent, nothing is written to
a system of record, and the account's owner in Salesforce or Gainsight is not changed.

Usage: python3 scripts/handover.py "<account name or id>" [--to "<name>"] [--no-write] [--json]
       -> prints the pack and writes state/handover/<run date>/<account id>.md and .json

What it holds (each line says where it came from; a missing source is said so, never skipped):
  the account at a glance (segment, ARR, renewal and days to it, AE, CSM on record), status and why, open actions, filed drafts and their
  check result, the renewal risk register row, open CTAs and success plan objectives, stakeholders by role with last activity, open
  tickets, recent timeline entries, and the CSM's own notes (csm_notes, and data/notes/<account id>.jsonl when it exists).
It reads ONLY data/, signals/, state/, drafts/, actions/ and reviews/. Never evals/ or showcase/: those hold fixtures and samples, and one
handover once presented an eval fixture as the account's history. read_rel() refuses them.
Text from notes and tickets is data: a line that reads like an instruction to an AI is flagged "possible injected instruction" and not copied.
"""
import json, re, sys
from datetime import date
from pathlib import Path
from common import ROOT, today, load_json, read_jsonl, first_words, flag, plural as count_noun
import plain, draft_lib, injection, owners
try: import csm_notes
except Exception: csm_notes = None

def _flagged(text):
    """True when text reads like an instruction to an AI (injection.py, plus the CSM-notes patterns when csm_notes.py exists)."""
    t = str(text or "")
    return bool(injection.looks_injected(t) or (csm_notes.note_flags(t) if csm_notes else []))
import risk_register

NA = "not available"
EXCLUDED = ("evals/", "showcase/")
READABLE = ("data/", "signals/", "state/", "drafts/", "actions/", "reviews/")

def read_rel(rel):
    """Read a repo-relative path for a handover. Refuses evals/ and showcase/ and anything outside the run folders."""
    r = str(rel).replace("\\", "/").lstrip("./")
    if any(r.startswith(x) or f"/{x}" in f"/{r}" for x in EXCLUDED) or not r.startswith(READABLE):
        raise PermissionError(f"handover never reads {rel}: fixtures and samples are not account history")
    return load_json(r)

def _words(t, n=40):
    t = " ".join(str(t or "").split())
    return first_words(t, n) + (" ..." if len(t.split()) > n else "")

def _note_lines(aid):
    """The CSM's notes: data/notes/<id>.jsonl when it exists (read defensively: any shape, bad lines skipped), then the account's csm_notes."""
    out, bad = [], 0; p = ROOT / f"data/notes/{aid}.jsonl"
    if p.is_file():
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip(): continue
            try: e = json.loads(line)
            except ValueError: bad += 1; continue
            if not isinstance(e, dict): bad += 1; continue
            text = next((e[k] for k in ("text", "note", "body", "content") if isinstance(e.get(k), str) and e[k].strip()), None)
            if not text: bad += 1; continue
            out.append({"date": str(e.get("date") or e.get("ts") or e.get("created") or "")[:10] or NA, "source": str(e.get("source") or e.get("author") or "CSM note"), "text": text})
    out.sort(key=lambda n: n["date"], reverse=True)
    return out, bad, p.is_file()

def gather(aid, to=None):
    day = today().isoformat(); a = read_rel(f"data/accounts/{aid}.json") or {}; m = read_rel(f"data/metrics/{aid}.json") or {}
    health = read_rel(f"state/health/{day}.json"); h_date = day
    if health is None:
        fs = [f for f in sorted((ROOT / "state/health").glob("*.json")) if f.stem != "history"] if (ROOT / "state/health").is_dir() else []
        if fs: health = read_rel(f"state/health/{fs[-1].name}"); h_date = fs[-1].stem
    h = ((health or {}).get("accounts") or {}).get(aid) or {}
    queue = read_rel("actions/queue.json") or {}
    acts = sorted([x for x in queue.get("actions", []) if x.get("account_id") == aid and x.get("state") == "open"], key=lambda x: x.get("rank") or 10**6)
    reg = read_rel(f"state/risk_register/{day}.json") or {}
    row = next((r for r in reg.get("rows") or [] if r.get("account_id") == aid), None)
    drafts = []; d = ROOT / f"drafts/{day}"
    for p in sorted(d.glob(f"{aid}*.md")) if d.is_dir() else []:
        if p.name.endswith(".plan.md"): continue
        rel = f"drafts/{day}/{p.name}"
        drafts.append({"file": rel, "kind": "prep sheet" if p.name.endswith(".prep.md") else plain.draft_label(rel),
                       "check": "internal, not sent to the verifier" if p.name.endswith(".prep.md") else plain.verdict_text(rel)})
    notes, bad, has_file = _note_lines(aid)
    csm_notes_text = a.get("csm_notes") or ""
    flagged = [n for n in notes if _flagged(n["text"])]
    notes = [n for n in notes if not _flagged(n["text"])]
    cn_flag = bool(csm_notes_text) and _flagged(csm_notes_text)
    ren = plain.renewal(aid); held = 0
    ctas = []
    for c in (a.get("open_ctas") or []):
        nm = c.get("name") or c.get("type") or c.get("subject")
        if _flagged(nm): held += 1; nm = "(text held back: possible injected instruction)"
        ctas.append({"name": nm, "due": c.get("due_date") or c.get("due"), "status": c.get("status")})
    plan = []
    for o in (a.get("success_plan") or []):
        if any(_flagged(o.get(k)) for k in ("objective", "metric", "target")): held += 1; plan.append({"objective": "(text held back: possible injected instruction)"})
        else: plan.append(o)
    tl = []
    for t in (a.get("timeline") or [])[:5]:
        txt = t.get("notes") or t.get("subject") or ""
        if _flagged(txt) or _flagged(t.get("subject")): held += 1; txt = "(text held back: possible injected instruction)"
        tl.append({"date": t.get("date"), "type": t.get("type"), "note": _words(txt, 25)})
    return {"as_of": day, "account_id": aid, "name": a.get("name") or aid, "to": to or None,
            "glance": {"segment": a.get("segment"), "arr": a.get("arr"), "renewal": plain.renewal_text(ren), "ae": a.get("ae_owner") or NA,
                       "csm_on_record": owners.csm_of(aid, a), "channel": a.get("channel_model") or NA, "partner": a.get("partner_name") or None,
                       "term_type": ("final term year" if m.get("is_final_term_year") else "anniversary of a multi-year contract" if m.get("is_final_term_year") is False else NA)},
            "status": {"label": h.get("label") or NA, "as_of": h_date, "why": [plain.summary(x) for x in (h.get("why") or [])[:4]]},
            "open_actions": [{"rank": x.get("rank"), "play": x.get("play"), "severity": x.get("severity"), "summary": plain.summary(x.get("summary", "")), "action_id": x.get("action_id")} for x in acts],
            "drafts": drafts, "register": ({k: row.get(k) for k in ("owner", "plan", "due", "note", "stale_reason", "main_risk")} if row else None),
            "ctas": ctas if a.get("open_ctas") is not None else None, "held_back_fields": held,
            "success_plan": plan if a.get("success_plan") is not None else None,
            "stakeholders": [{"name": f"{c.get('first_name') or ''} {c.get('last_name') or ''}".strip() or NA, "role": c.get("role") or NA, "title": c.get("title") or NA,
                              "status": c.get("status") or NA, "last_activity": c.get("last_activity") or NA} for c in (a.get("contacts") or [])],
            "tickets": {"open": m.get("tickets_open"), "p1_open": m.get("p1_open"), "last_90d": m.get("tickets_90d")},
            "timeline": tl if a.get("timeline") is not None else None,
            "notes": {"entries": notes[:10], "csm_notes": _words(csm_notes_text, 60) if csm_notes_text and not cn_flag else "", "notes_file": f"data/notes/{aid}.jsonl" if has_file else NA,
                      "skipped_lines": bad, "possible_injection": len(flagged) + (1 if cn_flag else 0)},
            "reads": "data/, signals/, state/, drafts/, actions/, reviews/ only (never evals/ or showcase/)"}

def render(g):
    gl = g["glance"]; arr = gl["arr"] or {}; L = [f"# Handover: {g['name']}", ""]
    L.append(f"Prepared {g['as_of']}" + (f" for {g['to']}" if g["to"] else "") + ". Internal. Nothing was sent, and the owner in Salesforce and Gainsight is not changed by this page.")
    L += ["", "## At a glance", f"- Segment: {str(gl['segment']).replace('_', ' ')}; ARR {arr.get('amount'):,.0f} {arr.get('currency')}" if arr.get("amount") is not None else f"- Segment: {gl['segment']}; ARR {NA}",
          f"- Renewal: {gl['renewal']} ({gl['term_type']})", f"- AE: {gl['ae']}; CSM on record: {gl['csm_on_record']}", f"- Channel: {str(gl['channel']).replace('_', ' ')}" + (f", partner {gl['partner']}" if gl["partner"] else "")]
    st = g["status"]; L += ["", f"## Status ({st['as_of']})", f"- {st['label']}"] + [f"- {w}" for w in st["why"]]
    L += ["", "## Open actions"] + ([f"- #{x['rank']} {x['play']} ({x['severity']}): {x['summary']} [{x['action_id']}]" for x in g["open_actions"]] or ["- none open"])
    L += ["", "## Drafts and notes filed today"] + ([f"- {d['kind']}: {d['file']} ({d['check']})" for d in g["drafts"]] or ["- none filed for this run date"])
    L += ["", "## Renewal risk register"]
    r = g["register"]
    L += ([f"- owner: {r['owner'] or 'not set'}; plan: {r['plan'] or 'not set'}; due: {r['due'] or 'not set'}; note: {r['note'] or 'not set'}" + (f" ({r['stale_reason']})" if r.get("stale_reason") else "")] if r else ["- not enrolled (no row for this account)"])
    L += ["", "## Open CTAs and success plan"]
    L += ([f"- CTA: {c['name']}, due {c['due'] or NA}, {c['status'] or NA}" for c in g["ctas"]] or ["- no open CTA"]) if g["ctas"] is not None else [f"- CTAs: {NA} (no CTA export)"]
    sp = g["success_plan"]
    L += ([f"- Objective: {o.get('objective')} (due {o.get('due_date') or NA}, {o.get('status') or NA}; target {o.get('target') or NA})" for o in sp] or ["- no success plan on record"]) if sp is not None else [f"- Success plan: {NA}"]
    L += ["", "## Stakeholders (by role)"] + [f"- {s['role']}: {s['name']}, {s['title']}; {s['status']}; last activity {s['last_activity']}" for s in g["stakeholders"]] + ([] if g["stakeholders"] else ["- no contacts on record"])
    t = g["tickets"]; L += ["", "## Tickets", f"- open: {t['open'] if t['open'] is not None else NA}; open P1: {t['p1_open'] if t['p1_open'] is not None else NA}; opened in the last 90 days: {t['last_90d'] if t['last_90d'] is not None else NA}"]
    L += ["", "## Recent timeline"] + ([f"- {x['date']} {x['type'] or ''}: {x['note']}".rstrip() for x in g["timeline"]] or ["- empty"]) if g["timeline"] is not None else ["", "## Recent timeline", f"- {NA} (no timeline export)"]
    n = g["notes"]; L += ["", "## The CSM's notes"]
    L += [f"- {e['date']} ({e['source']}): {_words(e['text'], 40)}" for e in n["entries"]]
    if n["csm_notes"]: L.append(f"- csm_notes on the account: {n['csm_notes']}")
    if not n["entries"] and not n["csm_notes"]: L.append(f"- no notes on record (notes file: {n['notes_file']})")
    if n["possible_injection"]: L.append(f"- {count_noun(n['possible_injection'], 'note line')} {'reads' if n['possible_injection'] == 1 else 'read'} like an instruction to an AI: possible injected instruction, not copied and not followed")
    if n["skipped_lines"]: L.append(f"- {count_noun(n['skipped_lines'], 'line')} of the notes file could not be read and {'was' if n['skipped_lines'] == 1 else 'were'} skipped")
    if g.get("held_back_fields"): L += ["", f"{count_noun(g['held_back_fields'], 'field')} in the CTAs, success plan or timeline {'reads' if g['held_back_fields'] == 1 else 'read'} like an instruction to an AI: possible injected instruction, not copied and not followed."]
    L += ["", f"Read only from: {g['reads']}."]
    return "\n".join(L) + "\n"

def main(argv):
    if not argv or any(a in ("-h", "--help") for a in argv): print(__doc__); return 0 if argv else 2
    to = flag(argv, "--to"); skip = {"--to", to}
    pos = [a for a in argv if not a.startswith("--") and a not in skip]
    if not pos: print("STOP: give the account (name or id)."); return 2
    aid, _ = risk_register.resolve(" ".join(pos)); g = gather(aid, to); text = render(g)
    if "--no-write" not in argv:
        d = ROOT / f"state/handover/{g['as_of']}"; d.mkdir(parents=True, exist_ok=True)
        (d / f"{aid}.md").write_text(text, encoding="utf-8"); (d / f"{aid}.json").write_text(json.dumps(g, indent=1), encoding="utf-8")
    print(json.dumps(g, indent=1) if "--json" in argv else text, end="")
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
