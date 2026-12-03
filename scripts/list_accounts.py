#!/usr/bin/env python3
"""/list: filter the book and export the recipients to CSV. No model; sends nothing; writes only the CSV you ask for.

Usage: python3 scripts/list_accounts.py [filters] [--csv <path>] [--limit N]
  filters (all must hold):
    --segment scale|white_glove      --status red|yellow|green|green_expansion      --band green|yellow|orange|red
    --renewal-within DAYS            renewal date inside this many days (and not past)
    --no-active-30d                  no active units in the last 30 days (telemetry). This is the closest the exports have to "no login in 30 days":
                                     there is no login column, so the list says so and uses active units.
    --no-touch-days DAYS             no recorded CSM touch for this many days
    --min-arr N | --max-arr N        --country "<name>"      --csm "<name>"
Without --csv it prints the accounts. With --csv it writes account, segment, status, band, renewal, ARR, the recipient (the champion, else
the first active contact), and a "skipped" column when an account has no recipient or is on config/do_not_contact.json. A cell that starts
with = + - or @ is prefixed with an apostrophe, so a spreadsheet never runs it. The default CSV folder is state/lists/.
"""
import csv, json, re, sys
from common import ROOT, company, today, load_json, accounts, metrics, flag, plural as count_noun
import plain, owners

NA = "not available"
NEEDS_VALUE = ("--segment", "--status", "--band", "--renewal-within", "--no-touch-days", "--min-arr", "--max-arr", "--country", "--csm", "--csv", "--limit")

def V():
    u = company().get("unit") or {}
    return {"plural": u.get("plural", "units")}

def safe_cell(v):
    t = "" if v is None else str(v)
    return "'" + t if t[:1] in ("=", "+", "-", "@", "\t", "\r") else t

def recipient(a, dnc):
    """(contact, skipped reason or None): the champion, else the first active contact; never one that left, bounced or is do-not-contact."""
    cs = [c for c in a.get("contacts") or [] if c.get("email") and str(c.get("status") or "Active").lower() not in ("left", "inactive") and not c.get("email_bounced")]
    cs.sort(key=lambda c: 0 if c.get("role") == "Champion" else 1)
    if not cs: return None, "no contact with an email on record"
    c = cs[0]; em = c["email"].lower()
    if a["account_id"] in dnc["account_ids"] or em in dnc["emails"] or em.split("@")[-1] in dnc["domains"]: return None, "on the do-not-contact list"
    return c, None

def select(argv):
    day = today().isoformat(); h = (load_json(f"state/health/{day}.json") or {}).get("accounts") or {}
    rk = (load_json(f"state/risk/{day}.json") or {}).get("accounts") or {}
    rows = []
    for aid, a in accounts().items():
        m = metrics(aid) or {}; st = h.get(aid) or {}; band = (rk.get(aid) or {}).get("band") or st.get("risk_band"); arr = (a.get("arr") or {}).get("amount"); r = plain.renewal(aid)
        ok = True
        if flag(argv, "--segment") and a.get("segment") != flag(argv, "--segment"): ok = False
        if flag(argv, "--status") and st.get("status") != flag(argv, "--status"): ok = False
        if flag(argv, "--band") and band != flag(argv, "--band"): ok = False
        w = flag(argv, "--renewal-within")
        if w and not (r["days"] is not None and 0 <= r["days"] <= int(w)): ok = False
        if "--no-active-30d" in argv and not (m.get("active_30d") is not None and m["active_30d"] == 0): ok = False
        t = flag(argv, "--no-touch-days")
        if t and not (m.get("days_since_last_touch") is not None and m["days_since_last_touch"] >= int(t)): ok = False
        if flag(argv, "--min-arr") and not (arr is not None and arr >= float(flag(argv, "--min-arr"))): ok = False
        if flag(argv, "--max-arr") and not (arr is not None and arr <= float(flag(argv, "--max-arr"))): ok = False
        if flag(argv, "--country") and str(a.get("country") or "").lower() != flag(argv, "--country").lower(): ok = False
        if flag(argv, "--csm") and flag(argv, "--csm").lower() not in owners.csm_of(aid, a).lower(): ok = False
        if ok: rows.append((aid, a, m, st, band, r))
    return sorted(rows, key=lambda x: (x[1].get("name") or "").lower())

