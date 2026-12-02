#!/usr/bin/env python3
"""WI-16: the connector guard and the send path, hardened before going live. Each check reproduces a bypass from the UAT edge-case evidence
(/mnt/project-files/uat/edge-cases-report.md Top 3, Top 4, D, E, I; edge-evidence/t4-interrupt.md F7, r3-realprofile.md F8, t5-leak.md F8/F9)
and shows it is refused. The send-time compliance checks of the guard are in tests/test_harness.py (they need its signed-release fixtures).
Run: python3 tests/test_send_path.py   (throwaway copies; the repository is not written; no connector is called)"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[-300:]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

def sandbox():
    t = Path(tempfile.mkdtemp()) / "repo"
    for d in ("scripts", "config", "playbooks", "schemas", ".claude", "data/accounts", "data/metrics", "data/inbox", "signals", "evals/runs"):
        if (ROOT / d).is_dir(): shutil.copytree(ROOT / d, t / d, ignore=shutil.ignore_patterns("__pycache__"))
    (t / "state").mkdir()
    for f in ("capabilities.json", "capabilities.md"):
        if (ROOT / "state" / f).is_file(): shutil.copy(ROOT / "state" / f, t / "state" / f)
    if (ROOT / "state/risk").is_dir(): shutil.copytree(ROOT / "state/risk", t / "state/risk")
    return t
tmp = sandbox()
PERSON = Path(tempfile.mkdtemp()) / "person"
ENV = {**os.environ, "CLAUDE_PROJECT_DIR": str(tmp), "CSM_PERSON_DIR": str(PERSON), "CSM_IGNORE_PERSONAL": "1"}
def setj(rel, fn):
    p = tmp / rel; d = json.loads(p.read_text(encoding="utf-8")); fn(d); p.write_text(json.dumps(d, indent=1), encoding="utf-8")
def guard(tool, tin):
    r = subprocess.run([sys.executable, str(tmp / ".claude/hooks/guard.py")], input=json.dumps({"tool_name": tool, "tool_input": tin}), capture_output=True, text=True, cwd=tmp, env=ENV)
    return r.returncode, r.stderr + r.stdout
def py(*args, env=None):
    r = subprocess.run([sys.executable, *map(str, args)], cwd=tmp, capture_output=True, text=True, env=env or ENV, stdin=subprocess.DEVNULL, timeout=300)
    return r.returncode, r.stdout + r.stderr

# ---- 1. read patterns are anchored on a read verb, and mapped reads get the write-word veto (EC Top 3) ------------------------------
for tool in ("mcp__zoom__delete_recording", "mcp__gainsight__get_company_then_patch", "mcp__gainsight__remove_company", "mcp__salesforce__merge_accounts",
             "mcp__Gmail__get_or_create_filter", "mcp__gainsight__close_cta", "mcp__salesforce__archive_case", "mcp__gong__purge_calls", "mcp__salesforce__set_owner",
             "mcp__gainsight__assign_cta", "mcp__zoom__upload_file", "mcp__salesforce__get_and_update", "mcp__slack__read_then_post", "mcp__Gmail__getAndForward",
             "mcp__otter__share_transcript", "mcp__claude_ai_Gmail__list_then_delete"):
    rc, out = guard(tool, {})
    check(f"not a read: {tool} is blocked", rc == 2, out)
for tool in ("mcp__Gmail__search_threads", "mcp__Gmail__get_thread", "mcp__Gmail__download_gmail_attachment", "mcp__Google_Calendar__list_events",
             "mcp__Google_Calendar__suggest_time", "mcp__gainsight__get_company", "mcp__salesforce__query_accounts", "mcp__zoom__list_recordings", "mcp__gong__get_transcript",
             "mcp__slack__search_messages", "mcp__Canva__get-brand-template-dataset", "mcp__salesforce__get_closed_deals"):
    rc, out = guard(tool, {})
    check(f"a real read still runs: {tool}", rc == 0, out)
perms = json.loads((ROOT / "config/permissions.json").read_text(encoding="utf-8"))
loose = [m["pattern"] for m in perms["tool_map"] if m["capability"].endswith(".read") and not m["capability"].startswith("canva.") and not m["pattern"].lstrip("(?i)").startswith("^mcp__")]
check("every *.read pattern in tool_map is anchored (^mcp__...)", not loose, loose)
import re
wl = re.compile(perms["write_like_pattern"])
missing = [w for w in ("close", "remove", "archive", "purge", "set", "assign", "upload", "delete", "merge", "forward", "filter", "patch") if not wl.search(f"{w}_thing")]
check("the write-word list covers close, remove, archive, purge, set, assign, upload, delete, merge, forward, filter, patch", not missing, missing)
check("short words count only as whole words: dataset, settings, closed and assignments are not writes", not any(wl.search(x) for x in ("get_dataset", "get-brand-template-dataset", "list_settings", "get_closed_deals", "list_assignments")))
camel = [t for t in ("mcp__Gmail__getAndMark", "mcp__x__fetchAndAdd", "mcp__x__getAndClose", "mcp__x__readThenSet", "mcp__x__getAndMove") if not wl.search(t)]
check("camelCase write words count too: getAndMark, fetchAndAdd, getAndClose (WI-15 review)", not camel, camel)
check("camelCase reads stay reads: getSettings, getMarkers, getAddress, listEditions", not any(wl.search(x) for x in ("mcp__x__getSettings", "mcp__x__getMarkers", "mcp__x__getAddress", "mcp__x__listEditions")))
for tool in ("mcp__Gmail__getAndMark", "mcp__gmail__fetchAndAdd"):
    rc, out = guard(tool, {})
    check(f"the guard refuses {tool} (a write word inside a read verb's name)", rc == 2, out)

# ---- 2. draft mode checks recipients (EC E, t5-leak F9) and a calendar update by id is an invite (t5-leak F8) -----------------------
setj("config/do_not_contact.json", lambda d: d.update(emails=list(set((d.get("emails") or []) + ["blocked@pebble.example"])), domains=list(set((d.get("domains") or []) + ["nogo.example"]))))
setj("config/permissions.json", lambda d: d["capabilities"].update({"email.draft": "draft", "calendar.hold_self": "auto"}))
rc, out = guard("mcp__Gmail__create_draft", {"to": ["blocked@pebble.example"], "subject": "x", "body": "y"})
check("draft mode: a draft to a do-not-contact address is refused", rc == 2 and "do-not-contact" in out, out)
rc, out = guard("mcp__Gmail__create_draft", {"to": ["ok@pebble.example"], "cc": ["someone@nogo.example"], "subject": "x", "body": "y"})
check("draft mode: a cc on a do-not-contact domain is refused", rc == 2, out)
rc, out = guard("mcp__Gmail__create_draft", {"to": ["ok@pebble.example"], "subject": "x", "body": "y"})
check("draft mode: an ordinary draft is still allowed", rc == 0, out)
csm = json.loads((tmp / "config/csm_identity.json").read_text(encoding="utf-8"))["email"]
for tool, tin in (("mcp__Google_Calendar__update_event", {"event_id": "abc123", "summary": "moved"}), ("mcp__Google_Calendar__update_event", {"eventId": "abc", "attendees": [csm]}),
                  ("mcp__Google_Calendar__patch_event", {"id": "abc"})):
    rc, out = guard(tool, tin)
    check(f"a calendar update by event id is treated as an invite (or is unmapped), never a self-hold: {tool} {list(tin)}", rc == 2 and ("invite_others" in out or "not in the tool map" in out), out)
rc, out = guard("mcp__Google_Calendar__create_event", {"attendees": [csm], "summary": "focus"})
check("a new event with only the CSM is still a self-hold", rc == 0, out)

# ---- 3. the CSM's own address is never a customer's (EC Top 4) ---------------------------------------------------------------------
contact = dom_contact = None
for f in sorted((tmp / "data/accounts").glob("*.json")):
    for c in json.loads(f.read_text(encoding="utf-8")).get("contacts") or []:
        if c.get("email"): contact = c["email"]; break
    if contact: break
rc, out = py("scripts/confirm_csm_email.py", contact)
check(f"a customer contact's address ({contact}) is refused as the CSM's own, before any code is offered", rc != 0 and "cannot be your own address" in out and not (PERSON / "person_code.json").exists(), out)
rc, out = py("scripts/confirm_csm_email.py", "someone.else@" + contact.split("@")[1])
check("another address at that customer's domain is refused too", rc != 0 and "cannot be your own address" in out, out)
rc, out = py("scripts/confirm_csm_email.py", "me@my-own-company.example")
check("the CSM's own address goes on to the one-time code step", rc == 3 and "one-time code" in out, out)

# ---- 4. release.py verifies its signature against the pinned public key (EC I) ---------------------------------------------------
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import hashlib
good, wrong = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
pem = lambda k: k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
(tmp / "config/gatekeeper_public_key.pem").write_bytes(good.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
fp = hashlib.sha256(good.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).hexdigest()
setj("config/permissions.json", lambda d: d["limits"]["scale_send"].update(audit_hold_rate=0, gatekeeper_key_sha256=fp))
setj("config/compliance.json", lambda d: (d.update(legal_signoff={"by": "A. Counsel, legal", "date": "2026-10-01"}), d["countries"].update(Singapore={"service": "allow"}, Australia={"service": "hold"})))
(tmp / "state/graduated_classes.json").write_text(json.dumps({"classes": {"c/v1/en": {}}}), encoding="utf-8")
(tmp / "state/send_allowlist.json").write_text(json.dumps({"recipients": {"a@b.example": {"segment": "scale", "account_id": "A1", "country": "Singapore", "min_days_between_sends": 14},
                                                                         "au@b.example": {"segment": "scale", "account_id": "A2", "country": "Australia", "min_days_between_sends": 14}}}), encoding="utf-8")
(tmp / "req.json").write_text(json.dumps({"to": ["a@b.example"], "subject": "s", "body": "b"}), encoding="utf-8")
(tmp / "rev.json").write_text(json.dumps({"class_key": "c/v1/en", "flags": [], "recipient_country": "Singapore", "message_type": "service"}), encoding="utf-8")
led = tmp / "state/review_ledger.jsonl"; tk = tmp / "state/release_tickets.json"
def ledger(): return len(led.read_text(encoding="utf-8").splitlines()) if led.is_file() else 0
n0 = ledger()
rc, out = py("scripts/release.py", "req.json", "release", "rev.json", env={**ENV, "GATEKEEPER_PRIVATE_KEY_PEM": pem(wrong)})
check("release.py with the wrong key exits non-zero and records nothing (it printed 'release' and recorded it)", rc != 0 and not out.strip().startswith("release") and ledger() == n0 and not tk.exists(), out)
rc, out = py("scripts/release.py", "req.json", "release", "rev.json", env={**ENV, "GATEKEEPER_PRIVATE_KEY_PEM": pem(good)})
t = (json.loads(tk.read_text(encoding="utf-8"))["tickets"] if tk.is_file() else {})
t = next(iter(t.values()), {})
check("with the right key it releases, and the ticket carries the country from the approved list and the sign-off fingerprint", out.strip() == "release" and t.get("recipient_country") == "Singapore" and len(t.get("signoff_digest", "")) == 64, out)
(tmp / "req.json").write_text(json.dumps({"to": ["au@b.example"], "subject": "s", "body": "b"}), encoding="utf-8")
rc, out = py("scripts/release.py", "req.json", "release", "rev.json", env={**ENV, "GATEKEEPER_PRIVATE_KEY_PEM": pem(good)})
check("an Australian recipient whose review says Singapore is held: the country comes from the account, not the review", out.strip().startswith("hold") and "Australia" in out, out)
(tmp / "req.json").write_text(json.dumps({"to": ["a@b.example"], "subject": "s2", "body": "b"}), encoding="utf-8")
for so in ("pending - not reviewed yet", {"by": "name and role", "date": "YYYY-MM-DD"}, {"by": "A. Counsel"}, {"by": "A. Counsel", "date": "2026-10-01", "scope": "withdrawn"}):
    setj("config/compliance.json", lambda d: d.update(legal_signoff=so))
    rc, out = py("scripts/release.py", "req.json", "release", "rev.json", env={**ENV, "GATEKEEPER_PRIVATE_KEY_PEM": pem(good)})
    check(f"legal_signoff {so!r} does not count as signed", out.strip().startswith("hold"), out)
sys.path.insert(0, str(tmp / "scripts"))
import send_policy as SP
check("compliance_signed: a filled-in sign-off counts", SP.compliance_signed({"legal_signoff": {"by": "A. Counsel, legal", "date": "2026-10-01", "scope": "service mail in Singapore", "reference": "LEG-12"}})[0])

# ---- 5. the scribe: pending then done, one run at a time, a crash rerun adds nothing (EC D, I; t4 F7; r3-realprofile F8) --------
s2 = sandbox()
day = json.loads((s2 / "config/company.json").read_text(encoding="utf-8"))["today_override"]
if (s2 / "evals/runs" / day / "drafter").is_dir(): shutil.copytree(s2 / "evals/runs" / day / "drafter", s2 / "drafts" / day)
def run2(*a, env=None):
    r = subprocess.run([sys.executable, *a], cwd=s2, capture_output=True, text=True, env=env or ENV); return r.returncode, r.stdout + r.stderr
run2("scripts/rank_actions.py")
(s2 / "state/run_costs.jsonl").write_text(json.dumps({"date": day, "agent": "test", "model": "m", "tokens": 1000, "seconds": 1}) + "\n", encoding="utf-8")
procs = [subprocess.Popen([sys.executable, "scripts/scribe.py"], cwd=s2, env=ENV, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for _ in range(4)]
outs = [p.communicate()[0] for p in procs]
rows = [json.loads(l) for l in (s2 / "state/scribe_writes.jsonl").read_text(encoding="utf-8").splitlines()]
done = [r["key"] for r in rows if r.get("status") == "done"]
shadow = [json.loads(l)["key"] for l in (s2 / f"state/shadow/{day}.jsonl").read_text(encoding="utf-8").splitlines()] if (s2 / f"state/shadow/{day}.jsonl").is_file() else []
check("four scribe runs at once: each key is written once (it was 180 rows for 48 keys)", done and len(done) == len(set(done)) and len(shadow) == len(set(shadow)), (len(done), len(set(done)), len(shadow), len(set(shadow))))
check("and the runs that found the lock held say so", sum("another scribe run is in progress" in o for o in outs) >= 1 or len([o for o in outs if "new write(s)" in o]) == 1, [o[-120:] for o in outs])
check("each logged key went pending, then done", all(r.get("status") in ("pending", "done") for r in rows) and {r["key"] for r in rows if r.get("status") == "pending"} == set(done))
# a crash after the pending rows: the shadow file is written but no 'done' row (as when the write log became unwritable part way)
lines = (s2 / "state/scribe_writes.jsonl").read_text(encoding="utf-8").splitlines()
(s2 / "state/scribe_writes.jsonl").write_text("\n".join(l for l in lines if json.loads(l).get("status") != "done") + "\n", encoding="utf-8")
n_shadow = len(shadow)
rc, out = run2("scripts/scribe.py")
shadow2 = [json.loads(l)["key"] for l in (s2 / f"state/shadow/{day}.jsonl").read_text(encoding="utf-8").splitlines()]
check("a rerun after a crash part way writes no shadow line twice (it was 44 rows for 22 keys)", rc == 0 and len(shadow2) == n_shadow == len(set(shadow2)), (rc, len(shadow2), n_shadow, out[-300:]))
rows = [json.loads(l) for l in (s2 / "state/scribe_writes.jsonl").read_text(encoding="utf-8").splitlines()]
last = {}
for r in rows: last[r["key"]] = r.get("status", "done")
check("and every key ends done", last and all(v == "done" for v in last.values()), [k for k, v in last.items() if v != "done"][:5])
rc, out = run2("scripts/scribe.py"); check("a third run adds nothing", rc == 0 and "0 new write(s)" in out, out[-300:])
rc, out = run2("scripts/scribe.py", "--done", "no:such:key"); check("--done refuses a key that is not pending", rc != 0 and "not a pending write" in out, out)
import fcntl
lk = open(s2 / "state/scribe.lock", "a+", encoding="utf-8"); fcntl.flock(lk.fileno(), fcntl.LOCK_EX)
rc, out = run2("scripts/scribe.py"); check("while another run holds the lock, the scribe stops and writes nothing", rc != 0 and "another scribe run is in progress" in out, out[-200:])
lk.close()
src = (ROOT / "scripts/scribe.py").read_text(encoding="utf-8")
check("a connector write stays pending until the agent marks it done, and a pending one is never listed again", 'if x["effective_mode"] != "auto"' in src and "pending_calls.append(key)" in src)
check("the systems-scribe is told to mark each connector write done", "scribe.py --done" in (ROOT / ".claude/agents/systems-scribe.md").read_text(encoding="utf-8") and "scribe.py --done" in (ROOT / ".claude/skills/gainsight-write/SKILL.md").read_text(encoding="utf-8"))

for p in (tmp.parent, s2.parent, PERSON.parent): shutil.rmtree(p, ignore_errors=True)
print(f"\n{len(fails)} failed" if fails else "\nall passed"); sys.exit(1 if fails else 0)
