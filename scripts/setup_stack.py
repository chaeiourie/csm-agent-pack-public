#!/usr/bin/env python3
"""Point this at a folder of exports from ANY tools and it works out a stack file for you.

Usage: python3 scripts/setup_stack.py <inbox_dir> --name <stack-name> [--accept-guesses] [--force]

You do not need to rename files or columns, and your tools do not need to be ones this project has seen.
For every CSV (and every JSON or JSON-lines list of records, wide per-feature or per-add-on columns and a folder of notes with no index,
which scripts/profile_data.py turns into CSV files under <inbox>/_derived/ on every run; your own files are never changed):
  1. it reads the column headers and a sample of the values;
  2. it decides which source the file is (accounts, contacts, tickets, deals, usage ...) from the headers
     it recognises, using every column name known to the data contract and to every existing stack file;
  3. it finds the company-id column in each file by its VALUES (they match the account list's ids), so a
     column called anything at all is still joined correctly;
  4. columns it is not sure about are listed as guesses, never used silently: confirm them by moving them
     into "aliases" in the stack file, or rerun with --accept-guesses once you have read the list;
  5. it proposes how your priority and status values map to P1 and Open/Closed: not used until you confirm them (--confirm-values,
     or --accept-guesses for every guess); until then priority and status are not assessed.
It writes config/stacks/<name>.json and a one-line _stack file in the inbox, then prints what the agents
can and cannot assess with your data. Nothing leaves the machine. Rerun after every change.
"""
import csv, json, os, re, sys
from pathlib import Path
from common import ROOT, flag, parse_date, contract as _contract, use_setup_preview, read_csv, company as _company, record_exports_folder, plain_name
from common import plural as count_noun
READ_NOTES = {}      # plain lines from the CSV reader (a semicolon file, a cp1252 file), printed once
import profile_data

norm = profile_data.norm
WEIGHT = {"required": 3, "core": 2, "useful": 1, "write_target": 0}
PAIR = {"gs_company": "account", "telemetry": "account"}      # a CS-platform source, or one row of usage counts per account (a wide "customer 360"), may live in the account file
PAIR_ALSO = {"telemetry": ("gs_company",)}      # usage counts on the CS platform's company file ("Licensed <units>", "<Live> <units>", "Active <units> 30d")
DERIVED_SOURCE = {"__subscriptions.csv": "subscription", "__features.csv": "feature", "__notes_index.csv": "call"}      # files this pack builds: their source is known
OWNER = re.compile(r"^(owner|owner ?name|company owner|account owner|account owner name|record owner|owner\.name|hubspot owner|contact owner)$", re.I)      # whose? the AE or the CSM: ask
ID_FIELDS = {"account": "id", "gs_company": "account_id", "contact": "account_id", "subscription": "account_id", "opportunity": "account_id", "telemetry": "account_id",
             "feature": "account_id", "case": "account_id", "call": "account_id", "gs_cta": "company_gsid", "gs_timeline": "company_gsid", "gs_plan": "company_gsid"}
# Words tools commonly use for a field. A match here is only ever a guess, shown to a person before it is used.
SYN = {"id": ["ref", "number", "key", "code", "no"], "account_id": ["org", "organization", "organisation", "customer", "company", "client", "account"], "name": ["customername", "companyname", "accountname", "clientname"],
       "company_gsid": ["org", "organization", "customer", "company", "client", "account"],
       "subject": ["summary", "title", "topic", "headline"], "created": ["opened", "createdat", "submitted", "opendate", "raised"], "closed": ["resolved", "resolvedon", "solved", "closedat", "completed"],
       "priority": ["urgency", "severity", "importance"], "status": ["state"], "description": ["details", "body", "text", "message"], "title": ["position", "jobtitle", "role"],
       "type": ["kind", "category"], "stage": ["phase", "step"], "licensed": ["seats", "seatsbought", "licenses", "licences", "purchased"], "activated": ["seatsactivated", "activated", "deployed"],
       "active_30d": ["active", "activedevices", "mau"], "snapshot_date": ["weekending", "asof", "date", "week", "period"], "renewal_date": ["renewal", "renews", "enddate"],
       "contract_start": ["start", "startdate", "since"], "arr": ["mrr", "acv", "revenue"], "segment": ["tier", "band"], "health_score": ["health"], "product": ["item", "sku", "plan"],
       "quantity": ["qty", "units", "count"], "amount": ["value"], "close_date": ["closes", "expected"], "email": ["mail"], "date": ["when", "on"], "notes": ["note", "comment", "body", "description", "remarks"],
       "usage_volume": ["calls", "requests", "events", "volume", "usage", "transactions", "consumption"], "usage_commit": ["commit", "committed", "allowance", "allowed", "quota", "entitlement", "included", "limit", "cap"],
       "entity_id": ["workspace", "project", "site", "instance", "tenant"]}
NUMERIC = {"quantity", "licensed", "activated", "active_30d", "arr", "amount", "usage_volume", "usage_commit", "employees", "health_score", "nps", "events_30d", "term_months",
           "active_7d", "current_version_pct", "admin_changes_30d", "adoption_score", "engagement_score", "support_score", "sentiment_score"}

def plausible(f, vals):
    """A guess is shown only when the column's values could be that field: numbers for a count or amount, dates for a date."""
    vals = [v.strip() for v in vals if (v or "").strip()][:200]
    if not vals: return True
    if f in NUMERIC: return sum(1 for v in vals if re.fullmatch(r"-?[\d,]+(\.\d+)?%?", v.replace("$", "").replace("€", "").replace("£", ""))) >= 0.8 * len(vals)
    if profile_data.is_date_field(f): return sum(1 for v in vals if parse_date(v)) >= 0.8 * len(vals)
    return True

def _plain(x): return plain_name(x)

def soft(s, f, header, names):
    n = norm(header)
    return any(len(a) >= 4 and len(n) >= 4 and (a in n or n in a) for a in names[s][f]) or any(n == w or (len(w) >= 4 and w in n) for w in SYN.get(f, []))

P1 = re.compile(r"^(p1|sev ?-?1|urgent|critical|highest|blocker|emergency)$", re.I); CLOSED = re.compile(r"^(closed|solved|resolved|done|complete|completed)$", re.I)

