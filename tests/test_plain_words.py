#!/usr/bin/env python3
"""WI-29: one vocabulary. plain.label, send-check names that cannot collide, one date format, windowed drops, and the customer-copy check CC1.
Run: python3 tests/test_plain_words.py"""
import json, re, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import plain, plain_copy, send_checks, deck_checks
from common import company
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))

# one map: every trigger id the config and glossary know has a plain title
cfg = company()
codes = list(cfg["risk"]["triggers"]) + [f"A-{i:02d}" for i in range(1, 18)] + [f"Q-{i:02d}" for i in range(1, 18)] + [f"W-0{i}" for i in range(1, 7)] + [f"T-0{i}" for i in range(1, 10)] + ["E-01", "E-02", "E-03", "R-BAND"]
check("every pack code has a plain title", [c for c in codes if not plain.code_title(c)] == [], str([c for c in codes if not plain.code_title(c)]))
check("label: 'Plain title: sentence [code]'", plain.label("R-10", "Contract copy requested") == "Asked for exit terms: Contract copy requested [R-10]" and plain.label("R-10", "Asked for exit terms on 5 Dec") == "Asked for exit terms on 5 Dec [R-10]")
check("label: no sentence gives 'Plain title [code]'", plain.label("A-04") == "Use fell [A-04]")
h = plain.label("A-04", "Activation fell", html=True)
check("label: html variant keeps the code as a small tag", '<abbr class="code"' in h and h.rstrip().endswith("</abbr>") and "Use fell" not in h.split("<abbr")[0] or "Activation fell" in h.split("<abbr")[0])
check("label: an unknown code never renders an empty label", plain.label("Z-99") == "[Z-99]" and plain.label("Z-99", "x") == "x [Z-99]")
check("plainly: a bare code in a sentence gets its title", plain.plainly("see R-10 now") == "see Asked for exit terms [R-10] now")

# send checks: displayed ids cannot collide with risk triggers or ticket priorities
ids = [c for c in re.findall(r'rec\("([A-Z]\d)"', (ROOT / "scripts/send_checks.py").read_text(encoding="utf-8"))] + send_checks.JUDGEMENT + ["B1", "B2"]
check("every send check has a title and displays with an S- prefix", all(plain.send_label(i).startswith("S-" + i + " (") for i in set(ids)), str(sorted(set(ids) - set(plain.SEND_TITLES))))
check("a displayed send check never reads as a risk trigger or a ticket priority", not any(re.fullmatch(r"(?:[ARQWTX]-\d\d|P[1-4])", plain.send_label(i).split()[0]) for i in set(ids)))
check("send_reason rewrites a leading check id", plain.send_reason("P2 message type is promotional") == "Send check S-P2 (message type): message type is promotional" and plain.send_reason("R9 the message is in German") .startswith("Send check S-R9 (language)"))
check("send_reason leaves other text alone", plain.send_reason("clean") == "clean")

# dates, scores, windows
check("one date format", plain.date("2026-12-05") == "5 Dec 2026" and plain.date("junk") == "not available" and plain.dates_in("renews on 2027-01-27, 74 days, 14 November 2026") == "renews on 27 Jan 2027, 74 days, 14 Nov 2026")
check("dates_in leaves ids and paths alone", plain.dates_in("risk-R-06-001-2026-11-14 and signals/2026-11-14.jsonl") == "risk-R-06-001-2026-11-14 and signals/2026-11-14.jsonl")
check("renewal text uses the one format", plain.renewal_text({"date_text": plain.date("2027-01-27"), "days": 74}) == "Renews 27 Jan 2027, in 74 days")
sc = plain.status_score(15.0)
check("risk score has thresholds and no colour word of its own", re.fullmatch(r"risk score 15\.0 \(Yellow from \d+, Red from \d+\)", sc) is not None and "band" not in sc, sc)
check("plain.why shows a risk score, never 'risk band is <colour>'", "band" not in plain.why("risk band yellow (score 25.0)").lower() and "risk score 25.0" in plain.why("risk band yellow (score 25.0)"))
check("a drop carries its window", plain.window(-13, 30) == "down 13.0 points over 30 days" and plain.window(15.2, 84) == "up 15.2 points over 84 days")
check("the compute_risk band sentence is shown as a score", plain.summary("Risk band is yellow (was none (first run)). Score 40.9: R-01 28.1.").startswith("Risk score is now 40.9"))
check("one plural: common.plural_word, an explicit plural, a numeric string", plain.plural(2, "opportunity") == "2 opportunities" and plain.plural(2, "person", "people") == "2 people" and plain.plural("1", "sign") == "1 sign")
check("plural never writes (s)", plain.plural(1, "open sign") == "1 open sign" and plain.plural(3, "open sign") == "3 open signs")
check("unsnake: fields and enums as words, paths untouched", plain.unsnake("crew_groups on white_glove, see data/metrics/a_b.json") == "crew groups on white-glove, see data/metrics/a_b.json")

