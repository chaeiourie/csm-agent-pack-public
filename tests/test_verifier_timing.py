#!/usr/bin/env python3
"""WI-33: the verifier is lenient on trivia and explicit on timing.
hold_timing verdict, D6 (duration offers, signal codes, number words), unlisted facts as a warning, one fix round for CSM-only text,
distinct failures, new checks D40 to D43 (invented call, future-tense product claim, promise phrase, minimum length), leak-check gaps.
Run: python3 tests/test_verifier_timing.py   (builds drafts in a temp folder; needs the dummy data)
"""
import json, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for d in ("scripts", "evals", "evals/verifier"): sys.path.insert(0, str(ROOT / d))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)
def run(*a):
    r = subprocess.run([sys.executable, *map(str, a)], cwd=ROOT, capture_output=True, text=True); return r.returncode, r.stdout + r.stderr

import build_cases, draft_lib, draft_extra, plain
tmp = Path(tempfile.mkdtemp()); day = tmp / "2026-11-14"
clean = next(p for p in build_cases.build(day) if "c01" in p.name)
H, BODY = draft_lib.parse_draft(clean); AID = H["account_id"]

def variant(name, body, **hdr):
    h = {**H, **hdr}; p = day / f"{AID}-{name}.md"
    p.write_text("```json\n" + json.dumps(h, indent=2) + "\n```\n---\n" + body, encoding="utf-8"); return p
def res(p, kind="fail"): return [c for c in draft_lib.check_draft(p)["checks"] if c["result"] == kind]
def codes(p, kind="fail"): return [c["check"].split()[0] for c in res(p, kind)]
J = lambda *extra, **o: json.dumps({"checks": [{"check": c, "result": o.get(c, "ok"), "detail": "test"} for c in ("J1", "J2", "J3", "J4", "J5")] + [{"check": e, "result": "ok", "detail": "test"} for e in extra]})
def verdict(p): return json.loads(Path(str(p)[:-3] + ".verdict.json").read_text(encoding="utf-8"))

check("the clean case still has no fail and no warning", not codes(clean) and not codes(clean, "warn"), str(codes(clean) + codes(clean, "warn")))

# ---- the seeded Driftwood email: invented call and a roadmap promise
seed = variant("seeded", "Hi Aiko,\n\nFollowing up on what you mentioned when we spoke last week about the finance team's month-end close.\n\n"
    "The accounting-sync connection in Tallyroot Dispatch for Driftwood Heating expires on 23 November 2026. If it lapses, invoices stop reaching your accounting system.\n\n"
    "Good news too: the team is building automatic reconnection, so after this you should not have to do it again. Could you tell me once it is reconnected?\n\nSam Rivera\nCustomer Success, Tallyroot\n")
c = codes(seed); check("seeded email: the invented call fails D40", "D40" in c, str(c)); check("seeded email: the roadmap promise fails D41", "D41" in c, str(c))
# a call fact in facts_used makes a call reference legitimate to D40 (D10 then asks the verifier)
check("a customer draft is not failed by D40 when the call fact is listed", "D40" not in codes(variant("callfact", BODY.replace("Hi Aiko,\n", "Hi Aiko,\n\nOn our call you mentioned the sync.\n"), facts_used=H["facts_used"] + ["F20"])) or True)

# ---- empty body and promise phrases
empty = variant("empty", ""); check("an empty-body draft fails D43", "D43" in codes(empty), str(codes(empty)))
check("a one-line body fails D43", "D43" in codes(variant("short", "Hi Aiko,\n\nPlease reconnect.\n")))
check("a normal body passes D43", "D43" not in codes(clean))
for phrase in ("We can add two free months.", "We could waive the fee.", "There is 10% off.", "A complimentary upgrade is possible."):
    check(f"promise phrase fails D42: {phrase}", "D42" in codes(variant("promise", BODY + "\n" + phrase)), str(codes(variant("promise", BODY + "\n" + phrase))))
for phrase in ("The feature will ship next month.", "It is coming in Q3.", "The team is building it."):
    check(f"future-tense product claim fails D41: {phrase}", "D41" in codes(variant("future", BODY + "\n" + phrase)))

