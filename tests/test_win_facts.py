#!/usr/bin/env python3
"""Win facts and open-ticket facts on the fact sheet, D6 and D23 with them, and the two playbook-template rules (no free-standing figure, no cause phrase).
Run: python3 tests/test_win_facts.py    (works in a throwaway copy of the repository; writes nothing in the repository)
"""
import json, os, shutil, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

tmp = Path(tempfile.mkdtemp()); work = tmp / "repo"
shutil.copytree(ROOT, work, ignore=shutil.ignore_patterns(".git", "__pycache__", "worktrees", "dist", "site"))
os.environ["CSM_TODAY"] = "2026-11-14"
sys.path.insert(0, str(work / "scripts"))
import draft_lib, check_playbooks
assert Path(draft_lib.__file__).resolve().is_relative_to(work), "must test the copy"
from common import accounts

day = "2026-11-14"
aid = next(i for i, a in accounts().items() if a["segment"] == "scale" and any((c.get("status") or "Active") == "Active" for c in a.get("contacts") or []))
afile = work / f"data/accounts/{aid}.json"; acct = json.loads(afile.read_text(encoding="utf-8"))
contact = next(c for c in acct["contacts"] if (c.get("status") or "Active") == "Active")
shutil.rmtree(work / "signals/wins", ignore_errors=True)
base = draft_lib.fact_sheet(aid, day)["facts"]
check("the account has a customer-safe activation fact (the win facts follow it)", any(str(f["source"]).endswith("activation_pct") and f["customer_safe"] for f in base))

def write_wins(rows):
    p = work / "signals/wins" / f"{day}.jsonl"; p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
def win(tid, summary, status="confirmed", n=0, ev=None):
    return {"signal_id": f"win-{tid}-{aid}-{n}", "account_id": aid, "account_name": acct["name"], "agent": "win-script", "kind": "win", "trigger_id": tid, "severity": "info",
            "summary": summary, "recommended_play": "momentum-recognise", "confidence": 1.0, "status": status,
            "evidence": ev or [{"source": "telemetry", "record_id": aid, "date": "2026-11-13", "quote": "x"}]}
S1 = ("Activation recovered 12.2 points from its low of 67.8% on 19 September 2026 to 80.0% on 13 November 2026 (8 weeks). "
      "Activated seats went from 882 to 1003 (1300 licensed on 19 September 2026, 1254 on 13 November 2026).")
S3 = "Tickets opened fell across the last 3 7-day buckets: 9 (to 30 October 2026), 6 (to 6 November 2026), 3 (to 13 November 2026)."
S4 = "Latest NPS is 62, at or above the promoter line of 50; no risk signal of medium or higher is open."
S5 = ('Task "Activate the lab seats" (T-77) closed on 1 September 2026. Activation was 70.0% on 2 September 2026 and 78.5% on 27 October 2026, up 8.5 points. Two readings, not a cause.')

# ---- no win file: unchanged apart from nothing
check("no win file: the sheet has no win fact", not any(f["kind"] == "win" for f in base))

