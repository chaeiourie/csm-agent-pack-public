#!/usr/bin/env python3
"""Customer languages (beta): which languages a draft may be written in, and the plain-code helpers the draft checks use for them.

Supported in the beta: en (English), zh-TW (Traditional Chinese as written in Taiwan), ja (Japanese).
Nothing here calls a model, translates or writes customer text: the drafter writes in the language directly (see docs/LANGUAGES.md).
What code does: normalise a language code, count characters, find runs of copied characters, map a month name to its number,
and read the per-language lists and caps from config/company.json (drafts.languages).
"""
import re, unicodedata

SUPPORTED = ("en", "zh-TW", "ja")
NAMES = {"en": "English", "zh-TW": "Traditional Chinese (Taiwan)", "ja": "Japanese"}
DRAFT_VIEWS = ("language_only", "with_english_check", "bilingual")
DEFAULT_VIEW = "with_english_check"
COPY_CHARS = 12      # a run of this many characters in a row, shared with the language guide's examples, is copied wording (about one clause)
BETA_NOTE = "Customer languages are in beta: the first drafts in a language need a native reader, and nothing in a language other than English is sent on its own."

_ALIASES = {
    "en": ("en", "en-us", "en-gb", "english", "eng"),
    "zh-TW": ("zh-tw", "zh_tw", "zh-hant", "zh-hant-tw", "traditional chinese", "chinese (traditional)", "chinese traditional",
              "mandarin (traditional)", "mandarin traditional", "traditional mandarin", "taiwanese mandarin", "taiwan chinese", "chinese (taiwan)", "mandarin (taiwan)",
              "mandarin chinese (traditional)", "traditional chinese (taiwan)", "正體中文", "繁體中文", "繁體"),
    "ja": ("ja", "ja-jp", "jp", "japanese", "nihongo", "日本語"),
}
_LOOKUP = {a: code for code, al in _ALIASES.items() for a in al}


def normalise(value):
    """A language as an export or a person writes it -> a supported code, '' for blank, or None for a language the pack does not support.
    'Simplified Chinese' (zh-CN, zh-Hans) is deliberately not accepted: the pack writes Taiwan wording, not converted mainland text."""
    s = re.sub(r"\s+", " ", str(value or "").strip().lower())
    if not s: return ""
    return _LOOKUP.get(s)


def code_of(header):
    """The language a draft header declares ('' means the header names none, which is English)."""
    v = (header or {}).get("language")
    return "en" if v in (None, "") else normalise(v)


def is_cjk(code): return code in ("zh-TW", "ja")


def block(cfg, code):
    """The settings for one language from config/company.json drafts.languages, or {} when there are none."""
    return ((cfg.get("drafts") or {}).get("languages") or {}).get(code) or {}


def settings(cfg):
    """The CSM's set-up answers: {'customer': [codes turned on], 'draft_view': one of DRAFT_VIEWS}. English is always on."""
    s = cfg.get("languages") or {}
    on = [c for c in (normalise(x) for x in s.get("customer") or ["en"]) if c]
    return {"customer": list(dict.fromkeys(["en"] + on)), "draft_view": s.get("draft_view") if s.get("draft_view") in DRAFT_VIEWS else DEFAULT_VIEW}


def char_count(text):
    """Characters that are not white space, after folding full-width forms: the length measure for text written without spaces between words."""
    return len(re.sub(r"\s+", "", unicodedata.normalize("NFKC", text or "")))


def fold(text):
    return unicodedata.normalize("NFKC", text or "")


def phrase_hits(text, phrases):
    """Case-insensitive substring match: Chinese and Japanese have no word boundaries, so a listed phrase counts wherever it appears."""
    t = fold(text).lower()
    return [p for p in phrases if p and fold(p).lower() in t]


def char_runs(text, n=12):
    """Every run of n characters in a row (white space and punctuation removed): the copy test for text written without spaces."""
    t = re.sub(r"[\s\W_]+", "", fold(text), flags=re.UNICODE)
    return {t[i:i + n] for i in range(len(t) - n + 1)}


MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]


def month_numbers(text):
    """Numbers of the months an English fact text names ('30 November 2026' -> {'11'}). A Japanese or Chinese date writes the month as a number,
    so that number is the same date, not a new figure."""
    low = (text or "").lower()
    return {str(i + 1) for i, m in enumerate(MONTHS) if re.search(r"\b" + m + r"\b", low)}
