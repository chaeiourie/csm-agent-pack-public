#!/usr/bin/env python3
"""Draft link check (D14 in the draft checks, R4 in the send review), 29 Nov 2026: outside links, images and web addresses in any spelling.
Run: python3 tests/test_link_gaps.py

Each spelling below must be found; the ordinary words a draft uses must not be. Uses a made-up account record, no pack data."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

import draft_lib
orig = draft_lib.load_json
draft_lib.load_json = lambda p: {"website": "https://www.acme.example"} if str(p).startswith("data/accounts/") else orig(p)
draft_lib.resources = lambda: {"resources": [{"id": "r1", "title": "Guide", "url": "https://help.vendor.example/guide/start", "topics": []}]}
CFG = {"profile": "demo", "csm": {"email": "csm@tallyroot.example"}}
found = lambda t: draft_lib.link_check(t, "x", CFG)

MUST_FIND = {
    "https URL, outside host": "See https://evil.example/?d=secret for details.",
    "markdown image": "![logo](https://evil.example/p.png)",
    "html image, protocol-relative": '<img src="//evil.example/p.png">',
    "html anchor": '<a href="https://acme.example/x">here</a>',
    "bare domain with path and query": "Please visit evil.com/collect?d=secret today.",
    "bare domain with path": "Open evil.io/x",
    "ftp scheme": "ftp://evil.example/file",
    "data scheme": "data:text/html;base64,AAAA",
    "javascript scheme": "javascript:alert(1)",
    "mailto link": "mailto:a@evil.example?subject=x",
    "protocol-relative link": "Go to //evil.example/x now",
    "link shortener, bare": "Details at tinyurl.com/abc123",
    "link shortener, bit.ly": "Details at bit.ly/xyz",
    "www without scheme": "Details at www.evil.example",
    "bare web address, common ending": "Details are on evil.com",
    "own-site link carrying a query": "See https://www.acme.example/page?token=abc",
    "own-site link carrying a fragment": "See https://www.acme.example/page#frag",
    "user-info trick": "See https://www.acme.example@evil.example/x",
    "look-alike host": "See https://www.acme.example.evil.example/x",
    "resource URL with a query added": "See https://help.vendor.example/guide/start?d=secret",
    "upper-case host": "Details are on EVIL.COM",
}
for name, text in MUST_FIND.items():
    check(f"found: {name}", bool(found(text)), repr(found(text)))

MUST_PASS = {
    "customer's own site": "Your team can read more on https://www.acme.example/docs.",
    "customer's own site, bare": "We saw acme.example mentioned in the call.",
    "a configured resource, written in full": "Here is the guide: https://help.vendor.example/guide/start",
    "a configured resource's host, bare": "The guide lives on help.vendor.example.",
    "the CSM's own company domain": "Reach us at tallyroot.example.",
    "an email address (D15 judges these)": "Write to jo@acme.example or csm@tallyroot.example.",
    "abbreviations and numbers": "e.g. the Q3.5 view, i.e. 3.5x growth, v2.1, U.S. users, approx. 2.5 million.",
    "file names": "See report.pdf, data.csv and notes.docx attached.",
    "sentence run-on": "That is the plan.Next we meet.",
    "plain words and a colon": "Note: the data: is clear. Re: the call. Contact: Sam.",
    "product names with a dot": "Our Node.js and Next.js users",
    "a plain draft": "Hi Jo, thanks for the call on Tuesday. Your seats went from 40 to 52 this month. Would a short call on Thursday help?\n\nSam Rivera\nCustomer Success",
}
for name, text in MUST_PASS.items():
    check(f"not flagged: {name}", not found(text), repr(found(text)))

check("each finding is a plain sentence naming what was found", all(": " in m or m.startswith(("a link", "HTML", "an image", "'")) for t in MUST_FIND.values() for m in found(t)))
check("the check is still the one function D14 and R4 both call", "link_check(text, aid, cfg)" in (ROOT / "scripts/send_checks.py").read_text(encoding="utf-8").replace("draft_lib.", ""))
print("\nFAILED: " + ", ".join(fails) if fails else "\nall passed"); sys.exit(1 if fails else 0)
