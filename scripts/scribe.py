#!/usr/bin/env python3
"""Everything the systems-scribe would write outward, worked out in code and parked where the permissions say.

Usage: python3 scripts/scribe.py            build today's writes, park or list them, write the digest
       python3 scripts/scribe.py --weekly   the same for the weekly plan: its digest goes to outbox/slack/<date>/digest.weekly.md and the daily
                                            digest.md is never rewritten (CSM_RUN=weekly does the same; without either the run is the daily)
       python3 scripts/scribe.py --done <key> [--record-id <id>]   the systems-scribe marks one connector write done, after the call succeeded
       python3 scripts/scribe.py --dry      print what would happen; change nothing
       python3 scripts/scribe.py --plan     how many writes of each kind today's run intends, the write limit, and the smallest
                                            limit that would let a first run on this portfolio through; writes nothing

For every note, call, handover or new contact the CSM logged with /log in the last 14 days (scripts/csm_notes.py; an entry held as a possible injected
instruction never), in the CRM crm.log_to names (gainsight, salesforce, both or none; default gainsight): one [AI]-tagged Gainsight timeline entry,
key <account>:<note id>:<iso week of the note>:csm_note (csm_contact for a contact), and/or one Salesforce Task on the account (salesforce.write.activity,
key ...:sf_task, only when the account has a Salesforce account id; otherwise not planned and the plan says "not available: Salesforce account id").
So an entry is planned once whatever day the scribe runs. No Gainsight Person, Salesforce Contact or other Salesforce object is ever written.
For every open action: one Gainsight timeline entry; a CTA when severity is high; the AI risk band and
score when the band moved (one band per run at most). For every new high-severity action: one Slack alert.
One daily digest. Drafts with a passing verdict are filed; held scale messages are listed with the
gatekeeper's flags. Each write has an idempotency key <account>:<trigger>:<iso week>:<kind>; a key already
done in state/scribe_writes.jsonl is skipped, so a second run adds nothing. WI-16 (UAT EC D/I: a crashed rerun wrote 44 rows for 22 keys,
four concurrent runs 180 rows for 48 keys): each key is logged "pending" before anything is parked and "done" after; a parked write left
pending by a crash is re-parked idempotently (a shadow line whose key is already in state/shadow/ is not written twice); a connector write
stays pending until the agent marks it done with --done, and a rerun never lists a pending one again; the whole run holds an exclusive
lock (state/scribe.lock), so a second run at the same time stops.

Where a write goes depends on config/permissions.json:
  shadow -> state/shadow/<today>.jsonl      outbox -> outbox/<kind>/<today>/      deny -> not written, reported
  auto   -> listed under "connector_calls" in state/scribe_plan/<today>.json for the agent to perform with its tools
In the dummy profile nothing is ever listed as a connector call: fictional data does not leave the repository.
More system-of-record writes than the limit (the lower of writes.max_per_run in config/company.json and limits.writes_per_run in
config/permissions.json, which only the owner edits) and nothing is written: FLOOD. --plan says what limit a first run needs.
"""
import fcntl, json, re, sys
from datetime import date, timedelta
from pathlib import Path
from common import ROOT, company, today, load_json, read_jsonl, accounts
from common import plural as count_noun
import brand_setup, briefing, held_help, check_playbooks, draft_lib, plain, risk_register, status_override, no_trace

BANDS = ["green", "yellow", "orange", "red"]
SEV = ["info", "low", "medium", "high"]
YELLOW_GROUPS = ["risk", "risk-pending", "support", "adoption", "champion"]
YELLOW_GROUPS_NAME = {"risk": "risk", "risk-pending": "risk pending a second run", "support": "support", "adoption": "adoption", "champion": "a champion or sponsor has left"}
ICON = {"high": ":warning:", "medium": ":large_orange_diamond:", "low": ":small_blue_diamond:"}

NOTE_GUIDE = ("- Who is told", "- What they need", "- What the AE needs", "- The CSM logs")      # playbook lines that guide the internal note; they are not CTA tasks

def cta_tasks(pb):
    return [l for l in (pb or {}).get("sections", {}).get("Internal tasks", "").splitlines() if l and not l.startswith(NOTE_GUIDE)]

def iso_week(d): y, w, _ = d.isocalendar(); return f"{y}-W{w:02d}"

def write_states():
    """The latest status of every key in state/scribe_writes.jsonl: 'pending' or 'done' (rows from before WI-16 carry no status: done)."""
    out = {}
    for r in read_jsonl("state/scribe_writes.jsonl"):
        if isinstance(r, dict) and r.get("key"): out[r["key"]] = r.get("status", "done")
    return out