def main(argv):
    if any(a in ("-h", "--help") for a in argv): print(__doc__); return 0
    known = {"--no-active-30d", *NEEDS_VALUE}
    bad = [a for a in argv if a.startswith("--") and a not in known]
    if bad: print(f"STOP: unknown filter {bad[0]}. See --help."); return 2
    for k in ("--renewal-within", "--no-touch-days", "--limit"):
        if flag(argv, k) is not None and not str(flag(argv, k)).isdigit(): print(f"STOP: {k} needs a whole number, not {flag(argv, k)!r}."); return 2
    for k in ("--min-arr", "--max-arr"):
        try: float(flag(argv, k) or 0)
        except ValueError: print(f"STOP: {k} needs a number, not {flag(argv, k)!r}."); return 2
    rows = select(argv); path = flag(argv, "--csv"); lim = flag(argv, "--limit")
    print(f"{count_noun(len(rows), 'account')} {'matches' if len(rows) == 1 else 'match'}." + (" Note: the exports have no login data; 'no activity' here means no active " + V()['plural'] + " in 30 days." if "--no-active-30d" in argv else ""))
    if flag(argv, "--csm") and not [k for k in owners.by_csm() if k != owners.NA]: print(f"CSM owner: {NA} (no CSM column in the Gainsight export), so --csm matched nothing.")
    if not path:
        for aid, a, m, st, band, r in rows[: int(lim) if lim else 50]: print(f"- {a.get('name')} ({str(a.get('segment')).replace('_', ' ')}): {st.get('label', NA)}; {plain.renewal_text(r)}")
        if len(rows) > (int(lim) if lim else 50): print(f"and {len(rows) - (int(lim) if lim else 50)} more (use --csv to export all)")
        return 0
    dnc = {"account_ids": set(), "emails": set(), "domains": set()}
    d = load_json("config/do_not_contact.json") or {}
    for k in dnc: dnc[k] = {str(x).lower() if k != "account_ids" else str(x) for x in d.get(k) or []}
    base = (ROOT / "state/lists").resolve(); p = (base / path).resolve() if not path.startswith("/") else __import__("pathlib").Path(path).resolve()
    if path.startswith("state/lists/"): p = (ROOT / path).resolve()
    if base not in p.parents or p.suffix.lower() != ".csv":
        print(f"STOP: the CSV must be a .csv file inside state/lists/ (give a name like recipients.csv). Got {path!r}. Nothing written."); return 2
    p.parent.mkdir(parents=True, exist_ok=True); skipped = 0
    with p.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["account_id", "account", "segment", "status", "risk_band", "renewal_date", "days_to_renewal", "arr", "currency", "recipient_name", "recipient_role", "recipient_email", "skipped"])
        for aid, a, m, st, band, r in rows:
            c, why = recipient(a, dnc); skipped += 1 if why else 0; arr = a.get("arr") or {}
            w.writerow([safe_cell(x) for x in (aid, a.get("name"), a.get("segment"), st.get("label", NA), band or NA, r["date"] or NA, r["days"] if r["days"] is not None else NA, arr.get("amount", NA), arr.get("currency", NA),
                        f"{c.get('first_name') or ''} {c.get('last_name') or ''}".strip() if c else "", c.get("role") if c else "", c.get("email") if c else "", why or "")])
    print(f"Wrote {count_noun(len(rows), 'row')} to {p} ({skipped} with no usable recipient or on do-not-contact; they are listed with the reason). Nothing was sent.")
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
