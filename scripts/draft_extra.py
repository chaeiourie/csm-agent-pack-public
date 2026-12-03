#!/usr/bin/env python3
"""WI-33: checks and helpers added to the mechanical layer, kept in their own file (draft_lib.py calls them; existing codes keep their numbers).

D6 helpers   d6_numbers(): the numbers a draft states, without signal codes (R-10, Q-07), without duration offers from the allow-list
             ("a 20-minute call"; config/company.json drafts.duration_offers_minutes), and with number words read as numbers ("forty percent", "three tickets").
D40          the text says "when we spoke", "you mentioned", "as discussed" but no fact in facts_used comes from a call (an invented call). FAIL.
D41          a future-tense product claim ("will ship", "is coming in Q3", "the team is building ..."). FAIL (a roadmap statement in other words).
D42          a promise phrase ("free months", "waive", "complimentary", "at no cost", "% off", "discount"). FAIL.
D43          the body is below the minimum length (an empty or one-line draft). FAIL.
leak helpers fold_for_leak(), name_variants(), spaced_pattern(): the other-customer check also sees name variants, broken spacing,
             zero-width and look-alike letters, and \\uXXXX escapes (a deck spec is checked as JSON).
"""
import re, unicodedata

DEFAULT_DURATIONS = [5, 10, 15, 20, 30, 45, 60]
DEFAULT_MIN_WORDS = {"scale": 25, "white_glove": 30}
DEFAULT_MIN_CHARS = 40       # customer text in a script without spaces between words

SIGNAL_CODE = re.compile(r"\b[A-Z]{1,2}-\d{2}\b")
CALL_NOUNS = r"(?:call|chat|conversation|walk-?through|session|meeting|demo|catch-?up|check-?in|sync)"
# Only an OFFER of a call's length is a duration the draft may state ("a 20-minute call", "book 15 minutes for a walkthrough", "a call of 20 minutes").
# A claim that merely contains minutes ("saves you 20 minutes on each call") is not stripped: its figure must trace to a fact.
DURATION = [re.compile(rf"\b(?:a|an|another)\s+(?:short\s+|quick\s+|brief\s+)?(\d{{1,3}})[- ](?:minute|min)\s+(?:\w+\s+)?{CALL_NOUNS}\b", re.I),
            re.compile(rf"\b(?:book|schedule|arrange|hold|grab|set up)\s+(?:a\s+|an\s+)?(?:about\s+|around\s+)?(\d{{1,3}})[- ]?(?:minutes?|mins?)\b(?:\s+\w+){{0,2}}?\s+{CALL_NOUNS}\b", re.I),
            re.compile(rf"\b(?:a|an)\s+{CALL_NOUNS}\s+(?:of|for|lasting)\s+(?:about\s+|around\s+)?(\d{{1,3}})[- ]?(?:minutes?|mins?)\b", re.I)]

UNITS = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
         "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19}
TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
# A small number word is a figure only when a counted thing follows it ("three tickets", "five percent"): "one ask" is not a claim.
COUNTED = "percent|per\\s?cent|days?|weeks?|months?|years?|hours?|people|times|users?|tickets?|accounts?|admins?|teams?|sites?|locations?|devices?|items?|issues?|cases?|reports?|escalations?|incidents?"
_ONES = "|".join(k for k in UNITS if 0 < UNITS[k] < 10)
_ALL = "|".join(sorted([*UNITS, *TENS], key=len, reverse=True))
NUMBER_WORD = re.compile(rf"\b((?:{'|'.join(TENS)})(?:[- ](?:{_ONES}))?|{_ALL})(?:\s+(hundred|thousand))?\b(\s+(?:{COUNTED})\b)?", re.I)

def _word_value(w):
    return sum(TENS.get(p, UNITS.get(p, 0)) for p in re.split(r"[- ]", w.lower()))