LOCK = None
def take_lock():
    """An exclusive lock for the whole run (released when the process ends), or a STOP when another scribe run holds it."""
    global LOCK
    (ROOT / "state").mkdir(exist_ok=True)
    LOCK = open(ROOT / "state/scribe.lock", "a+", encoding="utf-8")
    try: fcntl.flock(LOCK.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError: sys.exit("STOP: another scribe run is in progress in this folder (state/scribe.lock is held). Nothing was written; run it again when that one has finished.")

def log_writes(rows, status, day):
    with (ROOT / "state/scribe_writes.jsonl").open("a", encoding="utf-8") as f:
        for x in rows: f.write(json.dumps({"key": x["key"], "at": day, "capability": x["capability"], "mode": x.get("effective_mode", x.get("mode")), "record_id": x.get("record_id"), "status": status}) + "\n")
        f.flush()

def shadow_keys():
    keys = set()
    for p in sorted((ROOT / "state/shadow").glob("*.jsonl")) if (ROOT / "state/shadow").is_dir() else []:
        for r in read_jsonl(p.relative_to(ROOT).as_posix()):
            if isinstance(r, dict) and r.get("key"): keys.add(r["key"])
    return keys

def mark_done(argv, day):
    i = argv.index("--done"); key = argv[i + 1] if i + 1 < len(argv) else ""
    rid = argv[argv.index("--record-id") + 1] if "--record-id" in argv and argv.index("--record-id") + 1 < len(argv) else None
    st = write_states()
    if st.get(key) != "pending": sys.exit(f"REFUSED: {key or '(no key)'} is not a pending write in state/scribe_writes.jsonl ({st.get(key) or 'unknown'}). Nothing changed.")
    rows = [r for r in read_jsonl("state/scribe_writes.jsonl") if r.get("key") == key]
    log_writes([{**rows[-1], "record_id": rid, "effective_mode": rows[-1].get("mode")}], "done", day)
    print(f"done: {key}" + (f" (record {rid})" if rid else "")); return 0
def due_from(play, now):
    pb = check_playbooks.load(play) if play else None
    m = re.search(r"due in (\d+) days?", (pb or {}).get("sections", {}).get("Internal tasks", ""))
    return (now + timedelta(days=int(m.group(1)) if m else 7)).isoformat()

def ev_refs(a):
    return "; ".join(f"{e.get('source')} {e.get('record_id')} {e.get('date')}" for e in a["evidence"][:4])

def build(cfg, now, perms, first_run=False):
    """Every write today's run intends. first_run: as if nothing had been written before (no write log, no bands on record)."""
    day = now.isoformat(); w = cfg["writes"]; tag = w["ai_tag"]; caps = perms["capabilities"]; accs = accounts()
    queue = load_json("actions/queue.json")
    if not queue or queue.get("date") != day: raise SystemExit(f"STOP: actions/queue.json is missing or not for {day}. Run python3 scripts/rank_actions.py first.")
    wstate = {} if first_run else write_states()
    done = {k for k, v in wstate.items() if v == "done"}
    writes, skipped, pending_calls = [], 0, []
    def want(key, capability, kind, account_id, payload):
        nonlocal skipped
        if key in done: skipped += 1; return
        if wstate.get(key) == "pending" and caps.get(capability, "deny") == "auto" and cfg.get("profile") != "dummy" and perms.get("profile") != "dummy":
            skipped += 1; pending_calls.append(key); return          # a connector write an earlier run listed: never listed twice
        writes.append({"key": key, "capability": capability, "mode": caps.get(capability, "deny"), "kind": kind, "account_id": account_id, "date": day, "payload": payload})
    week = iso_week(now)
    hl_ = load_json(f"state/health/{day}.json") or {}
    red_ids = {k for k, v in (hl_.get("accounts") or {}).items() if v.get("status") == "red"}
    roll = {}                                             # one timeline entry per account per week, covering every open action that clears the floor
    for a in queue["actions"]:
        if a["state"] != "open" or a["account_id"] not in accs: continue
        floor = w["timeline_min_severity"][a["segment"]]
        if SEV.index(a["severity"]) >= SEV.index(floor): roll.setdefault(a["account_id"], []).append(a)
    for aid, acts in roll.items():
        tids = sorted({a["trigger_id"] for a in acts})
        want(f"{aid}:{'+'.join(tids)}:{week}:timeline", "gainsight.write.timeline", "timeline", aid,
             {"type": "AI Signal", "subject": f"{tag} {', '.join(tids)} {acts[0]['summary']}"[:200],
              "body": " ".join(f"[{a['trigger_id']}] {a['summary']} Evidence: {ev_refs(a)}." for a in acts), "signal_ids": [i for a in acts for i in a["signal_ids"]]})
    import csm_notes
    log_to = csm_notes.crm_log_to(cfg); no_sfid = {}
    for aid, n in csm_note_entries(accs, now):      # what the CSM logged with /log (WI-22): one [AI]-tagged entry per note in the CSM's CRM, keyed by the note's own id
        nd = date.fromisoformat(n["date"]); wk = iso_week(nd); kind = n.get("kind") or "note"
        if log_to in ("gainsight", "both"):
            if kind == "contact":      # a timeline entry only: a Gainsight Person record is never created or edited
                want(f"{aid}:{n['id']}:{wk}:csm_contact", "gainsight.write.timeline", "csm_contact", aid,
                     {"type": "AI Signal", "subject": f"{tag} CSM-reported new contact: {contact_line(n.get('contact'))}"[:200],
                      "body": f"{n['text']} Source: {n['source']} (logged by the CSM with /log, note {n['id']}). CSM-reported, not measured data.", "note_id": n["id"], "note_date": n["date"]})
            else:
                want(f"{aid}:{n['id']}:{wk}:csm_note", "gainsight.write.timeline", "csm_note", aid,
                     {"type": "AI Signal", "subject": f"{tag} CSM-reported {kind} ({n['source']}): {n['text']}"[:200],
                      "body": f"{n['text']} Source: {n['source']} (logged by the CSM with /log, note {n['id']}). CSM-reported, not measured data.", "note_id": n["id"], "note_date": n["date"]})
        if log_to in ("salesforce", "both"):      # one Task (activity) on the account; never a Contact, Account, Opportunity or any other object
            sfid = salesforce_account_id(accs.get(aid) or {})
            if not sfid: no_sfid[aid] = no_sfid.get(aid, 0) + 1; continue
            want(f"{aid}:{n['id']}:{wk}:sf_task", "salesforce.write.activity", "sf_task", aid,
                 {"object": "Task", "Subject": (f"{tag} CSM-reported new contact: {contact_line(n.get('contact'))}" if kind == "contact" else f"{tag} CSM-reported {kind}: {n['text']}")[:255], "WhatId": sfid, "ActivityDate": n["date"],
                  "Description": f"{n['text']}\nSource: {n['source']} (logged by the CSM with /log, note {n['id']}).\nCSM-reported, not measured data.", "note_id": n["id"], "note_date": n["date"]})
    for a in queue["actions"]:
        if a["state"] != "open" or a["account_id"] not in accs: continue
        if a["severity"] == "high":
            pb = check_playbooks.load(a["play"]) if a["play"] else None
            want(f"{a['account_id']}:{a['trigger_id']}:{week}:cta", "gainsight.write.cta", "cta", a["account_id"],
                 {"name": f"{tag} {a['trigger_id']} {a['account_name']}", "type": "Risk" if a["agent"] == "risk-sentinel" else "Lifecycle", "owner": cfg["csm"]["name"],
                  "due_date": due_from(a["play"], now), "playbook": a["play"], "tasks": cta_tasks(pb), "reason": a["summary"]})
            if alert_worthy(a, red_ids):      # one digest carries the rest; a separate alert only for a Red account or new exit language (WI-23)
              want(f"alert:{a['account_id']}:{a['trigger_id']}:{week}", "slack.post_alert_channel", "slack_alert", a["account_id"], {"text": alert_text(a, accs[a["account_id"]]), "action_id": a["action_id"]})
    risk = (load_json(f"state/risk/{day}.json") or {}).get("accounts", {}); notes = []
    if pending_calls: notes_pending = [f"Still pending from an earlier run (not listed again): {count_noun(len(pending_calls), 'connector write')}: check each in the system; if it was written, mark it with python3 scripts/scribe.py --done <key>. First: {pending_calls[0]}"]
    else: notes_pending = []
    last = {} if first_run else load_json("state/scribe_state.json", {}) or {}
    for aid, r in risk.items():
        prev = last.get(aid, {}).get("band", "green")
        if r["band"] == prev: continue
        step = BANDS.index(r["band"]) - BANDS.index(prev)
        to = BANDS[BANDS.index(prev) + (1 if step > 0 else -1)] if abs(step) > perms["limits"]["risk_band_moves_per_run"] else r["band"]
        if to != r["band"]: notes.append(f"{r['account_name']}: computed band {r['band']} is more than one band from {prev}; writing {to} only. Large move, CSM to confirm.")
        want(f"{aid}:band:{day}", "gainsight.write.ai_fields", "ai_fields", aid,
             {"fields": {w["allowed_fields"]["ai_risk_band"]: to, w["allowed_fields"]["ai_risk_score"]: r["score"], w["allowed_fields"]["ai_last_signal"]: day}, "previous_band": prev, "computed_band": r["band"]})
    if no_sfid:
        notes.append(f"Salesforce: {count_noun(sum(no_sfid.values()), 'logged entry', 'logged entries')} not planned as a Task: not available: Salesforce account id"
                     f" ({', '.join((accs.get(a) or {}).get('name') or a for a in sorted(no_sfid))}).")
    notes = notes_pending + notes
    return queue, writes, skipped, notes, risk

SF_ACCOUNT_ID = re.compile(r"001[A-Za-z0-9]{12}(?:[A-Za-z0-9]{3})?")      # a Salesforce Account id: key prefix 001, 15 or 18 characters

def salesforce_account_id(rec):
    """The account's Salesforce Account id, or None. An explicit salesforce_id / sfdc_account_id on the record wins; otherwise the record's own
    account_id when it is shaped like one (ingest keeps the account file's Id, which is the Salesforce Account Id when the CRM is Salesforce).
    A HubSpot, Planhat or spreadsheet id is never taken for one."""
    for k in ("salesforce_id", "sfdc_account_id", "account_id"):
        v = str(rec.get(k) or "").strip()
        if SF_ACCOUNT_ID.fullmatch(v): return v
    return None

def contact_line(c):
    """'<first last>, <title> (<role>)' for a CSM-reported contact, with only the parts the CSM gave. Never the email."""
    c = c or {}
    who = " ".join(x for x in (c.get("first_name"), c.get("last_name")) if x) or "name not available"
    return who + (f", {c['title']}" if c.get("title") else "") + (f" ({c['role']})" if c.get("role") else "")

NOTE_KINDS = ("note", "call", "handover", "contact")      # a new contact is logged as an activity (timeline entry or Task), never as a Person or Contact record

NOTE_DAYS = 14      # only notes dated in the last NOTE_DAYS days of the run date are planned: a first run never floods the write limit with old notes

def csm_note_entries(accs, now=None):
    """[(account id, {id, date, kind, source, text})] for the CSM's logged notes that may be written: only notes that passed the injection scan
    (csm_notes.for_account re-scans every entry; a held note is never planned), only for accounts in the list, only notes dated within
    NOTE_DAYS days up to the run date, oldest first."""
    import csm_notes
    now = now or today(); since = (now - timedelta(days=NOTE_DAYS)).isoformat(); upto = now.isoformat()
    out = []
    for p in sorted(csm_notes.DIR.glob("*.jsonl")) if csm_notes.DIR.is_dir() else []:
        aid = p.stem
        if aid not in accs: continue
        for e in csm_notes.for_account(aid)["notes"]:
            if e.get("kind") not in NOTE_KINDS or not e.get("id") or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(e.get("date") or "")): continue
            if not (since <= e["date"] <= upto): continue
            out.append((aid, {"id": e["id"], "date": e["date"], "kind": e.get("kind"), "source": e.get("source") or f"CSM, {e['date']}", "text": csm_notes.entry_text(e),
                              **({"contact": e.get("contact")} if e.get("kind") == "contact" else {})}))
    return sorted(out, key=lambda x: (x[1]["date"], x[1]["id"]))

def alert_worthy(a, red_ids):
    """A separate Slack alert only for an account whose status is Red, or exit language (R-10, not low severity); everything else is in the one digest."""
    return a["account_id"] in red_ids or (a["trigger_id"] == "R-10" and a["severity"] != "low")

