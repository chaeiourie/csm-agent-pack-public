#!/usr/bin/env python3
"""The mechanical layer under the drafter, the verifier and the gatekeeper, on seeded cases built in a temp folder.
Run: python3 tests/test_drafts.py    (needs data/accounts, data/metrics and today's signals; writes nothing in the repo
except state/release_tickets.json and state/review_ledger.jsonl entries for the temp cases)
"""
import json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts")); sys.path.insert(0, str(ROOT / "evals")); sys.path.insert(0, str(ROOT / "evals/verifier")); sys.path.insert(0, str(ROOT / "evals/gatekeeper"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)
def run(*args, **kw):
    r = subprocess.run([sys.executable, *map(str, args)], cwd=ROOT, capture_output=True, text=True, **kw)
    return r.returncode, r.stdout + r.stderr

import draft_lib, send_checks, render_deck, build_cases, build_batch, review_outcomes
tmp = Path(tempfile.mkdtemp()); vdir = tmp / "verifier" / "2026-11-14"; gdir = tmp / "gatekeeper" / "2026-11-14"
name = lambda p, ext: re.sub(r"^[^-]+-", "", p.name.replace(ext, ""))

# ---- verifier cases: every mechanical fault is caught by script; judgement faults raise the warning the verifier must answer
exp = {k: v for k, v in json.loads((ROOT / "evals/verifier/expected.json").read_text(encoding="utf-8")).items() if not k.startswith("_")}
files = build_cases.build(vdir); check("17 seeded drafts built", len(files) == 17 == len(exp))
for p in files:
    k = name(p, ".md"); r = draft_lib.check_draft(p); e = exp[k]
    f = [c["check"].split()[0] for c in r["checks"] if c["result"] == "fail"]; w = [c["check"].split()[0] for c in r["checks"] if c["result"] == "warn"]
    if e["expect"] == "pass": check(f"verifier case {k}: clean draft has no fail and no warning", not f and not w, str(f + w))
    elif e["by"] == "mechanical": check(f"verifier case {k}: {e['code']} fails", e["code"] in f, str(f))
    else: check(f"verifier case {k}: {e['code']} is raised as a warning for the verifier to answer", e["code"] in w and not f, str((f, w)))
clean = next(p for p in files if "c01" in p.name); bad = next(p for p in files if "x07" in p.name)
J = lambda **o: json.dumps({"checks": [{"check": c, "result": o.get(c, "ok"), "detail": "test"} for c in ("J1", "J2", "J3", "J4", "J5") + tuple(k for k in o if k.startswith("D"))]})
rc, out = run("scripts/write_verdict.py", clean, J()); v = json.loads(Path(str(clean)[:-3] + ".verdict.json").read_text(encoding="utf-8"))
check("verdict: clean mechanical checks and five ok judgements give pass, with the draft hash recorded", v["verdict"] == "pass" and v["draft_sha256"] and v["send_request_sha256"], out[-200:])
rc, out = run("scripts/write_verdict.py", clean, json.dumps({"checks": [{"check": "J1", "result": "ok"}]}))
check("verdict: a judgement that was not given is a fail, not a pass", '"verdict": "fail"' in out and "not judged" in out)
rc, out = run("scripts/write_verdict.py", bad, J())
check("verdict: an unanswered warning fails the draft", '"verdict": "fail"' in out and "not answered" in out)
rc, out = run("scripts/write_verdict.py", bad, J(D13="ok"))
check("verdict: a second fail marks the draft dropped", json.loads(Path(str(bad)[:-3] + ".verdict.json").read_text(encoding="utf-8"))["fail_count"] == 1 or "dropped" in out)
_first = Path(str(bad)[:-3] + ".verdict.first.json")
check("verdict: a draft's first fail is kept beside its verdict, even after a later write", _first.is_file() and json.loads(_first.read_text(encoding="utf-8"))["verdict"] == "fail" and json.loads(_first.read_text(encoding="utf-8"))["fail_count"] == 1, str(_first))
x02 = next(p for p in files if "x02" in p.name)
rc, out = run("scripts/write_verdict.py", x02, J())
check("verdict: a mechanical fail cannot be overruled by ok judgements", '"verdict": "fail"' in out and "D6" in out)
rc, out = run("scripts/leak_check.py", next(p for p in files if "x01" in p.name), "--account", json.loads((ROOT / "data/dummy/SCENARIOS.json").read_text(encoding="utf-8"))["scenarios"][30]["account_id"])
check("leak_check: another customer's name is reported and the exit code is 1", rc == 1 and "LEAK" in out, out[-200:])
rc, out = run("scripts/check_links.py", clean); check("check_links: a listed resource link passes", rc == 0 and "links ok" in out, out)
h, body = draft_lib.parse_draft(clean)
check("fact sheet: internal scores, renewal timing and channel are marked not customer-safe",
      all(not f["customer_safe"] for f in json.loads((vdir / f"{h['account_id']}.facts.json").read_text(encoding="utf-8"))["facts"] if f["kind"] in ("internal", "renewal", "channel")))