def to_csv(inbox):
    """Kept for older callers: the derived files are now built by profile_data.prepare under <inbox>/_derived/. Returns their notes."""
    return profile_data.prepare(inbox)

def known_names(contract):
    """Every column name anyone has used for each field: the contract's aliases plus every stack file's."""
    names = {s: {f: {norm(f)} | {norm(a) for a in v["aliases"]} for f, v in spec["fields"].items()} for s, spec in contract["sources"].items()}
    for f in sorted((ROOT / "config/stacks").glob("*.json")):
        if f.name.startswith("_"): continue
        for s, over in json.loads(f.read_text(encoding="utf-8")).get("sources", {}).items():
            for field, al in over.get("aliases", {}).items():
                if s in names and field in names[s]: names[s][field] |= {norm(a) for a in al}
    return names

def read(p):
    """Through the one CSV reader (common.read_csv): a byte-order mark, semicolon or tab delimiters and CRLF line ends are read as the
    ingest reads them, so the first connect step never sees a different file from the rest. Headers are stripped of stray spaces."""
    heads, rows, notes = read_csv(p)
    for n in notes: READ_NOTES.setdefault(n, None)
    return heads, rows

def detect(inbox, contract):
    names = known_names(contract); files = {}
    for p in sorted(inbox.rglob("*.csv")):
        heads, rows = read(p)
        if heads: files[str(p.relative_to(inbox))] = (heads, rows)
    def score(s, heads):
        spec = contract["sources"][s]["fields"]; got, total = {}, 0
        for f, v in spec.items():
            h = next((h for h in heads if norm(h) in names[s][f]), None) or next((h for h in heads if norm(profile_data.bare(h)) in names[s][f]), None)      # 'ARR (converted)' is ARR
            if h: got[f] = h; total += WEIGHT[v["need"]]
            elif any(soft(s, f, x, names) for x in heads): total += WEIGHT[v["need"]] * 0.5      # a likely match helps recognise the file; it is still only a guess
        best = sum(WEIGHT[v["need"]] for v in spec.values() if v["need"] != "write_target")
        idf = ID_FIELDS.get(s) if s != "account" else ("id" if "name" in got else None)      # a customer list with names and no id: the id is made from the name
        if s != "account" and idf and idf not in got and any(norm(h) in names["account"]["name"] for h in heads):
            total += WEIGHT["required"]      # the account NAME stands in for the id column: joined on the name later
        undated_ok = s == "telemetry" and bool(set(got) & {"usage_volume", "activated", "licensed", "active_30d"})      # one undated snapshot of usage counts
        lacking = [f for f, v in spec.items() if v["need"] == "required" and f != idf and f not in got and not any(soft(s, f, x, names) for x in heads)
                   and not (undated_ok and f == "snapshot_date")]
        return got, (total / best if best else 0) * (0.5 if lacking else 1)      # a file with no column at all for a required field is a weak match
    def acct_score(f, h, rows):
        g, v = score("account", h)
        if "id" not in g and "name" in g and rows and len({(r.get(g["name"]) or "").strip().lower() for r in rows}) < len(rows): v *= 0.5      # names repeat: a usage or ticket file, not the list
        return v
    table = {s: sorted((((acct_score(f, h, r) if s == "account" else score(s, h)[1]), f) for f, (h, r) in files.items() if not (s != DERIVED_SOURCE.get(_suffix(f), s))),
                       reverse=True) for s in contract["sources"] if not contract["sources"][s]["file"].endswith(("/", ".json"))}
    chosen = {}
    acct = table["account"][0][1] if table.get("account") and table["account"][0][0] > 0.15 else None
    if acct: chosen["account"] = acct
    taken = {acct: "account"} if acct else {}
    # each file's best fit: the source it matches the most headers of outright, ties broken by the score. A file is not taken by a
    # source it fits less well than another (a daily usage file has a date, so it also looks a little like a CS-platform timeline)
    fit = {}
    for s in table:
        if s == "account": continue
        for f, (h, _) in files.items():
            g, v = score(s, h); key = (len(g), round(v, 3))
            if f not in fit or key > fit[f][1]: fit[f] = (s, key)
    for f in files:      # a file this pack derived (products owned, feature rows, a notes index) is that source, whatever else it resembles
        s = DERIVED_SOURCE.get(_suffix(f))
        if s and s in table and s not in chosen: chosen[s] = f; taken[f] = s
    for s in sorted(table, key=lambda s: -(table[s][0][0] if table[s] else 0)):
        if s == "account" or not table[s] or s in chosen: continue
        # a source that may share the account file takes a file of its own first, when one qualifies
        for sc, f in sorted(table[s], key=lambda x: (PAIR.get(s) == "account" and x[1] == acct, -x[0])):
            paired = PAIR.get(s) == "account" and f == acct and len(set(score(s, files[f][0])[0]) - {ID_FIELDS.get(s), "gsid"}) >= 1      # a wide account file carrying this source's columns (an expiry date, a health score)
            if sc < 0.25 and not paired: continue
            counts = set(score(s, files[f][0])[0]) & {"activated", "active_30d", "usage_volume"}      # usage counts matched outright (the unit words)
            shares = bool(PAIR_ALSO.get(s)) and len(counts) >= 1 or s in PAIR_ALSO.get(taken.get(f), ())
            if f in taken and not (PAIR.get(s) == taken[f] or (taken[f] in PAIR_ALSO.get(s, ()) and counts) or s in PAIR_ALSO.get(taken[f], ())): continue
            if f != acct and f in fit and fit[f][0] != s and not shares and fit[f][1] > (len(score(s, files[f][0])[0]), round(sc, 3)): continue
            if s == "telemetry" and f == acct and not set(score(s, files[f][0])[0]) & {"activated", "active_30d", "usage_volume"}: continue      # a licensed count alone is the account's own field
            chosen[s] = f
            if f not in taken: taken[f] = s
            break
    if os.environ.get("CSM_STACK_DEBUG"):
        for s_ in table: print("DEBUG", s_, [(round(a, 2), b) for a, b in table[s_][:3]])
    return files, chosen, score

def _suffix(f):
    return next((k for k in DERIVED_SOURCE if f.startswith("_derived/") and f.endswith(k)), None)