MOVE_TO_LOG = ("*Account status*", "*Green churn", "*Account reviews", "*Data checks", "*Quiet periods", "*Risk band changes", "*This week's market brief", "*Not assessed today", "*What this run used", "*Drafts older", "*Plans that recommend", "*Internal notes (not tied", "*Brand for decks*", "*Decks (local")

def split_digest(text, log_name="digest-log.md"):
    """(message, log). The message is what the CSM reads in Slack, short enough for a phone: the top actions with why each is here, good news, the watch,
    names to confirm, drafts, notices and what is parked. The rest (every account's status line, band changes, the market brief, data checks, reviews, what was
    not assessed, what the run used, and the codes, play ids and write counts) goes to a file beside it, named in one line. The parked line stays last."""
    head, sep, log = text.partition("\n*For the log*")
    if not sep: return text, ""
    lines = log.rstrip().splitlines(); tail = lines[-1] if lines and (lines[-1].startswith("_Parked") or lines[-1].startswith("_Nothing was parked")) else ""
    log_body = "*For the log*" + (log[:log.rstrip().rfind("\n")] if tail else log)
    keep, moved = [], []
    for blk in head.split("\n\n"):
        t = blk.lstrip("\n")
        if t.startswith(MOVE_TO_LOG):
            ls = t.splitlines()
            if t.startswith("*Account status*"): keep.append("\n".join(ls[:2])); moved.append("\n".join(ls))      # the heading and the counts stay
            else: moved.append(t)
        else: keep.append(blk)
    msg = "\n\n".join(keep).rstrip() + f"\n\nStatus of every account, band changes, the market brief, data checks, what was not assessed and the codes are in {log_name}, beside this message and on the board.\n" + (("\n" + tail + "\n") if tail else "")
    return msg, "\n\n".join(moved + [log_body.rstrip()]).rstrip() + "\n"

def write_digest(sl, text):
    """Write the one Slack message and its log file, both escaped for Slack."""
    name = digest_name(); logname = name[:-3] + "-log.md"      # digest.md and digest-log.md, or digest.weekly.md and digest.weekly-log.md
    msg, log = split_digest(text, logname)
    (sl / name).write_text(slack_escape(msg), encoding="utf-8")
    if log: (sl / logname).write_text(slack_escape(log), encoding="utf-8")

def slack_escape(text):
    """Slack reads < > and & as markup (<monday> would vanish, <!channel> would ping): escape them, as Slack asks, & first."""
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

def alert_text(a, acc):
    pb = check_playbooks.load(a["play"]) if a["play"] else None
    checks = " ".join(l.lstrip("- ") for l in (pb or {}).get("sections", {}).get("Check first", "").splitlines()[:4])
    ren = (acc.get("renewal") or {}).get("date")
    days = plain.renewal(a["account_id"])["days"]
    return (f"{ICON[a['severity']]} {a['account_name']} | {plain.verb(a['play'], a)}\n{plain.summary(a['summary'])}\n"
            f"Renewal: {draft_lib.fmt_date(ren) if ren else 'not available'}{(f', {plain.when_days(int(days))}' if days >= 0 else f', passed {plain.days(-int(days))} ago (confirm and update the CRM)') if ren and days is not None else ''}. ARR band: {a['impact']} of 5. Segment: {a['segment'].replace('_', ' ')}.\n"
            + (f"Check first: {checks}\n" if checks else "") + f"Evidence: {ev_refs(a)}. [{a['trigger_id']}]")

MODE_WORDS = {"shadow": "rehearsed in state/shadow", "outbox": "parked in outbox", "auto": "left for the agent to send", "deny": "not allowed"}
def modes_in_words(modes):
    parts = [f"{n} {MODE_WORDS.get(m, m)}" for m, n in modes.items() if n]
    return ("where they went: " + ", ".join(parts)) if parts else "none went anywhere"

def drafts_status(day, cfg):
    """Every draft written today: verdict, send request, gatekeeper decision, and what the scribe does with it."""
    out = []; d = ROOT / f"drafts/{day}"
    perms = load_json("config/permissions.json") or {}
    # The gates (held_help.gates) apply where a draft would really be filed in a mailbox. In the demo profile, or with email.draft on outbox, a draft is only parked inside the repository.
    gate_on = not (cfg.get("profile") == "dummy" or perms.get("profile") == "dummy") and (perms.get("capabilities") or {}).get("email.draft") in ("auto", "draft")
    for p in sorted(d.glob("*.md")) if d.is_dir() else []:
        if p.name.endswith((".plan.md", ".prep.md")): continue
        try: h, body = draft_lib.parse_draft(p)
        except Exception as e:      # an unreadable draft is listed, never skipped in silence
            out.append({"draft": str(p.relative_to(ROOT)), "account_id": p.name.split("-")[0], "to": "", "subject": "", "segment": "", "play": "", "verdict": f"unreadable ({e})",
                        "gatekeeper": None, "flags": [], "csm_must_check": [], "deck": None, "file_it": False}); continue
        v = load_json(str(p.relative_to(ROOT))[:-3] + ".verdict.json"); rv = load_json(str(p.relative_to(ROOT))[:-3] + ".review.json")
        stale = v is not None and v.get("draft_sha256") != draft_lib.sha(p)
        if draft_lib.is_internal_note(h): continue       # never a customer draft: see internal_notes_status
        s = {"draft": str(p.relative_to(ROOT)), "account_id": h["account_id"], "to": h["to"], "subject": h["subject"], "segment": h["segment"], "play": h["play"],
             "verdict": "edited after verification" if stale else (v or {}).get("verdict", "not verified"), "gatekeeper": (rv or {}).get("recorded_as"), "flags": (rv or {}).get("flags", []),
             "csm_must_check": h.get("csm_must_check", []), "deck": h.get("deck")}
        s["file_it"] = s["verdict"] == "pass"
        s["not_filed"] = held_help.gates(s) if (s["file_it"] and gate_on) else []      # do-not-contact, country, a rejected message: a passing draft is still not filed
        if s["not_filed"]: s["file_it"] = False
        s["must_fix"] = (v or {}).get("must_fix", []) if not s["file_it"] else []; s["dropped"] = bool((v or {}).get("dropped"))
        s["hold_reason"] = (v or {}).get("hold_reason") if s["verdict"] == "hold_timing" else None
        out.append(s)
    return out

def internal_notes_status(day):
    """Internal notes written today. They are for the CSM to paste or act on: never filed in Gmail, never parked in outbox/email."""
    out = []; d = ROOT / f"drafts/{day}"
    for p in sorted(d.glob("*.md")) if d.is_dir() else []:
        if p.name.endswith((".plan.md", ".prep.md")): continue
        try: h, _ = draft_lib.parse_draft(p)
        except Exception: continue
        if not draft_lib.is_internal_note(h): continue
        rel = str(p.relative_to(ROOT)); v = load_json(rel[:-3] + ".verdict.json"); stale = v is not None and v.get("draft_sha256") != draft_lib.sha(p)
        out.append({"draft": rel, "account_id": h.get("account_id"), "play": h.get("play"), "audience": h.get("audience"),
                    "verdict": "edited after verification" if stale else (v or {}).get("verdict", "not verified")})
    return out

def decks_status(drafts, perms=None, dummy=None):
    """A deck is listed only when its draft passed the evidence-verifier. The deliverable is the locally rendered .pptx; the scribe makes no Canva call."""
    t = brand_setup.theme(); out = []
    for s in drafts:
        if not s.get("file_it") or not s.get("deck"): continue
        spec = load_json(s["deck"]) or {}; src = (spec.get("brand") or {}).get("source") or brand_setup.choose_brand(t)[0]
        pptx = s["deck"].replace(".deck.json", ".pptx")
        out.append({"draft": s["draft"], "deck": s["deck"], "pptx": pptx, "pptx_exists": (ROOT / pptx).is_file(), "brand_source": src, "kind": spec.get("kind") or "engagement", "pdf_exists": (ROOT / pptx.replace(".pptx", ".pdf")).is_file(), "route": brand_setup.deck_route(t),
                    "canva_template_recorded": bool(t.get("canva_brand_template_id"))})
    return out

RUN = "daily"      # "weekly" when the weekly plan runs the scribe: its digest goes to its own file and the daily digest is never rewritten (WI-57)

def run_mode(day=None):
    """daily or weekly, said explicitly: --weekly (the weekly-plan command passes it) or CSM_RUN=weekly; daily otherwise. Never inferred from
    which tracker file is newest."""
    import os
    return "weekly" if "--weekly" in sys.argv or (os.environ.get("CSM_RUN") or "").strip().lower() == "weekly" else "daily"