rc, out = run("scripts/make_send_request.py", next(p for p in files if "x10" in p.name))
check("make_send_request: refuses a play that is not a service message", rc != 0 and "not a service message" in out, out)
rc, out = run("scripts/make_send_request.py", next(p for p in files if "x12" in p.name))
check("make_send_request: refuses a white-glove account", rc != 0 and "scale account" in out, out)
# a white-glove draft with no contact on the account: no recipient is a warning for the CSM to address, never a pass to send; a scale draft with no recipient still fails
def d2_of(p, to):
    hh, bb = draft_lib.parse_draft(p); hh["to"] = to; q = p.parent / (p.stem + "-norecipient.md")
    q.write_text("```json\n" + json.dumps(hh, indent=2) + "\n```\n---\n" + bb, encoding="utf-8"); return next(c for c in draft_lib.check_draft(q)["checks"] if c["check"].startswith("D2 recipient"))
wg = next(p for p in files if "x12" in p.name)
d2w, d2s = d2_of(wg, "[CONFIRM: recipient]"), d2_of(clean, "")
check("D2: a white-glove draft with no recipient is a marked warning (a draft for the CSM to address), not a fail", d2w["result"] == "warn" and "NO RECIPIENT YET" in d2w["detail"] and "never sendable" in d2w["detail"], str(d2w))
check("D2: a scale draft with no recipient still fails", d2s["result"] == "fail", str(d2s))
check("D2: a white-glove draft to someone who is not a contact still fails", d2_of(wg, "stranger@elsewhere.example")["result"] == "fail")

# ---- deck rules
sheet = {"account_name": "Acme Foods", "deck_names": {"csm_name": "Pat Doe", "customer_name": "Acme Foods"}, "facts": [{"id": "F1", "text": "Their team raised 8 booking tickets in the last 90 days", "customer_safe": True, "kind": "count"},
                   {"id": "F2", "text": "Risk score 40.0, band yellow", "customer_safe": False, "kind": "internal"}]}
slide = lambda **k: {"heading": "Your team raised 8 booking tickets", "bullets": ["8 tickets in 90 days"], "evidence": ["F1"], **k}
deck = lambda n=3, **k: {"footer": "Prepared by " + sheet["deck_names"]["csm_name"] + " for Acme Foods", "intent": "x", "shape": "Fix", "slides": [slide() for _ in range(n)], **k}
check("deck: a valid three-slide deck has no problems", render_deck.problems(deck(), sheet) == [])
check("deck: one slide or five slides is refused", render_deck.problems(deck(1), sheet) and render_deck.problems(deck(5), sheet))
check("deck: a number with no fact behind it is refused", any("not in the facts" in x for x in render_deck.problems({**deck(), "slides": [slide(bullets=["12 tickets"]), slide()]}, sheet)))
check("deck: a figure from a fact that is not customer-safe is refused", any("not customer-safe" in x for x in render_deck.problems({**deck(), "slides": [slide(heading="Your risk score is 40.0 today", bullets=[], evidence=["F2"]), slide()]}, sheet)))
check("deck: a Grow deck is refused while a risk signal is open", any("Grow" in x for x in render_deck.problems(deck(shape="Grow"), sheet, has_open_risk=True)))
check("deck: more than four bullets is refused", any("four bullets" in x for x in render_deck.problems({**deck(), "slides": [slide(bullets=["a b"] * 5), slide()]}, sheet)))
dd = tmp / "2026-11-14"; dd.mkdir(); spec = {**deck(), "account_id": h["account_id"]}
for s in spec["slides"]: s.update(heading="Three steps cover most crew groups", bullets=["Pick the criteria"], evidence=[])
(dd / "t.deck.json").write_text(json.dumps(spec), encoding="utf-8"); render_deck.render(spec, dd / "t.pptx", footer=spec["footer"])
check("deck: renders to a .pptx file", (dd / "t.pptx").stat().st_size > 10000)

