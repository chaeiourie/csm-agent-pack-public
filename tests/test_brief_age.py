#!/usr/bin/env python3
"""WI-42: the weekly brief says which week it is, refuses stale and duplicate cards, and never silently falls back to last week's.

Covers: the one age function (current, old, future, a six-week-old week with a fresh built_at), the week label and stale banner on
the weekly page block and the battle card, fetch_brief's status file and brief_match refusing the older inbox brief after a refusal,
duplicate card ids (refused by fetch_brief, re-keyed by normalise_brief, never EQUIVALENT), `brief_match.py --account NOPE123`
(exit 1, one line, no customer names) and "brief not active" with no competitor website. The incident tone rule is covered by the engine tests (apps/sentinel/tests).
Run: python3 tests/test_brief_age.py
"""
import copy, json, shutil, subprocess, sys, tempfile
from datetime import date
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = 0
def check(name, ok, detail=""):
    global fails; fails += 0 if ok else 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"  [{detail}]"))

import brief_age, battlecard, fetch_brief, compare_briefs, weekly_page
from common import normalise_brief

# ---- the age function
run = date(2026, 11, 14)
a = brief_age.age("2026-11-09", run)
check("a brief for the week just started is current, no banner", a["state"] == "current" and a["banner"] is None and a["label"] == "Week of 9 November 2026", str(a))
check("a brief for next Monday (2 days ahead) is still current", brief_age.age("2026-11-16", run)["state"] == "current")
o = brief_age.age("2026-10-05", run)
check("a six-week-old week is old, with a banner naming the week and the weeks", o["state"] == "old" and o["weeks_old"] == 5 and "5 weeks" in o["banner"] and "5 October 2026" in o["banner"], str(o))
f = brief_age.age("2027-01-04", run)
check("a future-dated week is future, with a banner", f["state"] == "future" and "has not started yet" in f["banner"], str(f))
check("a week that is not a date is unknown, with a banner", brief_age.age("soon", run)["state"] == "unknown" and brief_age.age("soon", run)["banner"])
check("the heading says 'This week's' only for a current brief", brief_age.heading("2026-11-09", run) == "This week's market brief" and "This week" not in brief_age.heading("2026-10-05", run) and "week of 5 October 2026" in brief_age.heading("2026-10-05", run))

# ---- week label and stale banner on the battle card and the page block
item = {"id": "c1", "vendor": "V", "title": "T"}
b_old = battlecard.block(item, "2026-10-05"); b_now = battlecard.block(item, "2026-11-09")
check("battle card block carries its week label; stale banner only when old", b_old["week_label"] == "Week of 5 October 2026" and b_old["stale_banner"] and b_now["week_label"] == "Week of 9 November 2026" and b_now["stale_banner"] is None)
full = dict(b_old, label="x", customer_question=None, talk_track=None, counter_arguments=None, why_it_matters=None, next_step=None, link=None, source_map=None)
check("weekly page battle card shows the stale banner and the week", "Out of date" in weekly_page.bc_html(full) and "Week of 5 October 2026" in weekly_page.bc_html(full))
check("prep sheet battle card text shows the stale banner", "Out of date" in battlecard.as_text([dict(full, vendor="V", title="T", text_source=None)]))

# ---- duplicate ids
dupweek = {"week": "2026-11-09", "company": "Tallyroot", "schema": "sentinel.week/1", "cards": [
    {"id": "dup", "vendor": "Wrenchly", "title": "A", "tests": ["replace"], "modules": [], "talk_track": "Wrenchly track"},
    {"id": "dup", "vendor": "Orbitask", "title": "B", "tests": ["replace"], "modules": [], "talk_track": "Orbitask track"}]}
check("fetch_brief refuses a week with duplicate card ids", any("duplicate card id" in p for p in fetch_brief.problems(dupweek, "sentinel.week/1")))
ids = [c["id"] for c in normalise_brief(dupweek)["cards"]]
check("normalise_brief re-keys the repeated id so ids are unique", len(set(ids)) == 2 and ids[0] == "dup", str(ids))
check("compare_briefs never calls a duplicate-id file EQUIVALENT", compare_briefs.compare(dupweek, dupweek)["verdict"] == "DIFFERENT")

