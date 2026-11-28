#!/usr/bin/env python3
"""For your information: brief items that touch none of the CSM's accounts (cards, risk lines, win lines), on the weekly page and the board.
Also: a live-shaped week (cards without "id") shows its talk track on the matched account's battle card, a match file built from an earlier
cut of the same week is rebuilt, and an old week without the new risk/win fields renders "not available". Throwaway copy; no model.
Run: python3 tests/test_fyi.py
"""
import copy, html, json, re, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))

FYI_LABEL = "Market context from the sentinel brief. Not about any of your customers. For your awareness."
tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "schemas", "signals", "playbooks", "data/inbox", "site"): shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
def run(*a):
    r = subprocess.run([sys.executable, *a], cwd=tmp, capture_output=True, text=True); return r.returncode, r.stdout + r.stderr
def js(rel): p = tmp / rel; return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None
day = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["today_override"]
wp = tmp / "data/inbox/brief/week.json"; base = json.loads(wp.read_text(encoding="utf-8"))
esc = lambda s: html.escape(s, quote=True)

def live_week():
    """Shaped like the live week: no card ids, model-written text, risks and wins with the new fields, a field_sources map."""
    w = copy.deepcopy(base)
    for c in w["cards"]: c.pop("id", None)                       # the live cards have no id
    w["cards"].append({"vendor": "Nowhere Systems", "title": "Nowhere card nobody lists", "link": "https://x.example/n", "modules": ["Dispatch"], "tests": ["replace"], "score": 70, "priority": "medium",
                       "why_it_matters": "NWHY it matters to nobody here [S1][S2].", "customer_question": "NQ: who owns it?", "talk_track": "NTALK a sentence only that card carries today.",
                       "counter_arguments": ["NCA one", "NCA two"], "next_step": "NNEXT do the thing.", "text_source": "model",
                       "field_sources": {"talk_track": "template", "next_step": "model"}, "sources": {"S1": "https://x.example/n"}})
    w["risks"] = [{"vendor": "Nowhere Risk Co", "title": "Risk about nobody", "link": "https://x.example/r", "modules": ["Dispatch"], "line": "RLINE a risk line about nobody we serve.",
                   "why_it_matters": "RWHY risk why.", "customer_question": "RQ?", "talk_track": "RTALK risk talk.", "counter_arguments": ["RCA"], "next_step": "RNEXT",
                   "field_sources": {"talk_track": "template"}, "line_source": "model"}]
    w["summary_sources"] = {"S1": "https://sum.example/1", "S2": "https://sum.example/2", "S3": "https://sum.example/3"}
    w["risks"][0]["why_it_matters"] = "RWHY risk why [S3]."
    w["cards"].append({"vendor": "Four Source Co", "title": "Four sources card", "why_it_matters": "FOURWHY cites [S1][S3][S4] and [S2].", "tests": ["replace"], "modules": ["Dispatch"],
                       "sources": {"S1": "https://f.example/1", "S2": "https://f.example/2", "S3": "https://f.example/3", "S4": "https://f.example/4"}})
    w["cards"].append({"vendor": "Gap Co", "title": "Gap sources card", "why_it_matters": "GAPWHY cites [S3] and [S2].", "tests": ["replace"], "modules": ["Dispatch"],
                       "sources": {"S1": "https://g.example/1", "S3": "https://g.example/3"}})
    w["wins"] = [{"vendor": "Nowhere Win Co", "title": "Win about nobody", "link": "https://x.example/w", "modules": ["Access"], "line": "WLINE a win line about nobody we serve.", "line_source": "model"}]
    return w
week = live_week(); wp.write_text(json.dumps(week, indent=1), encoding="utf-8")

def pipeline():
    rcs = [run("scripts/ingest.py")[0], run("scripts/compute_metrics.py")[0]]
    for k in ("adoption", "risk"):
        c = tmp / f"signals/{k}/{day}.candidates.jsonl"
        if c.is_file() and not (tmp / f"signals/{k}/{day}.jsonl").is_file(): shutil.copy(c, tmp / f"signals/{k}/{day}.jsonl")
    rcs += [run(*s.split())[0] for s in ("scripts/compute_risk.py score", "scripts/rank_actions.py", "scripts/health_status.py", "scripts/brief_match.py", "scripts/build_board.py", "scripts/weekly_page.py")]
    return rcs
check("the pipeline runs on a live-shaped week (cards without id)", set(pipeline()) == {0})

