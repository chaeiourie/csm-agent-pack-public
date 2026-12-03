#!/usr/bin/env python3
"""Settle clear-cut candidates by rule and tier the rest, so the analysts read only what needs judgement.

Usage: python3 scripts/presettle.py <risk|adoption|expansion|tickets>             mark today's candidates (after the candidate scripts)
       python3 scripts/presettle.py confirm <kind> <id>                             signal-triage: the script's hint stands
       python3 scripts/presettle.py confirm <kind> <id> <id> ...                    several at once; one write, running counts
       python3 scripts/presettle.py escalate <kind> <id> "<why>"                    signal-triage: needs the standard analyst
       python3 scripts/presettle.py batch <kind> <file.json>                        [{"id": "...", "action": "confirm"}, {"id": "...", "action": "escalate", "why": "..."}]
       python3 scripts/presettle.py merge <risk|adoption|expansion>                 after the analyst: add the settled and triaged rows to signals/<kind>/<day>.jsonl;
                                                                                    first joins any signals/<kind>/<day>.part*.jsonl (parallel batches) into it, refuses a
                                                                                    signal id found in two parts, and moves the part files to state/superseded/<day>/

Settled by script (settled_by "script", decision {...}), where a rule leaves no judgement:
  - a keyword hit whose only speaker is our own staff, outside a transcript: dismissed, mentioned_by_us (never a hit in the CSM's own note: she reports what the customer said)
  - an R-12 brief item the script already marked "Market context only": confirmed, never scored
  - E-01 over licence with fresh telemetry and nothing on record that could explain it: confirmed
  - A-09 fully deployed (activated not above licensed) with no note on the record that bears on it: confirmed, info
  - A-11 core features not in use with no note on the record: confirmed, low
  - a ticket whose subject and first words match exactly one category's keywords: that label ONLY when expansion.auto_label_single_keyword is true (default false:
    every ticket is tiered small, so a model reads its subject and first words and confirms the suggested label or escalates it to the scout)
  - A-14 / A-15 / A-16 (certificate or token expiry, a date fact) with no note on record: confirmed with the script's severity
  - A-01, A-06, A-17 with no note and no overlapping open CTA on record: confirmed with the script's severity
  - R-06 (mirrors one adoption signal): confirmed when that adoption row was settled confirmed by script, else standard
A-09 with activated above licensed is never "fully deployed": it goes to the standard tier ("activated above licensed, check licence count").
A small candidate whose account record carries a note (CSM note, seasonality, a timeline note) or an open CTA with an overlapping reason goes to "standard".
Everyone else gets tier "small" (one evidence record from the telemetry, gainsight, feature usage or linked signals, no transcript, and a script hint: nothing left to judge but whether the
record explains it, or a suggested ticket label) or "standard". Nothing with transcript evidence is ever settled or small.
Audit sample: presettle.audit in config/company.json (pct, default 10; max_per_kind, default 3) picks a few rows a rule settled, from the run date and the
signal id alone (same inputs, same sample; none when pct is 0). A sampled row keeps the rule's decision and is marked audit_of_rule (the rule's name); signal-triage
reads it like any other row and runs  audit agree <kind> <id> ...  (the rule stands) or  audit disagree <kind> <id> "<why>"  (the rule's decision is taken off, the row
goes to the standard analyst with escalated "rule disagreement: <rule>: <why>", and the disagreement is printed and logged in state/presettle_audit/<day>.jsonl).
Usage: python3 scripts/presettle.py audit agree <kind> <id> [<id> ...]  |  audit disagree <kind> <id> "<why>"
signal-triage may only confirm or escalate: this script refuses any other decision from it, and it never dismisses a risk.
"""
import hashlib, json, os, re, sys
from common import ROOT, today, read_jsonl, write_jsonl, accounts, metrics, vocab, company
from common import plural as count_noun

V = vocab()
from cluster_tickets import guess_rules

