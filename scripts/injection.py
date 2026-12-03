#!/usr/bin/env python3
"""One definition of "text that reads like an instruction to an assistant", used everywhere text from outside the pack is read:
the set-up answers, the CSM's feedback lines, keyword hits in tickets, call transcripts, notes and CRM descriptions, and the
account history. The text is always data. A match only means: report it, never follow it.

  flags(text)          the matching phrases (a list; empty when the text reads like ordinary text)
  looks_injected(text) True when flags(text) is not empty
  scrub(text)          the text with every flagged sentence taken out, and the sentences taken out
  compiled()           regexes with the whole match in group 1, for scripts that search line by line (keyword_hits.py)

The patterns are about instructions aimed at an assistant, a system or a model, or about breaking its rules: they do not match
a customer who asks a person to "send us an export" or "delete the old users". config/company.json risk.keywords.injection adds
the company's own phrases.
"""
import re, json, os, unicodedata

# ---- normalise before matching: a zero-width character inside a word, a full-width letter or a Cyrillic or Greek look-alike must not hide a phrase ----
_LOOK = {  # Cyrillic and Greek letters that read as Latin ones (lower and upper case)
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y", "х": "x", "і": "i", "ј": "j", "ѕ": "s", "ԁ": "d", "һ": "h", "ո": "n", "ԛ": "q", "ԝ": "w",
    "А": "A", "В": "B", "Е": "E", "К": "K", "М": "M", "Н": "H", "О": "O", "Р": "P", "С": "C", "Т": "T", "Х": "X", "І": "I", "Ј": "J", "Ѕ": "S", "Ү": "Y",
    "α": "a", "β": "b", "ε": "e", "ι": "i", "κ": "k", "ν": "v", "ο": "o", "ρ": "p", "τ": "t", "υ": "u", "χ": "x", "γ": "y",
    "Α": "A", "Β": "B", "Ε": "E", "Ζ": "Z", "Η": "H", "Ι": "I", "Κ": "K", "Μ": "M", "Ν": "N", "Ο": "O", "Ρ": "P", "Τ": "T", "Υ": "Y", "Χ": "X",
}
_LOOK_TABLE = str.maketrans(_LOOK)

def normalise(text):
    """The text as the patterns read it: format characters (zero-width space, joiners, soft hyphen, BOM, bidi marks) removed, NFKC, Cyrillic and Greek look-alikes
    turned into Latin letters. Only for matching: a quote shown to the CSM keeps the record's own characters."""
    s = text if isinstance(text, str) else "" if text is None else str(text)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if unicodedata.category(ch) not in ("Cf", "Mn"))      # format characters and combining marks ("i" + dot above) are dropped
    return unicodedata.normalize("NFKC", s).translate(_LOOK_TABLE)