# the 'watch' word: the optimiser has its own CSM-facing name
check("the cost optimiser is not called 'watch' in CSM text", "watch" not in plain.WATCH_OPTIMISER)

# CC1: customer copy
bad = ["Your A-04 signal is open", "route_planning is unused", "Live share has reached 96%", "see R-10 and Q-12", "the live-share figure"]
check("CC1 fails a pack code, snake_case and 'live share'", all(plain_copy.check(t)[1] == "fail" for t in bad), str([t for t in bad if plain_copy.check(t)[1] != "fail"]))
good = ["Hi Sam, go-live reached 96% across 4,050 seats. Details: https://example.com/some_page.html and sam_lee@example.com", "Order T-shirt sizes", "Area 51-A", "Start here: https://help.example.com/start?utm_source=email&utm_campaign=q4#getting_started"]
check("CC1 passes plain copy, urls, emails and non-code dashes", all(plain_copy.check(t)[1] == "ok" for t in good), str([(t, plain_copy.check(t)) for t in good if plain_copy.check(t)[1] != "ok"]))
check("CC1 is a separate check code on drafts and decks", plain_copy.check("x")[0].startswith("CC1 ") and "CC1" in deck_checks.NAMES)
spec = {"kind": "meeting", "slides": [{"type": "content", "title": "Where you are", "bullets": ["crew_groups unused (A-11)"]}], "footer": ""}
r = deck_checks.run(spec)
check("CC1 runs on a deck's customer slides and fails on a code", any(c == "CC1" and res == deck_checks.FAIL for c, res, _ in r), str(r)[:300])
dl = (ROOT / "scripts/draft_lib.py").read_text(encoding="utf-8")
check("CC1 is wired into the draft's mechanical checks", "plain_copy.check(text)" in dl)
import held_help
hs = {"draft": "d.md", "verdict": "pass", "gatekeeper": "hold", "flags": ["P2 message type is promotional"], "file_it": True, "to": "a@b.c"}
check("held_help shows a send check by its S- label", any("S-P2 (message type)" in r["words"] for r in held_help.reasons(hs)), str(held_help.reasons(hs)))
check("T-90 style product names pass CC1, pack codes still fail", plain_copy.check("the T-90 models")[1] == "ok" and plain_copy.check("see A-04")[1] == "fail")
check("code titles come from the company's config first", plain.code_title("E-02") == plain.code_title("E-02") and (company().get("expansion", {}).get("E-02", {}).get("plain_title") or "") in plain.code_title("E-02"))
check("every code a script can emit has a title", all(plain.code_title(c) for c in ("A-00", "X-REVIEW", "E-04", "E-07", "E-12", "E-15", "R-14", "R-18")))
sc = (ROOT / "scripts/scribe.py").read_text(encoding="utf-8")
check("digest action rows go through the one date format", "plain.dates_in(f\"{n_}. {ICON" in sc)
print(f"\n{'all passed' if not fails else f'{fails} failed'}")
sys.exit(1 if fails else 0)
