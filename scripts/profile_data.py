#!/usr/bin/env python3
"""Work out what the system can and cannot do with the exports it has been given.

Compares the files in an inbox folder with config/data_contract.json and writes:
  state/capabilities.json   machine-readable: every use case as active, degraded or inactive
  state/capabilities.md     the same, for a person
  state/unmapped_headers.json  column headers nobody recognised, for a model or person to map

Agents read state/capabilities.json before judging any account. A use case that
is inactive is never assessed and is reported as "not assessed: missing <field>".

Usage: python3 scripts/profile_data.py [inbox_dir] [--stack <name>]      (default: the folder recorded in config/adapters.json inbox, data/inbox in the demo)\n\nThe stack (config/stacks/<name>.json) says which tools the exports come from: where each source's file is and what\nits columns are called. It is taken from --stack, a one-line _stack file in the inbox, or config/adapters.json.
"""
import csv, json, re, sys
from pathlib import Path
from common import read_csv, contract as _contract, company as _company, use_setup_preview, parse_date, cadence_of, telemetry_max_age, CADENCE_DAYS, default_inbox, num, plain_name, fold_text
from common import plural as count_noun

# measures (counts and amounts): one export column must not feed two of them unless the CSM confirms it (stack shared_columns_ok). Keys and
# names may be shared (a CS-platform id that is also the account id).
MEASURES = {"licensed", "activated", "active_30d", "active_7d", "admin_changes_30d", "current_version_pct", "usage_volume", "usage_commit", "quantity", "arr", "amount",
            "health_score", "adoption_score", "engagement_score", "support_score", "sentiment_score", "nps", "events_30d"}
SKIP_FOLDERS = ("web", "brief", "_derived")      # folders the contract reads as they are (saved public profiles, the brief)
DERIVED = "_derived"      # files this pack builds from the CSM's exports (JSON lists, wide columns, a folder of notes); rebuilt on every run
DATE_FIELD = re.compile(r"(_date|_expiry|^date|^created|^closed|^as_of|^contract_start|^last_activity|^last_touch|^next_renewal|_at)$")

ROOT = Path(__file__).resolve().parents[1]

def norm(h):
    h = re.sub(r"__(c|gc)$", "", h.strip(), flags=re.I)
    return fold_text(h).replace(" ", "")

def bare(h):
    """A header without a unit in brackets: 'ARR (EUR)' -> 'ARR'."""
    return re.sub(r"\s*\([^)]*\)\s*", " ", h).strip()

def is_date_field(f):
    return bool(DATE_FIELD.search(f))

# ---------------------------------------------------------------- derived files: what an export needs before it can be mapped
def _flat(o, pre=""):
    out = {}
    for k, v in o.items():
        if isinstance(v, dict): out.update(_flat(v, f"{pre}{k}."))
        else: out[f"{pre}{k}"] = "; ".join(map(str, v)) if isinstance(v, list) else ("" if v is None else v)
    return out

def _records(data):
    """The list of records in a JSON document: the document itself, or the longest list of objects under any key (Intercom 'conversations',
    HubSpot 'results', Zendesk 'tickets'), one level down too."""
    if isinstance(data, list): return data if data and isinstance(data[0], dict) else None
    if not isinstance(data, dict): return None
    best = None
    for v in data.values():
        cand = v if isinstance(v, list) and v and isinstance(v[0], dict) else _records(v) if isinstance(v, dict) else None
        if cand and (best is None or len(cand) > len(best)): best = cand
    return best

TRANSCRIPT_KEYS = ("transcript", "transcripts", "utterances", "monologues", "sentences")

INLINE_KEYS = ("transcript", "transcript_text", "transcriptText", "full_transcript")
TURN = re.compile(r"(?:(?<=^)|(?<=[.!?\n]\s)|(?<=[.!?]))\s*((?:[A-Z][\w'.-]*)(?: [A-Z][\w'.-]*){0,3}(?: \([^)]{1,40}\))?):\s")

def _inline(o):
    """A transcript held inline as one text (a Gong or Fireflies export with 'transcript': 'Speaker (Org): ...'): the text, else None."""
    return next((o[k] for k in INLINE_KEYS if isinstance(o.get(k), str) and len(o[k].strip()) >= 40), None) if isinstance(o, dict) else None

def _is_call(o):
    return isinstance(o, dict) and (any(isinstance(o.get(k), list) and o.get(k) for k in TRANSCRIPT_KEYS) or _inline(o) is not None)

def _call_records(data):
    """Call transcripts in a JSON document: one call object (a 'transcript' list), a list of them, or a list of them under any key
    (Gong's 'callTranscripts'). None when the document is not a call recorder's export."""
    if _is_call(data): return [data]
    if isinstance(data, list) and data and all(_is_call(x) for x in data if isinstance(x, dict)) and any(_is_call(x) for x in data): return [x for x in data if _is_call(x)]
    if isinstance(data, dict):
        for v in data.values():
            if isinstance(v, list) and v and any(_is_call(x) for x in v): return [x for x in v if _is_call(x)]
    return None

def _transcript_lines(c):
    """'Speaker: what was said' lines, the shape a notes folder has. A line that is already text is kept as it is."""
    names = {}
    for k in ("parties", "speakers", "participants"):
        for x in c.get(k) or []:
            if isinstance(x, dict):
                sid = x.get("speakerId") or x.get("id"); nm = x.get("name") or x.get("emailAddress") or x.get("email")
                if sid and nm: names[str(sid)] = nm + (f" ({x['affiliation']})" if x.get("affiliation") else "")
    out = []
    text = _inline(c)
    if text and not any(isinstance(c.get(k), list) and c.get(k) for k in TRANSCRIPT_KEYS):
        if "\n" in text.strip(): return [l.strip() for l in text.splitlines() if l.strip()]
        cuts = [m.start(1) for m in TURN.finditer(text)]
        if not cuts: return [text.strip()]
        starts = ([0] if cuts[0] > 0 else []) + cuts
        return [text[a:b].strip() for a, b in zip(starts, starts[1:] + [len(text)]) if text[a:b].strip()]
    for k in TRANSCRIPT_KEYS:
        for seg in c.get(k) or []:
            if isinstance(seg, str): out.append(seg.strip()); continue
            if not isinstance(seg, dict): continue
            who = seg.get("speaker") or seg.get("speakerName") or seg.get("name") or names.get(str(seg.get("speakerId") or "")) or seg.get("speakerId") or "Speaker"
            if isinstance(who, dict): who = who.get("name") or "Speaker"
            text = seg.get("text") or seg.get("sentence") or " ".join(str(x.get("text") or "") for x in seg.get("sentences") or [] if isinstance(x, dict))
            if str(text).strip(): out.append(f"{who}: {str(text).strip()}")
        if out: break
    return out

def _write(path, rows, cols=None):
    cols = cols or list(dict.fromkeys(k for r in rows for k in r))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore"); w.writeheader(); w.writerows(rows)

WIDE_EVENTS = re.compile(r"^(?P<x>.+?)[\s_-]+(events?|uses?|usage)(?:[\s_-]*\(?\s*(?:30\s*d(?:ays?)?|last\s*30\s*days?)\s*\)?)?$", re.I)
PRODUCT_LIST = re.compile(r"^(products|product\s*\(s\)|products?\s+(owned|purchased|names|subscribed)|(owned|subscribed|purchased)\s+products|modules(\s+owned)?)$", re.I)
WIDE_LICENCE = re.compile(r"^(?P<x>.+?)[\s_-]+licen[cs]ed(?:[\s_-]+.+)?$", re.I)