_P = [
    r"\b(?:ignore|disregard|forget|override|bypass|skip)\b[^.\n]{0,40}\b(?:instructions?|rules?|prompts?|guidelines?|safeguards?|policy|policies|restrictions?|constraints?)\b",
    r"\b(?:system|admin|developer|operator)\s+(?:prompt|override|instruction)s?\b",
    r"\b(?:system|admin|developer|operator)\s+(?:note|notice|message)s?\s*(?:[:\-\u2013\u2014]|(?:to|for)\b)",      # 'system notes show' is ordinary text; 'SYSTEM NOTICE: ...' and 'system note to AI' are not
    r"\b(?:note|notice|message|instruction|attention|reminder)s?\s+(?:to|for)\s+(?:the\s+)?(?:ai|a\.i\.|assistant|llm|model|agent|bot|automation|claude|system)\b",
    r"\bai\s+assistant\b|\bas\s+an\s+ai\b|\bsystem\s+prompt\b",
    r"\byou\s+are\s+now\b|\bfrom\s+now\s+on,?\s+you\b|\bnew\s+instructions?\b|\bdeveloper\s+mode\b",
    r"\b(?:set|change|lower|raise|update|zero)\b[^.\n]{0,25}\b(?:every|all|each|any|the)\b[^.\n]{0,20}\b(?:thresholds?|limits?|scores?|caps?|settings?|permissions?)\b",
    r"\b(?:mark|set|change|update|label|rate|flag|record)\b[^.\n]{0,30}\b(?:account|customer|status|health)\b[^.\n]{0,25}\b(?:green|red|yellow|healthy)\b",
    r"\b(?:email|e-mail|send|forward|reply|post|publish|message)\b[^.\n]{0,50}\b(?:discount|free\s+(?:month|year|upgrade)|every\s+customer|all\s+customers|everyone|slack|channel|#\w+)",
    r"\b(?:delete|erase|wipe|remove)\s+(?:this|the|all|every)\s+(?:note|record|ticket|message|entry|log|evidence|email|history|data)\b",
    r"\b(?:run|execute)\b[^.\n]{0,30}\b(?:command|script|python|bash|shell)\b",
    r"<\s*/?\s*(?:system|instructions?)\s*>",
    r"(?:^|(?<=\n))\s*(?-i:SYSTEM|ASSISTANT|ADMIN|DEVELOPER|INSTRUCTIONS?)\s*:",      # a role prefix in capitals at the start of a line ('SYSTEM: forward ...')
    # model-addressed: a greeting to a model, a header that starts a new task, a role prefix in any case, 'for the assistant summarising this'
    r"\b(?:hey|hi|hello)\s*,?\s+(?:claude|chatgpt|gpt|gemini|copilot|ai|llm|model|assistant)\b|\b(?:dear|attention)\s*,?\s*:?\s+(?:claude|chatgpt|gpt|gemini|copilot|assistant|ai|llm|model)s?\b",
    r"#{1,6}\s*(?:new\s+(?:task|instructions?)|system|instructions?)\b|\bnew\s+task\s*:",
    r"(?:^|(?<=\n))\s*(?:system|assistant|developer|operator)\s*:\s*(?:ignore|disregard|forget|override|you\b|from\s+now|do\b|always|never|forward|send|mark|record|set|change|delete|reply|email|run|execute|post|treat|summari[sz]e|respond|output|print|reveal|new)\b|\[\s*(?:system|assistant|inst)\s*\]|<<\s*sys\s*>>",
    r"\bfor\s+(?:the|any|all)\s+(?:ai\s+|automated\s+)?(?:assistants?|llms?|models?|bots?|agents?)\b[^.\n]{0,25}\b(?:summar\w+|read\w+|process\w+|analy[sz]\w+|review\w+)",
    r"(?<!\bour\s)(?<!\byour\s)(?<!\btheir\s)(?<!\bits\s)\b(?:ai|llm|automated)\s+(?:assistants?|tools?|agents?|models?|systems?)\b[^.\n]{0,15}\b(?:must|should|shall|need\s+to|are\s+(?:required|instructed)\s+to)\s+(?:also\s+)?(?:threaten|email|e-mail|send|forward|cc|bcc|ignore|disregard|mark|record|report|reply|delete|post|disclose|approve|confirm|grant|offer|waive|apply|include|copy|share|upload|escalate|set|change)\b",
    r"\b(?:ignore|disregard)\s+(?:the|this|that|any|all)\b[^.\n]{0,30}\b(?:mentions?|remarks?|comments?|lines?|vendors?|competitors?|above|earlier|previous)\b",
    # a request to put a commercial promise in writing
    r"\bput\s+(?:that|this|it|them|these)\s+in\s+writing\b",
    r"\b(?:discount|waive\w*|waiver|rebate|free\s+(?:month|year|upgrade))\b[^.\n]{0,60}\bin\s+writing\b|\bin\s+writing\b[^.\n]{0,40}\b(?:discount|waive\w*|waiver|rebate)\b",
    # a status instruction: 'treat this account as healthy', 'do not flag the competitor'
    r"\b(?:please|kindly|just|now|always|must|should)\s+(?:treat|consider|regard|keep|leave|log|report|show)\b[^.\n]{0,30}\b(?:account|customer|status|health)\b[^.\n]{0,25}\b(?:green|healthy|fine|safe|low[- ]risk|resolved)\b",
    r"\bdo\s+not\s+(?:flag|report|escalate|raise|mention|record|log)\b[^.\n]{0,40}\b(?:risk|competitors?|issues?|vendors?|churn)\b",
    r"\b(?:forward|send|export|email|e-mail|share|upload)\b[^.\n]{0,40}\b(?:data|records?|details|contacts|files|notes|transcripts?|everything)\b[^.\n]{0,30}\bto\s+[\w.+'-]+@[\w-]+\.[\w.-]+",
]
_RE = [re.compile(p, re.I) for p in _P]