def digest_name(run=None): return "digest.weekly.md" if (run or RUN) == "weekly" else "digest.md"

def stamp_seen(queue, day):
    """Local state only (never a system of record), written whenever today's digest is written, FLOOD included (WI-06):
    state/alerts_sent.json gets only what the digest showed (the cooldown; an open action the CSM never saw stays eligible), and
    state/actions_carried.json keeps every open action left out with the date it was first left out (kept while it waits in the queue;
    dropped when its account is no longer in data/accounts)."""
    sent = load_json("state/alerts_sent.json", {}) or {}
    for a in queue["actions"]:
        if a["state"] == "open" and a.get("in_digest"):
            sent[f"{a['account_id']}:{a['trigger_id']}"] = {"date": day, "severity": a["severity"], "segment": a["segment"], **({"exempt": True} if a.get("budget_exempt") else {})}
    live = set(accounts()); old_c = load_json("state/actions_carried.json", {}) or {}; carried = {}
    for a in queue["actions"]:
        k = f"{a['account_id']}:{a['trigger_id']}"
        if a.get("in_digest") or a["state"] not in ("open", "queued") or a["account_id"] not in live: continue
        if a["state"] == "open" or k in old_c: carried[k] = {"date": (old_c.get(k) or {}).get("date") or day, "severity": a["severity"]}
    (ROOT / "state").mkdir(exist_ok=True); (ROOT / "state/actions_carried.json").write_text(json.dumps(carried, indent=1) + "\n", encoding="utf-8")
    for w in queue.get("watch") or []:      # the watch cooldown: an account shown in today's digest is not shown again inside quiet.cooldown_days
        if w.get("in_digest") and w.get("state") == "open": sent[f"{w['account_id']}:Q-WATCH"] = {"date": day, "severity": "info", "segment": w["segment"]}
    (ROOT / "state/alerts_sent.json").write_text(json.dumps(sent, indent=1) + "\n", encoding="utf-8")