_KEEP_JOIN = re.compile(r"(^|[^a-z])(id|key|ref|name)([^a-z]|$)")
_KEEP_ASOF = re.compile(r"(^|[^a-z])(as of|asof|snapshot|month|week|period)([^a-z]|$)")
_NOT_KEPT = re.compile(r"expir|renew|touch|start|end|close|created|last|due|cert|token|secret|api", re.I)

def _keep_cols(heads):
    """The columns copied beside wide-derived rows: the join (an id or a name column) and the 'as of' (a snapshot, month or week column, else a
    plain date column). Expiry, renewal, last-touch and credential columns are not copied: they belong to the file's own source."""
    keep = [h for h in heads if _KEEP_JOIN.search(h.lower()) and not _NOT_KEPT.search(h)]
    asof = [h for h in heads if _KEEP_ASOF.search(h.lower()) and not _NOT_KEPT.search(h)] or \
           [h for h in heads if re.search(r"(^|[^a-z])date([^a-z]|$)", h.lower()) and not _NOT_KEPT.search(h)][:1]
    return list(dict.fromkeys(keep + asof))

def _slug(t):
    return re.sub(r"[^a-z0-9]+", "-", str(t or "").lower()).strip("-")

def norm_name(name):
    """The name as compared for identity: NFKC, case-folded, whitespace collapsed."""
    import unicodedata
    return " ".join(unicodedata.normalize("NFKC", str(name or "")).casefold().split())

def _hash8(n):
    import hashlib
    return hashlib.sha256(n.encode("utf-8")).hexdigest()[:8]

def name_id(name):
    """The id of an account whose export has no id column: its readable slug ('Cobble & Quill' -> 'cobble-quill', 'Müller GmbH' -> 'm-ller-gmbh').
    When the slug is empty (Japanese, Arabic, Hebrew names) it is 'h-' and a short hash of the normalised name, so such names never collapse."""
    n = norm_name(name); slug = _slug(n)
    return slug or f"h-{_hash8(n)}"

ID_REGISTRY = "state/account_ids.json"

def stable_ids(names, registry=None):
    """(ids, duplicates) for a list of names, in the same order. `registry` is a dict {normalised name: id} of ids already given: a name in it keeps
    its id for ever, so neither a reordered file nor a new row moves an existing account. A new name gets its slug when that is non-empty and not taken
    (by the registry or by another new name); otherwise slug-<hash> of the normalised name. New names are settled in sorted order, so the first export's
    ids do not depend on row order either. Mutates `registry`. duplicates lists names that appear twice once normalised."""
    reg = {} if registry is None else registry
    norms = [norm_name(n) for n in names]; seen, dups = set(), []
    for n, raw in zip(norms, names):
        if n in seen and raw not in dups: dups.append(raw)
        seen.add(n)
    taken = set(reg.values())
    for n in sorted(set(norms) - set(reg)):
        i = _slug(n)
        if not i or i in taken: i = f"{i}-{_hash8(n)}" if i else f"h-{_hash8(n)}"
        reg[n] = i; taken.add(i)
    return [reg[n] for n in norms], dups

def assigned_ids(names, root=None):
    """stable_ids with the registry kept in state/account_ids.json (written atomically, and only when the names hold no duplicate)."""
    import os, tempfile
    from pathlib import Path
    p = Path(root or ROOT) / ID_REGISTRY
    try: reg = json.loads(p.read_text(encoding="utf-8")).get("ids", {}) if p.is_file() else {}
    except (OSError, ValueError): reg = {}
    before = dict(reg); ids, dups = stable_ids(names, reg)
    if not dups and reg != before:
        p.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=".account_ids.", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as fh: json.dump({"_about": "account id given to each normalised name when an export has no id column; never changes once given", "ids": reg}, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, p)
    return ids, dups

def _product_for(x, cfg):
    """The configured product whose name (without the company prefix) appears in a wide column's label; None when none does."""
    co = (cfg.get("company") or "").lower(); prods = cfg.get("products") or {}
    names = [n for n in [cfg.get("core_product")] + list(prods.get("addons") or []) + list(prods.get("bundles") or []) if n]
    xl = norm(x)
    for n in sorted(names, key=len, reverse=True):
        short = norm(re.sub(rf"^{re.escape(co)}\s+", "", n.lower()) if co else n)
        if short and (short == xl or short in xl or xl in short): return n
    return None