KINDS = ("risk", "adoption", "expansion", "tickets")
EXPLAINS = re.compile(r"refresh|retir|decommission|true.?up|replac|licen[cs]e|seasonal|overlap|migrat", re.I)

# A small candidate may rest only on these. Calls, tickets, opportunities and the brief need the standard analyst.
SMALL_SOURCES = {"telemetry", "gainsight", "gainsight_timeline", "feature_usage", "timeline", "csm_notes", "cta", "signals/adoption"}
OUTSIDE = re.compile(r"transcript|\bcalls?\b|ticket|opportunit|salesforce|brief", re.I)
ABOVE = f"{V.live_word} above licensed, check licence count"

def has_transcript(c): return any(e.get("source") == "transcript" for e in c.get("evidence") or [])

def has_csm_note(c):
    """Evidence from a note by our side (the CSM's note, or a CRM note): it reports what the customer said or did. A reader always looks; no rule settles or dismisses it."""
    return any(e.get("source") in ("csm_note", "crm_note") for e in c.get("evidence") or [])      # a note by our side about the customer: never settled by rule

def note_on_record(acc, m):
    """Anything a person wrote that could explain a structured trigger. Its presence means a reader is needed."""
    tl = " ".join(f"{t.get('subject', '')} {t.get('notes', '')}" for t in acc.get("timeline") or [])
    return bool((acc.get("csm_notes") or "").strip() or acc.get("csm_reported") or acc.get("csm_reported_held") or m.get("seasonality_note") or (acc.get("gainsight") or {}).get("seasonality") or EXPLAINS.search(tl))

ADOPTION_LIKE = {"A-01", "A-02", "A-03", "A-04", "A-05", "A-06", "A-09", "A-10", "A-11", "A-13"}   # a "Low Adoption" CTA overlaps these, not a token expiry or a training gap
DATE_FACTS = {"A-14", "A-15", "A-16"}          # a certificate or token expiry date is a fact; only a note on record can change what it means
RULE_CONFIRMED = {"A-01", "A-06", "A-17"}     # confirmed unchanged in two separate live runs, when nothing on record bears on them

def cta_overlaps(acc, c):
    """An open CTA whose reason bears on this candidate: a shared word with the summary or play, or an adoption reason on an adoption trigger."""
    words = set(re.findall(r"[a-z]{4,}", f"{c.get('summary', '')} {c.get('recommended_play') or ''}".lower()))
    for t in acc.get("open_ctas") or []:
        r = (t.get("reason") or "").lower()
        if (words & set(re.findall(r"[a-z]{4,}", r))) or ("adoption" in r and c.get("trigger_id") in ADOPTION_LIKE): return True
    return False

def bears_on(acc, m, c):
    """Anything on the account record that may bear on a candidate: a note a person wrote, or an open CTA with an overlapping reason."""
    return note_on_record(acc, m) or cta_overlaps(acc, c)

def over_licence(m):
    return m.get("activated") is not None and m.get("licensed") is not None and m["activated"] > m["licensed"]

def outside(c):
    """True when the evidence or the uncertainty leans on a source the triage reader may not open."""
    return any(e.get("source") not in SMALL_SOURCES for e in c.get("evidence") or []) or bool(OUTSIDE.search(c.get("uncertainty") or ""))

def settle(kind, c, accs, adopt=None):
    """The decision a rule makes, or None when judgement is needed."""
    return settle_rule(kind, c, accs, adopt)[1]