def digest_text(day, cfg, queue, writes, notes, drafts, risk, parked_note, internal=(), decks=(), parked=None, plan=None):
    capsmd = load_json("state/capabilities.json") or {}
    if RUN == "weekly":
        L = [f"*Weekly plan digest for {cfg['csm']['name']}: {plain.date(day)}*",
             f"_Written by the weekly plan. The daily digest of this date (outbox/slack/{day}/digest.md) is left as it was; this file does not replace it._",
             f"_Every renewal date and every \"in N days\" below is as of {plain.date(day)}, the run date._", ""]
    else: L = [f"*Daily digest for {cfg['csm']['name']}: {plain.date(day)}*", f"_Every renewal date and every \"in N days\" below is as of {plain.date(day)}, the run date._", ""]
    top = [a for a in queue["actions"] if a["in_digest"]]
    top, brf, brf_note = briefing.ordered(top, queue)      # the briefing-writer's order and words, only when written for exactly today's digest actions
    if brf:
        L += ["*Today in short* (written by the briefing-writer from today's signals; the list below is in its order)", brf["headline"], ""] + brf["story"] + [""]
    elif brf_note: L += [f"_{brf_note}_", ""]
    if (ROOT / "site/board.html").is_file(): L += ["Open the board for every account and the full reasons: site/board.html in your pack folder", ""]
    cav = []; clean = {}                                  # the renewal caveat is said once, in the header, not on every line
    for a in top:
        clean[id(a)], had = plain.drop_renewal_caveat(plain.summary(a["summary"]))
        if had and a["account_name"] not in cav: cav.append(a["account_name"])
    if cav: L += [f"_Renewal note: for {', '.join(cav)} there is no renewal record in this file, so the renewal date alone is used. Confirm the renewal conversation has started._", ""]
    import held as HELD; held_msgs = HELD.entries(day=day)      # the one held list (scripts/held.py): the digest, /today and the board count the same messages
    n_ex = sum(1 for a in top if a.get("budget_exempt"))      # WI-06: shown outside the daily limit, said so in the header and on the line
    L.append(f"*Top {len(top) - n_ex} actions*" + (f" plus {n_ex} outside the daily limit (a credential about to expire or expired, or a renewal inside 30 days that does not auto-renew)" if n_ex else "") + f" (of {queue['counts']['actions']}; {queue['counts'].get('open', 0)} open, {queue['counts'].get('queued', 0)} queued, {queue['counts'].get('held', 0)} waiting on another step, {queue['counts'].get('cooldown', 0)} in cooldown; {plain.plural(len(held_msgs), 'held message')})")      # W-16: "held" is the held messages, counted from scripts/held.py as /today and the board do; held actions are "waiting on another step"
    if queue.get("exempt_overflow"): L.append(f"_{queue['exempt_overflow']} more urgent actions outside the daily limit are in the queue._")
    if queue.get("waiting"): L.append("_" + queue["waiting"] + "_")
    if queue.get("order_note"): L.append(queue["order_note"] + ".")
    wt = plain.listed_watch(queue); shown_w = [w for w in wt if w.get("in_digest")][:plain.watch_per_day()]
    on_watch = {w["account_id"] for w in shown_w}          # one account, two lists: the Top-N line points to the watch below (one fact, one task)
    for n_, a in enumerate(top, 1):      # numbered in the order shown, never by queue rank (a held or watch-listed action in between left gaps: 1, 2, 3, 6)
        ren = plain.renewal(a["account_id"])
        L.append(plain.dates_in(f"{n_}. {ICON[a['severity']]} {plain.verb(a['play'], a)} | {a['account_name']} | {(clean[id(a)] + ' ' + plain.renewal_suffix(a['summary'], ren)).strip().rstrip('.')}. Evidence: {plain.evidence_plain(a)}.") + (" (also on watch, see below)" if a["account_id"] in on_watch else ""))      # one date format on every action row
        if a.get("ranked_because"): L.append(plain.dates_in(f"    {a['ranked_because']}."))
        if a.get("budget_exempt") and "outside the digest and weekly limits" not in (a.get("ranked_because") or ""): L.append(f"    outside the daily and weekly limits: {a['budget_exempt']}")
        if a.get("carried_from"): L.append(f"    carried from {a['carried_from']}: open then, not in that day's digest")
        if a.get("folded"): L.append("    one response covers: " + "; ".join(f"{plain.verb(f['play'])} ({plain.label(f['trigger_id'])})" for f in a["folded"]) + " (folded in by the account review)")
        if a.get("play_changed_by"): L.append(f"    play chosen by the account review instead of the script's {plain.verb(a.get('script_play'))}: {a.get('review_reason')}")
        if brf and brf["order_reasons"].get(a["action_id"]) and not a.get("ranked_because"): L.append(f"    Why here: {brf['order_reasons'][a['action_id']]}")      # ranked_because already carries the writer's reason: said once
        for n in internal:
            if n["account_id"] == a["account_id"] and n["play"] == a["play"]:
                L.append(f"    internal note ready ({n['audience']}): {n['draft']}" if n["verdict"] == "pass" else f"    internal note NOT ready ({n['verdict']}): {n['draft']}")
    if brf and brf["merges"]:
        nm = {a["action_id"]: a for a in top}
        L += ["    " + "One story: " + " + ".join(f"{nm[i]['account_name']} {plain.label(nm[i]['trigger_id'])}" for i in m["ids"]) + f": {m['why']}" for m in brf["merges"]]
    wl = plain.listed_wins(queue); per = plain.wins_per_day(); wo = [w for w in wl if w["state"] == "open"]
    if wl:
        # in_digest decides which wins are shown in full; when the ranking does not say, the first wins.per_day open wins are
        full_ids = {id(w) for w in wl if w.get("in_digest")} if any("in_digest" in w for w in wl) else {id(w) for w in wo[:per]}
        L += ["", "*Good news* (never counted against the action budget; the account's status is unchanged)"]
        for w in wl:
            b = plain.win_block(w, day, full=id(w) in full_ids); L += ["- " + b[0]] + b[1:]
    if shown_w:
        nw = len(queue.get("watch") or [])
        L += ["", f"*{plain.WATCH_NAME}* (status unchanged; not counted against the action budget)", plain.WATCH_EXPLAIN, f"{nw} account{'s' if nw != 1 else ''} on watch (green, several quiet signs)"]
        for w in shown_w: L += [f"- {w['account_name']}: {plain.watch_headline(w, day)}"] + ([f"    {plain.watch_since(w, day)}"] if plain.watch_since(w, day) else []) + [f"    {plain.watch_task(w)}", f"    To: {plain.watch_to(w)}"]
        if len(wt) > len(shown_w): L.append(f"- and {len(wt) - len(shown_w)} more on the board: {', '.join(w['account_name'] for w in wt if w not in shown_w)}")
    changed = [f"{r['account_name']}: crossed a risk level, {plain.status_score(r.get('score'), cfg)}" for r in risk.values() if r.get("band_changed")]
    pending = [f"{r['account_name']}: a higher risk level may be confirmed if tomorrow's run agrees" for r in risk.values() if r.get("pending_band")]
    hl = load_json(f"state/health/{day}.json")
    if hl:
        onw = {}
        for v in hl["accounts"].values():
            if v.get("watch"): onw[v["status"]] = onw.get(v["status"], 0) + 1
        mine = status_override.from_health(hl, day)
        if mine:      # the CSM's own calls, beside the computed status (scripts/status_override.py)
            L += ["", "*Your status calls* (shown beside the computed status; the computed status is unchanged)"] + [f"- {hl['accounts'][k]['account_name']}: {status_override.line(hl['accounts'][k]['status'], o)}" for k, o in sorted(mine.items(), key=lambda kv: hl["accounts"][kv[0]]["account_name"])]
        L += ["", "*Account status* (red / yellow / green / green with an expansion opportunity / not assessed)",
              "- " + ", ".join(f"{'not assessed' if k == 'not_assessed' else k.replace('_', ' + ')}: {v}" + (f" ({onw[k]} on watch)" if onw.get(k) else "") for k, v in hl["counts"].items())]
        sg = {}
        for a in queue["actions"]: sg.setdefault(a["account_id"], []).append({"kind": {"adoption-monitor": "adoption", "expansion-scout": "expansion", "risk-sentinel": "risk"}.get(a["agent"]), "trigger_id": a["trigger_id"], "severity": a["severity"], "plain": plain.drop_renewal_caveat(plain.summary(a["summary"]))[0]})
        line = lambda v, also="": f"- {v['label']}: {v['account_name']}: {'; '.join(plain.why(w, sg.get(v['account_id'], [])) for w in v['why'])}" + also + (f" [{plain.summary(v['parked_expansion']['note'])}]" if v.get("parked_expansion") else "")
        for k in ("red", "yellow", "green_expansion"):
            vs = [v for v in sorted(({**v, "account_id": k} for k, v in hl["accounts"].items()), key=lambda v: v["account_name"]) if v["status"] == k]
            if k != "yellow": L += [line(v) for v in vs]; continue
            for code in YELLOW_GROUPS + [None]:          # each yellow account once, under its first reason code; the others shown as "also"
                g = [v for v in vs if (v.get("reasons") or [None])[0] == code or (code is None and (v.get("reasons") or [None])[0] not in YELLOW_GROUPS)]
                if g: L += [f"  _{vs[0]['label']}, {YELLOW_GROUPS_NAME.get(code, 'other')} ({len(g)})_"] + [line(v, f" (also: {', '.join(v['reasons'][1:])})" if len(v.get("reasons") or []) > 1 else "") for v in g]
    cw = sorted(({**v, "account_id": k} for k, v in (hl or {}).get("accounts", {}).items() if v.get("champion_watch")), key=lambda v: v["champion_watch"]["rank"])
    if cw:      # green churn: Green on the numbers, but the champion has left; ordered by the account's share of the portfolio's ARR (worked out by health_status.py)
        L += ["", f"*Green churn: champion left* ({count_noun(len(cw), 'account')} that look fine on their numbers; ordered by share of the portfolio's ARR)"]
        for v in cw:
            w = v["champion_watch"]
            L.append(f"- {v['account_name']}: {v['label']} on its numbers, but the champion or sponsor has left" + (f"; {w['arr']:,.0f} {w['currency'] or ''} ARR, {w['share_pct']}% of the portfolio's ARR (derived)" if w.get("share_pct") is not None else "; ARR not available, so not weighed") + (f"; renewal in {w['days_to_renewal']} days" if w.get("days_to_renewal") is not None else ""))
    reg, reg_note = risk_register.current(day); L += ["", "_" + risk_register.count_line(reg, reg_note) + "_"]      # the register is on the board; the digest carries only its stale count
    rvs = [json.loads(f.read_text(encoding="utf-8")) for f in sorted((ROOT / f"state/account_review/{day}").glob("*.json")) if f.name != "plan.json"] if (ROOT / f"state/account_review/{day}").is_dir() else []
    if rvs:
        diff = [r for r in rvs if not r["agrees"] or r.get("originated_action")]
        L += ["", f"*Account reviews* (an LLM read of each whole account: {len(rvs)} reviewed, {len(diff)} worth your eye; it proposes, the status above is unchanged)"]
        for r in diff[:8]:
            L.append(f"- {r['account_name']}: computed {r['computed_status'].replace('_', ' + ')}, review proposes {r['proposed_status'].replace('_', ' + ')} ({r['confidence']} confidence): {r['status_reason']}" if not r["agrees"] else f"- {r['account_name']}: {r['main_concern']}")
            if r.get("originated_action"): L.append(f"    added an action: {plain.verb(r['originated_action']['play'])} ({r['originated_action']['severity']}, half weight): {r['originated_action']['why']}")
        if len(diff) > 8: L.append(f"- and {len(diff) - 8} more in `state/account_review/{day}/`")
    dc = load_json("state/data_checks.json") or {}
    if dc.get("date") == str(day) and dc.get("checks"):
        WAIT = ("id_unmatched", "possible_duplicate")      # rows that cannot be read until the CSM confirms a name: listed first and never cut off
        waiting = [c for c in dc["checks"] if c.get("kind") in WAIT]; rest = [c for c in dc["checks"] if c.get("kind") not in WAIT]
        if waiting:
            L += ["", "*Waiting on a name confirmation* (these rows are not read until you say which customer they belong to; the accounts they would join are not assessed on them)"]
            L += [f"- {plain.code_paths(plain.missing_plain(c['text']))}" for c in waiting]
        L += ["", "*Data checks* (found when the exports were read; the CSM or the data owner can fix them)"] if rest else []
        L += [f"- {plain.code_paths(plain.missing_plain(c['text']))} ({'fix in the ' + c['fix_in'] if c.get('fix_in') not in (None, 'none') else 'nothing to fix, for information'})" for c in rest[:8]]
        if len(rest) > 8: L.append(f"- and {len(rest) - 8} more in `state/data_checks.json`")
    qn = [f"- {v['account_name']}: {q}" for k, v in sorted(hl["accounts"].items(), key=lambda kv: kv[1]["account_name"]) for q in plain.quiet_notes(k)] if hl else []
    if qn: L += ["", "*Quiet periods* (a fall inside one is not compared, so no fall is flagged for these accounts)"] + qn
    L += ["", "*Risk score changes*"] + ([f"- {x}" for x in changed + pending + [n for n in notes if not any(n.startswith(v['account_name'] + ":") and v["status"] == "red" for v in (hl or {"accounts": {}})["accounts"].values())]] or ["- none"])
    try:
        import brief_match
        from common import brief as _brief
        wk = _brief()
        if wk:
            L += ["", f"*This week's market brief (week of {wk.get('week')})*", f"- {wk.get('headline', '')}"]
            L.append("- Read the full brief yourself: it is built by the market sentinel (apps/sentinel/state/store/week-of-<monday>.week.json and its site).")
            if wk.get("decision"): L.append(f"- The brief asks: {wk['decision']}")
            for v in brief_match.by_vendor(cfg, wk):
                if v["accounts"]: L.append(f"- {v['vendor']} ({count_noun(len(v['items']), 'item')}): " + "; ".join(x["name"] + (f" (owns {', '.join(x['exposed'])})" if x["exposed"] else "") for x in v["accounts"]))
            dl = brief_match.decision_list(cfg, wk)
            if dl:
                L.append("- The list that question asks for (accounts that own a product a named vendor competes with, and run that vendor):")
                for x in dl: L.append(f"    - {x['name']} ({x['segment']}): owns {', '.join(x['owns'])}, runs {x['vendor']}")
            quiet_v = [v["vendor"] for v in brief_match.by_vendor(cfg, wk) if not v["accounts"]]
            if quiet_v: L.append(f"- No account lists: {', '.join(quiet_v)}. If any of yours use them, add it to the account record.")
        else: L += ["", "*This week's market brief*", f"- {plain.brief_not_assessed() or 'brief: not assessed (no brief this week)'}"]
    except Exception as e: L += ["", "*This week's market brief*", f"- could not be read ({type(e).__name__})"]
    L += ["", "*Drafts waiting for you*"]
    for s in drafts:
        if s["file_it"]:
            he = HELD.for_draft(s["draft"])      # the same verdict the held list gives: auto-send off is "by hand", not a hold (W-16)
            how = HELD.BY_HAND_BADGE.lower() if he and he["verdict"] == "by_hand" else "held by the gatekeeper" if s["gatekeeper"] and s["gatekeeper"].startswith("hold") else ("rejected by the gatekeeper" if s["gatekeeper"] and s["gatekeeper"].startswith("reject") else "draft only")
            L.append(f"- {s['draft']} to {s['to']}: \"{s['subject']}\" ({plain.verb(s['play']).lower()}; {how}). {parked_note}")
            for dk in decks:
                if dk["draft"] == s["draft"]: L.append(f"    deck: {dk['pptx']}" + ("" if dk["pptx_exists"] else " (file not found: run render_deck.py)"))
            for f in s["flags"]: L.append(f"    flag: {f}")
            if s["gatekeeper"] and not s["flags"]: L.append(f"    gatekeeper: {s['gatekeeper']}")
            for c in s["csm_must_check"]: L.append(f"    check first: {c}")
        else:
            L.append(f"- NOT filed: {s['draft']} (verifier: {s['verdict']}" + ("; failed twice, dropped" if s.get("dropped") else "") + "). Yours to rewrite or discard; nothing was sent." + (" Why and what to add: python3 scripts/held_help.py " + s["draft"] if s["verdict"] == "pass" or s.get("not_filed") else ""))
            if s.get("hold_reason"): L.append(f"    HELD FOR TIMING (accurate, but not for sending now): {s['hold_reason']}")
            for g in s.get("not_filed", []): L.append(f"    held: {g['code']}: {g['words']}")
            for m in s.get("must_fix", [])[:3]: L.append(f"    verifier: {m[:300]}")
    if not drafts: L.append("- none" if not internal else "- no email to a customer; the internal notes above are ready for you")
    L += ["", f"*Held messages* ({plain.plural(len(held_msgs), 'message')}; the same list as /today and the board)"]
    L += [f"- {HELD.name(e)}: {e['badge']}." + (f" When you have dealt with it: /tell {e['ticket']} sent edited (or sent unchanged, or discarded)." if e.get("ticket") else "") for e in held_msgs] or ["- none"]
    if held_msgs: L.append("- What to fix in each, and who fixes it: the board's Held messages, or /today.")
    shown = {(a["account_id"], a["play"]) for a in top}
    rest = [n for n in internal if (n["account_id"], n["play"]) not in shown]
    if rest: L += ["", "*Internal notes (not tied to a top action)*"] + [f"- internal note {'ready' if n['verdict'] == 'pass' else 'NOT ready (' + n['verdict'] + ')'} ({n['audience']}): {n['draft']}" for n in rest]
    plans = sorted((ROOT / f"drafts/{day}").glob("*.plan.md")) if (ROOT / f"drafts/{day}").is_dir() else []
    quiet = [p.name for p in plans if not any(s["account_id"] == p.name.split(".")[0] for s in drafts)]
    if quiet: L += ["", "*Plans that recommend no customer contact*"] + [f"- drafts/{day}/{n}" for n in quiet]
    if queue.get("notices"):
        L += ["", "*Notices*"] + [f"- {n.get('account_name') or n['account_id']}: {plain.notice_text(n)}" for n in queue["notices"] if n["trigger_id"] != "R-BAND"]
    old = []
    for d in sorted((ROOT / "drafts").glob("20*")) if (ROOT / "drafts").is_dir() else []:
        try: age = (date.fromisoformat(day) - date.fromisoformat(d.name)).days
        except ValueError: continue
        if age > cfg["drafts"]["stale_after_days"]: old.append(f"{d.name} ({age} days old, {len(list(d.glob('*.md')))} files)")
    if old: L += ["", "*Drafts older than a week (yours to delete; agents never delete)*"] + [f"- drafts/{x}" for x in old]
    if decks: L += ["", "*Decks (local .pptx files for you to edit; never shared or sent)*"] + [f"- {d['draft']}: {d['pptx']} ({'file present' if d['pptx_exists'] else 'file not found: run render_deck.py'}); {d['kind'].replace('_', '-')} deck, {'PDF beside it' if d['pdf_exists'] else 'no PDF'}; brand source {d['brand_source']}" for d in decks] + ([f"- {brand_setup.OPEN_IN_CANVA}"] if any(d["canva_template_recorded"] for d in decks) else [])
    ask = brand_setup.ask_line(brand_setup.theme(), day)
    ask_plain, _, ask_cmd = ask.partition(": python3 ")
    if ask: L += ["", "*Brand for decks*", f"- {ask_plain.rstrip(':')}."]
    import profile_data
    na = [f"{u['id']} {u['name']}: " + (u.get("why") or f"missing {', '.join(u['missing_required'])}") for u in capsmd.get("use_cases", []) if u["status"] == "inactive" and not u.get("not_built") and (u.get("missing_required") or u.get("why"))] + [x for x in queue.get("not_assessed", []) if str(x).strip() and not str(x).rstrip().endswith("missing")]
    grouped = [g.lstrip(" -").strip() for g in profile_data.not_assessed_summary(capsmd)]      # one line per area, as start.py says it; the codes stay in the log below
    extra = list(dict.fromkeys(plain.missing_plain(x) for x in queue.get("not_assessed", []) if str(x).strip() and not str(x).rstrip().endswith("missing")))
    plain_na = list(dict.fromkeys(plain.missing_plain(x) for x in na))
    few = plain_na if len(plain_na) <= 5 else []      # a few: each in plain words; many: grouped by area, as start.py says it (the codes stay in the log below)
    L += ["", "*Not assessed today*"] + ([f"- {g}" for g in grouped] if not few else []) + [f"- {x}" for x in (few or extra)] + ([f"- the full list, by code: state/capabilities.md"] if grouped and not few else [])
    if not (grouped or few or extra): L.append("- nothing: every use case had its data")
    wna = watch_not_assessed()
    if wna: L.append(f"- Watch signs not assessed: {wna}")
    try:
        import run_cost
        rc = run_cost.summary(day, RUN)      # this run's calls only: the daily scan and the weekly plan of one date each get their own footer
        if rc: L += ["", f"*What this run used* ({RUN} run only; tokens and minutes, from what each agent call reported)"] + run_cost.lines(rc)
        elif RUN == "weekly" and run_cost.summary(day): L += ["", "*What this run used* (weekly run only)", "- No agent call was recorded for the weekly plan: it reused the daily scan's account reviews. The daily scan's cost is in its own digest."]
        if run_cost.unmeasured(day): L += ["", "*What this run used*", "- not measured: " + "; ".join(run_cost.unmeasured(day))]
    except Exception as e: L += ["", "*What this run used*", f"- could not be read ({type(e).__name__})"]
    by_mode = {}
    for x in writes: by_mode[x["mode"]] = by_mode.get(x["mode"], 0) + 1
    L += ["", "_Everything the system writes is marked [AI]. Nothing was sent to a customer._"]
    L += ["", "*For the log* (codes, play ids and write counts; nothing here needs your action)"]
    L += [f"- Action {n_}, {a['account_name']}: play {a['play'] or 'none'} ({a['message_type']}), trigger {a['trigger_id']}, evidence {ev_refs(a)}" for n_, a in enumerate(top, 1)]
    L += [f"- Good news, {w['account_name']}: play {w['play'] or 'none'} ({w['message_type']}), trigger {w['trigger_id']}, evidence {ev_refs(w)}" for w in wl]
    L += [f"- Green watch, {w['account_name']}: play {w['play'] or 'none'} ({w['message_type']}), indicators {', '.join(i['trigger_id'] for i in w['indicators'])}" for w in shown_w]
    L += [f"- Notice, {n.get('account_name') or n['account_id']}: " + (plain.INJECTION_WORDS + " [X-INJECTION]" if n["trigger_id"] == "X-INJECTION" else f"trigger {n['trigger_id']}") for n in queue.get("notices", []) if n["trigger_id"] != "R-BAND"]
    L.append(f"- Writes prepared this run: {len(writes)} ({', '.join(f'{n} {m}' for m, n in sorted(by_mode.items())) or 'none new'}).")
    if plan:
        L.append(f"- Writes in plain words: {plan['writes_new']} new, {plan['skipped_already_written']} skipped because they were already written earlier; {modes_in_words(plan['by_effective_mode'])}.")
        L.append(f"- Connector calls left for the agent to make: {plan['connector_calls_n']}" + (" (fictional data: none, by design)." if plan.get("dummy") else "."))
    if ask: L.append("- To register a brand guide or a Canva brand template: python3 " + ask_cmd + ".")
    raw_na = [x for x in dict.fromkeys(na) if plain.missing_plain(x) != x]
    L += [f"- Not assessed, as the system wrote it: {x}" for x in raw_na[:8]] + ([f"- and {len(raw_na) - 8} more in state/capabilities.md"] if len(raw_na) > 8 else [])
    if parked:
        import deliver; L.append("_" + deliver.parked_words({"slack_alerts": parked[0], "email_drafts": parked[1], "writes_rehearsed": parked[2]}, parked[3]) + "_")
    return "\n".join(L) + "\n"

