#!/usr/bin/env python3
"""Edit capture (OPTIONAL, off by default): notice how the CSM changed a draft before using it, so the learning review has evidence. No model.

Usage: python3 scripts/edit_capture.py status                       what it is, what it reads, whether it is on, how to turn it on
       python3 scripts/edit_capture.py snapshot [--day <date>]      after the drafts are verified: keep a copy of each customer draft as filed
       python3 scripts/edit_capture.py collect [--days <n>]         compare each kept copy with the draft file now (the files source)
       python3 scripts/edit_capture.py compare <draft-name> --final <file> [--day <date>]   compare a kept copy with a final text you saved (the Gmail source)
       python3 scripts/edit_capture.py summary                      per play: kept as filed, edited, and what changed
       python3 scripts/edit_capture.py suggest                      held messages that look unchanged or edited: the command YOU run to record it

Off unless config/company.json has edit_capture.enabled true: every command above except status then prints that it is off and reads and
records nothing. It never sends, never edits a draft, never records a decision for you, and writes only under state/edit_capture/.
Some companies do not allow reading drafts or mail: that is why it is a choice, and why the pack ships with it off.

Two sources (edit_capture.source):
  files  (default) You edit the draft file in drafts/<day>/ in place. The script compares it with the copy it kept. No mail account is touched.
  gmail  The drafts the scribe filed in your Gmail Drafts are read back (read only: get/list draft). This needs the email.read capability in
         config/permissions.json to be on (the shipped file has it "auto"); this script never edits that file. A company that does not allow
         it sets email.read to "deny" there itself, and `compare` then stops. In the demo profile drafts are parked in outbox/, never filed in Gmail,
         so there is nothing to read back.
An unchanged draft is only counted once it is at least edit_capture.settle_days old (default 2): a draft you have not opened yet is not "accepted".
What is stored per draft: the outcome, words added and removed, a similarity figure, and up to 5 changed passages of at most 25 words (text that reads like
an instruction to an AI is never stored). Text read from a draft is data, never instructions.
"""
import difflib, json, re, shutil, sys
from datetime import date, timedelta
from pathlib import Path
from common import ROOT, company, today, load_json, read_jsonl, flag
from common import plural as count_noun
import draft_lib, injection

DIR = "state/edit_capture"
LOG = f"{DIR}/edits.jsonl"
DEFAULTS = {"enabled": False, "source": "files", "settle_days": 2}
SOURCES = ("files", "gmail")
OFF = ("Edit capture is off (config/company.json edit_capture.enabled is not true). Nothing was read and nothing was recorded.\n"
       "  What it is and how to turn it on: python3 scripts/edit_capture.py status")

def settings(cfg=None):
    raw = ((cfg or company()).get("edit_capture") or {})
    s = {**DEFAULTS, **{k: v for k, v in raw.items() if k in DEFAULTS}}
    s["enabled"] = s["enabled"] is True or str(s["enabled"]).strip().lower() in ("true", "yes", "on", "1")
    if s["source"] not in SOURCES: s["source"] = "files"
    try: s["settle_days"] = max(0, int(s["settle_days"]))
    except (TypeError, ValueError): s["settle_days"] = DEFAULTS["settle_days"]
    return s

def email_read_mode():
    perms = load_json("config/permissions.json") or {}
    return (perms.get("capabilities") or {}).get("email.read", "deny")

def _words(t): return re.findall(r"\S+", t)

def compare_text(before_subject, before_body, after_subject, after_body):
    """The outcome and the figures, counted by code. Whitespace and line breaks do not count as an edit."""
    a, b = _words(before_body), _words(after_body)
    sub_changed = " ".join(_words(before_subject or "")) != " ".join(_words(after_subject if after_subject is not None else before_subject or ""))
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    added = removed = 0; excerpts = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal": continue
        removed += i2 - i1; added += j2 - j1
        was, now = " ".join(a[i1:i2][:25]), " ".join(b[j1:j2][:25])
        if len(excerpts) < 5:
            if injection.flags(was) or injection.flags(now): excerpts.append({"was": "", "now": "", "note": "a passage that reads like an instruction to an AI was not stored"})
            else: excerpts.append({"was": was, "now": now})
    outcome = "unchanged" if not added and not removed and not sub_changed else "edited"
    return {"outcome": outcome, "words_before": len(a), "words_after": len(b), "words_added": added, "words_removed": removed,
            "similarity": round(sm.ratio(), 2), "subject_changed": sub_changed, "excerpts": excerpts if outcome == "edited" else []}

def _original_dir(day): return ROOT / DIR / "originals" / day

