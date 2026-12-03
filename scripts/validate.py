#!/usr/bin/env python3
"""Check signal files before anything downstream trusts them.

Usage: python3 scripts/validate.py [--require-model] <file.jsonl> [more files]
  --require-model  every reviewed row must carry "model" (WI-14); the daily scan stamps it with scripts/models.py first
Exits 1 and lists every problem if any line is invalid. No dependencies.
"""
import json, re, sys
from pathlib import Path
from common import ROOT, contract as _contract
from common import plural as count_noun

REQUIRED = ["signal_id", "account_id", "segment", "agent", "trigger_id", "severity", "summary", "evidence", "confidence", "status"]
SEVERITY = {"info", "low", "medium", "high"}
STATUS = {"candidate", "confirmed", "downgraded", "dismissed"}

def RUN_DATE():
    """The run date (the pinned or computed 'as of' date), as text; '' when it cannot be read, in which case no date is judged late."""
    try:
        from common import today
        return today().isoformat()
    except Exception: return ""

PLACEHOLDER = re.compile(r"\bNone\s*%|\(None\b|\bn/a\s+of\b|\bof\s+n/a\b|\bn/a\s*%|\bnan\s*%|\bNone\s+(points|licensed|of\s+\d)")

def check(sig, known_accounts, known_triggers):
    errs = []
    for k in REQUIRED:
        if k not in sig: errs.append(f"missing field '{k}'")
    if errs: return errs
    if sig["account_id"] not in known_accounts: errs.append(f"unknown account_id {sig['account_id']}")
    tid = sig["trigger_id"]
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]*", str(sig["signal_id"])): errs.append(f"signal_id {sig['signal_id']!r} is not slug-safe (letters, digits, dot, underscore, colon, hyphen; no spaces)")
    if tid not in known_triggers and not re.fullmatch(r"[A-Z]-(00|TREND|BAND)|X-(NEW|INJECTION|NOTE|REVIEW)|T-0[1-9]|W-0[1-6]|Q-(0[1-9]|1[0-7])", tid): errs.append(f"unknown trigger_id {tid}")
    if sig["severity"] not in SEVERITY: errs.append(f"severity must be one of {sorted(SEVERITY)}")
    if sig["status"] not in STATUS: errs.append(f"status must be one of {sorted(STATUS)}")
    if sig["segment"] not in ("white_glove", "scale"): errs.append("segment must be white_glove or scale")
    if sig["confidence"] not in (0.5, 0.75, 1.0): errs.append("confidence must be 0.5, 0.75 or 1.0")
    ev = sig["evidence"]
    if not isinstance(ev, list) or not ev: errs.append("no evidence: a signal without evidence is not allowed")
    else:
        for i, e in enumerate(ev):
            for k in ("source", "date", "quote"):
                if not e.get(k): errs.append(f"evidence[{i}] missing '{k}'")
            d = str(e.get("date") or "")
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", d) and d > RUN_DATE(): errs.append(f"evidence[{i}] date {d} is after the run date {RUN_DATE()}: an evidence date is the record's own date or \"not available\", never a future date")
            if len(str(e.get("quote", "")).split()) > 40: errs.append(f"evidence[{i}] quote is over 40 words")
    # a missing value printed inside a sentence ("active n/a of 180 licensed (None%)"): a script wrote a placeholder where it should say "not available"
    for where, text in [("summary", sig.get("summary"))] + [(f"evidence[{i}] quote", e.get("quote")) for i, e in enumerate(ev if isinstance(ev, list) else []) if isinstance(e, dict)]:
        hit = PLACEHOLDER.search(str(text or ""))
        if hit: errs.append(f"{where} prints a missing value inside a sentence ({hit.group(0)!r}): write \"not available\" or leave the measure out")
    # Optional fields. "for" and "shadow" belong to the trend script's shadow candidates (docs/HISTORY.md section 5).
    if "for" in sig and sig["for"] not in ("adoption", "risk", "expansion"): errs.append("'for' must be adoption, risk or expansion")
    if "shadow" in sig and not isinstance(sig["shadow"], bool): errs.append("'shadow' must be true or false")
    if re.fullmatch(r"T-0[1-9]", tid) and sum(1 for e in ev if isinstance(e, dict) and e.get("date")) < 2:   # a trend rests on two dated points
        errs.append("a T- signal needs at least two dated evidence entries")
    # A win (docs/WINS.md): "kind": "win"; two dated points, except W-04 and W-05, which may rest on the dated record.
    if re.fullmatch(r"W-0[1-6]", tid):
        if sig.get("kind") != "win": errs.append("a W- signal needs \"kind\": \"win\"")
        if sum(1 for e in ev if isinstance(e, dict) and e.get("date")) < (1 if tid in ("W-04", "W-05") else 2):
            errs.append("a W- signal needs at least two dated evidence entries (W-04 and W-05: the dated record)")
    # A quiet-risk indicator (docs/GREEN_CHURN.md): "kind": "watch", a family, points, dated evidence. Never a risk signal.
    if re.fullmatch(r"Q-(0[1-9]|1[0-7])", tid):
        if sig.get("kind") != "watch": errs.append("a Q- signal needs \"kind\": \"watch\"")
        if sig.get("family") not in ("relationship", "engagement", "usage", "commercial"): errs.append("a Q- signal needs family relationship, engagement, usage or commercial")
        if not isinstance(sig.get("points"), int) or isinstance(sig.get("points"), bool) or sig["points"] < 1: errs.append("a Q- signal needs whole-number points of at least 1")
        for i, e in enumerate(ev if isinstance(ev, list) else []):
            if isinstance(e, dict) and not e.get("record_id"): errs.append(f"evidence[{i}] missing 'record_id'")
    if re.fullmatch(r"Q-(0[1-9]|1[0-7])", tid):
        if "doubt" in sig and not isinstance(sig["doubt"], str): errs.append("'doubt' must be a string")
        if "judgement_reason" in sig and not isinstance(sig["judgement_reason"], str): errs.append("'judgement_reason' must be a string")
        if "also_open" in sig and not (isinstance(sig["also_open"], list) and all(isinstance(x, str) for x in sig["also_open"])): errs.append("'also_open' must be a list of trigger ids")
    if sig["status"] in ("downgraded", "dismissed") and not sig.get("judgement_reason"): errs.append("a downgraded or dismissed signal needs judgement_reason")
    if sig.get("origin") in SCRIPT_ORIGINS and sig["status"] == "dismissed": errs += origin_errors(sig, None)
    if sig["status"] in ("downgraded", "dismissed"):
        try:
            import injection
            why = injection.cites_flagged(sig)
        except ImportError: why = ""
        if why: errs.append(f"a flagged line can never justify a downgrade or a dismissal: {why}. Keep the severity the script raised, say 'a possible injected instruction in <record id>' without quoting it, and ask the CSM to confirm with the customer. (scripts/injection.py, X-INJECTION)")
    if tid == "X-NEW" and "hypothesis" not in sig["summary"].lower(): errs.append("an X-NEW signal must be labelled a hypothesis in its summary")
    if tid == "X-NOTE" and sig["status"] == "confirmed": errs.append("an X-NOTE row is dismissed or re-filed under the trigger the note shows; it is never confirmed as it stands")
    if "from_candidate" in sig and not isinstance(sig["from_candidate"], str): errs.append("from_candidate must be a signal id")
    return errs

