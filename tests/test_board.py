#!/usr/bin/env python3
"""The board and the status history, over two run days in a throwaway copy of the repository.
Run: python3 tests/test_board.py   (the repository itself is not written)
History gains one entry per run and never two for a day; a status change between two runs appears under movement with
both states; the page holds every account once; a status profile that renames a state changes the word on the page.
"""
import json, re, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))

tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "schemas", "signals", "data/inbox", "playbooks"):
    shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
def run(*args):
    r = subprocess.run([sys.executable, *args], cwd=tmp, capture_output=True, text=True); return r.returncode, r.stdout + r.stderr
def js(rel): p = tmp / rel; return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None
cfgp = tmp / "config/company.json"; D1 = json.loads(cfgp.read_text(encoding="utf-8"))["today_override"]; D2 = "2026-11-15"
rc, out = run("scripts/ingest.py"); rc2, out2 = run("scripts/compute_metrics.py"); rc3, out3 = run("scripts/compute_risk.py", "score")
check("day 1: ingest, metrics and risk score run in the copy", rc == rc2 == rc3 == 0, (out + out2 + out3)[-300:])

rc, out = run("scripts/build_board.py")
check("the board stops with the reason when today's status file is missing", rc != 0 and "health_status.py" in out, out[-200:])
rc, out = run("scripts/health_status.py"); h1 = js(f"state/health/{D1}.json")
check("health_status still writes its day file and prints its counts line", rc == 0 and set(h1) == {"date", "counts", "notes", "accounts"} and "status counts:" in out.splitlines()[-1 if "note:" not in out else -2], out[-300:])
hist = js("state/health/history.json"); n = len(h1["accounts"])
check("history: one entry per account after the first run", hist and len(hist) == n and all(len(v["runs"]) == 1 for v in hist.values()))
e = next(iter(hist.values()))["runs"][0]
check("history entry: date, status, reasons, score, points, sources (WI-02: what each status rested on)", set(e) == {"date", "status", "reasons", "score", "points", "sources"} and e["date"] == D1)
run("scripts/health_status.py"); hist = js("state/health/history.json")
check("history: a second run on the same day adds nothing", all(len(v["runs"]) == 1 for v in hist.values()))
rc, out = run("scripts/build_board.py"); page = (tmp / "site/board.html").read_text(encoding="utf-8")
check("first day: the board says there is no earlier run instead of inventing movement", rc == 0 and "No earlier run on record" in page and "data-move=" not in page, out)

# an older history: the account moved green -> red on day-13 (outside seven days) and red -> its day-1 state on day 1 (inside)
acc = h1["accounts"]; aid_old = sorted(acc)[0]
hist[aid_old]["runs"] = [{"date": "2026-11-01", "status": "green", "reasons": [], "score": 0, "points": 0}, {"date": "2026-11-05", "status": "red", "reasons": ["risk"], "score": 60, "points": 0}] + hist[aid_old]["runs"]
if hist[aid_old]["runs"][-1]["status"] == "red": hist[aid_old]["runs"][-1]["status"] = "yellow"
(tmp / "state/health/history.json").write_text(json.dumps(hist), encoding="utf-8")

# day 2: the same reviewed signals, one yellow account's band raised to red and one green account's to yellow
cfgp.write_text(cfgp.read_text(encoding="utf-8").replace(f'"today_override": "{D1}"', f'"today_override": "{D2}"'), encoding="utf-8")
for p in list((tmp / "signals").rglob(f"{D1}*")): shutil.copy(p, p.with_name(p.name.replace(D1, D2)))
run("scripts/compute_metrics.py"); rc, out = run("scripts/compute_risk.py", "score")
risk = js(f"state/risk/{D2}.json")
up = sorted(a for a, v in acc.items() if v["status"] == "yellow" and v["reasons"] == ["risk"] and a != aid_old)[0]
gr = sorted(a for a, v in acc.items() if v["status"] == "green" and a != aid_old)[0]
risk["accounts"][up].update(band="red", pending_band=None); risk["accounts"][gr].update(band="yellow", pending_band=None)
(tmp / f"state/risk/{D2}.json").write_text(json.dumps(risk), encoding="utf-8")
rc, out = run("scripts/health_status.py"); h2 = js(f"state/health/{D2}.json"); hist = js("state/health/history.json")
check("day 2: the changed accounts change state", rc == 0 and h2["accounts"][up]["status"] == "red" and h2["accounts"][gr]["status"] == "yellow", out[-300:])
check("history: one more entry per account on the second day, in date order", all([r["date"] for r in v["runs"]][-2:] == [D1, D2] for v in hist.values()) and len(hist[gr]["runs"]) == 2)
run("scripts/health_status.py")
check("history: never two entries for one day", all(len({r["date"] for r in v["runs"]}) == len(v["runs"]) for v in js("state/health/history.json").values()))