def settle_rule(kind, c, accs, adopt=None):
    """(rule name, decision) for the rule that settles the candidate, or (None, None) when judgement is needed."""
    d = _settle(kind, c, accs, adopt)
    if d is None: return None, None
    tid, own = c["trigger_id"], bool(c.get("speakers") == ["us"] and c.get("context_class_hint") == "mentioned_by_us")
    if kind == "adoption" and tid in ("A-09", "A-11"): rule = f"{tid} {'fully deployed' if tid == 'A-09' else 'core features not in use'}"
    elif kind == "adoption": rule = f"{tid} {'date fact' if tid in DATE_FACTS else 'no note or open CTA on record'}"
    elif kind == "risk" and tid == "R-06": rule = "R-06 mirrors a script-confirmed adoption signal"
    elif kind == "risk" and own: rule = "mentioned_by_us"
    elif kind == "risk": rule = f"{tid} market context only"
    else: rule = f"{tid} over licence, fresh telemetry, nothing on record"
    return rule, d

def _settle(kind, c, accs, adopt=None):
    if has_transcript(c) or has_csm_note(c): return None
    tid = c["trigger_id"]
    if kind == "adoption" and tid in ("A-09", "A-11") and not c.get("needs_judgement") and not outside(c):
        aid = c["account_id"]; m = metrics(aid)
        if aid in accs and not over_licence(m) and not note_on_record(accs[aid], m):
            return {"status": "confirmed", "severity": "info" if tid == "A-09" else "low"}
    if kind == "adoption" and (tid in DATE_FACTS or tid in RULE_CONFIRMED) and not c.get("needs_judgement") and not outside(c) and len(c.get("evidence") or []) == 1:
        aid = c["account_id"]
        if aid in accs and not (note_on_record(accs[aid], metrics(aid)) if tid in DATE_FACTS else bears_on(accs[aid], metrics(aid), c)):
            return {"status": "confirmed", "severity": c["severity"]}
    if kind == "risk" and tid == "R-06" and c.get("related") and len(c["related"]) == 1 and [e.get("source") for e in c.get("evidence") or []] == ["signals/adoption"]:
        a = (adopt or {}).get(c["related"][0])
        if a and a.get("settled_by") == "script" and a["decision"]["status"] == "confirmed": return {"status": "confirmed", "severity": c["severity"]}
        return None
    if kind == "risk" and c.get("speakers") == ["us"] and c.get("context_class_hint") == "mentioned_by_us":
        return {"status": "dismissed", "severity": c["severity"], "context_class": "mentioned_by_us",
                "judgement_reason": f"mentioned_by_us: the only speaker in {c['evidence'][0].get('source')} {c['evidence'][0].get('record_id')} is our own staff. Settled by script."}
    if kind == "risk" and tid == "R-12" and c["severity"] == "info" and c["summary"].startswith("Market context only") and not c.get("needs_judgement"):
        return {"status": "confirmed", "severity": "info"}
    if kind == "expansion" and tid == "E-01" and c.get("data_freshness_ok") and c.get("needs_judgement") == ["known_reason_check"]:
        aid = c["account_id"]; m = metrics(aid)
        if m.get("telemetry_stale") is False and aid in accs and not note_on_record(accs[aid], m): return {"status": "confirmed", "severity": c["severity"]}
    return None

def tier(c, acc=None, m=None):
    if has_csm_note(c): return "standard"                                         # the CSM's report about the customer: never small, never settled
    if c.get("trigger_id") == "R-06" and c.get("related"): return "standard"     # follows its adoption row; if that was not settled, the risk analyst reads it
    if acc is not None and bears_on(acc, m or {}, c): return "standard"          # something on the record may bear on it: one pass by the standard analyst
    small = len(c.get("evidence") or []) == 1 and not has_transcript(c) and not c.get("needs_judgement") and not outside(c)
    return "small" if small else "standard"

def auto_label_tickets():
    """False by default: a keyword match is a suggestion, and a model reads every ticket (signal-triage confirms it or escalates to the scout).
    expansion.auto_label_single_keyword true brings back the old rule: a ticket matching exactly one category's words takes that label unread."""
    return bool(((company() or {}).get("expansion") or {}).get("auto_label_single_keyword", False))

