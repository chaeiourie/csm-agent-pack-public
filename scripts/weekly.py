#!/usr/bin/env python3
"""The weekly path: ONE CSV of customer information -> accounts, what can be assessed, and this week's brief match. No model.

Usage: python3 scripts/weekly.py <customers.csv>        (python3 scripts/start.py <customers.csv> does the same)

The CSV is a spreadsheet export with columns such as account name, segment, ARR, renewal date, licensed and live
unit counts, products owned, competitors mentioned, health or NPS, CSM notes and main contact. Names and coverage vary: only a
name column is needed. Headers are matched to the data contract with the same name lists setup_stack.py uses (plus a few
spreadsheet words); a header that is not recognised goes to state/unmapped_headers.json and is listed, and a likely match
is shown as a guess and is not used. Nothing is guessed: a value the CSV does not carry stays "not available".

The CSV is split into a working inbox under state/weekly/inbox (Salesforce-style files with the contract's own column
names), then the usual scripts run on it: ingest, metrics, the candidate scripts that have the data they need, and
brief_match. The weekly brief is only read: a copy of the inbox's brief/week.json is placed beside the working files.
It writes only under data/accounts, data/metrics, signals/ and state/. It contacts nobody.
"""
import csv, json, re, shutil, subprocess, sys
from pathlib import Path
from common import candidates_kept, ROOT, company, today, parse_date, num, load_json, read_jsonl, vocab, expiring_deps, contract as _contract
from common import plural as count_noun
import profile_data, setup_stack

STACK = "salesforce-gainsight"
WORK = ROOT / "state/weekly/inbox"
slug = lambda s: re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")
# weekly field -> (contract source, contract field, spreadsheet words that mean it). Matching is on normalised headers.
FIELDS = {
    "name": ("account", "name", ["customer", "customername", "company", "companyname", "client", "clientname", "account", "organisation", "organization",
                                  "accountname", "orgname", "org", "organisationname", "organizationname"]),
    "id": ("account", "id", ["customerid", "companyid", "clientid", "crmid", "sfid", "ref"]),
    "segment": ("account", "segment", ["tier", "band", "csmsegment", "customersegment"]),
    "arr": ("account", "arr", ["annualrevenue", "annualvalue", "acv", "contractvalue", "annualcontractvalue", "annualrecurringrevenue"]),
    "currency": ("account", "currency", []),
    "renewal_date": ("account", "renewal_date", ["renewal", "renews", "renewson", "renewaldue", "contractend", "enddate", "termend"]),
    "contract_start": ("account", "contract_start", ["customersince", "startdate", "contractstart"]),
    "country": ("account", "country", ["market", "location", "billingcountry"]),
    "industry": ("account", "industry", ["vertical", "sector"]),
    "term_months": ("account", "term_months", ["termmonths", "term"]),
    "auto_renew": ("account", "auto_renew", ["autorenewal", "autorenews"]),
    "ae_owner": ("account", "ae_owner", ["owner", "accountowner", "ae"]),
    "competitors": ("account", "competitors", ["competitor", "competitorsmentioned", "competitormentioned", "competingvendors", "incumbent", "rivals", "otherplatforms", "otherplatform"]),
    "products": ("subscription", "product", ["productsowned", "productowned", "products", "productsonlicence", "modules", "modulesowned", "licencedproducts", "licensedproducts", "ownedproducts"]),
    "licensed": ("telemetry", "licensed", ["licensedseats", "licencedseats", "seatlicences", "seatlicenses", "seatspurchased", "seats", "licences", "licenses", "licensedusers", "licencedusers",
                                         "licensedseats", "licenceddevices", "licenseddevices"]),
    "activated": ("telemetry", "activated", ["activatedseats", "seatsactivated", "activatedusers", "activation", "assigned", "assignedseats", "provisioned", "provisionedseats",
                                            "activatedseats", "seatsactivated", "activated", "activation"]),
    "active_30d": ("telemetry", "active_30d", ["activeseats", "activeseats30d", "seatsactive30d", "activeusers", "activeusers30d", "active30d",
                                            "activedevices", "devicesactive30d"]),
    "health_score": ("gs_company", "health_score", ["health", "healthscore", "overallhealth", "healthrag"]),
    "nps": ("gs_company", "nps", ["npsscore", "latestnps", "nps"]),
    "lifecycle_stage": ("gs_company", "lifecycle_stage", ["stage", "lifecyclestage", "lifecycle", "customerstage", "accountstage", "customerstatus", "lifecyclephase"]),
    "notes": ("gs_timeline", "notes", ["csmnotes", "notes", "note", "comments", "comment", "csmcomments", "remarks", "latestnote"]),
    "contact": (None, None, ["maincontact", "primarycontact", "contact", "contactname", "keycontact", "champion", "mainstakeholder"]),
    "contact_email": ("contact", "email", ["maincontactemail", "contactemail", "primarycontactemail", "email", "emailaddress"]),
}
def product_words(cfg=None):
    """Short product names as a CSV may hold them ("Dispatch", "Access"), read from config/company.json: each product's name
    without the company prefix, and its last word."""
    cfg = cfg or company(); co = cfg.get("company") or ""; prods = cfg.get("products") or {}
    names = [cfg.get("core_product")] + list(prods.get("addons") or []) + list(prods.get("bundles") or [])
    out = {}
    for n in [x for x in names if x]:
        short = re.sub(rf"^{re.escape(co)}\s+", "", n, flags=re.I).strip().lower() if co else n.lower()
        out.setdefault(short, n); out.setdefault(short.split()[-1], n)
    return out