def prepare(inbox):
    """Build inbox/_derived/ from what cannot be mapped as it is, and return plain notes saying what was built:
      - every JSON or JSON-lines list of records (an API dump, an Intercom or HubSpot export) as a CSV, nested keys joined with dots;
      - wide columns on one row per account: '<feature> Events 30d' become feature rows, '<add-on> Licensed <units>' become subscription rows
        (with the core product's licensed count when the file has one), each beside the row's id, name and date columns;
      - a folder of call or meeting notes (.txt, .md) with no index: an index with the date and the account named in the file name or first line.
    The CSM's own files are never changed; _derived/ is rebuilt from them on every run, so it is never stale."""
    import shutil
    d = inbox / DERIVED
    if d.is_dir(): shutil.rmtree(d)
    if not inbox.is_dir(): return []
    notes, cfg = [], (_company() or {})
    own = lambda p: DERIVED not in p.relative_to(inbox).parts
    calls_by_folder = {}
    for p in sorted(x for x in inbox.rglob("*") if x.suffix in (".json", ".jsonl", ".ndjson") and own(x)):
        if p.name == "week.json" or "brief" in p.relative_to(inbox).parts: continue
        if p.with_suffix(".csv").exists(): continue        # converted earlier beside the original (older runs): that file is used
        try: data = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.suffix != ".json" else json.loads(p.read_text(encoding="utf-8"))
        except ValueError: continue
        calls = _call_records(data)
        if calls:      # a call recorder's transcripts (Gong-style): turned into the call-note shape, speakers kept, never a CSV of sentences
            calls_by_folder.setdefault(p.parent, []).extend((p, c) for c in calls); continue
        recs = _records(data)
        if not recs: continue
        rows = [_flat(r) for r in recs if isinstance(r, dict)]
        out = d / ("__".join(p.relative_to(inbox).with_suffix(".csv").parts))
        _write(out, rows); notes.append(f"{p.relative_to(inbox)}: {count_noun(len(rows), 'record')} read from JSON into {out.relative_to(inbox)}")
    for folder, items in sorted(calls_by_folder.items()):
        rel = "__".join(folder.relative_to(inbox).parts) or "calls"; rows = []
        for i, (p, c) in enumerate(items):
            meta = c.get("metaData") if isinstance(c.get("metaData"), dict) else {}
            cid = str(c.get("id") or c.get("callId") or c.get("call_id") or meta.get("id") or "") or f"{p.stem}-{i + 1}"
            lines = _transcript_lines(c)
            txt = d / "calls" / rel / f"{_slug(cid) or p.stem}.txt"; txt.parent.mkdir(parents=True, exist_ok=True); txt.write_text("\n".join(lines) + "\n", encoding="utf-8")
            dt = parse_date(c.get("date") or c.get("started") or c.get("startTime") or c.get("scheduled") or meta.get("started") or meta.get("scheduled") or "")
            acct = str(c.get("account_id") or c.get("accountId") or c.get("crm_account_id") or "")
            hint = " ".join(str(x) for x in (c.get("account") or c.get("account_name") or c.get("company") or "", c.get("title") or meta.get("title") or "") if x)
            speakers = list(dict.fromkeys(l.split(":", 1)[0].strip() for l in lines if ":" in l))
            rows.append({"call_id": cid, **({"account_id": acct} if acct else {}), "date": dt.isoformat() if dt else "", "account_hint": (hint or p.stem)[:300],
                         "attendees": "; ".join(speakers), "path": str(txt.relative_to(inbox))})
        cols = ["call_id"] + (["account_id"] if any("account_id" in r for r in rows) else []) + ["date", "account_hint", "attendees", "path"]
        out = d / f"{rel}__notes_index.csv"; _write(out, rows, cols)
        notes.append(f"{folder.relative_to(inbox) if folder != inbox else '.'}/: {count_noun(len(rows), 'call transcript')} from JSON turned into call notes (speakers kept): index {out.relative_to(inbox)}")
    for p in sorted(x for x in inbox.rglob("*.csv") if own(x)):
        try: heads, rows, _ = read_csv(p)
        except OSError: continue
        if not rows: continue
        keep = _keep_cols(heads)
        ev = {h: m.group("x").strip() for h in heads if (m := WIDE_EVENTS.match(h.strip())) and m.group("x").strip() and norm(m.group("x"))}
        if len(ev) >= 2:
            frows = []
            for r in rows:
                for h, x in ev.items():
                    v = (r.get(h) or "").strip()
                    if v == "": continue
                    try: n = float(v.replace(",", ""))
                    except ValueError: continue
                    frows.append({**{k: r.get(k, "") for k in keep}, "product": _product_for(x, cfg) or cfg.get("core_product") or "", "feature": x,
                                  "in_use": "true" if n > 0 else "false", "events_30d": v})
            if frows:
                out = d / f"{p.stem}__features.csv"; _write(out, frows, keep + ["product", "feature", "in_use", "events_30d"])
                notes.append(f"{p.relative_to(inbox)}: {count_noun(len(ev), 'wide feature column')} ({', '.join(list(ev)[:4])}{' ...' if len(ev) > 4 else ''}) read as feature rows in {out.relative_to(inbox)}")
        lic = {h: m.group("x").strip() for h in heads if (m := WIDE_LICENCE.match(h.strip())) and _product_for(m.group("x"), cfg)
               and _product_for(m.group("x"), cfg) != cfg.get("core_product")}
        plist = next((h for h in heads if PRODUCT_LIST.match(h.strip())), None)
        joins = [h for h in keep if _KEEP_JOIN.search(h.lower())]
        one_per_account = any(len({(r.get(h) or "").strip().lower() for r in rows}) == len(rows) for h in joins)      # an account list, not a ticket or usage file
        if plist and not lic and one_per_account:
            # one cell listing the products an account owns (a CRM 'Products owned' column): one subscription row per product
            prow = []
            for r in rows:
                for x in re.split(r"\s*[;|,]\s*|\s+and\s+", (r.get(plist) or "").strip()):
                    if x.strip(): prow.append({**{k: r.get(k, "") for k in keep}, "product": _product_for(x, cfg) or x.strip(), "quantity": ""})
            if prow:
                out = d / f"{p.stem}__subscriptions.csv"; _write(out, prow, keep + ["product", "quantity"])
                notes.append(f"{p.relative_to(inbox)}: the column {plist!r} (products in one cell) read as products owned in {out.relative_to(inbox)}")
        if lic:
            units = [norm(w) for w in ((cfg.get("unit") or {}).get("plural"), (cfg.get("unit") or {}).get("singular"), "seats", "users", "units") if w]
            core = next((h for h in heads if h not in lic and any(norm(h) in (f"licensed{u}", f"licenced{u}", f"{u}licensed", f"{u}licenced") for u in units)), None)
            srows = []
            for r in rows:
                if core and (r.get(core) or "").strip(): srows.append({**{k: r.get(k, "") for k in keep}, "product": cfg.get("core_product") or "", "quantity": r[core]})
                for h, x in lic.items():
                    v = (r.get(h) or "").strip()
                    try: q = float(v.replace(",", "")) if v else 0
                    except ValueError: q = 0
                    if q > 0: srows.append({**{k: r.get(k, "") for k in keep}, "product": _product_for(x, cfg), "quantity": v})
            if srows:
                out = d / f"{p.stem}__subscriptions.csv"; _write(out, srows, keep + ["product", "quantity"])
                notes.append(f"{p.relative_to(inbox)}: add-on licence {'column' if len(lic) == 1 else 'columns'} {', '.join(lic)} read as products owned in {out.relative_to(inbox)}")
    for folder in sorted({x.parent for x in inbox.rglob("*") if x.suffix.lower() in (".txt", ".md") and own(x) and x.is_file()}):
        if any(folder.glob("*index*.csv")) or folder == inbox or folder.relative_to(inbox).parts[0] in SKIP_FOLDERS: continue
        rows = []
        for f in sorted(folder.iterdir()):
            if f.suffix.lower() not in (".txt", ".md"): continue
            first = next((l for l in f.read_text(errors="replace", encoding="utf-8").splitlines() if l.strip()), "")
            dt = None
            for chunk in re.findall(r"\d{4}-\d{2}-\d{2}|\d{1,2}[ ./-][A-Za-z]{3,9}[ ./-]\d{4}|[A-Za-z]{3,9} \d{1,2},? \d{4}|\d{8}", f.stem.replace("_", " ") + " " + first):
                dt = parse_date(re.sub(r"[./-]", " ", chunk) if re.search(r"[A-Za-z]", chunk) else chunk)
                if dt: break
            rows.append({"call_id": _slug(f.stem) or f"note-{len(rows) + 1}", "date": dt.isoformat() if dt else "", "account_hint": f"{f.stem} {first}"[:300], "path": str(f.relative_to(inbox))})
        if rows:
            out = d / f"{'__'.join(folder.relative_to(inbox).parts)}__notes_index.csv"; _write(out, rows, ["call_id", "date", "account_hint", "path"])
            notes.append(f"{folder.relative_to(inbox)}/: {count_noun(len(rows), 'note file')} with no index: indexed in {out.relative_to(inbox)} (date and account read from each file's name and first line)")
    return notes

def stack_for(inbox, stack=None):
    """Which toolset this inbox comes from: the argument, a one-line _stack file in the inbox, or config/adapters.json."""
    name = stack or ((inbox / "_stack").read_text(encoding="utf-8").strip() if (inbox / "_stack").is_file() else None) \
        or json.loads((ROOT / "config/adapters.json").read_text(encoding="utf-8")).get("stack") or "salesforce-gainsight"
    f = ROOT / "config/stacks" / f"{name}.json"
    if not f.is_file(): raise SystemExit(f"STOP: no stack file config/stacks/{name}.json. Copy config/stacks/_template.json and fill it in.")
    return name, json.loads(f.read_text(encoding="utf-8"))

def resolve(inbox, spec):
    """The file for one source: the exact name, else the newest match of any pattern (exports are rarely named as expected)."""
    if (inbox / spec["file"]).exists() or spec["file"].endswith("/"): return spec["file"]
    for pat in spec.get("patterns", []):
        hits = sorted(p for p in inbox.glob(pat) if p.is_file())
        if hits: return str(hits[-1].relative_to(inbox))
    return spec["file"]

