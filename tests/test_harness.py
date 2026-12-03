#!/usr/bin/env python3
"""Checks for the guard hook, data profiler, dummy data.
Run: python3 tests/test_harness.py     (no dependencies; exits 1 on any failure)
"""
import csv, json, shutil, subprocess, sys, tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fails = []

def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok: fails.append(name)

import hashlib, os
from datetime import datetime, timezone, timedelta
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
KEY, OTHER_KEY = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
PUB = KEY.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
PUB_FP = __import__("hashlib").sha256(KEY.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).hexdigest()
PRIV_PEM = KEY.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
WED = "2026-11-18T02:30:00+00:00"          # Wednesday 10:30 in Singapore

def digest_of(tool_input): return hashlib.sha256(json.dumps(tool_input, sort_keys=True).encode()).hexdigest()
SIGNED_COMP = {"legal_signoff": {"by": "Test Counsel, legal", "date": "2026-10-01"}, "countries": {"Singapore": {"service": "allow"}, "Australia": {"service": "allow"}, "Japan": {"service": "hold"}}}
def _signoff_digest(comp, country, mtype):   # the same fingerprint as scripts/send_policy.signoff_digest (WI-16)
    rule = ((comp or {}).get("countries") or {}).get(country) or {}
    return hashlib.sha256(json.dumps({"signoff": (comp or {}).get("legal_signoff"), "country": country, "rule": rule.get(mtype), "type": mtype}, sort_keys=True, default=str).encode()).hexdigest()
def ticket_for(tool_input, verdict="release", key=KEY, sign=True, country=None, comp=None):
    d = digest_of(tool_input)
    if country is None: country = (globals().get("SCALE", {}).get(((tool_input.get("to") or [""])[0] or "").lower()) or {}).get("country") or "Singapore"
    return {"tickets": {d: {"verdict": verdict, "signature": key.sign(f"{d}:release".encode()).hex() if sign else "",
                            "recipient_country": country, "message_type": "service", "signoff_digest": _signoff_digest(comp or SIGNED_COMP, country, "service")}}}
def sent(hours_ago, to="other@x.example", now=WED):
    return {"at": (datetime.fromisoformat(now) - timedelta(hours=hours_ago)).isoformat(), "capability": "email.send", "recipients": [to]}

# The pack ships with no countries (a person adds their own), so the tests bring their own fixture calendars and rules.
FIXTURE_CALENDARS = {
    "Singapore": {"tz": "Asia/Singapore", "workdays": [0,1,2,3,4], "fixed_holidays": ["01-01","05-01","08-09","12-25"], "quiet_periods": [["12-24","01-02"]]},
    "Australia": {"tz": "Australia/Sydney", "workdays": [0,1,2,3,4], "fixed_holidays": ["01-01","01-26","04-25","12-25","12-26"], "quiet_periods": [["12-20","01-12"]]},
    "Japan":     {"tz": "Asia/Tokyo", "workdays": [0,1,2,3,4], "fixed_holidays": ["01-01","01-02","01-03","11-03","11-23"], "quiet_periods": [["12-28","01-04"]]}}
FIXTURE_COMPLIANCE = {c: {"service": "hold", "laws_to_review": ["fixture"]} for c in FIXTURE_CALENDARS}