# ---- a confirmed win, a candidate and a dismissed one
write_wins([win("W-01", S1), win("W-03", S3, n=1), win("W-04", S4, n=2), win("W-05", S5, n=3), win("W-01", S1, status="dismissed", n=4), win("W-01", S1, status="candidate", n=5)])
facts = draft_lib.fact_sheet(aid, day)["facts"]; w = [f for f in facts if f["kind"] == "win"]
REVIEW = ("success_plan", "success_objective", "success_status", "success_owner", "monthly", "support_summary", "review_error", "deck_names") + __import__("decision_facts").KINDS      # review-deck facts come after everything (scripts/review_facts.py); the decision facts (scripts/decision_facts.py) follow them
nb = [f for f in base if f["kind"] != "ticket" and f["kind"] not in REVIEW]      # ticket facts (open tickets, none, not available) come last, after the win facts
check("existing fact ids and texts are unchanged (win facts only come after them)", facts[:len(nb)] == nb and [f["id"] for f in w][0] == f"F{len(nb) + 1}")
check("win facts are consecutive and come before the open tickets", [f["id"] for f in w] == [f"F{len(nb) + 1 + i}" for i in range(len(w))])
by = lambda tid: [f for f in w if f["trigger_id"] == tid]
check("a candidate or dismissed win adds no fact", {f["signal_id"] for f in w} == {f"win-{t}-{aid}-{n}" for t, n in (("W-01", 0), ("W-03", 1), ("W-04", 2), ("W-05", 3))})
t1 = [f["text"] for f in by("W-01")]
check("W-01: the low with its date, the last reading with its date, the activated counts with dates, the rise",
      "The low was 67.8% on 19 September 2026." in t1 and "The latest reading was 80.0% on 13 November 2026." in t1
      and "882 seats were activated of 1300 licensed on 19 September 2026." in t1 and "1003 seats were activated of 1254 licensed on 13 November 2026." in t1
      and any("recovered 12.2 points" in t for t in t1), str(t1))
check("W-01 facts are customer-safe", all(f["customer_safe"] for f in by("W-01")))
check("W-03 ticket buckets are one customer-safe fact each, with their end dates", len(by("W-03")) == 3 and all(f["customer_safe"] for f in by("W-03")) and "9 in the 7-day period to 30 October 2026" in by("W-03")[0]["text"], str([f["text"] for f in by("W-03")]))
check("general ticket trend facts stay internal", all(not f["customer_safe"] for f in facts if f["kind"] == "trend" and f.get("series") == "tickets_opened"))
check("W-04 NPS is not customer-safe and carries its date", len(by("W-04")) == 1 and not by("W-04")[0]["customer_safe"] and by("W-04")[0]["text"] == "Latest NPS is 62, as of 13 November 2026.", str([f["text"] for f in by("W-04")]))
t5 = by("W-05")
check("W-05: task name with close date and the two readings, none customer-safe", len(t5) == 3 and not any(f["customer_safe"] for f in t5)
      and 'Task "Activate the lab seats" closed on 1 September 2026.' in t5[0]["text"] and "70.0% on 2 September 2026" in t5[1]["text"] and "78.5% on 27 October 2026" in t5[2]["text"] and "up 8.5 points" in t5[2]["text"], str([f["text"] for f in t5]))
check("every not-safe win fact says why", all(f["not_safe_because"] for f in w if not f["customer_safe"]))

# ---- a draft quoting the win passes D6 and D23
ddir = work / "drafts" / day; ddir.mkdir(parents=True, exist_ok=True)
sheet = draft_lib.fact_sheet(aid, day); (ddir / f"{aid}.facts.json").write_text(json.dumps(sheet), encoding="utf-8")
fid = lambda text: next(f["id"] for f in sheet["facts"] if f["kind"] == "win" and f["text"].startswith(text))
def draft(body, used, slug):
    hdr = {"to": contact["email"], "cc": [], "subject": "Activation is up", "account_id": aid, "action_ids": ["x"], "segment": "scale", "play": "none", "message_class": "none/v1/en",
           "deck": None, "facts_used": used, "web_facts": [], "assumptions": [], "csm_must_check": []}
    p = ddir / f"{aid}-{slug}.md"; p.write_text("```json\n" + json.dumps(hdr) + "\n```\n---\n" + body + "\n", encoding="utf-8"); return p