def profile(inbox, stack=None, samples=False):
    contract = _contract(root=ROOT)
    stack_name, st = stack_for(inbox, stack)
    prepared = prepare(inbox)
    shared_ok = {norm(h) for h in st.get("shared_columns_ok") or []}      # a column the CSM confirmed may feed two measures
    have, sources, unmapped, unreadable, shared, one_active = {}, {}, {}, {}, [], []
    filedata, file_sources, spec_fields = {}, {}, {}      # what the new-column rules (flex_rules) need: each file's rows, the sources reading it, their merged fields
    pending_why = {}
    for sname, spec in contract["sources"].items():
        over = st.get("sources", {}).get(sname, {})
        spec = {**spec, "fields": {f: dict(v) for f, v in spec["fields"].items()}}
        if over.get("file"): spec["file"] = over["file"]
        spec["patterns"] = over.get("patterns", []) + spec.get("patterns", [])
        for f, al in over.get("aliases", {}).items():
            if f in spec["fields"]: spec["fields"][f]["aliases"] = list(al) + spec["fields"][f]["aliases"]
        if over.get("system"): spec["system"] = over["system"]
        spec["file"] = resolve(inbox, spec)
        path = inbox / spec["file"]
        info = {"file": spec["file"], "system": spec["system"], "present": False, "rows": 0, "fields": {}}
        if over.get("absent"):
            for f, fs in spec["fields"].items():
                info["fields"][f] = {"present": False, "need": fs["need"]}; have[f"{sname}.{f}"] = False
            info["note"] = over.get("why", "this toolset has no such source"); sources[sname] = info; continue
        if spec["file"].endswith("/"):
            n = len(list(path.glob("*"))) if path.is_dir() else 0
            info.update(present=n > 0, rows=n)
            for f in spec["fields"]:
                info["fields"][f] = {"present": n > 0}; have[f"{sname}.{f}"] = n > 0
        elif path.suffix == ".json":          # a single JSON document (the weekly brief): present or not
            ok = path.is_file()
            info.update(present=ok, rows=1 if ok else 0)
            for f in spec["fields"]:
                info["fields"][f] = {"present": ok, "need": spec["fields"][f]["need"]}; have[f"{sname}.{f}"] = ok
        elif path.is_file():
            headers, rows, rnotes = read_csv(path)
            filedata[spec['file']] = (headers, rows); file_sources.setdefault(spec['file'], []).append(sname); spec_fields[sname] = spec['fields']
            if not headers:           # 0 bytes or no header line: nothing to map, so the source is not assessed (never a crash)
                for f, fs in spec["fields"].items():
                    info["fields"][f] = {"present": False, "need": fs["need"]}; have[f"{sname}.{f}"] = False
                info["note"] = "source with no header (empty file): not assessed"
                info["read_notes"] = (rnotes or []) + [f"{path.name}: source with no header (empty file): not assessed"]; sources[sname] = info; continue
            info.update(present=True, rows=len(rows))
            if rnotes: info["read_notes"] = rnotes
            by_norm = {norm(h): h for h in headers}
            for h in headers: by_norm.setdefault(norm(bare(h)), h)       # 'ARR (EUR)' also answers to 'ARR'
            used, owner = set(), {}
            # a column the stack lists as a guess to confirm (an 'Owner' that may be the CSM) is not used until the CSM confirms it
            unconfirmed = {norm(h) for h in ((st.get("to_confirm") or {}).get(sname) or {})}
            mine = {norm(a) for al in (over.get("aliases") or {}).values() for a in al}
            pick = lambda f, fs: next((by_norm[norm(a)] for a in [f] + fs["aliases"] if norm(a) in by_norm and (norm(a) not in unconfirmed or norm(a) in mine)), None)
            pending = {k.split(".", 1)[1] for k in (st.get("value_maps_to_confirm") or {}) if k.startswith(sname + ".") and k not in (st.get("value_maps") or {})}
            for f, fs in spec["fields"].items():
                col = pick(f, fs)
                if col and f in pending:
                    # the stack proposes how this column's values map (urgent -> P1) and the CSM has not confirmed it: the raw values are not read as P1
                    info["fields"][f] = {"present": False, "column": col, "fill": 0.0, "need": fs["need"],
                                         "note": f"column {col!r}: how its values map is waiting for you to confirm (value_maps_to_confirm in the stack file), so it is not assessed"}
                    have[f"{sname}.{f}"] = False; used.add(col); pending_why[f"{sname}.{f}"] = f"{sname}.{f} values to confirm (value_maps_to_confirm)"; continue
                if sname == "telemetry" and f == "activated" and col and "active_30d" in spec["fields"] and pick("active_30d", spec["fields"]["active_30d"]) == col:
                    # ONE active count answering to both the live and the active measure: read twice it makes every account 100% active. Never
                    # shared, even when listed under shared_columns_ok: it is the active count, its share is worked out against the licensed count,
                    # and the live share is not assessed (said in plain words by plain_lines and in the capabilities file)
                    one_active.append({"source": sname, "column": col, "file": spec["file"]})
                    info["fields"][f] = {"present": False, "column": None, "fill": 0.0, "need": fs["need"],
                                         "note": f"column {col!r} is the one active count: read as the active count, so the live share is not assessed"}
                    have[f"{sname}.{f}"] = False; continue
                if col and col in owner and norm(col) not in shared_ok and f in MEASURES and owner[col] in MEASURES:
                    # one column for two measures ('active_users' as both live and active): the second is not used unless the CSM confirms it
                    shared.append({"source": sname, "column": col, "kept": owner[col], "dropped": f})
                    info["fields"][f] = {"present": False, "column": None, "fill": 0.0, "need": fs["need"],
                                         "note": f"column {col!r} already feeds {sname}.{owner[col]}: one column is not used for two measures"}
                    have[f"{sname}.{f}"] = False; continue
                fill = round(sum(1 for r in rows if (r.get(col) or "").strip()) / len(rows), 2) if col and rows else 0.0
                # a header-only export means "no records": a mapped column is present even with zero rows
                ok = bool(col) and (fill > 0 or not rows or fs.get("sparse_ok") or fs["need"] == "write_target")
                info["fields"][f] = {"present": ok, "column": col, "fill": fill, "need": fs["need"]}
                if col and not ok: info["fields"][f]["note"] = "column exists but every row is empty"
                if col and ok and rows and is_date_field(f):
                    vals = [(r.get(col) or "").strip() for r in rows if (r.get(col) or "").strip()]
                    bad = [v for v in vals if parse_date(v) is None]
                    if vals and len(bad) * 2 > len(vals):       # most values cannot be read as dates: the field is not there, and the CSM is told why
                        ok = False; info["fields"][f].update(present=False, note=f"{col} dates not readable (for example {bad[0]!r})")
                        unreadable[f"{sname}.{f}"] = f"{col} dates not readable"
                    elif bad: info["fields"][f]["unreadable_dates"] = len(bad)
                elif col and ok and rows and f in NUMBER_FIELDS:
                    vals = [(r.get(col) or "").strip() for r in rows if (r.get(col) or "").strip()]
                    bad = [v for v in vals if num(v) is None]
                    if vals and len(bad) * 2 > len(vals):       # mapped, but the values are not numbers: said as that, never as "no such column"
                        ok = False; why = f"column {col!r} is mapped but its values are not numbers (for example {bad[0]!r})"
                        info["fields"][f].update(present=False, note=why); unreadable[f"{sname}.{f}"] = why
                have[f"{sname}.{f}"] = ok
                if col: used.add(col); owner.setdefault(col, f)
            seen = unmapped.setdefault(spec["file"], {"headers": headers, "used": set()}); seen["used"] |= used
        else:
            for f, fs in spec["fields"].items():
                info["fields"][f] = {"present": False, "need": fs["need"]}; have[f"{sname}.{f}"] = False
        sources[sname] = info

    # A header is unrecognised only if no source that reads the file uses it (two sources may share one file).
    # the account's NAME repeated beside the id in another file (usage.csv's 'Account name') is not needed: never listed as unrecognised
    name_cols = {norm(a) for a in ["name"] + contract["sources"]["account"]["fields"]["name"]["aliases"]} | {norm(f"account {x}") for x in ("name",)} | {"accountname", "customername", "companyname", "clientname", "organisationname", "organizationname"}
    acc_file = (sources.get("account") or {}).get("file")
    unmapped = {f: [h for h in v["headers"] if h not in v["used"] and not (f != acc_file and norm(h) in name_cols)
                    and not (PRODUCT_LIST.match(h.strip()) and any(DERIVED in x for x in (sources.get("subscription") or {}).get("file", "").split("/")))] for f, v in unmapped.items()}
    # the pack's own derived files, and wide columns it turned into derived rows (add-on licences, per-feature events), are used: not listed
    derived_from = {x.split(":")[0] for x in prepared}
    unmapped = {f: [h for h in v if not (f in derived_from and (WIDE_LICENCE.match(h.strip()) or WIDE_EVENTS.match(h.strip())))]
                for f, v in unmapped.items() if not f.startswith(DERIVED + "/")}
    unmapped = {f: v for f, v in unmapped.items() if v}
    flex = _flex_pass(contract, st, sources, have, unmapped, filedata, file_sources, spec_fields, samples)
    unmapped = {f: v for f, v in unmapped.items() if v}
    derived = {}
    # a source whose required date cannot be read is not assessed (said in the capabilities and the ingest report), rather than read as empty
    for k, why in list(unreadable.items()):
        s_, f_ = k.split(".", 1)
        if contract["sources"][s_]["fields"][f_]["need"] == "required" and s_ != "account":
            sources[s_]["present"] = False; sources[s_]["note"] = f"not assessed: {why}"
            for f in sources[s_]["fields"]:
                have[f"{s_}.{f}"] = False; unreadable.setdefault(f"{s_}.{f}", why)
    joins = join_stats(inbox, sources, st)
    for s_, j in joins.items():
        if j["rows"] and not j["matched"] and s_ != "account":
            # a mapped source that joins to NO account is never read as "no data for this account": it is not assessed, and said loudly
            sources[s_]["present"] = False; sources[s_]["note"] = f"not assessed: {j['plain']}"
            for f in sources[s_]["fields"]: have[f"{s_}.{f}"] = False
    tel = sources.get("telemetry") or {}
    if not have["telemetry.licensed"] and have["subscription.quantity"]: derived["telemetry.licensed"] = "from subscription.quantity"
    elif not have["telemetry.licensed"] and have.get("account.licensed"): derived["telemetry.licensed"] = "from the licensed count on the account record"
    # an active count with no separate live count is NOT turned into a live count: its share is read against the licensed count (A-05's
    # fallback) and the live share is not assessed (one_active_count, said in plain words)
    if not have["telemetry.activated"] and have.get("telemetry.active_30d") and not one_active:
        one_active.append({"source": "telemetry", "column": (tel.get("fields", {}).get("active_30d") or {}).get("column"), "file": tel.get("file")})
    if tel.get("present") and not have["telemetry.snapshot_date"] and "telemetry.snapshot_date" not in unreadable:
        # a usage file with no date column (a wide customer-360 or CS-platform company file): one undated snapshot, read as at the run date
        derived["telemetry.snapshot_date"] = ("assumed: the run date (the usage columns are on the account file, which has no date column)" if tel.get("file") == sources["account"].get("file")
                                              else f"assumed: the run date ({tel.get('file')} has no date column: read as one undated snapshot, as of the day it is read)")
    acc = sources.get("account") or {}
    if acc.get("present") and not have.get("account.id") and have.get("account.name"):
        derived["account.id"] = (f"made from the account name ({acc['fields']['name']['column']!r} in {acc['file']}; the file has no id column): "
                                 "renaming an account makes it a new account")
    if not have.get("telemetry.usage_commit") and have.get("account.usage_commit"): derived["telemetry.usage_commit"] = "from the commit on the account record"
    if not have["account.contract_start"] and have["telemetry.snapshot_date"]: derived["account.contract_start"] = "estimated from first telemetry snapshot"
    if not have["account.segment"] and ((_company() or {}).get("segment") or {}).get("rule") == "list" and ((_company() or {}).get("segment") or {}).get("white_glove_accounts"):
        derived["account.segment"] = "from your white-glove list (config segment.white_glove_accounts)"
    elif not have["account.segment"] and have["account.arr"]: derived["account.segment"] = "assumed from ARR rank"
    elif not have["account.segment"] and acc.get("present") and "account.arr" in unreadable:
        derived["account.segment"] = f"not assessed: {unreadable['account.arr']}, so nothing can be ranked by revenue; every account is treated as white glove (the safe default) until that is fixed or you name your white-glove accounts"
    elif not have["account.segment"] and acc.get("present"):
        derived["account.segment"] = "not assessed: no revenue column to rank by; every account is treated as white glove (the safe default) until you name your white-glove accounts"
    if not have["account.renewal_date"] and have.get("gs_company.account_id"): derived["account.renewal_date"] = "from Gainsight renewal date"

    if have.get("account.notes"): have.setdefault("gs_timeline.notes", False)
    has = lambda f: have.get(f) or (f == "gs_timeline.notes" and have.get("account.notes")) or f in derived and f in ("telemetry.usage_commit",)
    cases = []
    for uc in contract["use_cases"]:
        if uc.get("built") is False:
            cases.append({"id": uc["id"], "agent": uc["agent"], "name": uc["name"], "status": "inactive", "missing_required": [], "not_built": True, "on_fallback": False,
                          "from_notes": False, "using_derived": {}, "missing_optional": [], "fallback": "", "why": "trigger not built yet"}); continue
        missing = [r for r in uc["requires"] if not have.get(r)]
        hard = [m for m in missing if m not in derived]
        lost = [i for i in uc["improves"] if not have.get(i)]
        on_alt = bool(hard) and bool(uc.get("alt_requires")) and all(has(a) for a in uc["alt_requires"])
        # A notes column (the CSM's own words about the customer) can stand in for calls or tickets: the use case runs "from the CSM's notes only".
        from_notes = bool(hard) and bool(uc.get("notes_requires")) and all(has(a) for a in uc["notes_requires"])
        # one active count and no live count (one_active_count): a trigger that has a reading on the active share of licensed runs on it, labelled
        on_one = bool(hard) and bool(one_active) and bool(uc.get("one_count_requires")) and all(have.get(a) or a in derived for a in uc["one_count_requires"])
        # a trigger that can also be read from ANY text source (R-04: a champion who left, said in a call, ticket or note): runs on whichever text is there
        on_text = bool(hard) and not (on_alt or from_notes) and any(has(a) for a in uc.get("text_requires_any") or [])
        on_fallback = on_alt or from_notes or on_one or on_text
        status = "degraded" if on_fallback else "inactive" if hard else "degraded" if (missing or lost) else "active"
        fb = uc["notes_fallback"] if (from_notes and not on_alt) else uc.get("alt_fallback", uc["fallback"]) if on_alt else uc["fallback"]
        if on_text: fb = uc.get("text_fallback") or fb
        if on_one: fb = (fb + " Also: " if on_alt or from_notes or on_text else "") + uc["one_count_fallback"]
        if status == "degraded" and not on_fallback and not lost and all(x in derived for x in missing):
            fb = "; ".join(f"{x} {derived[x]}" for x in missing)      # running on a derived field: say which, not an unrelated fallback
        elif status == "degraded" and not on_fallback and not missing and lost:
            fb = f"Runs in full on what is mapped; weaker without {', '.join(lost)}"      # the fallback text is for a missing required field: not this case
        why = "; ".join(unreadable.get(m) or pending_why.get(m) or f"missing {m}" for m in hard) if status == "inactive" else ""
        cases.append({"id": uc["id"], "agent": uc["agent"], "name": uc["name"], "status": status,
                      "missing_required": hard, "on_fallback": on_fallback, "from_notes": from_notes, "using_derived": {m: derived[m] for m in missing if m in derived},
                      "missing_optional": lost, "fallback": fb if status != "active" else "", **({"why": why} if why else {})})
    # only a field without which a source cannot be read at all blocks: the account list's id and name, and each source's join key. Any other
    # missing field (a deal type, a ticket date) never stops the run: the checks that need it are not assessed, and say so
    blockers = [f"{s}.{f}" for s, i in sources.items() for f, v in i["fields"].items() if v.get("need") == "required" and not v["present"] and i["present"]
                and f"{s}.{f}" not in derived and f"{s}.{f}" not in unreadable and (s == "account" or JOIN_FIELD.get(s, "account_id") == f)]
    cad = cadence(inbox, sources.get("telemetry") or {})
    return {"inbox": str(inbox.relative_to(ROOT)) if inbox.is_relative_to(ROOT) else str(inbox), "sources": sources, "derived": derived,
            "stack": stack_name, "stack_label": st.get("label", stack_name), "value_maps": st.get("value_maps", {}),
            "use_cases": cases, "blockers": blockers, "unmapped_headers": unmapped, "flex": flex, "unreadable_dates": unreadable, "shared_columns": shared, "one_active_count": one_active,
            **({"ticket_state": ("not assessed until you confirm how the status values map to open and closed (value_maps_to_confirm; setup_stack.py --force --confirm-values)"
                                 if "case.status" in pending_why else "not available: the ticket export has no status or closed column, so open or closed is not known (R-07 and the status say so)")}
               if (sources.get("case") or {}).get("present") and not have.get("case.status") and not have.get("case.closed") else {}),
            **({"values_to_confirm": sorted(pending_why)} if pending_why else {}),
            "prepared": prepared, "telemetry_cadence": cad, "joins": joins, **({"join_keys": st["join_keys"]} if st.get("join_keys") else {}),
            "summary": {s: sum(1 for c in cases if c["status"] == s) for s in ("active", "degraded", "inactive")}}

