#!/usr/bin/env python3
"""A small shared helper: "did you mean" for account ids and names (difflib only, no model).

    import suggest
    suggest.resolve("meridian quay building services", accounts)   -> the id when the text is an id or an exact name (any case), else None
    suggest.close(text, pairs)                        -> up to three (id, name) pairs that look like the text
"""
import difflib
from pathlib import Path

def pairs_from(accs):
    """(id, name) pairs from a dict of account records, or from data/accounts when accs is None."""
    if accs is None:
        import json
        from common import ROOT
        accs = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted((ROOT / "data/accounts").glob("*.json"))}
    return [(k, (v or {}).get("name") or "") for k, v in accs.items()]

def resolve(text, pairs):
    """The id for an exact id, or an exact account name (case-insensitive); None when there is no such account."""
    t = str(text).strip()
    for i, n in pairs:
        if t == i: return i
    low = t.lower()
    return next((i for i, n in pairs if n and n.lower() == low), None)

def close(text, pairs, n=3):
    """Up to n (id, name) pairs whose id or name is close to the text, best first."""
    low = str(text).strip().lower(); scored = []
    for i, name in pairs:
        s = max(difflib.SequenceMatcher(None, low, i.lower()).ratio(), difflib.SequenceMatcher(None, low, name.lower()).ratio() if name else 0)
        if low and name and (low in name.lower() or name.lower() in low): s = max(s, 0.8)
        scored.append((s, i, name))
    return [(i, name) for s, i, name in sorted(scored, key=lambda x: -x[0]) if s >= 0.6][:n]

def didyoumean(text, pairs, n=3):
    """' Did you mean 001X (Name)?' or '' when nothing is close."""
    c = close(text, pairs, n)
    if not c: return ""
    return " Did you mean " + " or ".join(f"{i} ({name})" if name else i for i, name in c) + "?"

def excel_stop(path):
    """The STOP line when the file is an Excel or Numbers file (by extension, zip signature, or not text); else None."""
    p = Path(path)
    try: head = p.read_bytes()[:4096]
    except OSError: return None
    bad = p.suffix.lower() in (".xlsx", ".xls", ".numbers") or head[:4] == b"PK\x03\x04"
    if not bad:
        try: head.decode("utf-8-sig")
        except UnicodeDecodeError as e: bad = e.start < len(head) - 3
        if not bad and b"\x00" in head: bad = True
    return f"STOP: {p.name} is an Excel file, not a CSV. In Excel choose File > Save As > CSV UTF-8 (.csv), then run this again." + (" (Google Sheets: File > Download > Comma-separated values; Numbers: File > Export To > CSV.)" if p.suffix.lower() in (".numbers", ".xls", ".xlsx") else "") if bad else None