# What a missing source costs the CSM, in plain words. Fixed wording keyed by the source name used in state/capabilities.json; nothing is
# composed per run. "absent": the file or export is not in the CSV at all; "partial": some of its columns are missing; "short": a few words
# for the one-line tail. Order on the page is by how many assessments each source blocks (counted from capabilities), most first.
V = vocab()
def _expiry_words():
    """', and the expiry dates of <the company's expiring items>' from config; '' when it has none."""
    names = [d["name"] for d in expiring_deps(company())]
    return (", and the expiry dates of " + (", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else names[0])) if names else ""
EXPIRY_WORDS = _expiry_words()
GAPS = {
    "telemetry": {"short": f"{V.unit} counts",
                  "absent": f"No {V.unit} counts in this file: {V.live_noun} checks, stale-{V.unit} checks and licence checks are skipped. Add licensed, {V.live_word} and active-{V.unit} columns to unlock them.",
                  "partial": f"{V.Unit} counts are thin (no history or {V.unit} types): drop-over-time and mix checks are skipped. Add dated snapshots to unlock them.",
                  "partial_counts": f"{V.Unit} counts are in this file, but not every count the checks need ({' or '.join(dict.fromkeys(['licensed', V.live_word, 'active']))}): the checks that need the missing count are skipped. The full list says which.",
                  "partial_usage": "Usage is in this file, but without the commit or allowance it is measured against: the over-commit check is skipped. Add that column to unlock it.",
                  # which fixed line fits: the first missing field listed decides; history is only blamed when the dates are what is missing
                  "partial_by": [("telemetry.snapshot_date", "partial"), ("telemetry.activated", "partial_counts"), ("telemetry.licensed", "partial_counts"),
                                 ("telemetry.active_30d", "partial_counts"), ("telemetry.usage_commit", "partial_usage")]},
    "account": {"short": "account details",
                "absent": "No account details in this file: nothing can be assessed. Add the account sheet.",
                "partial": "Some account columns are missing (for example employee count, website, contract year): the checks that need them are skipped or estimated. Add those columns to unlock them."},
    "gs_company": {"short": "health and certificate dates",
                   "absent": "No customer-success health data in this file: health, sentiment and expiry-date checks are skipped. Add health columns from your CS platform (or a column in your CRM) to unlock them.",
                   "partial": f"Some health columns are missing (last contact date{EXPIRY_WORDS}): those checks are skipped. Add the columns to unlock them."},
    "contact": {"short": "contacts",
                "absent": "No contacts in this file: single-contact risk, champion-moved alerts and the lifecycle notes that need a recipient are skipped. Add a contacts export (name, email, role, status) to unlock them.",
                "partial": "Contact columns are missing (role, status or last activity): single-contact and sponsor checks are skipped. Add those columns to unlock them."},
    "subscription": {"short": "products owned",
                     "absent": "No products owned in this file: unused-product checks and product-fit growth checks are skipped. Add a products-owned column or a subscriptions export to unlock them.",
                     "partial": "Product lines are missing quantities or dates: licence-size checks are skipped. Add those columns to unlock them."},
    "case": {"short": "support tickets",
             "absent": "No support tickets in this file: support pain, ticket patterns and two growth checks are skipped. Add a tickets export to unlock them.",
             "partial": "Support tickets lack priority, status or subject: support-pain and ticket-pattern checks are skipped. Add those columns to unlock them."},
    "call": {"short": "call records",
             "absent": "No call records in this file: competitor, budget and corporate-change mentions from calls are skipped, as is the check that calls are logged. Add a call index and transcripts to unlock them.",
             "partial": "Call records lack a date or account: call-based checks are skipped. Add those columns to unlock them."},
    "feature": {"short": "feature usage",
                "absent": "No feature usage in this file: shelfware and unused-core-feature checks are skipped. Add a feature-usage export to unlock them.",
                "partial": "Feature usage lacks an in-use flag: shelfware and core-feature checks are skipped. Add that column to unlock them."},
    "gs_plan": {"short": "success plans",
                "absent": "No success plans in this file: overdue-outcome checks and the white-glove no-plan check are skipped. Add a success-plan export to unlock them.",
                "partial": "Success plans lack objectives, dates or status: outcome checks are skipped. Add those columns to unlock them."},
    "opportunity": {"short": "renewal opportunities",
                    "absent": "No opportunities in this file: renewal-motion and stalled-renewal checks are skipped. Add an opportunities export to unlock them.",
                    "partial": "Opportunities lack stage, type or close date: renewal checks are skipped. Add those columns to unlock them."},
    "gs_cta": {"short": "open tasks (CTAs)",
               "absent": "No open tasks (CTAs) in this file: the overdue-task check is skipped. Add a CTA export to unlock it.",
               "partial": "Open tasks lack status or due date: the overdue-task check is skipped. Add those columns to unlock it."},
    "web": {"short": "website profiles",
            "absent": "No saved website profiles: the headcount-growth check is skipped. Fetch a public profile per account to unlock it.",
            "partial": "Website profiles are incomplete: the headcount-growth check is skipped."},
    "gs_timeline": {"short": "timeline notes", "absent": "No timeline notes in this file: note-based checks are skipped. Add a notes column.", "partial": "Timeline notes are incomplete: note-based checks are skipped."},
}
GAP_LINES = 8

def gap_block(caps):
    """The not-assessed summary for a CSM: one plain line per missing source, most valuable first, at most GAP_LINES lines, then where the full list is."""
    blocked, fields = {}, {}
    for u in caps["use_cases"]:
        if u["status"] == "inactive":
            for m in u["missing_required"] or []: blocked.setdefault(m.split(".")[0], set()).add(u["id"]); fields.setdefault(m.split(".")[0], set()).add(m)
    if not blocked: return ["Nothing is missing for the checks this file can feed. Full list: state/capabilities.md"]
    order = sorted(blocked, key=lambda k: (-len(blocked[k]), k)); rows = []
    for k in order:
        t = GAPS.get(k) or {"short": k, "absent": f"Nothing from {k} in this file: the checks that need it are skipped. Add that export to unlock them.", "partial": f"Some {k} columns are missing: the checks that need them are skipped."}
        here = bool((caps["sources"].get(k) or {}).get("present"))
        if k == "gs_timeline" and not here and ((caps["sources"].get("account") or {}).get("fields", {}).get("notes") or {}).get("present"): continue      # the notes column does the job
        if k == "gs_company" and here:      # say only what is really not mapped: the contact date and each expiring item's column are checked in the capabilities file
            def mapped(f): return any(((s.get("fields") or {}).get(f) or {}).get("present") for s in caps["sources"].values())
            parts = (["last contact date"] if not mapped("last_touch") else []) + [d["name"] for d in expiring_deps(company()) if not mapped(d["field"])]
            if not parts: continue
            if len(parts) == 1 + len(expiring_deps(company())): rows.append((t["short"], t["partial"], here)); continue      # all of it is missing: the fixed line
            rows.append((t["short"], "Some health columns are missing (" + ", ".join(parts[:-1]) + (" and " if len(parts) > 1 else "") + parts[-1] + "): those checks are skipped. Add the columns to unlock them.", here)); continue
        if here and t.get("partial_by"):      # partly present: the fixed line that matches what is actually missing (from the capabilities file)
            miss = fields.get(k) or set()
            key = next((key for f, key in t["partial_by"] if f in miss), "partial")
            rows.append((t["short"], t[key], here)); continue
        rows.append((t["short"], t["partial" if here else "absent"], here))
    if len(rows) > GAP_LINES:
        tail = rows[GAP_LINES - 1:]; gone, part = [r[0] for r in tail if not r[2]], [r[0] for r in tail if r[2]]
        # A source the file did provide is never called missing: some of its fields are absent, so it is "partly present".
        line = ("Also missing, with smaller effect: " + ", ".join(gone) + "." if gone else "") + (" " if gone and part else "") + \
               (("Partly present (some fields absent), with smaller effect: " if not gone else "Partly present: ") + ", ".join(part) + "." if part else "")
        rows = rows[:GAP_LINES - 1] + [("", line, False)]
    return ["  " + r[1] for r in rows] + ["  full list: state/capabilities.md"]

# What the checks that run with limits mean for the CSM: at most LIMIT_LINES plain lines, fixed wording keyed by category, never composed per run.
# Category: from_notes (a use case that runs from the CSM's notes only), renewal (R-09 from the renewal date alone), seats (adoption checks
# on a thin seat file), other (everything else). The per-check detail stays in state/capabilities.md.
LIMITS = {"notes": "Competitor, bundling, budget, exit, sponsor-change, corporate-change and support checks run from your notes only: they pick up what the notes say, not what calls or tickets would show.",
          "renewal": "Renewals are flagged from the renewal date alone: there is no renewal record in this file, so confirm the renewal conversation has started.",
          "seats": f"{V.Unit} checks run on the counts in this file only, with no history: change over time and {V.unit}-mix checks are limited.",
          "other": "Some other checks (health, growth and lifecycle notes) run with fewer inputs than a full export gives."}
LIMIT_LINES = 4

def limit_block(caps):
    cats = []
    for u in caps["use_cases"]:
        if u["status"] != "degraded": continue
        c = "notes" if u.get("from_notes") else "renewal" if u["id"] == "R-09" else "seats" if u["id"].startswith("A-") else "other"
        if c not in cats: cats.append(c)
    return ["  " + LIMITS[c] for c in sorted(cats, key=list(LIMITS).index)[:LIMIT_LINES]] + (["  full detail: state/capabilities.md"] if cats else [])

READ_NOTES = []      # what read_csv set aside: title lines above the header, total and footer rows below the data
TOTAL_ROW = re.compile(r"^\s*(grand\s+total|sub-?\s*total|total|totals|grand\s+totals)\s*:?\s*$", re.I)      # the WHOLE cell: "Total Logistics" is a customer
FOOTER = re.compile(r"^\s*\"?\s*(generated\s+by|confidential|copyright|\(c\)|©|exported\s+on|report\s+generated)", re.I)
NUMERIC = re.compile(r"^[\s\-+(]*[A-Z]{0,3}[$€£¥]?\s*[\d.,' ]+\s*[kKmM%)]?\s*$")

def total_row(r, name_at):
    """A total row: its name cell is exactly a total word ('Total', 'Grand total', 'Subtotal:') and every other non-numeric cell is blank."""
    cell = r[name_at] if name_at < len(r) else ""
    return bool(TOTAL_ROW.match(cell)) and all(not c.strip() or NUMERIC.match(c) for i, c in enumerate(r) if i != name_at)

def read_csv(path):
    raw = path.read_text(encoding="utf-8-sig", errors="replace")
    try: dialect = csv.Sniffer().sniff(raw[:4096], delimiters=",;\t|")
    except csv.Error: dialect = csv.excel
    rows = list(csv.reader(raw.splitlines(), dialect))
    rows = [r for r in rows if any(c.strip() for c in r)]
    if not rows: sys.exit(f"STOP: {path.name} is empty.")
    READ_NOTES.clear()
    # a report export puts title lines above the header ("Accounts Report", "Filtered by ..."): the header is the first of the first 10 lines
    # that names an account column
    top = next((i for i, r in enumerate(rows[:10]) if "name" in map_headers([h.strip() for h in r])[0].values()), 0)
    if top:
        READ_NOTES.append(f"skipped {count_noun(top, 'title line')} above the header ({'; '.join(' '.join(c for c in r if c.strip())[:40] for r in rows[:top])})")
        rows = rows[top:]
    heads = [h.strip() for h in rows[0]]
    body, dropped = rows[1:], []
    while body and sum(1 for c in body[-1] if c.strip()) == 1 and len(heads) > 2 and FOOTER.search(" ".join(body[-1])): dropped.insert(0, body.pop())
    kept = []; name_at = next((i for i, h in enumerate(heads) if map_headers(heads)[0].get(h) == "name"), 0)
    for r in body:
        if total_row(r, name_at): dropped.append(r)
        else: kept.append(r)
    if dropped: READ_NOTES.append(f"dropped {count_noun(len(dropped), 'total or footer row')}: {'; '.join(' '.join(c for c in r if c.strip())[:40] for r in dropped[:4])}")
    rows = [rows[0]] + kept
    return heads, [dict(zip(heads, [c.strip() for c in r] + [""] * len(heads))) for r in rows[1:]]

def map_headers(heads):
    """header -> weekly field. Exact names (the data contract's and every stack's, via setup_stack) and spreadsheet words are used;
    a likely match that is neither is returned as a guess and is not used."""
    contract = _contract(); names = setup_stack.known_names(contract)
    norm = lambda h: profile_data.norm(re.sub(r"\(.*?\)", "", h)); used, mapped = set(), {}   # a unit in brackets, "ARR (USD)", is not part of the name
    for fld, (src, cf, words) in FIELDS.items():
        known = ({norm(w) for w in words} | ({norm(cf)} | names.get(src, {}).get(cf, set()) if src and cf else set())) - {""}
        hit = next((h for h in heads if h not in used and norm(h) in known), None)
        if hit: mapped[hit] = fld; used.add(hit)
    guesses = {}
    for h in heads:
        if h in mapped: continue
        for fld, (src, cf, _) in FIELDS.items():
            if src and cf and fld not in mapped.values() and setup_stack.soft(src, cf, h, names): guesses[h] = fld; break
    return mapped, guesses

def split_list(s):
    return [x.strip() for x in re.split(r"[;,|/&]|\band\b", s or "") if x.strip()]

def product(p):
    co = company().get("company") or ""
    k = (re.sub(rf"^{re.escape(co)}\s+", "", p.strip(), flags=re.I) if co else p.strip()).lower()
    return product_words().get(k, p.strip())

def cell_currency(v):
    from common import parse_money
    return parse_money(v)[1] if v else None

def write(path, cols, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols); w.writeheader(); w.writerows(rows)

def build_inbox(src):
    """Split the one CSV into the working inbox. Returns what was read and what was set aside."""
    heads, rows = read_csv(src); mapped, guesses = map_headers(heads); col = {f: h for h, f in mapped.items()}
    notes = list(READ_NOTES)
    if "country" in col:      # a 'Region' column of regions (Auckland, APAC) is not the country: the send rules read the country
        import ingest
        why = ingest.region_not_country(col["country"], [r.get(col["country"], "") for r in rows])
        if why: notes.append(why); mapped.pop(col.pop("country"))
    hdr_ccy = (re.search(r"\(([A-Za-z]{3})\)", col.get("arr", "")) or [None, None])[1]
    import ingest
    hdr_ccy = hdr_ccy.upper() if hdr_ccy and hdr_ccy.upper() in ingest.ISO_CCY and "currency" not in col else None      # "ARR (Net)" is not a currency
    if "name" not in col:
        sys.exit("STOP: no column looks like the account name. Name one column 'Account' or 'Customer' (or 'Account Name') and run this again. "
                 f"Columns seen: {', '.join(heads)}")
    day = today().isoformat()
    rows = [r for r in rows if r.get(col["name"])]; get = lambda r, f: r.get(col[f], "") if f in col else ""
    made_ids = "id" not in col or not all(get(r, "id") for r in rows)
    if made_ids:
        ids, dups = profile_data.assigned_ids([get(r, "name") for r in rows]); ids = [f"wk-{i}" for i in ids]
        if dups: sys.exit("STOP: the same account name appears on more than one row: " + "; ".join(repr(d) for d in dups[:5]) +
                          ". Two rows with one name cannot be told apart. Remove or rename one in your file (or add an id column) and run this again. Nothing was changed.")
    else:
        ids = [get(r, "id") for r in rows]
        dup_ids = sorted({i for i in ids if ids.count(i) > 1})
        if dup_ids: sys.exit("STOP: the same account id appears on more than one row: " + ", ".join(dup_ids[:5]) + ". Fix the id column and run this again. Nothing was changed.")
    shutil.rmtree(WORK, ignore_errors=True); WORK.mkdir(parents=True)
    if made_ids: notes.append("no usable id column: account ids were made from the names (wk-<name>)")
    acc, sub, tel, gs, tl, con = [], [], [], [], [], []; bad_seg = set()
    vals = [get(r, "contact") for r in rows if get(r, "contact")]
    if "contact" in col and "contact_email" not in col and vals and all("@" in v and " " not in v.strip() for v in vals):      # a 'Main Contact' column of emails (UI-121)
        col["contact_email"] = col.pop("contact"); mapped[col["contact_email"]] = "contact_email"
        notes.append(f"column {col['contact_email']!r} holds email addresses, not names: stored as contacts with an email and no name")
    for r, i in zip(rows, ids):
        a = {"id": i, "name": get(r, "name")}
        for f in ("arr", "currency", "country", "industry", "term_months", "auto_renew", "ae_owner"):
            if f in col: a[f] = get(r, f)
        if hdr_ccy: a["currency"] = cell_currency(get(r, "arr")) or hdr_ccy      # 'ARR (AUD)': the header names the currency
        for f in ("renewal_date", "contract_start"):
            if f in col:      # an unambiguous date is written year first; anything else goes to ingest as it is, which settles the day order and names what it cannot read
                v = get(r, f); d = parse_date(v)
                a[f] = d.isoformat() if d and not re.match(r"^\s*\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}\b", v) else v
        if "segment" in col:
            import ingest
            v = re.sub(r"[^a-z]", "", get(r, "segment").lower())
            a["segment"] = {"whiteglove": "white_glove", "scale": "scale"}.get(v, "") or (get(r, "segment") if ingest.tier_guess(get(r, "segment")) else "")
            if get(r, "segment") and not a["segment"]: bad_seg.add(get(r, "segment"))
        if "competitors" in col: a["competitors"] = "; ".join(split_list(get(r, "competitors")))
        acc.append(a)
        for p in dict.fromkeys(product(x) for x in split_list(get(r, "products"))): sub.append({"account_id": i, "product": p, "quantity": ""})
        if any(get(r, f) for f in ("licensed", "activated", "active_30d")):
            tel.append({"account_id": i, "snapshot_date": day, "licensed": get(r, "licensed"), "activated": get(r, "activated"), "active_30d": get(r, "active_30d")})
        if get(r, "health_score") or get(r, "nps") or get(r, "lifecycle_stage"):
            gs.append({"account_id": i, "gsid": i, "health_score": get(r, "health_score"), "nps": get(r, "nps"), **({"lifecycle_stage": get(r, "lifecycle_stage")} if get(r, "lifecycle_stage") else {})})
        if get(r, "notes"): tl.append({"company_gsid": i, "type": "CSM note", "date": day, "subject": "Weekly CSV note", "notes": get(r, "notes")})
        if get(r, "contact_email"):
            first, _, last = get(r, "contact").partition(" ")
            con.append({"account_id": i, "email": get(r, "contact_email"), "first_name": first, "last_name": last, "role": "Main contact"})
    if bad_seg: notes.append(f"{count_noun(len(bad_seg), 'segment value')} not understood and left to the ARR-rank assumption: {', '.join(sorted(bad_seg))}")
    if "contact" in col and not con: notes.append("main contact names were found without email addresses: contacts need an email, so none were stored")
    a_cols = [c for c in dict.fromkeys(k for a in acc for k in a)]
    write(WORK / "salesforce/accounts.csv", a_cols, acc)
    if sub: write(WORK / "salesforce/subscriptions.csv", ["account_id", "product", "quantity"], sub)
    if con: write(WORK / "salesforce/contacts.csv", ["account_id", "email", "first_name", "last_name", "role"], con)
    if tel: write(WORK / "telemetry/seat_counts.csv", ["account_id", "snapshot_date", "licensed", "activated", "active_30d"], tel)
    if gs: write(WORK / "gainsight/company.csv", ["account_id", "gsid", "health_score", "nps"] + (["lifecycle_stage"] if any(g.get("lifecycle_stage") for g in gs) else []), gs)
    if tl: write(WORK / "gainsight/timeline.csv", ["company_gsid", "type", "date", "subject", "notes"], tl)
    if tl and not gs: write(WORK / "gainsight/company.csv", ["account_id", "gsid"], [{"account_id": i, "gsid": i} for i in ids])
    brief_src = ROOT / load_json("config/adapters.json")["inbox"] / "brief/week.json"
    if not brief_src.is_file():      # fetch this week's brief now, so the first run matches it (brief UAT F-23: no second run needed)
        subprocess.run([sys.executable, str(ROOT / "scripts/fetch_brief.py")], cwd=ROOT, capture_output=True, text=True)
    if brief_src.is_file(): (WORK / "brief").mkdir(); shutil.copyfile(brief_src, WORK / "brief/week.json")
    unmapped = [h for h in heads if h not in mapped]
    (ROOT / "state").mkdir(exist_ok=True); (ROOT / "state/unmapped_headers.json").write_text(json.dumps({src.name: unmapped} if unmapped else {}, indent=1) + "\n", encoding="utf-8")
    return {"accounts": len(acc), "mapped": mapped, "unmapped": unmapped, "guesses": guesses, "notes": notes, "brief": brief_src.is_file(), "ids_made": made_ids}

# ingest's checks shown in the weekly output: the ones a customer list can trigger (WI-40, WI-41, UI-118)
DATA_CHECK_KINDS = ("ambiguous_date_order", "date_order_applied", "date_unreadable", "arr_negative", "segment_guess", "currency_unknown", "mixed_currency",
                    "segment_move_held", "segment_no_arr", "segment_mixed_currency", "duplicate_id", "possible_duplicate", "ragged_rows")

def run(script, *args):
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / script), *args], cwd=ROOT, capture_output=True, text=True)
    return r.returncode, (r.stdout + r.stderr).strip()