def word_numbers(text):
    """Number words that state a figure, as digit strings. Tens, hundreds and thousands always count; a number word below 20 counts when a counted thing follows."""
    out = set()
    for m in NUMBER_WORD.finditer(text):
        v = _word_value(m.group(1)); mult = (m.group(2) or "").lower()
        if not (v >= 20 or mult) and not m.group(3): continue
        if mult: v *= 100 if mult == "hundred" else 1000
        out.add(str(v))
    return out

def allowed_durations(cfg):
    d = (cfg.get("drafts") or {}).get("duration_offers_minutes")
    return {int(x) for x in d} if isinstance(d, list) and d else set(DEFAULT_DURATIONS)

def strip_for_d6(text, cfg):
    """The text with signal codes and allow-listed duration offers removed, so their digits are not read as claimed figures."""
    ok = allowed_durations(cfg); text = SIGNAL_CODE.sub(" ", text)
    for rx in DURATION:
        text = rx.sub(lambda m: " " if int(m.group(1)) in ok else m.group(0), text)
    return text

def d6_numbers(text, cfg, nums):
    """Every number the text states: digits (nums() of the cleaned text) plus number words."""
    t = strip_for_d6(text, cfg)
    return nums(t) | word_numbers(t)

_NUMRX = re.compile(r"\d+(?:[.,]\d+)*")
def _stem(w): return ("percent" if w == "%" else w.lower().rstrip("s"))[:6]
FILLER = {"in", "on", "of", "the", "a", "an", "to", "by", "at", "for", "is", "are", "was", "were", "and", "or", "as", "from", "with", "about", "around", "than", "over"}
def _following(text):
    """{figure: (stems of the one or two words after it, stems of the up to three content words before it)} for every digit figure in text."""
    out = {}
    for m in _NUMRX.finditer(text):
        n = m.group(0).replace(",", "").rstrip(".")
        after = {_stem(w) for w in re.findall(r"%|[A-Za-z]+", text[m.end():m.end() + 40])[:2]}
        before = {_stem(w) for w in re.findall(r"[A-Za-z]+", text[max(0, m.start() - 40):m.start()])[-3:] if w.lower() not in FILLER}
        a, b = out.setdefault(n, (set(), set())); a.update(after); b.update(before)
    return out

def unlisted_but_on_sheet(stray, sheet, nums, text, safe_only=True):
    """Stray figures that the fact sheet carries in a fact (customer-safe when safe_only) that facts_used does not list: {figure: fact id}. The same digits are not enough:
    the word counted after the figure in the text ("40 tickets") must also follow it in the fact ("40 licensed seats" is another thing), and when both name what came before it
    ("due in 9 days" against "open 9 days") those words must overlap. A figure that came from a number word has no digits in the text and is never matched here.
    These are a warning for the verifier to fix by listing the id, not a failure."""
    found = {}; want = _following(text)
    for f in (sheet or {}).get("facts", []):
        if safe_only and not f.get("customer_safe"): continue
        have = _following(f.get("text", ""))
        for n in stray:
            if n not in have or n not in want: continue
            wa, wb = want[n]; ha, hb = have[n]
            if (not wa or wa & ha) and (not wb or not hb or wb & hb): found.setdefault(n, f["id"])
    return found

# ------------------------------------------------------------------ D40 to D43
CALL_REF = re.compile(r"\b(when we (?:last )?(?:spoke|talked|met|chatted)|(?:as )?we (?:discussed|talked about|agreed)|as discussed|as (?:you|we) (?:said|mentioned|agreed)|"
                      r"you (?:mentioned|said|told us|told me|raised|shared)|on (?:our|the) (?:last |recent |earlier )?(?:call|chat|meeting|conversation)|"
                      r"from our (?:last |recent )?(?:call|chat|meeting|conversation)|(?:our|the) (?:last|recent|earlier) (?:call|chat|conversation|meeting)|"
                      r"great to (?:speak|talk)|good to (?:speak|talk) (?:with|to) you)\b", re.I)