# ---- no competitor website: brief not active
ok, why = brief_age.brief_active({"vendors": [{"name": "Acme", "sources": []}]})
check("no competitor website means the brief is not active, and says so", ok is False and why.startswith("brief not active") and "Acme" in why, why)
check("a configured website means active", brief_age.brief_active({"vendors": [{"name": "Acme", "sources": [{"kind": "rss", "url": "https://acme.example/feed"}]}]})[0])
pr = brief_age.propose_sites(["Deputy"])
check("set-up helper proposes likely sites for the CSM to confirm, unconfirmed", pr and pr[0]["candidates"][0] == "https://deputy.com" and pr[0]["confirmed"] is False)

r_ = subprocess.run([sys.executable, str(ROOT / "scripts/brief_age.py"), "sites", "Deputy", "Orbitask"], cwd=ROOT, capture_output=True, text=True)
check("WI-42 set-up CLI: brief_age.py sites prints unconfirmed proposals, one per name, and stores nothing",
      r_.returncode == 0 and "https://deputy.com" in r_.stdout and "https://orbitask.com" in r_.stdout and "unconfirmed" in r_.stdout and "nothing fetched or stored" in r_.stdout, r_.stdout + r_.stderr)
r_ = subprocess.run([sys.executable, str(ROOT / "scripts/brief_age.py"), "sites"], cwd=ROOT, capture_output=True, text=True)
check("brief_age.py sites with no names uses the configured competitors", r_.returncode == 0 and "Wrenchly" in r_.stdout, r_.stdout[:200])
_setup = (ROOT / ".claude/commands/setup.md").read_text(encoding="utf-8")
check("set-up offers the sites as proposals the CSM confirms (setup.md, command-reference)",
      "brief_age.py sites" in _setup and "until you say yes" in _setup and "brief_age.py sites" in (ROOT / ".claude/skills/command-reference/SKILL.md").read_text(encoding="utf-8"))

# ---- steps that need the demo portfolio, in a throwaway copy
tmp = Path(tempfile.mkdtemp()) / "repo"
for d in ("scripts", "config", "schemas", "signals", "playbooks", "data", "site"): shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
shutil.copytree(ROOT / "tests/fixtures", tmp / "tests/fixtures")
def sh(*a):
    r = subprocess.run([sys.executable, *a], cwd=tmp, capture_output=True, text=True); return r.returncode, r.stdout, r.stderr
