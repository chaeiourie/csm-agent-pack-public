#!/usr/bin/env python3
"""One final order on every surface, a readable digest, and views the CSM can read (WI-23, WI-25). Throwaway copy of the repository.
Run: python3 tests/test_morning_view.py

- the queue, /today, the digest and the board JSON list the digest's actions in ONE order, also after the briefing-writer moved one
- every action has `ranked_because`; its "#n" is its place; a moved action says "moved by the morning briefing" with the writer's reason
- the digest is one message with a board link; separate Slack alerts only for a Red account or exit language; < > & are escaped for Slack
- the commands tell the assistant to paste the output as a fenced block, never "above unchanged"
- today.py, why.py and scan_plan.py print lines under about 110 characters on demo data
"""
import json, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

# ---- command wording (no copy needed)
for n in ("why", "today", "scan"):
    t = (ROOT / f".claude/commands/{n}.md").read_text(encoding="utf-8")
    check(f"{n}.md: no 'unchanged' / 'above' instruction to show collapsed output", not re.search(r"above unchanged|output unchanged|exactly as it prints|show it as it is", t), n)
    check(f"{n}.md: tells the assistant to paste the output into the reply as a fenced block", "fenced block" in t and "paste" in t, n)

tmp = Path(tempfile.mkdtemp()) / "repo"
shutil.copytree(ROOT, tmp, ignore=shutil.ignore_patterns("__pycache__", ".git", "node_modules"))
def run(*args):
    r = subprocess.run([sys.executable, *args], cwd=tmp, capture_output=True, text=True); return r.returncode, r.stdout + r.stderr
def js(rel): return json.loads((tmp / rel).read_text(encoding="utf-8"))
rc, out = run("scripts/start.py"); check("start.py builds the demo run", rc == 0, out[-300:])
rc, out = run("scripts/health_status.py"); check("status runs", rc == 0, out[-200:])
day = js("actions/queue.json")["date"]
q = js("actions/queue.json")
dig = [a for a in q["actions"] if a["in_digest"] and a["state"] == "open"]
check("the queue file lists the digest's actions first, ranks 1..n with no gaps", [a["rank"] for a in dig] == list(range(1, len(dig) + 1)) and [a["rank"] for a in q["actions"]] == list(range(1, len(q["actions"]) + 1)))
check("every action has ranked_because; '#n' is its place", all(re.match(rf"Ranked #{a['rank']} because ", a.get("ranked_because", "")) for a in q["actions"]))
check("ranked_because names status, severity, segment and ARR", all(a["severity"] + " severity" in a["ranked_because"] and "ARR" in a["ranked_because"] and "status" in a["ranked_because"] for a in dig), dig[0]["ranked_because"])
check("no briefing yet: nothing says it was moved", not any("moved by the morning briefing" in a["ranked_because"] for a in q["actions"]))

def surfaces():
    rc, out = run("scripts/today.py", "--no-write"); today_ids = [int(m) for m in re.findall(r"^- #(\d+) ", out, re.M)]
    return today_ids
check("/today lists the actions in the queue's order, each with its ranked_because", surfaces() == [a["rank"] for a in dig] and all(a["ranked_because"] in run("scripts/today.py", "--no-write")[1].replace("\n  ", " ") for a in dig))

# ---- a briefing that moves the last digest action to the top
ids = [a["action_id"] for a in dig]
# swap the last two NEIGHBOURING actions that are not exit language (an action may never pass an R-10 between them)
pairs = [k for k in range(len(dig) - 1) if dig[k]["trigger_id"] != "R-10" and dig[k + 1]["trigger_id"] != "R-10"]
new = ids[:]; i, j = pairs[-1], pairs[-1] + 1; new[i], new[j] = new[j], new[i]
if dig[j]["severity"] == "low" and dig[i]["severity"] == "high": new = ids[:]; i, j = pairs[0], pairs[0] + 1; new[i], new[j] = new[j], new[i]
reasons = {x: f"The briefing put this {i + 1} today." for i, x in enumerate(new) if x != ids[i]}
(tmp / "state/scratch").mkdir(parents=True, exist_ok=True)
(tmp / "state/scratch/briefing.json").write_text(json.dumps({"headline": "One account leads today.", "story": ["The first action cannot wait."], "order": new, "order_reasons": reasons}), encoding="utf-8")
rc, out = run("scripts/briefing.py", "write", "state/scratch/briefing.json"); check("a re-order is stored", rc == 0, out[-300:])
q2 = js("actions/queue.json"); d2 = [a for a in q2["actions"] if a["in_digest"] and a["state"] == "open"]
check("the queue file now holds the briefing's order", [a["action_id"] for a in d2] == new and [a["rank"] for a in d2] == list(range(1, len(d2) + 1)))
moved = [a for a in d2 if a["moved_by_briefing"]]
check("a moved action says so, with the writer's reason and where the formula had it", moved and all("moved by the morning briefing from #" in a["ranked_because"] and "The briefing put this" in a["ranked_because"] for a in moved), str([a["ranked_because"] for a in moved][:1]))
check("the positional part is generated in code and matches the place (the formula place is the old rank)", all(a["ranked_because"].startswith(f"Ranked #{a['rank']} because") for a in d2) and all(f"from #{ids.index(a['action_id']) + 1}" in a["ranked_because"] for a in moved if a["action_id"] in ids))
# the briefing may not put an action above exit language (R-10) or a Red account
ex = next((a for a in dig if a["trigger_id"] == "R-10" and a["severity"] != "low"), None)
if ex:
    bad = [x for x in ids if x != ex["action_id"]] + [ex["action_id"]]
    (tmp / "state/scratch/briefing-bad.json").write_text(json.dumps({"headline": "x", "story": ["y"], "order": bad, "order_reasons": {x: "moved." for x in ids}}), encoding="utf-8")
    rc_, out_ = run("scripts/briefing.py", "write", "state/scratch/briefing-bad.json")
    check("briefing.py refuses a move that puts an action above exit language", rc_ != 0 and "keep their place at the top" in out_, out_[-300:])
