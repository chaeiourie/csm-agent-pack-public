#!/usr/bin/env python3
"""New or renamed columns: the mapping pack, the agent's proposals, the mechanical check and the CSM's confirmation.

  python3 scripts/accept_data.py pack [inbox]       rebuild state/mapping/pack.json from the exports (ingest does this on every run); prints the plain lines
  python3 scripts/accept_data.py status              what is assumed, what waits for the data-mapper, what waits for you, what was withheld
  python3 scripts/accept_data.py check               check state/mapping/proposals.json (the data-mapper's) against the pack and the contract, one named reason per refusal
  python3 scripts/accept_data.py confirm <id> ...    YOUR decision on a checked proposal (or source.field for a mapping a rule made): a map is written to the stack file; an ask or an extra is recorded
  python3 scripts/accept_data.py reject <id> ...     the column is never mapped or proposed again (it stays as extra)

What a rule can map on its own is mapped, used, and labelled "assumed" until you confirm it (scripts/flex_rules.py). Every other column the
rules cannot place goes into state/mapping/pack.json for the data-mapper agent, which reads only that pack and the data contract. The agent
proposes; this script checks each proposal; nothing is used by a rule until you confirm it. See docs/NEW_COLUMNS.md.
"""
import hashlib, json, re, sys
from pathlib import Path
from common import ROOT, today, default_inbox

MAP = ROOT / "state/mapping"

def col_id(file, column):
    return "c" + hashlib.sha1(f"{file}|{column}".encode("utf-8")).hexdigest()[:8]

def _load(p, default):
    try: return json.loads(Path(p).read_text())
    except (OSError, ValueError): return default

def decisions():
    """What the CSM decided about a column in an earlier run: {id: {"decision": "extra" | "owner", ...}}."""
    return _load(MAP / "decisions.json", {})

def build_pack(prof, day=None):
    """The mapping pack from a profile (profile_data.profile(..., samples=True)). Writes nothing; returns the dict."""
    import flex_rules
    from common import contract as _contract
    cfg = flex_rules.flex_cfg(_contract()); fx = prof.get("flex") or {}
    done = decisions(); cols, quiet = [], []
    open_fields = {}
    for s, info in prof["sources"].items():
        if not info.get("present"): continue
        open_fields[s] = sorted(f for f, v in info["fields"].items() if not v.get("present") and v.get("need") != "write_target")
    for it in fx.get("pack") or []:
        cid = col_id(it["file"], it["column"])
        if cid in done: continue
        own_id = re.sub(r"[^a-z0-9]", "", it["column"].lower()) in ("id", "recordid", "rowid", "guid", "uuid") and it["field"] is not None
        named = bool(it["candidates"])      # a constant column whose name resembles a field is not dropped (an owner column with one owner in every row)
        if it["shape"] == "empty" or (it.get("distinct", 2) <= 1 and not named) or own_id:
            quiet.append({"id": cid, "file": it["file"], "column": it["column"], "why": "no values" if it["shape"] == "empty" else "the row's own id: it joins nothing" if own_id else "one value in every row: nothing to map"}); continue
        cols.append({"id": cid, "file": it["file"], "column": it["column"], "sources": it["sources"], "shape": it["shape"], "detail": it["detail"], "fill": it["fill"],
                     "distinct": it["distinct"], "samples": it.get("samples") or [], "candidates": it.get("candidates") or [], "why_not_automatic": it["why"]})
    cols.sort(key=lambda c: (-(c["candidates"][0]["score"] if c["candidates"] else 0), -c["distinct"], c["column"]))
    cap = cfg.get("max_pack_columns", 60)
    deferred = [{"id": c["id"], "file": c["file"], "column": c["column"]} for c in cols[cap:]]
    cols = cols[:cap]
    withheld = [{"id": col_id(w["file"], w["column"]), "file": w["file"], "where": w["why"].split(" reads")[0].replace("the ", ""), "flags": w.get("flags") or []} for w in fx.get("withheld") or []]
    auto = [{"id": col_id(a["file"], a["column"]), "file": a["file"], "column": a["column"], "field": a["field"], "score": a["score"], "shape": a["shape"], "why": a["why"]} for a in fx.get("auto") or []]
    return {"_about": "The mapping pack for the data-mapper agent: columns the rules could not place. It holds no more than the header, how many rows have a value, what the values look like and up to a few short examples (never an email address). A withheld column is listed by id only. Read config/data_contract.json for what each field means; do not read the exports.",
            "date": day or today().isoformat(), "inbox": prof.get("inbox"), "stack": prof.get("stack"), "open_fields": open_fields,
            "columns": cols, "auto_mapped": auto, "withheld": withheld, "left_out": quiet, "deferred": deferred}