CONVERSATIONS = re.compile(r"conversation|chat|messag|interaction|inbox", re.I)      # a file of conversations: tickets only if the CSM says so
TICKETS = re.compile(r"ticket|(^|[^a-z])case|incident|issue|helpdesk|help_desk|support", re.I)
ALT_KEY = re.compile(r"(^|[^a-z])(id|key|ref|code|uuid|guid)([^a-z]|$)|gsid|workspace|tenant|instance|project|site|org", re.I)      # a column that may be another key of the account
OTHER_DATE = re.compile(r"renew|expir|(?<!week)(?<!week )(?<!week_)(?<!period)(?<!period )(?<!period_)(?<!month)(?<!month )(?<!month_)(end|start)|close|due|created|signed|birth|since|until|term", re.I)      # a date column that already says what date it is (a week's or period's start or end is a reading date)

def guess_fields(s, heads, mapped, contract, names, rows=(), taken=(), skip=()):
    """Headers that look like a field of this source but were not recognised outright: for a person to confirm. A column whose values cannot be
    that field (text for a count, numbers for a date) is never offered, nor one another source on the same file already reads (a renewal date
    is not also a usage reading's date), nor a field the CSM's own answers decide (skip: the segment when they gave a rule)."""
    out = {}; free = [h for h in heads if h not in mapped.values() and h not in taken]
    for f, v in contract["sources"][s]["fields"].items():
        if f in mapped or v["need"] == "write_target" or f"{s}.{f}" in skip: continue
        for h in free:
            if f == "usage_volume" and profile_data.WIDE_EVENTS.match(h.strip()): continue      # a per-feature column: read as feature rows, not as the usage measure
            if f in ("snapshot_date", "date") and OTHER_DATE.search(h): continue      # 'Renewal Date' is the renewal, never when a reading was taken
            if h not in out and soft(s, f, h, names) and plausible(f, [r.get(h) or "" for r in rows]): out[h] = f; break
    return out

KEEP_TOP = ("shared_columns_ok", "confirmed", "rejected")

# The tools a CSM names in folder and file names (planhat/usage.csv, zendesk_tickets.csv): the name shown on pages and in the digest ("Planhat company record"
# instead of "your CS platform"). Only a name found in a path, or given with --tools, is used: no guess from column headers; unknown stays empty.
TOOLS = {"cs_platform": {"Planhat": "planhat", "Gainsight": "gainsight", "ChurnZero": "churnzero", "Totango": "totango", "Vitally": "vitally", "Catalyst": "catalyst",
                         "Custify": "custify", "Staircase": "staircase"},
         "crm": {"Salesforce": "salesforce", "HubSpot": "hubspot", "Pipedrive": "pipedrive", "Dynamics": "dynamics", "Zoho": "zoho", "Attio": "attio", "Close": "close"},
         "support": {"Zendesk": "zendesk", "Freshdesk": "freshdesk", "Intercom": "intercom", "Jira Service Management": "jira service management|jsm|jira",
                     "Help Scout": "help scout|helpscout", "Front": "front", "Kustomer": "kustomer"},
         "calls": {"Gong": "gong", "Chorus": "chorus", "Fireflies": "fireflies", "Avoma": "avoma", "Zoom": "zoom", "Otter": "otter", "Grain": "grain"}}
SOURCE_KIND = {"account": "crm", "gs_company": "cs_platform", "gs_cta": "cs_platform", "gs_timeline": "cs_platform", "gs_plan": "cs_platform", "contact": "crm", "opportunity": "crm",
               "subscription": "crm", "case": "support", "call": "calls"}
TOOL_KEYS = {"cs": "cs_platform", "csplatform": "cs_platform", "crm": "crm", "support": "support", "tickets": "support", "calls": "calls"}

def tool_in(text, kind):
    """The tool of this kind named in a path, or None."""
    t = " " + _plain(text) + " "
    for name, pats in TOOLS[kind].items():
        if any(re.search(rf"(?<![a-z0-9]){_plain(p)}(?![a-z0-9])", t) for p in pats.split("|")): return name

def detect_systems(chosen, name):
    """The stack's `systems`: the tool for each kind of record, from the path each source was read from and the stack's name. A CRM export that also
    holds the CS fields names its tool for both. A kind nothing names stays out (the pages then say 'your CS platform')."""
    sysd = {}
    for kind in TOOLS:
        hit = next((tool_in(f, kind) for s, f in chosen.items() if f and SOURCE_KIND.get(s) == kind and tool_in(f, kind)), None) or tool_in(name, kind)
        if hit: sysd[kind] = hit
    if "cs_platform" not in sysd and sysd.get("crm") and chosen.get("account") and tool_in(chosen["account"], "crm") == sysd["crm"]: sysd["cs_platform"] = sysd["crm"]
    return sysd

def tools_from_flag(text):
    """--tools "cs=Planhat,crm=HubSpot,support=Zendesk,calls=Gong": what the CSM said their tools are (theirs wins over a guess from the file names)."""
    out = {}
    for part in re.split(r"[,;]", text or ""):
        k, _, v = part.partition("=")
        k = TOOL_KEYS.get(re.sub(r"[ _-]", "", k.strip().lower()))
        if k and v.strip(): out[k] = v.strip()
    return out