rc, out = run("scripts/build_board.py"); page = (tmp / "site/board.html").read_text(encoding="utf-8")
check("the board builds", rc == 0, out)
moves = {(m.group(1), m.group(2)): m for m in re.finditer(r'<li data-move="(since|week)" data-account="([^"]+)" data-from="([^"]*)" data-to="([^"]*)">(.*?)</li>', page)}
lab = json.loads(re.search(r'<script type="application/json" id="data">(.*?)</script>', page, re.S).group(1))["labels"]
m = moves.get(("since", up))
check("since the last run: Yellow -> Red, with both state words", m and m.group(3) == "yellow" and m.group(4) == "red" and f">{lab['yellow']}<" in m.group(5) and f">{lab['red']}<" in m.group(5) and acc[up]["account_name"] in m.group(5))
check("since the last run: Green -> Yellow, and only the accounts that changed", ("since", gr) in moves and {a for k, a in moves if k == "since"} == {up, gr}, str([a for k, a in moves if k == "since"]))
week = [(m.group(2), m.group(3), m.group(4)) for m in re.finditer(r'<li data-move="(week)" data-account="([^"]+)" data-from="([^"]*)" data-to="([^"]*)">', page)]
check("last 7 days: the day-2 changes and the day-1 change are listed; the older green -> red is not",
      {up, gr} <= {a for a, _, _ in week} and [(f, t) for a, f, t in week if a == aid_old] == [("red", hist[aid_old]["runs"][2]["status"])] and len(week) == 3, str(week))
items = re.findall(r'<tr class="item"[^>]*data-account="([^"]+)"', page)
check("the page holds every account once", sorted(items) == sorted(h2["accounts"]) and len(items) == len(set(items)), f"{len(items)} items for {len(h2['accounts'])} accounts")
check("each account's row shows its state as a word", all(re.search(rf'data-account="{a}"[^>]*>.*?<span class="badge [a-z]+">{re.escape(lab[v["status"]])}</span>', page) for a, v in h2["accounts"].items()))
y = [a for a, v in h2["accounts"].items() if v["status"] == "yellow"]
check("yellow is grouped by reason with counts", all(f'data-set-reason="{r}">' in page for r in ("risk", "risk-pending", "support", "adoption"))
      and re.search(rf'data-set-reason="risk">Risk <b>{sum("risk" in h2["accounts"][a]["reasons"] for a in y)}</b>', page))
check("one self-contained file: no external script, stylesheet or font request (the nothing-is-sent chip is true)", not re.search(r"<script[^>]+src=", page) and "fonts.googleapis.com" not in page and "fonts.gstatic.com" not in page and all(re.search(r'rel="icon" href="data:image/svg\+xml,', l) for l in re.findall(r"<link[^>]+>", page)))
check("the embedded data cannot close its script tag", page.count("</script>") == 2)
check("calls: the page never says a call is recorded; it says 'Not saved yet: n calls waiting' in a sticky bar with 'Copy for Claude'", "Not saved yet: " in page and "Copy for Claude" in page and 'id="callbar"' in page and re.search(r"\.callbar\{position:(fixed|sticky)", page) and not re.search(r"[Rr]ecorded below|your call recorded|Copy commands", page))
check("calls: the lines are /tell <account> is <status> because <reason>, and the dropdown starts on 'It should be...' with Disagree disabled until chosen",
      "`/tell ${clean(a.name)} is ${L[to]}`" in page and "' because '" in page and '<option value="">It should be...</option>' in page and 'id="dis" disabled>Disagree</button>' in page and "'Disagree: record ' + L[v]" in page and 'class="btn primary" type="button" id="dis"' not in page)
rc, out = run("scripts/feedback_text.py", "--dry", f"{acc[up]['account_name']} is red because they asked for the contract")
check("the line the board builds is one /tell accepts", rc == 0 and "would record" in out and "red" in out, out)
rc, out = run("scripts/status_feedback.py", up, "agree")
check("status_feedback.py without --confirm records nothing: it says what it would record", rc == 0 and "Would record" in out and "recorded:" not in out, out)
rc, out = run("scripts/status_feedback.py", up, "agree", "--confirm")
check("status_feedback.py records an agree once the CSM confirms", rc == 0 and "recorded" in out, out)


# top five, renewal context, plain words, next step, glossary, the JSON behind the page (rank_actions run on day 2)
rc, out = run("scripts/rank_actions.py"); q = js("actions/queue.json")
check("rank_actions runs in the copy", rc == 0 and q and q["date"] == D2, out[-200:])
allq = sorted((a for a in q["actions"] if a["state"] == "open" and a["in_digest"]), key=lambda a: a["rank"])
reg7 = [a["action_id"] for a in allq if not a.get("budget_exempt")][:7]      # WI-06: the daily limit's 7, plus every action outside the limit (budget_exempt)
allq = [a for a in allq if a["action_id"] in reg7 or a.get("budget_exempt")]; n_ex = sum(1 for a in allq if a.get("budget_exempt"))
openq = []
for a_ in allq:      # the top 5 lists ACCOUNTS, each led by its highest-ranked action
    if a_["account_id"] not in [x["account_id"] for x in openq]: openq.append(a_)
openq = openq[:7 + n_ex]      # config ranking.daily_digest: the same number as the digest, plus the exempt ones
first = openq[0]; (tmp / f"drafts/{D2}").mkdir(parents=True, exist_ok=True)
(tmp / f"drafts/{D2}/{first['account_id']}-reminder.md").write_text("x", encoding="utf-8"); (tmp / f"drafts/{D2}/{openq[1]['account_id']}.prep.md").write_text("INTERNAL", encoding="utf-8")
rc, out = run("scripts/build_board.py"); page = (tmp / "site/board.html").read_text(encoding="utf-8"); bj = js(f"state/board/{D2}.json")
check("the board also writes state/board/<day>.json with the top five, accounts and glossary", rc == 0 and bj and bj["day"] == D2 and {"top5", "accounts", "glossary", "movement", "counts"} <= set(bj), out[-200:])
_ng = [x for x in bj["accounts"].values() if x["status"] in ("yellow", "red")]
_why0 = " ".join(subprocess.run([sys.executable, "scripts/why.py", _ng[0]["name"], "--day", D2], cwd=tmp, capture_output=True, text=True).stdout.split()) if _ng else ""      # WI-30, before a status profile renames the words
top = bj["top5"]; sec = re.search(r'<ol class="top5">(.*?)</ol>', page, re.S)
check("top list: up to daily_digest (7) accounts, each once, in the order of their top open in-digest action; each account's other actions are short lines under it", [t["account_id"] for t in top] == [a["account_id"] for a in openq] and sec and sec.group(1).count("<li ") == len(openq) <= 7 + n_ex and all(len(t["also"]) == sum(x["account_id"] == t["account_id"] for x in allq) - 1 for t in top)
      and sec.group(1).count('class="t-also') == sum(len(t["also"]) for t in top), str([t["rank"] for t in top]))
