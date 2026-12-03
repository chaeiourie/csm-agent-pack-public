#!/usr/bin/env python3
"""Shorter, correctly scoped internal outputs (WI-35; UAT OQ Top 10, prompt audit F4 to F15, UI PD-12, UI-081):
the prep sheet is capped (300 words, counted by scripts/prep_check.py) with its history and battle card in a linked file; the "how we know" rule
covers only sources the customer did not give the CSM; a note to a colleague holds no checklist box and no pack code (N11); the run date's
weekday reaches the drafter and the reviewer from a script; the subject-line guidance is in the skill; the drafter loads only the skills of
its chosen output; and the commercial promise words are one list in config that the code reads and no prompt file spells out.
Run: python3 tests/test_internal_outputs.py    (works in a throwaway copy of the repository; writes nothing in the repository)
"""
import json, os, re, shutil, subprocess, sys, tempfile, glob
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

tmp = Path(tempfile.mkdtemp()); work = tmp / "repo"
shutil.copytree(ROOT, work, ignore=shutil.ignore_patterns(".git", "__pycache__", "worktrees", "dist", "site", "deck", "outbox", "drafts"))
def run(*args):
    r = subprocess.run([sys.executable, *args], cwd=work, capture_output=True, text=True, env={**os.environ, "CSM_TODAY": "2026-11-14"}); return r.returncode, r.stdout + r.stderr
if not (work / "data/accounts").is_dir() or not any((work / "data/accounts").glob("*.json")):
    rc, out = run("scripts/start.py"); check("the demo run builds (start.py)", rc == 0, out[-300:])
run("scripts/bootstrap_state.py"); run("scripts/health_status.py")
day = "2026-11-14"; os.environ["CSM_TODAY"] = day
sys.path.insert(0, str(work / "scripts"))
import draft_lib, prep_check
assert Path(draft_lib.__file__).resolve().is_relative_to(work)
rd = lambda p: (work / p).read_text(encoding="utf-8")
cfg = json.loads(rd("config/company.json"))

# ---- 1. the prep sheet cap, counted by script
d = work / f"drafts/{day}"; d.mkdir(parents=True, exist_ok=True)
INTERNAL = "INTERNAL: for the CSM only. Not for the customer."
long_ = d / "001TR00030000DUMMY.prep.md"; long_.write_text(INTERNAL + "\n\nGoal: " + " ".join(["word"] * 960) + "\n", encoding="utf-8")
rc, out = run("scripts/prep_check.py", str(long_))
check("a 965-word prep sheet fails the mechanical length check", rc == 1 and "the cap is 300" in out, out[-300:])
short = d / "001TR00040000DUMMY.prep.md"; short.write_text(INTERNAL + "\n\nGoal: " + " ".join(["word"] * 250) + "\n\nHistory and market context: history/001TR00040000DUMMY.md\n", encoding="utf-8")
(d / "history").mkdir(exist_ok=True); (d / "history/001TR00040000DUMMY.md").write_text(INTERNAL + "\n\n90-day arc\n" + " ".join(["w"] * 900), encoding="utf-8")
rc, out = run("scripts/prep_check.py", str(short)); check("a 250-word sheet that links its history file passes; the history does not count", rc == 0, out)
arc = d / "001TR00010000DUMMY.prep.md"; arc.write_text(INTERNAL + "\n\nGoal: x\n\n## 90-day arc\nDirection: flat.\n", encoding="utf-8")
rc, out = run("scripts/prep_check.py", str(arc)); check("a 90-day arc inside the sheet fails: it belongs in the history file", rc == 1 and "90-day arc" in out, out)
(d / "history/001TR00010000DUMMY.md").write_text(INTERNAL, encoding="utf-8"); arc.write_text(INTERNAL + "\n\nGoal: x\n", encoding="utf-8")
rc, out = run("scripts/prep_check.py", str(arc)); check("a history file the sheet does not link fails", rc == 1 and "does not link" in out, out)
noint = d / "001TR00050000DUMMY.prep.md"; noint.write_text("Goal: x\n", encoding="utf-8")
rc, out = run("scripts/prep_check.py", str(noint)); check("a sheet without the INTERNAL first line fails", rc == 1 and "first line" in out, out)
rc, out = run("scripts/validate_outputs.py", day)
check("validate_outputs warns on an over-cap prep sheet and does not count it as a problem", "WARNING: drafts/2026-11-14/001TR00030000DUMMY.prep.md" in out and "prep sheet" not in " ".join(l for l in out.splitlines() if l.startswith("PROBLEM")), out[-600:])
check("the cap is in config (drafts.prep_max_words = 300) and prep_check reads it", cfg["drafts"].get("prep_max_words") == 300 and prep_check.cap() == 300)
mp = rd(".claude/skills/meeting-prep/SKILL.md")
check("meeting-prep: 300 words, the check script, the history file linked from the sheet", "at most 300 words" in mp and "scripts/prep_check.py" in mp and "drafts/<today>/history/<account_id>.md" in mp and "History and market context: history/<account_id>.md" in mp)
check("meeting-prep: the battle card and the 90-day arc are in the history file, not the sheet", mp.index("## The history file") < mp.index("**Battle card for this account**") and "to the history file (never the sheet)" in mp)
check("/account-prep runs the length check", "prep_check.py" in rd(".claude/commands/account-prep.md"))

