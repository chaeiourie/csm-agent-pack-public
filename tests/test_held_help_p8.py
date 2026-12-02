#!/usr/bin/env python3
"""Held-draft help, the filing gates, per-account confirmed recipients (P8) and the "derived" label on the green-churn ARR share.
Run: python3 tests/test_held_help_p8.py   (after ingest: the digest needs state/capabilities.json)"""
import builtins, io, json, os, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

import held_help as HH, confirm_recipients as CR, scribe, build_board

# ---- filing gates (held_help.gates), on a fake config and account record
CONF = {"config/do_not_contact.json": {"account_ids": ["BAD"], "emails": ["no@x.com"], "domains": ["blocked.org"]},
        "config/compliance.json": {"countries": {"Germany": {}, "_other_regions": {}}}}
ACCS = {"A1": {"country": "Germany", "contacts": [{"email": "a@ok.com", "first_name": "Ann"}]}, "NC": {"contacts": []}, "FR": {"country": "France", "contacts": []},
        "BAD": {"country": "Germany", "contacts": []}}
HH.load_json = lambda p, d=None: CONF.get(p, d); HH.accounts = lambda: ACCS
g = lambda **k: [x["code"] for x in HH.gates({"account_id": "A1", "to": "a@ok.com", "gatekeeper": None, "flags": [], **k})]
check("a clean draft passes every gate", g() == [])
check("an account on do-not-contact is not filed", g(account_id="BAD") == ["do-not-contact"])
check("a recipient address on do-not-contact is not filed", "do-not-contact" in g(to="No@X.com"))
check("a recipient domain on do-not-contact is not filed", "do-not-contact" in g(to="who@blocked.org"))
check("no country on record is not filed and says what to add", g(account_id="NC") == ["country"] and "country" in HH.gates({"account_id": "NC", "to": "z@z.com"})[0]["add"])
check("a country with no compliance rule is not filed", g(account_id="FR") == ["country"])
check("a gatekeeper REJECT is not filed", g(gatekeeper="reject", flags=["P4 other customer"]) == ["gatekeeper"])
check("a gatekeeper HOLD is still filed (a draft with flags), and held_help still explains it",
      g(gatekeeper="hold", flags=["V2"]) == [] and [r["code"] for r in HH.reasons({"draft": "d", "verdict": "pass", "account_id": "A1", "to": "a@ok.com", "gatekeeper": "hold", "flags": ["V2 open P1"]})] == ["gatekeeper-hold"])
check("every reason carries the words, what to add and how to re-run",
      all(r["words"] and r["add"] and r["rerun"] for s in ({"draft": "d", "verdict": v, "must_fix": ["a claim has no fact"]} for v in ("fail", "not verified", "edited after verification", "unreadable (x)"))
          for r in HH.reasons(s)) and "a claim has no fact" in HH.reasons({"draft": "d", "verdict": "fail", "must_fix": ["a claim has no fact"]})[0]["words"])

# ---- the scribe applies the gates only where a draft would really be filed in a mailbox
def run_status(email_mode, profile, **hdr):
    tmp = Path(tempfile.mkdtemp()); (tmp / "drafts/2026-11-28").mkdir(parents=True); (tmp / "drafts/2026-11-28/A1-x.md").write_text("x", encoding="utf-8")
    perms = {"profile": profile, "capabilities": {"email.draft": email_mode}}
    oR, oL, oP, oN, oS = scribe.ROOT, scribe.load_json, scribe.draft_lib.parse_draft, scribe.draft_lib.is_internal_note, scribe.draft_lib.sha
    try:
        scribe.ROOT = tmp; scribe.draft_lib.sha = lambda p: "h"; scribe.draft_lib.is_internal_note = lambda h: False
        scribe.draft_lib.parse_draft = lambda p: ({"account_id": "BAD", "to": "a@ok.com", "subject": "s", "segment": "scale", "play": "p", **hdr}, "body")
        scribe.load_json = lambda p, d=None: perms if p == "config/permissions.json" else ({"verdict": "pass", "draft_sha256": "h"} if p.endswith(".verdict.json") else None)
        return scribe.drafts_status("2026-11-28", {"profile": profile})[0]
    finally:
        scribe.ROOT, scribe.load_json, scribe.draft_lib.parse_draft, scribe.draft_lib.is_internal_note, scribe.draft_lib.sha = oR, oL, oP, oN, oS