chk = lambda p, pre: next((c for c in draft_lib.check_draft(p)["checks"] if c["check"].startswith(pre)), None)
body = "Hi,\n\nEnrollment has been rising steadily: it recovered 12.2 points from a low of 67.8% on 19 September 2026 to 80.0% on 13 November 2026. Thank you to you and the team.\n\nRegards"
used = [fid("Win W-01"), fid("The low was"), fid("The latest reading was")]
p = draft(body, used, "w1")
check("quoting the win's low and date with the win facts listed passes D6", (chk(p, "D6") or {}).get("result") == "ok", str(chk(p, "D6")))
check("the same draft passes D23 with a win fact and no trend fact", (chk(p, "D23") or {}).get("result") == "ok", str(chk(p, "D23")))
p = draft(body, [], "w2")
check("without the win facts listed, D6 warns (the figures are on the sheet: the verifier lists the ids; WI-33) and D23 fails", (chk(p, "D6") or {}).get("result") == "warn" and (chk(p, "D23") or {}).get("result") == "fail")

# ---- open tickets
acct["tickets"] = (acct.get("tickets") or []) + [{"id": "99001", "created": "2026-11-10", "closed": None, "priority": "P2", "status": "Open", "subject": "Policies not applying", "product": "Tallyroot Dispatch",
                                                  "contact_email": contact["email"], "has_description": True}]
afile.write_text(json.dumps(acct), encoding="utf-8")
facts2 = draft_lib.fact_sheet(aid, day)["facts"]; ot = [f for f in facts2 if f["kind"] == "ticket" and f.get("ticket_id") == "99001" and f.get("open")]
check("an open ticket appears as a not-customer-safe fact with priority, date, subject and contact role",
      len(ot) == 1 and not ot[0]["customer_safe"] and "(P2)" in ot[0]["text"] and "10 November 2026" in ot[0]["text"] and '"Policies not applying"' in ot[0]["text"] and f"role {contact['role']}" in ot[0]["text"], str(ot))
check("the open-ticket fact comes after the win facts", ot and int(ot[0]["id"][1:]) > max(int(f["id"][1:]) for f in facts2 if f["kind"] == "win"))
check("a closed ticket adds no such fact", not any(f.get("open") and f.get("ticket_id") != "99001" and f.get("ticket_id") in {t["id"] for t in acct["tickets"] if t.get("status") != "Open"} for f in facts2))

# ---- no open tickets, and no ticket source
acct["tickets"] = [t for t in acct["tickets"] if t.get("status") != "Open"]; afile.write_text(json.dumps(acct), encoding="utf-8")
f3 = [f for f in draft_lib.fact_sheet(aid, day)["facts"] if f["text"].startswith("Open tickets:")]
check("no open ticket: one not-customer-safe 'none on record' fact with the date", len(f3) == 1 and not f3[0]["customer_safe"] and f3[0]["text"] == "Open tickets: none on record (as of 14 November 2026)", str(f3))
acct["tickets"] = None; afile.write_text(json.dumps(acct), encoding="utf-8")
f4 = [f for f in draft_lib.fact_sheet(aid, day)["facts"] if f["text"].startswith("Open tickets:")]
check("no ticket source: 'not available (no ticket export)', not customer-safe", len(f4) == 1 and not f4[0]["customer_safe"] and f4[0]["text"] == "Open tickets: not available (no ticket export)", str(f4))
check("with an open ticket there is no 'Open tickets:' fact", not any(f["text"].startswith("Open tickets:") for f in facts2))

# ---- the playbook rules
check("a fenced block is ready-made wording", check_playbooks.wording_problems("Say x.\n```text\nHi there\n```"))
check("a Subject line is ready-made wording", check_playbooks.wording_problems("Subject: A note\nSay x."))
check("a greeting line is ready-made wording", check_playbooks.wording_problems("Say x.\nHi {{x}},\nmore") or check_playbooks.wording_problems("Say x.\nHi Sam,\nmore"))
check("a sign-off line is ready-made wording", check_playbooks.wording_problems("Say x.\nCustomer Success, Acme"))
check("a per-account slot is ready-made wording", check_playbooks.wording_problems("Say that {{first_name}} should reply."))
check("plain prose guidance is accepted", check_playbooks.wording_problems("Say what changed with the dated readings, and ask one easy question.") == [])
pdir = work / "playbooks"; src = (pdir / "momentum-recognise.md").read_text(encoding="utf-8")
(pdir / "momentum-recognise.md").write_text(src.replace("## Drafting guidance\n", "## Drafting guidance\nSubject: Hello\n", 1), encoding="utf-8")
out, _ = check_playbooks.problems()
check("problems() reports ready-made wording on a bad playbook", any("Subject line" in o for o in out), str(out))
(pdir / "momentum-recognise.md").write_text(src, encoding="utf-8")
out, _ = check_playbooks.problems()
check("every shipped playbook passes the no-ready-made-wording rule", out == [], str(out))

