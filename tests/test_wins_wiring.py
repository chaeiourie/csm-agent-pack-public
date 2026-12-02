#!/usr/bin/env python3
"""Wins in ranking, status, board and digest (docs/WINS.md rules 2, 3, 6), in a throwaway copy of the repository.
Run: python3 tests/test_wins_wiring.py   (the repository itself is not written)
A confirmed win becomes a win with its playbook named; a win on an account with a high risk is held; wins.per_day caps the digest;
the cooldown works; wins never change a state or a count; the board and digest say "Good news" only when there are wins;
candidates nobody reviewed give the waiting line, not wins.
"""
import json, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

def dgtext(tmp, day):
    """The digest message plus its log file (the codes and write counts live in digest-log.md, WI-23)."""
    d = tmp / f"outbox/slack/{day}"
    return (d / "digest.md").read_text(encoding="utf-8") + ((d / "digest-log.md").read_text(encoding="utf-8") if (d / "digest-log.md").is_file() else "")

tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "playbooks", "schemas", "data/accounts", "data/metrics", "data/inbox", "signals", "evals/runs"):
    shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
(tmp / "state").mkdir()
for f in ("capabilities.json", "capabilities.md"): shutil.copy(ROOT / "state" / f, tmp / "state" / f)
shutil.copytree(ROOT / "state/risk", tmp / "state/risk")
day = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["today_override"]
(tmp / "state").mkdir(exist_ok=True); (tmp / "state/run_costs.jsonl").open("a", encoding="utf-8").write(json.dumps({"date": day, "agent": "test", "model": "m", "tokens": 1, "seconds": 1}) + "\n")      # the scribe refuses to finish a day with no cost record
shutil.copytree(tmp / "evals/runs" / day / "drafter", tmp / "drafts" / day)
def run(*args):
    r = subprocess.run([sys.executable, *args], cwd=tmp, capture_output=True, text=True); return r.returncode, r.stdout + r.stderr
def js(rel): return json.loads((tmp / rel).read_text(encoding="utf-8"))
def write_wins(rows, name=f"{day}.jsonl"):
    p = tmp / "signals/wins" / name; p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8"); return p
def clear():
    shutil.rmtree(tmp / "signals/wins", ignore_errors=True)
def pipeline():
    out = [run("scripts/rank_actions.py"), run("scripts/health_status.py"), run("scripts/build_board.py"), run("scripts/scribe.py")]
    return all(rc == 0 for rc, _ in out), "\n".join(o for _, o in out)[-400:]
def win(aid, name, tid="W-01", play="momentum-recognise", status="confirmed", n=0):
    return {"signal_id": f"{tid}-{aid}-{n}", "account_id": aid, "account_name": name, "agent": "win-script", "trigger_id": tid, "severity": "info", "kind": "win",
            "summary": f"Activation went from 64.0% to 80.0% on {name}.", "recommended_play": play, "confidence": 1.0, "status": status,
            "judgement_reason": "" if status == "confirmed" else "data restated",
            "evidence": [{"source": "metrics", "record_id": aid, "date": "2026-09-02", "quote": "activation 64.0%"}, {"source": "metrics", "record_id": aid, "date": day, "quote": "activation 80.0%"}]}

# ---- baseline: no wins files at all
ok, tail = pipeline(); check("baseline: ranking, status, board and scribe run with no wins files", ok, tail)
q0, h0 = js("actions/queue.json"), js(f"state/health/{day}.json")
board0 = (tmp / "site/board.html").read_text(encoding="utf-8"); digest0 = dgtext(tmp, day)
check("no wins files: an empty wins list, no wins in the counts of actions, no waiting line about wins", q0["wins"] == [] and "wins" not in q0["waiting"] and q0["counts"]["actions"] == len(q0["actions"]))
check("no wins files: no Good news on the board or in the digest", "Good news" not in board0 and "Good news" not in digest0)
check("every account row has a wins list, empty with no wins", all(v["wins"] == [] for v in h0["accounts"].values()))