match = js(f"state/brief/{day}.match.json"); page = (tmp / "site/weekly.html").read_text(encoding="utf-8"); pj = js(f"state/weekly/{day}.page.json"); board = js(f"state/board/{day}.json"); bhtml = (tmp / "site/board.html").read_text(encoding="utf-8")
mrows = {i["id"]: i for i in match["items"]}
unrel = [i for i in match["items"] if not i["relevant"]]
fyi = pj["brief"]["fyi"]
check("some items are unrelated: the added card, risk and win", len(unrel) >= 3 and {i["kind"] for i in unrel} == {"card", "risk_line", "win_line"}, str([(i["id"], i["kind"]) for i in unrel]))

# ---- the FYI section lists every unrelated item, word for word
check("page JSON: fyi lists exactly the unrelated items (cards, risks and wins), each once", sorted(b["id"] for b in fyi) == sorted(i["id"] for i in unrel))
raw_cards = {c["title"]: c for c in week["cards"]}
nc = next(b for b in fyi if b["title"] == "Nowhere card nobody lists"); nr = next(b for b in fyi if b["kind"] == "risk line"); nw = next(b for b in fyi if b["kind"] == "win line")
same = lambda b, r, fields: all(b[k] == (r.get(k) or None) for k in fields)
check("page JSON: the card's text equals week.json word for word", same(nc, raw_cards["Nowhere card nobody lists"], ("why_it_matters", "customer_question", "talk_track", "counter_arguments", "next_step", "link")))
check("page JSON: the risk's text equals week.json (why it matters is its own, the rest too)", same(nr, week["risks"][0], ("why_it_matters", "customer_question", "talk_track", "counter_arguments", "next_step", "link")))
check("page JSON: a win with no why_it_matters of its own shows its line; absent fields are null", nw["why_it_matters"] == week["wins"][0]["line"] and nw["talk_track"] is None and nw["next_step"] is None)
check("page JSON: every FYI block carries the label, exactly", fyi and all(b["label"] == FYI_LABEL for b in fyi))
check("page JSON: the template-filled fields are flagged generic", nc["generic"] == ["talk_track"] and nr["generic"] == ["talk_track"] and nw["generic"] == [])
check("page JSON: items are ordered by score when they have one (score 70 before the unscored)", fyi[0]["id"] == nc["id"] and nc["score"] == 70)
for b in (nc, nr, nw):
    blk = page[page.index(f'data-fyi="{b["id"]}"'):]; blk = blk[:blk.index("</details></li>")]
    blk = re.sub(r'<sup class="cite"><a [^>]*>(\[S\d+\])</a></sup>|<small class="cite">(\[S\d+\])</small>', lambda m: m[1] or m[2], blk)      # the display of a marker changes, its text does not
    check(f"page HTML ({b['kind']}): vendor, title, label, why it matters and question are outside <details>", all(esc(x) in blk.split("<details>")[0] for x in (b["vendor"], b["title"], FYI_LABEL)) and "Why it matters:" in blk.split("<details>")[0] and "Customer question:" in blk.split("<details>")[0])
    check(f"page HTML ({b['kind']}): the text is there word for word and missing fields say 'not available'",
          all(esc(x) in blk for x in [b["why_it_matters"]] + ([b["customer_question"], b["talk_track"], b["next_step"]] + b["counter_arguments"] if b["talk_track"] else [])) and (b["talk_track"] is not None or blk.count("not available") >= 4))
check("page HTML: the 'generic' tag is next to the template field only", page.count('class="gen"') == 2 and "generic</span>" in page)
check("page HTML: the FYI section comes after the section of items that touch customers and before Everyone else", page.index('id="h-b"') < page.index('id="h-fyi"') < page.index('id="h-c"') and esc("For your information: this week's market") in page)
check("page HTML: the section uses <details> and stays collapsed (no open attribute)", page.count('data-fyi="') == len(fyi) and "<details open" not in page)