check("the counts and the jump search come before the Today list (first screen)", page.index('id="h-states"') < page.index('id="jump"') < page.index('id="h-top"') < page.index('id="h-acc"'))
check("top 5 line: verb phrase, account, reason, renewal date and days read from the record",
      all(t["step"] and t["reason"] and t["account_name"] in sec.group(1) and (t["renewal_date_text"] is None or (t["renewal_date_text"] in t["renewal"] and f"in {int(t['days_to_renewal'])} days" in t["renewal"])) for t in top)
      and all(js(f"data/metrics/{t['account_id']}.json")["days_to_renewal"] == t["days_to_renewal"] for t in top if t["days_to_renewal"] is not None))
li = re.findall(r'<li [^>]*data-top="[^"]+">(.*?)</li>', page, re.S)
check("top 5 line: a link to the draft or prep sheet when the file exists, 'no draft yet' when not",
      f'href="../drafts/{D2}/{first["account_id"]}-reminder.md"' in li[0] and f'href="../drafts/{D2}/{openq[1]["account_id"]}.prep.md"' in li[1] and all(re.search(r'data-art="(none|not-run)"', x) for x in re.findall(r'<li [^>]*data-top="[^"]+">', page)[2:]) and "No draft" not in li[0], str(li[0])[-300:])
# labels by kind, verdict beside a draft or note
nd = tmp / f"drafts/{D2}"; a0, a1 = first["account_id"], openq[1]["account_id"]
hdr = lambda kind_fields: "```json\n" + json.dumps({"account_id": "x", "subject": "s", **kind_fields}) + "\n```\n---\nbody\n"
(nd / f"{a0}-reminder.md").write_text(hdr({"to": "a@b.example", "message_class": "m/v1/en"}), encoding="utf-8")
(nd / f"{a1}-internal-competitive-defence.md").write_text(hdr({"kind": "internal_note", "audience": "ae"}), encoding="utf-8")
import hashlib
for nm, vd in ((f"{a0}-reminder", "pass"), (f"{a1}-internal-competitive-defence", "fail")):
    (nd / f"{nm}.verdict.json").write_text(json.dumps({"verdict": vd, "draft_sha256": hashlib.sha256((nd / f"{nm}.md").read_bytes()).hexdigest()}), encoding="utf-8")
rc, out = run("scripts/build_board.py"); page = (tmp / "site/board.html").read_text(encoding="utf-8"); li = re.findall(r'<li [^>]*data-top="[^"]+">(.*?)</li>', page, re.S)
check("top 5 labels a draft by kind: 'Draft email' for a customer email, 'Internal note (for the AE)' for a note", ">Draft email</a>" in li[0] and ">Internal note (for the AE)</a>" in li[1] and "Prep sheet" not in li[0], li[0][-300:] + li[1][-300:])
check("top 5 shows the verifier's verdict next to a draft or note: checked, failed check", 'data-verdict="checked">(checked)' in li[0] and 'data-verdict="failed check">(failed check)' in li[1])
(nd / f"{a0}-reminder.md").write_text(hdr({"to": "a@b.example", "message_class": "m/v1/en"}) + "edited", encoding="utf-8")
rc, out = run("scripts/build_board.py"); li = re.findall(r'<li [^>]*data-top="[^"]+">(.*?)</li>', (tmp / "site/board.html").read_text(encoding="utf-8"), re.S)
check("a draft edited after its check reads 'not checked yet'", 'data-verdict="not checked yet">(not checked yet)' in li[0])
for aud, word in (("support", "for support"), ("self", "for you")):
    (nd / f"{a1}-internal-competitive-defence.md").write_text(hdr({"kind": "internal_note", "audience": aud}), encoding="utf-8")
    rc, out = run("scripts/build_board.py"); check(f"an internal note for audience {aud} reads 'Internal note ({word})'", f">Internal note ({word})</a>" in (tmp / "site/board.html").read_text(encoding="utf-8"))
(nd / f"{a1}-internal-competitive-defence.md").unlink(); (nd / f"{a1}-internal-competitive-defence.verdict.json").unlink()
(nd / f"{a0}-reminder.md").write_text("x", encoding="utf-8"); (nd / f"{a0}-reminder.verdict.json").unlink()
rc, out = run("scripts/build_board.py")
plain_text = lambda x: re.sub(r"<[^>]+>", " ", re.sub(r"<span class=\"tag\"[^>]*>.*?</span>", "", x))
check("top 5 sentences carry no trigger codes; the code is only a small tag", all(not re.search(r"\b[ARE]-\d\d\b", plain_text(x)) for x in li) and all('class="tag"' in x for x in li))
sigs = [s for a in bj["accounts"].values() for s in a["signals"]]
check("every signal line carries renewal context", sigs and all(s["renewal"] and any(w in s["renewal"] for w in ("Renews", "not available", "Contract anniversary", "Renewal or anniversary")) for s in sigs))
check("a call or ticket signal carries that record's date", any(any(d.startswith("Call on 20") for d in s["evidence_dates"]) for s in sigs) and any(any(d.startswith("Ticket ") and " on 20" in d for d in s["evidence_dates"]) for s in sigs))
check("signal text and why lines have no trigger codes and no decimal scores in CSM-facing wording",
      all(not re.search(r"\b[ARE]-\d\d\b|Score \d|\(score", s["plain"]) for s in sigs) and all(not re.search(r"\b[ARE]-\d\d\b|\(score|threshold", w) for a in bj["accounts"].values() for w in a["why"]))