accs = js("actions/queue.json")["actions"]
risky = {a["account_id"] for a in accs if a["agent"] == "risk-sentinel" and a["severity"] == "high"}
names = {aid: v["account_name"] for aid, v in h0["accounts"].items()}
open_q = {a["account_id"] for a in accs if a["agent"] == "risk-sentinel" and (a["severity"] in ("medium", "high") or a.get("downgraded"))}      # WI-50: a downgrade question holds a win too
calm = [aid for aid in sorted(names) if aid not in risky and aid not in open_q]
check("the copy has an account with a high risk and several without", risky and len(calm) >= 6, str(len(calm)))
import_path = str(tmp / "scripts"); sys.path.insert(0, import_path)
import rank_actions, check_playbooks, plain  # noqa: E402  (the copy's scripts)

# ---- candidates only: the waiting line, not wins
write_wins([win(calm[0], names[calm[0]])], f"{day}.candidates.jsonl")
run("scripts/rank_actions.py"); q = js("actions/queue.json")
check("candidates without review: the waiting line names the wins and the adoption-monitor, and there are no wins", q["wins"] == [] and "1 wins (the adoption-monitor)" in q["waiting"], q["waiting"])
ok, tail = pipeline(); b = (tmp / "site/board.html").read_text(encoding="utf-8"); dg = dgtext(tmp, day)
check("candidates without review: no Good news on the board or digest", "Good news" not in b and "Good news" not in dg)
clear()

# ---- one confirmed win, plus a dismissed one that must be ignored
a1, a2 = calm[0], calm[1]
write_wins([win(a1, names[a1]), win(a2, names[a2], status="dismissed")])
ok, tail = pipeline(); check("pipeline runs with a reviewed wins file", ok, tail)
q = js("actions/queue.json"); w = q["wins"]
check("a confirmed win is a win; a dismissed one is not", [x["account_id"] for x in w] == [a1], str([x["account_id"] for x in w]))
x = w[0]
check("the win has action_id win-<account>-<trigger>-<date> and its signal_ids", x["action_id"] == f"win-{a1}-W-01-{day}" == x["win_id"] and x["signal_ids"] == [f"W-01-{a1}-0"], str(x))
check("the win carries play, playbook_found, message_type, summary, evidence and the renewal text", x["play"] == "momentum-recognise" and isinstance(x["playbook_found"], bool) and "message_type" in x and x["summary"] and len(x["evidence"]) == 2 and x["renewal"], str(x))
pb = check_playbooks.load("momentum-recognise")
check("playbook_found is true exactly when playbooks/momentum-recognise.md exists in the copy", x["playbook_found"] == bool(pb))
check("an open win is in the digest", x["state"] == "open" and x["in_digest"])
check("wins are not actions and do not count against actions or the budget", all(a["trigger_id"] != "W-01" for a in q["actions"]) and q["counts"]["actions"] == q0["counts"]["actions"] and q["counts"].get("open") == q0["counts"].get("open"))
check("the actions list is identical with and without wins", q["actions"] == q0["actions"])
h1 = js(f"state/health/{day}.json")
check("health: the account row lists its confirmed win", h1["accounts"][a1]["wins"] == ["W-01"] and h1["accounts"][a2]["wins"] == [])
strip = lambda h: {aid: {k: v for k, v in r.items() if k != "wins"} for aid, r in h["accounts"].items()}
check("wins change no account's state, reasons, why or any count", strip(h1) == strip(h0) and h1["counts"] == h0["counts"] and h1["notes"] == h0["notes"])
b = (tmp / "site/board.html").read_text(encoding="utf-8"); dg = dgtext(tmp, day); bj = js(f"state/board/{day}.json")
check("the board shows a Good news section with the account, and a win marker on its row", "Good news" in b and names[a1] in b.split("Good news", 1)[1] and 'class="winmark"' in b)
check("board JSON gains wins and the account's wins", [x["account_id"] for x in bj["wins"]] == [a1] and bj["accounts"][a1]["wins"] == ["W-01"] and bj["accounts"][a2]["wins"] == [])
gl = [l for l in dg.split("*Good news*", 1)[-1].split("\n\n")[0].splitlines() if l.startswith("- ") and names[a1] in l]
gsec1 = dg.split("*Good news*", 1)[-1].split("\n\n")[0]
check("the digest has a *Good news* section after the top actions, as a block (account line, Next, To, Draft) with no play id or trigger code; the play stays in the log", "*Good news*" in dg and dg.index("*Good news*") > dg.index("*Top ") and len(gl) == 1 and all(f"    {k}: " in gsec1 for k in ("Next", "To", "Draft")) and "W-01" not in gsec1 and "momentum-recognise" not in gsec1.replace("-momentum-recognise.md", "") and "play momentum-recognise" in dg.split("*For the log*")[-1], dg[:300])
check("the digest still lists the same top actions", [l for l in dg.splitlines() if l[:2].rstrip(".").isdigit()][:3] == [l for l in digest0.splitlines() if l[:2].rstrip(".").isdigit()][:3])
clear()