rc, out = run("scripts/rank_actions.py"); q3 = js("actions/queue.json")
check("ranking again keeps the briefing's order (one rank, every surface)", [a["action_id"] for a in q3["actions"] if a["in_digest"] and a["state"] == "open"] == new, out[-200:])
rc, out = run("scripts/health_status.py"); rc2, tout = run("scripts/today.py", "--no-write")
check("/today follows the same final order", [int(m) for m in re.findall(r"^- #(\d+) ", tout, re.M)] == list(range(1, len(d2) + 1)) and tout.index(d2[0]["account_name"]) < tout.index(d2[1]["account_name"], tout.index(d2[0]["account_name"]) + 1))
rc, out = run("scripts/build_board.py"); board = (tmp / "site/board.html").read_text(encoding="utf-8")
pos = [board.find(json.dumps(a["account_name"])[1:-1]) for a in d2[:3]]
check("the board's first three actions are in the queue's order (it reads the queue, it does not re-rank)", rc == 0 and all(p >= 0 for p in pos) and "top5" in board and re.findall(r'"rank": (\d+)', board[board.find('"top5"'):])[:3] == ["1", "2", "3"], str(pos))
run("scripts/run_cost.py", "record", "--agent", "test", "--model", "m", "--tokens", "1", "--seconds", "1")
rc, out = run("scripts/scribe.py"); check("scribe runs", rc == 0, out[-300:])
sl = tmp / f"outbox/slack/{day}"; dg = (sl / "digest.md").read_text(encoding="utf-8")
numbered = re.findall(r"^(\d+)\. .*? \| (.*?) \| ", dg, re.M)
check("the digest lists the same accounts in the same order as the queue", [n[1] for n in numbered][:len(d2)] == [a["account_name"] for a in d2][:len(numbered)] and [int(n[0]) for n in numbered] == list(range(1, len(numbered) + 1)), str(numbered[:3]))
m_ = re.search(r"\*Top (\d+) actions\*(?: plus (\d+) outside)?", dg)
check("the digest's 'Top N' count (plus those outside the limit) equals the number of listed actions", m_ and int(m_.group(1)) + int(m_.group(2) or 0) == len(numbered), str(m_ and m_.group(0)))
check("the digest shows each ranked_because, and the moved action's reason", all(a["ranked_because"] in dg for a in d2) and "moved by the morning briefing" in dg)
check("the digest points to the board by its pack-folder name, not an absolute local path as if clickable", "site/board.html in your pack folder" in dg and str(tmp) not in dg.replace("digest-log.md", ""))
check("a moved action's reason shows once in the digest", all(dg.count(r) == 1 for r in reasons.values()), str([dg.count(r) for r in reasons.values()]))
alerts = [f for f in sl.glob("alert-*.md")]
red = {k for k, v in js(f"state/health/{day}.json")["accounts"].items() if v["status"] == "red"}
check("separate Slack alerts only for exit language or a Red account", alerts and all(any(f"alert-{a['action_id']}.md" == f.name and (a["trigger_id"] == "R-10" or a["account_id"] in red) for a in q3["actions"]) for f in alerts) and len(alerts) < len([a for a in q3["actions"] if a["state"] == "open" and a["severity"] == "high"]), [f.name for f in alerts])
check("the digest's codes and write counts are in a file beside it, linked", (sl / "digest-log.md").is_file() and "digest-log.md" in dg and "*For the log*" not in dg and "Writes prepared this run" in (sl / "digest-log.md").read_text(encoding="utf-8"))

# ---- Slack escaping
sys.path.insert(0, str(ROOT / "scripts"))
import scribe
check("Slack escaping: < > & become &lt; &gt; &amp; (& first)", scribe.slack_escape("a <monday> & <!channel>") == "a &lt;monday&gt; &amp; &lt;!channel&gt;")
check("the written digest has no raw angle bracket or bare ampersand", not re.search(r"<|>|&(?!amp;|lt;|gt;)", dg))
# ---- line widths on demo data
def widest(text):
    return [l for l in text.splitlines() if len(l) > 110 and " " in l.strip()]
rc, t = run("scripts/today.py", "--no-write"); check("today.py: no line over 110 characters (an unbreakable path or id aside)", rc == 0 and not widest(t), str(widest(t)[:1]))
rc, t = run("scripts/why.py", "Tanjong"); check("why.py: no line over 110 characters", rc == 0 and not widest(t), str(widest(t)[:1]))
rc, t = run("scripts/scan_plan.py", "--all"); check("scan_plan.py --all: no line over 110 characters", rc == 0 and not widest(t), str(widest(t)[:1]))

print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