s = run_status("draft", "real"); check("real filing on: a passing draft for a do-not-contact account is not filed, with the reason", not s["file_it"] and s["not_filed"][0]["code"] == "do-not-contact", s)
s = run_status("outbox", "real"); check("email.draft on outbox: nothing changes, the draft is parked as before", s["file_it"] and not s["not_filed"])
s = run_status("draft", "dummy"); check("the demo profile: nothing changes", s["file_it"] and not s["not_filed"])

# ---- P8 and the per-account list
accs = {"A1": {"contacts": [{"email": "a@ok.com"}, {"email": "b@ok.com"}]}, "N": {"contacts": [{"first_name": "x"}]}}
CR.accounts = lambda: accs
CONFIRMED = {}
CR.load_json = lambda p, d=None: {"accounts": CONFIRMED} if p == "state/confirmed_recipients.json" else CONF.get(p, d)
check("P8: an account whose record has no contact email is not applicable (the pack behaves as before)", CR.p8("N", accs["N"], ["z@z.com"])[0] == "ok")
r, why = CR.p8("A1", accs["A1"], ["a@ok.com"]); check("P8: with contact data and nothing confirmed, the draft is held and the words say what to run", r == "flag" and "confirm_recipients.py propose A1" in why, why)
CONFIRMED["A1"] = {"recipients": {"a@ok.com": {}}}
check("P8: a confirmed recipient passes", CR.p8("A1", accs["A1"], ["A@ok.com"])[0] == "ok")
check("P8: a recipient not on this account's list is held, even if it is on the record", CR.p8("A1", accs["A1"], ["b@ok.com"])[0] == "flag")
check("P8: another account's confirmed list does not count", CR.p8("A1", accs["A1"], ["a@other.com"])[0] == "flag")
rec, left = CR.proposal("A1", {"contacts": [{"email": "a@ok.com", "first_name": "Ann"}, {"email": "no@x.com"}, {"email": "q@blocked.org"}]})
check("propose: a do-not-contact address or domain is left out with the reason", list(rec) == ["a@ok.com"] and len(left) == 2, (rec, left))
accs_none = {"N": {"contacts": []}}
CR.accounts = lambda: accs_none
buf = io.StringIO(); so = sys.stdout; sys.stdout = buf
try: CR.cmd_propose(None)
finally: sys.stdout = so
check("propose with no contact data anywhere proposes nothing and says so", "nothing is proposed" in buf.getvalue())
# confirm: without the person's one-time code nothing is confirmed; with it, writes that account's list only (WI-15: a terminal check was faked by script -qec)
import person_gate as PG
os.environ["CSM_PERSON_DIR"] = tempfile.mkdtemp()
SHOWN = []; PG.DELIVER = SHOWN.append          # in-process: what the person's own terminal would show
CR.accounts = lambda: accs
tmp = Path(tempfile.mkdtemp()); CR.FINAL = tmp / "c.json"; CR.PROPOSED = tmp / "p.json"
PROP = {"accounts": {"A1": {"recipients": {"a@ok.com": {"name": "Ann"}}}}}
CR.load_json = lambda p, d=None: PROP if p == "state/confirmed_recipients.proposed.json" else ({"accounts": json.loads(CR.FINAL.read_text(encoding="utf-8"))["accounts"]} if p == "state/confirmed_recipients.json" and CR.FINAL.exists() else CONF.get(p, d))
class TTY(io.StringIO):
    def isatty(self): return True