# ---- held: an account with a high risk
r1 = sorted(risky)[0]; write_wins([win(r1, names[r1], tid="W-04", play="advocacy-ask")])
run("scripts/rank_actions.py"); w = js("actions/queue.json")["wins"]
check("a win on an account with a high risk is held, with the reason", len(w) == 1 and w[0]["state"] == "held" and w[0]["state_reason"].startswith("held until ") and "R-0" in w[0]["state_reason"] and "in that conversation" in w[0]["state_reason"] and w[0]["release_when"].endswith("."), str(w))
pipeline(); dg = dgtext(tmp, day); b = (tmp / "site/board.html").read_text(encoding="utf-8")
gsec = dg.split("*Good news*", 1)[-1].split("\n\n", 1)[0]
check("the digest and board say why a held win is held, and the board marks it held", "Held until: " in gsec and "    To: " in gsec and not re.search(r"\b[AREW]-\d\d\b", gsec) and 'data-win-state="held"' in b and "Held until: " in b, gsec)
clear()

# ---- per_day cap and ordering (pure function, the copy's own code)
cfg = json.loads((tmp / "config/company.json").read_text(encoding="utf-8")); from datetime import date, timedelta  # noqa: E402
now = date.fromisoformat(day); allacc = rank_actions.accounts()
rows = [win(a, names[a], n=i) for i, a in enumerate(calm[:6])]
res = rank_actions.build_wins(rows, allacc, cfg, now, None, {}, [], {"per_day": 3, "promoter_min": 9, "cooldown_days": 30})
check("per_day caps in_digest at 3, and all six wins are still listed", sum(x["in_digest"] for x in res) == 3 and len(res) == 6)
res2 = rank_actions.build_wins(rows, allacc, cfg, now, None, {}, [], {"per_day": 2, "promoter_min": 9, "cooldown_days": 30})
check("per_day 2 caps it at 2", sum(x["in_digest"] for x in res2) == 2)
imp = [x["impact"] for x in res]
check("ordered by impact (ARR quintile), highest first, then trigger", imp == sorted(imp, reverse=True))
check("the default per_day is 3 when the config has no wins block", rank_actions.WINS_DEFAULT == {"per_day": 3, "promoter_min": 9, "cooldown_days": 30})
two = rank_actions.build_wins([win(calm[0], names[calm[0]], tid="W-03", play="support-win", n=1), win(calm[0], names[calm[0]], tid="W-01", n=2)], allacc, cfg, now, None, {}, [])
check("one win per account", len(two) == 1 and two[0]["trigger_id"] == "W-01")
a0 = calm[0]; N = names[a0]
mix = [win(a0, N, tid="W-01", n=1), win(a0, N, tid="W-03", play="support-win", n=2), win(a0, N, tid="W-05", play="success-story", n=3)]
three = rank_actions.build_wins(mix, allacc, cfg, now, None, {}, [])
check("three confirmed wins on one account: one lead (W-01 before W-05 before W-03), the other two listed as also", len(three) == 1 and three[0]["trigger_id"] == "W-01"
      and [x["trigger_id"] for x in three[0]["also"]] == ["W-05", "W-03"] and all(set(x) == {"trigger_id", "play", "summary"} for x in three[0]["also"]), str(three))
check("also carries the play and summary of each other win", three[0]["also"][0]["play"] == "success-story" and three[0]["also"][1]["play"] == "support-win" and three[0]["also"][1]["summary"])
lead = lambda ids: rank_actions.build_wins([win(a0, N, tid=t, n=i) for i, t in enumerate(ids)], allacc, cfg, now, None, {}, [])[0]["trigger_id"]
check("the lead order is W-02, W-01, W-06, W-05, W-03, W-04 whatever the file order", lead(["W-04", "W-03", "W-05", "W-06", "W-01", "W-02"]) == "W-02" and lead(["W-04", "W-03", "W-05", "W-06"]) == "W-06"
      and lead(["W-04", "W-03", "W-05"]) == "W-05" and lead(["W-04", "W-03"]) == "W-03" and lead(["W-04"]) == "W-04")