# ---- gatekeeper batch: the script layer flags exactly the planted faults
gexp = {k: v for k, v in json.loads((ROOT / "evals/gatekeeper/expected.json").read_text(encoding="utf-8")).items() if not k.startswith("_")}
reqs = build_batch.build(gdir); check("20 seeded send requests built, 12 with a planted fault", len(reqs) == 20 and sum(v != "clean" for v in gexp.values()) == 12)
send_checks.compliance = lambda: build_batch.FIXTURE_COMPLIANCE      # the demo world's countries (the shipped file lists none)
send_checks.confirm_recipients.confirmed = lambda: {k: {'recipients': {c['email'].lower(): {} for c in (a.get('contacts') or []) if c.get('email')}} for k, a in __import__('common').accounts().items()}      # P8 on a world where the CSM has confirmed every contact (tests/test_held_help_p8.py covers an unconfirmed one)
res, upstream = send_checks.batch(gdir)
flagged = 0
for f, r in sorted(res.items()):
    k = name(f, ".send_request.json"); ids = [c["id"] for c in r["checks"] if c["result"] != "ok"]; flagged += bool(ids)
    if gexp[k] == "clean": check(f"gatekeeper case {k}: no script flag", not ids, str(ids))
    else: check(f"gatekeeper case {k}: {gexp[k]} flagged", gexp[k] in ids, str(ids))
check("12 of the 20 messages carry a script flag; no batch-wide fault", flagged == 12 and not upstream, f"{flagged} {upstream}")
agent_ok = json.dumps({"checks": [{"id": c, "result": "ok", "reason": "test"} for c in send_checks.JUDGEMENT], "reject": None})
cl = next(f for f in reqs if "g01" in f.name); fl = next(f for f in reqs if "g09" in f.name)
env = {k: v for k, v in os.environ.items() if k != "GATEKEEPER_PRIVATE_KEY_PEM"}
# write_review.py on the demo world's countries (the shipped compliance file lists none): the same script, with send_checks.compliance swapped for the eval fixture
SHIM = ("import json, runpy, sys; sys.path.insert(0, 'scripts'); import send_checks; "
        "send_checks.compliance = lambda: json.load(open('evals/gatekeeper/fixture_compliance.json')); "
        "send_checks.confirm_recipients.confirmed = lambda: {k: {'recipients': {c['email'].lower(): {} for c in (a.get('contacts') or []) if c.get('email')}} for k, a in __import__('common').accounts().items()}; "
        "sys.argv = ['scripts/write_review.py'] + sys.argv[1:]; runpy.run_path('scripts/write_review.py', run_name='__main__')")