# ---- citation markers: a link when the item's sources list has it, small plain text when not; the stored text keeps the marker
blk = page[page.index(f'data-fyi="{nc["id"]}"'):]; blk = blk[:blk.index("</details></li>")]
check("citations: [S1] with a sources list renders a small superscript link (new tab, noopener)", '<sup class="cite"><a href="https://x.example/n" target="_blank" rel="noopener">[S1]</a></sup>' in blk)
check("citations: [S2] with no such source is plain small text, not a link", '<small class="cite">[S2]</small>' in blk and 'href="https://x.example/n" target="_blank" rel="noopener">[S2]' not in blk)
check("citations: the JSON keeps the original text with the markers and carries the sources list", nc["why_it_matters"] == "NWHY it matters to nobody here [S1][S2]." and nc["sources"] == ["https://x.example/n"] and mrows[nc["id"]]["why_it_matters"].endswith("[S1][S2]."))
import battlecard
check("citations: the prep-sheet text links [S1] and leaves [S2]", "[S1](https://x.example/n)[S2]" in battlecard.cite_md(nc["why_it_matters"], nc["source_map"]))
check("citations: html in the text is still escaped", battlecard.cite_html("<b>x</b> [S1]", ["javascript:alert(1)"]) == '&lt;b&gt;x&lt;/b&gt; <small class="cite">[S1]</small>')

def fyi_block(title):
    b = next(x for x in fyi if x["title"] == title); h = page[page.index(f'data-fyi="{b["id"]}"'):]; return b, h[:h.index("</details></li>")]
fb, fh = fyi_block("Four sources card")
check("citations: a card with sources S1..S4 citing [S1][S3][S4] links each to its own URL", all(f'<a href="https://f.example/{n}" target="_blank" rel="noopener">[S{n}]</a>' in fh for n in (1, 2, 3, 4)) and fb["why_it_matters"] == "FOURWHY cites [S1][S3][S4] and [S2].")
gb, gh = fyi_block("Gap sources card")
check("citations: a sources dict with a gap (S1, S3) maps [S3] to S3's URL, not by position; the missing [S2] is plain text", 'href="https://g.example/3" target="_blank" rel="noopener">[S3]' in gh and '<small class="cite">[S2]</small>' in gh and "g.example/1" not in gh.split("[S3]")[0].split("GAPWHY")[1])
rb, rh = fyi_block("Risk about nobody")
check("citations: a risk line citing [S3] links to the week's summary_sources S3", 'href="https://sum.example/3" target="_blank" rel="noopener">[S3]' in rh and rb["source_map"]["S3"] == "https://sum.example/3" and rb["why_it_matters"].endswith("[S3]."))
check("citations: the board renders markers by key from source_map", 'src["S" + m[1]]' in bhtml and all("source_map" in x for x in board["fyi"]))

# ---- never attached to an account, signal, digest line or draft
ids = {i["id"] for i in unrel}; ttl = [i["title"] for i in unrel]; marks = ("NTALK", "NWHY", "NQ:", "NNEXT", "RLINE", "RTALK", "WLINE", "NCA one")
attached = json.dumps([pj["in_order"], pj["everyone_else"], [c for c in pj["brief"]["relevant"]], board["accounts"]])
check("nothing in the FYI section is attached to an account (page accounts, brief relevant list, board accounts)", not [m for m in marks if m in attached] and not [t for t in ids if t in attached])
blob = ""
for sub in ("signals", "actions", "state/health", "state/risk", "drafts"):
    for p in (tmp / sub).rglob("*"):
        if p.is_file() and p.suffix in (".json", ".jsonl", ".md"): blob += p.read_text(encoding="utf-8")
check("nothing is attached to any signal, action, health file, digest or draft", not [m for m in marks + tuple(ids) if m in blob])
check("every unrelated item has no account rows in the match", all(i["accounts"] == [] for i in unrel))
check("the match keeps the full text of unrelated items", mrows[nc["id"]]["talk_track"] == "NTALK a sentence only that card carries today." and mrows[nr["id"]]["field_sources"] == {"talk_track": "template"})
import brief_match
check("the portfolio fingerprint is unchanged: week and sorted account ids only", set(match["fingerprint"]) == {"accounts_sha256", "accounts", "brief_week"})

# ---- the board
check("board JSON: fyi carries the same items, with why it matters and the rest", [b["id"] for b in board["fyi"]] == [b["id"] for b in fyi] and same(next(b for b in board["fyi"] if b["id"] == nc["id"]), raw_cards["Nowhere card nobody lists"], ("why_it_matters", "talk_track", "customer_question", "next_step")))
check("board HTML: the list is in the brief area with its heading", esc("For your information: this week's market") in bhtml)
check("board HTML: each item is a <details> block, text escaped", all(f'data-fyi="{b["id"]}"' in bhtml for b in board["fyi"]) and esc(nc["why_it_matters"]) in bhtml)
check("board: no FYI item is in any account's battle_cards or signals", not [m for m in marks if m in json.dumps({k: [v["battle_cards"], v["signals"]] for k, v in board["accounts"].items()})])