check("a single win has an empty also list, and W-03 beside W-01 rides as also", rank_actions.build_wins([win(a0, N, n=9)], allacc, cfg, now, None, {}, [])[0]["also"] == [] and [x["trigger_id"] for x in two[0]["also"]] == ["W-03"])
write_wins(mix); run("scripts/rank_actions.py"); qa = js("actions/queue.json")
check("the queue file carries the others as also", [w for w in qa["wins"] if w["account_id"] == a0][0]["also"] and len(qa["wins"]) == 1, str(qa["wins"])[:300])
clear()

# ---- cooldown on the sent log
key = f"{calm[0]}:W-01"
sent = {key: {"date": (now - timedelta(days=10)).isoformat(), "severity": "info", "segment": "scale"}}
r = rank_actions.build_wins(rows[:1], allacc, cfg, now, None, sent, [])
check("cooldown: the same account and trigger surfaced 10 days ago is in cooldown and not in the digest", r[0]["state"] == "cooldown" and not r[0]["in_digest"] and "30 days" in r[0]["state_reason"])
sent[key]["date"] = (now - timedelta(days=31)).isoformat()
check("cooldown: it is open again after 31 days", rank_actions.build_wins(rows[:1], allacc, cfg, now, None, sent, [])[0]["state"] == "open")
sent[key]["date"] = (now - timedelta(days=10)).isoformat()
other = rank_actions.build_wins([win(calm[0], names[calm[0]], tid="W-02", play="deployment-milestone")], allacc, cfg, now, None, sent, [])
check("cooldown is per trigger: a different trigger on the account is open", other[0]["state"] == "open")
hi = [{"agent": "risk-sentinel", "severity": "high", "education_only": False, "account_id": calm[2]}]
check("a high-severity risk action holds a win (build_wins directly)", rank_actions.build_wins([win(calm[2], names[calm[2]])], allacc, cfg, now, None, {}, hi)[0]["state"] == "held")
band = next(iter(cfg["expansion"]["gate"]["bands"]))
check("a risk band inside the expansion gate holds a win", rank_actions.build_wins([win(calm[3], names[calm[3]])], allacc, cfg, now, {calm[3]: {"band": band}}, {}, [])[0]["state"] == "held")
check("a held win does not take a digest place from an open one", [x["state"] for x in rank_actions.build_wins([win(calm[2], names[calm[2]]), win(calm[3], names[calm[3]])], allacc, cfg, now, {calm[2]: {"band": band}}, {}, [], {"per_day": 1, "cooldown_days": 30})
         if x["in_digest"]] == ["open"])