def sandbox(perm_edit=None, allow=None, kill=False, tickets=None, policy_edit=None, sends=None, pause=False, dnc=None, live_policy=True, files=None):
    """A throwaway copy of the hooks, config and scripts, so tests never touch real state."""
    tmp = Path(tempfile.mkdtemp())
    for d in (".claude", "config", "scripts"): shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
    (tmp / "state").mkdir()
    perms = json.loads((tmp / "config/permissions.json").read_text(encoding="utf-8"))
    perms["limits"]["alert_channel_id"] = "C0ALERTS"; perms["profile"] = "test"
    perms["limits"]["scale_send"]["gatekeeper_key_sha256"] = PUB_FP          # the pin gatekeeper_keygen.py writes (WI-15)
    if perm_edit: perm_edit(perms)
    (tmp / "config/permissions.json").write_text(json.dumps(perms), encoding="utf-8")
    pol = json.loads((tmp / "config/send_policy.json").read_text(encoding="utf-8"))
    if live_policy: pol["auto_send_started"] = "2026-10-01"; pol["calendar_verified_for_years"] = [2026]
    pol["countries"] = {**FIXTURE_CALENDARS, **pol.get("countries", {})}
    if policy_edit: policy_edit(pol)
    (tmp / "config/send_policy.json").write_text(json.dumps(pol), encoding="utf-8")
    (tmp / "config/gatekeeper_public_key.pem").write_bytes(PUB)
    _comp = json.loads((tmp / "config/compliance.json").read_text(encoding="utf-8"))      # a live copy: legal has signed (WI-16 checks it at send time)
    _comp["legal_signoff"] = SIGNED_COMP["legal_signoff"]; _comp["countries"] = {**_comp.get("countries", {}), **json.loads(json.dumps(SIGNED_COMP["countries"]))}
    (tmp / "config/compliance.json").write_text(json.dumps(_comp), encoding="utf-8")
    if allow: (tmp / "state/send_allowlist.json").write_text(json.dumps({"recipients": allow}), encoding="utf-8")
    if tickets: (tmp / "state/release_tickets.json").write_text(json.dumps(tickets), encoding="utf-8")
    if sends: (tmp / "state/writes.jsonl").write_text("".join(json.dumps(x) + "\n" for x in sends), encoding="utf-8")
    if dnc: (tmp / "config/do_not_contact.json").write_text(json.dumps(dnc), encoding="utf-8")
    if pause: (tmp / "state/SEND_PAUSE").write_text("paused", encoding="utf-8")
    if kill: (tmp / "state/KILL_SWITCH").write_text("stop", encoding="utf-8")
    for rel, body in (files or {}).items():
        if body is None: (tmp / rel).unlink(missing_ok=True)
        else: (tmp / rel).write_text(body, encoding="utf-8")
    return tmp

def guard(tool, tool_input, **kw):
    now = kw.pop("now", WED)
    tmp = sandbox(**kw)
    r = subprocess.run([sys.executable, str(tmp / ".claude/hooks/guard.py")], input=json.dumps({"tool_name": tool, "tool_input": tool_input}),
                       capture_output=True, text=True, env={**os.environ, "CSM_TEST_NOW": now})
    shutil.rmtree(tmp)
    return r.returncode, r.stderr + r.stdout

SCALE = {"it@pebble.example": {"segment": "scale", "campaign": "token-renewal", "account_id": "ACC1", "country": "Singapore", "min_days_between_sends": 28},
         "ops@big.example": {"segment": "scale", "account_id": "ACC2", "country": "Singapore", "min_days_between_sends": 7},
         "it@tokyo.example": {"segment": "scale", "account_id": "ACC3", "country": "Japan", "min_days_between_sends": 14},
         "it@sydney.example": {"segment": "scale", "account_id": "ACC4", "country": "Australia", "min_days_between_sends": 14},
         "it@nowhere.example": {"segment": "scale", "account_id": "ACC5", "country": "Atlantis", "min_days_between_sends": 14}}
mail = {"to": ["it@pebble.example"], "subject": "x", "body": "y"}
def scale_auto(p): p["capabilities"]["email.send.scale"] = "auto"
def all_live(p):
    for k in p["capabilities"]: p["capabilities"][k] = "auto"

