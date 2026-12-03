#!/usr/bin/env python3
"""Turn whatever exports are present into one normalised record per account.

Reads the inbox through the column mapping in config/data_contract.json (via
profile_data), so a renamed header or a missing file never needs a code change.
Missing sources become null sections (null = "we were not given this", an empty
list = "we were given it and there is nothing"). Derived values carry a
*_source field so every later output can say it was derived.

Usage: python3 scripts/ingest.py [inbox_dir] [--out data/accounts] [--allow-fewer-sources]
Writes data/accounts/<account_id>.json and state/capabilities.json.
Raw ticket bodies and transcripts are not copied; records hold a pointer.
Timeline and CTA rows tagged [AI] (or with source AI) are always left out: the system must not read its own output as evidence.
With history on (scripts/history_store.py, config/history.json) and the main output, the rows are also absorbed into the history
store and telemetry.history is written from it, so a daily single-snapshot export accumulates. With history off nothing changes.
"""
import csv, json, os, re, sys
from pathlib import Path
from common import ROOT, company, today, parse_date, iso_date, num, read_csv, contract as _contract, use_setup_preview, reading_date, default_inbox, telemetry_max_age, cadence_of, period_end, plain_name
from common import plural as count_noun
import profile_data
import history_store
import csm_notes as csm_notes_store

class Notes(list):
    """Printed data warnings; each also remembers its kind and where it is fixed, for state/data_checks.json."""
    def __init__(self): super().__init__(); self.meta = {}
    def add(self, text, kind, fix_in): self.append(text); self.meta[text] = (kind, fix_in)

# Unmapped columns that look like personal identifiers are not copied onto the account record (WI-19).
SENSITIVE_COL = re.compile(r"(?<![a-z])(ssn|social[ _-]?security|national[ _-]?id|passport|tax[ _-]?id|date[ _-]?of[ _-]?birth|dob|password|passcode|card[ _-]?(number|no)|credit[ _-]?card|iban|account[ _-]?number|salary)(?![a-z])", re.I)
SENSITIVE_VAL = re.compile(r"\b\d{3}-\d{2}-\d{4}\b|\b(?:\d[ -]?){13,19}\b")

def _add(notes, text, kind, fix_in):
    if hasattr(notes, "add"): notes.add(text, kind, fix_in)
    else: notes.append(text)

def fix_for(source): return "CRM" if source in ("account", "contact", "opportunity") else ("telemetry export" if source in ("telemetry", "feature") else "export")

# Fields the contract reads only for the history store: kept off the account record so it is the same with history on or off.
STORE_ONLY = {"gs_cta": ("id", "created", "closed"), "gs_timeline": ("id",), "opportunity": ("id",)}

def is_ai(r):
    """A row the system itself wrote (the [AI] tag in a text field, or source AI)."""
    return "[ai]" in " ".join(str(r.get(k) or "") for k in ("subject", "name", "notes", "source")).lower() or (r.get("source") or "").strip().upper() == "AI"

def strip(r, source): return {k: v for k, v in r.items() if k not in STORE_ONLY[source]}

SCORES = ("health_score", "adoption_score", "engagement_score", "support_score", "sentiment_score")
SOURCES_WITH_ACCOUNT = ("contact", "subscription", "opportunity", "gs_company", "telemetry", "feature", "case", "call", "invoice")

# Optional telemetry fields for the shadow quiet-risk signs (docs/GREEN_CHURN.md section 7): carried only when the export has the column, so a
# record and a stored point are exactly what they were before when it does not.
TEL_EXTRA = ("active_7d", "current_version_pct", "admin_changes_30d", "usage_volume", "usage_commit")
COUNTS = ("licensed", "activated", "active_30d", "active_7d", "admin_changes_30d", "usage_volume", "usage_commit")      # added up across the units of one account and date
TAG = re.compile(r"<[^>]+>")

def clean_text(t):
    """Ticket and note text without HTML tags or entities (an Intercom or Zendesk body arrives as HTML)."""
    if not t or "<" not in str(t) and "&" not in str(t): return t
    import html
    return re.sub(r"\s+", " ", html.unescape(TAG.sub(" ", str(t)))).strip()
FALSE_WORDS = {"false", "f", "no", "n", "0", "off", "none", "null", "nil", "-"}

def bounce(v):
    """(bounced, date) from an email-bounced cell: true / yes / 1 or any non-empty value that is not a false word (an EmailBouncedDate) is a bounce;
    the date is kept when the cell is one. A blank cell is not a bounce. HasOptedOutOfEmail is a different field and is never read here."""
    t = str(v or "").strip()
    if not t: return False, None
    if t.lower() in FALSE_WORDS: return False, None
    d = parse_date(t)
    return True, d.isoformat() if d else None

def cell_ccy(v):
    """The currency written in a money cell ('AUD 96,000', '96,000 EUR', '\u20ac48.000', '\u00a31,200'), or None."""
    from common import parse_money
    return parse_money(v)[1] if v not in (None, "") else None

def tel_extra(t):
    return {f: num(t.get(f)) for f in TEL_EXTRA if f in t}

def idkey(i): return str(i or "").strip().upper()

# ---- first-read checks (WI-40, WI-41): what a CRM file commonly holds, named to the CSM instead of read silently
COUNTRY_NAMES = {plain_name(c) for c in (
    "Afghanistan Albania Algeria Andorra Angola Argentina Armenia Australia Austria Azerbaijan Bahamas Bahrain Bangladesh Barbados Belarus Belgium Belize "
    "Benin Bhutan Bolivia Botswana Brazil Brunei Bulgaria Burundi Cambodia Cameroon Canada Chad Chile China Colombia Comoros Congo Croatia Cuba Cyprus "
    "Czechia Denmark Djibouti Dominica Ecuador Egypt Eritrea Estonia Eswatini Ethiopia Fiji Finland France Gabon Gambia Georgia Germany Ghana Greece Grenada "
    "Guatemala Guinea Guyana Haiti Honduras Hungary Iceland India Indonesia Iran Iraq Ireland Israel Italy Jamaica Japan Jordan Kazakhstan Kenya Kiribati "
    "Kosovo Kuwait Kyrgyzstan Laos Latvia Lebanon Lesotho Liberia Libya Liechtenstein Lithuania Luxembourg Madagascar Malawi Malaysia Maldives Mali Malta "
    "Mauritania Mauritius Mexico Micronesia Moldova Monaco Mongolia Montenegro Morocco Mozambique Myanmar Namibia Nauru Nepal Netherlands Nicaragua Niger "
    "Nigeria Norway Oman Pakistan Palau Palestine Panama Paraguay Peru Philippines Poland Portugal Qatar Romania Russia Rwanda Samoa Senegal Serbia "
    "Seychelles Singapore Slovakia Slovenia Somalia Spain Sudan Suriname Sweden Switzerland Syria Taiwan Tajikistan Tanzania Thailand Togo Tonga Tunisia "
    "Turkey Turkiye Turkmenistan Tuvalu Uganda Ukraine Uruguay Uzbekistan Vanuatu Venezuela Vietnam Yemen Zambia Zimbabwe UK USA US UAE").split()} | {plain_name(c) for c in (
    "New Zealand", "United Kingdom", "Great Britain", "United States", "United States of America", "United Arab Emirates", "South Africa", "South Korea",
    "North Korea", "Korea", "Hong Kong", "Saudi Arabia", "Sri Lanka", "Costa Rica", "Dominican Republic", "El Salvador", "Papua New Guinea", "Solomon Islands",
    "Marshall Islands", "Czech Republic", "Bosnia and Herzegovina", "North Macedonia", "Ivory Coast", "Cote d'Ivoire", "Cabo Verde", "Cape Verde",
    "Equatorial Guinea", "Guinea-Bissau", "Sierra Leone", "Burkina Faso", "Central African Republic", "East Timor", "Timor-Leste", "Trinidad and Tobago",
    "Antigua and Barbuda", "Saint Lucia", "San Marino", "Vatican City", "Puerto Rico", "The Netherlands", "Holland", "England", "Scotland", "Wales", "Northern Ireland")}

def looks_like_countries(values):
    """True when most distinct filled values of a column are country names or two- or three-letter country codes ('NZ', 'AUS')."""
    vals = {str(v).strip() for v in values if str(v or "").strip()}
    if not vals: return False
    ok = sum(1 for v in vals if plain_name(v) in COUNTRY_NAMES or (re.fullmatch(r"[A-Z]{2,3}", v) and v not in REGION_WORDS))
    return ok >= 0.8 * len(vals)

REGION_WORDS = {"EMEA", "APAC", "APJ", "ANZ", "LATAM", "NA", "AMER", "AMERICAS", "EU", "EUR", "MEA", "SEA", "DACH", "NORAM", "NAM", "ROW", "UKI", "CEE", "MENA", "APAC-N", "APAC-S"}
ISO_CCY = set("""AED AFN ALL AMD ARS AUD AZN BAM BDT BGN BHD BND BOB BRL BWP BYN CAD CHF CLP CNY COP CRC CZK DKK DOP DZD EGP ETB EUR FJD GBP GEL GHS
GTQ HKD HNL HRK HUF IDR ILS INR IQD IRR ISK JMD JOD JPY KES KGS KHR KRW KWD KZT LAK LBP LKR MAD MDL MKD MMK MNT MOP MUR MVR MXN MYR NAD NGN NIO
NOK NPR NZD OMR PAB PEN PGK PHP PKR PLN PYG QAR RON RSD RUB RWF SAR SBD SCR SEK SGD THB TND TOP TRY TTD TWD TZS UAH UGX USD UYU UZS VES VND VUV
WST XAF XCD XOF XPF YER ZAR ZMW""".split())

REGION_HEADS = {"region", "salesregion", "territory", "salesterritory", "area", "geo", "georegion", "regionname"}

def region_not_country(header, values):
    """A 'Region' or 'Territory' column read as the country (the contract lists Region as a name for it) whose values are not countries
    ('Auckland', 'Otago', 'APAC'): send rules read the country, so such a column is not used as one. None when the column is fine."""
    vals = [v for v in values if str(v or "").strip()]
    region_words = vals and all(str(v).strip().upper() in REGION_WORDS for v in vals)
    if not region_words and (profile_data.norm(re.sub(r"\(.*?\)", "", str(header or ""))) not in REGION_HEADS or looks_like_countries(values)): return None
    sample = ", ".join(sorted({str(v).strip() for v in values if str(v or "").strip()})[:4])
    return (f"column {header!r} was not read as the country: its values ({sample}) are regions, not countries, and the send rules need a country. "
            "Add a Country column to the export (or rename this one if it really holds countries)")

# Tier words a CRM writes in a segment-like column: read as a GUESS, labelled on every record, until the CSM's own segment rule says otherwise
TIER_WHITE_GLOVE = {"strategic", "enterprise", "key", "keyaccount", "named", "namedaccount", "platinum", "tier1", "majoraccount"}
TIER_SCALE = {"midmarket", "mm", "smb", "smallbusiness", "smallmediumbusiness", "growth", "starter", "commercial", "standard", "selfserve", "tier2", "tier3", "longtail"}