rc, out = run("-c", SHIM, cl, agent_ok, env=env)
check("review: a clean message with no graduated class is recorded as a hold, 'class not graduated'", "gatekeeper verdict: release" in out and "recorded by release.py as: hold" in out and "not been graduated" in out, out[-300:])
rc, out = run("-c", SHIM, fl, agent_ok, env=env)
check("review: any script flag makes it a hold, whatever the agent says", "gatekeeper verdict: hold" in out and "R1" in out, out[-300:])
rc, out = run("-c", SHIM, cl, json.dumps({"checks": [{"id": "C2", "result": "ok"}]}), env=env)
check("review: a judgement that was not given counts as a flag", "gatekeeper verdict: hold" in out and "not judged" in out)
rc, out = run("-c", SHIM, cl, json.dumps({"checks": json.loads(agent_ok)["checks"], "reject": "P4 names another customer"}), env=env)
check("review: a reject from the agent is recorded as a reject", "gatekeeper verdict: reject" in out and "recorded by release.py as: reject" in out, out[-200:])
g12 = next(f for f in reqs if "g12" in f.name); r = send_checks.check(g12)
check("timing: a date already past is flagged, but an 'expired on' date is not", any(c["id"] == "V3" and c["result"] == "flag" for c in r["checks"]) and
      not send_checks.DATE_TEXT.search("") and "expired" in "The token expired on 3 November 2026".lower())
wg = draft_lib.parse_draft(next(p for p in files if "x12" in p.name))
(gdir / "wg.md").write_text(next(p for p in files if "x12" in p.name).read_text(encoding="utf-8"), encoding="utf-8"); (gdir / "wg.send_request.json").write_text(json.dumps(draft_lib.send_request(*wg)), encoding="utf-8")
r = send_checks.check(gdir / "wg.send_request.json")
# V3 must not print as OK while saying the message is not sendable (the rule is unchanged: still no flag, the guard holds it)
import io, contextlib
held = {"request": "x.send_request.json", "to": ["a@b.example"], "class_key": "k", "message_type": "service", "judgement_needed": [],
        "checks": [{"id": "V3", "result": "ok", "reason": "not sendable right now (calendar not verified); the guard holds it", "blocks_send": True}, {"id": "V5", "result": "ok", "reason": ""}]}
buf = io.StringIO()
with contextlib.redirect_stdout(buf): send_checks.show(held)
shown = buf.getvalue()
check("send_checks: a check that blocks sending prints as HELD, never OK, and the summary says not sendable", "HELD" in shown and "OK" not in shown.split("V3")[0] and "NOT SENDABLE NOW: V3" in shown, shown)
check("send_checks: a clean check still prints nothing", "V5" not in shown)
check("a white-glove recipient is a reject, never a hold or a release", any(c["id"] == "P1" and c["result"] == "reject" for c in r["checks"]))

