#!/usr/bin/env python3
"""WI-06: nothing urgent falls off the morning view. Two simulated days (CSM_TODAY), no model, in a throwaway copy.
- The scribe puts only actions shown in the digest into the cooldown; an open action outside day 1's digest is still eligible on day 2,
  marked "carried from <day 1>".
- Expired or under-14-day credential actions and a non-auto renewal inside 30 days are outside the digest and weekly scale budgets.
- /today and the weekly page list renewals in the next 30, 60 and 90 days whatever the status (an 18-day non-auto renewal and a
  1-day auto-renewal on green accounts); "Accounts that need you" lists every Red and Yellow account.
- Open risk inside 90 days of a non-auto renewal gets the renewal-proximity weight; ranking prints positions, not raw priorities.
- The monthly renewal review reads today's risk file, re-runs nothing and opens no run tracker.
Run: python3 tests/test_uat_wi06_morning_view.py   (needs the generated demo data: run_tests.sh runs tests/test_adoption.py first)
"""
import json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:600]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

def dgtext(tmp, day):
    """The digest message plus its log file (status lines, the brief and the codes moved to digest-log.md, WI-23)."""
    d = tmp / f"outbox/slack/{day}"
    return (d / "digest.md").read_text(encoding="utf-8") + ((d / "digest-log.md").read_text(encoding="utf-8") if (d / "digest-log.md").is_file() else "")

tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "playbooks", "schemas", "data/accounts", "data/metrics", "data/inbox", "signals", "evals/runs"):
    shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
(tmp / "state").mkdir()
for f in ("capabilities.json", "capabilities.md"): shutil.copy(ROOT / "state" / f, tmp / "state" / f)
shutil.copytree(ROOT / "state/risk", tmp / "state/risk")
D1 = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["today_override"]
D2 = "2026-11-16"      # two days after the demo's pinned date (a fixed string: no date maths here)
def unwrap(out):
    """today.py wraps long lines at about 100 characters (WI-25): join each continuation line (indented two spaces, no bullet) back onto its bullet."""
    res = []
    for l in out.split("\n"):
        if l.startswith("  ") and not l.startswith("  - ") and res and res[-1].startswith(("- ", "  ")): res[-1] += " " + l.strip()
        else: res.append(l)
    return "\n".join(res)

def run(*args, day=None):
    env = {**os.environ, "CSM_IGNORE_PERSONAL": "1"}; env.pop("CSM_TODAY", None)
    if day: env["CSM_TODAY"] = day
    r = subprocess.run([sys.executable, *args], cwd=tmp, capture_output=True, text=True, env=env)
    return r.returncode, (unwrap(r.stdout) + r.stderr if "scripts/today.py" in args else r.stdout + r.stderr)
js = lambda p: json.loads((tmp / p).read_text(encoding="utf-8"))
key = lambda a: f"{a['account_id']}:{a['trigger_id']}"

# ---- day 1
for s in ("rank_actions.py", "health_status.py"):
    rc, out = run(f"scripts/{s}"); check(f"day 1: {s} runs", rc == 0, out[-300:])
rc, rank_out = run("scripts/rank_actions.py")
check("ranking prints digest positions, never a raw priority (no p=)", "p=" not in rank_out and re.search(r"^  1\. .*position \d+ of \d+ in the queue", rank_out, re.M), rank_out[-600:])
q1 = js("actions/queue.json"); acts1 = q1["actions"]
digest1 = [a for a in acts1 if a["in_digest"]]; unseen1 = [a for a in acts1 if a["state"] == "open" and not a["in_digest"]]
check("day 1 has open actions outside the digest (the case WI-06 is about)", len(unseen1) > 0, len(unseen1))
ex1 = [a for a in acts1 if a.get("budget_exempt")]
check("exempt actions are all in the digest", ex1 and all(a["in_digest"] and a["state"] == "open" for a in ex1), [(a["account_name"], a["state"]) for a in ex1])
cfg = js("config/company.json"); cap = cfg["ranking"]["daily_digest"]
check("exempt actions take no digest place: the others still fill at most the daily limit", sum(1 for a in digest1 if not a.get("budget_exempt")) <= cap)
lumen = next((a for a in acts1 if a["account_name"].startswith("Lumen Kite") and a["trigger_id"] == "A-15"), None)
check("an expired credential (Lumen Kite payroll key) is exempt and in the digest", lumen and lumen["in_digest"] and "expired" in lumen.get("budget_exempt", ""), lumen and (lumen["state"], lumen.get("budget_exempt")))
iron = [a for a in acts1 if a["account_name"].startswith("Ironbark") and a.get("budget_exempt")]
check("a non-auto renewal inside 30 days (Ironbark) has one exempt action in the digest", len(iron) == 1 and iron[0]["in_digest"] and "does not auto-renew" in iron[0]["budget_exempt"], [(a["trigger_id"], a.get("budget_exempt")) for a in acts1 if a["account_name"].startswith("Ironbark")])
teak = [a for a in acts1 if a["account_name"].startswith("Teak and Tin") and a.get("budget_exempt")]
check("an auto-renewing account is never exempt for its renewal", not teak)
kopi = next((a for a in acts1 if a["account_name"].startswith("Kopi Lane") and a["agent"] == "risk-sentinel" and a["severity"] != "low"), None)
check("open risk inside 90 days of a non-auto renewal gets the renewal-proximity weight, said in its rank reason",
      kopi and kopi.get("renewal_weight") == 1.25 and "priority x1.25" in kopi["rank_reason"], kopi and (kopi.get("renewal_weight"), kopi["rank_reason"]))