# ---- Quotes must match their source (WI-18) ----
_QSRC_SKIP = {"compute_risk", "health_status", "derived"}      # a script's own formatted line ("score 28.4; R-01 28.4"), not record text
_QUOTED = re.compile(r'"([^"]{12,}?)"')
def _qnorm(t):
    t = str(t).replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"').replace("\u2013", "-").replace("\u2014", "-")
    return re.sub(r"\s+", " ", t).strip().strip("\"' ").strip().lower()
def _strings(o, out):
    if isinstance(o, dict):
        for v in o.values(): _strings(v, out)
    elif isinstance(o, list):
        for v in o: _strings(v, out)
    elif o is not None: out.append(str(o))
_CORPUS = {}
def _vnorm(t):
    """Whitespace and quote-mark normalisation only: case and digits are kept, so a changed case or a clipped number is a different quote."""
    t = str(t).replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"').replace("\u2013", "-").replace("\u2014", "-")
    return re.sub(r"\s+", " ", t).strip().strip("\"' ").strip()
def _json_or_none(p):
    try: return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError): return None
def record_corpus(account_id, exclude=None):
    """Text of everything the pack holds on one account that a quote may come from (record, metrics, transcripts, the script's candidate
    rows, other signal and state files naming the account), never the file being validated, whitespace and quote marks normalised.
    None when the account has no record; "!unreadable" when the record or its metrics file is not valid JSON."""
    key = (account_id, str(exclude)); rec = ROOT / "data/accounts" / f"{account_id}.json"
    if key in _CORPUS: return _CORPUS[key]
    if not rec.is_file(): _CORPUS[key] = None; return None
    r = _json_or_none(rec); mf = ROOT / "data/metrics" / f"{account_id}.json"
    m = _json_or_none(mf) if mf.is_file() else {}
    if not isinstance(r, dict) or m is None: _CORPUS[key] = "!unreadable"; return "!unreadable"
    out = []; _strings(r, out); _strings(m, out)
    for c in r.get("calls") or []:
        t = ROOT / str(c.get("transcript") or "x")
        if t.is_file(): out.append(t.read_text(encoding="utf-8", errors="replace"))
    for p in sorted(list((ROOT / "signals").glob("*/*.jsonl")) + list((ROOT / "state").glob("**/*.json"))):
        if exclude is not None and p.resolve() == Path(exclude).resolve(): continue
        try: txt = p.read_text(encoding="utf-8")
        except (OSError, ValueError): continue
        if account_id not in txt: continue
        for ln in (txt.splitlines() if p.suffix == ".jsonl" else [txt]):
            if account_id not in ln: continue
            try: _strings(json.loads(ln), out)
            except ValueError: pass
    _CORPUS[key] = _vnorm("\n".join(out)); return _CORPUS[key]

