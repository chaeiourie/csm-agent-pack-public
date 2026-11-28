#!/usr/bin/env python3
"""The sentinel's battle card next to each account it touches: weekly page, board, prep-sheet inputs, and the four guards.
Throwaway copy of the repository for the page and board; the real repository for the draft-check fixtures (like test_drafts).
No model: tests/analyst_stub.py stands in for the analysts. Run: python3 tests/test_battlecard.py
Guards: (a) one way only, no account text in a card; (b) the shown text equals week.json word for word; (c) a customer draft that copies a
sentence of a card's talk track or counter-arguments FAILS (D22); (d) an excluded vendor's card is never shown.
"""
import hashlib, json, re, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts")); sys.path.insert(0, str(ROOT / "evals")); sys.path.insert(0, str(ROOT / "tests"))
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))

LABEL = "Market context from the sentinel brief. Not a fact about this customer. For your preparation, not for customer text."
tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "schemas", "signals", "playbooks", "data/inbox", "site"): shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
def run(*args):
    r = subprocess.run([sys.executable, *args], cwd=tmp, capture_output=True, text=True); return r.returncode, r.stdout + r.stderr
def js(rel): p = tmp / rel; return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None
day = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["today_override"]

# a fixture week: the committed three cards, one card with a field missing, one card nobody lists, one card of an excluded vendor
wp = tmp / "data/inbox/brief/week.json"; week = json.loads(wp.read_text(encoding="utf-8")); cards = week["cards"]
del cards[1]["next_step"]
cards.append({**cards[0], "id": "brief-fx-nobody", "vendor": "Nowhere Systems", "title": "Nowhere Systems card nobody lists", "talk_track": "NOBODYTALK a sentence that only that card has in it today.", "customer_question": "NOBODYQUESTION?"})
cards.append({**cards[0], "id": "brief-fx-ombrix", "vendor": "Ombrix", "title": "Ombrix card from an excluded vendor", "talk_track": "TRIOTALK a sentence that only the excluded card has in it today.", "customer_question": "TRIOQUESTION?"})
wp.write_text(json.dumps(week, indent=1), encoding="utf-8")
excluded = json.loads((tmp / "config/company.json").read_text(encoding="utf-8")).get("excluded_vendors") or []
check("fixture: Ombrix is in excluded_vendors", "Ombrix" in [x["name"] if isinstance(x, dict) else x for x in excluded])

rc, o1 = run("scripts/ingest.py"); rc2, o2 = run("scripts/compute_metrics.py")
for p in (tmp / "data/accounts").glob("*.json"):      # one account lists the excluded vendor, so only the exclusion keeps its card out
    a = json.loads(p.read_text(encoding="utf-8"))
    if a["name"] == "Wombat Burrow Irrigation": a["competitors_present"] = list(a.get("competitors_present") or []) + ["Ombrix"]; p.write_text(json.dumps(a), encoding="utf-8")
accs = {json.loads(p.read_text(encoding="utf-8"))["account_id"]: json.loads(p.read_text(encoding="utf-8")) for p in (tmp / "data/accounts").glob("*.json")}
for k in ("adoption", "risk"):
    c = tmp / f"signals/{k}/{day}.candidates.jsonl"
    if c.is_file() and not (tmp / f"signals/{k}/{day}.jsonl").is_file(): shutil.copy(c, tmp / f"signals/{k}/{day}.jsonl")
rc3, o3 = run("scripts/compute_risk.py", "score"); rc4, o4 = run("scripts/rank_actions.py"); rc5, o5 = run("scripts/health_status.py")
rc6, o6 = run("scripts/brief_match.py"); rc7, o7 = run("scripts/build_board.py"); rc8, o8 = run("scripts/weekly_page.py")
check("the pipeline runs in the copy (ingest to weekly page)", rc == rc2 == rc3 == rc4 == rc5 == rc6 == rc7 == rc8 == 0, (o1 + o2 + o3 + o4 + o5 + o6 + o7 + o8)[-400:])

