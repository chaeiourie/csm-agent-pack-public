#!/usr/bin/env python3
"""Who owns each account: the CSM column, and a filter on it. No model, nothing written.

Usage: python3 scripts/owners.py                     accounts by CSM (counts), and the accounts with no CSM on record
       python3 scripts/owners.py --csm "<name>"      that CSM's accounts (a part of the name is enough, any case)
       python3 scripts/owners.py --json

The account record has no CSM field (ingest.py reads the export's Owner column as the AE). So this reads the CSM from, in order:
  1. a `csm` key on the account record or its Gainsight block, when a later ingest carries one;
  2. an optional column in the Gainsight company export (header: CSM, CSM name, CSM owner, Customer Success Manager), matched by the
     Salesforce account id or by the account name.
No such column: every account is "not available" and the filter says so. It never guesses an owner from the AE column.
"""
import csv, json, re, sys
from common import ROOT, accounts, default_inbox, flag, plural as count_noun

NA = "not available"
HEADERS = ("csm", "csm name", "csm owner", "customer success manager", "customer success owner", "csm_name")
_cache = {}

def _norm(h): return re.sub(r"[\s_]+", " ", str(h or "").strip().lower())

def _export_map():
    """{account id or lower-cased name: csm} from the Gainsight company export, or {} when there is none or it has no CSM column."""
    key = str(default_inbox())
    if key in _cache: return _cache[key]
    out = {}
    p = default_inbox() / "gainsight/company.csv"
    try:
        if p.is_file():
            with p.open(encoding="utf-8-sig", newline="") as fh:
                rd = csv.DictReader(fh); cols = {_norm(h): h for h in (rd.fieldnames or [])}
                col = next((cols[h] for h in HEADERS if h in cols), None)
                idc = next((cols[h] for h in ("sfdc account id", "sfdc_account_id", "account id") if h in cols), None)
                namec = cols.get("name")
                for row in rd:
                    v = (row.get(col) or "").strip() if col else ""
                    if not v: continue
                    if idc and (row.get(idc) or "").strip(): out[row[idc].strip()] = v
                    if namec and (row.get(namec) or "").strip(): out[row[namec].strip().lower()] = v
    except (OSError, csv.Error, UnicodeDecodeError): out = {}
    _cache[key] = out
    return out

def csm_of(aid, acct=None):
    """The CSM on record for an account, or "not available"."""
    acct = acct or accounts().get(aid) or {}
    for v in (acct.get("csm"), (acct.get("gainsight") or {}).get("csm")):
        if isinstance(v, str) and v.strip(): return v.strip()
    m = _export_map()
    return m.get(aid) or m.get(str(acct.get("name") or "").strip().lower()) or NA

def owned_by(csm):
    """[(account_id, name)] whose CSM contains `csm` (case-insensitive), by name."""
    want = str(csm or "").strip().lower(); out = []
    for aid, a in accounts().items():
        o = csm_of(aid, a)
        if o != NA and want and want in o.lower(): out.append((aid, a.get("name") or aid))
    return sorted(out, key=lambda x: x[1].lower())

def by_csm():
    d = {}
    for aid, a in accounts().items(): d.setdefault(csm_of(aid, a), []).append((aid, a.get("name") or aid))
    return d

def main(argv):
    if any(a in ("-h", "--help") for a in argv): print(__doc__); return 0
    want = flag(argv, "--csm"); d = by_csm(); known = [k for k in d if k != NA]
    if want:
        rows = owned_by(want)
        if "--json" in argv: print(json.dumps(rows)); return 0
        if not known: print(f"CSM owner: {NA}. No CSM column was found in the Gainsight export, so accounts cannot be filtered by CSM. Add a column named CSM to data/inbox/gainsight/company.csv."); return 0
        print(f"{count_noun(len(rows), 'account')} with CSM matching '{want}':"); [print(f"- {n} ({a})") for a, n in rows]
        if not rows: print("Names on record: " + ", ".join(sorted(known)))
        return 0
    if "--json" in argv: print(json.dumps({k: [n for _, n in v] for k, v in d.items()})); return 0
    if not known: print(f"CSM owner: {NA} for all {sum(len(v) for v in d.values())} accounts (no CSM column in the Gainsight export)."); return 0
    for k, v in sorted(d.items(), key=lambda kv: (kv[0] == NA, kv[0])): print(f"{k}: {count_noun(len(v), 'account')}")
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