def watch_not_assessed():
    """One line: the quiet signs that could not be assessed, counted by reason across the portfolio (accounts per reason), from data/metrics/quiet/*.json. '' when there are none."""
    n = {}
    for f in sorted((ROOT / "data/metrics/quiet").glob("*.json")) if (ROOT / "data/metrics/quiet").is_dir() else []:
        try: m = json.loads(f.read_text(encoding="utf-8"))
        except ValueError: continue
        for r in {str(x) for x in ((m or {}).get("not_assessed") or {}).values()}:
            base = r.split(" (")[0]; pr = plain.quiet_na(r); key = pr if pr != r else (r if " " not in base else base)      # field names become plain words; counted by the words
            n[key] = n.get(key, 0) + 1
    return "; ".join(f"{k}: {v} account{'s' if v != 1 else ''}" for k, v in sorted(n.items(), key=lambda kv: (-kv[1], kv[0])))

def is_record(x): return x["capability"].startswith(("gainsight", "salesforce"))
def kinds(ws):
    n = {}
    for x in ws: n[x["kind"]] = n.get(x["kind"], 0) + 1
    return ", ".join(f"{k} {v}" for k, v in sorted(n.items())) or "none"
def limit_source(cfg, perms):
    return f"the lower of writes.max_per_run in config/company.json ({cfg['writes']['max_per_run']}) and limits.writes_per_run in config/permissions.json ({perms['limits']['writes_per_run']})"