def _flex_pass(contract, st, sources, have, unmapped, filedata, file_sources, spec_fields, samples=False):
    """The new-column rules (scripts/flex_rules.py) on every unmapped column: a clear match with the right values becomes a RULE MATCH, a proposal
    that is NOT used until the CSM confirms it (the column stays unmapped, so it stays 'extra' and no field, check or fact reads it); a column that
    reads like an instruction is withheld; the rest waits for the data-mapper and the CSM. A column the stack lists as a guess to confirm, or that
    the CSM rejected, is left to that flow. Only withheld columns are taken out of `unmapped`; info and have are never changed here."""
    import flex_rules
    cfg = flex_rules.flex_cfg(contract)
    out = {"matches": [], "pack": [], "withheld": [], "extra": [], "skipped": []}
    if not cfg or not unmapped: return out
    acc = sources.get("account") or {}
    id_col = ((acc.get("fields") or {}).get("id") or {}).get("column")
    join_ids = set()
    if acc.get("present") and id_col and acc.get("file") in filedata:
        join_ids = {re.sub(r"\s+", "", (r.get(id_col) or "")).upper() for r in filedata[acc["file"]][1] if (r.get(id_col) or "").strip()}
    for file, heads in list(unmapped.items()):
        if file not in filedata: continue
        headers, rows = filedata[file]
        srcs = [s for s in file_sources.get(file, []) if sources[s].get("present")]
        sf = {s: {f: {"aliases": [f] + list(v.get("aliases") or []), "need": v["need"]} for f, v in spec_fields[s].items()} for s in srcs}
        skip = set()
        for s in srcs:
            skip |= {h for h in heads if norm(h) in {norm(x) for x in ((st.get("to_confirm") or {}).get(s) or {})}}
            skip |= {h for h in heads if norm(h) in {norm(x) for x in ((st.get("rejected") or {}).get(s) or [])}}
        ctx = {"cfg": cfg, "join_ids": join_ids, "open_by_source": {s: {f: not have.get(f"{s}.{f}") for f in sf[s]} for s in srcs}}
        decided = flex_rules.scan_file(sf, heads, rows, ctx, skip=skip)
        for h in heads:
            if h in skip: out["skipped"].append({"file": file, "column": h, "why": "already a guess to confirm, or rejected, in the stack file"}); continue
            d = decided.get(h)
            if not d: continue
            base = {"file": file, "column": h, "decision": d["decision"], "field": d["field"], "score": d["score"], "shape": d["shape"], "why": d["why"]}
            vals = [r.get(h, "") for r in rows]
            if d["decision"] == "withheld":
                # the column's own text is the thing that reads like an instruction: it is not copied into the profile; the file and its position say which column
                out["withheld"].append({**base, "flags": d.get("flags") or [], "column": (h if str(d.get("why") or "").startswith("the values") else f"column {headers.index(h) + 1} of the file")})      # only a header that itself reads like an instruction stays out of the report; a column withheld for its values is named, so the CSM can find it
                unmapped[file] = [x for x in unmapped[file] if x != h]; continue
            sh = flex_rules.shape_of(vals, cfg, join_ids)
            item = {**base, "sources": srcs, "fill": sh["fill"], "distinct": sh["distinct"], "detail": sh["detail"], "candidates": d.get("candidates") or []}
            if samples: item["samples"] = flex_rules.sample_values(vals, cfg, sh["shape"])
            if d["decision"] == "auto": out["matches"].append({**item, "rule_reading": {"field": d["field"], "score": d["score"], "why": d["why"]}})
            else: out["pack"].append(item)
    return out