# ---- finding 3: P1 ticket, medium risk and low risk
sev = lambda aid, sv: [{"agent": "risk-sentinel", "severity": sv, "education_only": False, "account_id": aid}]
st = lambda aid, **kw: rank_actions.build_wins([win(aid, names[aid])], allacc, cfg, now, None, {}, kw.get("acts", []), None)[0]
p1acc = calm[4]; (tmp / "data/metrics").mkdir(exist_ok=True)
mf = tmp / f"data/metrics/{p1acc}.json"; mj = json.loads(mf.read_text(encoding="utf-8")); keep = mj.get("p1_open")
mj["p1_open"] = 0; mf.write_text(json.dumps(mj), encoding="utf-8")
check("no open P1 and no risk: the win is open", st(p1acc)["state"] == "open")
mj["p1_open"] = 1; mf.write_text(json.dumps(mj), encoding="utf-8"); h = st(p1acc)
check("an open P1 ticket in data/metrics holds the win, with the reason", h["state"] == "held" and h["state_reason"].startswith("held until the open P1 ticket is closed; mention the climb in that conversation") and h["release_when"] == "The open P1 ticket is closed.", str(h))
mj["p1_open"] = 0; mf.write_text(json.dumps(mj), encoding="utf-8")
acc_p1 = {**allacc, p1acc: {**allacc[p1acc], "tickets": [{"id": "X1", "priority": "P1", "status": "Open", "closed": None}]}}
check("an open P1 ticket on the account record holds the win", rank_actions.build_wins([win(p1acc, names[p1acc])], acc_p1, cfg, now, None, {}, [], None)[0]["state"] == "held")
acc_c1 = {**allacc, p1acc: {**allacc[p1acc], "tickets": [{"id": "X1", "priority": "P1", "status": "Closed", "closed": "2026-11-01"}]}}
check("a closed P1 ticket does not hold the win", rank_actions.build_wins([win(p1acc, names[p1acc])], acc_c1, cfg, now, None, {}, [], None)[0]["state"] == "open")
check("a confirmed medium risk today holds the win", st(p1acc, acts=sev(p1acc, "medium"))["state"] == "held")
check("a win with only a low risk is still open", st(p1acc, acts=sev(p1acc, "low"))["state"] == "open")
# ----
adp = lambda aid, sv, tid="A-03": [{"agent": "adoption-monitor", "severity": sv, "education_only": False, "account_id": aid, "trigger_id": tid, "play": "activation-plan", "state": "open"}]
bw = lambda aid, tid="W-01", acts=(), accs=None: rank_actions.build_wins([win(aid, names[aid], tid=tid, play={"W-01": "momentum-recognise", "W-02": "deployment-milestone", "W-03": "support-win", "W-06": "headroom-plan"}.get(tid, "advocacy-ask"))], accs or allacc, cfg, now, None, {}, list(acts), None)[0]
h = bw(calm[5], acts=adp(calm[5], "medium"))
check("an open medium adoption action (A-03) holds a W-01, and the reason names it", h["state"] == "held" and 'the open adoption action "Agree a plan to lift activation" (A-03)' in h["state_reason"], str(h["state_reason"]))
check("the held win has release_when, a plain sentence", h["release_when"] == 'The open adoption action "Agree a plan to lift activation" (A-03) is done or dismissed.', h["release_when"])
check("the adoption action holds W-02 and W-06 too", all(bw(calm[5], t, adp(calm[5], "high"))["state"] == "held" for t in ("W-02", "W-06")))
check("it does not hold W-03 or W-04 (not seat wins)", all(bw(calm[5], t, adp(calm[5], "medium"))["state"] == "open" for t in ("W-03", "W-04")))
check("a low adoption action does not hold", bw(calm[5], acts=adp(calm[5], "low"))["state"] == "open")
check("an open win has an empty release_when", bw(calm[5])["release_when"] == "")
two_h = bw(calm[5], acts=[*adp(calm[5], "medium"), {"agent": "risk-sentinel", "severity": "medium", "education_only": False, "account_id": calm[5], "trigger_id": "R-07"}])
check("several holds are all named, in one reason", "(A-03)" in two_h["state_reason"] and "(R-07)" in two_h["state_reason"] and " and " in two_h["state_reason"] and "Support pain".lower() in two_h["state_reason"], two_h["state_reason"])
acc_p1b = {**allacc, calm[5]: {**allacc[calm[5]], "tickets": [{"id": "99686388", "priority": "P1", "status": "Open", "closed": None}]}}
check("an open P1 is named by its ticket id", "open P1 ticket 99686388 is closed" in bw(calm[5], accs=acc_p1b)["state_reason"], bw(calm[5], accs=acc_p1b)["state_reason"])
cts = lambda *cs: {**allacc, calm[6]: {**allacc[calm[6]], "contacts": list(cs)}}
C = lambda f, role, status="Active", email=True: {"first_name": f, "last_name": "Lee", "email": f"{f.lower()}@x.example" if email else None, "title": "IT", "role": role, "status": status}
rw = lambda *cs: bw(calm[6], accs=cts(*cs))
check("raise_with picks the Admin over the Champion", rw(C("Cho", "Champion"), C("Ada", "Admin"))["raise_with"] == {"name": "Ada Lee", "role": "Admin", "email": "ada@x.example"})
check("raise_with picks the Champion when there is no Admin, else the first active contact", rw(C("Buyer", "Economic Buyer"), C("Cho", "Champion"))["raise_with"]["name"] == "Cho Lee" and rw(C("Gone", "Admin", "Left"), C("Buyer", "Economic Buyer"))["raise_with"]["name"] == "Buyer Lee")
nr = rw()
check("no contacts: raise_with is null with the recipient_note", nr["raise_with"] is None and nr["recipient_note"] == "no contact on record: add the admin's contact, or the draft goes to you as an internal note", str(nr))
check("a win with a recipient has no recipient_note", "recipient_note" not in rw(C("Ada", "Admin")))
W02 = win(a0, N, tid="W-02", play="deployment-milestone"); W02["summary"] = "Activation went from 90.0% on 1 September 2026 to 97.0% on 13 November 2026, crossing the 95% mark inside the window. Activated seats went from 1170 to 1260 (1300 licensed on 1 September 2026, 1300 on 13 November 2026)."
W06 = win(a0, N, tid="W-06", play="headroom-plan"); W06["summary"] = "Activation rose 7.0 points from 90.0% on 1 September 2026 to 97.0% on 13 November 2026, within 5 points of the 95% full threshold: headroom is closing. Activated seats went from 1170 to 1260 (1300 licensed on 1 September 2026, 1300 on 13 November 2026)."
W05 = win(a0, N, tid="W-05", play="success-story"); W05["summary"] = 'Task "Roll out SCIM" (T-1) closed on 20 August 2026. Activation was 60.0% on 21 August 2026 and 70.5% on 16 October 2026, up 10.5 points. Two readings, not a cause.'
both = rank_actions.build_wins([W02, W06, W05], allacc, cfg, now, None, {}, [])[0]
check("a W-02 lead carrying W-06 appends the headroom sentence with the W-06 figures", both["trigger_id"] == "W-02" and both["summary"].endswith("Activated seats are 1260 of 1300 licensed: headroom is small; capacity is a separate conversation with the AE (play headroom-plan)."), both["summary"])
check("a W-02 alone has no headroom sentence", "headroom is small" not in rank_actions.build_wins([W02], allacc, cfg, now, None, {}, [])[0]["summary"])
alsos = {x["trigger_id"]: x["summary"] for x in both["also"]}
check("an also W-05 is prefixed 'Separate record, no link established: ', other also entries are not", alsos["W-05"].startswith("Separate record, no link established: Task") and not alsos["W-06"].startswith("Separate"), alsos)
check("a W-05 lead is not prefixed", not rank_actions.build_wins([W05], allacc, cfg, now, None, {}, [])[0]["summary"].startswith("Separate"))
check("plain.summary takes a W-code out of a summary", "W-01" not in plain.summary("Climbing (W-01) activation rose"))

