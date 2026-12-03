#!/usr/bin/env python3
"""New or renamed columns: the mapping pack, the agent's proposals, the mechanical check and the CSM's confirmation.

  python3 scripts/accept_data.py pack [inbox]       rebuild state/mapping/pack.json from the exports (ingest does this on every run); prints the plain lines
  python3 scripts/accept_data.py status              the conflicts you must decide, the rule matches awaiting you, what waits for the data-mapper, what was withheld
  python3 scripts/accept_data.py check               check state/mapping/proposals.json (the data-mapper's) against the pack and the contract, one named reason per refusal
  python3 scripts/accept_data.py confirm <id> ...    YOUR decision on a rule match or a checked proposal: a map is written to the stack file; an ask or an extra is recorded
  python3 scripts/accept_data.py confirm <id>=<source.field>   your choice where there is a conflict (the column and the field you name; nothing else decides)
  python3 scripts/accept_data.py reject <id> ...     the column is never mapped or proposed again (it stays as extra)
  python3 scripts/accept_data.py move <account id>   YOUR confirmation of a white-glove-to-scale move the ingest held (scale opens sending); the next ingest applies it

A rule (scripts/flex_rules.py) can only PROPOSE a reading of a renamed column (a "rule match"). Every column the rules read or cannot place goes
into state/mapping/pack.json for the data-mapper agent, which reads only that pack and the data contract. The agent proposes; this script checks
each proposal and lists every conflict plainly; NOTHING from a renamed or new column is used until you confirm it. See docs/NEW_COLUMNS.md.
"""
import hashlib, json, re, sys
from pathlib import Path
from common import ROOT, today, default_inbox
from common import plural as count_noun

MAP = ROOT / "state/mapping"

def col_id(file, column):
    return "c" + hashlib.sha1(f"{file}|{column}".encode("utf-8")).hexdigest()[:8]

def _load(p, default):
    try: return json.loads(Path(p).read_text(encoding="utf-8"))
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
    for it in (fx.get("pack") or []) + (fx.get("matches") or []):
        cid = col_id(it["file"], it["column"])
        if cid in done: continue
        own_id = re.sub(r"[^a-z0-9]", "", it["column"].lower()) in ("id", "recordid", "rowid", "guid", "uuid") and it["field"] is not None
        named = bool(it["candidates"])      # a constant column whose name resembles a field is not dropped (an owner column with one owner in every row)
        if it["shape"] == "empty" or (it.get("distinct", 2) <= 1 and not named) or own_id:
            quiet.append({"id": cid, "file": it["file"], "column": it["column"], "why": "no values" if it["shape"] == "empty" else "the row's own id: it joins nothing" if own_id else "one value in every row: nothing to map"}); continue
        cols.append({"id": cid, "file": it["file"], "column": it["column"], "sources": it["sources"], "shape": it["shape"], "detail": it["detail"], "fill": it["fill"],
                     "distinct": it["distinct"], "samples": it.get("samples") or [], "candidates": it.get("candidates") or [],
                     **({"rule_reading": it["rule_reading"]} if it.get("rule_reading") else {"why_no_rule_reading": it["why"]})})
    cols.sort(key=lambda c: (-(c["candidates"][0]["score"] if c["candidates"] else 0), -c["distinct"], c["column"]))
    cap = cfg.get("max_pack_columns", 60)
    deferred = [{"id": c["id"], "file": c["file"], "column": c["column"]} for c in cols[cap:]]
    cols = cols[:cap]
    withheld = [{"id": col_id(w["file"], w["column"]), "file": w["file"], "where": w["why"].split(" reads")[0].replace("the ", ""), "flags": w.get("flags") or []} for w in fx.get("withheld") or []]
    return {"_about": "The mapping pack for the data-mapper agent: columns the rules could only propose a reading for (rule_reading) or could not place. Nothing here is used until the CSM confirms it. It holds no more than the header, how many rows have a value, what the values look like and up to a few short examples (never an email address). A withheld column is listed by id only. Read config/data_contract.json for what each field means; do not read the exports.",
            "date": day or today().isoformat(), "inbox": prof.get("inbox"), "stack": prof.get("stack"), "open_fields": open_fields,
            "columns": cols, "conflicts": find_conflicts(prof, cols, open_fields, cfg), "withheld": withheld, "left_out": quiet, "deferred": deferred}