def tier_guess(value):
    """'white_glove' or 'scale' for a common tier word ('Strategic', 'Mid-Market', 'SMB'), else None."""
    k = re.sub(r"[^a-z0-9]", "", str(value or "").lower())
    return "white_glove" if k in TIER_WHITE_GLOVE else "scale" if k in TIER_SCALE else None

TWO_DIGIT_YEAR = re.compile(r"^\s*\d{1,2}[/.-]\d{1,2}[/.-]\d{2}\s*$")

def named(rows, k=8):
    """'A, B, C and 4 more' from a list of labels."""
    rows = list(rows)
    return ", ".join(rows[:k]) + (f" and {len(rows) - k} more" if len(rows) > k else "")

DEDUPE_KEY = {"case": "id", "contact": "email", "opportunity": "id", "call": "call_id", "invoice": "invoice_id"}      # a row is a duplicate only when it carries its own record id

def dedupe_rows(source, rs, notes):
    """Exact duplicate rows of one child export (every field the same: a ticket, contact or deal exported twice) kept once, with a count. A file
    with no duplicate is returned as it is."""
    if not rs: return rs
    seen, out = set(), []
    for r in rs:
        if not str(r.get(DEDUPE_KEY[source]) or "").strip(): out.append(r); continue      # no record id: two equal rows may be two real records
        k = tuple(sorted((str(a), str(b)) for a, b in r.items()))
        if k in seen: continue
        seen.add(k); out.append(r)
    if len(out) < len(rs):
        _add(notes, f"{source}: {count_noun(len(rs) - len(out), 'exact duplicate row')} {'was' if len(rs) - len(out) == 1 else 'were'} kept once (every field the same; a row exported twice would double tickets, contacts and signals)",
             "duplicate_rows", fix_for(source))
    return out

RAGGED = {}         # file -> rows with more or fewer cells than its header
UNMATCHED = {}      # source -> the rows clean_export could not join to any account (written to state/ingest_unmatched.json for /today)
BLANK_IDS = {}      # source -> rows with a blank account id

# only a column that SAYS it holds the week's first day ('week_start', 'Week starting', 'Week of', 'Week beginning'); a bare 'Week' is ambiguous: left as it is
WEEK_START = re.compile(r"week[\s_-]*(start|starting|begin|beginning|commencing|of)\b|(start|beginning|first[\s_-]*day)[\s_-]*(of[\s_-]*)?(the[\s_-]*)?week", re.I)
WEEK_END = re.compile(r"end|ending|until|\bto\b|last", re.I)