def history_steps(day):
    """History (docs/HISTORY.md, situation S3: one static file a week). ingest.py has already added this week's rows to the store when history
    is on; here the trends and the account memory are rebuilt from it. With history off nothing is added and one line says how to choose."""
    import history_store as hs
    if not hs.enabled(): return ["History: off. Each weekly file is not kept, so no trend can build up. To choose, run python3 scripts/history.py status"]
    out = [f"History: on, kept in {hs.mode()} ({hs.root()}); this week's file was added by the ingest"]
    for script, label in (("compute_trends.py", "trends"), ("trend_triggers.py", "trend candidates"), ("account_history.py", "account memory")):
        if not (ROOT / "scripts" / script).is_file(): out.append(f"  {label}: scripts/{script} is not in this copy yet; skipped"); continue
        rc, text = run(script)
        out.append(f"  {label}: done" if rc == 0 else f"  {label}: not built ({(text.splitlines() or ['failed'])[-1][:100]})")
    return out

def segment_line():
    """How the week's accounts were split into white glove and scale, and why, in one plain line (a CSV with no segment column is the usual case)."""
    from collections import Counter
    segs, why = Counter(), Counter()
    for f in sorted((ROOT / "data/accounts").glob("*.json")):
        try: a = json.loads(f.read_text(encoding="utf-8"))
        except ValueError: continue
        segs[a.get("segment") or "unknown"] += 1; why[str(a.get("segment_source") or "not recorded")] += 1
    if not segs: return "Segments: not available (no accounts were read)"
    n = sum(segs.values()); wg = segs.get("white_glove", 0)
    line = f"Segments: {wg} of {n} white glove, {segs.get('scale', 0)} scale (source: {'; '.join(k for k, _ in why.most_common(2))})"
    if wg == n: line += ". Every account is white glove, the safe default: each is reviewed every run and nothing is sent. Add a segment column, or name your white-glove accounts at set-up, to split them"
    return line