check("one word, status: the detail shows the risk score as a plain number with its thresholds and no risk band word", "<small>Risk score</small>" in page and "<small>Risk band</small>" not in page and "D.risk_thresholds" in page and bj["risk_thresholds"] and all("risk_score" in a for a in bj["accounts"].values()))
byid = {t["account_id"] for t in openq}
check("each account row has a Next step: its top open action, or 'Nothing needed'",
      all(a["next_step"] for a in bj["accounts"].values()) and any(a["next_step"] == "Nothing needed" for a in bj["accounts"].values()) and page.count('class="next"') == len(bj["accounts"])
      and all(bj["accounts"][t["account_id"]]["next_step"] == t["step"] for t in top if t["rank"] == min(x["rank"] for x in q["actions"] if x["account_id"] == t["account_id"] and x["state"] == "open")))
check("footer glossary names every state and both segments", all(w in page.split('aria-label="Glossary"')[1] for w in (lab["red"], lab["yellow"], lab["green"], lab["green_expansion"], "White glove", "Scale")))
check("the account list is a table with a caption that scrolls with the page, not in its own box", '<table class="acc"' in page and "<caption>" in page and "max-height:760px" not in page)
sys.path.insert(0, str(tmp / "scripts")); import plain as P
check("plain.summary strips codes and scores", P.summary("Risk band is yellow (was none (first run)). Score 40.9: R-01+R-12 28.1; R-07 12.8.") == "Risk score is now 40.9 (Yellow from 20, Red from 50). First run, no earlier score."
      and P.summary("X has two open high-severity adoption signals A-02 and A-15: activation is 39.3% at day 62.") == "X has two open high-severity adoption signals: activation is 39.3% at day 62."
      and P.summary("one open signal, A-04: activation fell 13.0 points") == "one open signal: activation fell 13.0 points")
check("plain.renewal_text says 'not available' for a missing record", P.renewal_text({"date": None, "date_text": None, "days": None}) == "renewal date not available" and P.verb("nope") == "Review this signal")

# ---- the redesign (WI-30, WI-24, WI-52): run state, held state from held.py, the honest call flow, the first screen, accessibility hooks
page = (tmp / "site/board.html").read_text(encoding="utf-8"); bj = js(f"state/board/{D2}.json")
check("not run: with no tracked scan the run line says the analysts have not run and absence is not good news", "Analysts not run yet" in page and "absence here is not good news" in page and bj["run"]["state"] == "not-run")
check("every Today item carries ARR from the account record and the queue's 'Ranked #n because' sentence, numbered by the queue's own rank (one list on every surface, WI-23)",
      bj["top5"] and all(t["arr"]["text"] and t["ranked_because"].startswith(f"Ranked #{t['rank']} because") and f'<span class="rank" aria-hidden="true">{t["rank"]}</span>' in page for t in bj["top5"])
      and all(t["arr"]["amount"] == (js(f"data/accounts/{t['account_id']}.json").get("arr") or {}).get("amount") for t in bj["top5"]) and all(f"ARR {t['arr']['text']}" in x for t, x in zip(bj["top5"], li)))
check("every account in the page data carries arr, a main reason and a short renewal", all({"arr", "main_reason", "renews_short"} <= set(a) for a in bj["accounts"].values()))
check("no 'recorded' for a pending call: the page says 'Not saved yet' and never 'Recorded below' or 'your call recorded'", "Recorded below" not in page and "your call recorded" not in page and "Not saved yet" in page)
check("the call flow: the 'It should be' select starts empty with a visible label and Disagree starts disabled", '<label for="should">It should be<select id="should">${others}</select>' in page and '<option value="">It should be...</option>' in page and 'id="dis" disabled>' in page)
check("the only copy is a /tell line for Claude (no terminal command on the page); Clear all asks first",
      "function feedbackLine(" in page and "`/tell ${clean(a.name)} is ${L[to]}`" in page and 'id="cmds"' not in page and "status_feedback.py" not in page.split("<script")[0] and "confirm(`Clear all" in page and "Undo" in page)
check("the CSM's saved call (WI-10) shows in the account row and in the drawer, beside the unchanged computed status",
      '<small class="yourcall">' in (ROOT / "scripts/build_board.py").read_text(encoding="utf-8") and 'data-your-call="1"' in page and "the computed status is unchanged" in page)
check("the detail: a dialog with Back, Prev/Next, Escape and #account= deep links, leading with '<status> because', with /why and /prep copy lines (qbr for white glove)",
      'role="dialog"' in page and 'id="dBack"' in page and 'id="dPrev"' in page and "Escape" in page and "'#account=' + encodeURIComponent(id)" in page and "because:</b>" in page and "`/prep ${a.name} qbr`" in page and "fromHash();" in page)