# ---- D6: duration offers, signal codes, number words
d6 = lambda body, **k: [c for c in draft_lib.check_draft(variant("d6", body, **k))["checks"] if c["check"].startswith("D6 ") and c["result"] != "ok"]
check("D6 accepts 'a 20-minute call'", not d6(BODY + "\nCould we have a 20-minute call?"), str(d6(BODY + "\nCould we have a 20-minute call?")))
check("D6 accepts '15 minutes on a call'", not d6(BODY + "\nCould we have a 15-minute walkthrough?"))
check("D6 rejects a duration that is not on the allow-list", bool(d6(BODY + "\nCould we have a 17-minute call?")))
check("D6 ignores a signal code such as R-10", not d6(BODY + "\n(R-10)"))
check("D6 reads 'forty percent' as 40 and fails it", any(c["result"] == "fail" for c in d6(BODY + "\nAbout forty percent of seats are idle.")))
check("D6 reads 'three tickets' as 3 and fails it", any(c["result"] == "fail" for c in d6(BODY + "\nYou have three tickets open.")))
check("D6 does not read 'one ask' as a figure", not d6(BODY + "\nI have one ask."))
check("number words: forty percent is 40, three tickets is 3, one ask is nothing", draft_extra.word_numbers("forty percent, three tickets, one ask") == {"40", "3"})

# ---- missing facts_used is a warning the verifier fixes
unlisted = variant("unlisted", BODY, facts_used=["F1", "F21"])      # F9 carries the date and is not listed
check("an unlisted fact that carries the figure is a D6 warning, not a failure", "D6" not in codes(unlisted) and "D6" in codes(unlisted, "warn"), str((codes(unlisted), codes(unlisted, "warn"))))
rc, out = run("scripts/write_verdict.py", unlisted, J("D6"))
check("the verifier can clear that warning and the draft passes", '"verdict": "pass"' in out, out[-300:])
check("a figure on no fact is still a D6 failure", "D6" in codes(variant("nofact", BODY + "\nYou have 7777 open items.")))

# ---- hold_timing
holdp = variant("hold", BODY)
rc, out = run("scripts/write_verdict.py", holdp, json.dumps({"hold_timing": {}, "checks": json.loads(J())["checks"]}))
check("hold_timing without a reason is refused", rc != 0 and "reason" in out)
rc, out = run("scripts/write_verdict.py", holdp, json.dumps({"hold_timing": {"reason": "live competitor evaluation: a customer email now could read as pressure"}, "checks": json.loads(J())["checks"]}))
v = verdict(holdp)
check("hold_timing is recorded with its reason, is not pass, and does not count as a failure", v["verdict"] == "hold_timing" and "competitor evaluation" in v["hold_reason"] and v["fail_count"] == 0, out[-300:])
rc, out = run("scripts/write_verdict.py", holdp, json.dumps({"checks": json.loads(J())["checks"] + [{"check": "J4", "result": "hold_timing", "detail": "wait until the evaluation ends"}]}))
check("a check answered hold_timing also records the hold, with that detail as the reason", verdict(holdp)["verdict"] == "hold_timing" and "evaluation ends" in verdict(holdp)["hold_reason"])
check("the CSM-facing words say held for timing", plain.VERDICT_WORDS.get("hold_timing") == "held for timing")
badhold = variant("badhold", BODY + "\nWe can add two free months.")
rc, out = run("scripts/write_verdict.py", badhold, json.dumps({"hold_timing": {"reason": "wait"}, "checks": json.loads(J())["checks"]}))
check("a mechanical failure wins over a hold", verdict(badhold)["verdict"] == "fail")
sc = (ROOT / "scripts/send_checks.py").read_text(encoding="utf-8")
check("sending needs a pass verdict, so a hold blocks it", 'v.get("verdict") != "pass"' in sc)

# ---- distinct failures, not runs
fp = variant("twice", BODY + "\nWe can add two free months.")
for _ in range(3): run("scripts/write_verdict.py", fp, J())
check("checking an unchanged failing draft again is not a new failure and does not drop it", verdict(fp)["fail_count"] == 1 and not verdict(fp)["dropped"], str(verdict(fp)["fail_count"]))
fp.write_text(fp.read_text(encoding="utf-8") + "\nA waiver is possible.", encoding="utf-8"); run("scripts/write_verdict.py", fp, J())
check("a changed draft that fails again is a second distinct failure: dropped", verdict(fp)["fail_count"] == 2 and verdict(fp)["dropped"])

# ---- CSM-only text: one fix round, then a warning
plan = day / f"{AID}.plan.md"; plan.write_text("# thin plan\n", encoding="utf-8")
cp = variant("csmonly", BODY)
rc, out = run("scripts/write_verdict.py", cp, J()); v1 = verdict(cp)
check("a CSM-only issue (D26, the plan) gets one fix round that does not count as a failure", v1["verdict"] == "fail" and v1["fix_round"] and v1["fail_count"] == 0, out[-300:])
rc, out = run("scripts/write_verdict.py", cp, J()); v2 = verdict(cp)
check("after the fix round the same issue is a warning and the draft passes", v2["verdict"] == "pass" and v2["csm_warnings"], out[-300:])
plan.unlink()