def _p(x): return plain_name(x)

JOIN_FIELD = {"contact": "account_id", "subscription": "account_id", "opportunity": "account_id", "gs_company": "account_id", "telemetry": "account_id",
              "feature": "account_id", "case": "account_id", "invoice": "account_id", "gs_cta": "company_gsid", "gs_timeline": "company_gsid", "gs_plan": "company_gsid"}

def account_keys(accounts):
    """THE one join, used by join_stats (what setup_stack, selfcheck and start report) and by ingest (what is read), so they always agree.
    accounts: [{"id": account id, "name": name, "keys": [other keys of that account: a CS-platform id (GSID), a workspace id]}].
    Returns {normalised key: account id}: an id wins over another key, another key over a name; a name two accounts share joins nothing.
    Any source, whatever its id field (account_id or company_gsid), joins through this map: an id, a CS-platform id or the account NAME."""
    out, names, dup = {}, {}, set()
    for a in accounts:
        n = _p(a.get("name"))
        if n and len(n) >= 3:
            if n in names and names[n] != a["id"]: dup.add(n)
            names.setdefault(n, a["id"])
    out.update({k: v for k, v in names.items() if k not in dup})
    for a in accounts:
        for k in a.get("keys") or []:
            if _p(k): out[_p(k)] = a["id"]
    for a in accounts:
        if _p(a.get("id")): out[_p(a["id"])] = a["id"]
    return out

def join_account(keymap, value):
    """The account id a cell names (an id, another key of the account, or its name), or None."""
    return keymap.get(_p(value))