def week_start_dates(rs, col, now, notes):
    """A weekly usage export dated by the week's FIRST day (a 'week_start' column): each reading covers the whole week, so it is dated by the
    week's last day (start + 6; a week still under way: the run date), the same rule as a month or week label. Only when the column says week
    and the readings are a week apart, so a daily export is never moved."""
    from datetime import timedelta
    if not col or not WEEK_START.search(col) or WEEK_END.search(col): return
    ds = sorted({d for d in (parse_date(r.get("snapshot_date")) for r in rs) if d})
    gaps = sorted((b - a).days for a, b in zip(ds, ds[1:]))
    if not gaps or gaps[len(gaps) // 2] != 7: return
    part = set()
    for r in rs:
        d = parse_date(r.get("snapshot_date"))
        if not d or period_end(r.get("snapshot_date")): continue      # a week or month label is dated by reading_date
        end = d + timedelta(days=6)
        if end > now and d <= now: end = now; part.add(d.isoformat())
        r["snapshot_date"] = end.isoformat()
    _add(notes, f"telemetry: column {col!r} holds the first day of each week, so each reading is dated by the week's last day (start + 6: a week's reading covers the whole week)"
         + (f"; the week of {', '.join(sorted(part))} is not over yet, so it is read as at the run date {now.isoformat()}" if part else ""), "period_dates", "none")

_SLASH_DATE = re.compile(r"^\s*(\d{1,2})([/.-])(\d{1,2})\2(\d{4}|\d{2})(?=$|[ T])(.*)$", re.S)

def settle_date_order(source, rs, notes, setting=None):
    """Day-first or month-first, settled per column and never guessed silently: '03/04/2026' is 3 April or March 4. A column that holds a date
    only one order can produce (13/04/2026, or 04/13/2026) settles itself; when every date in it could be either, the CSM's own answer
    (company.json date_order: dmy or mdy) is used, and with no answer the dates are read day first, as before, with a warning that names the column
    and the one line to change. Month-first cells are rewritten to year-first so every later reader sees one meaning. Mixed columns are left cell by cell and warned."""
    cols = {}
    for r in rs or []:
        for k, v in r.items():
            m = _SLASH_DATE.match(v) if isinstance(v, str) else None
            if m: cols.setdefault(k, []).append((r, m))
    for col, hits in cols.items():
        a_big = any(int(m.group(1)) > 12 for _, m in hits); b_big = any(int(m.group(3)) > 12 for _, m in hits)
        amb = [(r, m) for r, m in hits if int(m.group(1)) <= 12 and int(m.group(3)) <= 12]
        if not amb:
            continue
        sample = amb[0][1].group(0).split()[0][:10]
        if a_big and b_big:
            _add(notes, f"{source}: column '{col}' mixes day-first and month-first dates (for example {sample} next to a date with a day above 12 in each position): every date that could be either is read day first. Check the export's date format", "ambiguous_date_order", fix_for(source)); continue
        if a_big: order, why = "dmy", "the column's own dates (a day above 12 comes first)"
        elif b_big: order, why = "mdy", "the column's own dates (a day above 12 comes second)"
        elif setting in ("dmy", "mdy"): order, why = setting, "your date_order answer"
        else:
            who = list(dict.fromkeys(f"{r.get('name') or r.get('id') or r.get('account_id') or '?'} ({m.group(0).split()[0][:10]})" for r, m in amb))
            _add(notes, f"{source}: column '{col}' has {count_noun(len(amb), 'date')} such as {sample} that could be day first or month first, and nothing in the column settles it. Read day first (3 April). If your dates are month first (March 4), set \"date_order\": \"mdy\" in config/company.json (or say so in /setup) and run again. Rows read day first: {named(who)}", "ambiguous_date_order", fix_for(source)); continue
        if order == "mdy":
            for r, m in amb:
                y = int(m.group(4)); y = y + 2000 if y < 100 else y
                try: r[col] = f"{y:04d}-{int(m.group(1)):02d}-{int(m.group(3)):02d}{m.group(5)}"
                except ValueError: pass
            _add(notes, f"{source}: column '{col}' read month first (March 4), settled by {why}; {count_noun(len(amb), 'date')} rewritten year first", "date_order_applied", "none")

def clean_export(source, rs, now, canon, notes, changed, names=None, alt=None, display_names=None):
    """Rows of one export made safe to join and count: ids matched ignoring case and spaces (else on the account NAME, when the export holds
    names: a Jira "Organizations" column; a notes index matches the name or id written in the file), future dates and double snapshots
    left out, impossible values stored as not available. Every message is one plain line appended to notes."""
    if rs is None: return None
    if source in DEDUPE_KEY: rs = dedupe_rows(source, rs, notes)
    settle_date_order(source, rs, notes, (company() or {}).get("date_order"))
    unmatched, by_name = set(), 0; names = names or {}
    stem, stem_name, by_stem = {}, {}, set()
    for k, v in names.items():      # names with legal suffixes, '&'/'and' and abbreviations set aside; a key two accounts share joins nothing
        d = dup_key(k)
        if d and len(d) >= 3: stem[d] = v if stem.get(d, v) == v else None; stem_name[d] = next(iter((display_names or {}).get(k, [])), k)
    stem = {k: v for k, v in stem.items() if v}
    for r in rs:
        if "account_id" not in r: continue
        raw = r["account_id"]; k = idkey(raw)
        if alt and k in alt: r["account_id"] = alt[k]      # the account file's other key (stack join_keys: a workspace or CS-platform id)
        elif k in canon:
            if canon[k] != raw: changed[raw] = canon[k]; r["account_id"] = canon[k]
        elif _plain(raw) in names: r["account_id"] = names[_plain(raw)]; by_name += 1
        elif dup_key(raw) and dup_key(raw) in stem:      # 'Juniper Mobility S.A.', 'Dunmore Retail plc' -> the account named without the legal suffix
            r["account_id"] = stem[dup_key(raw)]; by_name += 1; by_stem.add(f"{str(raw)[:40]} -> {stem_name.get(dup_key(raw), stem[dup_key(raw)])}")
        elif source == "call" and k:
            text = f" {_plain(raw)} "
            hit = [aid for key, aid in sorted(names.items(), key=lambda x: -len(x[0])) if f" {key} " in text] or [v for kk, v in canon.items() if f" {_plain(kk)} " in text]
            if hit: r["account_id"] = hit[0]; by_name += 1
            else: unmatched.add(raw[:60]); UNMATCHED.setdefault(source, []).append(r)
        elif k: unmatched.add(raw); UNMATCHED.setdefault(source, []).append(r)
        else: BLANK_IDS.setdefault(source, []).append(r)
    if by_name:
        _add(notes, f"joined {count_noun(by_name, source + ' row')} on the account name (the export holds names, not account ids)", "joined_by_name", fix_for(source))
    if by_stem:
        _add(notes, f"{source}: joined on the name without its legal suffix: {'; '.join(sorted(by_stem)[:5])}" + (f" and {len(by_stem) - 5} more" if len(by_stem) > 5 else "")
             + ". If one is wrong, say so: /feedback <name> and <account> are different customers", "joined_by_name", fix_for(source))
    if unmatched:
        import difflib
        near = {}
        for u in sorted(unmatched)[:10]:      # a name that is nearly an account's name: suggested, never joined by itself
            m = difflib.get_close_matches(_plain(u), list(names), n=1, cutoff=0.85) if names and re.search(r"[A-Za-z]{3}", u) else []
            if m: near[u] = next((r for r in (display_names or {}).get(m[0], [])), m[0])
        sugg = "".join(f"; did you mean {v!r} for {k!r}? If they are the same customer, say so: /feedback {k} and {v} are the same customer, keep {v}" for k, v in near.items())
        _add(notes, f"not matched to any account: {source} {', '.join(sorted(unmatched)[:10])}{f' and {len(unmatched) - 10} more' if len(unmatched) > 10 else ''}{sugg}", "id_unmatched", fix_for(source))
    datecol = {"telemetry": "snapshot_date", "feature": "as_of"}.get(source)
    if datecol:
        # a reading stamped with a month (2026-10) or a week (2026-W45) covers the whole period: dated by the period's END (a period still
        # under way: the run date), so a monthly export is not 'a month older' than it is, and the series sits where the readings belong
        kinds, open_ = {}, set()
        for r in rs:
            raw = r.get(datecol)
            d, kind = reading_date(raw, now)
            if kind and d:
                r[datecol] = d.isoformat(); k = kind.split()[0]; kinds[k] = kinds.get(k, 0) + 1
                if kind.endswith("not over"): open_.add(str(raw).strip())
        for k, n in kinds.items():
            _add(notes, f"{source}: {count_noun(n, 'reading')} stamped with a {k} are dated by the {k}'s last day (a {k}'s reading covers the whole {k})"
                 + (f"; {', '.join(sorted(open_))} is not over yet, so it is read as at the run date {now.isoformat()} (a part {k})" if open_ else ""), "period_dates", "none")
        fut = [r for r in rs if (parse_date(r.get(datecol)) or now) > now]
        if fut:
            _add(notes, f"left out {count_noun(len(fut), 'snapshot')} dated after the run date {now.isoformat()} (future dates; check the export's clock or date format)", "future_date", fix_for(source))
            rs = [r for r in rs if not (parse_date(r.get(datecol)) or now) > now]
    if source == "telemetry" and any((r.get("entity_id") or "").strip() for r in rs):
        # one row per unit (workspace, project, site) per day: add the units of one account and date together, by script
        agg, units = {}, {}
        for r in rs:
            d = parse_date(r.get("snapshot_date")); k = (r.get("account_id"), d.isoformat() if d else r.get("snapshot_date"))
            if k not in agg: agg[k] = {**r}; units[k] = set()
            else:
                for f in COUNTS:
                    if f in r:
                        a, b = num(agg[k].get(f)), num(r.get(f))
                        agg[k][f] = "" if a is None and b is None else str((a or 0) + (b or 0))
            units[k].add(r.get("entity_id"))
        _add(notes, f"{source}: {count_noun(len(rs), 'row')} of single units added up to {count_noun(len(agg), 'account-day reading')} (one row per unit and date in the export)", "aggregated", "none")
        rs = list(agg.values())
    if source == "telemetry":
        last, conflicts, order = {}, [], []
        for r in rs:
            d = parse_date(r.get("snapshot_date")); k = (r.get("account_id"), d) if d else None
            if k is None: order.append(r); continue
            if k in last:
                o = last[k]
                if any(o.get(f) != r.get(f) for f in ("licensed", "activated", "active_30d", "usage_volume")) and k not in conflicts: conflicts.append(k)
                order[order.index(o)] = r
            else: order.append(r)
            last[k] = r
        if conflicts:
            _add(notes, f"conflict: {count_noun(len(conflicts), 'account')} {'has' if len(conflicts) == 1 else 'have'} two different values on the same date (for example {conflicts[0][0]} {conflicts[0][1].isoformat()}); kept the last row", "conflict", fix_for(source))
        rs = order
    ranges = []
    if source == "gs_company": ranges = [(f, 0, 100) for f in SCORES] + [("nps", -100, 100)]
    if source == "telemetry": ranges = [(f, 0, None) for f in ("licensed", "activated", "active_30d", "active_7d", "admin_changes_30d", "usage_volume", "usage_commit")] + [("current_version_pct", 0, 100)]
    bad = []
    for r in rs:
        for f, lo, hi in ranges:
            v = num(r.get(f))
            if v is not None and (v < lo or (hi is not None and v > hi)):
                bad.append(f"out of range: {f} {r[f]} for {r.get('account_id')}, stored as not available"); r[f] = ""
    for b in bad[:10]: _add(notes, b, "out_of_range", fix_for(source))
    if len(bad) > 10: _add(notes, f"and {len(bad) - 10} more out of range values, stored as not available", "out_of_range", fix_for(source))
    return rs

def _plain(x): return plain_name(x)

def same_person(a, b):
    """True when an owner cell names the CSM (config csm.name): an owner column that holds the CSM is not the account executive."""
    x, y = _plain(re.sub(r"\(.*?\)", "", str(a or ""))), _plain(b)
    return bool(x and y and x == y)

def note_date(v, now):
    """The date of a note as the export gives it, or 'not available' (never a future date)."""
    d = parse_date(v)
    return d.isoformat() if d and d <= now else "not available"

LEGAL = re.compile(r"\b(ltd|limited|inc|incorporated|llc|l l c|llp|plc|gmbh|ag|sa|s a|sas|s a s|srl|s r l|spa|s p a|bv|b v|nv|n v|pty|pte|sdn bhd|bhd|oy|ab|kk|k k|co|corp|corporation|company|group|holdings|the)\b")

ABBREV = {"and": "", "intl": "international", "int'l": "international", "svcs": "services", "svc": "services", "mfg": "manufacturing", "tech": "technology",
          "technologies": "technology", "sys": "systems", "dept": "department", "univ": "university", "assoc": "association", "bros": "brothers", "ctr": "centre", "center": "centre"}

def dup_key(name):
    """A name with legal suffixes, '&'/'and', case, punctuation and common abbreviations set aside ('ACME Limited', 'Acme Ltd' and 'Acme' -> 'acme'):
    two accounts with the same key are reported as a possible duplicate (never merged by themselves)."""
    import unicodedata      # accents folded ('Café' = 'Cafe') and the spaces closed up ('Stream well' = 'Streamwell'): still the whole name, so two different names never meet
    folded = "".join(c for c in unicodedata.normalize("NFKD", str(name or "")) if not unicodedata.combining(c))
    words = [ABBREV.get(w, w) for w in LEGAL.sub(" ", _plain(folded)).split()]
    return "".join(w for w in words if w)

ALIASES = {}      # plain name in another export -> account id, from accounts.same_as entries that name no account row

def same_account(acc_rows, cfg, notes, skip=()):
    """Two rows that are one customer under two spellings ('Wickfield Energy Data' and 'Wickfield Energy Data Ltd').
    config accounts.same_as {"<name or id of the copy>": "<name or id of the account kept>"}: the copy's row is dropped and every row naming it
    (tickets, usage, contacts) joins the kept account. accounts.keep_separate [["A", "B"]]: two accounts the CSM says are different.
    Any other pair whose names match once legal suffixes, case and punctuation are set aside is reported for the CSM to decide (never merged
    by itself). Returns [(dropped row, kept row)]."""
    acc = cfg.get("accounts") or {}; same = acc.get("same_as") or {}; sep = {frozenset(_plain(x) for x in p) for p in acc.get("keep_separate") or [] if isinstance(p, list)}
    key = lambda r: {_plain(r.get("id")), _plain(r.get("name"))} - {""}
    find = lambda x: next((r for r in acc_rows if _plain(x) in key(r)), None)
    merged = []
    for copy, keep in same.items():
        if _plain(copy) in skip or _plain(keep) in skip: continue      # a second row of one CRM id: already read as one account (said by the caller)
        a, b = find(copy), find(keep)
        if a is None and b is not None:      # a name no account row carries (a usage or ticket export's own spelling): rows naming it join the kept account
            ALIASES[_plain(copy)] = b["id"]
            notes.add(f"rows naming {copy!r} join {b.get('name') or b.get('id')} (your accounts.same_as)", "same_as", "config"); continue
        if a is None or b is None or a is b:
            notes.add(f"accounts.same_as: {copy!r} -> {keep!r} not applied ({'no account named ' + repr(copy if a is None else keep) if a is None or b is None else 'the same account'})", "same_as", "config")
            continue
        acc_rows.remove(a); merged.append((a, b))
        notes.add(f"{a.get('name') or a.get('id')} is read as the same customer as {b.get('name') or b.get('id')} (your accounts.same_as): its rows join that account", "same_as", "config")
    base = {}
    for r in acc_rows:
        b = dup_key(r.get("name"))
        if b: base.setdefault(b, []).append(r)
    for rs in base.values():
        if len(rs) < 2 or frozenset(_plain(r.get("name")) for r in rs[:2]) in sep: continue
        nm = [str(r.get("name") or r.get("id")) for r in rs]
        zero = [str(r.get("name")) for r in rs if num(r.get("arr")) in (0, None)]
        notes.add(f"possible duplicate accounts: {' / '.join(nm)}" + (f" ({', '.join(zero)} has no revenue)" if zero and len(zero) < len(rs) else "") +
                  f". Say which in your own words: python3 scripts/feedback_text.py \"{nm[0]} and {nm[1]} are the same customer, keep {nm[0]}\" (or \"... are different customers\"). "
                  f"It writes config accounts.same_as ({{\"{nm[1]}\": \"{nm[0]}\"}}) or accounts.keep_separate for you; the next ingest applies it",
                  "possible_duplicate", "CRM")
    return merged

def assign_segments(acc_rows, seg, notes=None):
    """{account id: (segment, source)} from the company's segment rule (config segment), or {} when the export decides.
      column  the export's segment column (the contract maps the CSM's own column to it): a value in white_glove_values is white glove, any other value scale,
              a blank cell scale (flagged); no value in the whole column: the top-N rule below
      list    white_glove_accounts: an account id or a name (case and punctuation ignored) on the list is white glove, every other account scale; a name on
              the list that is in no account is reported
      top_n / no rule   the export's own segment column when it has values (the demo), else the top N by ARR (assumed)
    Every assumed segment is labelled in its source."""
    seg = seg or {}; rule = seg.get("rule"); out = {}; say = (lambda t, k, f: _add(notes, t, k, f)) if notes is not None else (lambda *a: None)
    if rule == "list" and seg.get("white_glove_accounts"):
        want = {_plain(x) for x in seg["white_glove_accounts"]}; hit = set()
        for r in acc_rows:
            ids = {_plain(r.get("id")), _plain(r.get("name"))} - {""}
            if ids & want: hit |= ids & want; out[r["id"]] = ("white_glove", "export: your white-glove list")
            else: out[r["id"]] = ("scale", "export: not on your white-glove list")
        lost = [x for x in seg["white_glove_accounts"] if _plain(x) not in hit]
        if lost: say(f"on your white-glove list but in no account of the export: {', '.join(lost[:10])}{f' and {len(lost) - 10} more' if len(lost) > 10 else ''} (check the spelling or the account id)", "segment_list", "CRM")
        return out
    if rule == "arr_min" and seg.get("white_glove_min_arr") is not None:
        lo = num(seg.get("white_glove_min_arr")); none = []
        for r in acc_rows:
            v = num(r.get("arr"))
            if v is None: none.append(r.get("name") or r["id"]); out[r["id"]] = ("white_glove", f"assumed: no revenue on record, so your rule (revenue at least {seg['white_glove_min_arr']}) cannot place it; white glove, the safe default")
            else: out[r["id"]] = ("white_glove" if v >= lo else "scale", f"your rule: revenue at least {seg['white_glove_min_arr']}")
        if none: say(f"{count_noun(len(none), 'account')} have no revenue, so your revenue rule cannot place them: treated as white glove (the safe default): {named(none)}", "segment_no_arr", "CRM")
        ccys = sorted({str(r.get("currency") or "").strip() for r in acc_rows if (r.get("currency") or "").strip()})
        if len(ccys) > 1: say(f"your revenue rule compares each account in its own currency ({', '.join(ccys)}); no amount is converted, so check the accounts near the line", "segment_mixed_currency", "set-up")
        return out
    if rule == "column" and seg.get("white_glove_values") and any((r.get("segment") or "").strip() for r in acc_rows):
        wg = {_plain(x) for x in seg["white_glove_values"]}; blank = [r for r in acc_rows if not (r.get("segment") or "").strip()]
        for r in acc_rows:
            v = (r.get("segment") or "").strip()
            out[r["id"]] = (("white_glove" if _plain(v) in wg else "scale"), f"export: column {seg.get('column') or 'segment'} = {v}") if v else ("scale", f"assumed: column {seg.get('column') or 'segment'} is blank")
        if not any(x[0] == "white_glove" for x in out.values()):
            say(f"no account has a white-glove value in column {seg.get('column') or 'segment'} ({', '.join(seg['white_glove_values'])}): every account is scale; check the spelling of the values", "segment_values", "CRM")
        if blank: say(f"{count_noun(len(blank), 'account')} have a blank {seg.get('column') or 'segment'}: treated as scale (assumed)", "segment_blank", "CRM")
        return out
    return out

# ---------------------------------------------------------------- WI-03: never a half-written account folder, never a silent loss of sources
ALLOW_FEWER = "--allow-fewer-sources"

# Feeds a scan can do without: losing one is said (WARNING), never a STOP. Losing any other source (accounts, contacts, subscriptions,
# opportunities, telemetry, feature usage, the CS platform, tickets) would wipe core data from every record, so it stops.
OPTIONAL_SOURCES = {"brief", "web", "call", "invoice"}

def _present(prof):
    return {k for k, v in ((prof or {}).get("sources") or {}).items() if (v or {}).get("present")}

def lost_sources(prof, new_ids, out):
    """A STOP message when this export is the same portfolio as the last ingest (most of its accounts were there before), read from the
    same inbox or a folder inside it (data/inbox/salesforce after data/inbox), but lacks sources the last ingest read; None otherwise.
    A different export folder of the same portfolio (another tool, a new drop) that lacks sources gets a WARNING line, not a STOP. Read before anything is written, so a refusal changes nothing."""
    if ALLOW_FEWER in sys.argv or out != ROOT / "data/accounts": return None
    try: prev = json.loads((ROOT / "state/capabilities.json").read_text(encoding="utf-8"))
    except (OSError, ValueError): return None
    old_ids = {p.stem for p in out.glob("*.json")} if out.is_dir() else set()
    new_ids = set(new_ids)
    if not old_ids or not new_ids or len(new_ids & old_ids) * 2 < len(new_ids): return None      # a different portfolio: a new start, not a loss
    def on_disk(k):      # the file is there but could not be used (unreadable dates, no rows): its own data check says so; this is about files gone
        f = (((prof.get("sources") or {}).get(k)) or {}).get("file")
        return bool(f) and (ROOT / str(prof.get("inbox")) / f).exists()
    lost = sorted(k for k in _present(prev) - _present(prof) if not on_disk(k))
    if not lost: return None
    try: was, now_in = (ROOT / str(prev.get("inbox"))).resolve(), (ROOT / str(prof.get("inbox"))).resolve()
    except (OSError, TypeError): was = now_in = None
    core = [k for k in lost if k not in OPTIONAL_SOURCES]
    if not core or (was and now_in and now_in != was and was not in now_in.parents):      # optional feeds only, or another export folder: said loudly, not refused
        print(f"WARNING: this export has no {', '.join(lost)} data, which the last ingest read from {prev.get('inbox')}: those sections are now empty on every account record.")
        return None
    return (f"STOP: this export has no {', '.join(core)} data" + (f" (nor {', '.join(k for k in lost if k not in core)})" if len(core) < len(lost) else "") + ", which the last ingest read (from {prev.get('inbox')}). Reading it would wipe that data "
            f"from every account record, so nothing was changed. Point ingest at the whole export folder (python3 scripts/ingest.py {prev.get('inbox')}), "
            f"or, if those sources really are gone, run it again with {ALLOW_FEWER}.")

def _staging(out):
    """A fresh empty folder beside `out` to build the new records in. A swap left half done by an interrupted run is finished first."""
    import shutil
    old = out.with_name(f".{out.name}.old")
    if not out.exists() and old.is_dir(): old.replace(out)      # interrupted between the two renames: the last complete folder comes back
    for leftover in out.parent.glob(f".{out.name}.new-*"):      # a dead run's half-built folder; never the folder of an ingest still running
        try: pid = int(leftover.name.rsplit("-", 1)[1])
        except ValueError: pid = None
        if pid is not None and pid != os.getpid() and _alive(pid): continue
        shutil.rmtree(leftover, ignore_errors=True)
    if old.is_dir(): shutil.rmtree(old, ignore_errors=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(f".{out.name}.new-{os.getpid()}"); tmp.mkdir()
    if out.is_dir():      # anything in the folder that is not an account record (other files, sub-folders) is carried over unchanged
        for f in out.iterdir():
            if f.is_dir(): shutil.copytree(f, tmp / f.name, symlinks=True)
            elif f.suffix != ".json": shutil.copy2(f, tmp / f.name, follow_symlinks=False)
    return tmp

def _alive(pid):
    try: os.kill(pid, 0)
    except ProcessLookupError: return False
    except (PermissionError, OSError): return True      # it exists but is not ours: leave it alone
    return True

def _swap_in(tmp, out):
    """The finished folder replaces the old one in two renames; until the first, readers see the old folder whole."""
    import shutil
    old = out.with_name(f".{out.name}.old")
    if out.exists(): out.replace(old)
    tmp.replace(out)
    shutil.rmtree(old, ignore_errors=True)

def main():
    skip = {i + 1 for i, a in enumerate(sys.argv) if a in ("--out", "--stack")}
    args = [a for i, a in enumerate(sys.argv) if i > 0 and not a.startswith("--") and i not in skip]
    inbox = (ROOT / args[0]).resolve() if args else default_inbox()      # no folder given: the one recorded at set-up (config/adapters.json inbox)
    note = use_setup_preview(inbox)      # /connect during set-up: the CSM's words, not the demo's (apply and /start rebuild under the real config)
    if note: print(note)
    out = ROOT / (sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else "data/accounts")
    prof = profile_data.profile(inbox, sys.argv[sys.argv.index("--stack") + 1] if "--stack" in sys.argv else None, samples=True)
    checks = []
    for sname, i in prof["sources"].items():
        for n in i.get("read_notes", []):
            print(n); checks.append({"kind": "no_header" if "no header" in n else "delimiter" if "delimited" in n else "encoding", "text": n, "fix_in": fix_for(sname)})
    for n in prof.get("prepared") or []: print(f"built from your files: {n}"); checks.append({"kind": "derived_file", "text": n, "fix_in": "none"})
    seen_why = {}
    for k, why in (prof.get("unreadable_dates") or {}).items(): seen_why.setdefault(why, k.split(".", 1)[0])
    for why, s_ in seen_why.items():
        t = f"not assessed: {s_} ({why}): save the column as a date (2026-11-23), a month (2026-11) or a Unix timestamp"
        print(t); checks.append({"kind": "unreadable_dates", "text": t, "fix_in": fix_for(s_)})
    for sh in prof.get("shared_columns") or []:
        t = (f"one column for two measures: {sh['source']} column {sh['column']!r} is used for {sh['kept']} only, not for {sh['dropped']} "
             f"(list it under shared_columns_ok in the stack file if it really means both)")
        print(f"WARNING: {t}"); checks.append({"kind": "shared_column", "text": t, "fix_in": "stack file"})
    cad = prof.get("telemetry_cadence") or {}
    if cad.get("confirm"): print(f"to confirm: {cad['confirm']}"); checks.append({"kind": "cadence", "text": cad["confirm"], "fix_in": "set-up"})
    ai = prof["sources"]["account"]
    if ai["present"] and ai["rows"] == 0:
        sys.exit(f"STOP: the account export {ai['file']} has a header row but no rows. Export the accounts again.")
    if prof["blockers"]:
        sys.exit(f"STOP: required columns missing: {', '.join(prof['blockers'])}. Add an alias in config/data_contract.json or fix the export.")
    if not prof["sources"]["account"]["present"]:
        sys.exit("STOP: no account export found. Nothing can be assessed without an account list.")
    contract = _contract()
    cfg, now = company(), today()
    csm_name = (cfg.get("csm") or {}).get("name")

    def rows(source):
        """Rows of one source with canonical field names, or None when the source is absent."""
        info = prof["sources"][source]
        if not info["present"]: return None
        cols = {f: v["column"] for f, v in info["fields"].items() if v.get("column")}
        vm = {f.split(".", 1)[1]: m for f, m in prof.get("value_maps", {}).items() if f.startswith(source + ".")}
        _, rs, _ = read_csv(inbox / info["file"])
        rag = sum(1 for r in rs if None in r or any(v is None for v in r.values()))      # more or fewer cells than the header
        if rag: RAGGED[info["file"]] = rag
        return [{f: vm.get(f, {}).get((r.get(c) or "").strip(), (r.get(c) or "").strip()) for f, c in cols.items()} for r in rs]

    def by(rs, key):
        d = {}
        for r in rs or []: d.setdefault(r.get(key, ""), []).append(r)
        return d

    notes = Notes()
    acc_rows, seen = [], {}
    UNMATCHED.clear(); BLANK_IDS.clear(); RAGGED.clear()
    raw_acc = rows("account")
    bad_dates, two_digit = {}, []      # account date cells that cannot be read: named per account, never silently "no renewal date"
    for r in raw_acc:
        for f in ("renewal_date", "contract_start"):
            v = (r.get(f) or "").strip()
            if v and TWO_DIGIT_YEAR.match(v):
                bad_dates.setdefault((f, "a two-digit year is refused (1/1/70 could be 1970 or 2070); write the year in full"), []).append(f"{r.get('name') or r.get('id')} ({v!r})"); r[f] = ""; two_digit.append((r, f, v))
    settle_date_order("account", raw_acc, notes, (company() or {}).get("date_order"))
    for r, f, v in two_digit: r["_bad_" + f] = v
    for r in raw_acc:
        for f in ("renewal_date", "contract_start"):
            v = (r.get(f) or "").strip()
            if v and not parse_date(v):
                bad_dates.setdefault((f, "not a date that exists or can be read"), []).append(f"{r.get('name') or r.get('id')} ({v!r})"); r["_bad_" + f] = v
    for (f, why), who in bad_dates.items():
        notes.add(f"{f.replace('_', ' ')} unreadable for {count_noun(len(who), 'account')}, {why}: {named(who)}. These accounts have no {f.replace('_', ' ')} until the export is fixed"
                  + (" (they are left out of the renewal review)" if f == "renewal_date" else ""), "date_unreadable", "CRM")
    ccol = (prof["sources"]["account"]["fields"].get("country") or {}).get("column")
    why_region = region_not_country(ccol, [r.get("country") for r in raw_acc]) if ccol else None
    if why_region:
        notes.add(why_region, "region_not_country", "CRM")
        for r in raw_acc: r["country"] = ""
    neg = [r for r in raw_acc if (num(r.get("arr")) or 0) < 0]
    if neg:
        who = [f"{r.get('name') or r.get('id')} ({r.get('arr')})" for r in neg]
        notes.add(f"negative revenue refused for {count_noun(len(neg), 'account')}, stored as not available: {named(who)}", "arr_negative", "CRM")
        for r in neg: r["arr"] = ""
    if "account.id" in (prof.get("derived") or {}):      # no id column: the id is made from the name, the same way every run
        ids_, dups_ = profile_data.assigned_ids([r.get("name") for r in raw_acc])
        if dups_: sys.exit("STOP: the same account name appears on more than one row of " + ai["file"] + ": " + "; ".join(repr(d) for d in dups_[:5]) +
                           ". With no id column, two rows with one name cannot be told apart. Remove or rename one, or add an id column, and run this again. Nothing was changed.")
        for r, i_ in zip(raw_acc, ids_): r["id"] = i_ or "account"
        notes.add(f"no id column in {ai['file']}: each account's id is made from its name (for example {raw_acc[0].get('name')!r} -> {raw_acc[0]['id']!r})"
                  if raw_acc else f"no id column in {ai['file']}", "id_from_name", "CRM")
    # a column of the account file that no rule reads stays on the record as "extra": context for a person and the agents, used by no rule.
    # A value that reads like an instruction is not kept; a column whose name does is not read at all (scripts/flex_rules.py, docs/NEW_COLUMNS.md)
    xcols = [h for h in ((prof.get("unmapped_headers") or {}).get(ai["file"]) or [])]
    if xcols and raw_acc:
        import injection
        _h, raw_rs, _n = read_csv(inbox / ai["file"])
        if len(raw_rs) == len(raw_acc):
            cap = ((contract.get("flex") or {}).get("extra_value_chars")) or 200
            held, sens = set(), set()
            for r, rr in zip(raw_acc, raw_rs):
                ex = {}
                for h in xcols:
                    v = clean_text((rr.get(h) or "").strip() or None)
                    if not v: continue
                    if injection.looks_injected(v): held.add(h); continue
                    if SENSITIVE_COL.search(str(h)) or SENSITIVE_VAL.search(str(v)): sens.add(h); continue      # personal identifiers never ride into the record agents read (WI-19)
                    ex[h] = str(v)[:cap]
                if ex: r["_extra"] = ex
            for h in sorted(sens):
                notes.add(f"extra column {h!r} in {ai['file']}: it looks like a personal identifier (a name for one, or a value shaped like a social security or card number); those values are not kept on the account record", "extra_withheld", "export")
            for h in sorted(held):
                notes.add(f"extra column {h!r} in {ai['file']}: a value reads like an instruction to an assistant; those values are not kept (they are data, never instructions)", "extra_withheld", "export")
    for w in (prof.get("flex") or {}).get("withheld") or []:
        notes.add(f"column {w['column']!r} in {w['file']} is withheld: its {'name' if w['why'].startswith('the header') else 'values'} read like an instruction to an assistant (it is data, never an instruction). Rename or remove the column in the export", "column_withheld", "export")
    for w in (prof.get("flex") or {}).get("matches") or []:
        notes.add(f"column {w['column']!r} in {w['file']} looks like {w['field']} ({w['why']}). It is NOT used until you confirm it: python3 scripts/accept_data.py status, then confirm <id>", "column_rule_match", "export")
    for r in raw_acc:
        k = idkey(r.get("id"))
        if k in seen: seen[k].append(r)
        else: seen[k] = [r]; acc_rows.append(r)
    dups = [v for v in seen.values() if len(v) > 1]
    same_cfg = {frozenset((_plain(a), _plain(b))) for a, b in ((cfg.get("accounts") or {}).get("same_as") or {}).items()}
    also_named, said_same = {}, set()
    for v in dups:      # one CRM id on two rows: read as ONE account (the first row's name, revenue and dates); every row naming either joins it
        others = [x.get("name") for x in v[1:] if (x.get("name") or "").strip() and _plain(x.get("name")) != _plain(v[0].get("name"))]
        if others: also_named[v[0]["id"]] = others
        if others and all(frozenset((_plain(o), _plain(v[0].get("name")))) in same_cfg for o in others):
            said_same |= {_plain(o) for o in others}
            notes.add(f"{', '.join(others)} is read as the same customer as {v[0].get('name')} (one CRM id {v[0].get('id')}, your accounts.same_as): its rows join that account", "same_as", "config")
    for v in [v for v in dups if not set(_plain(x.get("name")) for x in v[1:]) <= said_same][:10]:
        nm = [x.get("name") or "no name" for x in v]
        notes.add(f"possible duplicate accounts: duplicate account id {v[0].get('id')} on {len(v)} rows of {ai['file']} ({' / '.join(nm)}). Read as one account for now: the first row's name, "
                  f"revenue and dates are used; usage, tickets and other rows naming any of them join it (the other row's revenue, {', '.join(str(x.get('arr') or 'none') for x in v[1:])}, is not added). "
                  + (f"Say it in your own words: python3 scripts/feedback_text.py \"{nm[1]} and {nm[0]} are the same customer, keep {nm[0]}\", or fix the id in the CRM"
                     if len(v) == 2 and nm[1] != nm[0] else "Fix the id in the CRM"), "duplicate_id", "CRM")
    if len(dups) > 10: notes.add(f"and {len(dups) - 10} more duplicate account ids in {ai['file']}", "duplicate_id", "CRM")
    merged = same_account(acc_rows, cfg, notes, skip=said_same | {_plain(n) for ns in also_named.values() for n in ns})      # the CSM's "these are one" (config accounts.same_as) and a near-duplicate check
    rule = (cfg.get("segment") or {}).get("rule")
    if rule in ("top_n", "list", "arr_min"):      # the CSM's own rule always wins: an export column that looks like a segment (a plan or tier) is not the segment
        vals = sorted({(r.get("segment") or "").strip() for r in acc_rows} - {""})
        if vals:
            notes.add(f"your segment rule ({'top ' + str(cfg['segment'].get('white_glove_top_n_by_arr_when_unknown')) + ' by revenue' if rule == 'top_n' else 'revenue at least ' + str(cfg['segment'].get('white_glove_min_arr')) if rule == 'arr_min' else 'your white-glove list'}) "
                      f"is used; the export's segment-like column (values {', '.join(vals[:5])}) is not the segment. To use that column instead, answer the set-up segment "
                      "question with a column rule", "segment_rule_wins", "set-up")
        for r in acc_rows: r.pop("segment", None)
    segs = assign_segments(acc_rows, cfg.get("segment"), notes)      # before the notes are printed: its own notes are part of them
    guess_scale = set()      # accounts a tier-word guess would put in scale: held white glove until confirmed, also on the first run
    if not segs and rule not in ("top_n", "list", "arr_min"):      # no rule of the CSM's: common tier words in the segment column are read as a labelled GUESS
        guessed = {}
        for r in acc_rows:
            v = (r.get("segment") or "").strip(); g = tier_guess(v) if v not in ("white_glove", "scale") else None
            if g:
                # a guess never opens sending: a tier word that reads as scale stays white glove until the CSM confirms the move
                segs[r["id"]] = ("white_glove", f"guess: tier words read as {g.replace('_', ' ')} (confirm in /setup)") if g == "white_glove" else \
                                ("scale", f"guess: tier words read as scale (confirm in /setup)")
                if g == "scale": guess_scale.add(r["id"])
                guessed.setdefault(g, set()).add(v)
        if guessed:
            notes.add("segment GUESSED from tier words (shown as a guess on every account, not your rule): " + "; ".join(f"{', '.join(sorted(v))} -> {k.replace('_', ' ')}" for k, v in sorted(guessed.items()))
                      + (". A guess never opens sending: accounts guessed as scale stay white glove until you confirm each move (python3 scripts/accept_data.py move <id>)" if guessed.get("scale") else "")
                      + ". To make it yours, answer the set-up segment question: column <your tier column> = " + ", ".join(sorted(guessed.get("white_glove", []))), "segment_guess", "set-up")
    canon = {idkey(r["id"]): r["id"] for r in acc_rows}
    names = {}
    for r in acc_rows:
        n = _plain(r.get("name"))
        if n and len(n) >= 3: names[n] = r["id"] if n not in names else None      # a name two accounts share joins nothing
    names = {k: v for k, v in names.items() if v}
    for aid, others in also_named.items():      # the other row of one CRM id: rows naming it join the account
        for o in others:
            if _plain(o) and len(_plain(o)) >= 3: names[_plain(o)] = canon.get(idkey(aid), aid)
    for k, v in ALIASES.items(): names[k] = v
    for gone, kept in merged:      # rows that name the merged account (its id or its name) join the account it is the same as
        canon[idkey(gone.get("id"))] = kept["id"]
        if _plain(gone.get("name")): names[_plain(gone.get("name"))] = kept["id"]
    alts = {}
    if prof.get("join_keys"):      # a source keyed by another column of the account file: that column's value -> the account id
        _, raw_file, _ = read_csv(inbox / ai["file"])
        for s_, col in prof["join_keys"].items():
            alts[s_] = {idkey(rf.get(col)): canon.get(idkey(r["id"]), r["id"]) for rf, r in zip(raw_file, raw_acc) if (rf.get(col) or "").strip()}
            notes.add(f"{s_}: joined through column {col!r} of {ai['file']} (the export holds that key, not the account id)", "joined_by_key", "none")
    for s_, j in (prof.get("joins") or {}).items():
        if j["rows"] and not j["matched"]:
            notes.add(f"NOT JOINED: {j['plain']}. Its checks are not assessed until it joins", "join_none", "stack file")
    changed = {}; raw_src = {s: rows(s) for s in SOURCES_WITH_ACCOUNT}
    if raw_src.get("telemetry"):
        week_start_dates(raw_src["telemetry"], ((prof["sources"]["telemetry"]["fields"].get("snapshot_date") or {}).get("column")), now, notes)
    shown = {}
    for r in acc_rows: shown.setdefault(_plain(r.get("name")), []).append(r.get("name"))
    ex = {s: clean_export(s, raw_src[s], now, canon, notes, changed, names, alts.get(s), shown) for s in SOURCES_WITH_ACCOUNT}
    der = prof.get("derived") or {}
    tel_assumed_date = "telemetry.snapshot_date" in der
    active_of_licensed = bool(prof.get("one_active_count"))      # one active count, no live count: its share is read against licensed (compute_metrics)
    for t in ex["telemetry"] or []:
        if tel_assumed_date and not (t.get("snapshot_date") or "").strip(): t["snapshot_date"] = now.isoformat()
    for c in ex["case"] or []:
        for f in ("created", "closed"):
            if c.get(f): c[f] = iso_date(c[f])
        for f in ("subject", "description"):
            if c.get(f): c[f] = clean_text(c[f])
    for c in ex["call"] or []:
        if c.get("date"): c["date"] = iso_date(c["date"])
    # ---- what was changed or dropped, one line per kind (WI-41)
    if ex["case"]:
        no_id = [c for c in ex["case"] if not (c.get("id") or "").strip()]
        if no_id:      # tickets with no id are synthesised an id (account, created date, row) instead of dropped by every later check
            import hashlib
            used_ids = set()
            for c in no_id:      # the id is a hash of the ticket's own fields, so it stays the same when other tickets drop out; a counter only on an exact collision
                h = hashlib.sha1("|".join(str(c.get(k) or "") for k in ("account_id", "created", "subject", "priority", "status")).encode("utf-8")).hexdigest()[:8]
                i_ = f"synth-{c.get('account_id') or 'unmatched'}-{(c.get('created') or 'nodate')[:10]}-{h}"; n_ = 2
                while i_ in used_ids: i_ = f"synth-{c.get('account_id') or 'unmatched'}-{(c.get('created') or 'nodate')[:10]}-{h}-{n_}"; n_ += 1
                used_ids.add(i_); c["id"] = i_
            notes.add(f"WARNING: {count_noun(len(no_id), 'ticket')} in {prof['sources']['case']['file']} have no ticket id"
                      + (" (the export has no id column)" if not (prof["sources"]["case"]["fields"].get("id") or {}).get("column") else "")
                      + ": each was given a made-up id (synth-<account>-<created>-<hash of the ticket's fields>) so it is counted, not dropped. Add the ticket number column to the export", "ticket_id_synthesised", "export")
    if ex["call"]:
        gone = [c.get("call_id") or "?" for c in ex["call"] if c.get("call_id") and not (inbox / (c.get("path") or f"transcripts/{c['call_id']}.txt")).is_file()]
        if gone: notes.add(f"calls: {count_noun(len(gone), 'row')} of the call index point to a transcript file that is not there, so their keyword scan is skipped: {named(gone)}", "transcript_missing", "export")
    if ex["subscription"]:
        sub_arr = {}
        for x in ex["subscription"]:
            if num(x.get("arr")) is not None: sub_arr[x["account_id"]] = sub_arr.get(x["account_id"], 0) + num(x["arr"])
        clash = [f"{r.get('name') or r['id']} (account {num(r.get('arr')):,.0f}, product lines {sub_arr[r['id']]:,.0f})" for r in acc_rows
                 if sub_arr.get(r["id"]) and (num(r.get("arr")) or 0) > 0 and max(sub_arr[r["id"]], num(r["arr"])) > 2 * min(sub_arr[r["id"]], num(r["arr"]))]
        if clash: notes.add(f"revenue disagrees by more than two times between the account file and the product lines for {count_noun(len(clash), 'account')}: {named(clash, 5)}. "
                            "The account file's figure is used; check which is right", "arr_conflict", "CRM")
    for s_, rs_ in BLANK_IDS.items():
        notes.add(f"{s_}: {count_noun(len(rs_), 'row')} with a blank account id were left out (they name no account)", "blank_id_dropped", fix_for(s_))
    for f_, n_ in RAGGED.items():
        notes.add(f"{f_}: {count_noun(n_, 'row')} have more or fewer cells than the header (ragged): read as far as they go; check the export", "ragged_rows", "export")
    try:
        _sn, _st = profile_data.stack_for(inbox, sys.argv[sys.argv.index("--stack") + 1] if "--stack" in sys.argv else None)
        used = {i.get("file") for i in prof["sources"].values()}
        for s_, spec in contract["sources"].items():
            if not prof["sources"].get(s_, {}).get("present") or spec["file"].endswith(("/", ".json")): continue
            pats = ((_st.get("sources") or {}).get(s_) or {}).get("patterns", []) + (spec.get("patterns") or [])
            other = sorted({str(p.relative_to(inbox)) for pat in pats for p in inbox.glob(pat) if p.is_file()} - used)
            other = [o for o in other if not o.startswith("_derived")]
            if other: notes.add(f"{s_}: {count_noun(len(other), 'more file')} look like this export and were not read: {named(other, 5)} (one file per export is read: {prof['sources'][s_]['file']})", "second_file_ignored", "export")
    except (SystemExit, OSError, ValueError, KeyError): pass
    arr_col = ((prof["sources"]["account"]["fields"].get("arr") or {}).get("column")) or ""
    notes_col = ((prof["sources"]["account"]["fields"].get("notes") or {}).get("column")) or ""
    notes_is_crm = bool(re.fullmatch(r"(account[ _]?)?description(__c)?", notes_col.strip(), re.I))      # Salesforce's account Description, not a CSM notes column
    hdr_ccy = (re.search(r"\(([A-Z]{3})\)", arr_col) or [None, None])[1]
    hdr_ccy = hdr_ccy if hdr_ccy in ISO_CCY else None      # "ARR (Net)" or "(TBC)" is not a currency
    if changed:
        e = next(iter(changed.items()))
        t = f"matched {len(changed)} ids that differed only in case or spaces (for example '{e[0]}' -> {e[1]})"
        notes.insert(len(dups[:10]) + (len(dups) > 10), t); notes.meta[t] = ("id_case", "export")
    for n in notes: print(n); checks.append({"kind": notes.meta[n][0], "text": n, "fix_in": notes.meta[n][1]})
    cf = (prof["sources"].get("case") or {}).get("fields") or {}
    ticket_state_known = bool((cf.get("status") or {}).get("present") or (cf.get("closed") or {}).get("present"))      # open or closed can be told apart
    contacts, subs, opps = by(ex["contact"], "account_id"), ex["subscription"], ex["opportunity"]
    gs = ex["gs_company"]; gs_by = {r["account_id"]: r for r in gs or []}
    ctas, tl, plans = rows("gs_cta"), rows("gs_timeline"), rows("gs_plan")
    # CS-platform rows (tasks, timeline, plans) join through THE one join (profile_data.account_keys, the same one join_stats reports): a
    # CS-platform id from gs_company, the account id, or the account NAME (a timeline exported with "Company Name" only). Keyed by account id.
    gs_keys = profile_data.account_keys([{"id": a["id"], "name": a.get("name"), "keys": [(gs_by.get(a["id"]) or {}).get("gsid")]} for a in acc_rows]
                                        + [{"id": kept["id"], "name": gone.get("name"), "keys": [gone.get("id")]} for gone, kept in merged]
                                        + [{"id": aid, "name": o} for aid, os_ in also_named.items() for o in os_])
    def gs_join(rs, source):
        if rs is None: return None
        by_name = 0
        for r in rs:
            raw = r.get("company_gsid", ""); aid = profile_data.join_account(gs_keys, raw)
            r["_aid"] = canon.get(idkey(aid), aid) if aid else None
            if aid and profile_data._p(raw) not in {profile_data._p(k) for k in [aid, (gs_by.get(aid) or {}).get("gsid")]}: by_name += 1
        if by_name:
            notes.add(f"joined {count_noun(by_name, source + ' row')} on the account name (the export holds names, not ids)", "joined_by_name", "export")
            print(notes[-1]); checks.append({"kind": "joined_by_name", "text": notes[-1], "fix_in": "export"})
        return rs
    ctas, tl, plans = gs_join(ctas, "gs_cta"), gs_join(tl, "gs_timeline"), gs_join(plans, "gs_plan")
    ai_by_gsid = {}                       # [AI]-tagged rows dropped, per account, for the history store's count
    def drop_ai(rs):
        keep = []
        for r in rs:
            if is_ai(r): ai_by_gsid[r.get("_aid")] = ai_by_gsid.get(r.get("_aid"), 0) + 1
            else: keep.append(r)
        return keep
    if ctas is not None: ctas = drop_ai(ctas)
    if tl is not None: tl = drop_ai(tl)
    tel, feats, cases, calls = ex["telemetry"], ex["feature"], ex["case"], ex["call"]
    invoices = ex["invoice"]; invoices_by = by(invoices, "account_id")
    subs_by, opps_by = by(subs, "account_id"), by(opps, "account_id")
    ctas_by, tl_by, plans_by = by(ctas, "_aid"), by(tl, "_aid"), by(plans, "_aid")
    for rs in (ctas, tl, plans):
        for r in rs or []: r.pop("_aid", None)
    tel_by, feats_by, cases_by, calls_by = by(tel, "account_id"), by(feats, "account_id"), by(cases, "account_id"), by(calls, "account_id")

    # Money read with a guess (a decimal comma, a dot for thousands) or not read at all is said once, per value; amounts in different currencies are never ranked side by side.
    from common import parse_money
    row_ccy = lambda r: r.get("currency") or hdr_ccy or cell_ccy(r.get("arr"))
    guessed, unread = [], []
    for r in acc_rows:
        v, _c, why = parse_money(r.get("arr"))
        if why and v is None: unread.append(f"{r.get('name')}: {why}")
        elif why: guessed.append(f"{r.get('name')}: {why}")
    if unread:
        notes.add(f"revenue not read for {count_noun(len(unread), 'account')}, so they are left out of any ranking by revenue: " + "; ".join(unread[:5]) + (" ..." if len(unread) > 5 else "")
                  + ". Write the amount as a plain number in the export.", "money_unreadable", "export")
        print(notes[-1]); checks.append({"kind": "money_unreadable", "text": notes[-1], "fix_in": "export"})
    if guessed:
        notes.add(f"revenue read with a guess for {count_noun(len(guessed), 'account')}: " + "; ".join(guessed[:5]) + (" ..." if len(guessed) > 5 else "") + ". Check these amounts.", "money_guessed", "export")
        print(notes[-1]); checks.append({"kind": "money_guessed", "text": notes[-1], "fix_in": "export"})
    ccys = sorted({c for c in (row_ccy(r) for r in acc_rows if num(r.get("arr")) is not None) if c})
    no_ccy = [r.get("name") or r["id"] for r in acc_rows if num(r.get("arr")) is not None and not row_ccy(r)]
    if ccys and no_ccy:      # some amounts carry a currency and some do not ('$1.2M', a bare number): never ranked side by side
        notes.add(f"revenue currency not known for {count_noun(len(no_ccy), 'account')} ({named(no_ccy, 5)}; a bare $ or a plain number), while others are in {', '.join(ccys)}: "
                  "they are ranked on their own, never against the others. Put the currency in the header ('ARR (AUD)') or in a currency column", "currency_unknown", "export")
        print(notes[-1]); checks.append({"kind": "currency_unknown", "text": notes[-1], "fix_in": "export"})
    if len(ccys) > 1:
        notes.add(f"revenue is in {len(ccys)} currencies ({', '.join(ccys)}): amounts are ranked only against others in the same currency, never side by side, and never added up.",
                  "mixed_currency", "none")
        print(notes[-1]); checks.append({"kind": "mixed_currency", "text": notes[-1], "fix_in": "none"})

    # Segment when the export does not carry it: top N by ARR are white glove. Flagged as assumed.
    have_segment = any(r.get("segment") for r in acc_rows)
    top_n = set(); no_rank = False
    if not have_segment and not segs:
        if not any(num(r.get("arr")) for r in acc_rows):
            # no revenue in the export: a top-N-by-revenue rule cannot rank anyone (file order is not revenue). Every account gets the safe
            # treatment (segment-rules: white glove is reviewed every run and is never sent), labelled, until the CSM names their white-glove accounts.
            no_rank = True
            arr_why = (prof.get("unreadable_dates") or {}).get("account.arr") or (f"the revenue column {arr_col!r} is mapped but has no number in it" if arr_col else "no revenue column")
            notes.add(f"segment not assessed: {arr_why}, so the top-N-by-revenue rule cannot rank your accounts. Every account is treated as white glove "
                      "(the safe default: reviewed every run, nothing sent) until you name your white-glove accounts: answer the set-up segment question with a list "
                      "(\"list Name A, Name B\") or a column of your CRM", "segment_not_assessed", "set-up")
            print(notes[-1]); checks.append({"kind": "segment_not_assessed", "text": notes[-1], "fix_in": "set-up"})
        else:
            n_top = cfg["segment"]["white_glove_top_n_by_arr_when_unknown"]
            if len(ccys) > 1 or (ccys and no_ccy):      # each currency ranked on its own, its share of the top N in proportion to its accounts (rounded up): never euros against dollars
                import math
                for c in ccys + [None]:
                    grp = [r for r in acc_rows if (row_ccy(r) if num(r.get("arr")) is not None else None) == c and num(r.get("arr")) is not None]
                    if not grp: continue
                    k = math.ceil(n_top * len(grp) / max(1, sum(1 for r in acc_rows if num(r.get("arr")) is not None)))
                    top_n |= {r["id"] for r in sorted(grp, key=lambda r: num(r.get("arr")), reverse=True)[:k]}
            else:
                ranked = sorted(acc_rows, key=lambda r: num(r.get("arr")) or 0, reverse=True)
                top_n = {r["id"] for r in ranked[:n_top]}

    freshness = []
    tel_dates = sorted({d for d in (parse_date(r.get("snapshot_date")) for r in tel or []) if d})
    tel_max_age, _ = telemetry_max_age(cfg, cadence_of([(b - a).days for a, b in zip(tel_dates, tel_dates[1:])]))
    for s, label in (("telemetry", "snapshot_date"), ("case", "created"), ("call", "date")):
        rs = {"telemetry": tel, "case": cases, "call": calls}[s]
        dates = [d for d in (parse_date(r.get(label)) for r in rs or []) if d]
        stale = s == "telemetry" and dates and (now - max(dates)).days > tel_max_age      # the same line compute_metrics uses
        freshness.append({"source": s, "status": "absent" if rs is None else "stale" if stale else "ok", "as_of": max(dates).isoformat() if dates else None,
                          "age_days": (now - max(dates)).days if dates else None})

    all_snaps = [d for d in (parse_date(t.get("snapshot_date")) for t in tel or []) if d]
    window_start = min(all_snaps).isoformat() if all_snaps else None

    lost = lost_sources(prof, [r["id"] for r in acc_rows], out)      # WI-03: before the first write, so a refusal changes nothing
    if lost: sys.exit(lost)
    # History store: only when switched on and this is the main run. Refuses before anything is deleted if the store is another portfolio's.
    use_store = history_store.enabled() and out == ROOT / "data/accounts"
    if use_store:
        try: history_store.check_profile(); history_store.check_portfolio([a["id"] for a in acc_rows])
        except history_store.StoreRefused as e: sys.exit(f"STOP: {e}")
        tel_dates = {d for d in (parse_date(t.get("snapshot_date")) for t in tel or []) if d}
        tel_origin = "source" if len(tel_dates) > 1 else "snapshot"      # more than one date in the whole export: the source holds history
        feat_dates = {d for d in (parse_date(f.get("as_of")) for f in feats or []) if d}
        feat_origin = "source" if len(feat_dates) > 1 else "snapshot"
        run = now.isoformat(); payloads = {}
        for a in acc_rows:
            aid = a["id"]; g = gs_by.get(aid); gsid = g.get("gsid") if g else None
            pl = {"ai_excluded": ai_by_gsid.get(aid, 0) if (gsid or aid in ai_by_gsid) else 0}
            if tel is not None:
                pl["telemetry"] = [{"date": parse_date(t["snapshot_date"]).isoformat(), "licensed": num(t.get("licensed")), "activated": num(t.get("activated")),
                                    "active_30d": num(t.get("active_30d")), **tel_extra(t), "origin": tel_origin, "date_source": "export"}
                                   for t in tel_by.get(aid, []) if parse_date(t.get("snapshot_date"))]
            if feats is not None:
                byd = {}
                for f in feats_by.get(aid, []):
                    d = parse_date(f.get("as_of")); key = d.isoformat() if d else run
                    byd.setdefault(key, {"in_use": [], "src": "export" if d else "assumed: run date"})
                    if f.get("in_use", "").lower() == "true": byd[key]["in_use"].append(f["feature"])
                pl["features"] = [{"date": k, "in_use": v["in_use"], "origin": feat_origin, "date_source": v["src"]} for k, v in byd.items()]
            if g is not None:
                pl["scores"] = {k: num(g.get(k)) for k in ("health_score", "adoption_score", "engagement_score", "support_score", "sentiment_score", "nps")}
            if g is not None or opps is not None or a.get("arr"):
                rn = parse_date(a.get("renewal_date")) or (parse_date(g.get("next_renewal")) if g else None)
                pl["commercial"] = {"arr": num(a.get("arr")), "renewal_date": rn.isoformat() if rn else None,
                                    "opportunities": [{**{k: o.get(k) for k in ("id", "type", "stage", "close_date")}, "amount": num(o.get("amount"))} for o in opps_by.get(aid, [])]}
            if cases is not None: pl["tickets"] = cases_by.get(aid, [])
            if ctas is not None: pl["tasks"] = ctas_by.get(aid, [])
            if tl is not None and (gsid or aid in tl_by): pl["notes"] = tl_by.get(aid, [])
            payloads[aid] = pl
        tally = history_store.absorb(payloads, run_date=now)
        checks += [{"kind": w["kind"], "text": w["text"], "fix_in": "none"} for w in tally.get("warnings", [])]
        print(f"history store: {tally['points_added']} points added, {tally['restatements']} restated, {tally['left_export']} left the export, "
              f"{tally['ai_excluded']} [AI] rows excluded -> {history_store.root()}")

    afields = prof["sources"]["account"]["fields"]; gfields = (prof["sources"].get("gs_company") or {}).get("fields") or {}
    has_channel = bool((afields.get("channel_model") or {}).get("present"))
    has_partner = bool((afields.get("partner_name") or {}).get("column") or (gfields.get("partner") or {}).get("column"))
    dflt = str((cfg.get("channel") or {}).get("default") or "").strip().lower()
    dflt = {"partner": "partner_led", "partners": "partner_led", "partner-led": "partner_led", "reseller": "partner_led", "resellers": "partner_led"}.get(dflt, dflt)
    def norm_channel(v):
        """'Direct', 'DIRECT ', 'Partner', 'Reseller', 'Partner-led', 'Distributor' -> direct / partner_led / distributor; anything else kept as written, in lower case."""
        t = re.sub(r"[\s_-]+", " ", str(v or "").strip().lower())
        if not t: return ""
        if t in ("direct", "direct sale", "direct sales", "self serve", "self service", "online"): return "direct"
        if t in ("partner", "partners", "partner led", "partner sold", "reseller", "resellers", "resold", "via partner", "channel", "msp", "var"): return "partner_led"
        if t in ("distributor", "distribution", "distributors"): return "distributor"
        return t.replace(" ", "_")
    def channel_of(a, g):
        """The account's channel: the export's channel column when it has one (a blank cell: the company default, else 'unknown', read as partner-led);
        with only a partner column, a filled cell is partner-led and a blank one is the company default (config channel.default), else direct."""
        fixed = dflt if dflt and dflt not in ("unknown", "mixed", "some") else ""      # 'mixed': some customers buy through partners, so a blank says nothing
        if has_channel or not has_partner: return norm_channel(a.get("channel_model")) or fixed or "unknown"
        if (a.get("partner_name") or (g or {}).get("partner") or "").strip(): return "partner_led"
        return fixed or "direct"
    final_out = out; final_out.mkdir(parents=True, exist_ok=True)
    prev_seg = {}      # the segment each account had in the last run: a move from white glove to scale (which opens sending) is held until the CSM confirms it
    if final_out == ROOT / "data/accounts":
        for old in final_out.glob("*.json"):
            try: o = json.loads(old.read_text(encoding="utf-8")); prev_seg[o["account_id"]] = (o.get("segment"), str(o.get("segment_source") or ""))
            except (ValueError, KeyError, OSError): pass
    import accept_data as _ad
    confirmed_moves = _ad.confirmed_moves(); held = []; applied = []
    out = _staging(final_out)      # WI-03: built in a temp folder and swapped in at the end: an interrupted ingest never leaves mixed files
    n = 0; bad_seg = {}; inj_rows = []
    import progress
    for a in progress.track(acc_rows, "ingest accounts"):
        aid = a["id"]; g = gs_by.get(aid); gsid = g.get("gsid") if g else None
        history = sorted(({"date": parse_date(t["snapshot_date"]).isoformat(), "licensed": num(t.get("licensed")), "activated": num(t.get("activated")),
                           "active_30d": num(t.get("active_30d")), **tel_extra(t)} for t in tel_by.get(aid, []) if parse_date(t.get("snapshot_date"))), key=lambda x: x["date"])
        products = None if subs is None else [{"product": s["product"], "quantity": num(s.get("quantity"))} for s in subs_by.get(aid, [])]
        start, start_src = parse_date(a.get("contract_start")), "export"
        if not start:
            live = [h for h in history if (h["licensed"] or 0) > 0]
            if not live: start, start_src = None, "not available"
            elif live[0]["date"] == window_start:      # already a customer when the export begins: only a lower bound
                start, start_src = parse_date(live[0]["date"]), "minimum: on or before the first telemetry snapshot; the true start may be much earlier"
            else:
                start, start_src = parse_date(live[0]["date"]), "estimated: first telemetry snapshot; the true start may be up to one snapshot interval earlier"
        renewal, renewal_src = parse_date(a.get("renewal_date")), "export"
        if not renewal and g and parse_date(g.get("next_renewal")): renewal, renewal_src = parse_date(g["next_renewal"]), "derived: Gainsight"
        rec = {
            "account_id": aid, "name": a.get("name"), **({"also_named": also_named[aid]} if aid in also_named else {}),
            "segment": segs[aid][0] if aid in segs else a.get("segment") or ("white_glove" if aid in top_n or no_rank else "scale"),
            "segment_source": segs[aid][1] if aid in segs else "export" if a.get("segment") else
                (f"assumed: segment not assessed ({arr_why}); white glove, the safe default, until you name your white-glove accounts" if no_rank else
                 f"your rule: top {cfg['segment'].get('white_glove_top_n_by_arr_when_unknown')} by ARR" if rule == "top_n" else "assumed: ARR rank"),
            "industry": a.get("industry") or None, "country": a.get("country") or None, "website": a.get("website") or None,
            "employees": num(a.get("employees")), "ae_owner": (a.get("ae_owner") or None) if not same_person(a.get("ae_owner"), csm_name) else None,
            "arr": {"amount": num(a.get("arr")), "currency": a.get("currency") or hdr_ccy or cell_ccy(a.get("arr")) or None,
                    **({"currency_source": f"the column header {arr_col!r}"} if not a.get("currency") and hdr_ccy else
                       {"currency_source": f"the value itself ({str(a.get('arr')).strip()!r})"} if not a.get("currency") and cell_ccy(a.get("arr")) else {})},
            "contract_start": start.isoformat() if start else None, "contract_start_source": start_src,
            "renewal": {"date": renewal.isoformat() if renewal else None, "source": renewal_src if renewal else "not available",
                        **({"unreadable": a["_bad_renewal_date"]} if a.get("_bad_renewal_date") and not renewal else {}),
                        "term_months": num(a.get("term_months")), "auto_renew": a.get("auto_renew") or None,
                        "contract_year": num(a.get("contract_year"))},
            "channel_model": channel_of(a, g), "partner_name": a.get("partner_name") or (g or {}).get("partner") or None,
            "competitors_present": [c.strip() for c in a.get("competitors", "").split(";") if c.strip()] if "competitors" in a else None,
            "products_owned": products,
            "contacts": [{**{k: c.get(k) or None for k in ("first_name", "last_name", "email", "title", "role", "status", "last_activity")},
                         **({"language": c["language"]} if c.get("language") else {}),
                         **({"email_bounced": bounce(c.get("email_bounced"))[0], "email_bounced_date": bounce(c.get("email_bounced"))[1]} if "email_bounced" in c else {})}
                        for c in contacts.get(aid, [])],
            "opportunities": None if opps is None else [{**strip(o, "opportunity"), **({"description": clean_text(o["description"])} if o.get("description") else {})} for o in opps_by.get(aid, [])],
            "gainsight": None if g is None else {k: v or None for k, v in g.items() if k not in ("account_id",) and not k.startswith("ai_")},
            "open_ctas": None if ctas is None else [strip(c, "gs_cta") for c in ctas_by.get(aid, []) if c.get("status", "").lower() != "closed"],
            "timeline": None if tl is None else [strip(t, "gs_timeline") for t in sorted(tl_by.get(aid, []), key=lambda t: t.get("date", ""), reverse=True)[:10]],
            "success_plan": None if plans is None else plans_by.get(aid, []),
            "telemetry": None if tel is None else {"history": history, **({"active_basis": "licensed"} if active_of_licensed else {}),
                                                    **({"date_source": der["telemetry.snapshot_date"]} if tel_assumed_date else {})},
            "features": None if feats is None else [{"product": f.get("product"), "feature": f["feature"], "in_use": f.get("in_use", "").lower() == "true",
                                                      "events_30d": num(f.get("events_30d"))} for f in feats_by.get(aid, [])],
            "tickets": None if cases is None else [{"id": c.get("id") or None, "created": c.get("created"), "closed": c.get("closed") or None, "priority": c.get("priority") or None,
                        "status": c.get("status") or None, "subject": c.get("subject") or None, "product": c.get("product") or None,
                        "contact_email": c.get("contact_email") or None, "has_description": bool(c.get("description"))} for c in cases_by.get(aid, [])],
            **({"tickets_open_state": "not available: the ticket export has no status or closed column"} if cases is not None and not ticket_state_known else {}),
            "calls": None if calls is None else [{"call_id": c["call_id"], "date": c["date"], "transcript": f"{prof['inbox']}/{c.get('path') or 'transcripts/' + c['call_id'] + '.txt'}"} for c in calls_by.get(aid, [])],
            "brief": f"{prof['inbox']}/brief/week.json" if (inbox / "brief/week.json").is_file() else None,
            "web_profile": f"{prof['inbox']}/web/{aid}.md" if (inbox / "web" / f"{aid}.md").is_file() else None,
            "csm_notes": " | ".join(dict.fromkeys([t["notes"] for t in sorted(tl_by.get(aid, []), key=lambda t: t.get("date", ""), reverse=True)
                                              if (t.get("type") or "").strip().lower() == "csm note" and t.get("notes")] + ([clean_text(a["notes"])] if (a.get("notes") or "").strip() and not notes_is_crm else []))),
            "freshness": freshness,
        }
        # a deal's free text: its own record id and its own date (the last activity on the deal), never the close date, which is a plan for the future
        crm = [{"source": "opportunity", "record_id": o.get("id") or f"{aid}-deal-{n + 1}", "date": note_date(o.get("last_activity"), now), "text": clean_text(o["description"])}
               for n, o in enumerate(opps_by.get(aid, [])) if (o.get("description") or "").strip()]
        if notes_is_crm and (a.get("notes") or "").strip():      # a CRM account 'Description': written by a colleague (often the AE), undated: never the CSM's note
            crm.append({"source": "account-description", "record_id": aid, "date": None, "text": clean_text(a["notes"])})
        p_seg = prev_seg.get(aid)
        move = {"from": "white_glove", "to": "scale", "because": rec["segment_source"]}
        if (aid in guess_scale or (p_seg and p_seg[0] == "white_glove")) and rec["segment"] == "scale" and aid in confirmed_moves and _ad.same_move(confirmed_moves[aid], move):
            applied.append(aid); rec["segment_source"] += "; the move from white glove was confirmed by you"
        elif (aid in guess_scale or (p_seg and p_seg[0] == "white_glove")) and rec["segment"] == "scale":
            rec["segment_pending"] = {"from": "white_glove", "to": "scale", "because": rec["segment_source"], "confirm": f"python3 scripts/accept_data.py move {aid}"}
            rec["segment"], rec["segment_source"] = "white_glove", (f"held: was white glove; the data now says scale ({rec['segment_source']})" if p_seg and p_seg[0] == "white_glove"
                                                                    else f"held: {rec['segment_source']}, a guess never opens sending") + ". Kept white glove until you confirm the move"
            held.append(rec)
        if a.get("_extra"): rec["extra"] = a["_extra"]      # columns no rule reads: context only
        if crm: rec["crm_notes"] = crm      # free text on the deals: for the keyword scan (only when the export has it, so other records are unchanged)
        for k in ("licensed", "usage_commit"):
            if num(a.get(k)) is not None: rec.setdefault("on_record", {})[k] = num(a.get(k))      # counts held on the account record (derived when telemetry lacks them)
        if invoices is not None:      # only when the finance export is there: a record without it is what it was before (null would read as "none owed")
            rec["invoices"] = [{"invoice_id": i.get("invoice_id") or None, "due_date": i.get("due_date") or None, "paid_date": i.get("paid_date") or None,
                                "amount": num(i.get("amount")), "status": i.get("status") or None} for i in invoices_by.get(aid, [])]
        if use_store and rec["telemetry"] is not None:
            pts = history_store.telemetry_history(aid)
            rec["telemetry"] = {"history": [{k: p.get(k) for k in ("date", "licensed", "activated", "active_30d", "origin") + tuple(f for f in TEL_EXTRA if f in p)} for p in pts]}
            rec["history"] = {"store": "on", "telemetry_points": len(pts), "first": pts[0]["date"] if pts else None, "last": pts[-1]["date"] if pts else None}
        if rec["segment"] not in ("white_glove", "scale"):      # E2E W-11: an export value such as "mid_market" is neither: say so, and use the safe default (white glove: nothing is sent)
            bad_seg.setdefault(str(rec["segment"]), []).append(rec.get("name") or aid)
            rec["segment_source"] = f"assumed: the export's segment {rec['segment']!r} is not white_glove or scale; treated as white glove (the safe default: reviewed every run, nothing sent) until you set a segment rule"
            rec["segment"] = "white_glove"
        if final_out == ROOT / "data/accounts": csm_notes_store.merge_into(rec, aid)      # what the CSM logged (/log, contact add, handover): data/notes/<id>.jsonl, source "CSM, <date>", never measured data
        (out / f"{aid}.json").write_text(json.dumps(rec, indent=1) + "\n", encoding="utf-8"); n += 1
        if final_out == ROOT / "data/accounts":      # CSM notes, CRM notes and the saved web profile are scanned here too, not only transcripts and tickets (scripts/injection.py)
            import injection
            inj_rows += injection.scan_account(rec)
    _swap_in(out, final_out); out = final_out

    for v, names in bad_seg.items():
        t = (f"segment {v!r} is not a segment the pack knows (white_glove or scale) on {count_noun(len(names), 'account')}: {', '.join(names[:5])}{' ...' if len(names) > 5 else ''}. "
             "They are treated as white glove (the safe default: reviewed every run, nothing sent). To map your own values, answer the set-up segment question with a column rule "
             "(white-glove values listed; any other value is scale)")
        print(t); checks.append({"kind": "segment_unknown", "text": t, "fix_in": "set-up"})
    (ROOT / "state").mkdir(exist_ok=True)
    if out == ROOT / "data/accounts":
        import injection
        injection.save_ingest_scan(inj_rows)      # state/injections/ingest.json: replaced at every ingest; /today and the board list it
        if inj_rows: print(f"possible injected instructions in notes or saved web profiles: {count_noun(len(inj_rows), 'line')} on {count_noun(len({r['account_id'] for r in inj_rows}), 'account')}; not followed, listed on /today ({injection.DETECTION_NOTE})")
        import accept_data
        accept_data.write_pack(prof)      # the mapping pack (state/mapping/pack.json) holds the short examples; the capabilities file never does. `accept_data.py status` says what waits
        for it in ((prof.get("flex") or {}).get("pack") or []) + ((prof.get("flex") or {}).get("matches") or []): it.pop("samples", None)
        (ROOT / "state/capabilities.json").write_text(json.dumps(prof, indent=1) + "\n", encoding="utf-8")
        (ROOT / "state/capabilities.md").write_text(profile_data.to_markdown(prof, checks), encoding="utf-8")
        (ROOT / "state/data_checks.json").write_text(json.dumps({"date": now.isoformat(), "checks": checks}, indent=1) + "\n", encoding="utf-8")
    if applied and out == ROOT / "data/accounts": _ad.mark_applied(applied, now.isoformat())
    for r in held:
        t = f"segment move held: {r['name']} would move to scale ({r['segment_pending']['because']}). It stays white glove (nothing is sent) until you confirm: {r['segment_pending']['confirm']}"
        print(t); checks.append({"kind": "segment_move_held", "text": t, "fix_in": "confirm"})
    if out == ROOT / "data/accounts":
        (ROOT / "state/data_checks.json").write_text(json.dumps({"date": now.isoformat(), "checks": checks}, indent=1) + "\n", encoding="utf-8")
        um = ROOT / "state/ingest_unmatched.json"      # rows that joined no account, tickets first with their priority: read by /today
        if UNMATCHED:
            tk = [{"account_value": t.get("account_id"), "id": t.get("id") or None, "priority": t.get("priority") or None, "status": t.get("status") or None,
                   "created": t.get("created") or None, "subject": (t.get("subject") or "")[:120] or None} for t in UNMATCHED.get("case", [])]
            um.write_text(json.dumps({"date": now.isoformat(), "tickets": tk, "other": {s_: sorted({str(r.get("account_id")) for r in v})[:50] for s_, v in UNMATCHED.items() if s_ != "case"}}, indent=1) + "\n", encoding="utf-8")
            if tk: print(f"{count_noun(len(tk), 'ticket')} match no account (priorities: {', '.join(sorted({str(t['priority'] or 'none') for t in tk}))}): listed in state/ingest_unmatched.json")
        elif um.is_file(): um.unlink()
    print(f"ingested {n} accounts from {prof['inbox']} -> {out}; use cases {prof['summary']}")
    return prof

def _record_status():
    """state/run_status/ingest.json (WI-03): "running" first, then the exit code, the account count and the sources read, or the STOP message."""
    import run_status
    main_run = "--out" not in sys.argv or (ROOT / sys.argv[sys.argv.index("--out") + 1]).resolve() == (ROOT / "data/accounts").resolve()
    if not main_run: return main()
    run_status.write("ingest", status="running", exit_code=None)
    try: prof = main()
    except SystemExit as e:
        if e.code not in (0, None): run_status.write("ingest", status="failed", exit_code=1 if not isinstance(e.code, int) else e.code, message=str(e.code)[:600])
        raise
    except BaseException as e:
        run_status.write("ingest", status="failed", exit_code=1, message=f"{type(e).__name__}: {e}"[:600]); raise
    run_status.write("ingest", status="finished", exit_code=0, accounts=len(list((ROOT / "data/accounts").glob("*.json"))),
                     sources=sorted(_present(prof)), inbox=(prof or {}).get("inbox"))
    return prof

if __name__ == "__main__":
    __import__("common").stop_if_killed()      # the shared kill-switch check (WI-15)
    _record_status()