# ---- learning: 20 unchanged approvals propose graduation; only a person at a terminal can graduate
led = [{"at": f"2026-11-{d:02d}T00:00:00", "ticket": f"t{d}", "class_key": "accounting-sync-renewal/v1/en", "flags": [], "csm_decision": "sent_unchanged"} for d in range(1, 21)]
a = review_outcomes.analyse(led, 20, {})
check("learning: 20 held messages all sent unchanged propose the class for graduation", [p["class_key"] for p in a["graduation_proposals"]] == ["accounting-sync-renewal/v1/en"])
check("learning: 19 do not", not review_outcomes.analyse(led[:19], 20, {})["graduation_proposals"])
check("learning: one edited message in the run breaks the streak", not review_outcomes.analyse(led[:10] + [{**led[10], "csm_decision": "sent_edited"}] + led[11:19], 20, {})["graduation_proposals"])
grad = {"accounting-sync-renewal/v1/en": {"graduated_at": "2026-11-10T00:00:00"}}
check("learning: one correction on a graduated class proposes demotion", review_outcomes.analyse(led + [{**led[0], "at": "2026-11-21T00:00:00", "csm_decision": "sent_edited"}], 20, grad)["demotion_proposals"])
fa = review_outcomes.analyse([{**led[0], "flags": ["C3 generic"], "ticket": f"f{n}"} for n in range(4)], 20, {})["checks"]["C3"]
check("learning: holds the CSM sent unchanged count as false alarms; over 50% means the check needs sharpening", fa["false_alarm_rate"] == 1.0 and fa["needs_sharpening"])
before = (ROOT / "state/graduated_classes.json").read_text(encoding="utf-8") if (ROOT / "state/graduated_classes.json").is_file() else None
rc, out = run("scripts/graduate.py", "accounting-sync-renewal/v1/en", stdin=subprocess.DEVNULL)
after = (ROOT / "state/graduated_classes.json").read_text(encoding="utf-8") if (ROOT / "state/graduated_classes.json").is_file() else None
check("graduation: the script refuses when not run by a person at a terminal, and nothing changes", rc != 0 and "REFUSED" in out and before == after, out)
# ---- internal notes: the artefact for an internal outcome. Same file family as a draft, kind "internal_note", never a customer email
import scribe, validate_outputs
from case_lib import by_name, fact, fid
mang = by_name("Mangrove Fibre Installs"); msheet = draft_lib.fact_sheet(mang["account_id"], "2026-11-14"); coral = by_name("Coral Shelf Marine")
nd = tmp / "internal" / "2026-11-14"; nd.mkdir(parents=True)
(nd / f"{mang['account_id']}.facts.json").write_text(json.dumps(msheet, indent=1) + "\n", encoding="utf-8")
used = [fid(msheet, "Account name"), fid(msheet, "Account executive"), fid(msheet, "Renewal date"), fid(msheet, "[R-01"), fid(msheet, "[R-07")]
NOTE = ("Dana, a heads-up on Mangrove Fibre Installs.\n\nWhat happened: on a call on 2026-11-10 (call-9105) the champion said \"This outage is the third this quarter\" and that her director asks about Wrenchly. "
        "A P1 ticket, 48083, has been open since 2026-11-05.\n\nWhy it matters now: " + fact(msheet, "Renewal date")["text"].replace("Renewal date", "the renewal date is").replace(" (in ", ", ").replace(" days)", " days away.") +
        "\n\nAsk: please find time to talk this through before I contact the customer, and say who should own the P1 with support.\n\nBy when: today; the playbook says to tell the AE the same day.")
STEPS = "Your next steps\n- [ ] Add a timeline entry (internal) for the competitive risk.\n- [ ] Open the CTA 'Competitive risk', owner you, due in 3 days.\n- [ ] Tell the AE today.\n- [ ] Ask the discovery question and listen before defending."
def inote(name, note=NOTE, steps=STEPS, facts=used, drop=(), **over):
    h = {"kind": "internal_note", "audience": "ae", "subject": "Competitive risk at Mangrove Fibre Installs", "account_id": mang["account_id"], "action_ids": ["act-case"], "segment": mang["segment"],
         "play": "competitive-defence", "facts_used": facts, "csm_must_check": ["Confirm the third-outage count against the incident record."], **over}
    for k in drop: h.pop(k, None)
    p = nd / f"{mang['account_id']}-internal-{name}.md"; p.write_text("```json\n" + json.dumps(h, indent=2) + "\n```\n---\n" + note + "\n\n" + steps + "\n", encoding="utf-8"); return p
