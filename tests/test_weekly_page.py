#!/usr/bin/env python3
"""The one page for the week (scripts/weekly_page.py), the CSM's note as a fact, and one internal note per audience.
Two throwaway copies of the repository: the one-CSV weekly path, and the full export (data/inbox) daily path.
Run: python3 tests/test_weekly_page.py
"""
import json, re, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))

def make():
    tmp = Path(tempfile.mkdtemp()) / "repo"
    for d in ("scripts", "config", "schemas", "signals", "playbooks", "data/inbox"): shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
    return tmp
def runner(tmp):
    def run(*args):
        r = subprocess.run([sys.executable, *args], cwd=tmp, capture_output=True, text=True); return r.returncode, r.stdout + r.stderr
    return run
def js(tmp, rel): p = tmp / rel; return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None

# ---------------------------------------------------------------- the one-CSV weekly path
tmp = make(); run = runner(tmp); day = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["today_override"]
for k in ("risk", "adoption", "expansion"):
    for p in (tmp / f"signals/{k}").glob(f"{day}*"): p.unlink()
rc, out = run("scripts/weekly.py", str(ROOT / "tests/fixtures/weekly_rich.csv"))
check("weekly: the last step in the printed Next list is the weekly page", rc == 0 and "scripts/weekly_page.py" in out.split("Next, in this order:")[1], out[-300:])
for k in ("risk", "adoption"):      # stand in for the analysts: the candidates become the reviewed file
    c = tmp / f"signals/{k}/{day}.candidates.jsonl"
    if c.is_file(): shutil.copy(c, tmp / f"signals/{k}/{day}.jsonl")
for s in ("scripts/compute_risk.py score", "scripts/rank_actions.py", "scripts/health_status.py"): run(*s.split())
q = js(tmp, "actions/queue.json"); health = js(tmp, f"state/health/{day}.json")
nd = tmp / f"drafts/{day}"; nd.mkdir(parents=True, exist_ok=True)
order_accts = []
for a in sorted((a for a in q["actions"] if a["state"] == "open"), key=lambda a: a["rank"]):
    if a["account_id"] not in order_accts: order_accts.append(a["account_id"])