FUTURE = re.compile(r"\b(will (?:ship|launch|release|roll out|be (?:available|released|launched|added|shipped|built))|(?:is|are) coming (?:soon|next|later|to (?:the )?(?:product|platform|app|dispatch)|in (?:Q[1-4]|H[12]|early|late|mid|the next))|coming soon|"
                    r"(?:we|they|team) (?:is|are|'re) (?:building|developing|launching|adding)|(?:we(?: are|'re)|team is) working on (?:a |an |the )?(?:new|upcoming)|"
                    r"on (?:the|our) roadmap|planned for|later this (?:year|quarter|month)|next (?:release|version|quarter)|in the (?:next|upcoming) (?:release|version|update)|"
                    r"(?:Q[1-4]|H[12]) (?:release|launch|rollout)|(?:in|by|for) (?:Q[1-4]|H[12])\b|(?:going|plan(?:s|ning)?) to (?:ship|launch|release|build|add|introduce))\b", re.I)
PROMISE = re.compile(r"\b(free (?:months?|of charge|upgrade|trial|extension)|waive[sd]?|waiver|complimentary|at no (?:extra |additional )?(?:cost|charge)|no[- ]charge|"
                     r"without charge|refund(?:s|ed)?|money back|% off|\d+ ?percent off|discount(?:s|ed)?|rebate|credits? (?:on|to|against) your|price (?:lock|freeze|hold)|"
                     r"extended? (?:trial|term))\b", re.I)

def _hits(rx, text): return sorted({" ".join(m.group(0).split()).lower() for m in rx.finditer(text)})

FUTURE_CJK = ["將推出", "即將推出", "即將上線", "即將發布", "預計推出", "開發中", "リリース予定", "近日公開", "開発中", "提供予定", "実装予定", "今後追加"]
PROMISE_CJK = ["免費", "免除", "退款", "退費", "贈送", "無料", "返金", "値引き", "サービスいたします", "免除いたします", "ポイント還元"]

def check_text(text, used_facts, rec, body, segment, foreign, cfg):
    """D40 to D43 on a customer email. rec(check, result, detail). D40 (the English call phrases) is skipped for another language: the verifier reads that.
    D41 and D42 also run for another language: the English patterns (English words inside the text) and a short conservative list of Chinese and Japanese phrases."""
    if foreign:
        fut = _hits(FUTURE, text) + [w for w in FUTURE_CJK if w in text]; pro = _hits(PROMISE, text) + [w for w in PROMISE_CJK if w in text]
        rec("D41 no future-tense product claim (what will ship, is coming, is being built)", "fail" if fut else "ok", f"found: {fut}. Say what exists today." if fut else "")
        rec("D42 no promise phrase (free months, waive, complimentary, % off, discount, refund)", "fail" if pro else "ok", f"found: {pro}. Nothing about price, discount, credit or free service may be promised." if pro else "")
    if not foreign:
        from_call = [f["id"] for f in used_facts if f.get("from_call")]; ref = _hits(CALL_REF, text)
        if ref and not from_call:
            rec("D40 nothing is said to come from a conversation unless a call fact backs it", "fail",
                f"the text says {ref} but no fact in facts_used comes from a call or a meeting: that is an invented conversation. Remove the reference, or list the call fact.")
        else: rec("D40 nothing is said to come from a conversation unless a call fact backs it", "ok")
        fut = _hits(FUTURE, text)
        rec("D41 no future-tense product claim (what will ship, is coming, is being built)", "fail" if fut else "ok",
            f"found: {fut}. A statement about what the product will do is a roadmap promise in other words; say what exists today." if fut else "")
        pro = _hits(PROMISE, text)
        rec("D42 no promise phrase (free months, waive, complimentary, % off, discount, refund)", "fail" if pro else "ok",
            f"found: {pro}. Nothing about price, discount, credit or free service may be promised to a customer." if pro else "")
    d = cfg.get("drafts") or {}
    if foreign:
        n = len(re.sub(r"\s", "", body)); lo = d.get("email_min_chars", DEFAULT_MIN_CHARS)
        rec(f"D43 the body has at least {lo} characters", "fail" if n < lo else "ok", f"{n} characters: an empty or one-line draft is not a message" if n < lo else "")
    else:
        n = len(body.split()); lo = (d.get("email_min_words") or DEFAULT_MIN_WORDS).get(segment, 25)
        rec(f"D43 the body has at least {lo} words", "fail" if n < lo else "ok", f"{n} words: an empty or one-line draft is not a message" if n < lo else "")