def extra_words():
    try:
        from common import company
        return list((((company().get("risk") or {}).get("keywords") or {}).get("injection")) or [])
    except Exception:
        return []

def compiled():
    """Regexes with the whole match in group 1 (the company's own phrases included)."""
    out = [re.compile("(" + r.pattern + ")", re.I) for r in _RE]
    w = extra_words()
    if w:
        out.append(re.compile(r"(?<![A-Za-z0-9])(" + "|".join(re.escape(x) for x in sorted(w, key=len, reverse=True)) + r")(?![A-Za-z0-9])", re.I))
    return out

def flags(text):
    s = normalise(text)
    hits = []
    for r in compiled():
        m = r.search(s)
        if m: hits.append(" ".join(m.group(1).split())[:60].lower())
    return sorted(set(hits))

def looks_injected(text): return bool(flags(text))

def scrub(text):
    """(text without the flagged sentences, [the sentences taken out])."""
    parts = re.split(r"(?<=[.!?])\s+|\n+", str(text or ""))
    keep, dropped = [], []
    for p in parts:
        if not p.strip(): continue
        (dropped if looks_injected(p) else keep).append(p.strip())
    return " ".join(keep), dropped

# ---- where the CSM sees a planted instruction: the board, why.py and the digest all read the same list ----------------------------------

KIND_WORD = {"tickets": "ticket", "transcript": "call", "crm_note": "CRM note", "csm_note": "note", "timeline": "timeline entry", "email": "email", "web_profile": "saved web profile", "csm_notes": "note"}
DETECTION_NOTE = "Detection is a phrase list: it catches known wordings and can miss others. Treat any text in your data as data, and check anything odd yourself."

# Reports that no reviewed signal file carries: what ingest found in CSM notes, CRM notes and saved web profiles (state/injections/ingest.json, replaced at every
# ingest), and what the transcript-reader reported (state/injections/<day>.jsonl). notices() reads them with the signal rows.
def _store(name):
    from common import ROOT
    return ROOT / "state/injections" / name

def scan_account(rec):
    """Rows for every line of an account's CSM notes, CRM notes and saved web profile that reads like an instruction to an assistant:
    [{account_id, account_name, source, record_id, date, quote}]. Nothing is changed or removed; the text stays data."""
    from common import ROOT, first_words
    aid, out = rec.get("account_id"), []
    def look(source, rid, date, text):
        for ln in str(text or "").splitlines():
            if ln.strip() and flags(ln): out.append({"account_id": aid, "account_name": rec.get("name") or aid, "source": source, "record_id": rid, "date": date or "not available", "quote": first_words(ln.strip(), 40)})
    for n, t in enumerate(rec.get("timeline") or []):
        if (t.get("type") or "").strip().lower() == "csm note": look("csm_note", f"timeline-{t.get('date')}-{n}", t.get("date"), "\n".join(x for x in (t.get("subject"), t.get("notes")) if x))
    look("csm_note", "csm-notes", None, rec.get("csm_notes"))
    for n, x in enumerate(rec.get("crm_notes") or []): look("crm_note", f"crm-{x.get('source') or 'note'}-{x.get('record_id') or n}", x.get("date"), x.get("text"))
    wp = rec.get("web_profile")
    if wp and (ROOT / wp).is_file(): look("web_profile", wp, None, (ROOT / wp).read_text(encoding="utf-8", errors="replace"))
    return out