first = order_accts[0]
hdr = lambda f: "```json\n" + json.dumps({"account_id": first, "subject": "s", **f}) + "\n```\n---\nbody\n"
(nd / f"{first}-internal-ae.md").write_text(hdr({"kind": "internal_note", "audience": "ae"}), encoding="utf-8"); (nd / f"{first}.prep.md").write_text("INTERNAL", encoding="utf-8")
rc, out = run("scripts/weekly_page.py"); page = (tmp / "site/weekly.html").read_text(encoding="utf-8") if (tmp / "site/weekly.html").is_file() else ""; pj = js(tmp, f"state/weekly/{day}.page.json")
check("page: it runs and writes state/weekly/<date>.page.json and site/weekly.html", rc == 0 and pj and page, out[-300:])
inorder = [a["account_id"] for a in pj["in_order"]]
check("page: section (a) lists ACCOUNTS (each once) in the order of their top action, at most 7", inorder == order_accts[:7] and len(set(inorder)) == len(inorder) <= 7, str(inorder))
check("page: sections are in the stated order", [page.index(x) for x in ('id="h-a"', 'id="h-b"', 'id="h-c"', 'id="h-d"')] == sorted(page.index(x) for x in ('id="h-a"', 'id="h-b"', 'id="h-c"', 'id="h-d"')) and "This week, in order" in page and "Everyone else" in page and "What I could not check" in page)
check("page: every account is shown once, above or in the Everyone else table", sorted(inorder + [a["account_id"] for a in pj["everyone_else"]]) == sorted(health["accounts"]))
a0 = pj["in_order"][0]
check("page: each account has status in words, one or two reasons with where each came from, and renewal text", all(a["status_word"] and 1 <= len(a["reasons"]) <= 2 and all(r["from"] and r["text"] for r in a["reasons"]) and a["renewal"]["text"] for a in pj["in_order"]))
check("page: a reason from the CSM's note says 'from your note'", any("from your note" in r["from"] for a in pj["in_order"] for r in a["reasons"]) and "from your note" in page)
check("page: links to the account's files, each with a check result", {x["label"] for x in a0["artefacts"]} >= {"Internal note (for the AE)", "Prep sheet"} and all(x["check"] for x in a0["artefacts"]) and f'href="../drafts/{day}/{first}-internal-ae.md"' in page)
text = re.sub(r"<[^>]+>", " ", re.sub(r"<span class=\"tag\"[^>]*>.*?</span>", "", page))
check("page: no trigger code in a sentence (only small tags) and no decimal score", not re.search(r"\b[ARE]-\d\d\b", text) and not re.search(r"\bscore \d", text, re.I))
b = pj["brief"]; match = js(tmp, f"state/brief/{day}.match.json")
check("page: the relevant brief items are the match file's relevant ones", b["available"] and {c["id"] for c in b["relevant"]} == {i["id"] for i in match["items"] if i["relevant"]})
check("page: every relevant card carries accounts, and 'Market context' is on each", all(c["accounts"] for c in b["relevant"]) and page.count('class="ctx">Market context') == len(b["relevant"]))
check("page: the cards that touch no account are one line of titles under 'Not relevant to your customers this week'", ("Not relevant to your customers this week" in page) == bool(b["not_relevant_titles"]) and all(t in page.replace("&amp;", "&").replace("&#x27;", "'") for t in b["not_relevant_titles"][:2]))
gap = pj["could_not_check"]["lines"]
code = "import json, weekly; from common import load_json; print(json.dumps(weekly.gap_block(load_json('state/capabilities.json'))))"
theirs = json.loads(subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, 'scripts'); " + code], cwd=tmp, capture_output=True, text=True).stdout)
check("page: 'What I could not check' is weekly.py's own gap block, from the same table", [l.strip() for l in theirs if "full list" not in l] == gap and gap and all(g.replace("'", "&#x27;") in page for g in gap))
check("page: the same page also written for a re-run, no traceback", run("scripts/weekly_page.py")[0] == 0)
(tmp / f"state/brief/{day}.match.json").unlink()
rc, out = run("scripts/weekly_page.py"); page2 = (tmp / "site/weekly.html").read_text(encoding="utf-8")
check("page: with no brief match it says 'not available' instead of inventing cards", rc == 0 and "not available: no brief match" in page2)
(tmp / f"actions/queue.json").unlink()
rc, out = run("scripts/weekly_page.py"); pj2 = js(tmp, f"state/weekly/{day}.page.json")
check("page: with no ranked action list section (a) says so and everyone is in the table", rc == 0 and pj2["in_order"] == [] and "not available: no ranked action list" in (tmp / "site/weekly.html").read_text(encoding="utf-8") and len(pj2["everyone_else"]) == len(health["accounts"]))

# ---------------------------------------------------------------- wording (f7)
import plain
r9 = "Renewal on 2027-01-31 is 36 days away (inside the T-60 gate). No renewal record in this file: confirm the renewal conversation has started."
check("wording: the renewal gate text is plain words", plain.summary(r9) == "Renews in 36 days; no renewal record in this file: confirm the renewal conversation has started." and "T-60" not in plain.summary(r9))
check("wording: no 'inside the T-' text anywhere on the page", "inside the T-" not in page and not re.search(r"\bT-\d+ gate", text))
check("wording: a line under the section title explains the order", "Ordered by what needs doing first, not by status" in page and page.index('id="h-a"') < page.index("Ordered by what needs doing first") < page.index('id="h-b"'))
import weekly_page as WP
check("wording: exposure reads 'competes with X, which this customer owns / does not own'", WP.exposure_text({"exposed_products": ["Tallyroot Dispatch"]}) == "competes with Tallyroot Dispatch, which this customer owns" and WP.exposure_text({"exposed_products": [], "competes_with": ["Tallyroot Dispatch"]}) == "competes with Tallyroot Dispatch, which this customer does not own" and WP.exposure_text({}) == "" and "Exposed:" not in page)
check("wording: the top signal's own sentence stands in for 'risk band is ...'", WP.top_signal_text([{"trigger_id": "R-BAND", "plain": "Risk band is yellow.", "severity": "low"}, {"trigger_id": "R-01", "plain": "A rival was named.", "severity": "medium", "kind": "risk"}, {"trigger_id": "R-09", "plain": "Renews soon.", "severity": "low", "kind": "risk"}]) == "A rival was named." and WP.top_signal_text([]) is None)
check("wording: no 'Everyone else' row says only 'risk band is'", not any(a["reason"].startswith("risk band is") for a in pj["everyone_else"]), str([a["reason"] for a in pj["everyone_else"]][:5]))

