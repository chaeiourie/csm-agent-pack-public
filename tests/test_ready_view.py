#!/usr/bin/env python3
"""Drafts a CSM can find, read and act on (WI-31; UAT E2E section 12, W-11, W-14; UI-078, UI-079, PM-08, PM-09, PM-11, SC-17):
one readable page per draft in drafts/<day>/ready/, named by account name and recipient (never a record id), with to, subject, body, the
must-check lines as a checklist, the verdict in plain words, a mail link only once the check passed, and an INTERNAL banner and a split
checklist on internal notes; /today shows each draft under its action; one account can be prepared without a full scan; an unknown
segment is named at ingest and treated as white glove instead of crashing the drafter.
Run: python3 tests/test_ready_view.py    (works in a throwaway copy of the repository; writes nothing in the repository)
"""
import json, os, re, shutil, subprocess, sys, tempfile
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

# ---- W-14: one account, no full scan
shutil.rmtree(work / "data/accounts", ignore_errors=True); shutil.rmtree(work / "data/metrics", ignore_errors=True)
rc, out = run("scripts/prepare_account.py", "--account", "Driftwood")
check("prepare_account reads the exports and prints the fact sheet of an account not on file yet", rc == 0 and "ingested " in out and "Fact sheet for Driftwood Heating" in out, out[-400:])
check("it writes the fact sheet file", any((work / "drafts").glob("*/001TR00330000DUMMY.facts.json")))
rc, out = run("scripts/prepare_account.py", "--account", "e")
check("a name that matches many accounts stops with the list, nothing guessed", rc != 0 and "matches" in out and "Name one by its id" in out, out[-300:])
rc, out = run("scripts/fact_sheet.py", "--account", "001TR99990000NONE")
check("an unknown account points to prepare_account.py, not to a full scan", rc != 0 and "prepare_account.py" in out, out[-300:])

# ---- the rest of the demo run (queue for /today)
rc, out = run("scripts/start.py"); check("the demo run builds", rc == 0, out[-300:])
run("scripts/rank_actions.py")
day = "2026-11-14"; d = work / f"drafts/{day}"; d.mkdir(parents=True, exist_ok=True)
src = work / "evals/runs/2026-11-14"
for p in list((src / "drafter").glob("001TR00330000DUMMY-accounting-sync-renewal.*")) + [src / "drafter_judgement/edge_reviewer_play/001TR00030000DUMMY-internal-ae.md"]:
    shutil.copy(p, d / p.name)
q = json.loads((work / "actions/queue.json").read_text(encoding="utf-8"))
act = next((a["action_id"] for a in q["actions"] if a["account_id"] == "001TR00330000DUMMY" and a.get("in_digest") and a["state"] == "open"), None)
check("the demo queue has the Driftwood action the sample draft answers", act == "act-001TR00330000DUMMY-A-14-2026-11-14", act)

sys.path.insert(0, str(work / "scripts")); os.environ["CSM_TODAY"] = day
import draft_lib
assert Path(draft_lib.__file__).resolve().is_relative_to(work)
sm = draft_lib.draft_summaries(day)
check("draft_summaries files each draft under its action id", [s["account_name"] for s in sm.get(act, [])] == ["Driftwood Heating"], list(sm))

rc, out = run("scripts/ready_view.py"); check("ready_view runs", rc == 0, out[-300:])
ready = d / "ready"; pages = sorted(p.name for p in ready.glob("*.md"))
check("one page per draft plus an index, in drafts/<day>/ready/", "index.md" in pages and len(pages) == 3, pages)
check("pages are named by account name and recipient, never by record id", all("DUMMY" not in n and "001tr" not in n.lower() for n in pages)
      and "driftwood-heating-aiko-khan-accounting-sync-renewal.md" in pages and "meridian-quay-building-services-dana-whitlock-internal-ae.md" in pages, pages)
em = (ready / "driftwood-heating-aiko-khan-accounting-sync-renewal.md").read_text(encoding="utf-8")
check("the email page shows to, subject and body", "**To:** Aiko Khan (aiko.khan@driftwoodheating.example)" in em and "**Subject:** Your accounting-sync connection expires" in em and "## The email" in em)
check("the must-check lines are a checklist on the page (UI-078)", em.count("- [ ] ") == 2 and "Confirm Aiko (Service Manager)" in em)
check("the verdict is in plain words (UI-079)", "Checked: the evidence-verifier passed all" in em)
check("a checked email carries a mail link that opens a new message (no send)", "](mailto:aiko.khan%40driftwoodheating.example?subject=" in em)
check("the machine header is not on the page", '"facts_used"' not in em and "```json" not in em)
nt = (ready / "meridian-quay-building-services-dana-whitlock-internal-ae.md").read_text(encoding="utf-8")
check("an internal note opens with an INTERNAL banner", nt.splitlines()[2].startswith("> **INTERNAL: not for the customer.**"), nt[:300])
check("an internal note separates the note to the AE from the CSM's own checklist (PD-12)", "## The note, to Dana Whitlock (the AE)" in nt and "## Your checklist (for you, not part of the note)" in nt
      and nt.index("## The note") < nt.index("## Your checklist") and "- [ ] Brief the AE" not in nt.split("## Your checklist")[0].split("## The note")[1])
check("an internal note never carries a mail link", "mailto:" not in nt)
idx = (ready / "index.md").read_text(encoding="utf-8")
check("the index lists ready drafts first, by account name and recipient", idx.index("Driftwood Heating") < idx.index("Meridian Quay") and "draft email to Aiko Khan" in idx, idx)