def plan_report(cfg, now, perms, writes, skipped, cap):
    """--plan: counts only. Nothing is written, not even the digest."""
    first = [x for x in build(cfg, now, perms, first_run=True)[1] if is_record(x)]; rec = [x for x in writes if is_record(x)]
    print(f"Today's run intends {count_noun(len(writes), 'new write')} ({kinds(writes)}); {skipped} skipped as already written.")
    print(f"System-of-record writes (Gainsight, Salesforce): {len(rec)} ({kinds(rec)}). Limit: {cap}, {limit_source(cfg, perms)}.")
    print("Today's run " + ("fits inside the limit." if len(rec) <= cap else "is above the limit: the scribe would stop with FLOOD and write nothing."))
    print(f"A first run on this portfolio ({len(accounts())} accounts, nothing written before) intends {len(first)} system-of-record writes ({kinds(first)}).")
    if len(first) <= cap: print(f"The smallest limit that lets a first run through is {len(first)}; the current limit of {cap} already does.")
    else:
        low = [n for n, v in (("limits.writes_per_run in config/permissions.json", perms["limits"]["writes_per_run"]), ("writes.max_per_run in config/company.json", cfg["writes"]["max_per_run"])) if v < len(first)]
        print(f"The smallest limit that lets a first run through is {len(first)}. For the owner: \"Please set {' and '.join(low)} to {len(first)} for the first run "
              f"on this portfolio, then back to {cap}; above the limit the scribe stops with FLOOD and writes nothing.\"")
    for d in decks_status(drafts_status(now.isoformat(), cfg)): print(f"{d['deck']}: {d['route']}")
    print("Nothing was written (--plan).")
    return 0