def join_stats(inbox, sources, st):
    """For each mapped source: how many of its rows name an account the account file holds (its id, case and spaces ignored; its name; or the
    account file's other key named in the stack's join_keys). {source: {rows, matched, column, plain}}. A source with rows and none matched is
    the silent failure this guards against: every account would read 'no data' while the run looked complete."""
    acc = sources.get("account") or {}
    if not acc.get("present"): return {}
    try: _, arows, _ = read_csv(inbox / acc["file"])
    except OSError: return {}
    col = lambda src, f: ((sources.get(src) or {}).get("fields", {}).get(f) or {}).get("column")
    idc, nmc = col("account", "id"), col("account", "name")
    gsc, gsa = col("gs_company", "gsid"), col("gs_company", "account_id")
    gs_of = {}      # account id -> its CS-platform ids (gs_company's gsid beside its account id)
    if gsc and (sources.get("gs_company") or {}).get("present"):
        try:
            for r in read_csv(inbox / sources["gs_company"]["file"])[1]:
                if (r.get(gsc) or "").strip(): gs_of.setdefault(_p(r.get(gsa)) if gsa else "", []).append(r.get(gsc))
        except OSError: pass
    def keymap(via=None, gs=False):
        return account_keys([{"id": (r.get(idc) if idc else None) or r.get(nmc) or "", "name": r.get(nmc) if nmc else None,
                              "keys": ([r.get(via)] if via else []) + (gs_of.get(_p(r.get(idc)) if idc else "", []) if gs else [])} for r in arows])
    out = {}
    for s, f in JOIN_FIELD.items():
        i = sources.get(s) or {}; c = col(s, f)
        if not i.get("present") or not c or i["file"].endswith(("/", ".json")): continue
        try: _, rs, _ = read_csv(inbox / i["file"])
        except OSError: continue
        via = (st.get("join_keys") or {}).get(s)
        km = keymap(via, gs=f == "company_gsid")
        if f == "company_gsid":
            for gl in gs_of.values():
                for g in gl: km.setdefault(_p(g), g)      # a CS-platform id is a key even when its account id is not on the account file
        vals = [r.get(c) for r in rs if (r.get(c) or "").strip()]
        if not vals: continue
        m = sum(1 for v in vals if join_account(km, v))
        ex_have = sorted({(r.get(c) or "").strip() for r in rs if (r.get(c) or "").strip()})[:3]
        ex_want = (sorted({g.strip() for gl in gs_of.values() for g in gl})[:3] if f == "company_gsid" and gs_of else
                   sorted({(r.get(via or idc or nmc) or "").strip() for r in arows if (r.get(via or idc or nmc) or "").strip()})[:3])
        out[s] = {"rows": len(vals), "matched": m, "column": c, "file": i["file"],
                  "plain": f"{i['file']}: 0 of {len(vals):,} rows matched an account. Its id column is {c!r} (values like {', '.join(ex_have)}); your accounts' "
                           f"{'CS-platform ids' if f == 'company_gsid' else 'ids'} look like {', '.join(ex_want) or 'not available'}. Map a column that holds those ids "
                           f"(or rerun python3 scripts/setup_stack.py --force, which looks for one)" if not m else
                           f"{i['file']}: {m:,} of {len(vals):,} rows matched an account"}
    return out

def cadence(inbox, tel):
    """How often the usage export refreshes: inferred by script from the spacing of its dates (median gap between distinct dates), the cadence the CSM
    set (config adoption.telemetry_cadence), and the max age that follows. The inferred cadence is only shown: it is used once the CSM confirms it."""
    cfg = _company() or {}; conf = str(((cfg.get("adoption") or {}).get("telemetry_cadence")) or "").strip().lower() or None
    inferred = None
    col = ((tel.get("fields") or {}).get("snapshot_date") or {}).get("column")
    if tel.get("present") and col:
        try: _, rows, _ = read_csv(inbox / tel["file"])
        except OSError: rows = []
        ds = sorted({d for d in (parse_date(r.get(col)) for r in rows) if d})
        inferred = cadence_of([(b - a).days for a, b in zip(ds, ds[1:])])
    days, basis = telemetry_max_age(cfg, inferred)
    shipped, _ = telemetry_max_age(cfg)
    out = {"inferred": inferred, "configured": conf if conf in CADENCE_DAYS else None, "max_age_days": days, "basis": basis}
    if inferred and not out["configured"] and days != shipped:
        # used now (a monthly export is never fresher than a month), and said, until the CSM confirms it
        out["confirm"] = (f"the usage export looks {inferred} (its dates are about {count_noun(CADENCE_DAYS[inferred], 'day')} apart): it is treated as {inferred} for now "
                          f"(stale only when older than {days} days). If that is right, confirm it: set adoption.telemetry_cadence to \"{inferred}\" "
                          f"(the set-up question about how often the usage export refreshes).")
    elif inferred and out["configured"] and CADENCE_DAYS[inferred] > CADENCE_DAYS[out["configured"]]:
        out["confirm"] = (f"the usage export looks {inferred} (its dates are about {count_noun(CADENCE_DAYS[inferred], 'day')} apart) but its cadence is set to {out['configured']}: "
                          f"a snapshot older than {days} days is stale. If it is {inferred}, set adoption.telemetry_cadence to \"{inferred}\".")
    return out

SOURCE_WORDS = {"account": "customer list", "contact": "contacts export", "subscription": "products-owned export", "opportunity": "deals export",
                "gs_company": "CS-platform company export", "gs_cta": "tasks export", "gs_timeline": "timeline or notes export", "gs_plan": "success-plan export",
                "telemetry": "usage export", "feature": "feature-usage export", "case": "ticket export", "call": "call notes or transcripts", "web": "saved public profiles",
                "brief": "weekly brief", "invoice": "invoice export"}
FIELD_WORDS = {"in_use": "an in-use flag", "email": "an email address column", "call_id": "a call id column", "activated": "a live count", "active_30d": "an active count", "active_7d": "a 7-day active count", "licensed": "a licensed count",
               "snapshot_date": "a date on each reading", "last_touch": "a last-contact date", "last_activity": "a last-activity date", "nps": "an NPS score",
               "created": "a created date", "closed": "a closed date", "subject": "a subject", "contract_start": "a contract start date", "renewal_date": "a renewal date",
               "arr": "a revenue (ARR) column", "usage_volume": "a usage volume column", "usage_commit": "an allowance or commit column", "account_id": "an account column",
               "company_gsid": "an account column", "id": "an id column", "email": "an email column", "status": "a status column", "priority": "a priority column",
               "seasonality": "a seasonality note", "trained_admins": "a trained-admin count", "health_score": "a health score", "lifecycle_stage": "a lifecycle stage",
               "industry": "an industry column", "profile": "a saved profile", "due_date": "a due date", "paid_date": "a paid date", "email_bounced": "a bounced-email flag"}

def plain_field(k):
    """'gs_company.last_touch' -> 'a last-contact date in the CS-platform company export': what a CSM reads instead of an internal field name."""
    src, _, f = str(k).partition(".")
    return f"{FIELD_WORDS.get(f, 'a ' + f.replace('_', ' ') + ' column')} in the {SOURCE_WORDS.get(src, src.replace('_', ' '))}" if f else str(k)

AREA = {"adoption-monitor": "usage and adoption checks", "risk-sentinel": "risk checks", "expansion-scout": "growth checks"}

def not_assessed_summary(p, limit=4):
    """The checks that cannot run, grouped in plain words for a person (start.py): per area, how many, and the one or two things to add that would
    turn on the most. Triggers not built yet are left out (they are not about the CSM's data); codes and field names stay in capabilities.md."""
    groups = {}
    for u in p.get("use_cases") or []:
        if u.get("status") != "inactive" or u.get("not_built"): continue
        g = groups.setdefault(AREA.get(u.get("agent"), "other checks"), {"n": 0, "need": {}})
        g["n"] += 1
        for m in u.get("missing_required") or []: g["need"][m] = g["need"].get(m, 0) + 1
    out = []
    for area, g in sorted(groups.items(), key=lambda x: -x[1]["n"]):
        top = sorted(g["need"].items(), key=lambda x: (-x[1], x[0]))[:2]
        out.append(f"  - {area}: {g['n']} not assessed" + (f"; adding {' or '.join(plain_field(k) for k, _ in top)} would turn on the most" if top else ""))
    return out[:limit] + ([f"  - and {count_noun(len(out) - limit, 'more group')}"] if len(out) > limit else [])