# ---- 2. the "how we know" rule is scoped to sources the customer did not give the CSM
check("meeting-prep scopes 'how we know' to sources the customer did not give the CSM directly",
      "covers sources the customer did not give you directly" in mp and "your own conversation" in mp)
ed = rd(".claude/agents/engagement-drafter.md")
check("the drafter carries the same scope", "covers what the customer did not tell the CSM" in ed)
sheet = draft_lib.fact_sheet("001TR00030000DUMMY", day)
calls = [f for f in sheet["facts"] if f["from_call"] and f["kind"] in ("signal", "call")]
check("Meridian has call facts on its sheet", bool(calls))
check("a call fact no longer says 'never ... say how we know'", calls and all("how we know" not in f["not_safe_because"] for f in calls), [f["not_safe_because"] for f in calls][:2])
acme = draft_lib.fact_sheet("001TR00010000DUMMY", day)      # this account has a reviewed signal taken from a call: its fact carries CALL_WHY
csig = [f for f in acme["facts"] if f["kind"] == "signal" and f["from_call"] and not f["not_safe_because"].startswith("a risk signal is internal")]      # a risk signal keeps its own reason
check("a signal fact from a call lets the CSM raise it with that contact (CALL_WHY)", bool(csig) and all("may raise it with that contact" in f["not_safe_because"] for f in csig),
      [(f["id"], f["not_safe_because"][:80]) for f in csig])
check("customer copy still never quotes the call", "customer copy never quotes the call" in draft_lib.CALL_WHY)

# ---- 3. a note to a colleague: no checklist box, no pack code (N11)
def note_checks(audience, note):
    p = d / f"001TR00030000DUMMY-internal-{audience}.md"
    h = {"kind": "internal_note", "audience": audience, "subject": "Heads-up", "account_id": "001TR00030000DUMMY", "action_ids": [], "segment": "white_glove",
         "play": "competitive-defence", "facts_used": [], "csm_must_check": []}
    body = note + "\n\nYour next steps\n- [ ] Brief Dana.\n- [ ] Add a timeline entry.\n- [ ] Open the CTA."
    p.write_text("```json\n" + json.dumps(h) + "\n```\n---\n" + body + "\n", encoding="utf-8")
    out = []; draft_lib.check_internal_note(p, h, body, lambda c, r, dt="": out.append((c.split()[0], r, dt)))
    return {c: (r, dt) for c, r, dt in out}