week = json.loads(wp.read_text(encoding="utf-8")); raw = {c["id"]: c for c in week["cards"]}
match = js(f"state/brief/{day}.match.json"); page = (tmp / "site/weekly.html").read_text(encoding="utf-8"); pj = js(f"state/weekly/{day}.page.json"); board = js(f"state/board/{day}.json"); board_html = (tmp / "site/board.html").read_text(encoding="utf-8")
mrows = {i["id"]: i for i in match["items"]}
FIELDS = ("customer_question", "talk_track", "counter_arguments", "why_it_matters", "next_step", "link", "text_source")
src = lambda c: list(c["sources"].values()) if isinstance(c.get("sources"), dict) else (c.get("sources") or None)

# ---- 1. the match carries the card, word for word
rel = [i for i in match["items"] if i["kind"] == "card" and i["relevant"]]
check("match: every relevant card carries all eight fields, copied word for word from week.json", rel and all(all(i[k] == (raw[i["id"]].get(k) or None) for k in FIELDS) and i["sources"] == src(raw[i["id"]]) for i in rel), str([i["id"] for i in rel]))
check("match: a field the card lacks is null", mrows["brief-2026w46-02"]["next_step"] is None and "next_step" in mrows["brief-2026w46-02"])
check("match: the committed cards are relevant and the card nobody lists is not", {"brief-2026w46-01", "brief-2026w46-02", "brief-2026w46-03"} <= {i["id"] for i in rel} and not mrows["brief-fx-nobody"]["relevant"])
rc, out = run("scripts/brief_match.py", "--by-vendor"); check("match: --by-vendor still works and says the excluded card was left out", rc == 0 and "Wrenchly" in out and "excluded vendor (Ombrix)" in out, out[-300:])

# ---- 2. weekly page
touch = {}
for i in rel:
    for a in i["accounts"]: touch.setdefault(a["account_id"], set()).add(i["id"])
shown = {a["account_id"]: a for a in pj["in_order"] + pj["everyone_else"]}
check("page JSON: each account a card touches lists that card's block", all({b["id"] for b in shown[aid]["battle_cards"]} == ids for aid, ids in touch.items()), str({a: [b["id"] for b in shown[a]["battle_cards"]] for a in touch}))
check("page JSON: accounts no card touches have no block", all(not a["battle_cards"] for aid, a in shown.items() if aid not in touch))
blocks = [b for a in shown.values() for b in a["battle_cards"]] + [c["battle_card"] for c in pj["brief"]["relevant"]]
check("page JSON: every block has the label field, exactly", blocks and all(b["label"] == LABEL for b in blocks))
check("(b) word for word: every text in the page JSON equals week.json for that card id", all(all(b[k] == (raw[b["id"]].get(k) or None) for k in FIELDS) and b["sources"] == src(raw[b["id"]]) and b["vendor"] == raw[b["id"]]["vendor"] and b["title"] == raw[b["id"]]["title"] for b in blocks))
check("page JSON: the card's block sits in the brief section with its account list", all(c["battle_card"]["id"] == c["id"] for c in pj["brief"]["relevant"]))
esc = lambda s: re.sub(r"&#x27;", "&#x27;", __import__("html").escape(s, quote=True))
check("page HTML: the label is on every block and uses <details>", page.count(LABEL) == page.count('class="bcard"') >= 2 and page.count("<details>") == page.count('class="bcard"') + page.count('class="bcard fyi"'))
check("page HTML: blocks appear in 'This week, in order' and in the brief section", page.index('data-battlecard="brief-2026w46-01"') < page.index('id="h-b"') < page.rindex('data-battlecard="brief-2026w46-01"') < page.index('id="h-c"'))
b1 = page[page.index('<div class="bcard" data-battlecard="brief-2026w46-01"'):]; b1 = b1[:b1.index("</details></div>")]
c1 = raw["brief-2026w46-01"]
check("page HTML: the customer question is outside <details>, before the talk track", esc(c1["customer_question"]) in b1.split("<details>")[0] and b1.index(esc(c1["customer_question"])) < b1.index(esc(c1["talk_track"])))
check("page HTML: talk track, counter-arguments, next step and the link are inside <details>", all(esc(x) in b1.split("<details>")[1] for x in [c1["talk_track"], c1["counter_arguments"][0], c1["next_step"], c1["link"]]))
check("page HTML: the mirrored brief page is linked when it exists, and the link resolves", 'href="brief/2026/11/week-of-09-november.html#battlecards"' in b1 and (tmp / "site/brief/2026/11/week-of-09-november.html").is_file())
check("page: a card whose field is missing says 'not available' for it", "<b>Next step on the card:</b> not available" in page)
check("page: a card relevant to no account is a title in the brief section and is attached to no account (its text is only in the FYI section)", pj["brief"]["not_relevant_titles"] == ["Nowhere Systems card nobody lists"] and "Nowhere Systems card nobody lists" in page and "NOBODYTALK" not in json.dumps(pj["in_order"] + pj["everyone_else"] + pj["brief"]["relevant"]) and "NOBODYTALK" in page.split('id="h-fyi"')[1].split('id="h-c"')[0])