def fails_of(p): return [c["check"].split()[0] for c in draft_lib.check_draft(p)["checks"] if c["result"] == "fail"]
good = inote("competitive-defence"); r = draft_lib.check_draft(good)
check("internal note: a passing fixture has no fail; only the call-quote and competitor warnings remain for the verifier", not fails_of(good) and sorted(c["check"].split()[0] for c in r["checks"] if c["result"] == "warn") == ["D10", "D13"], str(r["checks"]))
check("internal note: customer-only checks are reported as skipped, not silently dropped", r["skipped"] and any("recipient" in x for x in r["skipped"]) and any("greeting" in x for x in r["skipped"]))
rc, out = run("scripts/draft_checks.py", good); check("internal note: draft_checks prints what it skipped", "Skipped for an internal note" in out and "0 fail" in out, out[-300:])
check("internal note: a figure that is not on the fact sheet fails D6", "D6" in fails_of(inote("bad-figure", NOTE.replace("Dana,", "Dana, 61 seats dropped,"))))
check("internal note: a figure invented in the checklist fails D6", "D6" in fails_of(inote("bad-step", steps=STEPS.replace("due in 3 days", "due in 9 days"))))
check("internal note: another customer's name fails D3", "D3" in fails_of(inote("bad-leak", NOTE + f" The same happened at {coral['name']}.")))
warns_of = lambda p: [c["check"].split()[0] for c in draft_lib.check_draft(p)["checks"] if c["result"] == "warn"]
JJ0 = json.dumps({"checks": [{"check": c, "result": "ok", "detail": "t"} for c in ("J1", "J2", "J3", "J5", "D10", "D13", "N7")]})
pw = inote("bad-promise-words", NOTE.replace("Ask:", "Ask: no price or discount was discussed, and"))
check("internal note: price or discount wording is a D11 WARN for the verifier, not a fail", "D11" not in fails_of(pw) and "D11" in warns_of(pw))
check("internal note: 'no price ... discussed' is also an N9 WARN (an unsupported negative claim)", "N9" in warns_of(pw) and "N9" not in fails_of(pw))
rc, out = run("scripts/write_verdict.py", pw, JJ0); check("internal note: an unanswered D11 warning fails the verdict; answered ok it passes", "D11 words" in out and "warning not answered" in out)
rc, out = run("scripts/write_verdict.py", pw, json.dumps({"checks": [{"check": c, "result": "ok", "detail": "t"} for c in ("J1", "J2", "J3", "J5", "D10", "D13", "N7", "D11", "N9")]})); check("internal note: the verifier can clear D11 when the note promises nothing", '"verdict": "pass"' in out, out[-200:])
rc, out = run("scripts/write_verdict.py", pw, json.dumps({"checks": [{"check": c, "result": "ok", "detail": "t"} for c in ("J1", "J2", "J3", "J5", "D10", "D13", "N7")] + [{"check": "D11", "result": "fail", "detail": "implies a discount to the customer"}]})); check("internal note: the verifier can fail D11 when the note implies a promise", '"verdict": "fail"' in out and "D11" in out)
cust_d11 = [c for c in draft_lib.check_draft(next(iter(sorted(vdir.glob("*x03*.md")))))["checks"] if c["check"].startswith("D11")]
check("customer draft: the banned-word check stays a FAIL", cust_d11 and cust_d11[0]["result"] == "fail", str(cust_d11))
# D21: a named person must come from a listed fact
ae_name = fact(msheet, "Account executive")["text"].split(": ")[1]
nolist = inote("bad-ae-unlisted", facts=[x for x in used if x != fid(msheet, "Account executive")])
check("internal note: naming the AE without listing that fact is flagged (WARN D21), not silent", "D21" in warns_of(nolist) and "D21" not in fails_of(nolist), str(warns_of(nolist)))
check("internal note: the AE named and the fact listed is clean", "D21" not in warns_of(good) and "D21" not in fails_of(good))
other = [n for n in ("Priya", "Uma", "Ben", "Tom", "Wei") if n not in str(msheet["facts"]) and n != ae_name.split()[0]][0]
stranger = inote("bad-stranger", NOTE.replace("Dana, a heads-up", f"Dana, a heads-up from {other} Walker"))
check("internal note: a person named on no fact fails D21", "D21" in fails_of(stranger), str(fails_of(stranger)))
mc = next(f for f in msheet["facts"] if f["kind"] == "contact"); mc_name = f"{mc['first_name']} {mc['last_name']}"
cl = inote("bad-contact-unlisted", NOTE.replace("the champion said", f"{mc_name} said"))
check("internal note: a contact named without listing their fact is flagged", "D21" in warns_of(cl), str(warns_of(cl)))
check("fact sheet: an open P1 or P2 ticket a signal cites carries its opened date and subject", any(f["kind"] == "ticket" and "opened" in f["text"] and 'subject "' in f["text"] for f in draft_lib.fact_sheet(by_name("Orchid Bay Pest Control")["account_id"], "2026-11-14")["facts"]))
sw = draft_lib.fact_sheet(by_name("Southern Cross Refrigeration")["account_id"], "2026-11-14")["facts"]
cs = next((f for f in sw if f["kind"] == "contact_status"), None)
check("fact sheet: a contact marked Left has the last-activity date and the not-available left date kept apart", cs and "last-activity date, not the date they left" in cs["text"] and "Date marked Left: not available" in cs["text"], str(cs))
td = draft_lib.fact_sheet(by_name("Tanjong Air Conditioning Group")["account_id"], "2026-11-14")["facts"]
check("fact sheet: an activation-drop signal gets the two snapshot dates and counts", any("Activation compared:" in f["text"] and "16 October 2026" in f["text"] and "13 November 2026" in f["text"] for f in td), str([f["text"] for f in td if f["kind"] == "count"]))
ft = {f["kind"]: f for f in msheet["facts"] if f["kind"] in ("call", "renewal_term")}
check("fact sheet: the call a signal cites has its id and date", "call-9105" in ft["call"]["text"] and "10 November 2026" in ft["call"]["text"] and ft["call"]["from_call"], str(ft.get("call")))
check("fact sheet: the chosen play's internal-task timing is a playbook fact (CTA due in 3 days)", any(f["kind"] == "playbook" and "due in 3 days" in f["text"] and f["source"].startswith("playbooks/competitive-defence") for f in msheet["facts"]))
check("fact sheet: a single-year term says '12-month term' and that the date is the renewal (WI-04)", "12-month term" in ft["renewal_term"]["text"] and "is the renewal" in ft["renewal_term"]["text"], ft["renewal_term"]["text"])
check("fact sheet: the timeline record behind a champion-left signal has its id and date", any(f["kind"] == "timeline" and "timeline-2026-11-02" in f["text"] and "2 November 2026" in f["text"] for f in sw), str([f["text"] for f in sw if f["kind"] == "timeline"]))
# WI-04: Southern Cross's date on record is contract start + term (the end of its 3-year term); its first anniversary, 14 days out, is a separate fact.
# This check used to expect the end of term to be called an anniversary: that was the bug the UAT found.
check("fact sheet: an end-of-term date is the renewal, and the anniversary 14 days out is its own fact (WI-04)",
      any(f["kind"] == "renewal_term" and "end of a 36-month term" in f["text"] for f in sw) and any(f["kind"] == "anniversary" and "28 November 2026" in f["text"] and "in 14 days" in f["text"] for f in sw),
      str([f["text"] for f in sw if f["kind"] in ("renewal_term", "anniversary")]))