r = note_checks("ae", "Dana, a heads-up on the account.\n- [ ] Send this note to Dana today.\nAsk: join a call.")
check("N11 fails a checklist box inside a note to the AE", r.get("N11", ("",))[0] == "fail", r.get("N11"))
r = note_checks("ae", "Dana, a heads-up: A-11 fired (act-001TR00030000DUMMY-R-01-2026-11-14). Ask: join a call.")
check("N11 fails a pack code inside a note to the AE", r.get("N11", ("",))[0] == "fail" and "A-11" in r["N11"][1], r.get("N11"))
r = note_checks("ae", "Dana, a heads-up on the consolidation question. Ask: join a call next week.")
check("N11 passes a plain note whose checklist sits under 'Your next steps'", r.get("N11", ("",))[0] == "ok", r.get("N11"))
r = note_checks("ae", "Dana, a heads-up: renewal gate T-90 is open. Ask: join a call.")
check("N11 passes a playbook gate label such as T-90 (not a pack code)", r.get("N11", ("",))[0] == "ok", r.get("N11"))
r = note_checks("ae", "Dana, a heads-up: R-06 fired on the account. Ask: join a call.")
check("N11 fails a risk code such as R-06", r.get("N11", ("",))[0] == "fail" and "R-06" in r["N11"][1], r.get("N11"))
r = note_checks("self", "A reminder for you.\n- [ ] Call Gavin.")
check("N11 does not apply to a note to yourself", "N11" not in r)
de = rd(".claude/skills/draft-email/SKILL.md")
check("draft-email: the note is written to the colleague; the checklist is the CSM's and shown apart", "written TO the colleague" in de and "check N11 fails both" in de)
check("verify-output lists N11", "| N11 |" in rd(".claude/skills/verify-output/SKILL.md"))
check("draft-email: the plan opens with Recommendation / Why / What you do now (UI-081)", '"Recommendation:", "Why:" and "What you do now:"' in de)

# ---- 4. the weekday, from a script
check("the fact sheet carries the run date's weekday (a Saturday)", sheet.get("weekday", "").startswith("Saturday 14 November 2026") and "weekend" in sheet["weekday"], sheet.get("weekday"))
rc, out = run("scripts/fact_sheet.py", "--account", "001TR00030000DUMMY"); check("fact_sheet.py prints the run date with its weekday", "Run date: Saturday 14 November 2026" in out, out[:300])
check("a weekday is not called a weekend", "weekend" not in draft_lib.weekday_text("2026-11-16") and draft_lib.weekday_text("2026-11-16").startswith("Monday"))
run("scripts/rank_actions.py"); run("scripts/account_review.py", "plan")
rc, out = run("scripts/account_review.py", "context", "--account", "001TR00030000DUMMY")
check("account_review context names the weekday", rc == 0 and "Saturday 14 November 2026" in out.splitlines()[0], out[:300])
check("the drafter is told to write dates, never 'today' or 'this week'", 'never "today" or' in ed and "Run date" in ed)

# ---- 5. subject lines
check("draft-email: subject-line guidance (a human topic, not a metric; no ticket-count opening)", "a human topic in the customer's words" in de and "Not a metric" in de and "never opens the body with the customer's own support-ticket count" in de)

# ---- 6. load only the skill for the chosen output
sk = ed.split("Skills to read:")[1].split("\n\n")[0]
check("the drafter loads only the skills of the chosen output (draft-email is no longer 'always')", "ONLY the skills that output needs" in sk and "draft-email always" not in ed and "a prep sheet (white glove): meeting-prep" in sk)

# ---- 7. one list of banned and promise words, in config
dr = cfg["drafts"]
check("config holds the promise words, and they are all in the customer banned list", dr.get("promise_phrases") and set(dr["promise_phrases"]) <= set(dr["banned_phrases"]))
check("the code's promise list is the config list", draft_lib.PROMISE_WORDS == dr["promise_phrases"], draft_lib.PROMISE_WORDS)
phr = [p.lower() for p in dr["banned_phrases"] + dr["pressure_phrases"] + dr["promise_phrases"]]
listed = []
for f in sorted(glob.glob(str(work / ".claude/**/*.md"), recursive=True)):
    for i, line in enumerate(Path(f).read_text(encoding="utf-8").splitlines(), 1):
        low = re.sub(r"price, discount, (?:contract )?term,? (?:or )?roadmap date", " ", line.lower())      # CLAUDE.md's Never 5 policy sentence is a rule, not the list
        hits = {p for p in phr if re.search(r"(?<![a-z])" + re.escape(p) + r"(?![a-z])", low)}
        if len(hits) >= 5: listed.append(f"{Path(f).relative_to(work)}:{i} {sorted(hits)}")
check("no prompt file spells out the banned or promise list (it points to config)", not listed, "; ".join(listed[:4]))

shutil.rmtree(tmp, ignore_errors=True)
print(f"\n{'all passed' if not fails else str(len(fails)) + ' failed'}")
sys.exit(1 if fails else 0)