# ---- 3. board
bacc = board["accounts"]
check("board JSON: each account a card touches lists that card's block, with the label", all({b["id"] for b in bacc[aid]["battle_cards"]} == ids and all(b["label"] == LABEL for b in bacc[aid]["battle_cards"]) for aid, ids in touch.items()))
check("board JSON: the text equals week.json word for word", all(all(b[k] == (raw[b["id"]].get(k) or None) for k in FIELDS) and b["sources"] == src(raw[b["id"]]) for a in bacc.values() for b in a["battle_cards"]))
check("board JSON: accounts no card touches have an empty list", all(a["battle_cards"] == [] for aid, a in bacc.items() if aid not in touch))
check("board HTML: the detail view renders the block (label from the data, details element, mirrored page)", "function bcard(" in board_html and "a.battle_cards" in board_html and "<details>" in board_html and "Customer question:" in board_html and "mirror_page" in board_html)

# ---- 4. prep sheet inputs
import draft_lib, battlecard
mer = next(a for a in accs.values() if a["name"] == "Meridian Quay Building Services")["account_id"]
def tmp_sheet(aid):      # the fact sheet as built in the throwaway copy (its data, its fixture week)
    rc_, o_ = run("scripts/fact_sheet.py", "--account", aid); return js(f"drafts/{day}/{aid}.facts.json"), o_
sheet, sheet_out = tmp_sheet(mer); bc = sheet["battle_cards"]
check("fact sheet: exposes the matched card for the account, with the label", [b["id"] for b in bc] == ["brief-2026w46-01"] and bc[0]["label"] == LABEL and bc[0]["talk_track"] == c1["talk_track"])
check("fact sheet: an account no card touches has an empty list", tmp_sheet(next(a for a in accs if a not in touch))[0]["battle_cards"] == [])
txt = battlecard.as_text(bc)
check("prep section text: label, then the card's own words", LABEL in txt and c1["customer_question"] in txt and c1["talk_track"] in txt and c1["counter_arguments"][0] in txt and c1["next_step"] in txt and c1["link"] in txt)
rc, out = run("scripts/battlecard.py", "--account", mer)
check("battlecard.py --account prints the section for the CSM", rc == 0 and "Battle card for this account" in out and LABEL in out, out[-200:])
check("fact_sheet.py prints the 'Battle card for this account' section with the label", "Battle card for this account" in sheet_out and LABEL in sheet_out and c1["talk_track"] in sheet_out)
def _lines(t): return [l for l in t.splitlines()]
for nm, t in (("as_text", txt), ("fact_sheet.py", sheet_out), ("battlecard.py", out)):
    L = _lines(t); i = L.index("Battle card for this account")
    check(f"prep section ({nm}): the label is the line directly under the section title, before the card title", L[i + 1] == LABEL and next(k for k, l in enumerate(L) if l.startswith("Card: ")) > i + 1)
    check(f"prep section ({nm}): the text_source line is kept", any(l.startswith("Text source: ") for l in L[i:]))
