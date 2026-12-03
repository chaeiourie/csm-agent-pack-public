#!/usr/bin/env python3
"""One account's records in one read, so an agent never needs a shell command (cat, head, grep, a loop) to look at them.

Usage: python3 scripts/account_records.py --account <id or exact name> [--kind adoption|risk|expansion|wins|quiet] [--section <field>,<field>]

Prints, for that ONE account: the CSM's notes first, then the account record (data/accounts/<id>.json), the metrics
(data/metrics/<id>.json) and, with --kind, today's candidate rows and reviewed rows of that kind for this account only.
--section limits the account record to the named top-level fields (for example tickets,calls,timeline).
Read only: it writes nothing and never prints another account's data. A missing file is said, never skipped.
History is not printed here: read it with python3 scripts/history_pack.py --account <id> --for <role>.
"""
import json, re, sys
from common import ROOT, today, load_json, read_jsonl, flag, plural as count_noun

KINDS = ("adoption", "risk", "expansion", "wins", "quiet")

def resolve(text):
    """The account id for an id or an exact (case-insensitive) name; None when nothing or more than one matches."""
    t = (text or "").strip()
    if not t or not (ROOT / "data/accounts").is_dir(): return None
    if re.fullmatch(r"[\w.-]+", t) and (ROOT / f"data/accounts/{t}.json").is_file(): return t
    hits = [p.stem for p in sorted((ROOT / "data/accounts").glob("*.json"))
            if str((json.loads(p.read_text(encoding="utf-8")) or {}).get("name") or "").strip().lower() == t.lower()]
    return hits[0] if len(hits) == 1 else None

def report(aid, kind=None, sections=None, day=None):
    day = day or today().isoformat()
    acc = load_json(f"data/accounts/{aid}.json"); m = load_json(f"data/metrics/{aid}.json")
    out = [f"# Account {aid}" + (f": {acc.get('name')}" if acc else "") + f" (run date {day})", ""]
    if acc is None: out += [f"data/accounts/{aid}.json: not available (run python3 scripts/ingest.py)", ""]
    else:
        out += ["## CSM notes (read first: a note from the CSM outranks everything else)", str(acc.get("csm_notes") or "none on record"), ""]
        keep = {k: v for k, v in acc.items() if not sections or k in sections}
        missing = [s for s in sections or [] if s not in acc]
        out += [f"## Account record (data/accounts/{aid}.json)" + (f", fields: {', '.join(sections)}" if sections else ""), json.dumps(keep, indent=1, ensure_ascii=False)]
        if missing: out.append(f"fields not in the record: {', '.join(missing)}")
        out.append("")
    out += [f"## Metrics (data/metrics/{aid}.json)", json.dumps(m, indent=1, ensure_ascii=False) if m is not None else "not available (run python3 scripts/compute_metrics.py)", ""]
    if kind:
        for label, rel in (("Candidates", f"signals/{kind}/{day}.candidates.jsonl"), ("Reviewed rows", f"signals/{kind}/{day}.jsonl")):
            rows = [r for r in read_jsonl(rel) if r.get("account_id") == aid]
            have = (ROOT / rel).is_file()
            out += [f"## {label} for this account ({rel}): " + (count_noun(len(rows), 'row') if have else "file not found")]
            out += [json.dumps(r, ensure_ascii=False) for r in rows]
            out.append("")
    return "\n".join(out)

def main(argv):
    if (ROOT / "state/KILL_SWITCH").exists(): print("STOP: state/KILL_SWITCH exists. Nothing was read."); return 1
    who = flag(argv, "--account"); kind = flag(argv, "--kind"); sec = flag(argv, "--section")
    if not who or (kind and kind not in KINDS):
        print(__doc__); return 2
    aid = resolve(who)
    if not aid: print(f"STOP: no single account matches {who!r}. Give the account id (the file name in data/accounts/) or its exact name."); return 1
    print(report(aid, kind, [s.strip() for s in sec.split(",") if s.strip()] if sec else None))
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