# ---- the NPS comment is always a fact (finding 3)
import re, subprocess
nps_f = lambda: [f for f in draft_lib.fact_sheet(aid, day)["facts"] if f["text"].startswith("NPS comment")]
g0 = dict(acct.get("gainsight") or {})
for k in draft_lib.NPS_COMMENT_FIELDS + draft_lib.NPS_COMMENT_DATES: g0.pop(k, None)
acct["gainsight"] = g0; afile.write_text(json.dumps(acct), encoding="utf-8"); f5 = nps_f()
check("no comment field in the export: 'NPS comment: not available (the export has no comment field)', internal", len(f5) == 1 and f5[0]["text"] == "NPS comment: not available (the export has no comment field)" and not f5[0]["customer_safe"], str(f5))
acct["gainsight"] = {**g0, "nps_comment": ""}; afile.write_text(json.dumps(acct), encoding="utf-8"); f6 = nps_f()
check("comment field present and empty: 'NPS comment: none on record', internal", len(f6) == 1 and f6[0]["text"] == "NPS comment: none on record" and not f6[0]["customer_safe"], str(f6))
long_c = " ".join(f"w{i}" for i in range(60))
acct["gainsight"] = {**g0, "nps_comment": long_c, "nps_comment_date": "2026-10-20"}; afile.write_text(json.dumps(acct), encoding="utf-8"); f7 = nps_f()
check("comment with text: 'NPS comment on record (<date>): <first 40 words>', internal", len(f7) == 1 and f7[0]["text"].startswith("NPS comment on record (20 October 2026): w0 w1 ") and "w39" in f7[0]["text"] and "w40" not in f7[0]["text"] and not f7[0]["customer_safe"], str(f7))
acct["gainsight"] = g0; afile.write_text(json.dumps(acct), encoding="utf-8")

# ---- fact_sheet.py prints the kind for trend, win and ticket facts, and writes the same JSON
write_wins([win("W-01", S1)])
r = subprocess.run([sys.executable, "scripts/fact_sheet.py", "--account", aid], cwd=work, capture_output=True, text=True, env={**os.environ, "CSM_TODAY": "2026-11-14"})
check("fact_sheet.py ran", r.returncode == 0, r.stderr[-300:])
ls_ = r.stdout.splitlines()
check("win facts print '[win]' after the id", any(re.match(r"\s*F\d+ \[win\]  ", l) for l in ls_), r.stdout[-600:])
check("facts of other kinds print no kind tag", any(re.match(r"\s*F1  Account name", l) for l in ls_))
js_ = json.loads((work / f"drafts/{day}/{aid}.facts.json").read_text(encoding="utf-8"))
check("the JSON written has no bracket in any text and keeps its kinds", all("[win]" not in f["text"] for f in js_["facts"]) and any(f["kind"] == "win" for f in js_["facts"]))

# ---- history_pack trend lines name their window (finding 6)
import history_pack
okl, _ = history_pack.trend_lines({"series": {"activation_pct": {"status": "assessed", "first": {"value": 60, "date": "2026-08-20"}, "last": {"value": 80, "date": "2026-11-13"},
                                   "change": 20, "unit": "points", "points": 14, "window_days": 91, "gaps": [], "direction": "rising", "label": "derived"}}})
check("a trend line says '14 readings in the last 91 days'", len(okl) == 1 and "14 readings in the last 91 days" in okl[0], str(okl))