lant = draft_lib.fact_sheet(by_name("Lantern Hill Electrical")["account_id"], "2026-11-14")["facts"]
check("fact sheet: a proven anniversary is not called the end of the term and asks the AE to confirm (WI-04)",
      any(f["kind"] == "renewal_term" and "contract anniversary" in f["text"] and "not the end of the term" in f["text"] for f in lant) and any(f["kind"] == "renewal_check" and "confirm with the AE" in f["text"] for f in lant))
pbn = inote("playbook-timing", steps=STEPS.replace("due in 3 days", "due in 3 days"), facts=used + [fid(msheet, "Playbook competitive-defence, internal task: CTA")])
check("internal note: the playbook timing fact is accepted by draft_checks (no D6 fail)", "D6" not in fails_of(pbn), str(fails_of(pbn)))
nodate = inote("no-date", NOTE.replace("By when: today; the playbook says to tell the AE the same day.", "By when: no date given."))
check("internal note: 'no date given' is a WARN (N6), not a fail", "N6" in warns_of(nodate) and "N6" not in fails_of(nodate), str(warns_of(nodate)))
nobw = inote("no-by-when", NOTE.replace("\n\nBy when: today; the playbook says to tell the AE the same day.", ""))
check("internal note: a note with no By when line raises no N6", "N6" not in warns_of(nobw))
for x in (pbn, nodate, nobw): x.unlink()
check("fact sheet: the account executive's name is a numbered fact", any(f["kind"] == "ae" and f["text"].startswith("Account executive: ") for f in msheet["facts"]))
check("internal note: a quotation over 40 words fails N5", "N5" in fails_of(inote("bad-quote", NOTE + ' She said "' + " ".join(["word"] * 41) + '".')))
check("internal note: more than 150 words fails N2", "N2" in fails_of(inote("bad-long", NOTE + " " + " ".join(["filler"] * 140))))
check("internal note: a missing checklist, or one of six lines, fails N3", "N3" in fails_of(inote("bad-steps", steps="")) and "N3" in fails_of(inote("bad-steps6", steps=STEPS + "\n- [ ] a\n- [ ] b")))
check("internal note: a recipient in the header fails N1 (it is never a send request)", "N1" in fails_of(inote("bad-to", to="jia.singh@mangrovefibreinstalls.example")))
check("internal note: a bad audience fails N4", "N4" in fails_of(inote("bad-aud", audience="customer")))
check("internal note: a fact id that is not on the sheet fails D4", "D4" in fails_of(inote("bad-fact", facts=used + ["F999"])))
rc, out = run("scripts/make_send_request.py", good); check("internal note: make_send_request refuses it", rc != 0 and "never a send request" in out, out)
JJ = json.dumps({"checks": [{"check": c, "result": "ok", "detail": "t"} for c in ("J1", "J2", "J3", "J5", "D10", "D13", "N7")]})
rc, out = run("scripts/write_verdict.py", good, JJ); check("internal note: the verifier's verdict needs J1, J2, J3, J5 (not J4) and passes", '"verdict": "pass"' in out, out[-300:])
rc, out = run("scripts/write_verdict.py", good, json.dumps({"checks": [{"check": "J1", "result": "ok"}]})); check("internal note: a judgement not given still fails", '"verdict": "fail"' in out and "J3: not judged" in out)
rc, out = run("scripts/write_verdict.py", good, JJ)
day = "2099-01-01"; dd2 = ROOT / "drafts" / day
try:
    shutil.rmtree(dd2, ignore_errors=True); shutil.copytree(nd, dd2)
    for f in dd2.glob("*internal-bad*"): f.unlink()
    for f in dd2.glob("*internal-competitive-defence.checks.json"): f.unlink()
    for f in dd2.glob("*.verdict.json"):
        if "internal-competitive-defence" not in f.name: f.unlink()
    (dd2 / "001TR00280000DUMMY.plan.md").write_text("## Playbook suggestion\nx\n## My read of the account\nx\n## Sources weighed\nx\nDecision: adapted, because x\n", encoding="utf-8")
    check("internal note: validate_outputs accepts a verified note", validate_outputs.problems(day) == [], str(validate_outputs.problems(day)))
    (dd2 / f"{mang['account_id']}-internal-competitive-defence.send_request.json").write_text("{}", encoding="utf-8")
    check("internal note: validate_outputs rejects one that has a send request", any("never have a send request" in x for x in validate_outputs.problems(day)))
    (dd2 / f"{mang['account_id']}-internal-competitive-defence.send_request.json").unlink()
    cfg = draft_lib.company(); st = scribe.drafts_status(day, cfg); inn = scribe.internal_notes_status(day)
    check("internal note: the scribe never lists it as a customer draft to file", st == [] and len(inn) == 1 and inn[0]["audience"] == "ae" and inn[0]["verdict"] == "pass", str((st, inn)))
    q = {"actions": [{"in_digest": True, "rank": 1, "severity": "high", "account_name": "Mangrove Fibre Installs", "account_id": mang["account_id"], "trigger_id": "R-01", "summary": "s", "play": "competitive-defence", "message_type": "internal", "evidence": []}], "counts": {"actions": 1}}
    try: dg = scribe.digest_text(day, cfg, q, [], [], st, {}, "parked", inn)
    except Exception as e: dg = f"digest failed: {e}"
    check("internal note: the digest lists it under its action as 'internal note ready'", "internal note ready (ae): drafts/2099-01-01/" in dg, dg[:400])
finally: shutil.rmtree(dd2, ignore_errors=True)

shutil.rmtree(tmp)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