rc, o_, e_ = sh("scripts/start.py")
check("setup: demo run built", rc == 0, (o_ + e_)[-200:])
rc, out, err = sh("scripts/brief_match.py", "--account", "NOPE123")
names = [json.loads(p.read_text(encoding="utf-8"))["name"] for p in (tmp / "data/accounts").glob("*.json")]
check("brief_match --account NOPE123 exits 1 and prints one line, no customer names", rc == 1 and out.strip() == "unknown account: NOPE123" and not err.strip() and not any(n in out for n in names), f"{rc} {out[:200]!r} {err[:100]!r}")
rc, out, err = sh("scripts/brief_match.py", "--account")
check("brief_match --account with no value is an error, and prints nothing else", rc == 1 and "needs an account id" in out and not any(n in out for n in names))
first = sorted(json.loads(p.read_text(encoding="utf-8"))["name"] for p in (tmp / "data/accounts").glob("*.json"))[0]
fid = sorted(p.stem for p in (tmp / "data/accounts").glob("*.json"))[0]
rc, out, err = sh("scripts/brief_match.py", "--account", fid)
others = [n for n in names if n != json.loads((tmp / f"data/accounts/{fid}.json").read_text(encoding="utf-8"))["name"]]
check("brief_match --account <id> prints only that account's lines, no other customer's name", rc == 0 and not any(n in out for n in others), str([n for n in others if n in out][:3]))
rc, out, err = sh("scripts/battlecard.py", "--account", "NOPE123")
check("battlecard --account NOPE123 exits 1 too", rc == 1 and "unknown account" in out)
rc, out, err = sh("scripts/brief_match.py")
check("setup: brief_match works with the committed brief", rc == 0 and "Brief week" in out, out[:200])
# the newest week was refused: the status file says so, and the older inbox brief is not used in its place
inbox_week = json.loads((tmp / "data/inbox/brief/week.json").read_text(encoding="utf-8"))["week"]
sd = tmp / "state/brief"; sd.mkdir(parents=True, exist_ok=True)
(sd / "status.json").write_text(json.dumps({"schema": "csm.brief_status/1", "result": "refused", "week": "2026-11-16", "reason": "failed its publish check (x)", "inbox_week_kept": inbox_week}), encoding="utf-8")
rc, out, err = sh("scripts/brief_match.py")
check("after a refusal brief_match does not use last week's brief", rc != 0 and "not assessed" in (out + err) and "refused" in (out + err) and "Brief week" not in out, (out + err)[:300])
(sd / "status.json").write_text(json.dumps({"schema": "csm.brief_status/1", "result": "refused", "week": "2026-11-16", "reason": "x", "inbox_week_kept": "2026-01-05"}), encoding="utf-8")
rc, out, err = sh("scripts/brief_match.py")
check("a different brief put into the inbox lifts the block", rc == 0 and "Brief week" in out)
# a file saved into an inbox that was empty when the refusal was recorded lifts the block too
(sd / "status.json").write_text(json.dumps({"schema": "csm.brief_status/1", "result": "refused", "week": "2026-11-16", "reason": "failed its publish check.", "inbox_week_kept": None}), encoding="utf-8")
rc, out, err = sh("scripts/brief_match.py")
check("a brief saved into an inbox that was empty at the refusal lifts the block", rc == 0 and "Brief week" in out, (out + err)[:200])
(sd / "status.json").write_text(json.dumps({"schema": "csm.brief_status/1", "result": "refused", "week": "2026-11-16", "reason": "failed its publish check.", "inbox_week_kept": inbox_week}), encoding="utf-8")
rc, out, err = sh("scripts/brief_match.py")
check("the refusal message has no doubled full stop and the kept week reads 'the week of 9 November 2026'", ".." not in out + err and "the week of 9 November 2026" in out + err, (out + err)[:300])
rc, out, err = sh("scripts/battlecard.py", "--account", fid)
check("battlecard gives the refusal reason when the brief is blocked", "refused" in out and "not assessed" in out, out[:200])
import brief_age as _ba
check("running text names the brief's own week when it is not this week's", _ba.phrase("2026-11-09", date(2026, 11, 14)) == "this week's brief" and _ba.phrase("2026-10-05", date(2026, 11, 14)) == "the brief for the week of 5 October 2026" and "week of 5 October 2026" in _ba.fyi_title("2026-10-05", "default", date(2026, 11, 14)))
# fetch_brief writes the status file
rc, out, err = sh("scripts/fetch_brief.py", "--check")
st = json.loads((sd / "status.json").read_text(encoding="utf-8")) if (sd / "status.json").is_file() else {}
check("fetch_brief writes state/brief/status.json with the result and age", st.get("schema") == "csm.brief_status/1" and st.get("result") and "run_date" in st, str(st)[:200])
# a six-week-old week with a fresh built_at is not called "fresh" by fetch_brief
(tmp / "apps/sentinel").mkdir(parents=True, exist_ok=True); shutil.copytree(ROOT / "apps/sentinel/contract", tmp / "apps/sentinel/state/store", ignore=shutil.ignore_patterns("published", "*.md"))
shutil.rmtree(tmp / "apps/sentinel/state/store/published", ignore_errors=True)
for f in (tmp / "apps/sentinel/state/store").glob("week-of-2026-11-09*"): f.unlink()
oldw = json.loads((tmp / "apps/sentinel/state/store/week-of-2026-11-16.week.json").read_text(encoding="utf-8")); oldw["week"] = "2026-10-05"; oldw["built_at"] = "2026-11-13T07:00:00+08:00"
(tmp / "apps/sentinel/state/store/week-of-2026-11-16.week.json").unlink(); (tmp / "apps/sentinel/state/store/week-of-2026-10-05.week.json").write_text(json.dumps(oldw), encoding="utf-8")
rc, out, err = sh("scripts/fetch_brief.py", "--check")
check("fetch_brief does not call an old week with a fresh built_at fresh, and prints its banner", "fresh:" not in out and "Out of date" in out and "not this week" in out, out[:500])
shutil.rmtree(tmp.parent, ignore_errors=True)
print(f"\n{'FAILED: ' + str(fails) if fails else 'ALL PASSED'}")
sys.exit(1 if fails else 0)