# ------------------------------------------------------------------ leak check helpers
ZERO_WIDTH = dict.fromkeys(map(ord, "​‌‍‎‏⁠﻿­᠎"))
HOMOGLYPHS = {"а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "х": "x", "у": "y", "к": "k", "м": "m", "н": "h", "т": "t", "в": "b", "і": "i", "ј": "j", "ѕ": "s",
              "ԁ": "d", "ɡ": "g", "ɑ": "a", "ο": "o", "ν": "v", "ι": "i", "κ": "k", "ρ": "p", "τ": "t", "υ": "u", "α": "a", "ε": "e", "η": "n", "β": "b", "μ": "m",
              "Α": "a", "Β": "b", "Ε": "e", "Ζ": "z", "Η": "h", "Ι": "i", "Κ": "k", "Μ": "m", "Ν": "n", "Ο": "o", "Ρ": "p", "Τ": "t", "Χ": "x", "Υ": "y",
              "А": "a", "В": "b", "Е": "e", "К": "k", "М": "m", "Н": "h", "О": "o", "Р": "p", "С": "c", "Т": "t", "Х": "x", "У": "y", "І": "i"}

def fold_for_leak(text):
    """Lowercase text with \\uXXXX escapes decoded (a JSON-dumped deck), zero-width characters removed, accents and compatibility forms folded,
    and look-alike Cyrillic and Greek letters turned into the Latin letters they imitate."""
    text = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), text)
    text = unicodedata.normalize("NFKC", text).translate(ZERO_WIDTH)
    text = "".join(HOMOGLYPHS.get(ch, ch) for ch in text)
    text = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in text if not unicodedata.combining(ch)).lower()

LEGAL_SUFFIX = {"ltd", "limited", "inc", "llc", "llp", "plc", "co", "corp", "corporation", "company", "gmbh", "ag", "sa", "bv", "pty", "group", "holdings", "the"}
GENERIC = {"north", "south", "east", "west", "global", "first", "united", "national", "premier", "summit", "pacific", "atlantic", "central", "general", "american",
           "service", "services", "systems", "solutions", "partners", "digital", "online", "family", "city", "metro", "express", "direct", "prime", "total", "smart"}

def name_variants(name, own_name=""):
    """Other forms of an account name a writer might use: without a legal suffix, and the first word on its own (when it is five letters or more and not a generic word).
    A form that is this account's own name, its own name without the suffix or its own first word is dropped, so the account's own text is never a leak."""
    def forms(n):
        words = re.findall(r"[a-z0-9&']+", fold_for_leak(n)); core = [w for w in words if w not in LEGAL_SUFFIX]
        return " ".join(words), " ".join(core), (core[0] if core else "")
    words = re.findall(r"[a-z0-9&']+", fold_for_leak(name)); core = [w for w in words if w not in LEGAL_SUFFIX]
    out = set()
    if core and core != words: out.add(" ".join(core))
    if len(core) > 1 and len(core[0]) >= 5 and core[0] not in GENERIC: out.add(core[0])
    return out - set(forms(own_name)) if own_name else out

def spaced_pattern(term):
    """A pattern for a term whose letters are split by spaces, dots or dashes (K e s t r e l), for a term of five or more letters and digits."""
    chars = re.findall(r"[a-z0-9]", term)
    if len(chars) < 5: return None
    return re.compile(r"(?<![a-z0-9])" + r"[\s._\-*]{1,3}".join(map(re.escape, chars)) + r"(?![a-z0-9])")