# an edit after the check: not checked, no mail link
dp = d / "001TR00330000DUMMY-accounting-sync-renewal.md"; dp.write_text(dp.read_text(encoding="utf-8").replace("Hi Aiko", "Hello Aiko"), encoding="utf-8")
run("scripts/ready_view.py"); em2 = (ready / "driftwood-heating-aiko-khan-accounting-sync-renewal.md").read_text(encoding="utf-8")
check("a draft edited after its check reads 'not checked yet' and has no mail link", "the draft was changed after the evidence-verifier checked it" in em2 and "mailto:" not in em2)
# a failed verdict: what the check found, one line each
v = json.loads((d / "001TR00330000DUMMY-accounting-sync-renewal.verdict.json").read_text(encoding="utf-8"))
v.update({"verdict": "fail", "must_fix": ["D6 the figure 12 is on no listed fact. Add the fact or remove it.", "J4: two asks in one email."], "draft_sha256": draft_lib.sha(dp)})
(d / "001TR00330000DUMMY-accounting-sync-renewal.verdict.json").write_text(json.dumps(v), encoding="utf-8")
run("scripts/ready_view.py"); em3 = (ready / "driftwood-heating-aiko-khan-accounting-sync-renewal.md").read_text(encoding="utf-8")
check("a failed check reads 'Not ready' and lists each problem in one sentence", "Not ready: the evidence-verifier failed 2 check(s)" in em3 and "1. D6 the figure 12 is on no listed fact." in em3 and "mailto:" not in em3, em3[:700])

v.update({"verdict": "held", "held_by": "second_review", "must_fix": []}); (d / "001TR00330000DUMMY-accounting-sync-renewal.verdict.json").write_text(json.dumps(v), encoding="utf-8")
run("scripts/ready_view.py"); em4 = (ready / "driftwood-heating-aiko-khan-accounting-sync-renewal.md").read_text(encoding="utf-8")
check("a draft held by the second review (WI-14) says so and has no mail link", "Held: two evidence-verifier reviews disagree" in em4 and "mailto:" not in em4, em4[:400])

# /today: each draft under its action, by account name and recipient
rc, out = run("scripts/today.py", "--no-write")
def section(text, title):      # find a /today section by its title, whatever its number
    m = re.search(r"^## \d+\. " + re.escape(title) + r".*?$(.*?)(?=^## |\Z)", text, re.M | re.S); return m.group(1) if m else ""
blk = section(out, "Today's actions, in order")
bl = blk.strip().splitlines(); i0 = next((i for i, l in enumerate(bl) if "Driftwood Heating" in l and l.startswith("- #")), None)
own = []      # the action's own block: its wrapped lines up to the next action
for l in (bl[i0 + 1:] if i0 is not None else []):
    if l.startswith("- "): break
    own.append(l)
sub = next((i for i, l in enumerate(own) if l.startswith("  - ")), None)
nxt = " ".join([own[sub]] + [l.strip() for l in own[sub + 1:] if not l.startswith("  - ")]) if sub is not None else ""
check("/today shows the draft right under its action, by recipient, with its page", nxt.startswith("  - Draft email to Aiko Khan:") and "ready/driftwood-heating-aiko-khan" in nxt, "\n".join(own))
d4 = section(out, "Drafts and decks to look at")
check("/today's drafts list names the account and recipient, never the record id (E2E section 12)", "for Meridian Quay Building Services, to Dana Whitlock" in d4 and "for 001TR" not in d4, d4[:500])

# write_verdict rebuilds the page
(ready / "meridian-quay-building-services-dana-whitlock-internal-ae.md").unlink()
run("scripts/write_verdict.py", str(d / "001TR00030000DUMMY-internal-ae.md"), json.dumps({"checks": []}))
check("write_verdict.py rebuilds the draft's page", (ready / "meridian-quay-building-services-dana-whitlock-internal-ae.md").is_file())

# ---- W-11: an unknown segment at ingest. A tier word such as "mid_market" is read as a labelled guess by WI-40 (held white glove);
# a value that is no tier word at all ("bucket_7") is what this covers
inbox = tmp / "inbox_mm"; shutil.copytree(work / "data/inbox", inbox)
acc = inbox / "salesforce/accounts.csv"; rows = acc.read_text(encoding="utf-8").splitlines()
hdr = rows[0].split(","); si = hdr.index("Segment__c")
rows = [",".join(c[:si] + ["bucket_7"] + c[si + 1:]) if c[0] == "001TR00330000DUMMY" else r for r, c in ((r, r.split(",")) for r in rows)]
acc.write_text("\n".join(rows) + "\n", encoding="utf-8")
rc, out = run("scripts/ingest.py", str(inbox), "--out", "state/tmp_accounts")
a = json.loads((work / "state/tmp_accounts/001TR00330000DUMMY.json").read_text(encoding="utf-8"))
check("ingest names an unknown segment in plain words", rc == 0 and "segment 'bucket_7' is not a segment the pack knows" in out and "Driftwood Heating" in out, out[-400:])
check("the account is treated as white glove (nothing sent), labelled assumed", a["segment"] == "white_glove" and a["segment_source"].startswith("assumed:") and "bucket_7" in a["segment_source"], a["segment_source"])

shutil.rmtree(tmp, ignore_errors=True)
print(f"\n{'all passed' if not fails else str(len(fails)) + ' failed'}")
sys.exit(1 if fails else 0)