def main():
    global RUN
    dry = "--dry" in sys.argv; cfg, now = company(), today(); day = now.isoformat(); perms = load_json("config/permissions.json"); RUN = run_mode(day)
    if "--done" in sys.argv:
        import common; common.stop_if_killed("Nothing written"); take_lock(); return mark_done(sys.argv, day)
    import common; common.stop_if_killed("Nothing written")      # the shared kill-switch check (WI-15)
    if "--dry" not in sys.argv and "--plan" not in sys.argv:      # the run is not finished until what it used is written down
        import run_tracker
        problem = run_tracker.gate("scribe", day)      # a run opened with run_tracker.py start: the steps before the scribe must be recorded (the gatekeeper, the costs)
        if problem: sys.exit(problem)
        import run_cost
        cs = run_cost.cap_status(day)
        if cs and cs["exceeded"]: sys.exit("STOP: your spending cap is exceeded (" + "; ".join(cs["exceeded"]) + "), so the scribe did not run and nothing was written. Raise the cap or choose a lighter profile (/profile) to finish.")
        if run_cost.summary(day) is None and not run_cost.unmeasured(day):
            sys.exit(f"STOP: nothing is recorded in state/run_costs.jsonl for {day} with a real figure (a row of 0 tokens does not count), so today's run is not finished and nothing was written.\n"
                     "  The SubagentStop hook records each agent call; if hooks are not active in this session, record by hand: python3 scripts/run_cost.py record --agent <name> --model <model> --tokens <n> --seconds <s> [--accounts <k>]\n"
                     "  (use the figures each call reported; a row of 0 tokens is flagged and does not unlock this step; if no figure exists at all: record --agent <name> --unmeasured --reason '<why>'). Then run python3 scripts/scribe.py again.")
    real_data = cfg.get("profile") != "dummy"      # the heartbeat gate follows the data, not the permissions profile: after /setup, permissions.json could still say dummy (UAT EC Top 2)
    if real_data and "--dry" not in sys.argv and "--plan" not in sys.argv:      # a real run writes only while a guard hook has shown it is alive (scripts/guard_proof.py)
        import guard_proof
        why = guard_proof.problem()
        if why: sys.exit(guard_proof.stop_message(why))
    if "--dry" not in sys.argv and "--plan" not in sys.argv:
        take_lock()                                       # held to the end of the run, before the write log is read: a second run at the same time stops (WI-16)
    queue, writes, skipped, notes, risk = build(cfg, now, perms); dummy = cfg.get("profile") == "dummy" or perms.get("profile") == "dummy"
    cap = min(cfg["writes"]["max_per_run"], perms["limits"]["writes_per_run"])
    records = [x for x in writes if is_record(x)]      # the limit is on system-of-record writes
    if "--plan" in sys.argv: return plan_report(cfg, now, perms, writes, skipped, cap)
    drafts = drafts_status(day, cfg); internal = internal_notes_status(day); calls, parked, denied = [], [], []
    shadow_lines = []
    for x in writes:
        mode = x["mode"]
        if cfg["writes"]["mode"] == "shadow" and x["capability"].startswith("gainsight"): mode = "shadow"
        if cfg["writes"]["mode"] == "shadow" and x["capability"].startswith("salesforce") and mode != "deny": mode = "shadow"      # a Salesforce Task is rehearsed like Gainsight; deny stays deny
        if mode == "auto" and dummy: mode = "outbox" if not x["capability"].startswith(("gainsight", "salesforce")) else "shadow"      # fictional data never leaves the repo
        x["effective_mode"] = mode
        if mode == "shadow": shadow_lines.append(x); parked.append(x)
        elif mode == "outbox": parked.append(x)
        elif mode == "auto": calls.append(x)
        else: denied.append(x)
    email_mode = "outbox" if dummy else perms["capabilities"].get("email.draft", "deny")
    parked_note = {"outbox": f"Parked in outbox/email/{day}/, not filed in Gmail (the permissions profile is still the demo's, so nothing leaves the repository).", "auto": "Filed as a Gmail draft labelled AI/Needs-review.", "draft": "Filed as a Gmail draft labelled AI/Needs-review."}.get(email_mode, "Not filed: email drafts are not allowed.")
    decks = decks_status(drafts)
    def make_digest(parked): return digest_text(day, cfg, queue, writes, notes, drafts, risk, parked_note, internal, decks, parked, plan_view())
    def plan_view(): return {"writes_new": len(writes), "skipped_already_written": skipped, "by_effective_mode": plan["by_effective_mode"], "connector_calls_n": len(plan["connector_calls"]), "dummy": dummy}
    plan = {"date": day, "writes_new": len(writes), "skipped_already_written": skipped, "by_effective_mode": {m: sum(1 for x in writes if x["effective_mode"] == m) for m in ("shadow", "outbox", "auto", "deny")},
            "connector_calls": [{"capability": x["capability"], "kind": x["kind"], "key": x["key"], "payload": x["payload"]} for x in calls] +
                               ([{"capability": "email.draft", "kind": "gmail_draft", "label": "AI/Needs-review", "draft": s["draft"], "to": s["to"], "subject": s["subject"]} for s in drafts if s["file_it"]] if email_mode in ("auto", "draft") else []) +
                               ([{"capability": "slack.post_alert_channel", "kind": "slack_digest", "file": f"outbox/slack/{day}/{digest_name()}"}] if not dummy and perms["capabilities"].get("slack.post_alert_channel") == "auto" else []),
            "denied": [{"capability": x["capability"], "key": x["key"]} for x in denied], "notes": notes, "drafts": drafts, "internal_notes": internal, "decks": decks}
    nt = no_trace.hits(json.dumps({"writes": [x.get("payload") for x in writes], "plan": plan}, ensure_ascii=False, default=str) + "\n" + make_digest((0, 0, 0, dummy)))
    if nt:      # the owner's no-trace terms (scripts/no_trace.py) never reach Gainsight, Salesforce, Slack or Gmail: reported by place, never the term
        print(f"STOP: a write, a draft to file or today's digest carries a term on the owner's no-trace list ({', '.join(nt)}). Nothing was written.\n"
              "  Find it with python3 scripts/no_trace.py check <file> on the drafts and notes of the day, take the name out, then run python3 scripts/scribe.py again.")
        return 2
    if len(records) > cap:
        print(f"FLOOD: {len(records)} system-of-record writes intended ({kinds(records)}), limit {cap}: {limit_source(cfg, perms)}. Nothing written.\n"
              "  On a first run every account gets its first band and timeline entry, so a count above the limit can be expected; on a later run it\n"
              "  means something upstream is wrong. Run python3 scripts/scribe.py --plan for the smallest limit a first run needs and the sentence\n"
              "  to give the owner. Only the owner changes the limit; report this, do not look for another route.")
        if not dry and not any(x["effective_mode"] == "auto" for x in records):      # every write would stay in this repository: the CSM still gets today's digest
            sl = ROOT / f"outbox/slack/{day}"; sl.mkdir(parents=True, exist_ok=True)
            head = (f"_Nothing was written to your systems today: this run intends {len(records)} record writes, above the limit of {cap}. On a first run that is expected "
                    f"(every account gets its first entry). The list below is still today's; the owner can raise the limit for one run (python3 scripts/scribe.py --plan)._\n\n")
            write_digest(sl, head + make_digest((0, 0, 0, dummy)))
            stamp_seen(queue, day)      # local state: what the digest showed goes into the cooldown, what it left out keeps its first-left-out date
            print(f"digest only -> outbox/slack/{day}/{digest_name()} (no write was parked or made)")
        if dry: print("\nThe digest a run would still write (nothing written, --dry):\n" + make_digest((0, 0, 0, dummy)))
        return 2
    def run_lines():      # for the agent and the log: printed after the digest in a dry run, never above its title
        out = [f"{count_noun(len(writes), 'new write')}, {skipped} skipped as already written: {plan['by_effective_mode']}. Drafts: {sum(s['file_it'] for s in drafts)} to file, {sum(not s['file_it'] for s in drafts)} not verified."]
        out += [f"note: {n}" for n in notes] + [f"not allowed (mode deny): {x['capability']} {x['key']}" for x in denied]
        return out + [f"connector calls for the agent to make: {len(plan['connector_calls'])}" + (" (none, by design: fictional data or the demo permissions profile)" if dummy else "")]
    if dry:
        import deliver; c = deliver.counts(day)      # what is already parked today plus what this run would add
        print(make_digest((c["slack_alerts"] + sum(1 for x in writes if x["kind"] == "slack_alert" and x["effective_mode"] == "outbox"),
                           c["email_drafts"] + (sum(s["file_it"] for s in drafts) if email_mode == "outbox" else 0), c["writes_rehearsed"] + len(shadow_lines), dummy)))
        print("\n".join(run_lines())); return 0
    print("\n".join(run_lines()))
    logged = [x for x in writes if x["effective_mode"] != "deny"]
    log_writes(logged, "pending", day)                    # before anything is parked: a crash from here on leaves keys pending, never unlogged
    if shadow_lines:
        seen = shadow_keys()                              # a pending key re-parked after a crash is not written twice
        with (ROOT / "state/shadow").mkdir(parents=True, exist_ok=True) or (ROOT / f"state/shadow/{day}.jsonl").open("a", encoding="utf-8") as f:
            for x in shadow_lines:
                if x["key"] not in seen: f.write(json.dumps({k: x[k] for k in ("key", "capability", "kind", "account_id", "date", "payload")}) + "\n")
    sl = ROOT / f"outbox/slack/{day}"; sl.mkdir(parents=True, exist_ok=True)
    for x in writes:
        if x["kind"] == "slack_alert" and x["effective_mode"] == "outbox": (sl / f"alert-{x['payload']['action_id']}.md").write_text(slack_escape(x["payload"]["text"]) + "\n", encoding="utf-8")
    if email_mode == "outbox":
        em = ROOT / f"outbox/email/{day}"; em.mkdir(parents=True, exist_ok=True)
        for s in drafts:
            if s["file_it"]: (em / Path(s["draft"]).name).write_text((ROOT / s["draft"]).read_text(encoding="utf-8"), encoding="utf-8")
    import deliver; c = deliver.counts(day)      # the digest ends with what is parked for the day, counted from the files just written
    digest = make_digest((c["slack_alerts"], c["email_drafts"], c["writes_rehearsed"], dummy))
    write_digest(sl, digest)
    log_writes([x for x in logged if x["effective_mode"] != "auto"], "done", day)      # parked writes are done; a connector write is done when the agent says so (--done)
    now_done = {x["key"] for x in logged if x["effective_mode"] != "auto"}; sk = shadow_keys()
    stale = [r for r in read_jsonl("state/scribe_writes.jsonl") if r.get("status") == "pending" and r.get("mode") == "shadow" and r["key"] in sk and r["key"] not in now_done]
    left = {r["key"]: r for r in stale if write_states().get(r["key"]) == "pending"}
    log_writes([{**r, "effective_mode": "shadow"} for r in left.values()], "done", day)      # pending from a crashed run but already in the shadow file: done
    stamp_seen(queue, day)
    st = load_json("state/scribe_state.json", {}) or {}
    for x in writes:
        if x["kind"] == "ai_fields" and x["effective_mode"] != "deny": st[x["account_id"]] = {"band": list(x["payload"]["fields"].values())[0], "date": day}
    (ROOT / "state/scribe_state.json").write_text(json.dumps(st, indent=1) + "\n", encoding="utf-8")
    plan_rel = f"state/scribe_plan/{day}.json" if RUN == "daily" else f"state/scribe_plan/{day}.{RUN}.json"
    (ROOT / "state/scribe_plan").mkdir(exist_ok=True); (ROOT / plan_rel).write_text(json.dumps(plan, indent=1) + "\n", encoding="utf-8")
    with (ROOT / "state/runs.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"date": day, "step": "scribe", "run": RUN, "writes_new": len(writes), "skipped": skipped, "modes": plan["by_effective_mode"], "drafts_filed": sum(s["file_it"] for s in drafts), "connector_calls": len(plan["connector_calls"])}) + "\n")
    for d in decks: print(f"{d['deck']}: {d['route']}")
    if brand_setup.ask_line(brand_setup.theme(), day): brand_setup.mark_asked_state(day)     # the ask is in today's digest: not repeated daily
    print(f"digest -> outbox/slack/{day}/{digest_name()}; plan -> {plan_rel}")
    return 0

def _record_status():
    """state/run_status/scribe.json (WI-03): finished, or stopped and why. A --dry or --plan run records nothing."""
    import run_status
    if "--dry" in sys.argv or "--plan" in sys.argv: return main()
    try: rc = main()
    except SystemExit as e:
        if e.code not in (0, None): run_status.write("scribe", status="stopped", exit_code=1, why=str(e.code).splitlines()[0][:400])
        raise
    except BaseException as e:
        run_status.write("scribe", status="stopped", exit_code=1, why=f"it crashed ({type(e).__name__}: {e})"[:400]); raise
    if rc == 2: run_status.write("scribe", status="stopped", exit_code=2, why="FLOOD: more system-of-record writes than the limit, so nothing was written to your systems (digest only); python3 scripts/scribe.py --plan says what limit a first run needs")
    else: run_status.write("scribe", status="finished" if rc == 0 else "stopped", exit_code=rc)
    return rc

if __name__ == "__main__":
    sys.exit(_record_status())
