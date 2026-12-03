#!/usr/bin/env python3
"""The green-churn watch in status, ranking, board, digest and why (docs/GREEN_CHURN.md), in a throwaway copy of the repository.
Run: python3 tests/test_green_watch.py   (the repository itself is not written)
The watch never changes a state, is only on green or green + expansion accounts, needs min_points from min_families families and an account older than
min_account_days, uses confirmed indicators once a reviewed file exists, shows at most quiet.per_day accounts in the digest, never puts a risk word in
customer copy of the green-check-in play, and its three playbooks pass check_playbooks.py. Missing quiet files give no watch and no crash.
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
for d in ("signals/quiet", "data/metrics/quiet"): shutil.rmtree(tmp / d, ignore_errors=True)      # a stray local run must not leak into the baseline
(tmp / "state").mkdir()
for f in ("capabilities.json", "capabilities.md"): shutil.copy(ROOT / "state" / f, tmp / "state" / f)
shutil.copytree(ROOT / "state/risk", tmp / "state/risk")
day = json.loads((tmp / "config/company.json").read_text(encoding="utf-8"))["today_override"]
(tmp / "state").mkdir(exist_ok=True); (tmp / "state/run_costs.jsonl").open("a", encoding="utf-8").write(json.dumps({"date": day, "agent": "test", "model": "m", "tokens": 1, "seconds": 1}) + "\n")      # the scribe refuses to finish a day with no cost record
shutil.copytree(tmp / "evals/runs" / day / "drafter", tmp / "drafts" / day)
def run(*args):
    r = subprocess.run([sys.executable, *args], cwd=tmp, capture_output=True, text=True); return r.returncode, r.stdout + r.stderr
def js(rel): return json.loads((tmp / rel).read_text(encoding="utf-8"))
def pipeline():
    out = [run("scripts/rank_actions.py"), run("scripts/health_status.py"), run("scripts/build_board.py"), run("scripts/scribe.py")]
    return all(rc == 0 for rc, _ in out), "\n".join(o for _, o in out)[-500:]
def health(): return js(f"state/health/{day}.json")["accounts"]
def clear():
    shutil.rmtree(tmp / "signals/quiet", ignore_errors=True); shutil.rmtree(tmp / "data/metrics/quiet", ignore_errors=True)
    (tmp / "state/alerts_sent.json").unlink(missing_ok=True)
def set_cfg(**q):
    p = tmp / "config/history.json"; c = json.loads(p.read_text(encoding="utf-8")); c["quiet"] = q; p.write_text(json.dumps(c), encoding="utf-8")

FAM = {"Q-01": ("relationship", 3), "Q-02": ("relationship", 3), "Q-03": ("relationship", 2), "Q-04": ("engagement", 2), "Q-05": ("engagement", 2), "Q-06": ("engagement", 2),
       "Q-07": ("usage", 3), "Q-08": ("usage", 2), "Q-09": ("commercial", 3), "Q-10": ("commercial", 2), "Q-11": ("commercial", 2), "Q-12": ("commercial", 2)}
def q(aid, name, seg, tid, status="candidate", n=0):
    fam, pts = FAM[tid]
    return {"signal_id": f"{tid}-{aid}-{n}", "account_id": aid, "account_name": name, "segment": seg, "agent": "quiet-script", "trigger_id": tid, "kind": "watch", "severity": "info",
            "family": fam, "points": pts, "recommended_play": "multi-thread" if tid in ("Q-02", "Q-09") else "green-check-in", "summary": f"Quiet sign {tid} on {name}.",
            "evidence": [{"source": "salesforce", "record_id": f"c-{aid}", "date": "2026-10-01", "quote": "last activity 2026-06-01"}], "confidence": 1.0, "status": status,
            **({"judgement_reason": "single-threaded by design: small company"} if status == "dismissed" else {})}
def write(rows, name):
    p = tmp / "signals/quiet" / name; p.parent.mkdir(parents=True, exist_ok=True); p.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8"); return p
def metrics(aid, age=400, **kw):
    p = tmp / f"data/metrics/quiet/{aid}.json"; p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"points": 0, "families": [], "fired": [], "not_assessed": {}, "account_age_days": age, "eligible_by_age": age >= 120, "would_watch": True, "why_not": "", **kw}), encoding="utf-8")

# ---- baseline: no quiet files at all
ok, tail = pipeline(); check("baseline: ranking, status, board and scribe run with no quiet files", ok, tail)
h0 = health(); q0 = js("actions/queue.json"); board0 = (tmp / "site/board.html").read_text(encoding="utf-8"); dig0 = dgtext(tmp, day)
check("no quiet files: every row has watch null and the queue has an empty watch list", all(v["watch"] is None for v in h0.values()) and q0["watch"] == [])
check("no quiet files: no watch section on the board or in the digest", 'id="h-watch"' not in board0 and "Green, on watch" not in dig0)
state0 = {k: (v["status"], v["reasons"], v["expansion_points"]) for k, v in h0.items()}
greens = sorted(k for k, v in h0.items() if v["status"] in ("green", "green_expansion")); others = sorted(k for k, v in h0.items() if v["status"] not in ("green", "green_expansion"))
check("the copy has at least six green accounts", len(greens) >= 6, str(len(greens)))
nm = lambda a: h0[a]["account_name"]; sg = lambda a: h0[a]["segment"]
STRONG = ("Q-01", "Q-04", "Q-07")      # relationship 3 + engagement 2 + usage 3 = 8 points, three families

# ---- a watched green account; state unchanged; non-green with the same rows is not watched
g = greens[0]; write([q(g, nm(g), sg(g), t) for t in STRONG], f"{day}.candidates.jsonl"); metrics(g)
r = run("scripts/validate.py", f"signals/quiet/{day}.candidates.jsonl"); check("fixture quiet candidates validate (Q- ids accepted by validate.py)", "valid" in r[1] and r[0] == 0, r[1])
if others:
    o = others[0]; write([q(g, nm(g), sg(g), t) for t in STRONG] + [q(o, nm(o), sg(o), t) for t in STRONG], f"{day}.candidates.jsonl"); metrics(o)
ok, tail = pipeline(); check("pipeline runs with a quiet candidates file", ok, tail)
h1 = health()
check("a green account with enough points and families is watched, labelled not reviewed", h1[g]["watch"] and h1[g]["watch"]["reviewed"] is False and h1[g]["watch"]["points"] == 8 and len(h1[g]["watch"]["families"]) == 3, str(h1[g]["watch"]))
check("the watch names its lead play: green-check-in without Q-02 or Q-09", h1[g]["watch"]["play"] == "green-check-in")
check("states, reasons and expansion points are identical with and without the quiet file", {k: (v["status"], v["reasons"], v["expansion_points"]) for k, v in h1.items()} == state0)
check("only green or green + expansion accounts are watched", all(v["watch"] is None for v in h1.values() if v["status"] not in ("green", "green_expansion")) and (not others or h1[others[0]]["watch"] is None))
qd = js("actions/queue.json"); w = qd["watch"]
check("rank_actions lists the watched account in a watch list, outside the actions", [x["account_id"] for x in w] == [g] and qd["actions"] == q0["actions"] and qd["counts"]["actions"] == q0["counts"]["actions"], str(w)[:300])
x = w[0]
check("the entry carries play, playbook, points, families, indicators, headline, raise_with, in_digest, listed and an action id", x["play"] == "green-check-in" and x["playbook_found"] and x["points"] == 8 and len(x["indicators"]) == 3 and x["headline"]
      and "raise_with" in x and x["in_digest"] and x["listed"] and x["action_id"] == f"watch-{g}-{day}", str(x)[:400])
check("the headline is plain words: no trigger code", not re.search(r"\bQ-\d\d\b", x["headline"]), x["headline"])
bd = (tmp / "site/board.html").read_text(encoding="utf-8"); dg = dgtext(tmp, day)
check("the board marks the account and has a Green, on watch section", 'data-watch="%s"' % g in bd and 'id="h-watch"' in bd and ">Green, on watch</span>" in bd)
dsec = dg.split("Green, on watch")[1].split("*Account status*")[0] if "Green, on watch" in dg else ""
check("the digest has a Green, on watch section naming the account, with no trigger tag in the CSM lines", nm(g) in dsec and not re.search(r"\bQ-\d\d\b", dsec), dsec[:300])
wy = run("scripts/why.py", nm(g))[1]
check("why.py says Green, on watch because, in plain words, with what would clear it", "Green, on watch because" in wy and "What would clear it" in wy and not re.search(r"\bQ-\d\d\b", wy.split("Green, on watch")[1].split("If you see")[0]), wy[-900:])
if others: check("why.py says nothing about the watch on a non-green account", "on watch" not in run("scripts/why.py", nm(others[0]))[1])

# ---- reviewed file: confirmed only; a dismissed indicator no longer counts
write([q(g, nm(g), sg(g), "Q-01", "confirmed"), q(g, nm(g), sg(g), "Q-04", "confirmed"), q(g, nm(g), sg(g), "Q-05", "confirmed"), q(g, nm(g), sg(g), "Q-07", "dismissed")], f"{day}.jsonl")
pipeline(); h2 = health()
check("once reviewed, only confirmed indicators count: 7 points from two families (the dismissed 3 left out) still watches, and it is marked reviewed", h2[g]["watch"] and h2[g]["watch"]["points"] == 7 and h2[g]["watch"]["reviewed"] is True, str(h2[g]["watch"]))
set_cfg(min_points=8)
pipeline(); check("min_points from config/history.json is honoured (7 points under a line of 8: not watched)", health()[g]["watch"] is None)
set_cfg(min_points=7, min_families=2)
pipeline(); check("a lowered min_points watches it again", health()[g]["watch"] is not None)
set_cfg()
write([q(g, nm(g), sg(g), "Q-01", "confirmed"), q(g, nm(g), sg(g), "Q-02", "confirmed"), q(g, nm(g), sg(g), "Q-04", "confirmed", 1)], f"{day}.jsonl")
pipeline(); check("family cap: relationship 6 counts as 4, plus engagement 2: the watch shows 6 points, not 8", (health()[g]["watch"] or {}).get("points") == 6, str(health()[g]["watch"]))
set_cfg(min_points=7); pipeline(); check("family cap: with the line at 7, that same 6 is not a watch", health()[g]["watch"] is None); set_cfg()
write([q(g, nm(g), sg(g), "Q-01", "confirmed"), q(g, nm(g), sg(g), "Q-02", "confirmed"), q(g, nm(g), sg(g), "Q-04", "confirmed", 1), q(g, nm(g), sg(g), "Q-05", "confirmed")], f"{day}.jsonl")
pipeline(); check("family cap: relationship 4 + engagement 4 = 8 points watches, and the watch shows 8", (health()[g]["watch"] or {}).get("points") == 8, str(health()[g]["watch"]))
wq = js("actions/queue.json")["watch"]
check("Q-02 present: the lead play is multi-thread, an internal play for the AE", health()[g]["watch"]["play"] == "multi-thread" and wq[0]["play"] == "multi-thread" and wq[0]["message_type"] == "internal" and (wq[0]["raise_with"] or {}).get("role", "AE") == "AE", str(wq[0]["raise_with"]))

# ---- one family is not enough; age gate; no metrics; empty file
write([q(g, nm(g), sg(g), "Q-01", "confirmed"), q(g, nm(g), sg(g), "Q-02", "confirmed"), q(g, nm(g), sg(g), "Q-03", "confirmed")], f"{day}.jsonl")
pipeline(); check("eight points from one family only is not a watch", health()[g]["watch"] is None)
write([q(g, nm(g), sg(g), t) for t in STRONG], f"{day}.candidates.jsonl"); (tmp / f"signals/quiet/{day}.jsonl").unlink()
metrics(g, age=60); pipeline(); check("an account younger than min_account_days is never watched", health()[g]["watch"] is None)
(tmp / f"data/metrics/quiet/{g}.json").unlink(); pipeline(); check("no quiet metrics file (age unknown): not watched, no crash", health()[g]["watch"] is None)
metrics(g); write([], f"{day}.candidates.jsonl"); ok, tail = pipeline(); check("an empty quiet file runs and gives no watch", ok and health()[g]["watch"] is None, tail)
(tmp / f"signals/quiet/{day}.candidates.jsonl").write_text("not json\n", encoding="utf-8"); ok, tail = pipeline(); check("a corrupt quiet file does not crash the pipeline", ok and health()[g]["watch"] is None, tail)

# ---- digest cap, ordering and cooldown
clear(); five = greens[:5]
write([q(a, nm(a), sg(a), t, n=i) for i, a in enumerate(five) for t in STRONG + (("Q-12",) if i == 4 else ())], f"{day}.candidates.jsonl")
for a in five: metrics(a)
ok, tail = pipeline(); qd = js("actions/queue.json"); w = qd["watch"]; dg = dgtext(tmp, day)
check("five watched accounts: all five are listed, three in the digest (quiet.per_day)", len(w) == 5 and sum(x["in_digest"] for x in w) == 3 and all(x["listed"] for x in w), str([(x["account_id"][-4:], x["in_digest"]) for x in w]))
check("the strongest (most points) leads", w[0]["account_id"] == five[4] and w[0]["points"] == 10 and w[0]["in_digest"], str(w[0]["points"]))
sec = dg.split("Green, on watch")[1].split("*Account status*")[0].strip().splitlines()[1:]; full = [l for l in sec if l.startswith("- ") and not l.startswith("- and ")]
check("the digest section shows at most per_day accounts and names the rest on the board", len(full) == 3 and any(l.startswith("- and 2 more on the board") for l in sec), "\n".join(sec))
check("the watch does not count against the scale action budget", qd["counts"]["actions"] == q0["counts"]["actions"] and qd["actions"] == q0["actions"])
st = js("state/alerts_sent.json"); keyed = [k for k in st if k.endswith(":Q-WATCH")]
check("scribe records the cooldown for the three shown accounts only", len(keyed) == 3, str(keyed))
ok, tail = pipeline(); w2 = js("actions/queue.json")["watch"]
check("a rerun on the same day keeps the same three in the digest (the cooldown applies from the next day)", sum(x["in_digest"] for x in w2) == 3 and not any(x["state"] == "cooldown" for x in w2))
sent = js("state/alerts_sent.json")
for k in keyed: sent[k]["date"] = "2026-11-01"
(tmp / "state/alerts_sent.json").write_text(json.dumps(sent), encoding="utf-8")
run("scripts/rank_actions.py"); w3 = js("actions/queue.json")["watch"]
check("an account shown inside quiet.cooldown_days is in cooldown, unlisted and out of the digest; the next ones take its place", sum(x["state"] == "cooldown" for x in w3) == 3 and sum(x["in_digest"] for x in w3) == 2 and all(not x["listed"] for x in w3 if x["state"] == "cooldown"), str([(x["state"], x["in_digest"]) for x in w3]))

# ---- D25: a watch check-in with a risk word fails; a clean one passes
dd = tmp / "drafts" / day; src = next(p for p in sorted(dd.glob("*booking-pattern*.md")) if not p.name.endswith((".plan.md", ".prep.md")) and ".checks" not in p.name)
def d25(extra, play="green-check-in"):
    t = src.read_text(encoding="utf-8").replace('"play": "access-pitch"', f'"play": "{play}"').replace("Would a short session of about half an hour be useful?", extra)
    p = dd / "wcheck.md"; p.write_text(t, encoding="utf-8"); run("scripts/draft_checks.py", str(p))
    res = json.loads((dd / "wcheck.checks.json").read_text(encoding="utf-8")); return [c for c in res["checks"] if c["check"].startswith("D25")]
bad = d25("It has been quiet lately and there is a risk we lose touch; your health score is fine.")
check("D25 fails a green-check-in draft that says quiet, risk or score, and names the words", bad and bad[0]["result"] == "fail" and all(w in bad[0]["detail"] for w in ("quiet", "risk", "score")), str(bad))
good = d25("How are the plans for next year shaping up?")
check("D25 passes a clean green-check-in draft", good and good[0]["result"] == "ok", str(good))
check("D25 is not applied to other plays", d25("It has been quiet lately and there is a risk.", play="access-pitch") == [])

# ---- playbooks
rc, out = run("scripts/check_playbooks.py"); check("check_playbooks passes with the three watch playbooks", rc == 0 and "format ok" in out, out)
sys.path.insert(0, str(tmp / "scripts")); import check_playbooks  # noqa: E402  (the copy's)
pbs = {n: check_playbooks.load(n) for n in ("green-check-in", "multi-thread", "exec-reconnect")}
check("the three playbooks exist; green-check-in is service, the other two internal and never sent automatically", all(pbs.values()) and pbs["green-check-in"]["message_type"] == "service" and pbs["multi-thread"]["message_type"] == pbs["exec-reconnect"]["message_type"] == "internal"
      and pbs["multi-thread"]["auto"].startswith("never") and pbs["exec-reconnect"]["auto"].startswith("never"))
gd = pbs["green-check-in"]["guidance"]
check("the green-check-in guidance tells the drafter the customer never hears risk, churn, silence, a score or the watch, and holds no ready-made wording", "never hears about risk, churn, silence, a score or the watch" in gd and not check_playbooks.wording_problems(gd), gd)


# ---- display fixes: one name, plain words, dated signs, one next step, no emails, counts
clear(); g = greens[0]; (tmp / f"signals/quiet/{day}.jsonl").unlink(missing_ok=True) if (tmp / "signals/quiet").exists() else None
def qe(tid, n, date_, rid=None, quote="x"):
    r = q(g, nm(g), sg(g), tid, "confirmed", n); r["evidence"] = [{"source": "salesforce", "record_id": rid or f"c-{g}", "date": date_, "quote": quote}]
    r["summary"] = "No Economic Buyer or Executive Sponsor has had activity in the last 120 days." if tid == "Q-02" else f"Quiet sign {tid}."; return r
rows = [qe("Q-02", 0, "2026-05-23", "boss.person@example.test"), qe("Q-01", 1, "2026-10-01"), qe("Q-04", 2, "2026-09-01"), qe("Q-06", 3, "2026-08-02"), qe("Q-12", 4, "2026-11-01"), qe("Q-09", 5, "2027-06-29")]
write(rows, f"{day}.jsonl"); metrics(g, not_assessed={"Q-10": "health score history (two readings in the window)", "Q-05": "nps_date (the response date is not in the export)", "Q-02": "contacts[].role (all blank)"})
ok, tail = pipeline(); check("pipeline runs with a reviewed multi-thread watch", ok, tail)
qd = js("actions/queue.json"); wx = next(x for x in qd["watch"] if x["account_id"] == g); dg = dgtext(tmp, day)
dsec = dg.split("*Green, on watch*")[1].split("*Account status*")[0] if "*Green, on watch*" in dg else ""
check("1: the digest section is titled Green, on watch, and no other name is used anywhere", "*Green, on watch*" in dg and "Green, but" not in dg and "Green, watch" not in dg)
check("13: the digest leads with a one-line count", "1 account on watch (green, several quiet signs)" in dsec, dsec[:200])
check("4: up to three signs as short clauses, then 'and N more (see why)'", "; and 3 more (see why)" in dsec, dsec[:500])
check("5: the buyer or sponsor clause is dated with the evidence date in words, never an ISO date or a future date", "buyer or sponsor last in touch on 23 May 2026" in dsec and "2026-05-23" not in dsec and "2027-06-29" not in dsec, dsec[:500])
check("12: no email address in the digest watch lines", "@" not in dsec, dsec)
check("8: the next step is one line naming the AE, the buyer or sponsor and a date, in plain words", wx["step"].startswith("Ask the AE (") and "signs off on the renewal" in wx["step"] and "economic buyer" not in wx["step"].lower(), wx["step"])
check("8/4: the digest shows that single step as the CSM's own task: 'Your task: ask the AE (...)', never 'watch task, yours'", f"Your task: {wx['step'][0].lower()}{wx['step'][1:]}" in dsec and "watch task, yours" not in dg, dsec[:600])
check("15: the entry carries check_in_to, talk_by, cooldown_until, buyer and renewal_date; green-check-in rides along a multi-thread lead", all(k in wx for k in ("check_in_to", "talk_by", "cooldown_until", "buyer", "renewal_date")) and "green-check-in" in wx["also_plays"] and (wx["check_in_to"] or {}).get("name") and (wx["raise_with"] or {}).get("role", "AE") == "AE", str({k: wx.get(k) for k in ("check_in_to", "talk_by", "also_plays", "raise_with")}))
check("15: talk_by is the renewal date minus the R-09 window, as an ISO date", re.fullmatch(r"\d{4}-\d\d-\d\d", str(wx["talk_by"])) and wx["talk_by"] < wx["renewal_date"], str(wx["talk_by"]))
st_line = next(l for l in dg.splitlines() if l.startswith("- ") and "green + expansion" in l)
check("10: the status counts say how many are on watch", "(1 on watch)" in st_line, st_line)
bd = (tmp / "site/board.html").read_text(encoding="utf-8")
check("10: the board count tile says how many are on watch; the tag and title say Green, on watch", "(1 on watch)" in bd and ">Green, on watch</h2>" in bd and ">Green, on watch</span>" in bd)
check("11: the digest's Not assessed lists watch signs not assessed as one line, by reason", re.search(r"Watch signs not assessed: .*health score readings", dg) is not None)
wyraw = run("scripts/why.py", nm(g))[1]; wy = " ".join(wyraw.split()); head = wy.split("Risk signals behind it:")[0]      # why.py wraps long lines (WI-25)
check("2: why says green because nothing pushes it, BUT on watch, and the points are a separate count", "green because nothing pushes it to yellow or red, BUT on watch" in head and "separate count and never adds to the risk score" in head, head[:500])
check("2: the watch block sits right after the Why block, before the signals", wy.index("Green, on watch because") < wy.index("Risk signals behind it:"), wy[:300])
check("3: why says areas and points, not parts or lines", "parts of the relationship" not in wy and "the line is" not in wy and "areas (relationship, engagement, usage, commercial)" in wy and "watch weight" in wy and "the watch starts at 6" in wy and "points" not in wy.split("Green, on watch because")[1].split("Risk signals behind it:")[0], head[:700])
check("5: why shows no email and no date after the run date as evidence", "@" not in wy and "29 Jun 2027" not in head.split("What would clear")[0].split("(salesforce")[-1], head)
check("8/4: why lists the watch task under set aside, parked or queued, as 'Your task: ask the AE'", "- Your task: ask the AE (" in wy and "watch task, yours" not in wy, wy)
check("9: why explains that quiet support counts only with other areas quiet", "Quiet support counts only when other areas are quiet too" in wy, head)
import plain, why as why_mod   # noqa: E402  (the copy's)
check("5: a Q-09 clause carries the renewal in the clause text, not as evidence", plain.watch_sign({"trigger_id": "Q-09", "evidence": [{"date": "2027-06-29"}]}, day, "2027-06-29") == "renewal on 29 Jun 2027, no renewal conversation yet")
check("7: a Q-08 sign covered by an open adoption action says so", plain.watch_sign({"trigger_id": "Q-08", "also_open": ["A-11"]}, day).endswith("(the open adoption action covers the unused features)"))
check("6: a worsening direction from the active share names it", why_mod.direction_label({"direction": "worsening", "series": {"activation_pct": {"status": "assessed", "direction": "flat"}, "active_30d_pct": {"status": "assessed", "direction": "falling"}}}) == "worsening (active share)")
check("6: a steady direction stays a bare word", why_mod.direction_label({"direction": "steady", "series": {}}) == "steady")
check("14: a passed renewal date is not said twice in a digest line", plain.renewal_suffix("The renewal date on record, 2026-10-25, passed 20 days ago.", {"date": "2026-10-25", "date_text": "25 October 2026", "days": -20}) == "" and plain.renewal_suffix("Renewal in 20 days.", {"date": "2026-12-05", "date_text": "5 December 2026", "days": 20}).startswith("Renews"))


# ---- read-through fixes
import datetime as _dt, quiet_risk, health_status as hs_mod   # noqa: E402  (the copy's)
check("1: the digest says what the watch is, one plain line under the heading", dsec.strip().splitlines()[1].startswith("Green accounts with several quiet signs at once (few people in touch, support stopped, fewer seats active, no renewal talk yet). The status stays green; this is a prompt to reconnect."), dsec[:400])
check("2: CSM-facing watch text says watch weight, never points (digest, board section, why)", not re.search(r"\bpoints?\b", dsec) and "watch weight" in wy and "The watch weight is a separate count" in bd and "watch points" not in bd, dsec[:300])
check("2: the JSON keeps `points`", wx["points"] == 12 and "points" in health()[g]["watch"], str(wx["points"]))
ren_short = plain.short_date(wx["renewal_date"]); tb_short = plain.short_date(wx["talk_by"])
check("3: the step uses talk_by (renewal minus the R-09 window), 'by <talk_by> (renewal <date>)', never 'before <renewal>'", f"by {tb_short} (renewal {ren_short})" in wx["step"] and "before" not in wx["step"] and tb_short != ren_short, wx["step"])
check("4: no 'watch task, yours' anywhere; the task reads 'Your task: ask the AE (name) to ...'", re.search(r"Your task: ask the AE \([^)]+\) to set up a call", dg) is not None and "watch task, yours" not in dg + wy)
check("7: why renames the heading 'Risk signals behind it' when a watch exists", "Risk signals behind it:" in wy and "\nSignals behind it:" not in wy)
check("10: why's first line uses the one date format, not ISO", wyraw.splitlines()[0].endswith(f"on {plain.date(day)}.") and day not in wyraw.splitlines()[0], wyraw.splitlines()[0])
check("8: not-assessed watch lines are plain words, field names stay in the JSON", "NPS response date not in the export" in dg and "contact roles blank" in dg and "nps_date" not in dg.split("Watch signs not assessed")[1].split("\n")[0] and "contacts[]" not in dg
      and "nps_date" in json.dumps(js(f"data/metrics/quiet/{g}.json")["not_assessed"]))
check("8: quiet_na maps every field name it knows and leaves unknown text alone", plain.quiet_na("contacts[].role (all blank)") == "contact roles blank" and plain.quiet_na("telemetry history (two readings with activated)") == "fewer than two seat readings in the window"
      and plain.quiet_na("something new") == "something new")
check("9: the digest explains an injected-instruction notice, with no bare trigger code", "possible injected instruction (text in the data that reads like an instruction; it was not followed)" in dg and "trigger X-INJECTION" not in dg)
check("13: the board marks the trajectory as 'Trend (context only)', not 'Direction'", "Trend (context only):" in bd and "> Direction: " not in bd)

# 6: the Q-10 clause names the green line from config
shutil.copy(ROOT / "config/history.json", tmp / "config/history.json")      # set_cfg() above emptied the quiet block
cfgq = quiet_risk.quiet_config()[0]; gl = cfgq["health_green_line"]
check("6: the green line is in config/history.json and is not a literal in the text", json.loads((tmp / "config/history.json").read_text(encoding="utf-8"))["quiet"]["health_green_line"] == gl and plain.green_line() == gl)
mk = lambda v: [{"date": _dt.date(2026, 10, 1), "health": gl + 20}, {"date": _dt.date(2026, 11, 10), "health": v}]
fire = quiet_risk.q10({"account_id": "x"}, {}, {"scores": mk(gl + 5)}, _dt.date(2026, 11, 14), cfgq)
below = quiet_risk.q10({"account_id": "x"}, {}, {"scores": mk(gl - 5)}, _dt.date(2026, 11, 14), cfgq)
check("6: Q-10 says 'still above the green line of <n>' only when the last reading is above it", fire[0] == "fire" and f"still above the green line of {gl}" in fire[1] and below[0] == "fire" and "above the green line" not in below[1], fire[1] + " | " + below[1])
check("6: the clause reads 'the health score has slid, though it is still above the green line of <n>'", plain.watch_sign({"trigger_id": "Q-10", "summary": fire[1]}, day) == f"the health score has slid, though it is still above the green line of {gl}"
      and plain.watch_sign({"trigger_id": "Q-10", "summary": below[1]}, day) == "the health score has slid")

# 11: Q-09 evidence is a quote about the absence, dated by the export; the renewal date is only in the summary
q9 = quiet_risk.q09({"account_id": "x", "renewal": {"date": "2027-06-23"}, "opportunities": []}, {"days_to_renewal": 200, "as_of": day}, {}, _dt.date.fromisoformat(day), cfgq, {"Q-02": True})
check("11: the Q-09 quote is 'no renewal opportunity on record as of <as_of>' with no future date; the renewal date is in the summary", q9[0] == "fire" and q9[2][0]["quote"] == f"no renewal opportunity on record as of {day}" and "2027" not in q9[2][0]["quote"] and q9[2][0]["date"] == day and "23 June 2027" in q9[1], str(q9))

# 5: one account, two lists: a Top-N action and the watch on the same account
clear(); topg = [a for a in js("actions/queue.json")["actions"] if a["in_digest"] and h0[a["account_id"]]["status"] in ("green", "green_expansion")]
if topg:
    ta = topg[0]; ga = ta["account_id"]
    write([q(ga, nm(ga), sg(ga), t) for t in STRONG], f"{day}.candidates.jsonl"); metrics(ga); pipeline(); dg5 = dgtext(tmp, day)
    top_lines = [l for l in dg5.splitlines() if re.match(r"\d+\. ", l)]
    mine = [l for l in top_lines if f"| {nm(ga)} |" in l]; others5 = [l for l in top_lines if f"| {nm(ga)} |" not in l]
    check("5: a Top-N line for an account that is also on watch says '(also on watch, see below)'; other lines do not", mine and all(l.endswith("(also on watch, see below)") for l in mine) and not any("also on watch" in l for l in others5), "\n".join(top_lines))
    check("5: and the watch section below lists that account", f"- {nm(ga)}: " in dg5.split("*Green, on watch*")[1])
    clear(); pipeline(); check("5: with no watch, no Top-N line carries the note", "also on watch" not in dgtext(tmp, day))
else: check("5: the copy has a green account with a Top-N action", False)
check("5: a Q-08 sign covered by the open adoption action says the action covers the unused features", plain.watch_sign({"trigger_id": "Q-08", "also_open": ["A-11"]}, day) == "a product they own is not used, or core features are not in use (the open adoption action covers the unused features)")

# 12: watch since / days on watch / change, from state/health/history.json
clear(); g = greens[0]
def hist_with(g, runs):
    p = tmp / "state/health/history.json"; hh = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
    hh.setdefault(g, {"account_name": nm(g), "runs": []})["runs"] = runs; p.write_text(json.dumps(hh), encoding="utf-8")
def prior(d, pts=None): return {"date": d, "status": "green", "reasons": [], "score": 0, "points": 0, **({"watch": {"points": pts, "indicators": ["Q-01"]}} if pts is not None else {})}
write([q(g, nm(g), sg(g), t, "confirmed") for t in STRONG], f"{day}.jsonl"); metrics(g)
hist_with(g, []); pipeline(); w0 = health()[g]["watch"]
check("12: first day on watch with no history: since today, 0 days, change new", w0["since"] == day and w0["days_on_watch"] == 0 and w0["change"] == "new", str(w0))
check("12: the day's history entry records the watch (points, indicator ids)", next(r for r in js("state/health/history.json")[g]["runs"] if r["date"] == day)["watch"] == {"points": 8, "indicators": ["Q-01", "Q-04", "Q-07"]})
hist_with(g, [prior("2026-11-10"), prior("2026-11-11", 9), prior("2026-11-12", 9), prior("2026-11-13", 6)])
pipeline(); w1 = health()[g]["watch"]
check("12: an unbroken run since 11 Nov 2026: since, days_on_watch (script) and 'up from 6' against the previous recorded day", w1["since"] == "2026-11-11" and w1["days_on_watch"] == 3 and w1["change"] == "up from 6", str(w1))
check("12: the queue entry carries since, days_on_watch and change", {k: js("actions/queue.json")["watch"][0].get(k) for k in ("since", "days_on_watch", "change")} == {"since": "2026-11-11", "days_on_watch": 3, "change": "up from 6"})
dg12 = dgtext(tmp, day); wy12 = run("scripts/why.py", nm(g))[1]
check("12: the digest and why show 'On watch since 11 Nov 2026 (3 days); weight up from 6'", "On watch since 11 Nov 2026 (3 days); weight up from 6" in dg12 and "On watch since 11 Nov 2026 (3 days); weight up from 6." in wy12, dg12[-300:])
hist_with(g, [prior("2026-11-10", 9), prior("2026-11-11", 9), prior("2026-11-12"), prior("2026-11-13", 8)]); pipeline(); w2 = health()[g]["watch"]
check("12: a day off watch breaks the run: since restarts after it, change same", w2["since"] == "2026-11-13" and w2["days_on_watch"] == 1 and w2["change"] == "same", str(w2))
hist_with(g, [prior("2026-11-12", 11), prior("2026-11-13", 11)]); pipeline(); w3 = health()[g]["watch"]
check("12: weight down from 11", w3["change"] == "down from 11" and w3["since"] == "2026-11-12" and w3["days_on_watch"] == 2, str(w3))
hist_with(g, [prior("2026-11-12", 11), prior("2026-11-13")]); pipeline(); check("12: previous day recorded but not on watch: new, since today", health()[g]["watch"]["change"] == "new" and health()[g]["watch"]["since"] == day)
run("scripts/health_status.py"); run("scripts/health_status.py"); check("12: a rerun on the same day gives the same answer", health()[g]["watch"]["since"] == day and health()[g]["watch"]["days_on_watch"] == 0)


print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