check("accessibility: a <main> landmark, a skip link, a table caption, a combobox search and isolated names", '<main id="main"' in page and 'class="skip" href="#main"' in page and "<caption>" in page and 'role="combobox"' in page and 'role="listbox"' in page and "<bdi>" in page)
check("the search folds accents and matches the segment and status words", "normalize('NFD')" in page and "SEG[a.segment]" in page)
check("filters: segment, renews within 90 days, on watch only, a sort, a live count with Clear filters and an empty state", all(x in page for x in ('id="fseg"', 'id="frenew"', 'id="fwatch"', 'id="fsort"', 'id="clearF"', "Show all ${N}")))
z = [st for st, n in bj["counts"].items() if not n]
check("a zero-count tile is aria-disabled, the others are not", all(bool(re.search(rf'data-set-state="{st}" aria-pressed="false" aria-disabled="true"', page)) == (not n) for st, n in bj["counts"].items()))
check("rare sections are collapsed with a count in the summary", '<details class="rare" id="register"><summary><h2 id="h-reg">' in page and '<details class="rare" id="moved">' in page and "<details open" not in page)
# held: a gatekeeper hold beside the first item's draft
hd = {"account_id": a0, "to": "a@b.example", "subject": "Your renewal", "message_class": "m/v1/en", "segment": "scale", "play": "renewal-t120"}
(nd / f"{a0}-reminder.md").write_text(hdr(hd), encoding="utf-8")
(nd / f"{a0}-reminder.verdict.json").write_text(json.dumps({"verdict": "pass", "draft_sha256": hashlib.sha256((nd / f"{a0}-reminder.md").read_bytes()).hexdigest()}), encoding="utf-8")
req = {"to": ["a@b.example"], "subject": "Your renewal", "body": "b"}; (nd / f"{a0}-reminder.send_request.json").write_text(json.dumps(req), encoding="utf-8")
(nd / f"{a0}-reminder.review.json").write_text(json.dumps({"account_id": a0, "verdict": "hold", "recipient_country": "Sweden", "recorded_as": "hold (flags)", "flags": ["P3 x", "P8 y"],
    "checks": [{"id": "P3", "result": "flag", "reason": "country 'Sweden' is not in config/compliance.json"}, {"id": "P8", "result": "flag", "reason": "not confirmed"},
               {"id": "V3", "result": "ok", "reason": "holiday calendar not verified", "blocks_send": True}, {"id": "R2", "result": "ok", "reason": ""}]}), encoding="utf-8")
rc, out = run("scripts/build_board.py"); page = (tmp / "site/board.html").read_text(encoding="utf-8"); li = re.findall(r'<li [^>]*data-top="[^"]+">(.*?)</li>', page, re.S)
tk = hashlib.sha256(json.dumps(req, sort_keys=True).encode()).hexdigest()[:16]
check("a held review shows a Held state on its Today item, with its count, never '(checked)'", rc == 0 and re.search(rf'data-art="held" data-top="{a0}"', page) and "Held: 3 things to fix · do not send as is" in li[0] and "(checked)" not in li[0], li[0][-400:])
check("held: each problem in plain words with who fixes it and what to say; the ok-but-blocking V3 is listed; the check shows as S-V3 with its plain name",
      "The recipient&#x27;s country has no rule in the compliance settings (Sweden)." in li[0] and "Who fixes it:" in li[0] and "add the compliance rule for Sweden" in li[0] and "it still stops the send" in li[0] and re.search(r'>S-V3 \([^<]+\)</span>', li[0]) and '>R2</span>' not in li[0] and 'S-R2' not in li[0])
check("held: the item says it can be sent by hand after fixing", "You can send it by hand after fixing it." in li[0] and "You can send this by hand after fixing these" in li[0])
hs = page.split('id="h-held"', 1)[1].split("</section>", 1)[0] if 'id="h-held"' in page else ""
hm = re.search(r'<li data-held-msg="[^"]*"><div class="t-main">(.*?)</div>', hs, re.S)
check("held: a Held messages section names it by account and subject, never by its hash", bool(hm) and "Your renewal" in hm.group(1) and h2["accounts"][a0]["account_name"] in hm.group(1) and tk not in hm.group(1), hs[:300])
rc, out = run("-c", "import sys; sys.path.insert(0, 'scripts'); import held, today; print('\\n'.join(held.lines())); print('TODAY', today.held_lines() == held.lines())")
check("held.py is the one list: today.py's held lines are held.py's, named by account and subject, with how to record the decision",
      rc == 0 and "TODAY True" in out and f'{h2["accounts"][a0]["account_name"]}: "Your renewal"' in out and f'say "ticket {tk} discarded"' in out and "Held: 3 things to fix" in out, out[-400:])