def ticket_cats(v): return sorted({cat for cat, pat in guess_rules() if any(re.search(pat, (v.get(f) or "").lower()) for f in ("subject", "first_words"))})

def paths(kind, day):
    return ROOT / (f"signals/expansion/{day}.ticket_labels.json" if kind == "tickets" else f"signals/{kind}/{day}.candidates.jsonl")

def load(kind, day):
    p = paths(kind, day)
    if not p.is_file(): raise SystemExit(f"STOP: {p.relative_to(ROOT)} is missing. Run the candidate script first.")
    return json.loads(p.read_text(encoding="utf-8")) if kind == "tickets" else read_jsonl(p)

def save(kind, day, rows):
    """Write to a temp file in the same folder, then rename: a reader never sees half a file."""
    p = paths(kind, day); tmp = p.with_name(p.name + f".tmp{os.getpid()}")
    tmp.write_text(json.dumps(rows, indent=1) + "\n" if kind == "tickets" else "".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    os.replace(tmp, p)

AUDIT_DEFAULT = {"pct": 10, "max_per_kind": 3}
AUDIT_KEYS = ("audit_of_rule", "audit_status")

def audit_settings():
    """(pct, max_per_kind) from presettle.audit; a missing or malformed value takes the default, pct is held to 0..100."""
    a = (((company() or {}).get("presettle") or {}).get("audit"))
    a = a if isinstance(a, dict) else {}
    def num(k):
        v = a.get(k, AUDIT_DEFAULT[k])
        return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else AUDIT_DEFAULT[k]
    return min(num("pct"), 100), num("max_per_kind")

def audit_pick(day, kind, ids, pct, cap):
    """The ids to audit: the same run date, kind and ids always give the same ones (a hash, no clock, no random); none when pct or cap is 0.
    An id is in the pool when its hash falls in the lowest pct of 100; the cap keeps the lowest hashes."""
    if pct <= 0 or cap <= 0: return []
    key = {i: int(hashlib.sha256(f"{day}|{kind}|{i}".encode()).hexdigest(), 16) for i in ids}
    return sorted((i for i in ids if key[i] % 100 < pct), key=lambda i: (key[i], i))[:cap]

def mark(kind, day):
    rows = load(kind, day); accs = accounts()
    adopt = {r["signal_id"]: r for r in read_jsonl(paths("adoption", day))} if kind == "risk" and paths("adoption", day).is_file() else {}
    n = {"script": 0, "small": 0, "standard": 0}
    if kind == "tickets":
        for v in rows.values():
            if v.get("label_source") == "agent": continue                        # a label a reader already set is never overwritten
            cats = ticket_cats(v)
            if len(cats) == 1 and auto_label_tickets(): v.update(label=cats[0], label_source="script", settled_by="script"); v.pop("tier", None); n["script"] += 1
            else: v["tier"] = "small"; v.pop("settled_by", None); n["small"] += 1   # one record, no transcript, a suggested label
    else:
        for c in rows:
            for k in ("settled_by", "decision", "tier") + AUDIT_KEYS: c.pop(k, None)
            rule, d = settle_rule(kind, c, accs, adopt); c["_rule"] = rule
            if kind == "adoption" and c["trigger_id"] == "A-09" and over_licence(metrics(c["account_id"])):
                c.setdefault("summary_before_presettle", c["summary"]); c["summary"] = f"{V.Live_noun} is {c['evidence'][0]['quote'].split('(')[-1].split(')')[0]} of licensed: {ABOVE}."; c["tier"] = "standard"; n["standard"] += 1
            elif d: c.update(settled_by="script", decision=d); n["script"] += 1
            else: c["tier"] = tier(c, accs.get(c.get("account_id")), metrics(c["account_id"]) if c.get("account_id") in accs else {}); n[c["tier"]] += 1
    audited = []
    if kind != "tickets":
        pct, cap = audit_settings()
        settled = {c["signal_id"]: c for c in rows if c.get("settled_by") == "script"}
        for i in audit_pick(day, kind, sorted(settled), pct, cap): settled[i].update(audit_of_rule=settled[i]["_rule"], audit_status="pending"); audited.append(i)
        for c in rows: c.pop("_rule", None)
    save(kind, day, rows)
    print(f"{kind}: {n['script']} settled by script, {n['small']} small (signal-triage), {n['standard']} standard -> {paths(kind, day).relative_to(ROOT)}")
    if audited: print(f"{kind}: {count_noun(len(audited), 'rule-settled row')} sampled for signal-triage (audit_of_rule): {', '.join(audited)}")

def triage(items, kind, day):
    """items: [(action, id, why)]. All applied to one read and written once; running counts printed."""
    rows = load(kind, day); done = {"confirm": 0, "escalate": 0}
    for action, rid, why in items:
        c = rows.get(rid) if kind == "tickets" else next((x for x in rows if x["signal_id"] == rid), None)
        if c is None: raise SystemExit(f"STOP: {rid} is not among today's {kind} candidates.")
        if c.get("tier") != "small": raise SystemExit(f"STOP: {rid} is not tiered small; signal-triage may only act on small ones.")
        if action == "escalate":
            if not why: raise SystemExit("STOP: say why you escalate.")
            c.update(tier="standard", escalated=why)
        elif kind == "tickets": c.update(label=c["suggested"], label_source="agent", labelled_by="signal-triage"); c.pop("tier")
        else: c["decision"] = {"status": "confirmed", "severity": c["severity"], "by": "signal-triage"}
        done[action] += 1; print(f"{action}: {kind} {rid}")
    save(kind, day, rows)
    vals = list(rows.values()) if kind == "tickets" else rows
    conf = sum(1 for c in vals if (c.get("decision") or {}).get("by") == "signal-triage" or c.get("labelled_by") == "signal-triage")
    print(f"{kind}: {conf} confirmed, {sum(1 for c in vals if c.get('escalated'))} escalated, {sum(1 for c in vals if c.get('tier') == 'small' and not c.get('decision') and not c.get('label_source'))} small remaining"
          f" (this call: {done['confirm']} confirmed, {done['escalate']} escalated)")

def audit(action, kind, ids, why, day):
    """signal-triage's answer on sampled rows. agree: the rule's decision stands. disagree: the rule's decision comes off, the row is tiered standard for the
    analyst with escalated "rule disagreement: <rule>: <why>", and the disagreement is printed and logged. Nothing else in the file changes."""
    if kind not in KINDS[:3]: raise SystemExit("STOP: an audit covers risk, adoption and expansion rows.")
    if action == "disagree" and not why: raise SystemExit("STOP: say why the rule's decision is wrong for this record.")
    rows = load(kind, day); log = []
    for rid in ids:
        c = next((x for x in rows if x["signal_id"] == rid), None)
        if c is None: raise SystemExit(f"STOP: {rid} is not among today's {kind} candidates.")
        if not c.get("audit_of_rule"): raise SystemExit(f"STOP: {rid} was not sampled for audit (no audit_of_rule).")
        if c.get("audit_status") != "pending": raise SystemExit(f"STOP: {rid} has already been audited ({c.get('audit_status')}).")
    for rid in ids:
        c = next(x for x in rows if x["signal_id"] == rid); rule = c["audit_of_rule"]
        if action == "agree": c["audit_status"] = "agreed"; print(f"audit agree: {kind} {rid}: the rule stands ({rule})")
        else:
            was = c.pop("decision", None); c.pop("settled_by", None)
            c.update(audit_status="disagreed", tier="standard", escalated=f"rule disagreement: {rule}: {why}", rule_decision=was)
            print(f"rule disagreement: {kind} {rid}: rule \"{rule}\" decided {(was or {}).get('status')}/{(was or {}).get('severity')}; signal-triage says: {why}. Sent to the standard analyst.")
        log.append({"day": day, "kind": kind, "signal_id": rid, "rule": rule, "outcome": action + "d" if action == "agree" else "disagreed", "why": why if action == "disagree" else ""})
    save(kind, day, rows)
    d = ROOT / "state/presettle_audit"; d.mkdir(parents=True, exist_ok=True)
    with open(d / f"{day}.jsonl", "a", encoding="utf-8") as f: f.write("".join(json.dumps(r) + "\n" for r in log))
    pend = sum(1 for c in rows if c.get("audit_status") == "pending")
    print(f"{kind}: {sum(1 for c in rows if c.get('audit_status') == 'agreed')} audit rows agreed, {count_noun(sum(1 for c in rows if c.get('audit_status') == 'disagreed'), 'rule disagreement')}, {pend} still to audit")

def join_parts(kind, day, have):
    """Rows of signals/<kind>/<day>.part*.jsonl (parallel analyst batches, one file each), after refusing a signal id that is in two files.
    The part files move to state/superseded/<day>/ once the caller has the rows; the day file itself is written by merge."""
    files = sorted((ROOT / f"signals/{kind}").glob(f"{day}.part*.jsonl")); seen = {r["signal_id"]: "the day file" for r in have}; rows = []
    for f in files:
        for r in read_jsonl(f):
            if r["signal_id"] in seen: raise SystemExit(f"STOP: {r['signal_id']} is in both {seen[r['signal_id']]} and {f.name}. Each analyst writes only its own batch: fix the part files and run merge again. Nothing was changed.")
            seen[r["signal_id"]] = f.name; rows.append(r)
    PART_MOVE.extend(files)
    return rows

PART_MOVE = []

def move_parts(day):
    dest = ROOT / "state/superseded" / day; dest.mkdir(parents=True, exist_ok=True)
    for f in PART_MOVE:
        t = dest / f.name; n = 1
        while t.exists(): t = dest / f"{f.stem}-{n}{f.suffix}"; n += 1
        f.replace(t); print(f"Moved {f.relative_to(ROOT)} aside to {t.relative_to(ROOT)}: its rows are in the day file.")
    PART_MOVE.clear()

def merge(kind, day):
    """Final file = the analyst's rows + every settled or triaged candidate the analyst did not write, linked back to any analyst row
    that lists it in "related". Anything undecided is listed."""
    fin = ROOT / f"signals/{kind}/{day}.jsonl"; have = read_jsonl(fin); parts = join_parts(kind, day, have)
    have += parts; ids = {r["signal_id"] for r in have}; added, missing = [], []
    refiled = {r["from_candidate"] for r in have if r.get("from_candidate")}      # a note-review candidate the analyst re-filed under another trigger: decided
    for c in load(kind, day):
        if c["signal_id"] in ids or c["signal_id"] in refiled: continue
        d = c.get("decision")
        if not d: missing.append(c["signal_id"]); continue
        if d.get("by") == "signal-triage" and d["status"] != "confirmed": raise SystemExit(f"STOP: {c['signal_id']}: signal-triage may only confirm.")
        row = {k: v for k, v in c.items() if k not in ("decision", "tier")}
        row.update({k: v for k, v in d.items() if k != "by"}, status=d["status"]); row["settled_by"] = c.get("settled_by") or d.get("by")
        back = [r["signal_id"] for r in have if c["signal_id"] in (r.get("related") or [])]   # the analyst linked its row to this one: link back
        if back: row["related"] = sorted(set(row.get("related") or []) | set(back))
        added.append(row)
    write_jsonl(fin, have + added); move_parts(day)
    every = ids | {c["signal_id"] for c in added}
    for k in KINDS[:3]:                                     # a related id may live in another kind's file, final or candidates
        for suffix in (".jsonl", ".candidates.jsonl"):
            q = ROOT / f"signals/{k}/{day}{suffix}"
            if k != kind or suffix != ".jsonl":
                if q.is_file(): every |= {r["signal_id"] for r in read_jsonl(q)}
    for r in have + added:
        bad = [x for x in r.get("related") or [] if x not in every]
        if bad: print(f"WARNING: {r['signal_id']} lists related ids found in no adoption, risk or expansion file for {day}: {', '.join(bad)}")
    unaudited = [c["signal_id"] for c in load(kind, day) if c.get("audit_status") == "pending"]
    if unaudited: print(f"audit: {count_noun(len(unaudited), 'sampled row')} {'was' if len(unaudited) == 1 else 'were'} not audited by signal-triage (the rule's decision stands, unread): {', '.join(unaudited)}")
    print(f"{kind}: {len(have)} from the analyst + {len(added)} settled or triaged -> {fin.relative_to(ROOT)}")
    import run_status      # WI-03: the day file is marked incomplete, so scoring and /today never read it as the whole review
    run_status.write(f"merge_{kind}", complete=not missing, undecided=missing, day_file=str(fin.relative_to(ROOT)))
    if missing:
        print(f"undecided (the analyst has not written them): {', '.join(missing)}")
        print(f"STOP: {kind} review incomplete: {len(missing)} rows have no decision. An analyst batch is missing (an agent crashed or was skipped). "
              f"The day file holds only what was decided and is marked incomplete (state/run_status/merge_{kind}.json)"
              + ("; compute_risk.py score carries those rows at the script's own reading, never drops them" if kind == "risk" else "")
              + f". Write the missing batch (signals/{kind}/{day}.part<name>.jsonl) and run python3 scripts/presettle.py merge {kind} again.")
        return 1
    return 0

def undecided(kind, day):
    """Candidates of the day that no analyst row, re-filed row or rule decision covers: the rows merge lists as undecided. Reads only."""
    fin = ROOT / f"signals/{kind}/{day}.jsonl"; cand = paths(kind, day)
    if not cand.is_file() or not fin.is_file(): return []
    have = read_jsonl(fin); ids = {r["signal_id"] for r in have}; refiled = {r["from_candidate"] for r in have if r.get("from_candidate")}
    return [c for c in read_jsonl(cand) if c["signal_id"] not in ids and c["signal_id"] not in refiled and not c.get("decision")]

if __name__ == "__main__":
    __import__("common").stop_if_killed()      # the shared kill-switch check (WI-15)
    a = sys.argv[1:]; day = today().isoformat()
    if a[:1] == ["confirm"] and len(a) >= 3 and a[1] in KINDS: triage([("confirm", i, "") for i in a[2:]], a[1], day)
    elif a[:1] == ["escalate"] and len(a) >= 3 and a[1] in KINDS: triage([("escalate", a[2], " ".join(a[3:]))], a[1], day)
    elif a[:1] == ["batch"] and len(a) == 3 and a[1] in KINDS:
        try: items = json.loads(open(a[2], encoding="utf-8").read()); todo = [(x["action"], x["id"], x.get("why", "")) for x in items]
        except (OSError, ValueError, KeyError, TypeError): sys.exit("STOP: the batch file must be a JSON list of {id, action, why}.")
        if any(t[0] not in ("confirm", "escalate") for t in todo): sys.exit("STOP: action must be confirm or escalate.")
        triage(todo, a[1], day)
    elif a[:1] == ["audit"] and len(a) >= 4 and a[1] in ("agree", "disagree"):
        audit(a[1], a[2], a[3:] if a[1] == "agree" else a[3:4], " ".join(a[4:]) if a[1] == "disagree" else "", day)
    elif a[:1] == ["merge"] and len(a) == 2 and a[1] in KINDS[:3]: sys.exit(merge(a[1], day))
    elif len(a) == 1 and a[0] in KINDS: mark(a[0], day)
    else: sys.exit(__doc__)