def _in_corpus(frag, corp):
    """The fragment appears in the record whole words only (no clipped start or end) and in the same case."""
    f = _vnorm(frag)
    return bool(f) and re.search(r"(?<![\w])" + re.escape(f) + r"(?![\w])", corp) is not None

def quote_errors(sig, exclude=None):
    """A quote a CSM may repeat to a customer must be the record's own words: every evidence quote, and every quoted string of three or
    more words in the summary, judgement_reason, doubt and uncertainty, must appear verbatim in what the pack holds on the account
    (whitespace and quote-mark differences ignored; case, digits and word edges must match), "..." allowed between verbatim fragments.
    Checked whether or not the signal has evidence; an account with no record cannot have a quote checked, which is an error."""
    if str(sig.get("agent") or "").endswith("-script"): return []      # a script's own rows (quiet-script) are formatted lines, not an analyst's quotes
    def frags(q): return [f for f in re.split(r"\.\.\.|\u2026", str(q)) if _vnorm(f)]
    ev = sig.get("evidence"); evq = [(i, e) for i, e in enumerate(ev if isinstance(ev, list) else []) if isinstance(e, dict) and str(e.get("source", "")).split(":")[0] not in _QSRC_SKIP]
    phrases = []
    for field in ("summary", "judgement_reason", "doubt", "uncertainty"):
        text = str(sig.get(field) or "").replace("\u201c", '"').replace("\u201d", '"')
        for m in _QUOTED.finditer(text):
            if len(m.group(1).split()) >= 3 and (field, m.group(1)) not in phrases: phrases.append((field, m.group(1)))
    if not any(frags(e.get("quote", "")) for _, e in evq) and not phrases: return []
    corp = record_corpus(sig.get("account_id"), exclude)
    if corp is None: return [f"account {sig.get('account_id')} has no record in data/accounts, so its quotes cannot be checked against the source"]
    if corp == "!unreadable": return [f"the record or metrics file of {sig.get('account_id')} is not valid JSON, so its quotes cannot be checked: re-run ingest.py and compute_metrics.py"]
    errs = []
    for i, e in evq:
        for f in frags(e.get("quote", "")):
            if not _in_corpus(f, corp): errs.append(f"evidence[{i}] quote {str(e.get('quote'))[:80]!r} is not verbatim in the record (same words, case and numbers): quote the record's own words (use \"...\" between verbatim pieces) or write \"not available\""); break
    for field, q in phrases:
        for f in frags(q):
            if not _in_corpus(f, corp): errs.append(f"{field} quotes {q[:80]!r}, which is not verbatim in the record: copy the customer's or the record's own words, never reword inside quote marks"); break
    return errs