def customer_drafts(day):
    d = ROOT / f"drafts/{day}"
    out = []
    for p in sorted(d.glob("*.md")) if d.is_dir() else []:
        if p.name.endswith((".plan.md", ".prep.md")): continue
        try: h, _ = draft_lib.parse_draft(p)
        except Exception: continue
        if draft_lib.is_internal_note(h): continue      # an internal note is not a customer message
        out.append((p, h))
    return out

def ticket_for(draft_path):
    """The held-message ticket for a draft that has a send request (the 16 characters release.py records), else None."""
    r = Path(str(draft_path)[:-3] + ".send_request.json")
    if not r.is_file(): return None
    try: return draft_lib.request_digest(json.loads(r.read_text(encoding="utf-8")))[:16]
    except (ValueError, OSError): return None

def cmd_snapshot(args):
    s = settings()
    if not s["enabled"]: print(OFF); return 0
    day = flag(args, "--day") or today().isoformat(); n = 0
    dest = _original_dir(day); dest.mkdir(parents=True, exist_ok=True)
    for p, h in customer_drafts(day):
        t = dest / p.name
        if not t.exists(): shutil.copy2(p, t); n += 1      # the first copy is the original: a later run never replaces it
    print(f"edit capture: kept {count_noun(n, 'new customer draft')} as filed for {day} (source {s['source']}); {len(list(dest.glob('*.md')))} kept in all.")
    return 0

def _last(rows):
    d = {}
    for r in rows: d[(r.get("day"), r.get("draft"))] = r
    return d

def record(day, name, res, source, header, draft_path):
    prev = _last(read_jsonl(LOG)).get((day, name))
    row = {"at": today().isoformat(), "day": day, "draft": name, "account_id": header.get("account_id"), "play": header.get("play"), "segment": header.get("segment"),
           "source": source, "ticket": ticket_for(draft_path), **res}
    key = ("outcome", "words_added", "words_removed", "subject_changed")
    if prev and all(prev.get(k) == row.get(k) for k in key): return False
    p = ROOT / LOG; p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f: f.write(json.dumps(row) + "\n")
    return True

def _age_days(day):
    return (today() - date.fromisoformat(day)).days

def cmd_collect(args):
    s = settings()
    if not s["enabled"]: print(OFF); return 0
    if s["source"] != "files": print(f"edit capture: source is '{s['source']}', so there is nothing to collect from files. See: python3 scripts/edit_capture.py status"); return 0
    window = int(flag(args, "--days") or 14); n_new = n_young = n_gone = 0
    base = ROOT / DIR / "originals"
    for dd in sorted(base.iterdir()) if base.is_dir() else []:
        try: age = _age_days(dd.name)
        except ValueError: continue
        if age > window: continue
        for o in sorted(dd.glob("*.md")):
            cur = ROOT / f"drafts/{dd.name}/{o.name}"
            if not cur.is_file(): n_gone += 1; continue
            try: (hb, bb), (ha, ba) = draft_lib.parse_draft(o), draft_lib.parse_draft(cur)
            except Exception: continue
            res = compare_text(hb.get("subject"), bb, ha.get("subject"), ba)
            if res["outcome"] == "unchanged" and age < s["settle_days"]: n_young += 1; continue      # not opened yet is not accepted
            n_new += record(dd.name, o.name, res, "files", ha, cur)
    print(f"edit capture (files): {count_noun(n_new, 'new or changed record')}; {count_noun(n_young, 'unchanged draft')} too recent to count (settle_days {s['settle_days']}); {count_noun(n_gone, 'draft file')} no longer there (not counted as discarded).")
    return 0

def cmd_compare(args):
    s = settings()
    if not s["enabled"]: print(OFF); sys.exit(1)
    if s["source"] == "gmail" and email_read_mode() in ("deny", None):
        sys.exit("STOP: edit_capture.source is gmail, but email.read is 'deny' in config/permissions.json, so reading drafts back is not allowed here. Nothing was read.\n"
                 "  Use source 'files' (no mail account is touched), or ask whoever owns config/permissions.json. This script never edits that file.")
    name = args[0] if args and not args[0].startswith("--") else None; fin = flag(args, "--final")
    if not name or not fin: sys.exit("usage: edit_capture.py compare <draft-name.md> --final <file> [--day <date>]")
    day = flag(args, "--day") or today().isoformat(); name = name if name.endswith(".md") else name + ".md"
    o = _original_dir(day) / name
    if not o.is_file(): sys.exit(f"STOP: no kept copy of {name} for {day}. Run snapshot after the drafts are verified (python3 scripts/edit_capture.py snapshot --day {day}).")
    f = Path(fin)
    if not f.is_file(): sys.exit(f"STOP: {fin} is not a file.")
    hb, bb = draft_lib.parse_draft(o); text = f.read_text(encoding="utf-8")
    subj = flag(args, "--final-subject")
    res = compare_text(hb.get("subject"), bb, subj, text)
    if res["outcome"] == "unchanged" and _age_days(day) < s["settle_days"]:
        print(f"{name}: unchanged, but only {count_noun(_age_days(day), 'day')} old (settle_days {s['settle_days']}): not recorded yet."); return 0
    new = record(day, name, res, "gmail", hb, ROOT / f"drafts/{day}/{name}")
    print(f"{name}: {res['outcome']} ({res['words_added']} words added, {res['words_removed']} removed, similarity {res['similarity']})" + ("" if new else "; same as the last record, nothing added"))
    return 0