rc, out = run("scripts/held_help.py")
check("held_help.py explains the same hold in the same plain words", rc == 0 and "Held: 3 things to fix" in out and "add the compliance rule for Sweden" in out, out[-400:])
check("after a call the Copy for Claude button is inside the panel (the sticky bar sits under the drawer) and focus goes there", 'id="copyHere"' in page and "const b = $('#copyHere'); b && b.focus" in page)
# a hold on a draft whose verifier row is not a pass, and a review with no draft beside it: held_help.py, held.py and today.py all list both
a1_ = openq[1]["account_id"]; nb_ = f"{a1_}-orphan"
(nd / f"{nb_}.send_request.json").write_text(json.dumps({"to": ["o@b.example"], "subject": "Orphan subject", "body": "o"}), encoding="utf-8")
(nd / f"{nb_}.review.json").write_text(json.dumps({"account_id": a1_, "verdict": "hold", "recorded_as": "hold (flags)", "checks": [{"id": "V5", "result": "flag", "reason": "written to recently"}]}), encoding="utf-8")
(nd / f"{a0}-reminder.verdict.json").write_text(json.dumps({"verdict": "fail", "draft_sha256": "x"}), encoding="utf-8")
rc, hh = run("scripts/held_help.py"); rc2, tl = run("scripts/today.py", "--no-write"); rc3, hl = run("scripts/held.py")
check("held_help.py, held.py and today.py agree: a hold beside a draft that failed its check, and a review with no draft, are listed by all three",
      all("Your renewal" in x and "Orphan subject" in x for x in (hh, tl, hl)) and hh.count("Held by gatekeeper-hold") == 2, hh[-600:])
(nd / f"{a0}-reminder.verdict.json").write_text(json.dumps({"verdict": "pass", "draft_sha256": hashlib.sha256((nd / f"{a0}-reminder.md").read_bytes()).hexdigest()}), encoding="utf-8")
(nd / f"{nb_}.review.json").unlink(); (nd / f"{nb_}.send_request.json").unlink()
# an older day's hold drops off the run day's list
od = tmp / "drafts/2026-11-01"; od.mkdir(parents=True, exist_ok=True)
(od / "x-old.send_request.json").write_text(json.dumps({"to": ["q@b.example"], "subject": "Old subject", "body": "q"}), encoding="utf-8")
(od / "x-old.review.json").write_text(json.dumps({"account_id": a0, "verdict": "hold", "recorded_as": "hold", "checks": [{"id": "V5", "result": "flag", "reason": "r"}]}), encoding="utf-8")
rc, hl = run("scripts/held.py"); rc2, hla = run("scripts/held.py", "--every-day")
check("held.py lists the run day's holds only (an older day's hold drops off; --every-day shows it)", "Old subject" not in hl and "Old subject" in hla and "Your renewal" in hl, hl[-300:])
shutil.rmtree(od)
# a review the gatekeeper passed, kept by release.py only because automatic sending is off: ready to send by hand, not held
(nd / f"{a0}-reminder.review.json").write_text(json.dumps({"account_id": a0, "verdict": "release", "recorded_as": "hold (class m/v1/en is not graduated)", "flags": [],
    "checks": [{"id": "P3", "result": "ok", "reason": ""}, {"id": "R2", "result": "ok", "reason": ""}]}), encoding="utf-8")
rc, out = run("scripts/build_board.py"); page = (tmp / "site/board.html").read_text(encoding="utf-8"); li = re.findall(r'<li [^>]*data-top="[^"]+">(.*?)</li>', page, re.S); bj = js(f"state/board/{D2}.json")
rc2, hl = run("scripts/held.py"); rc3, hh = run("scripts/held_help.py")
check("auto-send off is not a hold: the item reads 'Ready for you to send by hand: automatic sending is off', nothing to fix, not counted as held",
      re.search(rf'data-art="ready" data-top="{a0}"', page) and "Ready for you to send by hand: automatic sending is off" in li[0] and "Held:" not in li[0] and "Nobody" not in page
      and bj["held"] == [] and bj["run"]["drafts"]["held"] == 0 and 'id="h-held"' not in page and "Your renewal" not in hl and "gatekeeper-hold" not in hh, li[0][-300:])
(tmp / f"drafts/{D2}/{a0}-reminder.review.json").unlink()
# a tracked, finished scan: the run line says it ran; the queue's own order is final and its ranked_because is shown
rc, out = run("scripts/run_tracker.py", "start", "daily"); tf = tmp / f"state/run_tracker/{D2}.daily.json"; t_ = json.loads(tf.read_text(encoding="utf-8"))
ids = re.findall(r'^\s*\("(\w+)", "', (tmp / "scripts/run_tracker.py").read_text(encoding="utf-8").split("DAILY = [", 1)[1].split("]", 1)[0], re.M)
t_["steps"] = {i: {"status": "done"} for i in ids}; tf.write_text(json.dumps(t_), encoding="utf-8")
qj = js("actions/queue.json"); ins = [a for a in qj["actions"] if a["state"] == "open" and a["in_digest"]]
qj["actions"].remove(ins[1]); qj["actions"].insert(0, ins[1]); ins[1]["ranked_because"] = "Ranked #1 because the briefing put it first."
(tmp / "actions/queue.json").write_text(json.dumps(qj), encoding="utf-8")
rc, out = run("scripts/build_board.py"); page = (tmp / "site/board.html").read_text(encoding="utf-8"); bj = js(f"state/board/{D2}.json")
check("ran: a finished tracked scan reads 'Today's scan ran' with drafts by state and 'Nothing was sent'", rc == 0 and "Today's scan ran for" in page and "Nothing was sent." in page and bj["run"]["state"] == "ran", out[-200:])
check("the queue's own order is final (no re-ranking) and its ranked_because is shown as written", bj["top5"][0]["account_id"] == ins[1]["account_id"] and bj["top5"][0]["ranked_because"] == "Ranked #1 because the briefing put it first." and "Ranked #1 because the briefing put it first." in page)
(tmp / f"signals/expansion/{D2}.jsonl").rename(tmp / f"signals/expansion/{D2}.jsonl.off")
rc, out = run("scripts/build_board.py"); bj = js(f"state/board/{D2}.json")
check("'not checked' vs 'checked, none found': a kind with no reviewed file is listed as not checked", rc == 0 and bj["kinds"]["expansion"] != "reviewed" and "expansion" in bj["unreviewed"] and bj["kinds"]["risk"] == "reviewed" and "checked, none found" in (tmp / "site/board.html").read_text(encoding="utf-8"))
(tmp / f"signals/expansion/{D2}.jsonl.off").rename(tmp / f"signals/expansion/{D2}.jsonl"); run("scripts/build_board.py")