def season_errors(sig):
    """A dismissal on seasonality stands only if the level really did change around the stated season: when the account's trend file
    holds the same window a year earlier and the activation level did not fall then, the note is not borne out by the record (WI-18).
    Nothing is judged when the trend file or that window is not available (the dismissal then needs its doubt recorded by the analyst)."""
    if sig.get("status") != "dismissed" or not re.search(r"season", str(sig.get("judgement_reason") or ""), re.I): return []
    tf = ROOT / "data/trends" / f"{sig.get('account_id')}.json"
    if not tf.is_file(): return []
    try: ly = (((json.loads(tf.read_text(encoding="utf-8")).get("series") or {}).get("activation_pct") or {}).get("same_window_last_year") or {})
    except ValueError: return []
    if ly.get("status") != "available": return []
    ch = ly.get("change")
    if not isinstance(ch, (int, float)) or isinstance(ch, bool): return []
    flat = ((_json_or_none(ROOT / "config/history.json") or {}).get("trend") or {}).get("flat_within", 2.0)
    if ch <= -flat: return []      # the level fell in that window last year: the note is borne out
    return [f"a seasonality dismissal needs the level to have changed around the season, but the record shows it did not fall in the same window a year earlier ({ly.get('sentence', 'see data/trends')}): keep the signal open, or record the doubt"]

_EXPORT_OBJ = re.compile(r"\bexport(?:ing)?\s+(?:their|our|its|the|all)?\s*((?:[\w'-]+\s+){0,3}?data)\b", re.I)
def customer_words_errors(sig):
    """An R-10 summary names the data the customer wants to export in the customer's own words: the phrase before 'data' must be in an
    evidence quote ('job and seat data' stays 'job and seat data', never 'seat inventory data')."""
    if sig.get("trigger_id") != "R-10": return []
    m = _EXPORT_OBJ.search(str(sig.get("summary") or ""))
    quotes = _qnorm(" ".join(str(e.get("quote", "")) for e in sig.get("evidence") or [] if isinstance(e, dict)))
    if m and _qnorm(m.group(1)) not in quotes:
        return [f"R-10 summary says the customer wants to export {m.group(1)!r}, which is not their own wording in any evidence quote: keep the customer's words"]
    return []

NUMS = lambda t: set(re.findall(r"\d+(?:\.\d+)?", t))