# ---- win templates: no thanks for the change, no cause (decision A)
bad = []
for n in ("momentum-recognise", "deployment-milestone", "support-win", "advocacy-ask", "success-story", "headroom-plan", "qbr-win-story"):
    t = check_playbooks.load(n)["guidance"]
    if re.search(r"thank\w*(?:\W+\w+){0,6}?\W+(for the|who)\b", t, re.I): bad.append(n + ": thank ... for the/who")
    if n in ("momentum-recognise", "deployment-milestone", "support-win") and re.search(r"thank you to", t, re.I): bad.append(n + ": thank you to")
check("no win template thanks anyone for the change", not bad, str(bad))
check("the support-win guidance reads no meaning into the counts", "do not read meaning" in check_playbooks.load("support-win")["guidance"])
for n in ("momentum-recognise", "deployment-milestone", "support-win", "qbr-win-story"):
    tx = check_playbooks.load(n)["text"]
    if "orange or red risk band" not in tx or "expansion-gate band" in tx or "high-priority ticket" in tx: bad.append(n)
check("the four win playbooks that hold carry the one hold rule", not bad, str(bad))

# ---- W-04 without a response date, and a marketing internal note
S4b = "Latest reading: NPS 62 (response date not in the export), at or above the promoter line of 50; no risk signal of medium or higher is open."
write_wins([win("W-04", S4b, ev=[{"source": "gainsight", "record_id": aid, "date": "2026-11-13", "quote": "NPS 62 in the Gainsight record"}]), win("W-05", S5, n=3)])
fx = draft_lib.fact_sheet(aid, day); w4 = [f for f in fx["facts"] if f["kind"] == "win" and f["trigger_id"] == "W-04"]
check("the W-04 fact says the response date is not in the export and keeps the export date as the record date",
      len(w4) == 1 and w4[0]["text"] == "Latest NPS is 62 (response date not in the export); record date 13 November 2026." and "as of" not in w4[0]["text"], str([f["text"] for f in w4]))
(ddir / f"{aid}.facts.json").write_text(json.dumps(fx), encoding="utf-8")
w5ids = [f["id"] for f in fx["facts"] if f["kind"] == "win" and f["trigger_id"] == "W-05"]
note_hdr = {"kind": "internal_note", "audience": "marketing", "subject": "Success story: the lab seats", "account_id": aid, "action_ids": ["x"], "segment": "scale", "play": "success-story",
            "facts_used": w5ids, "csm_must_check": ["Whether this customer has a policy on being named"]}
note = ('Task "Activate the lab seats" closed on 1 September 2026. Activation was 70.0% on 2 September 2026 and 78.5% on 27 October 2026, up 8.5 points. Two readings, not a cause.\n\n'
        "## Your next steps\n- Ask whether the customer may be named.\n- Add a timeline entry.\n- Log who received the story.\n")
pn = ddir / f"{aid}-internal-marketing.md"; pn.write_text("```json\n" + json.dumps(note_hdr) + "\n```\n---\n" + note, encoding="utf-8")
res = draft_lib.check_draft(pn)
n4 = next((c for c in res["checks"] if c["check"].startswith("N4")), None)
check("a marketing internal note passes the audience check (N4)", n4 and n4["result"] == "ok", str(n4))
check("a marketing internal note has no failing check", not [c for c in res["checks"] if c["result"] == "fail"], str([c for c in res["checks"] if c["result"] == "fail"]))
note_hdr["audience"] = "board"; pn.write_text("```json\n" + json.dumps(note_hdr) + "\n```\n---\n" + note, encoding="utf-8")
check("an unknown audience still fails N4", next(c for c in draft_lib.check_draft(pn)["checks"] if c["check"].startswith("N4"))["result"] == "fail")

shutil.rmtree(tmp, ignore_errors=True)
print("\nall passed" if not fails else f"\n{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)