def main():
    if (ROOT / "state/KILL_SWITCH").exists(): sys.exit("STOP: state/KILL_SWITCH exists. Nothing was run.")
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) > 1 and (Path(" ".join(args)).is_file() or (Path.cwd() / " ".join(args)).is_file()): args = [" ".join(args)]      # a path with spaces, not quoted
    if len(args) != 1: sys.exit("usage: python3 scripts/weekly.py <customers.csv>  (put a path with spaces in quotes)")
    src = Path(args[0]) if Path(args[0]).is_absolute() else (Path.cwd() / args[0])
    if not src.is_file(): sys.exit(f"STOP: {args[0]} is not a file I can find. Give the one CSV you export each week (put a path with spaces in quotes).")
    import suggest; xl = suggest.excel_stop(src)
    if xl: sys.exit(xl)
    import quick_start; qs_lines = list(quick_start.PREPARED)      # WI-01: what /start (start.py) did to move the demo aside, said first
    day = today().isoformat(); from common import supersede_match; supersede_match(day); info = build_inbox(src); out = qs_lines + [f"Weekly run on {src.name} (as of {day})"]
    rc, text = run("ingest.py", str(WORK), "--stack", STACK)
    if rc: sys.exit("STOP: ingest failed.\n" + "\n".join(text.splitlines()[-4:]))
    (ROOT / "state/unmapped_headers.json").write_text(json.dumps({src.name: info["unmapped"]} if info["unmapped"] else {}, indent=1) + "\n", encoding="utf-8")
    out += quick_start.after_ingest([json.loads(f.read_text(encoding="utf-8")).get("name") or f.stem for f in sorted((ROOT / "data/accounts").glob("*.json"))])
    caps = load_json("state/capabilities.json"); rc, text = run("compute_metrics.py")
    out.append(f"Accounts read: {info['accounts']}" + ("; ids made from the names" if info["ids_made"] else ""))
    out.append(segment_line())
    out.append("Columns used: " + ", ".join(f"{h} -> {f}" for h, f in info["mapped"].items()))
    if info["unmapped"]: out.append(f"Columns not recognised (listed in state/unmapped_headers.json): {', '.join(info['unmapped'])}")
    for h, f in info["guesses"].items(): out.append(f"  guess, not used: column \"{h}\" may be {FIELDS[f][0]}.{FIELDS[f][1]}")
    out += [f"Note: {n}" for n in info["notes"]]
    dc = (load_json("state/data_checks.json") or {}).get("checks") or []
    out += [f"Data check: {c['text']}" for c in dc if c.get("kind") in DATA_CHECK_KINDS]
    out.append(f"Metrics: {'computed as of ' + day if rc == 0 else 'not computed (' + text.splitlines()[-1] + ')'}")
    out += history_steps(day)
    cand = []
    for kind, label, a in (("adoption", "adoption", ["adoption_triggers.py"]), ("risk", "risk", ["compute_risk.py", "candidates"]),
                           ("expansion", "expansion", ["expansion_triggers.py"])):
        why = candidates_kept(kind, day)
        if why: cand.append(f"{label} {len(read_jsonl(f'signals/{kind}/{day}.candidates.jsonl'))} kept as they are ({why}; a rebuild would wipe it)"); continue
        rc, text = run(*a)
        cand.append(f"{label} {len(read_jsonl(f'signals/{kind}/{day}.candidates.jsonl'))}" if rc == 0 else f"{label} not built ({(text.splitlines() or ['failed'])[-1][:100]})")
    out.append("Candidates built: " + "; ".join(cand))
    uc = caps["use_cases"]; s = caps["summary"]
    out.append(f"Can be assessed: {s['active']} use cases in full, {s['degraded']} with limits. Not assessed: {s['inactive']}.")
    out += gap_block(caps)
    out += limit_block(caps)
    if info["brief"]:
        import brief_match, io, contextlib
        rc, text = run("brief_match.py")
        if rc: out.append(f"Brief match: not assessed: brief_match failed ({text.splitlines()[-1] if text else 'no output'})")
        else:
            buf = io.StringIO(); rep = load_json(f"state/brief/{day}.match.json")
            with contextlib.redirect_stdout(buf): brief_match.print_relevance(rep)
            out.append(f"Brief match (data: state/brief/{day}.match.json):"); out += ["  " + l for l in buf.getvalue().splitlines()]
    else: out.append("Brief match: not assessed: no weekly brief (brief/week.json) in the inbox. Run python3 scripts/fetch_brief.py")
    out += ["Next, in this order:",
            f"  1. adoption-monitor agent: signals/adoption/{day}.candidates.jsonl",
            "  2. risk-sentinel agent (then python3 scripts/compute_risk.py score)",
            "  3. expansion-scout agent", "  4. python3 scripts/rank_actions.py", "  5. python3 scripts/health_status.py",
            "  6. engagement-drafter agent (one internal note per account and audience), then the evidence-verifier agent on each draft",
            "  7. python3 scripts/scribe.py: the digest (outbox/slack/<date>/digest.md); in the test profile it only writes outbox/ and state/, and nothing is sent",
            "  8. python3 scripts/weekly_page.py: one page for the week (site/weekly.html); rebuild it again after the drafts are verified, so the page shows their check results",
            "  9. python3 scripts/deliver.py: the last step, the \"Your week is ready\" block with where the page, digest, drafts and decks are",
            "  Cards that relate to no account stay in the brief only: they are not added to any signal, digest or draft."]
    print("\n".join(out))
    import deliver; print("\n" + "\n".join(deliver.lines(deliver.collect(day))))

if __name__ == "__main__":
    main()