# ---- An analyst's rewrite of the script's summary (docs/AGENT_CONTRACTS.md, "Rewriting the summary") ----
REWRITE_AGENTS = {"adoption-monitor", "risk-sentinel", "expansion-scout"}
MAX_REWRITE_WORDS = 60
_MON = r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?"
_FULL = r"january|february|march|april|june|july|august|september|october|november|december"
MONTHS = re.compile(rf"\b({_FULL})\b|\b({_MON})\b(?=\s+\d)|(?<=\d)\s+\b({_MON})\b", re.I)      # a full name always counts; "may" and the short forms only beside a digit
# Each pattern is a kind of promise or fact a summary may never introduce. The names are the reasons printed.
FORBIDDEN_IN_REWRITE = [
    ("a link", re.compile(r"https?://|www\.|\b[a-z0-9-]+\.(?:com|org|net|io|co|ai|app|dev|example)\b", re.I)),
    ("an email address", re.compile(r"[\w.+'-]+@[\w-]+\.[\w.-]+")),
    ("a price or discount", re.compile(r"[$€£]\s*\d|\b\d[\d,.]*\s*(?:usd|eur|gbp|dollars?|euros?|pounds?)\b|\b(?:price|prices|pricing|discount\w*|rebate\w*|free (?:month|year|upgrade|trial)|cheaper|waive\w*|credit note)\b", re.I)),
    ("a contract term", re.compile(r"\b(?:contract terms?|term length|multi-year|(?:one|two|three|1|2|3)[- ]year (?:term|deal|contract)|auto-?renew\w*|notice period|termination (?:clause|right|fee)|early termination|renewal terms?|extend(?:ed|ing)? the contract)\b", re.I)),
    ("a roadmap date", re.compile(r"\broad ?map\b|\b(?:will|going to|plans? to|expected to) (?:ship|launch|release|be (?:released|available|delivered))\b|\b(?:release|launch|ship) date\b|\bcoming (?:soon|in q\d|next (?:quarter|month|year))\b|\bavailable (?:from|by|in) q\d\b", re.I)),
    ("a legal position", re.compile(r"\b(?:legal(?:ly)?|liab\w+|indemn\w+|lawsuit|sue|sued|breach of (?:contract|terms)|in breach|entitled to|obliged to|not obliged|contractually|regulator\w*|gdpr|compliant|non-?complian\w+|violat\w+)\b", re.I)),
]

def _months(t): return {next(g for g in m.groups() if g).lower()[:3] for m in MONTHS.finditer(t)}

def rewrite_errors(sig, cand):
    """Errors in an analyst row whose summary differs from the script's candidate sentence. Empty when the summary is unchanged
    (script_summary is then left out) or the row is not an analyst's. The rules: script_summary keeps the script's sentence; at most
    60 words; every number, date and month name is already in the script's sentence or an evidence quote; nothing that reads as a link,
    email address, price, discount, contract term, roadmap date or legal position; nothing scripts/injection.py flags."""
    if not cand or sig.get("agent") not in REWRITE_AGENTS: return []
    script, new = str(cand.get("summary", "")), str(sig.get("summary", ""))
    have = sig.get("script_summary")
    ours = {script, cand.get("summary_before_presettle")} - {None}      # presettle may reword a script sentence (A-09 above licence) before the analyst reads it; either is the script's own
    if new == script:
        return ["script_summary must be left out when the summary is the script's own sentence"] if have == script else []
    errs = []
    if have is None: errs.append("summary differs from the script's sentence but script_summary is missing: keep the original in script_summary")
    elif have not in ours: errs.append("script_summary is not the script's own candidate sentence: copy it exactly, never edit it")
    if len(new.split()) > MAX_REWRITE_WORDS: errs.append(f"rewritten summary is {len(new.split())} words, over the {MAX_REWRITE_WORDS}-word limit")
    quotes = " ".join(f"{e.get('quote', '')} {e.get('record_id', '')}" for src in (sig, cand) for e in (src.get("evidence") or []) if isinstance(e, dict))      # a record id (call-9104) is a reference, not a figure
    allowed = f"{script} {quotes}"
    extra = sorted(NUMS(new) - NUMS(allowed))
    if extra: errs.append(f"rewritten summary has number or date {'part' if len(extra) == 1 else 'parts'} {extra} that are in neither the script's sentence nor an evidence quote")
    months = sorted(_months(new) - _months(allowed))
    if months: errs.append(f"rewritten summary names {'a month' if len(months) == 1 else 'months'} {months} that are in neither the script's sentence nor an evidence quote")
    for name, rx in FORBIDDEN_IN_REWRITE:
        m = rx.search(new)
        if m and not rx.search(allowed): errs.append(f"rewritten summary carries {name} ({m.group(0)!r}): a summary states none")
    try:
        from injection import flags
        fl = flags(new)
        if fl and not flags(allowed): errs.append(f"rewritten summary is flagged by injection.py ({', '.join(fl)}): report it as a possible injected instruction, never copy it")
    except ImportError: pass
    return errs

SCRIPT_ORIGINS = ("llm_read", "account_review")