# ----
tk5 = lambda pr, st_="Open", em="ada@x.example", i="70875": {"id": i, "priority": pr, "status": st_, "closed": None if st_ == "Open" else "2026-11-01", "contact_email": em}
rt5 = lambda *ts: {**allacc, calm[6]: {**allacc[calm[6]], "contacts": [C("Ada", "Admin")], "tickets": list(ts)}}
h5 = bw(calm[6], accs=rt5(tk5("P2")))
check("an open P2 raised by the recipient holds the win, naming the ticket and the person", h5["state"] == "held" and h5["state_reason"] == "held until ticket 70875 raised by Ada Lee is resolved; good news to someone waiting on a fix reads badly" and h5["release_when"] == "Ticket 70875 raised by Ada Lee is resolved.", str(h5))
check("an open P1 raised by the recipient holds it too", bw(calm[6], accs=rt5(tk5("P1")))["state"] == "held")
check("a P3, a closed P2, or a P2 raised by someone else does not hold", all(bw(calm[6], accs=rt5(t))["state"] == "open" for t in (tk5("P3"), tk5("P2", "Closed"), tk5("P2", em="other@x.example"))))
check("the recipient hold applies to every win trigger", all(bw(calm[6], t, accs=rt5(tk5("P2")))["state"] == "held" for t in ("W-03", "W-04")))
mfile = tmp / "data/metrics" / f"{calm[7]}.json"; mj7 = json.loads(mfile.read_text(encoding="utf-8")); had = mj7.get("days_to_renewal")
def renew(d, tid="W-04"):
    mj7["days_to_renewal"] = d; mfile.write_text(json.dumps(mj7), encoding="utf-8")
    return bw(calm[7], tid)
