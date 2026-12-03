#!/usr/bin/env python3
"""Which account ids meet across the sources of an inbox, and how far back each source reaches.

Usage: python3 scripts/join_report.py <inbox> --stack <name> [--out state/join_report.json]

Uses profile_data's mapping (the stack file's files and aliases), so a renamed header is found the same way ingest finds it.
For every source that carries an account id (a company id for tasks, activities and plans) it reports, both ways:
  - ids present in the source and absent from the account list ("orphans": the rows would join to nothing);
  - accounts in the account list absent from the source ("uncovered": no rows for them);
with the count and up to 20 ids each. Company ids are translated to account ids through gs_company where it maps them.
For every dated source it reports its own "as of" (newest date), its earliest date and its depth (distinct dates), and the
overlap of all dated series (latest start to earliest end): a finding that joins two sources is only valid inside it.
Nothing is dropped silently: blank ids, unreadable dates and absent sources are counted and named.
Writes JSON and prints a short plain-language summary. Exit 0 always, unless the stack or the inbox cannot be read.
"""
import csv, json, sys
from pathlib import Path
from common import ROOT, flag, parse_date, read_csv, plain_name
from common import plural as count_noun
import profile_data

ID_FIELD = {"gs_company": "account_id", "contact": "account_id", "subscription": "account_id", "opportunity": "account_id", "telemetry": "account_id",
            "feature": "account_id", "case": "account_id", "call": "account_id", "gs_cta": "company_gsid", "gs_timeline": "company_gsid", "gs_plan": "company_gsid"}
# The column that dates each source's rows: the first contract field that is mapped, else a raw header the Tableau extracts use.
DATE_FIELDS = {"telemetry": ["snapshot_date"], "case": ["created"], "gs_timeline": ["date"], "gs_cta": ["created", "due_date"], "call": ["date"],
               "contact": ["last_activity"], "opportunity": ["last_activity"]}
RAW_DATE = {"feature": ["As Of Date", "as_of", "As Of"]}
LIMIT = 20

def read(path):
    """Through the one CSV reader (common.read_csv): a byte-order mark, semicolons or tabs and stray spaces in headers read as ingest reads them."""
    return read_csv(path)[1]