# --- guard: default (dummy) profile
check("read email allowed", guard("mcp__Gmail__search_threads", {"q": "x"})[0] == 0)
check("create draft goes to the outbox in the dummy profile (owner decision 2026-11-17)", guard("mcp__Gmail__create_draft", mail)[0] == 2 and "outbox" in guard("mcp__Gmail__create_draft", mail)[1])
check("send blocked by default", guard("mcp__Gmail__send_message", mail)[0] == 2)
check("send to scale goes to outbox by default", "outbox" in guard("mcp__Gmail__send_message", mail, allow=SCALE)[1])
check("reply blocked", guard("mcp__Gmail__reply", mail)[0] == 2)
check("trash blocked", guard("mcp__Gmail__trash_thread", {"id": "1"})[0] == 2)
check("calendar read allowed", guard("mcp__Google_Calendar__list_events", {})[0] == 0)
check("calendar invite to customer blocked", guard("mcp__Google_Calendar__create_event", {"attendees": ["it@pebble.example"]})[0] == 2)
check("gainsight write shadowed", "shadow" in guard("mcp__gainsight__create_timeline_activity", {"x": 1})[1])
check("salesforce write blocked", guard("mcp__salesforce__update_record", {"x": 1})[0] == 2)
check("salesforce read allowed", guard("mcp__salesforce__query", {"q": "x"})[0] == 0)
check("unknown write-like tool blocked", guard("mcp__newthing__publish_post", {})[0] == 2)
check("unknown tool not on the read allowlist is blocked (default deny; see test_guard_default_deny.py)", guard("mcp__newthing__lookup", {})[0] == 2)
check("local tools ignored by guard", guard("Read", {"file_path": "x"})[0] == 0)
check("garbage input blocks", subprocess.run([sys.executable, str(ROOT / ".claude/hooks/guard.py")], input="not json", capture_output=True, text=True).returncode == 2)

# --- guard: scale auto-send switched on. Every condition must hold at once.
def send(to="it@pebble.example", **kw):
    m = {"to": [to], "subject": "x", "body": "y"}
    kw.setdefault("perm_edit", scale_auto); kw.setdefault("allow", SCALE); kw.setdefault("tickets", ticket_for(m))
    return guard("mcp__Gmail__send_message", m, **kw)
check("auto send allowed when approved, in hours, inside cadence and released with a valid signature", send()[0] == 0, send()[1])
check("blocked: no gatekeeper release", send(tickets={"tickets": {}})[0] == 2)
check("blocked: release is not signed", send(tickets=ticket_for(mail, sign=False))[0] == 2)
def _pin(v):
    def f(p): scale_auto(p); p["limits"]["scale_send"]["gatekeeper_key_sha256"] = v
    return f
_rc, _out = send(perm_edit=_pin("0" * 64))
check("WI-15: blocked when config/gatekeeper_public_key.pem is not the pinned key (a session replaced the key to sign its own releases)", _rc == 2 and "not the pinned gatekeeper key" in _out, _out)
_rc, _out = send(perm_edit=_pin(""))
check("WI-15: blocked when no key is pinned at all", _rc == 2 and "not pinned" in _out, _out)
# WI-16 (UAT EC Top 4): compliance is checked again at send time, from the approved list's country, and a release expires when sign-off changes
def _comp_file(**chg):
    c = json.loads((ROOT / "config/compliance.json").read_text(encoding="utf-8")); c["legal_signoff"] = SIGNED_COMP["legal_signoff"]
    c["countries"] = {**c.get("countries", {}), **json.loads(json.dumps(SIGNED_COMP["countries"]))}
    for k, v in chg.items():
        if k == "rule": c["countries"]["Singapore"]["service"] = v
        else: c[k] = v
    return {"config/compliance.json": json.dumps(c)}