# ---- live shape: no card ids, the talk track shows on the matched account's battle card
card_ids = [i["id"] for i in match["items"] if i["kind"] == "card"]
check("live shape: cards without id get ids by position and none is missing", all(re.match(r"brief-2026-11-09-c\d$", i) for i in card_ids), str(card_ids))
wrenchly = next(i for i in match["items"] if i["vendor"] == "Wrenchly"); tessaloom = next(i for i in match["items"] if i["vendor"] == "Tessaloom")
raw_in = next(c for c in week["cards"] if c["vendor"] == "Wrenchly"); raw_ad = next(c for c in week["cards"] if c["vendor"] == "Tessaloom")
check("live shape: the matched card's text in the match is week.json's (talk track, question, next step)", wrenchly["relevant"] and wrenchly["talk_track"] == raw_in["talk_track"] and wrenchly["customer_question"] == raw_in["customer_question"] and wrenchly["next_step"] == raw_in["next_step"])
acct = next(a for a in pj["in_order"] + pj["everyone_else"] if any(b["id"] == wrenchly["id"] for b in a["battle_cards"]))
bc = next(b for b in acct["battle_cards"] if b["id"] == wrenchly["id"])
check("live shape: the account's battle card on the page shows its talk track, question and next step", bc["talk_track"] == raw_in["talk_track"] and esc(raw_in["talk_track"]) in page and esc(raw_in["next_step"]) in page)
check("live shape: no 'not available' for those fields on a card that has them", f'<b>Talk track:</b> {esc(raw_in["talk_track"])}' in page)

# ---- a match built from an earlier cut of the same week is rebuilt, not served
old = copy.deepcopy(week)
for c in old["cards"]: c.pop("talk_track", None); c.pop("customer_question", None); c.pop("next_step", None)
wp.write_text(json.dumps(old, indent=1), encoding="utf-8"); run("scripts/brief_match.py")
thin = js(f"state/brief/{day}.match.json"); check("stale: the earlier cut's match file has no talk track", all(i["talk_track"] is None for i in thin["items"] if i["kind"] == "card"))
wp.write_text(json.dumps(week, indent=1), encoding="utf-8"); run("scripts/build_board.py"); rc, o = run("scripts/weekly_page.py")        # same week label, now complete; no brief_match run in between
p2 = (tmp / "site/weekly.html").read_text(encoding="utf-8"); pj2 = js(f"state/weekly/{day}.page.json")
check("stale: the page built from the completed week shows the talk track (the old match was rebuilt)", rc == 0 and esc(raw_in["talk_track"]) in p2 and any(b["talk_track"] == raw_ad["talk_track"] for a in pj2["in_order"] + pj2["everyone_else"] for b in a["battle_cards"]), o[-200:])
check("stale: the board JSON also has the new text", js(f"state/board/{day}.json")["fyi"] and any(b["talk_track"] for b in js(f"state/board/{day}.json")["fyi"]))

# ---- an old week: risks and wins without the new fields
wk = copy.deepcopy(base); wk["risks"] = [{"vendor": "Nowhere Risk Co", "title": "Old risk", "link": "https://x.example/r", "modules": ["Dispatch"], "line": "OLDRISK line only."}]
wk["wins"] = [{"vendor": "Nowhere Win Co", "title": "Old win", "link": "https://x.example/w", "modules": ["Access"], "line": "OLDWIN line only."}]
wp.write_text(json.dumps(wk, indent=1), encoding="utf-8"); rcs = [run("scripts/brief_match.py")[0], run("scripts/build_board.py")[0]]; rc, o = run("scripts/weekly_page.py"); p3 = (tmp / "site/weekly.html").read_text(encoding="utf-8")
f3 = js(f"state/weekly/{day}.page.json")["brief"]["fyi"]; orisk = next(b for b in f3 if b["title"] == "Old risk")
check("old week: it renders without error, with 'not available' for each missing field", rc == 0 and set(rcs) == {0} and orisk["talk_track"] is None and "OLDRISK line only." in p3 and p3.count("not available") >= 4, o[-200:])
check("old week: the line stands in for why it matters and nothing is marked generic", orisk["why_it_matters"] == "OLDRISK line only." and all(b["generic"] == [] for b in f3))

print(f"\n{'FAILED' if fails else 'ok'}: {fails} failing")
sys.exit(1 if fails else 0)