osi, oso, ose = sys.stdin, sys.stdout, sys.stderr
try:
    sys.stdin = TTY(); sys.stdout = TTY(); sys.stderr = io.StringIO()
    try: CR.cmd_confirm("A1"); no_code = False
    except SystemExit: no_code = True
    issued = sys.stderr.getvalue()
    wrote_no_code = CR.FINAL.exists()
    try: CR.cmd_confirm("A1", "WRONG-CODE"); wrong = False
    except SystemExit: wrong = True
    wrote_wrong = CR.FINAL.exists()
    code = __import__("re").findall(r"\b[A-HJ-NP-Z2-9]{4}-[A-HJ-NP-Z2-9]{4}\b", SHOWN[-1])[-1]
    CR.cmd_confirm("A1", code)
finally:
    sys.stdin, sys.stdout, sys.stderr = osi, oso, ose
check("confirm with no code confirms nothing; the code goes to the person's own terminal, not into the output", no_code and not wrote_no_code and "REFUSED" in issued and "own terminal" in issued and SHOWN and SHOWN[-1].split()[-1] not in issued, issued)
check("confirm: a wrong code confirms nothing; the right one writes that account's list only",
      wrong and not wrote_wrong and list(json.loads(CR.FINAL.read_text(encoding="utf-8"))["accounts"]) == ["A1"] and list(json.loads(CR.FINAL.read_text(encoding="utf-8"))["accounts"]["A1"]["recipients"]) == ["a@ok.com"])
check("the code is used up once it is accepted", not (PG.person_dir() / PG.CODE_FILE).exists())
CR.cmd_revoke("A1"); check("revoke removes the list and P8 holds again", json.loads(CR.FINAL.read_text(encoding="utf-8"))["accounts"] == {})

# ---- state/confirmed_recipients.json is protected from agents (settings.json and the hook)
deny = json.loads((ROOT / ".claude/settings.json").read_text(encoding="utf-8"))["permissions"]["deny"]
check("settings.json denies Edit and Write on the confirmed recipient list", "Edit(state/confirmed_recipients.json)" in deny and "Write(state/confirmed_recipients.json)" in deny)
r = subprocess.run([sys.executable, str(ROOT / ".claude/hooks/path_guard.py")], input=json.dumps({"tool_name": "Bash", "tool_input": {"command": "echo x > state/confirmed_recipients.json"}, "cwd": str(ROOT), "agent_type": "risk-sentinel", "agent_id": "a"}), capture_output=True, text=True)
check("the shell guard refuses it for a subagent", r.returncode == 2)

# ---- the green-churn ARR share is labelled derived on the board and in the digest
w = {"arr": 300.0, "currency": "USD", "share_pct": 30.0, "days_to_renewal": 100, "rank": 1}
line = build_board.champion_line(w)
check("board: the ARR share is labelled derived and shows the computed figure", "30.0% of the portfolio's ARR, derived" in line, line)
check("board: with no ARR it says not weighed and shows no share", "not weighed" in build_board.champion_line({**w, "share_pct": None}) and "derived" not in build_board.champion_line({**w, "share_pct": None}))
hl = {"counts": {"green": 1}, "accounts": {"A": {"status": "green", "label": "Green", "account_name": "Acme", "why": [], "reasons": [], "champion_watch": w}}}
oL = scribe.load_json
scribe.load_json = lambda p, d=None: hl if p.startswith("state/health/") else oL(p, d)
try:
    txt = scribe.digest_text("2026-11-28", {"csm": {"name": "X"}, "drafts": {"stale_after_days": 7}}, {"actions": [], "counts": {"actions": 0}}, [], [], [], {}, "")
finally: scribe.load_json = oL
check("digest: the same share carries the derived label", "30.0% of the portfolio's ARR (derived)" in txt, [l for l in txt.split("\n") if "champion" in l])

print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