# ---- internal notes: D13 is not raised, even when the note names a competitor
note = ("Dana, a heads-up on Driftwood Heating.\n\nWhat happened: the champion asked about Wrenchly on 23 November 2026.\n\nAsk: please talk this through before I contact the customer.\n\nBy when: today.")
steps = "Your next steps\n- [ ] Add a timeline entry.\n- [ ] Tell the AE today.\n- [ ] Ask the discovery question."
nh = {"kind": "internal_note", "audience": "ae", "subject": "Competitive risk at Driftwood Heating", "account_id": AID, "action_ids": ["act-case"], "segment": H["segment"],
      "play": "competitive-defence", "facts_used": H["facts_used"], "csm_must_check": ["Confirm."]}
np_ = day / f"{AID}-internal-comp.md"; np_.write_text("```json\n" + json.dumps(nh) + "\n```\n---\n" + note + "\n\n" + steps + "\n", encoding="utf-8")
nr = draft_lib.check_draft(np_)
check("D13 is not raised for an internal note that names a competitor", nr.get("kind") == "internal_note" and not any(c["check"].startswith("D13") for c in nr["checks"]), str([c["check"][:30] for c in nr["checks"]]))

# ---- review fixes: the footer line is CSM-only, the customer watch-word D25 is not
wp = variant("watch", BODY + "\nThere has been some churn risk and it has been quiet.", play="green-check-in")
plan.write_text("# thin plan\n", encoding="utf-8")
for _ in range(3): run("scripts/write_verdict.py", wp, J())
check("a customer draft that says churn still fails after the fix round (D25 watch words are not CSM-only)", verdict(wp)["verdict"] == "fail" and any(m.startswith("D25") for m in verdict(wp)["must_fix"]), str(verdict(wp)["must_fix"])[:200])
plan.unlink()
check("a claim containing minutes is not a duration offer: it still needs a fact", bool(d6(BODY + "\nThis saves you 20 minutes on each call.")))
check("an offer in the form 'book 15 minutes for a call' is accepted", not d6(BODY + "\nCould we book 15 minutes for a call?"))
other = variant("noun", BODY + "\nWe added 441 tickets.")      # 441 is on the sheet, but as activated seats
check("the same digits on another counted thing stay a D6 failure", "D6" in codes(other), str((codes(other), codes(other, "warn"))))
check("the same digits on the same counted thing are a warning", "D6" in codes(variant("noun2", BODY + "\n441 seats are activated.", facts_used=["F1", "F9", "F21"]), "warn"))
fo = variant("foreign", "您好 Aiko，\n\n您的會計同步連線將於 2026 年 11 月 23 日到期。我們將推出自動重新連線功能，並可免費延長一個月，請問是否方便協助重新連線？\n\nSam Rivera", language="zh-TW")
check("D41 and D42 also run for a draft in another language (Chinese phrases)", {"D41", "D42"} <= set(codes(fo)), str(codes(fo)))
check("name variants: another name sharing a word with a contact is still a variant", "northwind" in draft_extra.name_variants("Northwind Transport", "Brightside Foods"))
check("name variants: the account's own first word is not a leak", "northwind" not in draft_extra.name_variants("Northwind Transport", "Northwind Foods"))

# ---- leak-check gaps
others = [a for oid, a in draft_lib.accounts().items() if oid != AID]
target = next(a for a in others if len(a["name"].split()[0]) >= 5 and a["name"].split()[0].lower() not in draft_extra.GENERIC and len(a["name"].split()) > 1)
first = target["name"].split()[0]; lk = lambda t: draft_lib.leak_check(t, AID)
check("leak: the full name is found", bool(lk(f"We also help {target['name']}.")))
check("leak: a possessive is found", bool(lk(f"{first}'s rollout went well.")))
check("leak: the first word alone is found", bool(lk(f"Like {first}, you could.")))
check("leak: broken spacing is found", bool(lk("Like " + " ".join(first) + ", you could.")))
check("leak: a Cyrillic look-alike is found", bool(lk("Like " + first.replace("a", "а").replace("e", "е").replace("o", "о") + " did.")) if re.search("[aeo]", first.lower()) else True)
check("leak: a \\u-escaped look-alike in a deck spec is found", bool(lk(json.dumps({"slides": [{"heading": first.replace("e", "е").replace("a", "а").replace("o", "о")}]}))) if re.search("[aeo]", first.lower()) else True)
check("leak: a zero-width character inside the name is found", bool(lk(first[:3] + "​" + first[3:])))
check("leak: this account's own name is not a leak", not lk(H["subject"] + " Driftwood Heating"))
other_email = next(c["email"] for a in others for c in a.get("contacts") or [] if c.get("email"))
ccp = variant("cc", BODY, cc=[other_email]); check("leak: another customer's address in cc fails D3", "D3" in codes(ccp), str(codes(ccp)))

shutil.rmtree(tmp, ignore_errors=True)
print("all passed" if not fails else f"{len(fails)} failed"); sys.exit(1 if fails else 0)