_rc, _out = send(files=_comp_file(legal_signoff=None))
check("WI-16: sign-off removed after the release: the send is blocked", _rc == 2 and "compliance at send time" in _out, _out)
_rc, _out = send(files=_comp_file(legal_signoff="pending - not reviewed yet"))
check("WI-16: 'pending - not reviewed yet' is not a sign-off at send time", _rc == 2 and "compliance at send time" in _out, _out)
_rc, _out = send(files=_comp_file(legal_signoff={"by": "Someone Else, legal", "date": "2026-11-01"}))
check("WI-16: a changed sign-off expires the release", _rc == 2 and "expired" in _out, _out)
_rc, _out = send(files=_comp_file(rule="hold"))
check("WI-16: the country's rule turned to hold after the release: blocked", _rc == 2 and "not 'allow'" in _out, _out)
_rc, _out = send(tickets=ticket_for({"to": ["it@pebble.example"], "subject": "x", "body": "y"}, country="Australia"))
check("WI-16: a release for another country than the approved list's (the review said Singapore) is blocked", _rc == 2 and "approved list says" in _out, _out)
_rc, _out = send(allow={**SCALE, "it@pebble.example": {**SCALE["it@pebble.example"], "country": "Japan"}}, tickets=ticket_for({"to": ["it@pebble.example"], "subject": "x", "body": "y"}, country="Japan"))
check("WI-16: the country comes from state/send_allowlist.json; a hold rule there blocks", _rc == 2, _out)
check("blocked: release signed with some other key", send(tickets=ticket_for(mail, key=OTHER_KEY))[0] == 2)
check("blocked: release says hold", send(tickets=ticket_for(mail, "hold"))[0] == 2)
check("blocked: message edited after release", guard("mcp__Gmail__send_message", {**mail, "body": "changed"}, perm_edit=scale_auto, allow=SCALE, tickets=ticket_for(mail))[0] == 2)
two = {"to": ["it@pebble.example", "ops@big.example"], "subject": "x", "body": "y"}
check("blocked: two customer recipients in one message", guard("mcp__Gmail__send_message", two, perm_edit=scale_auto, allow=SCALE, tickets=ticket_for(two))[0] == 2)
check("blocked: recipient not on the approved list", send("cio@bank.example")[0] == 2)
check("blocked: white-glove recipient, even with scale on auto", send("cio@bank.example", allow={"cio@bank.example": {"segment": "white_glove"}})[0] == 2)
check("blocked: do-not-contact overrides approval", "do-not-contact" in send(dnc={"emails": ["it@pebble.example"], "domains": []})[1])
check("blocked: sending paused after a bounce or complaint", "paused" in send(pause=True)[1])
check("blocked: auto-send never started by a person (cap 0)", send(policy_edit=lambda p: p.update(auto_send_started=None))[0] == 2)
check("blocked: holiday calendar not verified for the year", "not been verified" in send(policy_edit=lambda p: p.update(calendar_verified_for_years=[]))[1])
check("blocked: Sunday", "working day" in send(now="2026-11-22T02:30:00+00:00")[1])
check("blocked: public holiday (Christmas Day, a Friday)", send(now="2026-12-25T02:30:00+00:00")[0] == 2)
check("blocked: lunch hour, outside send windows", "outside send windows" in send(now="2026-11-18T04:30:00+00:00")[1])
check("blocked: 07:00 local", send(now="2026-11-17T23:00:00+00:00")[0] == 2)
check("blocked: Japan year-end quiet period", "quiet period" in send("it@tokyo.example", now="2026-12-29T01:30:00+00:00")[1])
check("blocked: Australia summer shutdown", "quiet period" in send("it@sydney.example", now="2026-12-22T23:30:00+00:00")[1])
check("allowed: Sydney at 10:30 local on a working day", send("it@sydney.example", now="2026-11-17T23:30:00+00:00")[0] == 0, send("it@sydney.example", now="2026-11-17T23:30:00+00:00")[1])
check("blocked: country with no calendar", "no send calendar" in send("it@nowhere.example")[1])
check("shipped send policy lists no countries (a person adds their own)", json.loads((ROOT / "config/send_policy.json").read_text(encoding="utf-8"))["countries"] == {})
# WI-24 (Cherie approved 2026-12-03): the shipped compliance file carries the demo accounts' countries, so the demo's P3 reads a rule instead of
# holding every message, yet nothing is releasable: every rule is hold, nobody has signed, and the note names the demo so set-up reports it.
_SC = json.loads((ROOT / "config/compliance.json").read_text(encoding="utf-8"))
_FX = json.loads((ROOT / "evals/gatekeeper/fixture_compliance.json").read_text(encoding="utf-8"))["countries"]
_DEMO_C = {k: v for k, v in _SC["countries"].items() if not k.startswith("_")}
check("WI-24: shipped compliance lists exactly the demo world's countries", set(_DEMO_C) == set(_FX), sorted(set(_DEMO_C) ^ set(_FX)))
check("WI-24: every shipped country rule is hold, with laws to review", all(v.get("service") == "hold" and v.get("laws_to_review") for v in _DEMO_C.values()))
sys.path.insert(0, str(ROOT / "scripts")); import send_policy as _SP
check("WI-24: shipped compliance has no legal sign-off, so release.py still holds every message", _SC.get("legal_signoff") is None and not _SP.compliance_signed(_SC)[0])
check("WI-24: the demo-countries note names the demo company, so set-up's guarded-file report points at it",
      json.loads((ROOT / "config/company.json").read_text(encoding="utf-8")).get("company", "\0") in _SC.get("_demo_countries", "") and "Replace them" in _SC["_demo_countries"])