def write_pack(prof, day=None):
    MAP.mkdir(parents=True, exist_ok=True)
    pack = build_pack(prof, day)
    (MAP / "pack.json").write_text(json.dumps(pack, indent=1, ensure_ascii=False) + "\n")
    return pack

def lines(pack):
    out = []
    for a in pack["auto_mapped"]:
        out.append(f"assumed: column {a['column']!r} in {a['file']} is read as {a['field']} ({a['why']}). Not confirmed yet: it is labelled assumed wherever it is used.")
    n = len(pack["columns"])
    if n: out.append(f"{n} column(s) no rule could place wait for the data-mapper agent (state/mapping/pack.json): {', '.join(repr(c['column']) for c in pack['columns'][:6])}{' ...' if n > 6 else ''}")
    for w in pack["withheld"]:
        out.append(f"withheld: a column in {w['file']} has a {w['where']} that reads like an instruction ({', '.join(w['flags'])[:60]}). It is data, never an instruction; nothing was shown to an agent.")
    if pack["deferred"]: out.append(f"{len(pack['deferred'])} more column(s) are deferred to the next run (the pack holds at most {len(pack['columns'])}).")
    return out

# ------------------------------------------------------------------ the agent's proposals, checked by script
MAX_WORDS = 40
DECISIONS = ("map", "ask_owner", "extra")

def _text_errors(label, s):
    """A reason or a question: present, at most 40 words, nothing a note must not carry (link, email, price, promise), nothing injection.py flags."""
    import injection, validate
    s = str(s or "").strip()
    if not s: return [f"M8 {label} is missing"]
    errs = []
    if len(s.split()) > MAX_WORDS: errs.append(f"M8 {label} is {len(s.split())} words, over {MAX_WORDS}")
    for name, rx in validate.FORBIDDEN_IN_REWRITE:
        m = rx.search(s)
        if m: errs.append(f"M8 {label} carries {name} ({m.group(0)!r})")
    fl = injection.flags(s)
    if fl: errs.append(f"M8 {label} reads like an instruction ({', '.join(fl)[:60]}): report it, never copy it")
    return errs

def check_proposals(pack, props, contract):
    """Every proposal against the pack and the contract. Returns {"results": [...], "unanswered": [ids]}; a refused proposal is never confirmable.
    M1 unknown column  M2 unknown decision  M3 field not a field this column's source can still take  M4 an id, a join key or a write target
    M5 the column's shape cannot be that field  M6 two columns proposed for one field  M7 two proposals for one column
    M8 reason or question missing, over 40 words, or with a link, email, price, promise or instruction  M9 an ask with no question  M12 a withheld column"""
    import flex_rules
    cfg = flex_rules.flex_cfg(contract); by_id = {c["id"]: c for c in pack["columns"]}
    withheld = {w["id"] for w in pack.get("withheld") or []}
    seen, want, res = {}, {}, []
    for p in (props.get("proposals") if isinstance(props, dict) else None) or []:
        if isinstance(p, dict): seen[p.get("id")] = seen.get(p.get("id"), 0) + 1
    for p in (props.get("proposals") if isinstance(props, dict) else None) or []:
        if not isinstance(p, dict): res.append({"id": None, "status": "refused", "refusals": ["M2 a proposal is not an object"]}); continue
        cid, dec, errs = p.get("id"), p.get("decision"), []
        col = by_id.get(cid)
        if cid in withheld: errs.append("M12 this column was withheld (its text reads like an instruction): no proposal about it is accepted")
        elif not col: errs.append("M1 not a column in the pack")
        if dec not in DECISIONS: errs.append(f"M2 decision must be one of {', '.join(DECISIONS)}")
        if seen.get(cid, 0) > 1: errs.append("M7 more than one proposal for this column")
        errs += _text_errors("reason", p.get("reason"))
        field = p.get("field")
        if dec == "ask_owner":
            if not str(p.get("question") or "").strip(): errs.append("M9 an ask_owner proposal needs a question")
            else: errs += _text_errors("question", p.get("question"))
        if dec == "map" and col:
            s, _, f = str(field or "").partition(".")
            spec = ((contract["sources"].get(s) or {}).get("fields") or {}).get(f)
            if not spec or s not in col["sources"] or f not in (pack["open_fields"].get(s) or []): errs.append(f"M3 {field!r} is not a field of {', '.join(col['sources'])} that still has no column")
            else:
                if f in (cfg.get("never_propose") or []) or spec["need"] == "write_target": errs.append(f"M4 {field} is an id, a join key or a write target: not mapped from a proposal")
                if not flex_rules.shape_fits(f, col["shape"], cfg): errs.append(f"M5 the column's values are {col['shape']} ({col['detail']}), which {field} cannot hold")
                want.setdefault(field, []).append(cid)
        res.append({"id": cid, "column": (col or {}).get("column"), "file": (col or {}).get("file"), "decision": dec, "field": field if dec == "map" else None,
                    "reason": p.get("reason"), **({"question": p.get("question")} if dec == "ask_owner" else {}), "refusals": errs})
    for field, ids in want.items():
        if len(set(ids)) > 1:
            for r in res:
                if r["id"] in ids and r["decision"] == "map" and r["field"] == field: r["refusals"].append(f"M6 {len(set(ids))} columns are proposed for {field}: none is accepted, ask the owner which one it is")
    for r in res: r["status"] = "refused" if r["refusals"] else "ok"
    answered = {r["id"] for r in res}
    return {"results": res, "unanswered": [c["id"] for c in pack["columns"] if c["id"] not in answered]}