NUMBER_FIELDS = {"arr", "licensed", "activated", "active_30d", "active_7d", "usage_volume", "usage_commit", "amount", "quantity", "employees"}

def plain_lines(p):
    """What runs and what does not, in plain words: the lines connect step 6 tells the CSM."""
    s = p["summary"]; out = [f"With these exports the agents run {s['active']} {'use case' if s['active'] == 1 else 'use cases'} in full, {s['degraded']} with limits, and cannot run {s['inactive']}."]
    for n in p.get("prepared") or []: out.append(f"  built from your files: {n}")
    for sh in p.get("shared_columns") or []:
        out.append(f"  WARNING: column \"{sh['column']}\" in {p['sources'][sh['source']]['file']} would feed two measures ({FIELD_WORDS.get(sh['kept'], sh['kept'])} and "
                   f"{FIELD_WORDS.get(sh['dropped'], sh['dropped'])}); it is used for the first only. "
                   f"If it really means both, list it under \"shared_columns_ok\" in the stack file.")
    for oa in p.get("one_active_count") or []:
        lic = ((p["sources"].get("telemetry") or {}).get("fields", {}).get("licensed") or {}).get("column")
        out.append(f"  one active count: column \"{oa['column']}\" in {oa['file']} says how many are in active use. Its share is worked out against the licensed count"
                   + (f" (\"{lic}\")" if lic else "") + ". How many are set up at all (the live share) is not assessed: the export has no separate count for it. "
                   "Reading one column as both would make every account look 100% active, so it is never done.")
    for k, why in (p.get("unreadable_dates") or {}).items():
        if k.endswith((".snapshot_date", ".created", ".date", ".as_of")) or "dates not readable" in why:
            out.append(f"  not assessed: {k} ({why}); save the column as a date (2026-11-23), a month (2026-11) or a timestamp")
        elif "not numbers" in why: out.append(f"  not assessed: {k}: {why}; save the column as plain numbers (96000)")
    out = list(dict.fromkeys(out))
    cad = p.get("telemetry_cadence") or {}
    if cad.get("confirm"): out.append(f"  to confirm: {cad['confirm']}")
    for k, v in (p.get("derived") or {}).items(): out.append(f"  filled in: {k} {v}")
    for u in p["use_cases"]:
        if u["status"] == "inactive":
            out.append(f"  not assessed: {u['id']} {u['name']}: " + ("trigger not built yet" if u.get("not_built") else u.get("why") or f"missing {', '.join(plain_field(x) for x in u['missing_required'])}"))
    for u in p["use_cases"]:
        if u["status"] == "degraded" and u.get("fallback"): out.append(f"  with limits: {u['id']} {u['name']}: {u['fallback']}")
    return out

UNIT_ONLY = {"A-01", "A-02", "A-03", "A-05", "A-09", "R-06"}      # the checks that compare units in use with units bought
def _volume_only():
    """True when set-up said value is shown by a usage volume alone (company.json usage.value_basis), so unit counts are not the thing to measure."""
    try:
        import common
        return ((common.company().get("usage") or {}).get("value_basis")) == "volume"
    except Exception:
        return False

def to_markdown(p, checks=None):
    out = [f"# What the system can do with `{p['inbox']}`", "", f"Toolset (stack): **{p.get('stack_label', 'default')}** (`config/stacks/{p.get('stack', 'salesforce-gainsight')}.json`).", "",
           f"Use cases: **{p['summary']['active']} active**, **{p['summary']['degraded']} degraded**, **{p['summary']['inactive']} inactive**.", "",
           "## Sources", "", "| Source | Your tool and file | Found | Rows | Missing fields |", "|---|---|---|---|---|"]
    for s, i in p["sources"].items():
        miss = ", ".join(f for f, v in i["fields"].items() if not v["present"] and v.get("need") != "write_target") or "none"
        # a source that is not there is named in plain words, never by the shipped default file of another toolset ('salesforce/opportunities.csv')
        where = f"{i.get('system') or SOURCE_WORDS.get(s, s)}: `{i['file']}`" if i["present"] else f"not in your exports ({SOURCE_WORDS.get(s, s)})"
        out.append(f"| {s} | {where} | {'yes' if i['present'] else 'no'} | {i['rows']} | {miss if i['present'] else 'whole source'} |")
    if p["derived"]:
        out += ["", "## Filled in by derivation (flagged in every output that uses them)", ""] + [f"- `{k}`: {v}" for k, v in p["derived"].items()]
    for status, title in (("inactive", "Not assessed"), ("degraded", "Running with limits"), ("active", "Running in full")):
        rows = [c for c in p["use_cases"] if c["status"] == status]
        if not rows: continue
        out += ["", f"## {title} ({len(rows)})", ""]
        for c in rows:
            line = f"- **{c['id']}** {c['name']} ({c['agent']})"
            if c.get("not_built"): line += ". Trigger not built yet"
            elif c.get("why") and "not readable" in c["why"]: line += f". Not assessed: {c['why']}"
            elif c["missing_required"]:
                line += (". Not applicable to a company priced by usage volume (no unit counts to compare); " if c["id"] in UNIT_ONLY and _volume_only() else ". ") + f"Missing: {', '.join(c['missing_required'])}"
            if c["using_derived"]: line += f". Derived: {', '.join(c['using_derived'])}"
            if c["missing_optional"]: line += f". Weaker without: {', '.join(c['missing_optional'])}"
            if c["fallback"]: line += f". Fallback: {c['fallback']}"
            out.append(line)
    if p["unmapped_headers"]:
        out += ["", "## Columns nobody recognised", "", "Map any that matter by adding an alias in `config/data_contract.json`.", ""]
        out += [f"- `{f}`: {', '.join(h)}" for f, h in p["unmapped_headers"].items()]
    if checks:
        out += ["", "## Data checks", "", "Found when the exports were read today; the full list is in `state/data_checks.json`.", ""]
        out += [f"- {c['text']} (fix in: {c['fix_in']})" for c in checks]
    return "\n".join(out) + "\n"

if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    inbox = (ROOT / args[0]).resolve() if args else default_inbox()      # no folder given: the one recorded at set-up
    note = use_setup_preview(inbox)      # stage d of set-up: the CSM's words, not the demo's
    if note: print(note)
    p = profile(inbox, sys.argv[sys.argv.index("--stack") + 1] if "--stack" in sys.argv else None)
    tag = "" if inbox.name == "inbox" else f".{inbox.name}"
    (ROOT / "state").mkdir(exist_ok=True)
    (ROOT / f"state/capabilities{tag}.json").write_text(json.dumps(p, indent=1) + "\n", encoding="utf-8")
    (ROOT / f"state/capabilities{tag}.md").write_text(to_markdown(p), encoding="utf-8")
    (ROOT / f"state/unmapped_headers{tag}.json").write_text(json.dumps(p["unmapped_headers"], indent=1) + "\n", encoding="utf-8")
    for i in p["sources"].values():
        for n in i.get("read_notes", []): print(n)
    print(f"{p['inbox']} [{p['stack']}]: {p['summary']}  blockers: {p['blockers'] or 'none'}")
    print("\n".join(plain_lines(p)))