for f in ("meeting-prep", "brief-match"):
    t = (ROOT / f".claude/skills/{f}/SKILL.md").read_text(encoding="utf-8")
    check(f"skill {f}: describes the battle card section, the label and 'never customer-facing'", "battle card" in t.lower() and LABEL in t and re.search(r"never (used in )?customer", t, re.I) is not None)
t = (ROOT / ".claude/agents/engagement-drafter.md").read_text(encoding="utf-8")
check("agent engagement-drafter: copies the card into the prep sheet, never into customer text", "Battle card for this account" in t and LABEL in t and "Never use it in customer-facing text" in t)

# ---- guard a: one way only; no account text in a card
terms = {a["account_id"] for a in accs.values()} | {a["name"] for a in accs.values()}
shown_text = json.dumps([{k: v for k, v in b.items() if k != "label"} for b in blocks] + [b for a in bacc.values() for b in a["battle_cards"]])
check("(a) no account id or account name from data/accounts appears in any card text shown", not [t for t in terms if t and t in shown_text.replace(LABEL, "")], str([t for t in terms if t in shown_text][:3]))
WRITE = re.compile(r"write_text|write_bytes|open\([^)]*[\"'][wax]b?[\"']|shutil\.(copy|move|rmtree)|os\.(remove|rename|unlink)|\.unlink|\.mkdir|git\W+(push|commit|checkout|branch|tag|update-ref|reset|merge|rebase)|\"push\"|'push'", re.I)
bad = [f"{p.name}:{n}" for p in sorted((ROOT / "scripts").glob("*.py")) for n, l in enumerate(p.read_text(encoding="utf-8").splitlines(), 1) if re.search(r"apps/sentinel|sentinel-state|SENTINEL", l) and WRITE.search(l)]
check("(a) no line in scripts/ that names apps/sentinel or the sentinel-state branch also writes, pushes or checks out", not bad, str(bad))
pushes = [p.name for p in sorted((ROOT / "scripts").glob("*.py")) if re.search(r"git\W+push|\"push\"", p.read_text(encoding="utf-8")) and p.name != "test_battlecard.py"]
check("(a) no script pushes anything to any git remote", not pushes, str(pushes))
def tree_hash():
    h = hashlib.sha256()
    for p in sorted((ROOT / "apps/sentinel").rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts: h.update(str(p.relative_to(ROOT)).encode()); h.update(p.read_bytes())
    return h.hexdigest()
refs = lambda: subprocess.run(["git", "for-each-ref", "--format=%(refname) %(objectname)"], cwd=ROOT, capture_output=True, text=True).stdout
before = (tree_hash(), refs())
for args in (["scripts/brief_match.py"], ["scripts/battlecard.py", "--account", mer], ["scripts/fact_sheet.py", "--account", mer], ["scripts/weekly_page.py"], ["scripts/build_board.py"]):
    subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True)
check("(a) running the card scripts changes nothing under apps/sentinel/ and no git ref", (tree_hash(), refs()) == before)

# ---- guard d: excluded vendors
everything = {"match": json.dumps(match), "page json": json.dumps(pj), "page html": page, "board json": json.dumps(board), "board html": board_html, "fact sheets": json.dumps([tmp_sheet(a)[0] for a in list(touch) + [next(a for a in accs if accs[a]["name"] == "Wombat Burrow Irrigation")]])}
check("(d) the excluded vendor's card text appears nowhere: not in the match, the page, the board or any fact sheet", not [k for k, v in everything.items() if "TRIOTALK" in v or "TRIOQUESTION" in v or "brief-fx-ombrix" in v], str([k for k, v in everything.items() if "TRIOTALK" in v]))
wombat = next(a["account_id"] for a in accs.values() if a["name"] == "Wombat Burrow Irrigation")
check("(d) the account that lists the excluded vendor shows only the cards of vendors that are not excluded", all(b["vendor"] != "Ombrix" for b in shown[wombat]["battle_cards"]) and all(b["vendor"] != "Ombrix" for b in bacc[wombat]["battle_cards"]))
check("(d) battlecard.by_account also drops an excluded card handed to it", "brief-fx-ombrix" not in {b["id"] for v in battlecard.by_account({"week": "2026-11-09", "items": [{"id": "brief-fx-ombrix", "kind": "card", "relevant": True, "vendor": "Ombrix", "title": "t", "accounts": [{"account_id": "x"}]}]}).values() for b in v})