# ---- the remainders (WI-24/WI-30 round 2): commands that exist, overdue dates, sparkline ends, the notes below the counts, one register
sys.path.insert(0, str(ROOT / "scripts")); import held as HELD_SRC
ref = (ROOT / ".claude/skills/command-reference/SKILL.md").read_text(encoding="utf-8")
slash = {p_.stem for p_ in (ROOT / ".claude/commands").glob("*.md")}
says = [x[2] for x in list(HELD_SRC.CHECKS.values()) + [HELD_SRC.GENERIC]] + [HELD_SRC.RECHECK, HELD_SRC.RESEND]
scripts_named = {m for t in says for m in re.findall(r"python3 (scripts/\w+\.py)", t)}
slash_named = {m for t in says for m in re.findall(r"(?<![\w/])/([a-z][a-z-]+)\b", t)}
check("every 'what to do' in held.py names a script in the command reference or a real slash command, never a phrase with no command behind it",
      scripts_named and all(x.split("/")[1] in ref for x in scripts_named) and slash_named <= slash and not any(re.search(r'\bSay "', t) for t in says),
      str(sorted(x for x in scripts_named if x.split("/")[1] not in ref)) + str(sorted(slash_named - slash)))
check("P8 points to confirm_recipients.py propose and confirm; P3 to the account's country or the protected compliance file, asking first",
      "confirm_recipients.py propose" in HELD_SRC.CHECKS["P8"][2] and "confirm_recipients.py confirm" in HELD_SRC.CHECKS["P8"][2]
      and "config/compliance.json" in HELD_SRC.CHECKS["P3"][2] and "asks you before changing it" in HELD_SRC.CHECKS["P3"][2])
rc, out = run("-c", "import sys; sys.path.insert(0, 'scripts'); import build_board as b; print(repr(b.overdue('Ask the AE to set up a call by 22 Sep 2026', '2026-11-20'))); print(repr(b.overdue('Outcome due 31 August 2026', '2026-11-14'))); print(repr(b.overdue('Set up a call by 22 Dec 2026', '2026-11-20'))); print(repr(b.overdue('no date here', '2026-11-20')))")
ov = out.strip().splitlines()[-4:] if rc == 0 else []
check("UI-017: a 'by <date>' or 'due <date>' before the run date reads 'Overdue since <date>: do this now'; a later date or none adds nothing",
      ov == ["'Overdue since 22 Sep 2026: do this now'", "'Overdue since 31 Aug 2026: do this now'", "''", "''"], out[-300:])
bsrc = (ROOT / "scripts/build_board.py").read_text(encoding="utf-8")
check("UI-017: the overdue line is shown on Today cards, watch cards, the account row and the drawer",
      bsrc.count('if t["overdue"]') == 1 and 'if w["overdue"]' in bsrc and 'if a["overdue"]' in bsrc and "${a.overdue ?" in bsrc)
(tmp / "data/trends").mkdir(parents=True, exist_ok=True)      # one stored trend line (the docs/HISTORY.md format), so the sparkline has values to show
(tmp / f"data/trends/{up}.json").write_text(json.dumps({"account_id": up, "as_of": D2, "direction": "worsening", "direction_why": "Activation fell 15.2 points (13 readings over 84 days).",
    "series": {"activation_pct": {"status": "assessed", "label": "derived", "unit": "points", "points": 13, "span_days": 84, "spark": [92.7, 92.1, 90.5, 88.0, 85.2, 80.1, 77.5],
    "first": {"date": "2026-08-21", "value": 92.7}, "last": {"date": "2026-11-13", "value": 77.5}}}}), encoding="utf-8")
rc, out = run("scripts/build_board.py"); page = (tmp / "site/board.html").read_text(encoding="utf-8"); bj = js(f"state/board/{D2}.json")
sp = [a for a in bj["accounts"].values() if "<svg" in (a["trend_html"] or "")]
check("UI-020 / UI-029: every sparkline has its two end dots, and the drawer names the window first and both end values from the trend file",
      len(sp) == 1 and bj["accounts"][up]["spark_text"] == "84-day trend of activation: 92.7% on 21 Aug 2026 to 77.5% on 13 Nov 2026 (13 readings), derived" and all(a["trend_html"].count("<circle") == 2 and re.match(r"\d+-day trend of .+: [\d.]+% on .+ to [\d.]+% on .+, derived", a["spark_text"]) for a in sp)
      and "data-spark-text" in page and all(not a["spark_text"] for a in bj["accounts"].values() if a not in sp), str([a["spark_text"] for a in sp][:2]))
ib, ie = page.find('id="h-states"'), page.find('<nav class="anchors"')
(tmp / f"data/trends/{up}.json").unlink()
check("phone: the coverage and data notes sit in a <details> below the counts (open by default, closed on a phone, opened for print), with WI-02's lines unchanged inside",
      'id="datanotes" open>' in page and ib < page.find('id="datanotes"') < ie and "Coverage: " in page.split('id="datanotes"', 1)[1].split("</details>", 1)[0]
      and "matchMedia('(max-width:760px)').matches) dn.open = false" in page and "details.rare, #datanotes" in page)