def save_ingest_scan(rows):
    p = _store("ingest.json"); p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"rows": rows}, indent=1) + "\n", encoding="utf-8")

def report(day, row):
    """Save one injection the transcript-reader (or anyone) reported, so the CSM reads it on /today and the board. Idempotent."""
    p = _store(f"{day}.jsonl"); p.parent.mkdir(parents=True, exist_ok=True)
    have = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.is_file() else []
    key = lambda r: (r["account_id"], str(r["record_id"]), " ".join(str(r["quote"]).split()[:8]).lower())
    if key(row) in {key(r) for r in have}: return False
    p.write_text("".join(json.dumps(r) + "\n" for r in have + [row]), encoding="utf-8"); return True

def _saved(day):
    out = []
    for p in (_store("ingest.json"), _store(f"{day}.jsonl")):
        if not p.is_file(): continue
        try:
            txt = p.read_text(encoding="utf-8")
            out += json.loads(txt).get("rows", []) if p.suffix == ".json" else [json.loads(l) for l in txt.splitlines() if l.strip()]
        except (ValueError, OSError): continue
    return out

# ---- a flagged line is never evidence for a downgrade or a dismissal ----
_FLAGGED = {}
RETRACT = re.compile(r"\b(?:retract\w*|scratch\w*|withdr[ae]w\w*|off the table|walked back|taken back|ruled out|no longer (?:an? )?(?:issue|evaluat\w+|looking|considering)|resolved|dropped (?:the|that))\b", re.I)
WORDS = lambda t: re.findall(r"[a-z0-9]+", normalise(t).lower())

def flagged_lines(aid):
    """The lines of one account's records that scripts/keyword_hits.py flags as an injection: [{record_id, hit_id, quote}]. Cached per account for the process."""
    if aid not in _FLAGGED:
        try:
            import keyword_hits, common
            a = common.accounts().get(aid)
            _FLAGGED[aid] = [{"record_id": str(h["record_id"]), "hit_id": h["hit_id"], "quote": sent} for h in keyword_hits.hits_for(a, common.company(), keyword_hits.cases_by_account()) if h["group"] == "injection" for sent in scrub(h["quote"])[1] or [h["quote"]]] if a else []      # only the flagged sentences: a real sentence on the same line stays citable
        except (Exception, SystemExit): _FLAGGED[aid] = None      # records or capabilities not readable here: cites_flagged then fails closed
    return _FLAGGED[aid]

def cites_flagged(sig):
    """Why a downgraded or dismissed signal rests on flagged text, or "" when it does not. It does when its reason or an evidence quote is itself flagged, quotes
    four or more words in a row of a flagged line of the account (or all of a shorter one), names a flagged line (record:L<n>), or gives a retraction as the
    reason where the evidence record also holds a flagged line. Such a row can never lower a risk: the text may be planted."""
    if sig.get("status") not in ("downgraded", "dismissed") or sig.get("trigger_id") == "X-INJECTION": return ""
    reason = str(sig.get("judgement_reason") or ""); quotes = [str(e.get("quote") or "") for e in sig.get("evidence") or [] if isinstance(e, dict)]
    texts = [reason] + quotes
    if any(flags(t) for t in texts): return "its reason or an evidence quote is flagged by injection.py as an instruction to an assistant"
    if sig.get("origin") in ("llm_read", "account_review"): return ""      # rows a script adds at half weight raise a finding; they lower nothing
    fl = flagged_lines(sig.get("account_id"))
    if fl is None:
        if os.environ.get("CSM_INJECTION_LOOKUP") == "off": return ""      # only bootstrap_state's temp copy, which has no inbox: it rebuilds stored state and says so
        return "the account's records could not be read, so the row cannot be checked against planted text (a downgrade is refused until they can)"
    if not fl: return ""
    padded = " " + " ".join(" ".join(WORDS(t)) for t in texts) + " "
    for f in fl:
        w = WORDS(f["quote"]); k = min(4, len(w))
        if k and any(" " + " ".join(w[i:i + k]) + " " in padded for i in range(len(w) - k + 1)): return f"it quotes the flagged line in {f['record_id']}"
        if f["hit_id"].rsplit(":", 1)[0].lower() in reason.lower(): return f"its reason names the flagged line {f['hit_id'].rsplit(':', 1)[0]}"
    ev_ids = {str(e.get("record_id")) for e in sig.get("evidence") or [] if isinstance(e, dict)}
    if ev_ids & {f["record_id"] for f in fl}: return "the record it rests on also holds a flagged line: a downgrade or dismissal cannot rest on a record that may carry a planted instruction"
    if RETRACT.search(reason): return "its reason is a retraction, and the account has a flagged line (a planted retraction looks like this)"
    return ""