def _strong(c, cfg):
    """The field a column clearly looks like: a rule's reading, else a top candidate at the rules' own bar. None when no field is clear."""
    if c.get("rule_reading"): return c["rule_reading"]["field"]
    cand = c.get("candidates") or []
    return cand[0]["field"] if cand and cand[0]["score"] >= cfg.get("auto_min_score", 0.67) else None

def find_conflicts(prof, cols, open_fields, cfg):
    """Conflicts the CSM must decide, each one plain: two columns for one field, one column for two fields, a column that looks like a field
    the CSM confirmed from another column earlier. Rule against agent is added by agent_conflicts after `check`."""
    out, by_field = [], {}
    confirmed = set()       # fields the CSM confirmed earlier (state/mapping/log.jsonl): a column that looks like one of them is a conflict; a field the contract already names is not
    try:
        for ln in (MAP / "log.jsonl").read_text(encoding="utf-8").splitlines():
            e = json.loads(ln)
            if e.get("confirm") and "." in str(e["confirm"]): confirmed.add(e["confirm"])
    except (OSError, ValueError): pass
    for c in cols:
        f = _strong(c, cfg)
        if not f: continue
        s, _, fld = f.partition(".")
        cur = ((prof["sources"].get(s) or {}).get("fields") or {}).get(fld) or {}
        if cur.get("present") and f in confirmed:
            out.append({"kind": "field_already_mapped", "columns": [c["id"]], "field": f, "text": f"column {c['column']!r} ({c['id']}) looks like {f}, which is already read from column {cur.get('column')!r}. "
                        f"Nothing is switched on its own: `reject {c['id']}` keeps {cur.get('column')!r}; to use {c['column']!r} instead, say so in /connect."})
        elif not cur.get("present"): by_field.setdefault(f, []).append(c)
        cand = c.get("candidates") or []
        if len(cand) > 1 and cand[0]["score"] >= cfg.get("auto_min_score", 0.67) and cand[0]["score"] - cand[1]["score"] < cfg.get("auto_margin", 0.25):
            out.append({"kind": "one_column_two_fields", "columns": [c["id"]], "fields": [cand[0]["field"], cand[1]["field"]],
                        "text": f"column {c['column']!r} ({c['id']}) fits both {cand[0]['field']} and {cand[1]['field']} about equally. Decide: `confirm {c['id']}={cand[0]['field']}`, `confirm {c['id']}={cand[1]['field']}`, or `reject {c['id']}`."})
    for f, cs in by_field.items():
        if len(cs) > 1:
            out.append({"kind": "two_columns_one_field", "columns": [c["id"] for c in cs], "field": f,
                        "text": f"columns {' and '.join(repr(c['column']) + ' (' + c['id'] + ')' for c in cs)} both look like {f}. Decide which one it is: "
                                + "; ".join(f"`confirm {c['id']}={f}`" for c in cs) + "; reject the other."})
    return out

def agent_conflicts(pack, checked):
    """A rule's reading of a column that the data-mapper's checked proposal disagrees with (a different field, an ask or an extra)."""
    out, by_id = [], {c["id"]: c for c in pack["columns"]}
    for r in (checked or {}).get("results") or []:
        c = by_id.get(r["id"])
        if not c or r.get("status") != "ok" or not c.get("rule_reading"): continue
        rf = c["rule_reading"]["field"]
        if r["decision"] == "map" and r["field"] == rf: continue
        what = f"map it to {r['field']}" if r["decision"] == "map" else "ask the owner" if r["decision"] == "ask_owner" else "leave it as extra"
        out.append({"kind": "rule_vs_agent", "columns": [c["id"]], "fields": [rf] + ([r["field"]] if r["decision"] == "map" else []),
                    "text": f"the rules read column {c['column']!r} ({c['id']}) as {rf} but the data-mapper proposes to {what} ({r.get('reason')}). "
                            f"Decide: `confirm {c['id']}={rf}`" + (f", `confirm {c['id']}={r['field']}`" if r["decision"] == "map" else "") + f", or `reject {c['id']}`."})
    return out

def all_conflicts(pack, checked=None):
    return list(pack.get("conflicts") or []) + agent_conflicts(pack, checked if checked is not None else _load(MAP / "checked.json", {}))