# ---------------------------------------------------------------- the full export (daily run)
t2 = make(); r2 = runner(t2)
for s in ("scripts/ingest.py", "scripts/compute_metrics.py", "scripts/compute_risk.py score", "scripts/rank_actions.py", "scripts/health_status.py"): r2(*s.split())
rc, out = r2("scripts/weekly_page.py"); p2 = js(t2, f"state/weekly/{day}.page.json")
check("daily export: the page builds with more accounts and never more than seven in order", rc == 0 and p2 and 0 < len(p2["in_order"]) <= 7 and len(p2["everyone_else"]) > 5, out[-300:])

# ---------------------------------------------------------------- the CSM's note is a fact
sc = [a for a in (tmp / "data/accounts").glob("*.json") if json.loads(a.read_text(encoding="utf-8")).get("csm_notes")]
aid = sc[0].stem; acc = json.loads(sc[0].read_text(encoding="utf-8"))
sheet = subprocess.run([sys.executable, "scripts/fact_sheet.py", "--account", aid], cwd=tmp, capture_output=True, text=True)
fs = json.loads((tmp / f"drafts/{day}/{aid}.facts.json").read_text(encoding="utf-8")); cf = [f for f in fs["facts"] if f["kind"] == "csm_note"]
check("fact sheet: the CSM's note is a numbered fact with source csm_note, record id and date", cf and cf[0]["id"].startswith("F") and cf[0]["source"] == "csm_note" and cf[0]["record_id"] and cf[0]["date"] == day and not cf[0]["customer_safe"], str(cf))
check("fact sheet: the printed list shows the CSM's note", "CSM's note" in sheet.stdout)
note = cf[0]["note_text"]; words = note.split(); quote = " ".join(words[:5])
base = {"kind": "internal_note", "audience": "self", "subject": "s", "account_id": aid, "action_ids": ["x"], "segment": acc["segment"], "play": "competitive-defence", "facts_used": [cf[0]["id"]], "csm_must_check": ["x"]}
def note_file(name, body, **over):
    p = tmp / f"drafts/{day}/{name}.md"; p.write_text("```json\n" + json.dumps({**base, **over}) + "\n```\n---\n" + body + "\n\nYour next steps\n- [ ] one\n- [ ] two\n- [ ] three\n", encoding="utf-8"); return p
def res(p, code):
    subprocess.run([sys.executable, "scripts/draft_checks.py", str(p)], cwd=tmp, capture_output=True, text=True)
    return next((c for c in json.loads(Path(str(p)[:-3] + ".checks.json").read_text(encoding="utf-8"))["checks"] if c["check"].startswith(code)), None)
ok = note_file(f"{aid}-internal-self", f'Reported in the CSM\'s note: "{quote}".')
r = res(ok, "N8"); check("draft_checks: a short quote from the CSM's note beside 'reported in the CSM's note' passes N8", r and r["result"] == "ok", str(r))
bad = note_file(f"{aid}-internal-zz", f'Look at this: "{quote}".')
r = res(bad, "N8"); check("draft_checks: the same quote without the wording fails N8", r and r["result"] == "fail", str(r))
attr = note_file(f"{aid}-internal-yy", f'The customer said "{quote}" (reported in the CSM\'s note).')
r = res(attr, "N8"); check("draft_checks: a quote attributed to the customer fails N8", r and r["result"] == "fail", str(r))
bad.unlink(); attr.unlink()
r = res(ok, "N7"); check("draft_checks: one internal note per audience: no N7 warning for a lone note", r is None or r["result"] != "warn", str(r))
second = note_file(f"{aid}-internal-renewal-t120", "Second note for the same audience.")
r = res(ok, "N7"); check("draft_checks: two internal notes for the same account and audience warn (N7)", r and r["result"] == "warn" and "renewal-t120" in r["detail"], str(r))
second.unlink(); other = note_file(f"{aid}-internal-support", "A support note.", audience="support")
r = res(ok, "N7"); check("draft_checks: a note for another audience (a support escalation) does not warn", r is None or r["result"] != "warn", str(r))
print(f"\n{fails} failed" if fails else "\nall passed"); sys.exit(1 if fails else 0)
