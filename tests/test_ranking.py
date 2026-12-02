#!/usr/bin/env python3
"""Ranking, dedupe, cooldown and the attention budget (scripts/rank_actions.py), plus the playbook format check.
Run: python3 tests/test_ranking.py     (pure functions on synthetic signals; writes nothing)
"""
import json, subprocess, sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

r = subprocess.run([sys.executable, "scripts/check_playbooks.py"], cwd=ROOT, capture_output=True, text=True)
check("playbooks: fixed headings, a message type and an exit condition on every play", r.returncode == 0, r.stdout[-400:])
import check_playbooks, rank_actions
from common import company, accounts
check("playbooks: the first set of 22 is present", all(check_playbooks.load(n) for n in check_playbooks.FIRST_SET))
check("playbooks: commercial plays are never automatic; the SSO certificate reminder is a service message", check_playbooks.load("licence-true-up")["auto"].startswith("never") and check_playbooks.load("renewal-t120")["message_type"] == "commercial" and check_playbooks.load("accounting-sync-renewal")["message_type"] == "service")

cfg = company(); now = date(2026, 11, 14); accs = accounts()
by_arr = sorted(accs.values(), key=lambda a: a["arr"]["amount"])
small, big = by_arr[0], by_arr[-1]
scale = [a for a in by_arr if a["segment"] == "scale"]; wg = [a for a in by_arr if a["segment"] == "white_glove"]
def sig(a, tid, sev="high", agent="adoption-monitor", conf=1.0, play="provisioning-troubleshooting", n=0, **kw):
    return {"signal_id": f"{tid}-{a['account_id']}-{n}", "account_id": a["account_id"], "account_name": a["name"], "agent": agent, "trigger_id": tid, "severity": sev,
            "summary": f"{tid} on {a['name']}", "evidence": [{"source": "t", "date": "2026-11-13", "quote": f"q{n}"}], "confidence": conf, "status": "confirmed", "recommended_play": play, **kw}
build = lambda sigs, risk=None, sent=None: rank_actions.build(sigs, accs, cfg, now, risk, sent or {})

q = rank_actions.quintiles(accs)
check("impact: ARR quintiles run 1 to 5 and the largest account is 5", set(q.values()) == {1, 2, 3, 4, 5} and q[big["account_id"]] == 5 and q[small["account_id"]] == 1)
a = build([sig(big, "A-02")])[0]
check("priority = impact x urgency x confidence (5 x 3 x 1.0 = 15 for a high signal on the largest account)", (a["impact"], a["urgency"], a["priority"]) == (5, 3, 15.0), str((a["impact"], a["urgency"], a["priority"])))
check("confidence 0.75 scales the priority", build([sig(big, "A-02", conf=0.75)])[0]["priority"] == 11.25)
two = build([sig(scale[3], "A-02", n=1), sig(scale[3], "A-02", sev="medium", n=2)])
check("dedupe: same account and trigger is one action with merged evidence and the higher severity", len(two) == 1 and len(two[0]["evidence"]) == 2 and len(two[0]["signal_ids"]) == 2 and two[0]["severity"] == "high")
acts = build([sig(scale[5], "A-02"), sig(scale[5], "A-05", sev="medium", play="stale-units")])
check("budget: a scale account keeps one open action; the second is queued with the reason", [x["state"] for x in acts] == ["open", "queued"] and "budget" in acts[1]["state_reason"])
acts = build([sig(wg[0], t, play="provisioning-troubleshooting") for t in ("A-02", "A-04", "A-05", "A-06")])
check("budget: a white-glove account keeps three open actions", [x["state"] for x in acts].count("open") == 3)
many = build([sig(a_, "A-02") for a_ in scale[:20]])
# WI-06: an action outside the budgets (budget_exempt: a near non-auto renewal or an expiring credential) is open and in the digest on top of the limits
check("budget: at most 15 scale actions open in a week, not counting the exempt ones", sum(x["state"] == "open" and not x.get("budget_exempt") for x in many) == cfg["ranking"]["scale_actions_per_week"])
check("digest: at most 7 actions besides the exempt ones, all open, and they are the top-ranked open ones", sum(x["in_digest"] and not x.get("budget_exempt") for x in many) == 7 and all(x["state"] == "open" for x in many if x["in_digest"]) and [x["in_digest"] for x in many[:7]] == [True] * 7)
sent = {f"{scale[2]['account_id']}:A-02": {"date": (now - timedelta(days=5)).isoformat(), "severity": "high", "segment": "scale"}}
check("cooldown: an alert sent 5 days ago at the same severity is not raised again", build([sig(scale[2], "A-02")], sent=sent)[0]["state"] == "cooldown")
sent[f"{scale[2]['account_id']}:A-02"]["severity"] = "medium"
check("cooldown: it is raised again when severity rose", build([sig(scale[2], "A-02")], sent=sent)[0]["state"] == "open")
sent[f"{scale[2]['account_id']}:A-02"].update(severity="high", date=(now - timedelta(days=15)).isoformat())
check("cooldown: and again after 14 days", build([sig(scale[2], "A-02")], sent=sent)[0]["state"] == "open")
sent[f"{scale[2]['account_id']}:A-02"]["date"] = now.isoformat()
check("idempotent: an alert recorded earlier today does not put the same action into cooldown on a rerun", build([sig(scale[2], "A-02")], sent=sent)[0]["state"] == "open")
acts = build([sig(scale[4], "R-01", agent="risk-sentinel", play="competitive-defence"), sig(scale[4], "E-02", sev="medium", agent="expansion-scout", play="access-pitch")])
check("gate: an expansion action is held while the account has a high-severity risk action", next(x for x in acts if x["trigger_id"] == "E-02")["state"] == "held")
acts = build([sig(scale[4], "E-02", sev="medium", agent="expansion-scout", play="access-pitch")], risk={scale[4]["account_id"]: {"band": "red"}})
check("gate: and while its risk band is orange or red", acts[0]["state"] == "held")
acts = build([sig(big, "A-11", sev="low", play="feature-adoption"), sig(small, "R-10", agent="risk-sentinel", conf=0.75, play="competitive-defence")])
check("order: an exit signal on the smallest account ranks above a low-severity nudge on the largest", acts[0]["trigger_id"] == "R-10", str([(x["trigger_id"], x["priority"]) for x in acts]))
acts = build([sig(scale[1], "R-06", agent="risk-sentinel"), sig(scale[1], "X-INJECTION", sev="info"), sig(scale[1], "R-01", agent="risk-sentinel", status="dismissed")])
check("skipped: R-06 (a mirror of adoption signals), notices and dismissed signals make no action", acts == [])
edu = build([{**sig(scale[1], "R-01", sev="info", agent="risk-sentinel", play="education-pack"), "status": "dismissed", "context_class": "platform_capability_question"}])
check("a dismissed platform capability question still becomes a low-severity education action", len(edu) == 1 and edu[0]["play"] == "education-pack" and edu[0]["severity"] == "low" and edu[0]["message_type"] == "service")
need = json.loads((ROOT / "schemas/action.json").read_text(encoding="utf-8"))["required"]
check("every action carries the fields the schema requires, with evidence", all(all(k in x for k in need) and x["evidence"] for x in many + edu))
check("message type comes from the playbook: licence true-up is commercial", build([sig(scale[0], "E-01", sev="medium", agent="expansion-scout", play="licence-true-up")])[0]["message_type"] == "commercial")
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