check("no '(s)' plurals left in the board's own sentences or held.py's", "(s)" not in re.sub(r"\(s\)\s*=>|\$\(s\)|\(s, ", "", bsrc.split('PAGE = r"""', 1)[0]) and "(s)" not in (ROOT / "scripts/held.py").read_text(encoding="utf-8")
      and "change(s)" not in out, out[-200:])
rc, out = run("scripts/today.py"); s9 = out.split("Renewal risk register: rows", 1)[1].split("\n## ", 1)[0] if "Renewal risk register: rows" in out else ""
rc2, cl = run("-c", "import sys; sys.path.insert(0, 'scripts'); import risk_register as r; reg, note = r.current(); print(r.count_line(reg, note))")
check("UI-021: /today's register section starts with the same count line the board shows (risk_register.current), never 'No risk register' beside a board that has one",
      rc == 0 and rc2 == 0 and " ".join(cl.strip().splitlines()[-1].split()) in " ".join(s9.split()) and "No risk register for" not in s9, s9[:300])

(tmp / "config/status_profile.json").write_text(json.dumps({"settings": {"health": {"labels": {"yellow": "Watch", "green_expansion": "Grow now"}}}}), encoding="utf-8")
rc, out = run("scripts/build_board.py"); page = (tmp / "site/board.html").read_text(encoding="utf-8")
check("a status profile that renames a state: the page uses the new word everywhere", rc == 0 and '<span class="badge warn">Watch</span>' in page and ">Yellow<" not in page and ">Green + expansion<" not in page and ">Grow now<" in page
      and '<option value="yellow">Watch</option>' in page)
m = re.search(rf'<li data-move="since" data-account="{up}".*?</li>', page)
check("movement uses the renamed word too", m and ">Watch<" in m.group(0))
# WI-29: no tag on the board is a bare code (R-10, A-14 ...): each reads "Plain title [code]"
_real = subprocess.run([sys.executable, "scripts/build_board.py"], cwd=str(Path(__file__).resolve().parent.parent), capture_output=True, text=True)
_bare = re.findall(r'<span class="tag"[^>]*>[RAQWTE]-\d\d</span>', (Path(__file__).resolve().parent.parent / "site/board.html").read_text(encoding="utf-8"))
check("the real board builds, and its tags are never bare pack codes", _real.returncode == 0 and _bare == [], (_real.stderr[-300:], _bare[:3]))
# WI-30: the account panel says what would change the status, in /why's own words (why.change_lines), under the "because"
_non_green = [a for a in bj["accounts"].values() if a["status"] in ("yellow", "red")]
_wc = _non_green[0]["would_change"] if _non_green else []
check("WI-30: every account in the page data carries 'would_change' lines; a non-green demo account has at least one real move", bool(_non_green) and all(isinstance(a.get("would_change"), list) and a["would_change"] for a in bj["accounts"].values()) and any(("would be" in x or "makes it" in x or "needs" in x) for x in _wc), str(_wc)[:200])
check("WI-30: the board's lines are the ones /why prints under 'What would change it' (one source)", _wc and all(" ".join(x.split())[:60] in _why0 for x in _wc), _why0[-300:])
check("WI-30: the detail panel has a 'What would change it' heading right after the 'because' line, escaped like the rest",
      'data-would-change="1"><h3>What would change it</h3>' in page and page.index("because:</b>") < page.index("What would change it</h3>") < page.index("<h3>Why</h3>") and "${esc(w)}" in page[page.index("What would change it</h3>"):page.index("<h3>Why</h3>")])

# WI-55: "Today's top N" counts what is listed (cards plus their grouped "also" lines), so it never says 7 over 6 cards
mt = re.search(r"Today's top (\d+), in order", page); n_cards = len(re.findall(r'<li class="card" data-art=[^>]*data-top=', page)); n_also = page.count('class="t-also small"')
check("WI-55: 'Today's top N' equals the cards listed plus their grouped also-lines (not a fixed 7 over fewer cards)", bool(mt) and int(mt.group(1)) == n_cards + n_also and n_cards > 0, (mt and mt.group(0), n_cards, n_also))
check("WI-55: the sparkline says its scale in its title and label (own range, not 0 to 100)", "line scaled to its own range, not 0 to 100" in bsrc and "<title>{e(title)}</title>" in bsrc and 'aria-label="{e(title)}"' in bsrc)
check("WI-55: the Green + expansion tile is drawn green (the exp tone uses the ok colours, with a border)", ".tile.exp{background:var(--ok-soft);color:var(--ok)" in page and "green_expansion:'exp'" in page)

# WI-52: touch targets: on a coarse pointer the nav links and the skip link reach 44 px like buttons and tabs
coarse = re.search(r"@media \(pointer:coarse\)\{(.*?)\}\s*(?:\n|\})", page, re.S)
coarse_css = coarse.group(1) if coarse else ""
mh = re.search(r"([^{}]*)\{min-height:44px\}", coarse_css); inl = re.search(r"([^{}]*)\{display:inline-flex;align-items:center\}", coarse_css)
check("WI-52: the coarse-pointer rule gives .anchors a and .skip a 44px min-height and centres their text (inline-flex)",
      bool(mh and inl) and all(sel in mh.group(1).split(",") and sel in inl.group(1).split(",") for sel in (".anchors a", ".skip")), coarse_css[:300])
shutil.rmtree(tmp.parent, ignore_errors=True)
print(f"\n{fails} failed" if fails else "\nall passed"); sys.exit(1 if fails else 0)

