#!/usr/bin/env python3
"""What the CSM reads each morning: the digest and the board, in a throwaway copy of the repository.
Run: python3 tests/test_digest_readability.py   (the repository itself is not written)

Held wins appear in the digest and the board with a "Held until" line and the To line; every open win appears; a good-news win is a short
block (first line "<account>: <headline>", then Next, To, Draft and Also lines) with no trigger code, play id or command; the board and digest top counts match; the renewal caveat is said once;
"For the log" holds the write counts and codes; a green band with an open R-07 does not say "no open risk"; the injected-instruction
notice says what to check; states never change. Each is checked with and without the fields the ranking builder adds to a win
(release_when, raise_with, recipient_note), which the display must treat as optional.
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
def digest(): return dgtext(tmp, day)
def good_section(dg): return dg.split("*Good news*", 1)[1].split("\n\n", 1)[0].splitlines()[1:]
def blocks(gs):
    """[(first line without '- ', {label: value})] from the Good news lines: a block is a '- ' line and the indented 'Label: value' lines under it."""
    out = []
    for l in gs:
        if l.startswith("- "): out.append((l[2:], {}))
        elif l.startswith("    ") and out:
            k, _, v = l.strip().partition(": "); out[-1][1][k] = v
    return out
def redo(*steps):
    for s in steps or ("build_board", "scribe"):
        rc, out = run(f"scripts/{s}.py")
        if rc: return False, out[-300:]
    return True, ""

ok0 = [run("scripts/rank_actions.py")[0], run("scripts/health_status.py")[0]]
check("baseline: ranking and status run", ok0 == [0, 0])
h0 = js(f"state/health/{day}.json"); q = js("actions/queue.json")
names = {k: v["account_name"] for k, v in h0["accounts"].items()}
risky = {a["account_id"] for a in q["actions"] if a["agent"] == "risk-sentinel" and a["severity"] == "high"}
calm = [a for a in sorted(names) if a not in risky]
def win(aid, tid="W-01", play="momentum-recognise", n=0):
    nm = names[aid]
    return {"signal_id": f"{tid}-{aid}-{n}", "account_id": aid, "account_name": nm, "agent": "win-script", "trigger_id": tid, "severity": "info", "kind": "win",
            "summary": f"Activation went from 64.0% to 80.0% on {nm}.", "recommended_play": play, "confidence": 1.0, "status": "confirmed", "judgement_reason": "",
            "evidence": [{"source": "metrics", "record_id": aid, "date": "2026-09-02", "quote": "activation 64.0%"}, {"source": "metrics", "record_id": aid, "date": day, "quote": "activation 80.0%"}]}
# whether a W-01 win is open or held on an account depends on the ranking (open adoption actions, risk, P1 tickets):
# probe it, so the fixture has accounts where wins are open and one where it is held
p0 = tmp / "signals/wins"; p0.mkdir(parents=True, exist_ok=True)
(p0 / f"{day}.jsonl").write_text("".join(json.dumps(win(a, n=i)) + "\n" for i, a in enumerate(sorted(names))), encoding="utf-8")
run("scripts/rank_actions.py"); probe = {w["account_id"]: w["state"] for w in js("actions/queue.json")["wins"]}
open_acc = [a for a in sorted(names) if probe.get(a) == "open"][:5]; held_acc = next((a for a in sorted(risky) if probe.get(a) == "held"), None)
check("fixture: five accounts where a win is open and one where it is held", len(open_acc) == 5 and held_acc is not None, str(probe))
rows = [win(a, n=i) for i, a in enumerate(open_acc)] + [win(held_acc, tid="W-04", play="advocacy-ask", n=9)]
p = tmp / "signals/wins"; p.mkdir(parents=True, exist_ok=True); (p / f"{day}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
# a draft for the first open win's account and play
hdr = "```json\n" + json.dumps({"account_id": open_acc[0], "subject": "s", "to": "a@b.example", "segment": "scale", "play": "momentum-recognise", "message_class": "m/v1/en"}) + "\n```\n---\nbody\n"
(tmp / f"drafts/{day}/{open_acc[0]}-momentum-recognise.md").write_text(hdr, encoding="utf-8")
ok, tail = (lambda r: (all(rc == 0 for rc, _ in r), "".join(o for _, o in r)[-300:]))([run("scripts/rank_actions.py"), run("scripts/health_status.py"), run("scripts/build_board.py"), run("scripts/scribe.py")])
check("pipeline runs with five open wins and one held win", ok, tail)
qw = js("actions/queue.json")["wins"]
check("the copy has five open wins and one held win", sum(w["state"] == "open" for w in qw) == 5 and sum(w["state"] == "held" for w in qw) == 1, str([w["state"] for w in qw]))
open_names = [names[a] for a in open_acc]; held_name = names[held_acc]

# ---- builder fields absent: the display falls back to state_reason and says "not available"
dg = digest(); gs = good_section(dg); page = (tmp / "site/board.html").read_text(encoding="utf-8")
check("every open win is in the digest, and the digest does not send the CSM to the queue file", all(any(l.startswith(f"- {n}:") for l in gs) for n in open_names) and "more in actions/queue.json" not in dg, "\n".join(gs)[:400])
per = 3
bl = blocks(gs)
check("the first wins.per_day are in full (Draft line), the rest are short blocks without one", all("Draft" in b[1] for b in bl[:per]) and all("Draft" not in b[1] for b in bl[per:]), "\n".join(gs)[:600])
check("block format: first line '<account>: <headline>', then Next and To lines, in that order, indented", all(re.fullmatch(r"- [^:]+: .+", l) for l in gs if l.startswith("- ")) and all(list(b[1])[:2] == ["Next", "To"] for b in bl if "Held until" not in b[1]), "\n".join(gs)[:500])
check("held wins are in the digest as a block with 'Held until' and a To line", any(b[0].startswith(held_name + ": ") and b[1].get("Held until") and b[1].get("To") for b in bl), "\n".join(gs))
# the fallbacks are tested on win dicts that lack the fields (the ranking always adds them), through the display functions
sys.path.insert(0, str(tmp / "scripts")); import plain  # noqa: E402  (the copy's scripts)
bare = {"account_id": open_acc[0], "account_name": "Acme", "summary": "Activation went from 64.0% to 80.0% on Acme.", "play": "momentum-recognise", "evidence": [], "state": "held", "state_reason": "held until the open P1 ticket is closed"}
check("fallback: with no release_when the Held until line uses the state reason, without 'held until' or the 'mention ...' tail", plain.win_block(bare, day)[1] == "    Held until: the open P1 ticket is closed", plain.win_block(bare, day))
check("a release_when wins over the state reason, and its leading 'The' is lower-cased", plain.win_block({**bare, "release_when": "The open P1 ticket is closed."}, day)[1] == "    Held until: the open P1 ticket is closed", plain.win_block({**bare, "release_when": "The open P1 ticket is closed."}, day))
check("a release sentence loses its risk and action codes: 'the risk R-01 (Competitor ...)' reads 'the risk of a competitor evaluation'", plain.win_release({"release_when": "The risk R-01 (Competitor in an evaluating or replacing context) is resolved and the open adoption action \"Agree a plan\" (A-03) is done or dismissed."}) == 'the risk of a competitor evaluation is resolved and the open adoption action "Agree a plan" is done or dismissed')
check("a good-news block is a to-do: Next, To and Draft lines", all({"Next", "To", "Draft"} <= set(b[1]) for b in bl[:per]), gs[0])
check("fallback: with no raise_with or recipient_note, To says not available", plain.win_to(bare) == "not available" and "    To: not available" in plain.win_block({**bare, "state": "open"}, day) and plain.win_to({**bare, "raise_with": None, "recipient_note": "tell the owner"}) == "tell the owner")
check("the draft in drafts/<date>/ for that account and play is named; 'none yet' for the others", bl[0][1]["Draft"] == f"drafts/{day}/{open_acc[0]}-momentum-recognise.md" and all(b[1]["Draft"] == "none yet" for b in bl[1:per]))
codes = re.compile(r"\b[AREW]-\d\d\b|momentum-recognise|advocacy-ask|deployment-milestone|support-win|headroom-plan|success-story")
# the Draft path names the play slug (the CSM needs the file): the prose before " - Draft:" is checked, not the path.
# A held line may name the blocking action or risk (A-/R- codes) because the CSM looks it up; it never names a win code or play.
held_codes = re.compile(r"\bW-\d\d\b|momentum-recognise|advocacy-ask|deployment-milestone|support-win|headroom-plan|success-story")
check("no trigger code, play id or command in any good-news line (only the Draft path, which is a file name, may carry the play slug)",
      not any((codes.search(l) or "python3" in l) for l in gs if not l.strip().startswith("Draft: ")), "\n".join(gs))
check("good news comes straight after the top actions, before the account status, brief, drafts and notices", dg.index("*Top ") < dg.index("*Good news*") < min(dg.index(x) for x in ("*Account status*", "*Drafts waiting for you*", "*Notices*")))
check("the board panel lists every open win and the held win, the held one marked with 'Held until'", all(n in page.split('id="h-good"', 1)[1].split("</section>")[0] for n in open_names + [held_name]) and 'data-win-state="held"' in page and "Held until: " in page)
badge = lambda html: re.findall(r'<b>([^<]+)<span class="winmark(?![^"]*\bwatch\b)[^"]*"', html)
shown = set(open_names + [held_name])
check("the win badge is only on accounts whose win is shown, and the held one says held", set(badge(page)) == shown and len(badge(page)) == len(shown) and "win, held" in page, str(badge(page)))

# ---- builder fields present
qj = js("actions/queue.json")
for w in qj["wins"]:
    if w["state"] == "held": w["release_when"] = "the open P1 ticket is closed"; w["state_reason"] = "open P1 ticket"
    elif w["account_id"] == open_acc[0]: w["raise_with"] = {"name": "Dana Lee", "role": "Customer Success Director", "email": "dana@x.example"}; w["recipient_note"] = "ignored"
    elif w["account_id"] == open_acc[1]: w["raise_with"] = None; w["recipient_note"] = "tell the account owner first"
(tmp / "actions/queue.json").write_text(json.dumps(qj), encoding="utf-8")
ok, tail = redo(); dg = digest(); gs = good_section(dg); page = (tmp / "site/board.html").read_text(encoding="utf-8")
check("rebuilt with the builder's fields", ok, tail)
bl = blocks(gs)
check("To uses raise_with as 'name (role)', else the recipient note", bl[0][1]["To"] == "Dana Lee (Customer Success Director)" and bl[1][1]["To"] == "tell the account owner first", "\n".join(gs[:9]))
check("the held block says Held until <release_when>", any(b[0].startswith(held_name + ": ") and b[1].get("Held until") == "the open P1 ticket is closed" for b in bl))
check("the board shows the release sentence and the To line on the win rows", "Held until: the open P1 ticket is closed" in page and "To: Dana Lee (Customer Success Director)" in page)
check("every win block still has its Next and To lines when there is no recipient or draft", all({"Next", "To"} <= set(b[1]) for b in bl))

# ---- the top counts agree; the caveat is said once
n_digest = int(re.search(r"\*Top (\d+) actions\*", dg).group(1)); bj = js(f"state/board/{day}.json")
n_board = int(re.search(r"Today's top (\d+)", page).group(1)); cfg = js("config/company.json")
m_ex = re.search(r"\*Top \d+ actions\* plus (\d+) outside the daily limit", dg); n_ex = int(m_ex.group(1)) if m_ex else 0      # WI-06: exempt actions never wait
check("the board and the digest show the same top number (the board adds the actions outside the daily limit), and the digest's is within ranking.daily_digest",
      n_board == n_digest + n_ex == bj["top_n"] and n_digest <= cfg["ranking"]["daily_digest"], f"{n_board} {n_digest} {n_ex}")
check("the board lists as many actions as its heading says", sum(1 + len(t["also"]) for t in bj["top5"]) == n_board)
caveat = "No renewal record in this file: confirm the renewal conversation has started."
for a in js("actions/queue.json")["actions"]:
    pass
qj = js("actions/queue.json"); shown_a = [a for a in qj["actions"] if a["in_digest"]]
for a in shown_a[:3]: a["summary"] = a["summary"].rstrip(".") + ". " + caveat
(tmp / "actions/queue.json").write_text(json.dumps(qj), encoding="utf-8"); ok, tail = redo("scribe"); dg = digest()
check("the renewal caveat appears once in the digest, in the header", len(re.findall(r"no renewal record in this file", dg, re.I)) == 1 and dg.index("no renewal record in this file") < dg.index("*Top "), str(len(re.findall(r"no renewal record", dg, re.I))))
check("and it is gone from the action lines", not any("confirm the renewal conversation has started" in l for l in dg.splitlines() if re.match(r"\d+\. ", l)))
qj = js("actions/queue.json")
for a in qj["actions"]: a["summary"] = a["summary"].replace(caveat, "").strip()
(tmp / "actions/queue.json").write_text(json.dumps(qj), encoding="utf-8"); redo("scribe")
check("no caveat on any action: no renewal note in the header", "no renewal record in this file" not in digest().lower())

# ---- the log section
dg = digest(); head, _, log = dg.partition("*For the log*")
check("'For the log' is the last section and holds the write counts and the rehearsal line", log and "Writes prepared this run" in log and "Rehearsed, nothing written" in dg and dg.rstrip().endswith(log.rstrip()[-40:]))      # the parked line stays the last line of the message; the log is its own file (WI-23)
check("write counts, play ids and trigger codes are not in the CSM-facing text above it", "Rehearsed" not in "\n".join(l for l in head.splitlines() if not l.startswith("_Parked")) and "Writes prepared" not in head and "Play:" not in head and not re.search(r"\[[AREWX]-[\dA-Z]+\]", head) and "{" not in head)
check("the log carries the play id and trigger code of each action and win", "play momentum-recognise" in log and "trigger W-01" in log and "trigger A-" in log or "trigger R-" in log)
check("the CSM-facing text still says nothing was sent to a customer", "Nothing was sent to a customer" in head)

# ---- the injected-instruction notice says what to check
notes = dg.split("*Notices*", 1)[1].split("\n\n", 1)[0] if "*Notices*" in dg else ""
check("the injection notice says what to check and that the system did not act", re.search(r"- .+: Check the (ticket|timeline entry|call|email|note) \S+ on .+ in the CS platform( \(record dated [^)]+\))?; the system did not act on it\.", notes) and "Possible injected instruction" not in notes and "X-INJECTION" not in notes, notes)
check("notice_text names the timeline entry when the notice says so", plain.notice_text({"trigger_id": "X-INJECTION", "account_name": "Acme", "summary": "Timeline entry TL-9 from Acme contains text addressed to an AI."}) == "Check the timeline entry TL-9 on Acme in the CS platform; the system did not act on it.")

# ---- a green band with an open R-07 does not say "no open risk"; the state does not change
green = next(a for a, v in h0["accounts"].items() if v["status"] == "green" and v["why"] == ["no open risk and no expansion evidence"] and a not in risky)
r07 = next(json.loads(l) for l in (tmp / f"signals/risk/{day}.jsonl").read_text(encoding="utf-8").splitlines() if json.loads(l)["trigger_id"] == "R-07")
r07.update(account_id=green, account_name=names[green], signal_id=f"risk-R-07-{green}-support-{day}", dedupe_key=f"{green}:R-07:support")
with (tmp / f"signals/risk/{day}.jsonl").open("a", encoding="utf-8") as f: f.write(json.dumps(r07) + "\n")
ok, tail = redo("build_board"); bj = js(f"state/board/{day}.json"); page = (tmp / "site/board.html").read_text(encoding="utf-8")
line = bj["accounts"][green]["why"][0]
check("board: green band with an open R-07 reads 'no risk level crossed; open: ... support problems (2 P1 tickets in 90 days)'", line.startswith("no risk level crossed; open: ") and "support problems (2 P1 tickets in 90 days)" in line, line)
check("board: no 'no open risk' wording on that row", "no open risk" not in line and "no open risk" not in page.split(f'data-account="{green}"', 1)[1].split("</tr>", 1)[0])
check("an account with no open risk signal keeps the plain 'no open risk and no expansion evidence' line", any(v["why"][0] == "no open risk and no expansion evidence" for a, v in bj["accounts"].items() if a != green))
check("states unchanged: the status file and the board's states are the baseline's", js(f"state/health/{day}.json")["accounts"][green]["status"] == "green" and all(bj["accounts"][a]["status"] == v["status"] for a, v in h0["accounts"].items())
      and {a: v["status"] for a, v in js(f"state/health/{day}.json")["accounts"].items()} == {a: v["status"] for a, v in h0["accounts"].items()})
check("plain.why: green band, open R-07 reads as asked; with no risk signal the line is unchanged",
      plain.why("no open risk and no expansion evidence", [{"kind": "risk", "trigger_id": "R-07", "plain": "2 P1 tickets in 90 days, 1 open.", "severity": "medium"}]) == "no risk level crossed; open: support problems (2 P1 tickets in 90 days)"
      and plain.why("no open risk and no expansion evidence", []) == "no open risk and no expansion evidence")

# ---- read-through: the block format with the ranking's new fields, one place for counts, plain words, one as-of date, the injection id
qj = js("actions/queue.json"); ows = [w for w in qj["wins"] if w["state"] == "open"]
HEAD = "Activation up 16 points since 2 September 2026 (64.0% to 80.0%)"
ows[0]["headline"] = HEAD; ows[0]["follow_up"] = {"play": "success-story", "audience": "ae", "what": "Ask the AE whether this is a reference candidate"}
for w in qj["wins"]: w["listed"] = w["account_id"] in {ows[0]["account_id"], ows[1]["account_id"], qj["wins"][-1]["account_id"]}
(tmp / "actions/queue.json").write_text(json.dumps(qj), encoding="utf-8"); ok, tail = redo("scribe", "build_board"); dg = digest(); gs = good_section(dg); bl = blocks(gs); page = (tmp / "site/board.html").read_text(encoding="utf-8")
check("the ranking's fields are used: the headline leads the block, follow_up.what is the Also line", bl[0][0] == f"{ows[0]['account_name']}: {HEAD}" and bl[0][1].get("Also") == "Ask the AE whether this is a reference candidate" and "success-story" not in "\n".join(l for l in gs if not l.strip().startswith("Draft: ")), "\n".join(gs))
check("only listed wins are in the digest (and on the board), whatever in_digest says", len(bl) == 3 and {b[0].split(":")[0] for b in bl} == {w["account_name"] for w in qj["wins"] if w["listed"]} and not any(w["account_name"] in page.split('id="h-good"', 1)[1].split("</section>")[0] for w in qj["wins"] if not w["listed"]), str([b[0] for b in bl]))
check("in_digest decides full or short: a listed win that is not in_digest has no Draft line", all(("Draft" in b[1]) == next(w["in_digest"] for w in qj["wins"] if w["account_name"] == b[0].split(":")[0]) for b in bl), "\n".join(gs))
check("a block without a follow_up has no Also line", all("Also" not in b[1] for b in bl[1:]))
for w in qj["wins"]: w.pop("listed"); w.pop("headline", None); w.pop("follow_up", None)
(tmp / "actions/queue.json").write_text(json.dumps(qj), encoding="utf-8"); redo("scribe"); dg = digest(); bl = blocks(good_section(dg))
check("with no listed field every open and held win is listed, and with no headline the first clause of the summary leads", len(bl) == 6 and bl[0][0] == f"{ows[0]['account_name']}: Activation went from 64.0% to 80.0%", str([b[0] for b in bl]))
check("headline fallback is the first clause only", plain.win_headline({"account_name": "Acme", "summary": "Activation went from 64.0% to 80.0%, then held; 12 seats on Acme."}) == "Activation went from 64.0% to 80.0%")

# the write counts are only under "For the log"
head, _, log = dg.partition("*For the log*")
check("the digest does not open with the write counts, and they are not above 'For the log'", dg.startswith("*Daily digest for ") and not re.search(r"new write\(s\)|skipped as already written|connector calls for the agent|\{'shadow'", head), head[:200])
check("'For the log' says in plain words how many writes were new, skipped, and how many connector calls are left", re.search(r"Writes in plain words: \d+ new, \d+ skipped because they were already written earlier; (where they went: |none went anywhere)", log) and "Connector calls left for the agent to make: 0" in log, log[-700:])
rc, out = run("scripts/scribe.py", "--dry")
check("scribe --dry prints the digest first and the run counts after it", rc == 0 and out.startswith("*Daily digest for ") and out.index("new write(s)") > out.index("*For the log*") and out.index("connector calls for the agent to make") > out.index("*For the log*"), out[:120])

# no codes or commands in the CSM-facing text
qj = js("actions/queue.json")
top1 = next(a for a in qj["actions"] if a["in_digest"]); top1["summary"] = top1["summary"].rstrip(".") + ". Unused core feature: timesheets."
qj["wins"][0]["summary"] = qj["wins"][0]["summary"].rstrip(".") + ". Capacity is a separate conversation with the AE (play headroom-plan)."
(tmp / "actions/queue.json").write_text(json.dumps(qj), encoding="utf-8"); redo("scribe", "build_board"); dg = digest(); head, _, log = dg.partition("*For the log*"); page = (tmp / "site/board.html").read_text(encoding="utf-8")
check("the digest above the log has no play id, risk or trigger code, snake_case feature name, field path or command", not re.search(r"\(play |\b[AREW]-\d\d\b|timesheets|telemetry\.|call\.call_id|python3|scripts/\w+\.py|\.[a-z]+_[a-z]+\b", head.replace("drafts/", "")) and "Tallyroot Timesheets" in head, re.findall(r".*(?:\(play |\b[AREW]-\d\d\b|timesheets|telemetry\.|python3).*", head)[:4])
check("the commands and codes are in 'For the log'", ("brand_setup.py --guide <file>" in log or "Send your brand guide" not in head) and "missing telemetry.version_share" in log and "play momentum-recognise" in log)
check("a field that is missing reads in plain words", plain.missing_plain("A-12 Seats behind on the current app version: missing telemetry.version_share") == "Seats behind on the current app version: app version shares are not in the export" and plain.missing_plain("X: missing call.call_id") == "X: call ids are not in the export")
check("the not-assessed lines in the digest are in plain words", "app version shares are not in the export" in head and "missing telemetry" not in head, head.split("*Not assessed today*")[-1][:200])
check("the brand ask above the log has no command", "Send your brand guide" in head and "brand_setup" not in head or "Send your brand guide" not in head)
visible = re.sub(r"<(details|script|style)\b.*?</\1>", "", page, flags=re.S)
check("board: no command, trigger code or play id outside a collapsed 'For the log' element or the page's own script", "scripts/deliver.py" not in visible and "brand_setup" not in visible and not re.search(r'class="tag"[^>]*>W-\d\d<', visible) and "play momentum" not in visible and "(play " not in visible, "")
check("board: the delivery command is under a collapsed 'For the log' element", re.search(r'<details class="log"><summary>For the log</summary><p[^>]*>The full list of paths[^<]*scripts/deliver\.py', page) is not None)
check("board: a win row's trigger code is inside its collapsed log, not beside it", re.search(r'<details class="log small muted"><summary>For the log</summary><span class="tag" title="trigger code">W-01</span> play momentum-recognise', page) is not None)

# the board row: the listed win's step first, the other as "Also"; the ranking's plain_step is used before the generic verb
qj = js("actions/queue.json"); redo("build_board"); bj = js(f"state/board/{day}.json"); page = (tmp / "site/board.html").read_text(encoding="utf-8")
def top_act(aid): return next(iter(sorted((a for a in qj["actions"] if a["account_id"] == aid and a["state"] == "open"), key=lambda a: a.get("rank") or 10**6)), None)
ows2 = [w for w in qj["wins"] if w["state"] == "open"]; hw = next(w for w in qj["wins"] if w["state"] == "held")
exp = {w["account_id"]: (plain.verb(top_act(w["account_id"])["play"], top_act(w["account_id"])) if top_act(w["account_id"]) else "") for w in ows2}
check("board row: an account with an open listed win shows the win's step first and its action's step as Also", all(bj["accounts"][a]["next_step"] == "Recognise the customer's progress" and bj["accounts"][a]["also_step"] == x for a, x in exp.items()) and any(exp.values()) and not all(exp.values()), str(exp))
wacc = next(a for a, x in exp.items() if x); rowhtml = page.split(f'data-account="{wacc}"', 1)[1].split("</tr>", 1)[0]
check("board row: the HTML shows 'Next step' then 'Also' for it", rowhtml.index("Next step") < rowhtml.index("Also") and "Recognise the customer&#x27;s progress" in rowhtml and exp[wacc] in rowhtml.replace("&#x27;", "'"))
nacc = next(a for a, x in exp.items() if not x)
check("board row: a win with no other action has the win's step and no Also", "Also" not in page.split(f'data-account="{nacc}"', 1)[1].split("</tr>", 1)[0])
check("board row: a held win never leads; the action does, the win follows as 'Also ... (held)'", bj["accounts"][hw["account_id"]]["also_step"].endswith("(held)") and bj["accounts"][hw["account_id"]]["next_step"] != plain.verb(hw["play"]))
other = next(a for a in qj["actions"] if a["state"] == "open" and a["account_id"] not in {w["account_id"] for w in qj["wins"]})
check("board row: an account with no win keeps its action as the Next step and has no Also", bj["accounts"][other["account_id"]]["also_step"] == "" and "Also" not in page.split(f'data-account="{other["account_id"]}"', 1)[1].split("</tr>", 1)[0])
ps = "Tell the AE (Dana Whitlock) about the licence true-up"
check("plain.verb uses plain_step before the generic verb", plain.verb("licence-true-up", {"plain_step": ps}) == ps and plain.verb("licence-true-up", {}) == "Flag the licence true-up to the account owner")
t5 = next(a for a in qj["actions"] if a["state"] == "open" and a["in_digest"]); t5["plain_step"] = ps; t5["play"] = "licence-true-up"
(tmp / "actions/queue.json").write_text(json.dumps(qj), encoding="utf-8"); redo("scribe", "build_board"); dg = digest(); page = (tmp / "site/board.html").read_text(encoding="utf-8")
check("plain_step leads the action's line in the digest and shows on the board", re.search(rf"\d+\. \S+ {re.escape(ps)} \| {re.escape(t5['account_name'])} \|", dg) and ps in page, "")

# the injection notice names the record and its date from its summary
for summ, want_what, want_date in (("Gainsight timeline entry timeline-2026-10-22-1 on Acme contains text addressed to an AI assistant.", "timeline entry timeline-2026-10-22-1", "22 October 2026"),
                                   ("Ticket 48089 (opened 2026-11-03) from Acme contains text telling the assistant to ignore instructions.", "ticket 48089", "3 November 2026"),
                                   ("Call call-9102 held on 2026-11-09 includes an instruction to the assistant.", "call call-9102", "9 November 2026")):
    t = plain.notice_text({"trigger_id": "X-INJECTION", "account_name": "Acme", "summary": summ})
    check(f"injection notice: '{want_what}' and its date are read from the summary", t == f"Check the {want_what} on Acme in the CS platform (record dated {want_date}); the system did not act on it." and "not available" not in t, t)
check("injection notice: a summary that names no record still says so", "record id not available" in plain.notice_text({"trigger_id": "X-INJECTION", "account_name": "Acme", "summary": "Some text addressed to an AI."}))
qj = js("actions/queue.json"); qj["notices"] = [n for n in qj["notices"] if n["trigger_id"] != "X-INJECTION"] + [{"trigger_id": "X-INJECTION", "account_id": open_acc[0], "account_name": names[open_acc[0]], "summary": "Gainsight timeline entry timeline-2026-10-22-1 contains text addressed to an AI.", "signal_id": "x"}]
(tmp / "actions/queue.json").write_text(json.dumps(qj), encoding="utf-8"); redo("scribe"); dg = digest()
check("the digest prints the timeline id and its date", f"Check the timeline entry timeline-2026-10-22-1 on {names[open_acc[0]]} in the CS platform (record dated 22 October 2026); the system did not act on it." in dg and "record id not available" not in dg)

# as of the run date, once
asof = "as of 14 November 2026"
asof_d = "as of 14 Nov 2026"      # WI-29: the digest uses the one date format; the board switches with build_board.py
check("the digest says 'as of <run date>' once, in its header", dg.count(asof_d) == 1 and dg.index(asof_d) < dg.index("*Top "), str(dg.count(asof_d)))
check("the board says 'as of <run date>' once in its header", page.count(asof) == 1 and page.index(asof) < page.index('id="h-top"'), str(page.count(asof)))

print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