w4 = renew(9)
check("W-04 is held (not dismissed) 9 days before renewal, with the reason", w4["state"] == "held" and w4["state_reason"] == "renewal in 9 days: check the ask against the renewal first", str(w4))
check("W-04 is held at 0 and 90 days, open at 91 and when the renewal has passed", renew(0)["state"] == "held" and renew(90)["state"] == "held" and renew(91)["state"] == "open" and renew(-5)["state"] == "open")
check("the renewal hold is for W-04 only", renew(9, "W-03")["state"] == "open")
mj7["days_to_renewal"] = had; mfile.write_text(json.dumps(mj7), encoding="utf-8")
l5 = bw(calm[5])
check("every win has a headline; an open win is listed", l5["headline"] and l5["listed"] is True, str(l5))
sig5 = win(calm[5], names[calm[5]]); sig5["headline"] = "activation 1.0% to 2.0% (1 Oct to 2 Nov 2026)"
check("a headline on the reviewed signal is used as written", rank_actions.build_wins([sig5], allacc, cfg, now, None, {}, [], None)[0]["headline"] == sig5["headline"])
many = rank_actions.build_wins([win(c, names[c], n=i) for i, c in enumerate(calm[:6])], allacc, cfg, now, None, {}, [], None)
check("in_digest is shown in full (capped); the wins block lists at most 3 open wins (WI-50), the rest stay in the queue", sum(w["in_digest"] for w in many) == 3 and sum(w["listed"] for w in many) == 3 and len(many) == 6, str([(w["in_digest"], w["listed"]) for w in many]))
cdw = rank_actions.build_wins([win(calm[5], names[calm[5]])], allacc, cfg, now, None, {f"{calm[5]}:W-01": {"date": "2026-11-10", "segment": "scale", "severity": "info"}}, [], None)[0]
check("a win in cooldown is not listed", cdw["state"] == "cooldown" and cdw["listed"] is False, str(cdw))
lead5 = rank_actions.build_wins([W02, W06], allacc, cfg, now, None, {}, [], None)[0]
check("a lead carrying W-06 in also gets follow_up for the AE", lead5.get("follow_up") == {"play": "headroom-plan", "audience": "ae", "what": "a short internal note to the AE about capacity (headroom-plan)"}, str(lead5.get("follow_up")))
check("a lead without W-06 has no follow_up", "follow_up" not in rank_actions.build_wins([W02], allacc, cfg, now, None, {}, [], None)[0] and "follow_up" not in bw(calm[5]))
check("W-02 headline", lead5["headline"] == "activation 90.0% to 97.0% (1 Sep to 13 Nov 2026)", lead5["headline"])
import win_triggers  # noqa: E402
check("headline shapes for W-03, W-04 and W-05", win_triggers.headline_of("W-03", "Tickets opened fell across the last 3 30-day buckets: 6 (to 14 October 2026), 4 (to 13 November 2026), 2 (to 14 November 2026).") == "tickets 6, 4, 2 a month to 14 Nov 2026"
      and win_triggers.headline_of("W-04", "Latest reading: NPS 10 (response date not in the export), at or above") == "NPS 10 (undated)"
      and win_triggers.headline_of("W-05", W05["summary"]) == "task 'Roll out SCIM' closed 20 Aug 2026; activation 60.0% then 70.5%", win_triggers.headline_of("W-05", W05["summary"]))
lt = {"agent": "expansion-scout", "trigger_id": "E-01", "account_id": calm[5], "status": "confirmed", "severity": "medium", "summary": "Activated over licence", "recommended_play": "licence-true-up",
      "signal_id": "e1", "confidence": 0.9, "evidence": [{"source": "telemetry", "record_id": calm[5], "date": day, "quote": "x"}]}
acts5 = rank_actions.build([lt], {calm[5]: {**allacc[calm[5]], "ae_owner": "Dana Whitlock (AE)"}}, cfg, now, None, {})
check("a licence-true-up action says to tell the AE by name", acts5 and acts5[0]["plain_step"] == "Tell the AE (Dana Whitlock) about the licence true-up", str(acts5[:1]))
acts5b = rank_actions.build([lt], {calm[5]: {**allacc[calm[5]], "ae_owner": None}}, cfg, now, None, {})
check("with no AE on the record the step does not invent a name", acts5b and acts5b[0]["plain_step"] == "Tell the AE about the licence true-up", str(acts5b[:1]))

print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