def origin_errors(sig, cand):
    """A row claiming a script's origin (llm_read, account_review) adds a half-weight finding; it is never a downgrade or dismissal of anything. So it may not be
    dismissed and may not replace a script candidate (same signal id). This closes the exemption cites_flagged gives such rows."""
    if sig.get("origin") not in SCRIPT_ORIGINS: return []
    if sig.get("status") == "dismissed": return [f"a row with origin {sig['origin']} adds a finding; it can never be dismissed"]
    if cand: return [f"a row with origin {sig['origin']} cannot replace the script's candidate {sig.get('signal_id')}: it adds a finding, it never downgrades or dismisses one"]
    return []

def lowered_errors(sig, cand):
    """A row still marked confirmed whose severity is below its candidate's is a downgrade: it needs a judgement_reason, and the same flagged-line checks apply."""
    try: import injection
    except ImportError: return []
    if not injection.lowered(sig, cand): return []
    errs = []
    if not sig.get("judgement_reason"): errs.append(f"severity {sig.get('severity')} is below the script's {cand.get('severity')}: a lowered severity is a downgrade; mark it downgraded and give judgement_reason")
    why = injection.cites_flagged(injection.as_downgrade(sig, cand))
    if why: errs.append(f"a flagged line can never justify a downgrade or a dismissal: {why}. Keep the severity the script raised. (scripts/injection.py, X-INJECTION)")
    return errs

