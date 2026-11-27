#!/usr/bin/env python3
"""New or renamed columns: the mapping pack, the agent's proposals, the mechanical check and the CSM's confirmation.

  python3 scripts/accept_data.py pack [inbox]       rebuild state/mapping/pack.json from the exports (ingest does this on every run); prints the plain lines
  python3 scripts/accept_data.py status              what is assumed, what waits for the data-mapper, what waits for you, what was withheld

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
        if it["shape"] == "empty" or it.get("distinct", 2) <= 1 or own_id:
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
    sys.exit("usage: accept_data.py pack [inbox] | status [inbox]")

if __name__ == "__main__":
    main()
