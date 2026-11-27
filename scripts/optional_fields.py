#!/usr/bin/env python3
"""List the optional data fields your exports lack: where each could come from and which checks it would switch on.

Usage: python3 scripts/optional_fields.py [inbox_dir] [--stack <name>] [--md | --json] [--limit N]

Read-only: it compares your exports with config/data_contract.json (the same comparison scripts/profile_data.py makes) and writes nothing.
Nothing here is required. Every use case that cannot run says "not assessed" and keeps saying it until the field arrives; this list only
shows what adding a field would buy, cheapest first (a field on a file you already export comes before a new export). A field the pack cannot
read at all (an account id or name) is a blocker, not an optional field, and is not listed here: scripts/profile_data.py names it.
"""
import json, sys
from pathlib import Path
from common import default_inbox, contract as _contract, ROOT
from profile_data import profile

GROUP = ("required_for", "improves")

def ref_fields(uc):
    """(fields the check needs, fields that make it better) as 'source.field' strings."""
    need = []
    for k in ("requires", "alt_requires", "one_count_requires", "notes_requires"):
        for m in uc.get(k) or []:
            if m not in need: need.append(m)
    return need, [m for m in uc.get("improves") or []]

def build(inbox, stack=None):
    p = profile(inbox, stack); con = _contract(root=ROOT)
    status = {c["id"]: c for c in p["use_cases"]}
    ucs = {u["id"]: u for u in con["use_cases"]}
    rows = []
    for sname, info in p["sources"].items():
        spec = con["sources"].get(sname) or {}
        for f, v in info["fields"].items():
            if v.get("present") or v.get("need") not in ("core", "useful"): continue
            key = f"{sname}.{f}"
            if key in p["derived"]: continue                    # the pack already works it out from another column, and says so
            on, better = [], []
            for uid, uc in ucs.items():
                need, imp = ref_fields(uc); st = status.get(uid) or {}
                label = {"id": uid, "name": st.get("name") or uc.get("name"), "status_now": st.get("status"), **({"trigger_built": False} if uc.get("built") is False else {})}
                if key in need and st.get("status") in ("inactive", "degraded"): on.append(label)
                elif key in imp and st.get("status") != "inactive": better.append(label)
            fd = (spec.get("fields") or {}).get(f) or {}
            rows.append({"field": key, "source_present": bool(info["present"]), "usually_called": (fd.get("aliases") or [])[:4], "where_from": spec.get("system") or "not available",
                         "file": info["file"], "switches_on": on, "improves": better, "note": fd.get("note") or "", "if_absent": (con.get("derivations") or {}).get(key) or ""})
    # a field that switches on a check comes first, then one that improves checks, then context only; a field on a file you already export before a new file
    rows.sort(key=lambda r: (-(len([x for x in r["switches_on"] if x.get("trigger_built", True)])), -len(r["improves"]), not r["source_present"], r["field"]))
    return {"inbox": p["inbox"], "stack": p["stack"], "never_required": True, "fields": rows, "summary": p["summary"]}

def to_md(r, limit=None):
    L = [f"# Optional fields your exports lack ({r['inbox']}, stack {r['stack']})", "",
         "None of these is required. A check whose data is missing is named \"not assessed\" and never guessed. Cheapest first: a column on a file you already export, then a new export.", ""]
    rows = r["fields"][:limit] if limit else r["fields"]
    if not rows: L.append("Nothing optional is missing: every core and useful field the pack reads is present or worked out from another column.")
    for x in rows:
        live = [c for c in x["switches_on"] if c.get("trigger_built", True)]
        unb = [c for c in x["switches_on"] if not c.get("trigger_built", True)]
        L.append(f"## {x['field']}" + ("" if x["source_present"] else "  (its whole file is missing)"))
        L.append(f"- Could come from: {x['where_from']} (file {x['file']}); usually called: {', '.join(x['usually_called']) or 'not available'}")
        L.append("- Switches on: " + ("; ".join(f"{c['id']} {c['name']} ({c['status_now']} now)" for c in live) if live else "no check on its own"))
        if unb: L.append("- Also needed by checks not built yet: " + ", ".join(c["id"] for c in unb))
        if x["improves"]: L.append("- Makes better: " + "; ".join(f"{c['id']} {c['name']}" for c in x["improves"]))
        if x["note"]: L.append(f"- Note: {x['note']}")
        if x["if_absent"]: L.append(f"- Until then: {x['if_absent']}")
        L.append("")
    if limit and len(r["fields"]) > limit: L.append(f"({len(r['fields']) - limit} more; run without --limit)")
    return "\n".join(L).rstrip() + "\n"

def main():
    a = sys.argv[1:]; stack = None; limit = None; as_json = "--json" in a
    if "--stack" in a: i = a.index("--stack"); stack = a[i + 1]; a = a[:i] + a[i + 2:]
    if "--limit" in a: i = a.index("--limit"); limit = int(a[i + 1]); a = a[:i] + a[i + 2:]
    pos = [x for x in a if not x.startswith("--")]
    inbox = Path(pos[0]).resolve() if pos else default_inbox()
    if not inbox.is_dir(): sys.exit(f"{inbox} is not a folder. Pass the folder your exports are in.")
    r = build(inbox, stack)
    print(json.dumps({**r, "fields": r["fields"][:limit] if limit else r["fields"]}, indent=2) if as_json else to_md(r, limit))

if __name__ == "__main__":
    main()