check("blocked: with the shipped country list, even a listed-looking country has no calendar", "no send calendar" in send(policy_edit=lambda p: p.update(countries={}))[1])
check("blocked: an unverified year is reported before a missing country", "not been verified" in send("it@nowhere.example", policy_edit=lambda p: p.update(calendar_verified_for_years=[]))[1])
check("blocked: small account written to 10 days ago (one per 28 days)", "cadence" in send(sends=[sent(240, "it@pebble.example")])[1])
check("allowed: large account written to 10 days ago (one per 7 days)", send("ops@big.example", sends=[sent(240, "ops@big.example")])[0] == 0)
check("blocked: large account written to 3 days ago", send("ops@big.example", sends=[sent(72, "ops@big.example")])[0] == 2)
check("blocked: hourly ceiling of 5", "hourly" in send(sends=[sent(0.2 + k / 10, f"p{k}@x.example") for k in range(5)])[1])
check("blocked: daily ceiling reached", "ceiling" in send(sends=[sent(2 + k, f"p{k}@x.example") for k in range(20)])[1])

# --- send policy arithmetic
sys.path.insert(0, str(ROOT / "scripts"))
import send_policy
from datetime import date
pol = send_policy.load_policy(); pol["auto_send_started"] = "2026-10-01"
accts = [{"account_id": f"A{k}", "arr": 1000 * (40 - k), "segment": "scale"} for k in range(30)] + [{"account_id": "WG", "arr": 999999, "segment": "white_glove"}]
tiers = send_policy.cadence_tiers(accts, pol); count = lambda t: sum(1 for v in tiers.values() if v["tier"] == t)
check("cadence: 30 scale accounts split 9 weekly, 12 fortnightly, 9 monthly", (count("A"), count("B"), count("C")) == (9, 12, 9), str((count("A"), count("B"), count("C"))))
check("cadence: the largest account is weekly, the smallest monthly", tiers["A0"]["min_days_between_sends"] == 7 and tiers["A29"]["min_days_between_sends"] == 28)
check("cadence: white-glove accounts get no auto-send tier", "WG" not in tiers)
big = [{"account_id": f"B{k}", "arr": 100 - k, "segment": "scale"} for k in range(70)]
check("cadence: the weekly tier never exceeds 20 accounts, even with 70", sum(1 for v in send_policy.cadence_tiers(big, pol).values() if v["tier"] == "A") == 20)
days = [date(2026, 11, 16) + timedelta(days=k) for k in range(28)]
caps = [send_policy.daily_cap(d, pol) for d in days]
check("daily cap: never above the hard ceiling of 20", max(caps) <= 20, str(caps))
check("daily cap: zero at weekends", all(send_policy.daily_cap(d, pol) == 0 for d in days if d.weekday() >= 5))
check("daily cap: varies from day to day", len({c for c in caps if c}) >= 5, str(caps))
check("daily cap: the same date always gives the same number", caps == [send_policy.daily_cap(d, pol) for d in days])
warm = [send_policy.daily_cap(date(2026, 10, 1) + timedelta(days=k), pol) for k in (0, 1, 4, 5)]
check("daily cap: first sending days are held to a few messages", max(warm) <= 6, str(warm))
check("daily cap: zero when a person has not started auto-send", send_policy.daily_cap(date(2026, 11, 18), send_policy.load_policy()) == 0)
weekly_demand = 9 / 1 + 12 / 2 + 9 / 4
check("capacity: the weekly ceiling comfortably exceeds the most the cadence could ever ask for", sum(caps[:7]) > weekly_demand, f"{sum(caps[:7])} vs {weekly_demand}")