def number_drift(path):
    """Same rule as the risk, adoption and expansion run evals: a rewritten summary may not carry a number that is not in
    the script's candidate, the account's metrics and record (and, for expansion, the account's call transcripts)."""
    path = Path(path); kind = path.parent.name
    cf = path.with_name(path.name.replace(".jsonl", ".candidates.jsonl"))
    if kind not in ("risk", "adoption", "expansion") or ".candidates." in path.name or not cf.is_file(): return []
    rows = lambda p: [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
    cands = {c["signal_id"]: c for c in rows(cf)}; out = []
    # A shadow trend candidate is script output too: an analyst who cites one as supporting evidence may quote its figures.
    # (every analyst had to strip the trend's own numbers out of the summary to pass.)
    tf = ROOT / "signals/trend" / cf.name
    trend = {}
    for t in (rows(tf) if tf.is_file() else []): trend[t["account_id"]] = trend.get(t["account_id"], "") + json.dumps(t)
    for s in rows(path):
        i = s.get("signal_id")
        if i not in cands: continue
        a = cands[i]["account_id"]; mf, af = ROOT / "data/metrics" / f"{a}.json", ROOT / "data/accounts" / f"{a}.json"
        if not (mf.is_file() and af.is_file()): continue
        if kind == "expansion":
            rec = json.loads(af.read_text(encoding="utf-8"))
            calls = "".join((ROOT / c["transcript"]).read_text(encoding="utf-8") for c in rec.get("calls") or [] if (ROOT / c["transcript"]).is_file())
            ok = NUMS(json.dumps(cands[i]) + mf.read_text(encoding="utf-8") + json.dumps(rec) + calls + trend.get(a, ""))
        else:
            ok = NUMS("".join(json.dumps(c) for c in cands.values() if c["account_id"] == a) + mf.read_text(encoding="utf-8") + af.read_text(encoding="utf-8") + trend.get(a, ""))
        extra = sorted(NUMS(str(s.get("summary", ""))) - ok)
        if extra: out.append((i, extra))
    return out

# ---- The model that wrote a reviewed row (WI-14, same data, same answer; config/models.json, scripts/models.py) ----
REQUIRE_MODEL = False      # --require-model: every reviewed row must carry "model" (the daily scan stamps it first); stored demo rows have none

def model_errors(sig, path=""):
    """An optional "model" must be the pinned model of the role that decided the row ("script" for a row a script settled). With
    --require-model a reviewed row (not a candidate, not in a candidates file) without one is refused."""
    if ".candidates." in str(path) or sig.get("status") == "candidate": return []
    if "model" not in sig:
        return ["missing field 'model': run python3 scripts/models.py stamp on this file (the model is recorded by script, never by the agent)"] if REQUIRE_MODEL else []
    try: import models
    except ImportError: return ["scripts/models.py could not be loaded, so the model on this row cannot be checked: the row is refused"]
    m = sig["model"]
    if not isinstance(m, str) or not m: return ["'model' must be a model name"]
    if m == "script": return [] if sig.get("settled_by") == "script" else ["'model' is \"script\" but no script settled this row"]
    role = models.deciding_role(sig); pinned = models.role_model(role)
    if pinned is None: return [f"role {role!r} has no model in config/models.json: a row from an unpinned role is refused"]
    if m != pinned: return [f"model {m!r} is not the model {role} is pinned to ({pinned}, config/models.json): same data must get the same reader; rerun the role on its pinned model"]
    return []

_CANDS = {}

def main(paths):
    contract = _contract()
    triggers = {u["id"] for u in contract["use_cases"]}
    accounts = {p.stem for p in (ROOT / "data/accounts").glob("*.json")}
    bad = 0
    for path in paths:
        if not Path(path).is_file():
            near = sorted(p.name for p in Path(path).parent.glob("*.jsonl"))[:3] if Path(path).parent.is_dir() else []
            print(f"not found: {path}" + (f" (files there: {', '.join(near)})" if near else "")); return 1
        for n, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip(): continue
            try: sig = json.loads(line)
            except ValueError as e: print(f"{path}:{n}: not JSON ({e})"); bad += 1; continue
            for err in check(sig, accounts, triggers): print(f"{path}:{n}: {err}"); bad += 1
            for err in model_errors(sig, path): print(f"{path}:{n}: {err}"); bad += 1
            for err in customer_words_errors(sig): print(f"{path}:{n}: {err}"); bad += 1
            for err in season_errors(sig): print(f"{path}:{n}: {err}"); bad += 1
            for err in ([] if ".candidates." in str(path) else quote_errors(sig, path)): print(f"{path}:{n}: {err}"); bad += 1
            cfp = Path(path).with_name(Path(path).name.replace(".jsonl", ".candidates.jsonl"))
            if ".candidates." not in str(path) and cfp.is_file() and Path(path).parent.name in ("risk", "adoption", "expansion"):
                if cfp not in _CANDS: _CANDS[cfp] = {json.loads(l)["signal_id"]: json.loads(l) for l in cfp.read_text(encoding="utf-8").splitlines() if l.strip()}
                for err in rewrite_errors(sig, _CANDS[cfp].get(sig.get("signal_id"))): print(f"{path}:{n}: {err}"); bad += 1
                for err in lowered_errors(sig, _CANDS[cfp].get(sig.get("signal_id"))): print(f"{path}:{n}: {err}"); bad += 1
                for err in origin_errors(sig, _CANDS[cfp].get(sig.get("signal_id"))): print(f"{path}:{n}: {err}"); bad += 1
            fc = sig.get("from_candidate"); cf = Path(path).with_name(Path(path).name.replace(".jsonl", ".candidates.jsonl"))
            if fc and ".candidates." not in str(path) and cf.is_file():       # a re-filed row must name a note-review candidate of the same account
                src = {json.loads(l)["signal_id"]: json.loads(l) for l in cf.read_text(encoding="utf-8").splitlines() if l.strip()}.get(fc)
                if not src or src["trigger_id"] != "X-NOTE" or src["account_id"] != sig.get("account_id"):
                    print(f"{path}:{n}: from_candidate {fc} is not an X-NOTE candidate of this account"); bad += 1
                elif "scores" in sig:
                    print(f"{path}:{n}: a row re-filed from an X-NOTE candidate must not carry a 'scores' field (the note row's \"scores\": false belongs to the note, not to the trigger it shows); remove it so the trigger scores"); bad += 1
        for i, extra in number_drift(path):
            print(f"{path}: {i}: summary has {count_noun(len(extra), 'number')} {extra} absent from the script's output and the account's data"); bad += 1
    print("valid" if not bad else f"{count_noun(bad, 'problem')}")
    return 1 if bad else 0

if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--require-model"]; REQUIRE_MODEL = len(args) != len(sys.argv) - 1
    if not args: sys.exit("usage: validate.py [--require-model] <file.jsonl> ...")
    sys.exit(main(args))