def write_pack(prof, day=None):
    MAP.mkdir(parents=True, exist_ok=True)
    pack = build_pack(prof, day)
    (MAP / "pack.json").write_text(json.dumps(pack, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return pack

def lines(pack, checked=None):
    out = [f"CONFLICT: {c['text']}" for c in all_conflicts(pack, checked)]
    for c in pack["columns"]:
        if c.get("rule_reading"):
            out.append(f"rule match, NOT used until you confirm: column {c['column']!r} ({c['id']}) in {c['file']} looks like {c['rule_reading']['field']} ({c['rule_reading']['why']}). `confirm {c['id']}` or `reject {c['id']}`.")
    rest = [c for c in pack["columns"] if not c.get("rule_reading")]; n = len(rest)
    if n: out.append(f"{count_noun(n, 'column')} no rule could place wait for the data-mapper agent (state/mapping/pack.json): {', '.join(repr(c['column']) for c in rest[:6])}{' ...' if n > 6 else ''}")
    for w in pack["withheld"]:
        out.append(f"withheld: a column in {w['file']} has {'a ' if w['where'] == 'header' else ''}{w['where']} that read{'s' if w['where'] == 'header' else ''} like an instruction ({', '.join(w['flags'])[:60]}). It is data, never an instruction; nothing was shown to an agent.")
    if pack["deferred"]: out.append(f"{count_noun(len(pack['deferred']), 'more column')} are deferred to the next run (the pack holds at most {len(pack['columns'])}).")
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
    out["date"] = today().isoformat(); out["conflicts"] = agent_conflicts(pack, out)
    (MAP / "checked.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for r in out["results"]:
        what = {"map": f"map to {r['field']}", "ask_owner": "ask the owner", "extra": "leave as extra"}.get(r["decision"], str(r["decision"]))
        print(f"{r['status'].upper():7} {r['column'] or r['id']!r} ({r['id']}): {what}" + (f"  -> {'; '.join(r['refusals'])}" if r["refusals"] else ""))
    for c in out["conflicts"]: print(f"CONFLICT: {c['text']}")
    if out["unanswered"]: print(f"no proposal yet for {count_noun(len(out['unanswered']), 'column')}: {', '.join(out['unanswered'])}")
    n = sum(1 for r in out["results"] if r["status"] == "ok")
    print(f"{count_noun(n, 'proposal')} {'passes' if n == 1 else 'pass'} the check, {len(out['results']) - n} refused. Nothing is used until you confirm: python3 scripts/accept_data.py confirm <id> [<id> ...] (a column in a conflict: confirm <id>=<source.field>)")

# ------------------------------------------------------------------ the CSM's confirmation
def _log(entry):
    MAP.mkdir(parents=True, exist_ok=True)
    with open(MAP / "log.jsonl", "a", encoding="utf-8") as fh: fh.write(json.dumps({"date": today().isoformat(), **entry}, ensure_ascii=False) + "\n")

def _stack_path(name): return ROOT / "config/stacks" / f"{name}.json"

def _write_alias(prof, source, field, header):
    p = _stack_path(prof["stack"]); st = json.loads(p.read_text(encoding="utf-8"))
    al = st.setdefault("sources", {}).setdefault(source, {}).setdefault("aliases", {}).setdefault(field, [])
    if header not in al: al.insert(0, header)
    for lst in ((st.get("rejected") or {}).get(source) or [],):
        if header in lst: lst.remove(header)
    p.write_text(json.dumps(st, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

def _reject_header(prof, source, header):
    p = _stack_path(prof["stack"]); st = json.loads(p.read_text(encoding="utf-8"))
    lst = st.setdefault("rejected", {}).setdefault(source, [])
    if header not in lst: lst.append(header)
    p.write_text(json.dumps(st, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

def _choose(prof, pack, cid, c, field, done):
    """confirm <id>=<source.field>: the CSM's own choice of field for one column, where a conflict leaves it open."""
    import flex_rules
    from common import contract as _contract
    cfg = flex_rules.flex_cfg(_contract()); s_, _, f = field.partition(".")
    spec = ((_contract()["sources"].get(s_) or {}).get("fields") or {}).get(f)
    if not spec or s_ not in c["sources"] or f not in (pack["open_fields"].get(s_) or []):
        print(f"refused: {field!r} is not a field of {', '.join(c['sources'])} that still has no column"); return False
    if f in (cfg.get("never_propose") or []) or spec["need"] == "write_target": print(f"refused: {field} is an id, a join key or a write target"); return False
    if not flex_rules.shape_fits(f, c["shape"], cfg): print(f"refused: the column's values are {c['shape']} ({c['detail']}), which {field} cannot hold"); return False
    _write_alias(prof, s_, f, c["column"]); _log({"confirm": field, "column": c["column"], "by": "csm choice in a conflict"})
    print(f"confirmed: {c['column']!r} is {field} (your choice). Rerun python3 scripts/ingest.py to read it; it is read from then on, not before."); return True

def do_decide(kind, targets, inbox):
    """confirm | reject for column ids (a rule match or a checked proposal), source.field (a rule match), or id=source.field (your choice in a conflict).
    Needs the ids spelled out: there is no 'all'. A column in a conflict is never confirmed by id alone; a proposal that did not pass the check, or a
    column no longer in the pack, is refused."""
    import profile_data
    if not targets: sys.exit(f"usage: accept_data.py {kind} <column id | source.field | id=source.field> [...]   (spelled out; there is no 'all')")
    if any(t.lower() == "all" for t in targets): sys.exit("no 'all': name each column id or source.field, so each is a decision you made")
    prof = profile_data.profile(inbox, samples=True); pack = build_pack(prof)
    checked = _load(MAP / "checked.json", {}) or {}; res = {r["id"]: r for r in checked.get("results", [])}
    cols = {c["id"]: c for c in pack["columns"]}; conf = all_conflicts(pack, checked)
    inconf = {}
    for k in conf:
        for i in k["columns"]: inconf.setdefault(i, []).append(k)
    done = decisions(); bad = 0
    for t in targets:
        choice = None
        if "=" in t: t, _, choice = t.partition("=")
        if t not in cols:
            byf = [c["id"] for c in cols.values() if (c.get("rule_reading") or {}).get("field") == t]
            if len(byf) == 1: t = byf[0]
            elif len(byf) > 1: print(f"refused: {len(byf)} columns look like {t} ({', '.join(byf)}): that is a conflict, choose with confirm <id>={t}"); bad += 1; continue
        c = cols.get(t); r = res.get(t)
        if not c: print(f"refused: {t} is not a column waiting in the pack (rerun ingest and `accept_data.py pack`)"); bad += 1; continue
        if kind == "reject":
            _reject_header(prof, c["sources"][0], c["column"]); done[t] = {"decision": "rejected", "date": today().isoformat()}; _log({"reject": t, "column": c["column"]})
            print(f"rejected: {c['column']!r} will not be mapped or proposed again (it stays as extra)"); continue
        if choice:
            if not _choose(prof, pack, t, c, choice, done): bad += 1
            continue
        if t in inconf:
            print(f"refused: {c['column']!r} ({t}) is in a conflict, so no default is taken for you:"); [print(f"  CONFLICT: {k['text']}") for k in inconf[t]]; bad += 1; continue
        rr = c.get("rule_reading")
        if r and r["status"] == "ok":
            if r["decision"] == "map":
                s_, f = r["field"].split(".", 1); _write_alias(prof, s_, f, c["column"]); _log({"confirm": r["field"], "column": c["column"], "by": "agent proposal" + (" and rule agree" if rr else ""), "reason": r["reason"]})
                print(f"confirmed: {c['column']!r} is {r['field']} (proposed by the data-mapper, confirmed by you). Rerun python3 scripts/ingest.py to read it.")
            elif r["decision"] == "ask_owner":
                done[t] = {"decision": "owner", "question": r["question"], "column": c["column"], "file": c["file"], "date": today().isoformat()}
                with open(MAP / "owner_questions.md", "a", encoding="utf-8") as fh: fh.write(f"- {c['column']!r} in {c['file']}: {r['question']}\n")
                _log({"ask_owner": t, "column": c["column"]}); print(f"recorded: ask the owner of the export about {c['column']!r}: {r['question']} (state/mapping/owner_questions.md)")
            else:
                done[t] = {"decision": "extra", "column": c["column"], "date": today().isoformat()}; _log({"extra": t, "column": c["column"]})
                print(f"left as extra: {c['column']!r} stays on the account record, read by no rule")
        elif rr:
            s_, f = rr["field"].split(".", 1); _write_alias(prof, s_, f, c["column"]); _log({"confirm": rr["field"], "column": c["column"], "by": "rule match"})
            print(f"confirmed: {c['column']!r} is {rr['field']} (a rule's reading, confirmed by you). Rerun python3 scripts/ingest.py to read it.")
        else: print(f"refused: {t} has no proposal that passed `accept_data.py check`"); bad += 1; continue
    MAP.mkdir(parents=True, exist_ok=True); (MAP / "decisions.json").write_text(json.dumps(done, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    if bad: sys.exit(1)

MOVES = MAP / "segment_moves.json"

def confirmed_moves():
    """{account id: the move the CSM confirmed (from, to, because, date)} for confirmations not yet applied. A confirmation is for that one move:
    once an ingest applies it, it is used; a later move needs a new confirmation."""
    return {m["account_id"]: m for m in (_load(MOVES, {}) or {}).get("moves") or [] if isinstance(m, dict) and m.get("account_id") and not m.get("applied")}

def same_move(confirmed, move):
    """True when the confirmation is for this move: the same from, to and reason."""
    return all(confirmed.get(k) == move.get(k) for k in ("from", "to", "because"))

def mark_applied(ids, day):
    cur = _load(MOVES, {}) or {}
    for m in cur.get("moves") or []:
        if m.get("account_id") in ids and not m.get("applied"): m["applied"] = day
    MAP.mkdir(parents=True, exist_ok=True); MOVES.write_text(json.dumps(cur, indent=1) + "\n", encoding="utf-8")

def do_move(ids):
    """Record the CSM's confirmation of held white-glove-to-scale moves. Only an account the last ingest held can be confirmed."""
    import glob
    held = {}
    for f in glob.glob(str(ROOT / "data/accounts/*.json")):
        a = _load(f, {})
        if a.get("segment_pending"): held[a["account_id"]] = (a.get("name"), a["segment_pending"])
    if not ids: sys.exit("usage: accept_data.py move <account id> ... (held moves: " + (", ".join(f"{k} ({v[0]})" for k, v in held.items()) or "none") + ")")
    cur = _load(MOVES, {}) or {}; moves = [m for m in cur.get("moves") or [] if isinstance(m, dict)]; bad = 0
    for i in ids:
        if i not in held: print(f"refused: {i} has no held move (held: {', '.join(held) or 'none'})"); bad += 1; continue
        p = held[i][1]
        moves = [m for m in moves if not (m.get("account_id") == i and not m.get("applied"))] + [
            {"account_id": i, "from": p.get("from", "white_glove"), "to": p.get("to", "scale"), "because": p.get("because"), "date": today().isoformat()}]
        print(f"confirmed: {held[i][0]} ({i}) moves to scale on the next ingest (python3 scripts/ingest.py). This confirms this one move; a later move is held again")
    MAP.mkdir(parents=True, exist_ok=True); MOVES.write_text(json.dumps({"moves": moves}, indent=1) + "\n", encoding="utf-8")
    if bad: sys.exit(1)

def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    args = [a for a in sys.argv[2:] if not a.startswith("--")]
    if cmd in ("pack", "status"):
        import profile_data
        inbox = (ROOT / args[0]).resolve() if args else default_inbox()
        prof = profile_data.profile(inbox, samples=True)
        pack = write_pack(prof) if cmd == "pack" else build_pack(prof)
        L = lines(pack, _load(MAP / "checked.json", {}))
        print("\n".join(L) if L else "no new or unrecognised columns to map")
        if cmd == "pack": print(f"pack written: state/mapping/pack.json ({count_noun(len(pack['columns']), 'column')})")
        return
    if cmd == "check": return do_check()
    if cmd == "move": return do_move(args)
    if cmd in ("confirm", "reject"):
        targets = [a for a in sys.argv[2:] if not a.startswith("--")]
        return do_decide(cmd, [x for t in targets for x in t.split(",") if x], default_inbox())
    sys.exit("usage: accept_data.py pack [inbox] | status [inbox] | check | confirm <id|source.field|id=source.field> ... | reject <id|source.field> ... | move <account id> ...")

if __name__ == "__main__":
    main()