def main():
    skip = {i + 1 for i, a in enumerate(sys.argv) if a in ("--out", "--stack")}
    args = [a for i, a in enumerate(sys.argv) if i > 0 and not a.startswith("--") and i not in skip]
    if not args: sys.exit("usage: join_report.py <inbox> --stack <name> [--out state/join_report.json]")
    inbox = Path(args[0]) if Path(args[0]).is_absolute() else (ROOT / args[0]).resolve()
    if not inbox.is_dir(): sys.exit(f"STOP: {inbox} is not a folder")
    prof = profile_data.profile(inbox, flag(sys.argv, "--stack"))      # exits when the stack file cannot be read
    out = Path(flag(sys.argv, "--out", "state/join_report.json")); out = out if out.is_absolute() else ROOT / out

    cols = lambda s: {f: v["column"] for f, v in prof["sources"][s]["fields"].items() if v.get("column")}
    data = {s: read(inbox / i["file"]) for s, i in prof["sources"].items() if i["present"] and not i["file"].endswith(("/", ".json"))}
    acc_col = cols("account").get("id") if "account" in data else None
    if not acc_col: sys.exit("STOP: no account list could be read, so there is nothing to join against.")
    accounts = {r[acc_col].strip() for r in data["account"] if r[acc_col].strip()}
    gs_map = {}
    if "gs_company" in data and {"account_id", "gsid"} <= set(cols("gs_company")):
        c = cols("gs_company"); gs_map = {r[c["gsid"]].strip(): r[c["account_id"]].strip() for r in data["gs_company"] if r[c["gsid"]].strip()}

    report, dated = {}, {}
    for s, info in prof["sources"].items():
        if s == "account": continue
        if not info["present"]:
            report[s] = {"present": False, "note": info.get("note") or "no file found for this source"}; continue
        if s not in data: report[s] = {"present": True, "note": "not a table; not joined", "file": info["file"]}; continue
        c, rows = cols(s), data[s]; idf = ID_FIELD.get(s); entry = {"present": True, "file": info["file"], "rows": len(rows)}
        if idf and idf in c:
            raw = [r[c[idf]].strip() for r in rows]
            translated = idf == "company_gsid" and bool(gs_map)
            via = (prof.get("join_keys") or {}).get(s)      # keyed by another column of the account file (a workspace or CS-platform id)
            vmap = {(r.get(via) or "").strip(): r[acc_col].strip() for r in data["account"] if (r.get(via) or "").strip()} if via else {}
            nmc = cols("account").get("name"); pl = plain_name
            nmap = {pl(r.get(nmc)): r[acc_col].strip() for r in data["account"] if (r.get(nmc) or "").strip()} if nmc and (prof.get("joined_by_name") or {}).get(s, True) else {}
            ids = {gs_map.get(v, v) if translated else vmap.get(v) or (v if v in accounts else nmap.get(pl(v), v)) for v in raw if v}      # an id, else the account's name (as ingest joins)
            orphans, uncovered = sorted(ids - accounts), sorted(accounts - ids)
            entry.update(id_field=idf, id_column=c[idf], translated_through_gs_company=translated, **({"joined_through_account_column": via} if via else {}), blank_ids=sum(1 for v in raw if not v), distinct_ids=len(ids),
                         in_source_not_in_accounts={"count": len(orphans), "ids": orphans[:LIMIT]},
                         accounts_not_in_source={"count": len(uncovered), "ids": uncovered[:LIMIT]})
        elif s != "gs_company": entry["note"] = "no account id column mapped; not joined"
        dcol = next((c[f] for f in DATE_FIELDS.get(s, []) if f in c), None) or next((h for h in RAW_DATE.get(s, []) if rows and h in rows[0]), None)
        if dcol:
            parsed = [parse_date(r.get(dcol)) for r in rows]; good = sorted({d for d in parsed if d})
            entry.update(date_column=dcol, as_of=good[-1].isoformat() if good else None, earliest=good[0].isoformat() if good else None, depth=len(good),
                         unreadable_dates=sum(1 for r, d in zip(rows, parsed) if (r.get(dcol) or "").strip() and not d), blank_dates=sum(1 for r in rows if not (r.get(dcol) or "").strip()))
            if good and s in ("telemetry", "case", "gs_timeline", "gs_cta", "call"): dated[s] = (good[0], good[-1])
            if s == "gs_cta" and dcol == c.get("due_date"): entry["date_note"] = "due dates (no created date is mapped), so as_of can lie in the future"
        else: entry["date_column"] = None
        if not rows: entry["note"] = "header only: the source is present with no records (not a missing source)"
        report[s] = entry
    overlap = None
    if len(dated) > 1:
        lo, hi = max(v[0] for v in dated.values()), min(v[1] for v in dated.values())
        overlap = {"from": lo.isoformat(), "to": hi.isoformat(), "sources": sorted(dated)} if lo <= hi else {"from": None, "to": None, "sources": sorted(dated), "note": "the dated sources do not overlap"}
    result = {"inbox": prof["inbox"], "stack": prof["stack"], "account_count": len(accounts), "sources": report, "overlap": overlap,
              "note": "Ids are compared as written; case and spacing are not normalised. Telemetry, tickets, activities and tasks are dated by their own columns."}
    out.parent.mkdir(parents=True, exist_ok=True); out.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")

    print(f"Join report: {prof['inbox']} [{prof['stack']}], {len(accounts)} accounts in the account list.")
    for s, e in report.items():
        if not e["present"]: print(f"  {s}: not present ({e['note']})"); continue
        line = f"  {s}: {e.get('rows', '?')} rows"
        if "in_source_not_in_accounts" in e:
            o, u = e["in_source_not_in_accounts"], e["accounts_not_in_source"]
            line += f"; {count_noun(o['count'], 'id')} not in the account list" + (f" ({', '.join(o['ids'][:5])})" if o["count"] else "") + f"; {count_noun(u['count'], 'account')} with no rows" + (f" ({', '.join(u['ids'][:5])})" if u["count"] else "")
            if e["blank_ids"]: line += f"; {count_noun(e['blank_ids'], 'row')} with a blank id"
        if e.get("as_of"): line += f"; as of {e['as_of']}, from {e['earliest']}, {count_noun(e['depth'], 'distinct date')}"
        print(line)
    if overlap: print(f"  overlap of dated sources: {overlap['from']} to {overlap['to']}" if overlap["from"] else "  dated sources do not overlap")
    print(f"Written to {out}")

if __name__ == "__main__":
    main()
