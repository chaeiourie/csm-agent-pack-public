#!/usr/bin/env python3
"""Re-shape the fictional exports as another toolset would deliver them, to prove a stack file works.

Usage: python3 scripts/make_stack_export.py <stack> [out_dir]      default out: data/inbox_<stack>
Reads data/inbox through the default stack, then writes every source under the file name and column
headers the named stack (config/stacks/<stack>.json) declares, with its value maps reversed (P1 becomes
"Urgent" for HubSpot, "urgent" for Zendesk). A field the stack does not map is dropped, and a source it
marks absent is not written, exactly as that toolset would leave a gap. Transcripts, public profiles and
the weekly brief are copied as they are. A _stack file names the stack so the pipeline needs no flag.
A toolset that has fewer values than the default (Intercom: a conversation is priority or not) writes every value
its map cannot express as the one it would show (LOSSY below), so the reshaped export loses what the real one loses.
"""
import csv, json, shutil, sys
from pathlib import Path
from common import ROOT, contract as _contract
import profile_data

# Values a toolset cannot tell apart: a canonical value with no entry in the stack's value map is exported as this.
LOSSY = {"intercom": {"case.priority": "Not priority"}}

def canonical(inbox):
    """Every CSV source of the default export as rows under the contract's field names."""
    prof = profile_data.profile(inbox, "salesforce-gainsight"); out = {}
    for s, info in prof["sources"].items():
        if not info["present"] or info["file"].endswith(("/", ".json")): continue
        cols = {f: v["column"] for f, v in info["fields"].items() if v.get("column")}
        with (inbox / info["file"]).open(newline="", encoding="utf-8") as fh:
            out[s] = [{f: (r.get(c) or "") for f, c in cols.items()} for r in csv.DictReader(fh)]
    return out

def build(stack, out, st=None, src=None):
    src = src or ROOT / "data/inbox"; st = st or json.loads((ROOT / "config/stacks" / f"{stack}.json").read_text(encoding="utf-8"))
    contract = _contract()["sources"]; rows = canonical(src)
    shutil.rmtree(out, ignore_errors=True); out.mkdir(parents=True)
    if st.get("company_key") == "account_id":       # this toolset has one id for a company, not a CRM id and a CS-platform id
        gsid = {r["gsid"]: r["account_id"] for r in rows.get("gs_company", [])}
        for r in rows.get("gs_company", []): r["gsid"] = r["account_id"]
        for s in ("gs_cta", "gs_timeline", "gs_plan"):
            for r in rows.get(s, []): r["company_gsid"] = gsid.get(r["company_gsid"], r["company_gsid"])
    files = {}
    for s, rs in rows.items():
        over = st.get("sources", {}).get(s, {})
        if over.get("absent"): continue
        fname = over.get("file") or contract[s]["file"]
        head = {f: (over.get("aliases", {}).get(f) or [None])[0] for f in contract[s]["fields"]} if over else {f: ([f] + contract[s]["fields"][f]["aliases"])[1 if contract[s]["fields"][f]["aliases"] else 0] for f in contract[s]["fields"]}
        back = {f.split(".", 1)[1]: {v: k for k, v in m.items()} for f, m in st.get("value_maps", {}).items() if f.startswith(s + ".")}
        fill = {f.split(".", 1)[1]: v for f, v in LOSSY.get(stack, {}).items() if f.startswith(s + ".")}
        keyf = "id" if s == "account" else "account_id" if s == "gs_company" else None
        table = files.setdefault(fname, {"key": None, "rows": {}, "list": []})
        for r in rs:
            rec = {h: back.get(f, {}).get(r.get(f, ""), fill[f] if f in fill and r.get(f) else r.get(f, "")) for f, h in head.items() if h and f in r}
            if keyf and (table["key"] or len([x for x in st.get("sources", {}) if (st["sources"][x].get("file") == fname)]) > 1):
                table["key"] = True; table["rows"].setdefault(r[keyf], {}).update(rec)      # two sources share one file: merge by company
            else: table["list"].append(rec)
    for fname, t in files.items():
        data = list(t["rows"].values()) + t["list"]
        if not data: continue
        cols = list(dict.fromkeys(k for r in data for k in r))
        p = out / fname; p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=cols); w.writeheader(); w.writerows(data)
    for d in ("transcripts", "web", "brief"):
        if (src / d).is_dir(): shutil.copytree(src / d, out / d, dirs_exist_ok=True)
    idx = out / "transcripts/index.csv"
    if "call" in rows and st.get("sources", {}).get("call", {}).get("file") and idx.is_file(): idx.unlink()
    (out / "_stack").write_text(stack + "\n", encoding="utf-8")
    return sorted(str(p.relative_to(out)) for p in out.rglob("*.csv"))

if __name__ == "__main__":
    if len(sys.argv) < 2: sys.exit("usage: make_stack_export.py <stack> [out_dir]")
    out = (ROOT / (sys.argv[2] if len(sys.argv) > 2 else f"data/inbox_{sys.argv[1].replace('-', '_')}")).resolve()
    files = build(sys.argv[1], out)
    print(f"{sys.argv[1]}-shaped export -> {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}: {', '.join(files)}")