def merge_previous(old, new, files):
    """--force rebuilds from the files, then keeps what was confirmed before: every alias whose column is still in that source's file, a source's
    whole entry when the CSM pointed it at a file that still exists, the value maps (theirs win), shared_columns_ok, write targets. Returns plain
    lines: what was kept, what changed, what was lost because its column or file is gone. A confirmation is never dropped silently."""
    out = []
    for s, o in (old.get("sources") or {}).items():
        n = new["sources"].get(s) or {}
        if o.get("absent"):
            if n.get("file"): out.append(f"new: {s} now read from {n['file']}")
            continue
        of = o.get("file")
        if of and of not in files:
            out.append(f"lost: {s} was read from {of}, which is no longer in the folder" + (f"; now {n['file']}" if n.get("file") else "")); continue
        if of and n.get("file") != of:
            new["sources"][s] = dict(o); out.append(f"kept: {s} stays on {of} as you set it" + (f" (the rebuild would have used {n['file']})" if n.get("file") else "")); continue
        heads = set(files[of][0]) if of in files else set()
        al = n.setdefault("aliases", {})
        for fld, hs in (o.get("aliases") or {}).items():
            keep = [h for h in hs if h in heads]
            gone = [h for h in hs if h not in heads]
            if gone: out.append(f"lost: {s}.{fld} was column {', '.join(repr(g) for g in gone)}, no longer in {of}")
            if not keep: continue
            if al.get(fld) and al[fld][0] != keep[0]: out.append(f"changed back: {s}.{fld} stays {keep[0]!r} as confirmed (the rebuild would have used {al[fld][0]!r})")
            elif not al.get(fld): out.append(f"kept: {s}.{fld} = {keep[0]!r} (confirmed before)")
            al[fld] = list(dict.fromkeys(keep + (al.get(fld) or [])))
            tc = (new.get("to_confirm") or {}).get(s) or {}
            for h in keep: tc.pop(h, None)
            if s in (new.get("to_confirm") or {}) and not tc: new["to_confirm"].pop(s)
        if o.get("system") and not str(o["system"]).startswith("your export"): n["system"] = o["system"]
        for k_, v_ in o.items():      # any other setting the CSM added to the source (a window, a timezone, a filter) survives the rebuild
            if k_ not in n and k_ not in ("file", "absent", "aliases", "system"): n[k_] = v_; out.append(f"kept: {s}.{k_} = {v_!r}")
    for k, m in (old.get("value_maps") or {}).items():
        if new["value_maps"].get(k) != m:
            out.append(f"kept: value map {k} as you confirmed it" + (f" (the rebuild proposed {new['value_maps'][k]})" if new["value_maps"].get(k) else ""))
        new["value_maps"][k] = {**new["value_maps"].get(k, {}), **m}
    for k in KEEP_TOP:
        if k in old and old[k] != new.get(k):
            if isinstance(old[k], dict) and isinstance(new.get(k), dict):
                new[k] = {s_: list(dict.fromkeys(list(old[k].get(s_) or []) + list(new[k].get(s_) or []))) for s_ in {**old[k], **new[k]}}
            else: new[k] = old[k] if not isinstance(old[k], list) else list(dict.fromkeys(old[k] + list(new.get(k) or [])))
            out.append(f"kept: {k}")
    for k in ("label", "company_key"):      # the CSM's own name for the stack and the company key they set
        if old.get(k) and old[k] != new.get(k): new[k] = old[k]; out.append(f"kept: {k} = {old[k]!r}")
    if old.get("connectors") and old["connectors"] != new.get("connectors"): new["connectors"] = old["connectors"]; out.append("kept: connectors")
    if any(v for v in (old.get("write_targets") or {}).values()): new["write_targets"] = old["write_targets"]; out.append("kept: write_targets")
    if old.get("systems"):
        kept = {**(new.get("systems") or {}), **{k: v for k, v in old["systems"].items() if v}}
        if kept != (new.get("systems") or {}): new["systems"] = kept; out.append("kept: your tools " + ", ".join(f"{k}={v}" for k, v in old["systems"].items() if v))
    return out or ["nothing you confirmed before needed keeping: the rebuild agrees with the earlier file"]

HINTS = [(re.compile(r"preview|snippet|excerpt|body|description|message|text|content|details", re.I),
          {"case": ("looks like the ticket text", "case.description"), "call": ("looks like what was said", "call.text"), None: ("looks like free text (notes)", "gs_timeline.notes")}),
         (re.compile(r"tag|label", re.I), {None: ("looks like tags: not read today (ticket categories come from the subject and text)", None)}),
         (re.compile(r"note|comment|remark", re.I), {None: ("looks like the CSM's notes", "account.notes")}),
         (re.compile(r"allow|quota|limit|commit|cap\b|entitle|included", re.I), {None: ("looks like an allowance or commit", "telemetry.usage_commit")}),
         (re.compile(r"priority|urgency|severity", re.I), {None: ("looks like a priority", "case.priority")}),
         (re.compile(r"status|state", re.I), {"case": ("looks like the ticket status (open or closed)", "case.status"), None: (None, None)})]

def likely_meaning(h, source):
    """A plain hint for a column nobody recognised: what it likely holds, and the field to confirm it as. None when there is no good guess."""
    for pat, by in HINTS:
        if pat.search(h):
            words, fld = by.get(source) or by.get(None) or (None, None)
            if not words: return None
            return f"{words}: confirm it as {fld}? (add it under \"aliases\" in the stack file)" if fld else words
    return None

ABBR = {"cert": "certificate", "certs": "certificates", "exp": "expiry", "expiration": "expiry", "expires": "expiry", "expiring": "expiry", "expire": "expiry",
        "dt": "date", "no": "number", "num": "number", "nbr": "number", "acct": "account", "acc": "account", "org": "organisation", "organization": "organisation",
        "mgr": "manager", "lic": "licence", "license": "licence", "licenses": "licences", "renew": "renewal", "qty": "quantity", "amt": "amount", "yr": "year"}

def _tokens(h):
    return [ABBR.get(t, t) for t in re.findall(r"[a-z0-9]+", str(h or "").lower())]

def nearest_header(want, headers, context=""):
    """The real header closest to a column name the CSM typed ('SSO cert expiry' -> 'SSO certificate expiry'): case, punctuation and common
    abbreviations set aside, every word of theirs found (as a word or its start) in the header and at most one word more, or more words when
    each extra word is in the context (the item's own name: 'Key expiry' for 'API signing key' -> 'API signing key expiry'); else a near
    spelling. None when nothing is close: then nothing is guessed."""
    import difflib
    w = _tokens(want); best = None; ctx = set(_tokens(context))
    if not w: return None
    same = lambda a, b: a == b or (len(a) >= 3 and b.startswith(a)) or (len(b) >= 3 and a.startswith(b))
    for h in headers:
        t = _tokens(h)
        hit = all(any(same(a, b) for b in t) for a in w)
        extra = [b for b in t if not any(same(a, b) for a in w)]
        score = 1.0 if hit and (len(t) <= len(w) + 1 or (ctx and all(b in ctx for b in extra))) else difflib.SequenceMatcher(None, " ".join(w), " ".join(t)).ratio()
        if score >= 0.85 and (best is None or score > best[0]): best = (score, h)
    return best[1] if best else None