check("no action on an auto-renewing account gets the weight",
      not [a for a in acts1 if a.get("renewal_weight") and json.loads((tmp / f"data/accounts/{a['account_id']}.json").read_text(encoding="utf-8")).get("renewal", {}).get("auto_renew") in ("true", True)])

# /today on day 1: renewals block and accounts that need you
rc, today1 = run("scripts/today.py", "--no-write")
def section(title, text):
    m = re.search(rf"^## \d+\. {re.escape(title)}.*?\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    return m.group(1) if m else ""
ren = section("Renewals in the next 30, 60 and 90 days", today1)
check("/today: an 18-day non-auto renewal on a green account is in the renewals block", re.search(r"Next 30 days: Ironbark Construction \(scale, Green, does not auto-renew\): Renews .*in 18 days", ren), ren[:800])
check("/today: a 1-day auto-renewal on a green account is in the renewals block, with 'no action'", re.search(r"Next 30 days: Teak and Tin Appliance Repair \(scale, Green, auto-renews\): Renews .*(in 1 day|tomorrow)\. No action", ren), ren[:800])
check("/today: every renewal line shows its open action or 'no action'", ren and all(("Open action #" in l or "No action" in l) for l in ren.splitlines() if l.startswith("- ")), ren[:800])
need = section("Accounts that need you", today1)
health = js(f"state/health/{D1}.json")["accounts"]
ry = [v["account_name"] for v in health.values() if v["status"] in ("red", "yellow")]
check("/today: 'Accounts that need you' lists every Red and Yellow account", ry and all(n in need for n in ry), [n for n in ry if n not in need])
check("/today: the first-run band notices are said once, not once per account", need.count("first run, no earlier band") == 0 and need.count("First run") <= 1, need[-400:])

# ---- the scribe on day 1 stamps only what the digest showed
(tmp / "state/run_costs.jsonl").write_text(json.dumps({"date": D1, "agent": "test", "model": "m", "tokens": 1, "seconds": 1}) + "\n", encoding="utf-8")
rc, out = run("scripts/scribe.py"); check("day 1: the scribe runs", rc == 0, out[-400:])
sent = js("state/alerts_sent.json")
action_keys = {key(a) for a in acts1}
stamped = {k for k in sent if k in action_keys}
check("the scribe puts only digest actions into the cooldown", stamped == {key(a) for a in digest1 if a["state"] == "open"}, sorted(stamped ^ {key(a) for a in digest1}))
check("an exempt action's stamp is marked so it uses no weekly place", all(sent[key(a)].get("exempt") for a in ex1))
carried = js("state/actions_carried.json")
check("open actions outside the digest are carried with day 1's date", all(carried.get(key(a), {}).get("date") == D1 for a in unseen1), [key(a) for a in unseen1 if key(a) not in carried])
dig = dgtext(tmp, D1)
check("the digest says why an exempt action is there", "outside the daily and weekly limits" in dig or "outside the digest and weekly limits" in dig)      # said once, in the action's ranked_because (WI-23)

# ---- day 2 (CSM_TODAY): day-1 reviewed signals relabelled, metrics and scores recomputed
for s in (("scripts/compute_metrics.py",),):
    rc, out = run(*s, day=D2); check("day 2: metrics recomputed for the new run date", rc == 0, out[-300:])
for k in ("adoption", "risk", "expansion"): shutil.copy(tmp / f"signals/{k}/{D1}.jsonl", tmp / f"signals/{k}/{D2}.jsonl")
for s in ("compute_risk.py", "health_status.py", "rank_actions.py"):
    rc, out = run(f"scripts/{s}", *(["score"] if s == "compute_risk.py" else []), day=D2); check(f"day 2: {s} runs", rc == 0, out[-300:])
q2 = js("actions/queue.json"); by2 = {key(a): a for a in q2["actions"]}
check("day 2's queue is for day 2", q2["date"] == D2, q2["date"])
still = [k for k in (key(a) for a in unseen1) if k in by2]
check("an open action outside day 1's digest is not in cooldown on day 2", still and all(by2[k]["state"] != "cooldown" for k in still), [(k, by2[k]["state"], by2[k]["state_reason"]) for k in still if by2[k]["state"] == "cooldown"])
opened = [by2[k] for k in still if by2[k]["state"] == "open"]
check("such an action is still eligible (open) on day 2 and says 'carried from' day 1", opened and all(a.get("carried_from") == D1 for a in opened), [(a["account_name"], a.get("carried_from")) for a in opened][:5])
pebble = next((a for a in q2["actions"] if a["account_name"].startswith("Pebble Lane") and a["trigger_id"] == "A-01"), None)
if pebble and key(pebble) in {key(a) for a in unseen1}:
    check("Pebble Lane's high-severity action, unseen on day 1, is open on day 2", pebble["state"] == "open", (pebble["state"], pebble["state_reason"]))
cool2 = [a for a in q2["actions"] if a["state"] == "cooldown"]
check("on day 2 only actions shown on day 1 are in cooldown", all(k in stamped for k in (key(a) for a in cool2)), [key(a) for a in cool2 if key(a) not in stamped])
check("day 2 is not quiet: more than the 2 actions the bug left", sum(a["state"] == "open" for a in q2["actions"]) > 2, q2["counts"])
check("day 2's digest is not starved by unseen day-1 stamps", q2["counts"]["in_digest"] >= cap, q2["counts"])
rc, today2 = run("scripts/today.py", "--no-write", day=D2)
check("/today on day 2 marks carried actions with the stored date", f"Carried from {D1}" in today2 or not any(a.get("in_digest") and a.get("carried_from") for a in q2["actions"]))

# ---- pure checks on the weekly budget with exempt stamps
probe = """
import json, sys
from datetime import date, timedelta
sys.path.insert(0, 'scripts')
import rank_actions
from common import company, accounts
cfg = company(); now = date.fromisoformat(sys.argv[1]); accs = accounts()
scale = [a for a in accs.values() if a['segment'] == 'scale' and not ((rank_actions.renewal_facts(a['account_id'], accs)[0] or 999) <= 30)]
sig = lambda a, n: {'signal_id': f'x{n}', 'account_id': a['account_id'], 'account_name': a['name'], 'agent': 'adoption-monitor', 'trigger_id': 'A-05', 'severity': 'high',
                    'summary': 's', 'evidence': [{'source': 't', 'date': sys.argv[1], 'quote': 'q'}], 'confidence': 1.0, 'status': 'confirmed', 'recommended_play': 'stale-units'}
y = (now - timedelta(days=1)).isoformat()
ex = {f'{a["account_id"]}:A-99': {'date': y, 'severity': 'high', 'segment': 'scale', 'exempt': True} for a in scale[:20]}
plain_ = {f'{a["account_id"]}:A-99': {'date': y, 'severity': 'high', 'segment': 'scale'} for a in scale[:20]}
a1 = rank_actions.build([sig(scale[-1], 1)], accs, cfg, now, None, ex)
a2 = rank_actions.build([sig(scale[-1], 1)], accs, cfg, now, None, plain_)
print(json.dumps([a1[0]['state'], a2[0]['state']]))
"""
rc, out = run("-c", probe, D1)
st = json.loads(out.strip().splitlines()[-1]) if rc == 0 else None
check("stamps of exempt alerts use no weekly scale place; ordinary stamps still do", st == ["open", "queued"], out[-400:])

# ---- weekly page
rc, out = run("scripts/weekly_page.py", day=D2)
page = (tmp / "site/weekly.html").read_text(encoding="utf-8") if rc == 0 else ""
check("the weekly page has the renewals block, with Ironbark and a 'no action' line", "Renewals in the next 30, 60 and 90 days" in page and "Ironbark Construction" in page and "No action" in page, out[-300:])

# ---- monthly renewal review: reads today's risk file, re-runs nothing, opens no tracker
before = sorted(p.name for p in (tmp / "data/metrics").iterdir()); mt = {p.name: p.stat().st_mtime_ns for p in (tmp / "data/metrics").iterdir()}
rc, out = run("scripts/renewal_review.py", day=D2)
check("the renewal review runs from day 2's risk file and writes its file", rc == 0 and (tmp / f"state/renewal_review/{D2}.md").is_file() and "Ironbark Construction" in out, out[-400:])
check("it lists the renewals block and the forecast summary", "Renewals in the next 30, 60 and 90 days" in out and "Forecast (scripts/forecast.py" in out and "Book as of" in out)
check("it re-ran no metrics", {p.name: p.stat().st_mtime_ns for p in (tmp / "data/metrics").iterdir()} == mt)
rc, out = run("scripts/renewal_review.py", day="2026-12-01")
check("with no risk file for the day it stops and says to run the daily scan first", rc != 0 and "STOP" in out and "/scan" in out, out[-300:])
check("the renewal review leaves no run tracker behind", not (tmp / "state/run_tracker").exists() or not list((tmp / "state/run_tracker").glob("*")), list((tmp / "state/run_tracker").glob("*")) if (tmp / "state/run_tracker").exists() else "")
cmd = (ROOT / ".claude/commands/renewal-review.md").read_text(encoding="utf-8")
check("the /scan renewals procedure calls the script and no longer runs ingest, metrics or the analysts", "scripts/renewal_review.py" in cmd and "scripts/ingest.py`" not in cmd and "compute_metrics.py`" not in cmd and "risk-sentinel as in" not in cmd)

# ---- review fixes (second WI-06 commit)
check("day 1: at most ranking.exempt_max_per_day (default 5) actions are exempt", len(ex1) <= cfg["ranking"].get("exempt_max_per_day", 5), len(ex1))
bands = [n for n in q1["notices"] if n["trigger_id"] == "R-BAND"]
check("R-BAND notices carry the score file's first_run field (no string matching); /today says them once", bands and all("first_run" in n for n in bands)
      and sum(n["first_run"] for n in bands) == len(bands) and need.count("First run, so no risk band moved") == 1, [(n["account_name"], n.get("first_run")) for n in bands][:3])
lumen2 = by2.get(key(lumen)) if lumen else None
check("an exempt action shown on day 1 is not in cooldown on day 2 while its condition holds (expired key)", lumen2 and lumen2["state"] == "open" and lumen2["in_digest"] and lumen2.get("budget_exempt"), lumen2 and (lumen2["state"], lumen2["state_reason"]))
iron2 = [a for a in q2["actions"] if a["account_name"].startswith("Ironbark") and a.get("budget_exempt")]
check("the same Ironbark action is exempt on both days (no new nudge each day)", len(iron2) == 1 and iron and iron2[0]["trigger_id"] == iron[0]["trigger_id"], [(a["trigger_id"]) for a in iron2])
probe2 = """
import json, sys
from datetime import date
sys.path.insert(0, 'scripts')
import rank_actions
from common import company, accounts
cfg = company(); now = date.fromisoformat(sys.argv[1]); accs = accounts()
iron = next(a for a in accs.values() if a['name'].startswith('Ironbark'))
def sig(a, tid, sev, agent, play, **kw):
    return {'signal_id': f'{tid}-{a["account_id"]}', 'account_id': a['account_id'], 'account_name': a['name'], 'agent': agent, 'trigger_id': tid, 'severity': sev,
            'summary': 's', 'evidence': [{'source': 't', 'date': sys.argv[1], 'quote': 'q'}], 'confidence': 1.0, 'status': 'confirmed', 'recommended_play': play, **kw}
sigs = [sig(iron, 'A-11', 'low', 'adoption-monitor', 'feature-adoption'), sig(iron, 'R-09', 'high', 'risk-sentinel', 'renewal-t120', scores=False),
        sig(iron, 'R-02', 'medium', 'risk-sentinel', 'budget-defence')]
acts = rank_actions.build(sigs, accs, cfg, now, None, {})
pick = [a['trigger_id'] for a in acts if a.get('budget_exempt')]
cfg2 = json.loads(json.dumps(cfg)); cfg2['ranking']['exempt_max_per_day'] = 1
lumen = next(a for a in accs.values() if a['name'].startswith('Lumen Kite'))
acts2 = rank_actions.build(sigs + [sig(lumen, 'A-15', 'high', 'adoption-monitor', 'payroll-key-renewal')], accs, cfg2, now, None, {})
print(json.dumps([pick, sum(1 for a in acts2 if a.get('budget_exempt')), sum(1 for a in acts2 if a.get('exempt_overflow')), rank_actions.build.exempt_overflow]))
"""
rc, out = run("-c", probe2, D1)
res = json.loads(out.strip().splitlines()[-1]) if rc == 0 else None
check("the renewal exemption takes the account's most severe action and never a context-only one (R-09 with no renewal record)", res and res[0] == ["R-02"], out[-400:])
check("over ranking.exempt_max_per_day the rest are not exempt, carry exempt_overflow and are counted for the digest line", res and res[1] == 1 and res[2] >= 1, out[-400:])
check("the digest has the overflow line", "more urgent actions outside the daily limit are in the queue" in (ROOT / "scripts/scribe.py").read_text(encoding="utf-8"))
probe3 = """
import sys; sys.path.insert(0, 'scripts')
import today
h = {'accounts': {f'id{i}': {'account_name': f'Acct {i:02d}', 'segment': 'scale', 'status': 'yellow', 'label': 'Yellow', 'why': ['x']} for i in range(20)}}
h['accounts']['id19'].update(status='red', label='Red'); h['accounts']['id18']['direction'] = 'worsening'
ls = today.attention_lines({}, h); print(len(ls)); print(ls[0]); print(ls[1]); print(ls[-1])
"""
rc, out = run("-c", probe3, D1); o = out.strip().splitlines()
check("'Accounts that need you' stops at 15 lines, Red and worsening first, then 'and N more'", rc == 0 and o[0] == "16" and o[1].startswith("Acct 19") and o[2].startswith("Acct 18") and o[3] == "and 5 more: ask me in chat for the full status list", out[-400:])
# stale metrics: day counts from another date are not shown as today's
rc, out = run("scripts/renewals_ahead.py", day="2026-11-20")
check("renewals block: metrics dated another day give 'not available (metrics dated X)', no day count", rc == 0 and f"not available (metrics dated {D2}" in out and "in 16 days" not in out, out[-400:])
rc, out = run("-c", "import sys; sys.path.insert(0, 'scripts'); import plain; print(plain.renewal_text({'date_text': '15 November 2026', 'days': -1, 'date': '2026-11-15'}))", day=D2)
check("a renewal that passed yesterday reads 'passed 1 day ago'", "passed 1 day ago" in out, out)
# FLOOD: local state is still written; carried entries for removed accounts are dropped
c = js("state/actions_carried.json"); c["GONE0000:A-01"] = {"date": D1, "severity": "high"}; (tmp / "state/actions_carried.json").write_text(json.dumps(c), encoding="utf-8")
(tmp / "state/run_costs.jsonl").open("a", encoding="utf-8").write(json.dumps({"date": D2, "agent": "test", "model": "m", "tokens": 1, "seconds": 1}) + "\n")
pp = tmp / "config/permissions.json"; perm = json.loads(pp.read_text(encoding="utf-8")); perm["limits"]["writes_per_run"] = 1; pp.write_text(json.dumps(perm), encoding="utf-8")
rc, out = run("scripts/scribe.py", day=D2)
sent2 = js("state/alerts_sent.json"); c2 = js("state/actions_carried.json")
check("under FLOOD the cooldown stamps for day 2's digest are still written", rc == 2 and "FLOOD" in out and any(v.get("date") == D2 for v in sent2.values()), out[:300])
check("under FLOOD actions left out keep their first-left-out date (day 1)", any(v["date"] == D1 for v in c2.values()) and all(by2[k]["state"] in ("open", "queued") for k in c2 if k in by2))
check("carried entries for an account no longer in data/accounts are dropped", "GONE0000:A-01" not in c2)

shutil.rmtree(tmp.parent, ignore_errors=True)
print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