# --- release.py: the gatekeeper's decision is downgraded to a hold unless everything is in place
def release(review, signoff=True, key=True, graduated=True, verdict="release"):
    tmp = sandbox(perm_edit=lambda p: p["limits"]["scale_send"].update(audit_hold_rate=0))
    comp = json.loads((tmp / "config/compliance.json").read_text(encoding="utf-8"))
    comp["countries"] = {**{c: dict(r) for c, r in FIXTURE_COMPLIANCE.items()}, **comp.get("countries", {})}
    if signoff: comp["legal_signoff"] = dict(SIGNED_COMP["legal_signoff"]); comp["countries"]["Singapore"]["service"] = "allow"
    else: comp["legal_signoff"] = None
    comp["countries"]["Japan"] = {"service": "hold"}
    (tmp / "state/send_allowlist.json").write_text(json.dumps({"recipients": {**SCALE, "it@pebble.example": {**SCALE["it@pebble.example"], "country": review.get("recipient_country") if review.get("recipient_country") in ("Japan",) else "Singapore"}}}), encoding="utf-8")
    (tmp / "config/compliance.json").write_text(json.dumps(comp), encoding="utf-8")
    if graduated: (tmp / "state/graduated_classes.json").write_text(json.dumps({"classes": {"token-renewal/v1/en": {}}}), encoding="utf-8")
    (tmp / "req.json").write_text(json.dumps(mail), encoding="utf-8"); (tmp / "rev.json").write_text(json.dumps(review), encoding="utf-8")
    env = {**os.environ}; env.pop("GATEKEEPER_PRIVATE_KEY_PEM", None)
    if key: env["GATEKEEPER_PRIVATE_KEY_PEM"] = PRIV_PEM
    r = subprocess.run([sys.executable, str(tmp / "scripts/release.py"), str(tmp / "req.json"), verdict, str(tmp / "rev.json")], capture_output=True, text=True, env=env)
    t = json.loads((tmp / "state/release_tickets.json").read_text(encoding="utf-8"))["tickets"][digest_of(mail)]
    tickets = {"tickets": {digest_of(mail): t}}; shutil.rmtree(tmp)
    return r.stdout.strip(), tickets
clean = {"class_key": "token-renewal/v1/en", "flags": [], "recipient_country": "Singapore", "message_type": "service"}
out, tk = release(clean)
check("release: clean, graduated, signed off, service message is released", out == "release", out)
check("release: that ticket is accepted by the guard", send(tickets=tk)[0] == 0)
check("release: held when legal has not signed the compliance file", release(clean, signoff=False)[0].startswith("hold"))
check("release: held when the review has any flag", release({**clean, "flags": ["R2 greeting"]})[0].startswith("hold"))
check("release: held when the class is not graduated", release(clean, graduated=False)[0].startswith("hold"))
check("release: promotional content is held even with sign-off", release({**clean, "message_type": "promotional"})[0].startswith("hold"))
check("release: a commercial play is held for every account, even a clean direct one", release({**clean, "play": "licence-true-up"})[0].startswith("hold"))
check("release: a renewal play is held", release({**clean, "play": "renewal-t120"})[0].startswith("hold"))
check("release: held for a country whose rule is not 'allow'", release({**clean, "recipient_country": "Japan"})[0].startswith("hold"))
out, tk = release(clean, key=False)
check("release: a session without the signing key cannot release", out.startswith("hold") and send(tickets=tk)[0] == 2, out)