# ---- guard c: not in customer emails (D22), in the real repository like test_drafts
from case_lib import by_name, contact, fid, write_draft, RES, SIG
mang = by_name("Mangrove Fibre Installs"); s = draft_lib.fact_sheet(mang["account_id"], day); c = contact(mang)
real = json.loads((ROOT / "data/inbox/brief/week.json").read_text(encoding="utf-8"))["cards"][0]
out_dir = Path(tempfile.mkdtemp()) / day
def draft(name, add="", play="training-invite", **kw):
    body = (f"Hi {c['first_name']},\n\nIf anyone on your team at {mang['name']} is newer to Tallyroot Dispatch, the self-paced introductory course is a good place to start and costs nothing: {RES['res-tallyroot-100']['url']}{add}\n\n"
            f"Would it be useful if I suggested a path after that?{SIG}")
    return write_draft(out_dir, name, mang, c["email"], "A free starting course for your Tallyroot admins", body, play, [fid(s, "Account name"), fid(s, "res-tallyroot-100")], s, **kw)[0]
d21 = lambda p: next((x for x in draft_lib.check_draft(p)["checks"] if x["check"].startswith("D22")), None)
p = draft("ok-clean"); r = d21(p)
check("(c) a customer draft with no card sentence passes D22", r and r["result"] == "ok", str(r))
p = draft("ok-short-fragment", add="\n\nOne system is not the same.")
check("(c) a fragment of fewer than eight words from a counter-argument passes D22", d21(p)["result"] == "ok", str(d21(p)))
p = draft("fail-talk-track", add="\n\n" + real["talk_track"])
check("(c) a customer draft copying a sentence of the talk track FAILS D22", d21(p)["result"] == "fail" and "brief-2026w46-01" in d21(p)["detail"], str(d21(p)))
p = draft("fail-counter", add="\n\n" + real["counter_arguments"][0] + ".")
check("(c) a customer draft copying a counter-argument FAILS D22", d21(p)["result"] == "fail", str(d21(p)))
p = draft("fail-recased", add="\n\n" + real["talk_track"].upper().replace(".", "!"))
check("(c) the comparison ignores case and punctuation", d21(p)["result"] == "fail", str(d21(p)))
rc, out = subprocess.run([sys.executable, "scripts/draft_checks.py", str(p)], cwd=ROOT, capture_output=True, text=True).returncode, subprocess.run([sys.executable, "scripts/draft_checks.py", str(p)], cwd=ROOT, capture_output=True, text=True).stdout
check("(c) draft_checks.py prints the D22 failure and calls the draft a FAIL", "FAIL  D22" in out and "Mechanical checks alone make this a FAIL" in out, out[-300:])
hdr = {"kind": "internal_note", "audience": "ae", "account_id": mang["account_id"], "subject": "s"}
note = out_dir / f"{mang['account_id']}-internal-ae.md"; note.write_text("```json\n" + json.dumps(hdr) + "\n```\n---\nFor the AE: " + real["talk_track"] + "\n", encoding="utf-8")
try: res = draft_lib.check_draft(note); check("(c) an internal note is not held to D22 (it is for colleagues, not the customer)", not any(x["check"].startswith("D22") for x in res["checks"]))
except Exception as e_: check("(c) an internal note is not held to D22", False, str(e_))
check("(c) sentence rule: eight words or more, normalised", battlecard.sentences("Too short here. This one has exactly eight words in it, yes.") == ["this one has exactly eight words in it yes"])

print(f"\n{fails} failed" if fails else "\nall passed"); sys.exit(1 if fails else 0)