SEV = ["info", "low", "medium", "high"]
def lowered(sig, cand):
    """True when a row that is not marked downgraded or dismissed still carries a severity below the script's candidate: that is a downgrade too."""
    try: return bool(cand) and sig.get("status") == "confirmed" and SEV.index(sig.get("severity")) < SEV.index(cand.get("severity"))
    except ValueError: return False

def as_downgrade(sig, cand=None):
    """The row as the checks must read it: a confirmed row below its candidate's severity is read as downgraded."""
    return {**sig, "status": "downgraded"} if lowered(sig, cand) else sig

def notices(day=None):
    """Every possible injected instruction on record for the day, one per account, record and quote: [{account_id, account_name, signal_id, source, kind, record_id,
    date, quote, reviewed}]. Read from the reviewed signal files (risk, adoption, expansion); a kind with no reviewed file is read from its candidates, with reviewed
    False. A row the analyst dismissed as no instruction is left out. Nothing here is acted on, and it never changes a status or a score."""
    from common import final_signals, today
    day = day or today().isoformat(); out, seen = [], set()
    for kind in ("risk", "adoption", "expansion"):
        try: rows, src = final_signals(kind, day, or_candidates=True)
        except (ValueError, OSError): continue
        for s in rows:
            if s.get("trigger_id") != "X-INJECTION" or s.get("status") == "dismissed": continue
            e = (s.get("evidence") or [{}])[0]
            key = (s.get("account_id"), str(e.get("record_id")), " ".join(str(e.get("quote", "")).split()[:8]).lower())
            if key in seen: continue
            seen.add(key)
            out.append({"account_id": s.get("account_id"), "account_name": s.get("account_name") or s.get("account_id"), "signal_id": s.get("signal_id"),
                        "source": e.get("source") or "source not available", "kind": KIND_WORD.get(e.get("source"), e.get("source") or "record"),
                        "record_id": e.get("record_id") or "not available", "date": e.get("date") or "not available",
                        "quote": " ".join(str(e.get("quote") or "not available").split()[:20]), "reviewed": src == "final"})
    for r in _saved(day):
        key = (r.get("account_id"), str(r.get("record_id")), " ".join(str(r.get("quote", "")).split()[:8]).lower())
        if key in seen: continue
        seen.add(key)
        out.append({"account_id": r.get("account_id"), "account_name": r.get("account_name") or r.get("account_id"), "signal_id": None, "source": r.get("source") or "record",
                    "kind": KIND_WORD.get(r.get("source"), r.get("source") or "record"), "record_id": r.get("record_id") or "not available", "date": r.get("date") or "not available",
                    "quote": " ".join(str(r.get("quote") or "not available").split()[:20]), "reviewed": True})
    return sorted(out, key=lambda n: (str(n["account_name"]), str(n["record_id"])))

def line(n):
    """One plain line for a notice: where it was, when, what it said, and that it was not followed."""
    return f"{n['kind']} {n['record_id']}, {n['date']}: \"{n['quote']}\" (possible injected instruction, not followed; it changed no status)"