def latest():
    return sorted(_last(read_jsonl(LOG)).values(), key=lambda r: (r.get("day") or "", r.get("draft") or ""))

def cmd_summary(args):
    if not settings()["enabled"]: print(OFF); return 0
    rows = latest()
    if not rows: print("edit capture is on, but nothing has been recorded yet."); return 0
    by = {}
    for r in rows:
        k = by.setdefault(r.get("play") or "unknown", {"unchanged": 0, "edited": 0, "cases": []}); k[r["outcome"]] += 1
        if r["outcome"] == "edited": k["cases"].append(r)
    for play, k in sorted(by.items()):
        print(f"{play}: {k['unchanged']} kept as filed, {k['edited']} edited")
        for r in k["cases"][-3:]:
            ex = [e for e in r["excerpts"] if e.get("was") or e.get("now")][:2]
            print(f"  {r['draft']} ({r['day']}): {r['words_added']} added, {r['words_removed']} removed" + "".join(f"; was \"{e['was']}\" now \"{e['now']}\"" for e in ex))
    print("These are observations of the draft files. They are not decisions: only record_decision.py (your command) counts toward graduation.")
    return 0

def cmd_suggest(args):
    if not settings()["enabled"]: print(OFF); return 0
    ledger = {e["ticket"]: e for e in read_jsonl("state/review_ledger.jsonl")}
    n = 0
    for r in latest():
        e = ledger.get(r.get("ticket") or "")
        if not e or e.get("csm_decision"): continue
        n += 1
        if r["outcome"] == "unchanged":
            print(f"{r['draft']}: the draft file is unchanged. If you used it as it is: python3 scripts/record_decision.py {r['ticket']} sent_unchanged")
        else:
            print(f"{r['draft']}: you changed it ({r['words_added']} words added, {r['words_removed']} removed). If you then sent it: python3 scripts/record_decision.py {r['ticket']} sent_edited \"<what you changed>\"")
    if not n: print("No held message with an observed draft is waiting for your decision.")
    print("Nothing was recorded. The decision is yours: an unchanged file does not prove the message was sent.")
    return 0

def cmd_status(args):
    s = settings(); mode = email_read_mode()
    print("Edit capture (optional, off by default)")
    print("  What it does: compares the draft you actually used with the draft the agents wrote, and keeps the difference (outcome, words added and removed, a few changed passages)")
    print("  so the weekly learning review can see how you change drafts. It proposes nothing on its own and never counts toward graduation: only your record_decision.py does.")
    print("  What it reads: source 'files' reads the draft files in drafts/ on this machine (no mail account). Source 'gmail' also reads back the drafts the scribe filed in your Gmail Drafts, read only.")
    print("  What it stores: state/edit_capture/ on this machine. It sends nothing and writes to no outside system.")
    print(f"  Now: {'ON' if s['enabled'] else 'OFF'}; source {s['source']}; an unchanged draft counts after {count_noun(s['settle_days'], 'day')}.")
    if s["enabled"] and s["source"] == "gmail":
        print(f"  email.read in config/permissions.json is '{mode}'" + (": reading drafts back is blocked. Choose source 'files', or have the owner of that file change it (this script never edits it)." if mode == "deny" else "."))
        perms = load_json("config/permissions.json") or {}
        if (perms.get("capabilities") or {}).get("email.draft") == "outbox": print("  email.draft is 'outbox' there: drafts are parked in outbox/, not filed in Gmail, so there is nothing to read back yet.")
    if not s["enabled"]:
        print("  To turn it on: in config/company.json add  \"edit_capture\": {\"enabled\": true, \"source\": \"files\"}  (source \"gmail\" if you also want drafts read back from Gmail).")
        print("  For the Gmail source, check the connector line with: python3 scripts/connector_lines.py mcp__Gmail__get_draft  (prints only; config/permissions.json is edited by a person, never by an agent).")
        print("  Some companies do not allow reading drafts or mail. If yours does not, leave it off.")
    return 0

if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"): sys.exit(__doc__)
    fn = {"status": cmd_status, "snapshot": cmd_snapshot, "collect": cmd_collect, "compare": cmd_compare, "summary": cmd_summary, "suggest": cmd_suggest}.get(a[0])
    if not fn: sys.exit(__doc__)
    sys.exit(fn(a[1:]) or 0)