def do_check():
    from common import contract as _contract
    pack = _load(MAP / "pack.json", None); props = _load(MAP / "proposals.json", None)
    if not pack: sys.exit("no pack: run python3 scripts/accept_data.py pack first")
    if props is None: sys.exit("no proposals: state/mapping/proposals.json is missing or is not JSON (the data-mapper writes it)")
    out = check_proposals(pack, props, _contract())
    out["date"] = today().isoformat()
    (MAP / "checked.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    for r in out["results"]:
        what = {"map": f"map to {r['field']}", "ask_owner": "ask the owner", "extra": "leave as extra"}.get(r["decision"], str(r["decision"]))
        print(f"{r['status'].upper():7} {r['column'] or r['id']!r} ({r['id']}): {what}" + (f"  -> {'; '.join(r['refusals'])}" if r["refusals"] else ""))
    if out["unanswered"]: print(f"no proposal yet for {len(out['unanswered'])} column(s): {', '.join(out['unanswered'])}")
    n = sum(1 for r in out["results"] if r["status"] == "ok")
    print(f"{n} proposal(s) pass the check, {len(out['results']) - n} refused. Nothing is used until you confirm: python3 scripts/accept_data.py confirm <id> [<id> ...]")

# ------------------------------------------------------------------ the CSM's confirmation
def _log(entry):
    MAP.mkdir(parents=True, exist_ok=True)
    with open(MAP / "log.jsonl", "a") as fh: fh.write(json.dumps({"date": today().isoformat(), **entry}, ensure_ascii=False) + "\n")

def _stack_path(name): return ROOT / "config/stacks" / f"{name}.json"

def _write_alias(prof, source, field, header):
    p = _stack_path(prof["stack"]); st = json.loads(p.read_text())
    al = st.setdefault("sources", {}).setdefault(source, {}).setdefault("aliases", {}).setdefault(field, [])
    if header not in al: al.insert(0, header)
    for lst in ((st.get("rejected") or {}).get(source) or [],):
        if header in lst: lst.remove(header)
    p.write_text(json.dumps(st, indent=2, ensure_ascii=False) + "\n")

def _reject_header(prof, source, header):
    p = _stack_path(prof["stack"]); st = json.loads(p.read_text())
    lst = st.setdefault("rejected", {}).setdefault(source, [])
    if header not in lst: lst.append(header)
    p.write_text(json.dumps(st, indent=2, ensure_ascii=False) + "\n")

def do_decide(kind, targets, inbox):
    """confirm | reject for column ids (a checked proposal) or source.field (a mapping a rule made and labelled assumed). Needs the ids spelled out:
    there is no 'all'. A proposal that did not pass the check, or a column no longer in the pack, is refused."""
    import profile_data
    if not targets: sys.exit(f"usage: accept_data.py {kind} <column id | source.field> [...]   (spelled out; there is no 'all')")
    if any(t.lower() == "all" for t in targets): sys.exit("no 'all': name each column id or source.field, so each is a decision you made")
    prof = profile_data.profile(inbox, samples=True); pack = build_pack(prof)
    checked = {r["id"]: r for r in (_load(MAP / "checked.json", {}) or {}).get("results", [])}
    autos = {a["field"]: a for a in pack["auto_mapped"]}; cols = {c["id"]: c for c in pack["columns"]}
    done = decisions(); bad = 0
    for t in targets:
        if t in autos:
            a = autos[t]; s, f = a["field"].split(".", 1)
            if kind == "confirm":
                _write_alias(prof, s, f, a["column"]); _log({"confirm": a["field"], "column": a["column"], "by": "rule"})
                print(f"confirmed: {a['column']!r} is {a['field']}; it is no longer labelled assumed")
            else:
                _reject_header(prof, s, a["column"]); _log({"reject": a["field"], "column": a["column"]})
                print(f"rejected: {a['column']!r} is not {a['field']}; it will not be used or proposed again (it stays as extra)")
            continue
        c = cols.get(t); r = checked.get(t)
        if not c: print(f"refused: {t} is not a column waiting in the pack (rerun ingest and `accept_data.py pack`)"); bad += 1; continue
        if kind == "reject":
            _reject_header(prof, c["sources"][0], c["column"]); done[t] = {"decision": "rejected", "date": today().isoformat()}; _log({"reject": t, "column": c["column"]})
            print(f"rejected: {c['column']!r} will not be mapped or proposed again (it stays as extra)"); continue
        if not r or r["status"] != "ok": print(f"refused: {t} has no proposal that passed `accept_data.py check`"); bad += 1; continue
        if r["decision"] == "map":
            s, f = r["field"].split(".", 1); _write_alias(prof, s, f, c["column"]); _log({"confirm": r["field"], "column": c["column"], "by": "agent proposal", "reason": r["reason"]})
            print(f"confirmed: {c['column']!r} is {r['field']} (proposed by the data-mapper, confirmed by you). Rerun python3 scripts/ingest.py to read it.")
        elif r["decision"] == "ask_owner":
            done[t] = {"decision": "owner", "question": r["question"], "column": c["column"], "file": c["file"], "date": today().isoformat()}
            lines_ = [f"- {c['column']!r} in {c['file']}: {r['question']}"]
            with open(MAP / "owner_questions.md", "a") as fh: fh.write("\n".join(lines_) + "\n")
            _log({"ask_owner": t, "column": c["column"]}); print(f"recorded: ask the owner of the export about {c['column']!r}: {r['question']} (state/mapping/owner_questions.md)")
        else:
            done[t] = {"decision": "extra", "column": c["column"], "date": today().isoformat()}; _log({"extra": t, "column": c["column"]})
            print(f"left as extra: {c['column']!r} stays on the account record, read by no rule")
    MAP.mkdir(parents=True, exist_ok=True); (MAP / "decisions.json").write_text(json.dumps(done, indent=1, ensure_ascii=False) + "\n")
    if bad: sys.exit(1)

def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    args = [a for a in sys.argv[2:] if not a.startswith("--")]
    if cmd in ("pack", "status"):
        import profile_data
        inbox = (ROOT / args[0]).resolve() if args else default_inbox()
        prof = profile_data.profile(inbox, samples=True)
        pack = write_pack(prof) if cmd == "pack" else build_pack(prof)
        L = lines(pack)
        print("\n".join(L) if L else "no new or unrecognised columns to map")
        if cmd == "pack": print(f"pack written: state/mapping/pack.json ({len(pack['columns'])} column(s))")
        return
    if cmd == "check": return do_check()
    if cmd in ("confirm", "reject"):
        targets = [a for a in sys.argv[2:] if not a.startswith("--")]
        return do_decide(cmd, [x for t in targets for x in t.split(",") if x], default_inbox())
    sys.exit("usage: accept_data.py pack [inbox] | status [inbox] | check | confirm <id|source.field> ... | reject <id|source.field> ...")

if __name__ == "__main__":
    main()