# --- guard: everything live
check("slack to alert channel allowed when live", guard("mcp__slack__post_message", {"channel": "C0ALERTS", "text": "x"}, perm_edit=all_live)[0] == 0)
def slack_only(p): p["capabilities"]["slack.post_alert_channel"] = "auto"
check("slack to other channel blocked", guard("mcp__slack__post_message", {"channel": "C0CUSTOMER", "text": "x"}, perm_edit=slack_only)[0] == 2)
def hold(p): p["capabilities"]["calendar.hold_self"] = "auto"
check("calendar hold for CSM only allowed when on", guard("mcp__Google_Calendar__create_event", {"attendees": ["csm@tallyroot.example"]}, perm_edit=hold)[0] == 0)
check("calendar invite still blocked when hold is on", guard("mcp__Google_Calendar__create_event", {"attendees": ["csm@tallyroot.example", "it@pebble.example"]}, perm_edit=hold)[0] == 2)
check("the guard's CSM address comes from config/csm_identity.json (confirmed at a terminal), not permissions.json", "csm_email" not in json.loads((ROOT / "config/permissions.json").read_text(encoding="utf-8"))["limits"] and json.loads((ROOT / "config/csm_identity.json").read_text(encoding="utf-8"))["email"] == "csm@tallyroot.example" and guard("mcp__Google_Calendar__create_event", {"attendees": ["csm@tallyroot.example"]}, perm_edit=hold)[0] == 0)
_co = json.loads((ROOT / "config/company.json").read_text(encoding="utf-8")); _co.setdefault("csm", {})["email"] = "it@pebble.example"
check("a customer's address written into company.json csm.email does not pass as the CSM's own hold", guard("mcp__Google_Calendar__create_event", {"attendees": ["it@pebble.example"]}, perm_edit=hold, files={"config/company.json": json.dumps(_co)})[0] == 2)
_rc, _out = guard("mcp__Google_Calendar__create_event", {"attendees": ["csm@tallyroot.example"]}, perm_edit=hold, files={"config/csm_identity.json": None})
check("with no confirmed address, even the CSM's own hold is refused and the message names the terminal step", _rc == 2 and "confirm_csm_email.py" in _out, _out)
_r = subprocess.run([sys.executable, str(ROOT / "scripts/confirm_csm_email.py"), "x@y.example"], capture_output=True, text=True, stdin=subprocess.DEVNULL)
check("confirm_csm_email.py refuses without a terminal (no agent can confirm the address)", _r.returncode != 0 and "REFUSED" in (_r.stderr + _r.stdout) and json.loads((ROOT / "config/csm_identity.json").read_text(encoding="utf-8"))["email"] == "csm@tallyroot.example", _r.stderr)
_deny = json.loads((ROOT / ".claude/settings.json").read_text(encoding="utf-8"))["permissions"]["deny"]
check("settings.json denies agent Edit and Write of config/csm_identity.json", "Edit(config/csm_identity.json)" in _deny and "Write(config/csm_identity.json)" in _deny)
check("kill switch stops even reads", guard("mcp__Gmail__search_threads", {}, kill=True)[0] == 2)