def confirm_named_column(d, h):
    """The CSM confirmed that their typed column for an expiring item is the real header h: config (adoption.expiring_dependencies) and the stored
    set-up answer (state/setup/answers.json) now name h, the typed words kept as an alias, so no later run asks again or shows the old name."""
    typed = (d.get("column") or "").strip()
    try:
        cfg_p = ROOT / "config/company.json"; cfg = json.loads(cfg_p.read_text(encoding="utf-8"))
        for e in ((cfg.get("adoption") or {}).get("expiring_dependencies") or []):
            if e.get("field") == d["field"] and e.get("column") != h:
                e["column"] = h; e["aliases"] = list(dict.fromkeys([h] + [a for a in e.get("aliases") or [] if a] + ([typed] if typed else [])))
                cfg_p.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    except (OSError, ValueError): pass
    try:
        ans_p = ROOT / "state/setup/answers.json"; ans = json.loads(ans_p.read_text(encoding="utf-8"))
        items = ((ans.get("answers") or {}).get("expiring") or {}).get("value")
        hit = False
        for e in items if isinstance(items, list) else []:
            if isinstance(e, dict) and (e.get("name") or "").strip().lower() == (d.get("name") or "").strip().lower() and e.get("column") != h:
                e["column"] = h; e["column_typed"] = typed; hit = True
        if hit: ans_p.write_text(json.dumps(ans, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    except (OSError, ValueError): pass
    print(f"  confirmed: your column for {d.get('name')} is \"{h}\" (you typed \"{typed}\"); your set-up answer now says so")

def flag_priority(vals):
    """A two-value priority flag (Intercom's 'priority' / 'not_priority', 'true' / 'false', 'yes' / 'no'): the flagged value is P1, the other P3."""
    low = {v.strip().lower(): v for v in vals}
    for yes, no in (("priority", "not_priority"), ("priority", "not priority"), ("true", "false"), ("yes", "no"), ("1", "0"), ("prioritised", "not_prioritised")):
        if set(low) <= {yes, no} and yes in low: return {low[yes]: "P1", **({low[no]: "P3"} if no in low else {})}
    return {}

def _list_flag(f):
    v = flag(sys.argv, f)
    return [x.strip() for x in (v or "").split(",") if x.strip()]
ACCEPT, REJECT = [], []

def picked(lst, s, h, fld):
    """A guess named by --accept / --reject: its header ('Account Owner'), its field ('ae_owner') or source.field ('account.ae_owner'), case and punctuation ignored."""
    return any(norm(x) in (norm(h), norm(fld), norm(f"{s}.{fld}")) for x in lst)

def main():
    ACCEPT[:] = _list_flag("--accept"); REJECT[:] = _list_flag("--reject")
    skip_vals = {flag(sys.argv, k) for k in ("--accept", "--reject") if flag(sys.argv, k)}
    args = [a for a in sys.argv[1:] if not a.startswith("--") and a not in skip_vals]; name = flag(sys.argv, "--name")
    if not args or not name or args[0] == name: sys.exit("usage: setup_stack.py <inbox_dir> --name <stack-name> [--accept-guesses | --accept \"<header or field>,...\"] [--reject \"<header or field>,...\"] [--confirm-values] [--force] [--tickets-from <file>] [--tools \"cs=Planhat,crm=HubSpot\"]")
    inbox = (ROOT / args[0]).resolve() if not Path(args[0]).is_absolute() else Path(args[0])
    if not inbox.is_dir(): sys.exit(f"{inbox} is not a folder")
    note = use_setup_preview(inbox)      # stage d of set-up: the CSM's words, not the demo's
    if note: print(note)
    dest = ROOT / "config/stacks" / f"{name}.json"
    if dest.exists() and "--force" not in sys.argv: sys.exit(f"config/stacks/{name}.json exists. Use --force to rebuild it, or edit it by hand.")
    prev = json.loads(dest.read_text(encoding="utf-8")) if dest.exists() else None      # --force: rebuilt, then merged with what the CSM confirmed before
    contract = _contract(); names = known_names(contract)
    made = profile_data.prepare(inbox); files, chosen, score = detect(inbox, contract)
    if "account" not in chosen: sys.exit("STOP: no file looks like a list of customers (it needs an id and a name). Export your accounts or companies and run this again.")
    # conversations (a Planhat or Intercom-style export) read as a timeline only: offered as the ticket source when they carry a subject, a
    # priority or a status; used as tickets only once the CSM confirms (--tickets-from <file>, or --accept-guesses after reading the offer)
    ticket_offer = None
    if chosen.get("case") and CONVERSATIONS.search(chosen["case"]) and not TICKETS.search(chosen["case"] + " " + " ".join(files[chosen["case"]][0])):
        # recognised as tickets by its columns, but the file says it holds conversations (an Intercom or chat export): offered, not used
        ticket_offer = chosen.pop("case")
    elif "case" not in chosen:
        for f, (h, _r) in files.items():
            if f.startswith("_derived/") and not f.endswith(".csv") or f == chosen.get("account"): continue
            g, _ = score("case", h)
            if set(g) & {"subject", "priority", "status"} and any(norm(x) in ("date", "createdat", "created", "opened", "when") or parse_date((_r[0] if _r else {}).get(x) or "") for x in h):
                ticket_offer = f; break
    want = flag(sys.argv, "--tickets-from")
    if want and want not in files: sys.exit(f"--tickets-from {want}: no such file in the folder (files: {', '.join(sorted(files))})")
    if want or (ticket_offer and "--accept-guesses" in sys.argv): chosen["case"] = want or ticket_offer; ticket_confirmed = chosen["case"]
    else: ticket_confirmed = None
    heads, rows = files[chosen["account"]]; amap, _ = score("account", heads); acc_rows = rows
    if "id" not in amap:      # the id column, by its values: unique on every row, and the one the other files refer to most
        cand = [h for h in heads if rows and len({r[h] for r in rows}) == len(rows) and all(r[h] for r in rows)]
        def referred(h):
            vals = {r[h] for r in rows}
            return sum(1 for f2, (h2, r2) in files.items() if f2 != chosen["account"] and r2 and any(sum(1 for r in r2 if r[c] in vals) / len(r2) >= 0.9 for c in h2))
        cand.sort(key=lambda h: (-referred(h), heads.index(h)))
        if cand and referred(cand[0]) > 0: amap["id"] = cand[0]
    if "id" in amap and "name" in amap and amap["id"] == amap["name"]: amap.pop("id")      # the names themselves: the id is made from them (said below)
    ids = {r[amap["id"]] for r in rows} if "id" in amap else set()
    # other keys of the account file: a CS-platform id (Gainsight's GSID), a workspace, tenant or project id. A usage or ticket file keyed by one of
    # them joins through the account file (stack join_keys), never by guessing
    alt_keys = {h: {r[h].strip() for r in rows if (r.get(h) or "").strip()} for h in heads if h != amap.get("id") and h != amap.get("name") and rows
                and all((r.get(h) or "").strip() for r in rows) and len({r[h].strip() for r in rows}) == len(rows)
                and (ALT_KEY.search(h) or not all(re.fullmatch(r"[\d.,]+", r[h].strip()) for r in rows)) and not all(parse_date(r[h]) for r in rows)}
    join_keys = {}
    acct_names = {_plain(r.get(amap["name"])) for r in rows} - {""} if "name" in amap else set()
    joined_by_name, owner_guess = [], []
    stack = {"name": name, "label": f"your exports ({', '.join(sorted({f.split('/')[0] for f in files if '/' in f and not f.startswith('_derived')})) or 'one folder'}), read by the stack worked out from them", "company_key": "account_id",
             "sources": {}, "value_maps": {}, "to_confirm": {}, "write_targets": {"system": "", "timeline": "", "cta": "", "ai_fields": ""},
             "connectors": {"read": [], "write": [], "guard": "Tools not listed in config/permissions.json tool_map are blocked unless they match its read_allowlist (a read verb at the start of the last name segment, no write-like word anywhere)."}}
    report = []; used_by_file = {}
    seg_rule = ((_company() or {}).get("segment") or {}).get("rule")
    skip_guess = {"account.segment"} if seg_rule in ("top_n", "list", "arr_min") else set()      # the CSM gave a segment rule: no column is guessed as the segment
    for s in contract["sources"]:
        if contract["sources"][s]["file"].endswith(("/", ".json")): continue
        f = chosen.get(s)
        if not f: stack["sources"][s] = {"absent": True, "why": "no file in the folder looked like this source"}; report.append((s, None, {}, {}, [])); continue
        heads, rows = files[f]; mapped, _ = score(s, heads)
        if s == "case" and f == ticket_confirmed and "created" not in mapped:      # a conversation's date is when the ticket was opened
            dc = next((h for h in heads if norm(h) in ("date", "createdat", "when", "opened", "conversationdate")), None) or \
                 next((h for h in heads if rows and sum(1 for r in rows if parse_date(r.get(h) or "")) >= 0.8 * len(rows)), None)
            if dc: mapped["created"] = dc
        if s == "account" and "id" in amap: mapped["id"] = amap["id"]
        if s == "account" and "id" not in amap: mapped.pop("id", None)
        idf = ID_FIELDS.get(s)
        if s != "account" and idf and (ids or acct_names):      # the company-id column is whichever one holds the account list's ids
            best = max(heads, key=lambda h: sum(1 for r in rows if r[h] in ids), default=None) if ids else None
            if best and rows and sum(1 for r in rows if r[best] in ids) / len(rows) >= 0.9: mapped[idf] = best
            elif idf != "company_gsid" and (s not in PAIR or f != chosen.get("account")):
                via = max(((sum(1 for r in rows if (r.get(h) or "").strip() in vals) / len(rows), h, ak) for ak, vals in alt_keys.items() for h in heads), default=(0, None, None)) if rows else (0, None, None)
                if via[0] >= 0.9:
                    mapped[idf] = via[1]; join_keys[s] = {"column": via[1], "account_column": via[2]}
            if idf in mapped and s not in join_keys and acct_names and rows and not (best and sum(1 for r in rows if r[best] in ids) / len(rows) >= 0.9) \
                    and sum(1 for r in rows if _plain(r[mapped[idf]]) in acct_names) / len(rows) >= 0.9:
                joined_by_name.append((s, f, mapped[idf]))      # a column already named as the account column (an earlier stack) that holds names, not ids
            elif idf not in mapped and acct_names and rows:      # no id column, but one holds the account NAMES (a Jira "Organizations" column): join on the name
                byn = max(heads, key=lambda h: sum(1 for r in rows if _plain(r[h]) in acct_names), default=None)
                if byn and sum(1 for r in rows if _plain(r[byn]) in acct_names) / len(rows) >= 0.9:
                    mapped[idf] = byn; joined_by_name.append((s, f, byn))
            if s == "gs_company" and idf in mapped: mapped.setdefault("gsid", mapped[idf])
        if s == "account" and "ae_owner" in mapped and OWNER.match(mapped["ae_owner"].strip()):
            owner_col = mapped.pop("ae_owner")      # 'Owner' or 'Company owner' may be the CSM, not the account executive: never assumed
        else: owner_col = None
        guesses = guess_fields(s, heads, mapped, contract, names, rows, taken=used_by_file.get(f, set()), skip=skip_guess)
        if owner_col: guesses[owner_col] = "ae_owner"; owner_guess.append((f, owner_col))
        # one guess at a time: --accept "Account Owner,Last Activity" / --reject Type (a header, a field, or source.field); a rejected guess is never proposed again
        for h, fld in list(guesses.items()):
            if picked(REJECT, s, h, fld) or norm(h) in {norm(x) for x in ((prev or {}).get("rejected") or {}).get(s, [])}:
                guesses.pop(h)
                if picked(REJECT, s, h, fld): stack.setdefault("rejected", {}).setdefault(s, []).append(h)
            elif picked(ACCEPT, s, h, fld): mapped[fld] = h; guesses.pop(h)
        if "--accept-guesses" in sys.argv: mapped.update({fld: h for h, fld in guesses.items()}); guesses = {}
        missing = [fld for fld, v in contract["sources"][s]["fields"].items() if v["need"] == "required" and fld not in mapped]
        used_by_file.setdefault(f, set()).update(h for fld, h in mapped.items() if fld not in (ID_FIELDS.get(s), "gsid", "name"))
        stack["sources"][s] = {"file": f, "system": f"your export {f}", "aliases": {fld: [h] for fld, h in mapped.items()}}      # evidence names the file it came from
        if guesses: stack["to_confirm"][s] = {h: fld for h, fld in guesses.items()}
        report.append((s, f, mapped, guesses, missing))
        if s == "case":
            for fld, pat, yes, other in (("priority", P1, "P1", None), ("status", CLOSED, "Closed", "Open")):
                if fld in mapped:
                    vals = sorted({r[mapped[fld]] for r in rows if r[mapped[fld]]})
                    m = {v: (yes if pat.match(v.strip()) else other) for v in vals}; m = {k: v for k, v in m.items() if v and k != v}
                    if fld == "priority" and not m: m = flag_priority(vals)
                    if m: stack["value_maps"][f"case.{fld}"] = m      # moved to value_maps_to_confirm below unless the CSM confirmed it
    # a proposed value map ('urgent' -> P1, 'solved' -> Closed) is a guess like a column: not used until the CSM confirms it (--accept-guesses, or
    # moving it under value_maps); until then the field is not assessed. One confirmed before (kept by --force) stays confirmed.
    if "--accept-guesses" not in sys.argv and "--confirm-values" not in sys.argv:
        stack["value_maps_to_confirm"] = stack.pop("value_maps"); stack["value_maps"] = {}
        for k in list(stack["value_maps_to_confirm"]):
            if k in ((prev or {}).get("value_maps") or {}): stack["value_maps"][k] = stack["value_maps_to_confirm"].pop(k)
    # a column the CSM named at set-up (an expiring item's column) that no export has under that exact name: the nearest real header, shown for
    # confirmation (a guess until confirmed); none close: said, so the item is never left silently not assessed
    named_cols = []
    from common import expiring_deps
    all_heads = [(f, h) for f, (hs, _) in files.items() for h in hs]
    for d in expiring_deps():
        col = (d.get("column") or "").strip()
        if not col or any(norm(h) in {norm(col)} | {norm(a) for a in d.get("aliases") or []} for _, h in all_heads): continue
        gs = stack["sources"].get("gs_company") or {}
        by_item = ((gs.get("aliases") or {}).get(d["field"]) or [None])[0]      # a header the stack matched by the item's own name ('API signing key expiry')
        pref = [x for x in all_heads if x[0] in (gs.get("file"), chosen.get("account"))] or all_heads
        h = by_item or nearest_header(col, [x[1] for x in pref], d.get("name", "")) or nearest_header(col, [x[1] for x in all_heads], d.get("name", ""))
        f = (gs.get("file") if by_item else next((x[0] for x in pref + all_heads if x[1] == h), None)) if h else None
        if h and (gs.get("file") == f or (gs.get("absent") and f == chosen.get("account") and "id" in amap)):
            if gs.get("absent"):
                stack["sources"]["gs_company"] = gs = {"file": f, "system": f"your export {f}", "aliases": {"account_id": [amap["id"]], "gsid": [amap["id"]]}}
            if "--accept-guesses" in sys.argv:
                gs.setdefault("aliases", {})[d["field"]] = [h]; confirm_named_column(d, h)      # the stored answer follows the confirmed column
            else:
                # the CSM named another column: the nearest real one is a guess, offered and not used until confirmed (even one that carries the item's name)
                (gs.get("aliases") or {}).pop(d["field"], None); stack["to_confirm"].setdefault("gs_company", {})[h] = d["field"]
        named_cols.append((d, col, h, f))
    sysd = detect_systems(chosen, name)
    if sysd: stack["systems"] = sysd
    merged = merge_previous(prev, stack, files) if prev else []
    said = tools_from_flag(flag(sys.argv, "--tools"))      # the CSM's own words about their tools win
    if said: stack["systems"] = {**(stack.get("systems") or {}), **said}
    for s, f, mapped, guesses, missing in report:      # what is printed below follows the merged stack
        if f and s in stack["sources"] and not stack["sources"][s].get("absent"):
            mapped.clear(); mapped.update({fld: al[0] for fld, al in stack["sources"][s].get("aliases", {}).items() if al})
            for h in list(guesses):
                if h not in (stack.get("to_confirm") or {}).get(s, {}): guesses.pop(h)
    if not stack["to_confirm"]: stack.pop("to_confirm")
    if not stack.get("value_maps_to_confirm"): stack.pop("value_maps_to_confirm", None)
    if join_keys: stack["join_keys"] = {s: v["account_column"] for s, v in join_keys.items()}
    if joined_by_name: stack["joined_by_name"] = {s: col for s, _, col in joined_by_name}
    if ticket_offer and not ticket_confirmed: stack["offers"] = {"case": {"file": ticket_offer, "why": "conversations with a subject, priority or status: tickets if the CSM confirms"}}
    # what this script worked out, so selfcheck can tell a mapping edited by hand afterwards from one found in the files
    stack["built"] = {s_: {fld: al[0] for fld, al in v.get("aliases", {}).items() if al} for s_, v in stack["sources"].items() if v.get("file")}
    dest.write_text(json.dumps(stack, indent=1) + "\n", encoding="utf-8"); (inbox / "_stack").write_text(name + "\n", encoding="utf-8")
    prof = profile_data.profile(inbox, name)
    print(f"Stack file written: config/stacks/{name}.json   (inbox marked with _stack = {name})")
    if prev:
        print("Rebuilt and merged with the earlier stack file: every mapping you confirmed is kept unless its column is gone from the export.")
        for l in merged: print(f"  {l}")
    rec = record_exports_folder(inbox, name)
    if rec: print(rec)
    if stack.get("systems"): print("Your tools, as pages and the digest will name them: " + ", ".join(f"{k.replace('_', ' ')} = {v}" for k, v in stack["systems"].items())
                                   + ("" if len(stack["systems"]) == len(TOOLS) else "; a tool not named stays 'your CS platform' / 'your CRM' ... (say it with --tools \"cs=<name>,crm=<name>,support=<name>,calls=<name>\")"))
    else: print("Your tools are not named by the files: pages say 'your CS platform', 'your CRM'. To name them: --tools \"cs=<name>,crm=<name>,support=<name>,calls=<name>\"")
    for n in made: print(f"Built from your files: {n}")
    for n in READ_NOTES: print(f"  read: {n}")
    if "id" not in amap and "name" in amap:
        ex = next((r[amap["name"]] for r in acc_rows if (r.get(amap["name"]) or "").strip()), "")
        print(f"  no id column in {chosen['account']}: each account's id is made from its name (for example {ex!r} -> {profile_data.name_id(ex)!r}); "
              "renaming an account in the export makes it a new account")
    unjoined = {s_ for s_, j in (prof.get("joins") or {}).items() if not j["matched"]}      # the one join (profile_data.account_keys): what ingest will read
    for s_ in sorted(unjoined): print(f"  NOT JOINED: {prof['joins'][s_]['plain']}")
    for s, v in join_keys.items():
        if s in unjoined: continue
        print(f"  joined through the account file: {chosen[s]} column \"{v['column']}\" holds the values of column \"{v['account_column']}\" in {chosen['account']} "
              f"(not the account id): each row joins the account with that value")
    for s, f, col in [x for x in joined_by_name if x[0] not in unjoined]: print(f"  joined on the account NAME: {f} column \"{col}\" holds account names, not ids (matched ignoring case and punctuation)")
    for f, col in [x for x in owner_guess if x[1] in ((stack.get("to_confirm") or {}).get("account") or {})]: print(f"  to confirm: column \"{col}\" in {f} names an owner. Is that your account executive (AE)? If yes, confirm it as account.ae_owner; if it is you, leave it out")
    if ticket_confirmed: print(f"  tickets: {ticket_confirmed} is read as your ticket source as well (you confirmed it)")
    elif ticket_offer:
        print(f"  to confirm: {ticket_offer} has a subject, priority or status column, like support tickets. If those conversations are your tickets, "
              f"rerun with  --force --tickets-from {ticket_offer}  so the ticket checks (support load, repeated how-to questions, add-on interest) can run")
    for d, col, h, f in named_cols:
        if not h: print(f"  to confirm: you named the column \"{col}\" for {d['name']}, and no export has a column like it. {d['name']} is not assessed until you name the real column (/setup reopen, or add it under gs_company \"aliases\" as {d['field']})")
        elif d["field"] in ((stack["sources"].get("gs_company") or {}).get("aliases") or {}): print(f"  your column \"{col}\" for {d['name']} is \"{h}\" in {f} (you accepted it)")
        else: print(f"  to confirm: you named the column \"{col}\" for {d['name']}; the nearest real column is \"{h}\" in {f}. If that is it, rerun with --force --accept-guesses (not used until then)")
    acc_al = (stack["sources"].get("account") or {}).get("aliases") or {}
    if seg_rule in ("top_n", None) and "arr" not in acc_al and not acc_al.get("segment"):
        nums = [h for h in files[chosen["account"]][0] if h not in {v[0] for v in acc_al.values() if v} and plausible("arr", [r.get(h) or "" for r in acc_rows])]
        print(f"  to confirm: your white-glove rule is the top {((_company() or {}).get('segment') or {}).get('white_glove_top_n_by_arr_when_unknown', 'N')} by revenue, and no revenue column "
              f"was recognised in {chosen['account']}" + (f" (number columns: {', '.join(nums[:6])})" if nums else "") + ". Which column holds revenue? Until you say, every account is "
              "treated as white glove (the safe default). Add it under account \"aliases\" as arr, or answer the set-up segment question with a list or a column")
    print("\nWhat each file was recognised as:")
    for s, f, mapped, guesses, missing in report:
        if f is None: print(f"  {s:<13} not found"); continue
        missing = [m for m in missing if f"{s}.{m}" not in (prof.get("derived") or {}) and not (s == "account" and m == "id" and "name" in mapped)]
        print(f"  {s:<13} {f}: {count_noun(len(mapped), 'column')} mapped" + (f"; needed and not found: {', '.join(profile_data.plain_field(s + '.' + m) for m in missing)}" if missing else ""))
        for h, fld in guesses.items(): print(f"        guess, not used until you confirm: column \"{h}\" may be {s}.{fld}  (one at a time: --force --accept \"{h}\" or --reject \"{h}\")")
    for k, m in stack["value_maps"].items(): print(f"  values: {k} -> {m}   (confirmed: used)")
    for k, m in (stack.get("value_maps_to_confirm") or {}).items():
        print(f"  values to confirm, not used until you do: {k} -> {m}. Until then {k.split('.')[1]} is not assessed. If right, rerun with --force --confirm-values "
              f"(or move it under \"value_maps\" in config/stacks/{name}.json)")
    print()
    lines = [l for l in profile_data.plain_lines(prof) if not l.startswith("  built from your files")]
    head, nots = [l for l in lines if "not assessed:" not in l or "dates not readable" in l], [l for l in lines if "not assessed:" in l and "dates not readable" not in l]
    for l in head: print(l)
    for l in nots[:12]: print(l)
    if len(nots) > 12: print(f"  ... and {len(nots) - 12} more; see python3 scripts/profile_data.py {args[0]}")
    for f, hs in prof["unmapped_headers"].items():
        print(f"  columns nobody recognised in {f}: {', '.join(hs[:10])}" + (" ..." if len(hs) > 10 else ""))
        src = next((s for s, f2 in chosen.items() if f2 == f), None)
        for h in hs[:10]:
            hint = likely_meaning(h, src)
            if hint: print(f"        \"{h}\" {hint}")
    if prof["blockers"]: print(f"\nBLOCKED until fixed: required columns missing: {', '.join(prof['blockers'])}. Add the right header under \"aliases\" in the stack file.")
    try:
        import connector_lines
        perms = json.loads((ROOT / "config/permissions.json").read_text(encoding="utf-8"))
        todo = [x for x in connector_lines.servers_in(stack["connectors"].get("read") or []) if connector_lines.status(f"mcp__{x}__get_x", perms) == "blocked"]
        if todo:
            lines, _ = connector_lines.lines_for(todo, perms)
            print("\nConnectors: the guard is default deny, so reading through a connector needs a line in config/permissions.json first. "
                  "Agents cannot edit that file; you or your admin add these under \"read_allowlist\", then re-run (exports and API pulls need nothing):")
            for l in lines: print("  " + l.replace("\n", "\n  "))
            print("  Writing back to your system needs each write tool mapped in tool_map instead: python3 scripts/connector_lines.py explains.")
    except Exception as e:
        print(f"\n(connector lines not printed: {e}. Run python3 scripts/connector_lines.py <server> for them.)")
    print(f"\nNext: read the guesses above, edit config/stacks/{name}.json if needed, then run  python3 scripts/ingest.py {args[0]}")

if __name__ == "__main__":
    main()