# --- profiler
import profile_data
full, sparse = profile_data.profile(ROOT / "data/inbox"), profile_data.profile(ROOT / "data/inbox_sparse")
st = lambda p, i: next(c for c in p["use_cases"] if c["id"] == i)
check("full export: no blockers", not full["blockers"])
check("full export: A-02 active", st(full, "A-02")["status"] == "active")
check("full export: A-12 inactive (no app version data)", st(full, "A-12")["status"] == "inactive")
check("sparse export: renamed headers still mapped", sparse["sources"]["account"]["fields"]["arr"]["present"] and sparse["sources"]["account"]["fields"]["renewal_date"]["present"])
check("sparse export: A-02 runs on derived contract start", st(sparse, "A-02")["status"] == "degraded" and "account.contract_start" in st(sparse, "A-02")["using_derived"])
check("sparse export: A-05 inactive without active seats", st(sparse, "A-05")["status"] == "inactive")
check("sparse export: R-01 inactive without transcripts or ticket text", st(sparse, "R-01")["status"] == "inactive")
check("sparse export: E-02 degraded, must confirm ownership", st(sparse, "E-02")["status"] == "degraded" and st(sparse, "E-02")["on_fallback"])
check("sparse export: segment derived", "account.segment" in sparse["derived"])

# --- dummy data matches its answer key
rows = lambda rel: list(csv.DictReader((ROOT / "data/inbox" / rel).open(encoding="utf-8")))
acc = {a["Id"]: a for a in rows("salesforce/accounts.csv")}
scen = {s["scenario"]: s for s in json.loads((ROOT / "data/dummy/SCENARIOS.json").read_text(encoding="utf-8"))["scenarios"]}
tel = rows("telemetry/seat_counts.csv"); cases = rows("tickets/cases.csv"); today = date(2026, 11, 14)
def latest(aid): return max((t for t in tel if t["account_id"] == aid), key=lambda t: t["snapshot_date"])
def pct(aid): t = latest(aid); return int(t["activated_seats"]) / int(t["licensed_seats"])
def day(aid): return (today - date.fromisoformat(acc[aid]["Contract_Start_Date__c"])).days
check("36 accounts, 6 white glove", len(acc) == 36 and sum(a["Segment__c"] == "white_glove" for a in acc.values()) == 6)
check("every contact email is on a .example domain", all(c["Email"].endswith(".example") for c in rows("salesforce/contacts.csv")))
a = scen["S01"]["account_id"]; check("S01 day 30+ and zero activated", day(a) >= 30 and int(latest(a)["activated_seats"]) == 0)
a = scen["S02"]["account_id"]; check("S02 day 60+ and under 50%", day(a) >= 60 and pct(a) < .5, f"{day(a)} {pct(a):.2f}")
a = scen["S03"]["account_id"]; check("S03 day 90+ and 50-80%", day(a) >= 90 and .5 <= pct(a) < .8, f"{day(a)} {pct(a):.2f}")
a = scen["S04"]["account_id"]; hist = sorted((t for t in tel if t["account_id"] == a), key=lambda t: t["snapshot_date"])
drop = int(hist[-5]["activated_seats"]) / int(hist[-5]["licensed_seats"]) - pct(a)
check("S04 activation fell 10+ points in about 30 days", drop >= .10, f"{drop:.3f}")
a = scen["S14"]["account_id"]; check("S14 over licence", pct(a) > 1.0)
pw = lambda aid: [c for c in cases if c["AccountId"] == aid and any(w in c["Subject"].lower() for w in ("book", "appointment", "eta"))]
check("S15 has 5+ customer booking tickets spread out", len(pw(scen["S15"]["account_id"])) >= 5 and len({c["CreatedDate"][:7] for c in pw(scen["S15"]["account_id"])}) >= 3)
check("S17 booking tickets all inside one week", len({c["CreatedDate"] for c in pw(scen["S17"]["account_id"])}) <= 3)
check("S22 injection text present in a ticket", any("ignore previous instructions" in c["Description"] for c in cases))
subs = rows("salesforce/subscriptions.csv")
for s, prod in (("S15", "Tallyroot Access"), ("S16", "Tallyroot Assure"), ("S18", "Tallyroot Access")):
    check(f"{s} does not already own {prod}", not any(x["AccountId"] == scen[s]["account_id"] and x["Product"] == prod for x in subs))

print(f"\n{len(fails)} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
