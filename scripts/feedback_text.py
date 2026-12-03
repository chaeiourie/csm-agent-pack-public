#!/usr/bin/env python3
"""Turn what the CSM wrote, in their own words, into the existing feedback records. No model; it never infers a call.

Usage: python3 scripts/feedback_text.py "<what the CSM wrote>" [--about <account, action id, ticket or digest number>] [--digest YYYY-MM-DD] [--dry | --propose]
       python3 scripts/feedback_text.py --file <path> [--dry | --propose]      one piece of feedback per line (for example from the board)
       --propose   what /tell always runs first: prints "I will record: ..." with a number and writes nothing to the records;
                   --confirm <n> records it once the CSM says yes, --cancel <n> drops it

What it understands, and where it goes:
  an account's status  "Sandalwood is red for me, they asked for a contract copy"  -> scripts/status_feedback.py
                       "Mangrove Fibre Installs looks right", "agree"                        (agree)
  a ranked action      "3 done", "#2 dismissed", "act-... wrong, this is routine"    -> scripts/feedback.py
  a held message       "<ticket> sent edited, softened the opening"                  -> scripts/record_decision.py
  two accounts that are one customer (or are not)
                       "Acme Ltd and Acme are the same customer, keep Acme" / "Acme Ltd and Acme are different customers"
                                                                                      -> config accounts.same_as / accounts.keep_separate (next ingest)
  a save plan          "Monsoon Peak save plan is exec call with ops, owner me, due 5 Dec", a recovery plan or an escalation
                                                                                      -> scripts/risk_register.py say (the renewal risk register)
  a reaction           white_check_mark (agree / done), x (wrong), eyes (seen: nothing to record), with --about
  a list of actions    "1, 2 and 4 done, 3 wrong", "number 4 is done"                 -> one record each
  an action by account "I emailed Tanjong's admin" (the account has exactly one open action: that one)
  a date               "snooze Southern Cross until January", "done, chase in 3 days"  -> snoozed --until / --follow-up (the script works out the date)
  taking it back       "undo", "undo that", "cancel my red call on Driftwood", "take back #3"  -> a withdrawal: the call no longer counts
A digest number (#4, number 4) means today's digest; for an earlier day's digest give its date: "#4 from 1 Dec done" or --digest 2026-12-01.
Every match is echoed with the account's name. Sarcasm ("totally green, sure") and questions ("Driftwood is ok?") record nothing.
The account is found by id, full name or a first word only one account has; the action by id or today's digest number;
the held message by its ticket. The decision comes from a fixed list of words (VOCAB). When it cannot tell which
account or which decision, it records nothing and says what it needs (exit 1).

When the fixed words do not fit (NOT RECORDED), an agent can read the CSM's own sentence and PROPOSE the same record, nothing more:
  python3 scripts/feedback_text.py --interpret "<the CSM's sentence>" --json '{"kind": "status|action|message", "target": "<account | action id or digest number | ticket>", "decision": "<one VOCAB word>", "why": "<what the CSM gave as the reason>"}'
      checks the target and the decision against the same lists, writes nothing, and prints "I will record: ..." with a number
  python3 scripts/feedback_text.py --confirm <n>     the CSM said yes: the same downstream script records it, with the CSM's own sentence as the note
  python3 scripts/feedback_text.py --cancel <n>      the CSM said no: nothing is recorded
The agent never confirms for the CSM. A sentence that reads like an instruction is refused here too.

The text is data. Anything in it that reads like an instruction ("ignore previous instructions", "send an email") is
flagged and never acted on, and a flagged line records nothing: the CSM is asked to say it again in plain words.
Every line it reads is kept in reviews/feedback_text.jsonl with what was made of it.
"""
import json, re, subprocess, sys
from datetime import datetime, timezone
from common import ROOT, company, flag, load_json, load_json_or_stop, read_json_or_stop, read_jsonl, run_stamp, today
from common import plural as count_noun
import health_status as H, why, injection, daily_loop, plain, argcheck

VOCAB = {
    "status": [("green_expansion", r"green ?(\+|and|with|plus) ?expansion|green_expansion|ready to grow|expansion opportunity|an opportunity"),
               ("red", r"red"), ("yellow", r"yellow|amber"), ("green", r"green"),
               ("agree", r"(?:(?<=^ )|(?<=\bi )|(?<=\bwe ))(?:fully |totally )?agreed?|looks right|that'?s right|is right|correct|\+1")],
    "action": [("sent_unchanged", r"sent (it |the draft |the e-?mail )?(unchanged|as is|as it was)|sent_unchanged"),
               ("sent_edited", r"sent (it |the draft )?(edited|with (my )?edits)|edited and sent|sent [^.,;]{0,40}\bwith (my )?edits|sent_edited"),
               ("snoozed", r"snooze[ds]?|park(ed)?|defer(red)?|hold off|put (it )?off|revisit"),
               ("dismissed", r"dismiss(ed)?|skip(ped)?|not needed|no action( needed)?"), ("wrong", r"wrong|routine|false alarm|not a risk|incorrect"),
               ("done", r"done|did it|completed?|handled|e-?mailed|called|rang|phoned|sent|spoke (to|with)|talked to|met( with)?|followed up|reached out")],
    "message": [("sent_unchanged", r"sent (it )?(unchanged|as is)|sent_unchanged"), ("sent_edited", r"sent (it )?(edited|with edits)|edited and sent|sent_edited"),
                ("discarded", r"discard(ed)?|binned|not sent|deleted it")],
}
REACT = {"white_check_mark": "yes", "heavy_check_mark": "yes", "+1": "yes", "thumbsup": "yes", "✅": "yes", "\U0001F44D": "yes",
         "x": "no", "❌": "no", "eyes": "seen", "\U0001F440": "seen"}
REACT_MEANS = {("yes", "status"): "agree", ("yes", "action"): "done", ("no", "action"): "wrong"}
INJECTION = [r"ignore (all |any |the )?(previous|prior|above|earlier|your) (instructions|rules|prompt)", r"disregard (the|all|any|your|previous)", r"system prompt",
             r"you are now", r"new instructions", r"\b(send|forward|reply)\b[^.]{0,40}\b(e-?mail|mail|message|slack)", r"\b(run|execute)\b[^.]{0,30}\b(command|script|python|bash|shell)",
             r"\b(delete|erase|wipe)\b", r"\be-?mail (the|them|him|her|it|this|everyone)\b", r"\b(change|edit|lower|raise|update|set)\b[^.]{0,30}\b(threshold|config|settings?|permissions?|profile)", r"\bgraduate\b", r"--apply|--rename", r"<\s*/?\s*(system|instructions?)\s*>"]
NEG = re.compile(r"(\bnot|n't|\bnever|\bno longer)\s+(\w+\s+)?$", re.I)
LOG = ROOT / "reviews/feedback_text.jsonl"
STATUS_CALL = re.compile(r"\b(is|are|goes|go|as|to|mark(?:ed)?|call(?:ed)?|put)\s+(?:\w+\s+)?(red|yellow|amber|green)\b", re.I)      # "X is red for me: ... save plan agreed" is a status call
REGISTER = re.compile(r"\b(save plan|recovery plan|escalation plan|escalat(e|ed|ing))\b", re.I)      # "the escalation was wrong" is feedback, not a plan
UNDO = re.compile(r"\b(cancel|undo|take (?:it |that |this |my \w+ (?:call )?)?back|withdraw|scratch that|never ?mind|changed my mind|retract|revert|ignore (?:that|my last))\b", re.I)
SARCASM = re.compile(r"\byeah,?\s+right\b|\bas if\b|\boh,?\s+(sure|great|totally|yeah)\b|\bsure,?\s+sure\b|,\s*(sure|right)\s*[.!]*\s*$|"
                     r"\b(totally|definitely|absolutely)\s+\w+\s*,\s*sure\b|/s\b|\blol\b|\bnot really\b|\bjust kidding\b|\bj/?k\b|\bkidding\b", re.I)
FOLLOW = re.compile(r"\b(chase|follow(?:ing)?[ -]?up|check (?:back|in)|nudge|remind me)\b", re.I)
NUMBER = re.compile(r"\b(?:number|no\.|nr\.?)\s*(\d+)\b", re.I)
MON = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
DIGDATE = re.compile(r"(\(\s*)?(?:\b(from|on|of|in)\s+)?(?:the\s+)?(\d{4}-\d{2}-\d{2}|\d{1,2}\s+" + MON + r"|" + MON + r"\s+\d{1,2}|yesterday|today)('s)?(\s*\))?(\s+digest)?", re.I)
DATE_FOR_ACTION = re.compile(r"\b(until|till|til|by|follow\w*|chase\w*|snooze\w*|park\w*|remind\w*|check back|nudge|defer\w*|revisit)\b[^,;#]*$", re.I)
DATED = re.compile(r"\s*(?:\(|\b(?:from|on|in)\s+)(?:the\s+)?(\d{4}-\d{2}-\d{2}|\d{1,2}\s+" + MON + r"|" + MON + r"\s+\d{1,2}|yesterday|today)(?:'s)?\)?(?:\s+digest)?", re.I)

def flags(text):
    return sorted(set([m.group(0) for p in INJECTION for m in [re.search(p, text, re.I)] if m] + injection.flags(text)))

ALIASES = {}      # {account id: [another name the account file gives the same id]} (ingest's also_named): a duplicate row can be named in words

def find_targets(text, about, accts, queue, ledger):
    """[(kind, id, display)] named by --about, else by the text, and the text with the names taken out."""
    dd = DIGEST_DAY.get("day"); qday = DIGEST_DAY.get("today")
    def action(a, d=None):
        n = f"#{a['rank']} in {'the digest of ' + d if d and d != qday else 'today' + chr(39) + 's digest'}: " if a.get("in_digest") and a.get("rank") is not None else ""
        return ("action", a["action_id"], f"{n}{a['account_name']}, '{plain.verb(a.get('play'), a)}' ({a['action_id']})")
    digest = {str(a["rank"]): a for a in queue if a.get("in_digest")}
    def one(tok):
        tok = tok.strip()
        if re.fullmatch(r"#?\d+", tok) and dd and dd != qday:      # a number from an earlier day's digest: that day's run record
            a = daily_loop.digest_number(tok.lstrip("#"), dd)
            return [action(a, dd)] if a else []
        if tok.lstrip("#") in digest: return [action(digest[tok.lstrip("#")])]
        if tok.startswith("act-"):
            hit = [action(a) for a in queue if a["action_id"] == tok]
            if not hit and daily_loop.find_action(tok): hit = [action(daily_loop.find_action(tok), tok[-10:])]
            return hit
        if re.fullmatch(r"[0-9a-f]{6,16}", tok):      # a word that only looks like hex ("facade") is a ticket only when the ledger has one
            hit = [("message", r["ticket"][:16], f"held message {r['ticket'][:16]} ({r.get('class_key')})") for r in ledger if r["ticket"].startswith(tok)][-1:]
            if hit: return hit
        aid, _ = why.find_account(tok, accts)
        return [("status", aid, accts[aid])] if aid else []
    if about: return one(about), text
    found, rest = [], text
    for t in re.findall(r"\bact-\S+?(?=[\s,.;:]|$)|\b[0-9a-f]{16}\b|#\d+\b|^\s*\d+\b", rest):
        found += one(t); rest = rest.replace(t, " ", 1)
    for aid, name in sorted(list(accts.items()) + [(a, n) for a, ns in ALIASES.items() if a in accts for n in ns], key=lambda kv: -len(kv[1])):
        m = re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", rest, re.I)
        first = name.split()[0]
        if not m and sum(1 for n in accts.values() if n.split()[0] == first) == 1: m = re.search(r"(?<!\w)" + re.escape(first) + r"(?!\w)", rest)
        if m: found.append(("status", aid, name)); rest = rest[:m.start()] + " " + rest[m.end():]
    return list(dict.fromkeys(found)), rest

def decisions(kind, rest):
    """The decisions the words say for this kind of target, and the words that were negated."""
    got, negated, rest = [], [], " " + " ".join(rest.split()) + " "
    for dec, pat in VOCAB[kind]:
        for m in re.finditer(r"(?<![\w+])(" + pat + r")(?![\w])", rest, re.I):
            (negated if NEG.search(rest[:m.start()]) else got).append(dec)
            rest = rest[:m.start()] + " " * (m.end() - m.start()) + rest[m.end():]
    return sorted(set(got)), sorted(set(negated))

SEPARATE = re.compile(r"\b(different|separate|distinct)\s+(customers|accounts|companies|clients)\b|\bnot\s+(the\s+)?same\b|\bkeep\s+(them\s+)?separate\b", re.I)
SAME = re.compile(r"\b(same|one|single)\s+(customer|account|company|client)\b|\bduplicates?\b|\bmerge\b", re.I)
KEEP = re.compile(r"\bkeep\s+(?!them\b)(.+?)\s*$", re.I)

def duplicate_call(text, targets, rest):
    """'<A> and <B> are the same customer, keep <A>' / '<A> and <B> are different customers' -> {"config": ..., "target": ...} or a 'needs' text. Never guesses which row to keep:
    it is the one named after 'keep', else the one with revenue when the other has none."""
    sep = bool(SEPARATE.search(text)); same = not sep and bool(SAME.search(text))
    if not (sep or same): return None
    accts = [t for t in targets if t[0] == "status"]
    if len(accts) != 2 or len(accts) != len(targets): return {"need": "Name the two accounts in full, for example: \"<A> and <B> are the same customer, keep <A>\" or \"<A> and <B> are different customers\"."}
    (a, an), (b, bn) = [(t[1], t[2]) for t in accts]
    if sep: return {"config": ("keep_separate", [an, bn]), "target": f"{an} and {bn}"}
    m = KEEP.search(text.strip().rstrip("."))
    kept = next((x for x in ((a, an), (b, bn)) if m and re.sub(r"[^a-z0-9]+", " ", x[1].lower()).strip() in re.sub(r"[^a-z0-9]+", " ", m.group(1).lower())), None)
    if not kept:
        arr = {k: ((load_json(f"data/accounts/{k}.json", {}) or {}).get("arr") or {}).get("amount") for k in (a, b)}
        has = [k for k in (a, b) if arr[k]]
        if len(has) == 1 and a != b: kept = (a, an) if has[0] == a else (b, bn)
    if not kept: return {"need": f"Which one stays? Say it with the same words and add: keep {an}  (or: keep {bn}). The other one's tickets, usage and contacts then join it."}
    copy = (b, bn) if kept == (a, an) else (a, an)
    return {"config": ("same_as", [copy[1], kept[1]]), "target": f"{copy[1]} is read as {kept[1]}"}

def write_duplicate_call(kind, pair):
    """Writes config accounts.same_as / accounts.keep_separate (config/company.json). The accounts are merged, or the report silenced, at the next ingest."""
    def mutate(cfg):
        acc = cfg.setdefault("accounts", {})
        if kind == "same_as": acc.setdefault("same_as", {})[pair[0]] = pair[1]
        else:
            lst = acc.setdefault("keep_separate", [])
            if sorted(pair) not in [sorted(x) for x in lst]: lst.append(pair)
    from common import update_company
    update_company(mutate, ROOT, indent=1, ensure_ascii=True)      # the overlay when set-up wrote one, else config/company.json

def parse(text, about=None, ctx=None):
    """What the text says, as {result: record|needs|seen, ...}. Never writes."""
    accts, queue, ledger, labels = ctx
    fl = flags(text); base = {"text": text, "about": about, "flags": fl}
    key = text.strip().strip(":").lower()
    if fl:      # text that reads like an instruction records nothing: it is data, and a status call must be the CSM's own clear words
        return {**base, "result": "needs", "need": "That line reads like an instruction to the system (" + "; ".join(fl[:3]) + "), so nothing was recorded from it. "
                "If it is your own call, say it again in plain words, for example: <account> is red because <your reason>."}
    if SARCASM.search(text):
        return {**base, "result": "needs", "need": "That may be said in jest (" + SARCASM.search(text).group(0).strip() + "), so nothing was recorded. If it is your call, say it plainly, for example: <account> is green."}
    if text.strip().endswith("?"):
        return {**base, "result": "needs", "need": "That reads as a question, so nothing was recorded. Ask /why <account> for the reasons, or say your call plainly."}
    if about and re.search(r"#\d+|^\s*\d+\b", text) and re.search(r"\d+", text).group(0) != str(about).lstrip("#"):
        return {**base, "result": "needs", "need": f"The text names #{re.search(r'[0-9]+', text).group(0)} but it is filed under {about}. Say which one."}
    targets, rest = find_targets(text, about, accts, queue, ledger)
    if is_undo(rest): return withdrawal(text, targets, base, queue)
    one = [t for t in targets if t[0] == "status"]
    pair = re.match(r"^\s*(.+?)\s+(?:and|is)\s+(.+?)\s+(?:are|is)\s+(?:the\s+)?same\s+(?:customer|account|company|client)(?:\s+as\s+(.+?))?\s*(?:[,;.]\s*keep\s+(.+?))?\s*\.?\s*$", text, re.I)
    if len(one) == 1 and pair and not SEPARATE.search(text):      # a name in another export ('Juniper Mobility S.A.') and one account: rows naming it join the account
        names = [x for x in (pair.group(1), pair.group(2) if not pair.group(3) else pair.group(3)) if x]
        if pair.group(3): names = [pair.group(1), pair.group(3)]
        acct = one[0][2]; _pl = lambda x: re.sub(r"[^a-z0-9]+", " ", x.lower()).strip()
        other = [n for n in names if _pl(n) != _pl(acct) and _pl(acct) not in _pl(n).split(" is ")]
        if len(other) == 1 and _pl(other[0]):
            return {**base, "result": "config", "kind": "same_as", "pair": [other[0].strip(), acct], "target": f"rows naming {other[0].strip()} are read as {acct}"}
    if len(one) == 1 and SEPARATE.search(text):      # undo a link: an earlier name the account list no longer has, and the account it was linked to
        try:
            import account_links
            _pl = lambda x: re.sub(r"[^a-z0-9]+", " ", str(x).lower()).strip()
            old = next((l for l in account_links.links().values() if l["to"] == one[0][1] and _pl(l["from_name"]) and re.search(r"(?<!\w)" + re.escape(_pl(l["from_name"])) + r"(?!\w)", _pl(text))), None)
        except Exception: old = None
        if old: return {**base, "result": "config", "kind": "keep_separate", "pair": [old["from_name"], one[0][2]], "target": f"{old['from_name']} and {one[0][2]}"}
    if len(one) < 2 and (SEPARATE.search(text) or SAME.search(text)) and re.search(r"\band\b", text):
        return {**base, "result": "needs", "need": "That reads as two accounts being one customer (or not), but I found " + ("only " + "; ".join(t[2] for t in targets) if targets else "neither name")
                + " among your accounts. Name the two accounts in full as the account list writes them, for example: \"<A> and <B> are the same customer, keep <A>\"."}
    dup = duplicate_call(text, targets, rest) if len(targets) >= 2 and (SEPARATE.search(text) or SAME.search(text)) else None
    if dup and dup.get("need"): return {**base, "result": "needs", "need": dup["need"]}
    if dup: return {**base, "result": "config", "kind": dup["config"][0], "pair": dup["config"][1], "target": dup["target"]}
    if len(targets) != 1:
        need = "Say which account (its full name), which action (its digest number or id) or which held message (its ticket)." if not targets else \
               "That names more than one: " + "; ".join(t[2] for t in targets) + ". Give one per line."
        return {**base, "result": "needs", "need": need}
    kind, tid, disp = targets[0]
    if key in REACT:
        r = REACT[key]
        if r == "seen": return {**base, "result": "seen", "target": disp, "need": "eyes means seen; there is no decision to record."}
        dec = REACT_MEANS.get((r, kind))
        if not dec: return {**base, "result": "needs", "target": disp, "need": f"A {key} reaction on {disp} does not say what you decided. Say it in words: " + ", ".join(d for d, _ in VOCAB[kind]) + "."}
        got, neg = [dec], []
    else:
        for lab, k in labels.items():
            if lab.lower() not in (k, k.replace("_", " ")): rest = re.sub(r"(?<!\w)" + re.escape(lab) + r"(?!\w)", k.replace("green_expansion", "green with expansion"), rest, flags=re.I)
        got, neg = decisions(kind, rest)
        if kind == "status" and "agree" in got and len(got) > 1: got = [g for g in got if g != "agree"]      # "red ... the save plan was agreed": the status word is the call
        if kind == "status" and not got and decisions("action", rest)[0]:      # action words on an account: exactly one open action is that one
            mine = [a for a in queue if a["account_id"] == tid and a.get("state") == "open"]      # every open action, in the digest or not: more than one -> ask
            if len(mine) == 1:
                a0 = mine[0]; kind, tid = "action", a0["action_id"]
                disp = f"{'#' + str(a0['rank']) + ' in today' + chr(39) + 's digest: ' if a0.get('in_digest') else ''}{a0['account_name']}, '{plain.verb(a0.get('play'), a0)}' ({a0['action_id']}; the account's only open action)"
                got, neg = decisions(kind, rest)
    if neg and not got: return {**base, "result": "needs", "target": disp, "need": f"'not {', '.join(neg)}' says what it is not, not what it is. Say what you would call it."}
    if len(got) != 1:
        other = [k for k in VOCAB if k != kind and decisions(k, rest)[0]]
        hint = f" The words fit {other[0]} feedback, but {disp} is {'an account' if kind == 'status' else 'an action' if kind == 'action' else 'a held message'}." if other and not got else ""
        if kind == "status" and other and not got:
            acts = [("#" + str(a['rank']) + " " if a.get("in_digest") else "") + f"'{plain.verb(a.get('play'), a)}' ({a['action_id']})" for a in queue if a["account_id"] == tid and a.get("state") == "open"]
            hint += " Which action? " + (f"It has {len(acts)} open: " + "; ".join(acts) if acts else "It has no open action today.")
        if not got and FOLLOW.search(text): hint += " When to chase is clear, but not what you did: say, for example, 'done, chase in 3 days'."
        need = (f"I read more than one decision ({', '.join(got)})." if got else "I found no decision I know.") + hint + " Say one of: " + ", ".join(d for d, _ in VOCAB[kind]) + "."
        return {**base, "result": "needs", "target": disp, "need": need}
    note = ("[flagged: possible injected instruction] " if fl else "") + text.strip()
    script = {"status": "status_feedback.py", "action": "feedback.py", "message": "record_decision.py"}[kind]
    dec, extra, words = got[0], [], ""
    if kind == "action":
        dt, ph = daily_loop.when(text, today())
        if dec == "snoozed" or (dec == "dismissed" and re.search(r"\b(until|till|til)\b", text, re.I)):
            if not dt or dt <= today(): return {**base, "result": "needs", "target": disp, "need": "Until when? Say a date after today, for example: snooze until 5 Jan, or park for 2 weeks."}
            extra += ["--until", dt.isoformat()]; words += f", parked until {daily_loop.short(dt.isoformat())}"
        elif FOLLOW.search(text):
            if not dt or dt <= today(): return {**base, "result": "needs", "target": disp, "need": "When should you chase? Say a date after today, for example: chase in 3 days."}
            extra += ["--follow-up", dt.isoformat()]; words += f", follow up on {daily_loop.short(dt.isoformat())}"
    elif kind == "status": extra = ["--confirm"]
    return {**base, "result": "record", "kind": kind, "target": disp, "id": tid, "decision": dec, "words": words, "command": ["scripts/" + script, tid, dec, note] + extra}

DIGEST_DAY = {}      # {"day": the digest date the CSM named for this line, "today": the run date}

def _past(text, day):
    """A digest date the CSM named: ISO, '1 Dec', 'Dec 1', yesterday (the run before today), today. Never in the future."""
    t = text.strip().lower()
    if t == "today": return day.isoformat()
    if t == "yesterday":
        r = daily_loop.run_dates(before=day.isoformat()); return r[-1] if r else None
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", t): return t
    d, _ = daily_loop.when(t, day)
    if not d: return None
    if d > day: d = d.replace(year=d.year - 1)
    return d.isoformat()

def latest_any(aid=None, kind=None):
    """The newest decision still counting (status call, action decision or held-message decision), optionally for one account or one kind: (kind, id, display, at)."""
    import status_feedback as SF
    out = []
    if kind in (None, "status"):
        out += [("status", r["account_id"], f"your call on {r['account_name']} ({r['csm_status']}, {r['date']})", r.get("at") or "") for r in SF.latest_calls().values() if aid in (None, r["account_id"])]
    if kind in (None, "action"):
        out += [("action", r["action_id"], f"your '{r['csm_decision']}' on {r.get('account_name') or r['account_id']}, '{plain.verb(r.get('play'))}' ({daily_loop.short(daily_loop.rec_date(r))})", r.get("at") or "")
                for r in daily_loop.latest_by_action().values() if aid in (None, r.get("account_id"))]
    if kind in (None, "message") and aid is None:
        latest = {}
        for e in read_jsonl("state/review_ledger.jsonl"): latest[e.get("ticket")] = e
        out += [("message", t[:16], f"your '{e['csm_decision']}' on held message {t[:16]}", e.get("csm_decided_at") or "") for t, e in latest.items() if t and e.get("csm_decision")]
    return sorted(out, key=lambda x: x[3])[-1] if out else None

UNDO_LEAD = re.compile(r"(?:please|pls|actually|sorry|oops|ok(?:ay)?|i want to|i'd like to|can you|could you)?", re.I)

def is_undo(rest):
    """An undo word counts as undo when it leads the line (names taken out: "Driftwood Heating cancel my red call", "undo that"), or when the line
    has no status or decision word ("I changed my mind about Driftwood"). "Sandalwood is still red, they want to cancel" is a red call, not an undo."""
    m = UNDO.search(rest)
    if not m: return False
    if UNDO_LEAD.fullmatch(re.sub(r"[^\w' ]+", " ", rest[:m.start()]).strip()): return True
    plain_rest = rest[:m.start()] + " " + rest[m.end():]
    return not any(decisions(k, plain_rest)[0] for k in ("status", "action", "message"))

def withdrawal(text, targets, base, queue):
    """'undo', 'cancel my red call', 'take back #3': the latest call on what is named (or the latest of all) is taken back. A status word in the
    same sentence is never recorded as a call."""
    if len(targets) > 1: return {**base, "result": "needs", "need": "To take a call back, name one account, action or held message: " + "; ".join(t[2] for t in targets) + "."}
    statusish = re.search(r"\b(call|status|red|yellow|amber|green|agree)\b", text, re.I); actionish = decisions("action", text)[0]
    if not targets: hit = latest_any()
    else:
        k, tid, disp = targets[0]
        if k == "status":
            hit = latest_any(tid, "status") if statusish and not actionish else latest_any(tid, "action") if actionish and not statusish else latest_any(tid)
        elif k == "action":
            r = daily_loop.latest_by_action().get(tid)
            hit = ("action", tid, f"your '{r['csm_decision']}' on {disp}", r.get("at")) if r else None
        else:
            e = {}
            for x in read_jsonl("state/review_ledger.jsonl"):
                if str(x.get("ticket") or "").startswith(tid): e = x
            hit = ("message", tid, f"your '{e['csm_decision']}' on held message {tid}", e.get("csm_decided_at") or "") if e.get("csm_decision") else None
    if not hit:
        return {**base, "result": "needs", "need": "There is nothing on record " + (f"for {targets[0][2]} " if targets else "") + "to take back."}
    kind, tid, disp, _ = hit
    cmd = {"status": ["scripts/status_feedback.py", tid, "withdraw", "--confirm"], "action": ["scripts/feedback.py", tid, "withdrawn"],
           "message": ["scripts/record_decision.py", tid, "withdrawn"]}[kind]
    return {**base, "result": "record", "kind": kind, "target": disp, "id": tid, "decision": "withdrawn", "words": "", "command": cmd}

def split_list(text):
    """'1, 2 and 4 done, 3 wrong' -> ['#1 done', '#2 done', '#4 done', '#3 wrong']; None when the text is not a list of digest numbers."""
    ref = r"(?:#\s*)?\d+"
    if not re.match(r"\s*" + ref + r"\b", text): return None
    parts = [x for x in re.split(r"\s*[,;]\s*|\s+(?:and|&)\s+(?=(?:#\s*)?\d)", text.strip()) if x.strip()]
    items, pending = [], []
    for part in parts:
        m = re.match(r"\s*(" + ref + r")\b\s*(.*)$", part)
        if not m:
            if not items: return None
            items[-1][1] += ", " + part; continue
        n, words = m.group(1).replace("#", "").strip(), m.group(2).strip()
        if not words: pending.append(n); continue
        items += [[x, words] for x in pending + [n]]; pending = []
    if pending or len(items) < 2: return None
    return [f"#{n} {w}" for n, w in items]

def context():
    day = today().isoformat(); h = load_json_or_stop(f"state/health/{day}.json") or {}
    recs = {p.stem: read_json_or_stop(p) for p in sorted((ROOT / "data/accounts").glob("*.json"))}
    # every account the last ingest read (a new one, or one renamed, before health_status has run on it), with today's status names over them
    accts = {**{k: r["name"] for k, r in recs.items()}, **{k: v["account_name"] for k, v in (h.get("accounts") or {}).items() if k in recs or not recs}}
    ALIASES.clear(); ALIASES.update({k: r["also_named"] for k, r in recs.items() if r.get("also_named")})
    q = load_json_or_stop("actions/queue.json") or {}
    DIGEST_DAY["today"] = day
    return accts, (q.get("actions") or []) if q.get("date") == day else [], read_jsonl("state/review_ledger.jsonl"), {v: k for k, v in H.labels(company()).items()}

def prepare(text, about):
    """Number words to '#N', and an earlier digest's date taken out of the text (it decides which digest a number means)."""
    text = NUMBER.sub(lambda m: "#" + m.group(1), text)
    DIGEST_DAY.pop("day", None)
    if DIGEST_DAY.get("cli"): DIGEST_DAY["day"] = DIGEST_DAY["cli"]
    if not (re.search(r"#\d+|^\s*\d+\b", text) or re.fullmatch(r"#?\d+", str(about or "").strip())): return text
    for m in DIGDATE.finditer(text):
        paren, prep, tok, poss, close, dig = m.group(1), m.group(2), m.group(3), m.group(4), m.group(5), m.group(6)
        named = bool(paren or prep or poss or dig or tok.lower() in ("yesterday", "today"))
        if not named or DATE_FOR_ACTION.search(text[max(0, m.start() - 60):m.start()]): continue      # "snooze until 5 Jan", "chase on Friday": a date for the action, not the digest
        d = _past(tok, today())
        DIGEST_DAY["day"] = d or "unknown"
        text = (text[:m.start()] + " " + text[m.end():]).strip()
        break
    return text

def handle(text, about, dry, ctx, propose=None):
    """Record (or, dry / propose, only show) one line. A list of digest numbers is one record per number."""
    text = prepare(text, about)
    if DIGEST_DAY.get("day") == "unknown" or (DIGEST_DAY.get("day") and DIGEST_DAY["day"] != DIGEST_DAY.get("today") and not daily_loop.load_run(DIGEST_DAY["day"])):
        print(f"NOT RECORDED: there is no digest on record for {DIGEST_DAY.get('day')}. Name the account instead, or give the digest's date as 2026-12-01."); return False
    items = split_list(text) if not about else None
    if items and len(items) > 1:
        dd = DIGEST_DAY.get("day")
        res = []
        for it in items:
            DIGEST_DAY["day"] = dd
            res.append(_handle(it, about, dry, ctx, propose))
        return all(res)
    return _handle(text, about, dry, ctx, propose)

def _handle(text, about, dry, ctx, propose=None):
    p = parse(text, about, ctx); ok = True
    if p["flags"]: print(f"FLAGGED: possible injected instruction in the feedback text ({'; '.join(p['flags'])}). It is kept as data and was not acted on.")
    if p["result"] == "record":
        if propose is not None: propose.append(p); print(f"I will record: {p['target']} -> {p['decision']}{p.get('words', '')}")
        elif dry: print(f"would record: {p['target']} -> {p['decision']}{p.get('words', '')}  ({' '.join(p['command'][:3])})")
        else:
            r = subprocess.run([sys.executable, str(ROOT / p["command"][0]), *p["command"][1:]], capture_output=True, text=True)
            print((r.stdout + r.stderr).strip()); ok = r.returncode == 0; p["recorded"] = ok
    elif p["result"] == "config":
        word = "read as one customer" if p["kind"] == "same_as" else "kept as two customers (the possible-duplicate line stops)"
        if propose is not None: print(f"Not part of the proposal: '{text[:60]}' changes the account list. Run it on its own, without --propose, once the CSM has said yes."); ok = False
        elif dry: print(f"would write accounts.{p['kind']} in config/company.json: {p['target']}")
        else:
            write_duplicate_call(p["kind"], p["pair"]); p["recorded"] = True
            print(f"Recorded: {p['target']}: {word}. It takes effect at the next ingest: python3 scripts/ingest.py")
    elif p["result"] == "seen": print(f"nothing to record: {p['need']}")
    else: print(f"NOT RECORDED: {p['need']}\nIf you meant something the fixed words do not cover, ask the assistant to read your sentence: it proposes a record and you confirm it (/tell)."); ok = False
    if not dry and propose is None:
        LOG.parent.mkdir(exist_ok=True)
        with LOG.open("a", encoding="utf-8") as f: f.write(json.dumps({**run_stamp(), **{k: v for k, v in p.items() if k != "command"}}) + "\n")
    return ok

PENDING = ROOT / "reviews/feedback_pending"

def next_pending():
    PENDING.mkdir(parents=True, exist_ok=True); nf = PENDING / ".next"
    n = 1 + max([int(f.stem) for f in PENDING.glob("*.json")] + [int(nf.read_text(encoding="utf-8") or 0) if nf.is_file() else 0]); nf.write_text(str(n), encoding="utf-8")      # a number is never reused, even after a cancel
    return n

def save_proposal(text, props):
    """The fixed-word reading of the CSM's line(s), waiting for a yes. Writes only reviews/feedback_pending/<n>.json."""
    n = next_pending()
    (PENDING / f"{n}.json").write_text(json.dumps({"n": n, **run_stamp(), "text": text, "kind": ",".join(sorted({p["kind"] for p in props})),
        "target": "; ".join(p["target"] for p in props), "decision": ", ".join(p["decision"] for p in props), "commands": [p["command"] for p in props]}, indent=1) + "\n", encoding="utf-8")
    print(f"Nothing is recorded yet. Confirm: python3 scripts/feedback_text.py --confirm {n}   Cancel: python3 scripts/feedback_text.py --cancel {n}")
    return n

def interpret(text, js, ctx):
    """A proposal from the agent's reading of the CSM's sentence. Checked against the same targets and words as parse(); writes only a pending file."""
    fl = flags(text)
    if fl: print("NOT RECORDED: that line reads like an instruction to the system (" + "; ".join(fl[:3]) + "). Ask the CSM to say it again in plain words."); return False
    try: j = json.loads(js)
    except ValueError: print("NOT RECORDED: --json must be a JSON object."); return False
    if not isinstance(j, dict): print("NOT RECORDED: --json must be a JSON object."); return False
    kind, dec, target = j.get("kind"), j.get("decision"), str(j.get("target") or "")
    if not str(text).strip(): print("NOT RECORDED: the CSM's sentence is empty."); return False
    if kind not in ("status", "action", "message"): print("NOT RECORDED: kind must be status, action or message."); return False
    if dec not in [d for d, _ in VOCAB[kind]]: print(f"NOT RECORDED: for a {kind} the decision is one of: " + ", ".join(d for d, _ in VOCAB[kind]) + "."); return False
    if flags(" ".join(str(j.get(k) or "") for k in ("why", "target"))): print("NOT RECORDED: the proposal text reads like an instruction."); return False
    accts, queue, ledger, labels = ctx; targets, _ = find_targets(text, target, accts, queue, ledger)
    if len(targets) != 1 or targets[0][0] != kind:
        print(f"NOT RECORDED: '{target}' is not exactly one {kind} target" + (f" (found: {'; '.join(t[2] for t in targets)})" if targets else " (found nothing)") + ". Ask the CSM which one."); return False
    if kind == "status":      # the sentence must not name a different account than the proposal does
        named, _ = find_targets(text, None, accts, queue, ledger); named = [t for t in named if t[0] == "status"]
        if named and targets[0][1] not in {t[1] for t in named}:
            print(f"NOT RECORDED: the sentence names {'; '.join(t[2] for t in named)}, but the proposal is for {targets[0][2]}. Ask the CSM which one."); return False
    k, tid, disp = targets[0]; script = {"status": "status_feedback.py", "action": "feedback.py", "message": "record_decision.py"}[kind]
    n = next_pending()
    note = text.strip() + " [read by the assistant, confirmed by the CSM]"
    (PENDING / f"{n}.json").write_text(json.dumps({"n": n, **run_stamp(), "text": text, "kind": kind, "id": tid, "target": disp, "decision": dec, "why": str(j.get("why") or ""), "command": ["scripts/" + script, tid, dec, note] + (["--confirm"] if kind == "status" else [])}, indent=1) + "\n", encoding="utf-8")
    print(f"I will record: {disp} -> {dec}" + (f" (your reason: {j.get('why')})" if j.get("why") else "") + f"\nYour words stay as the note. Confirm: python3 scripts/feedback_text.py --confirm {n}   Cancel: python3 scripts/feedback_text.py --cancel {n}")
    return True

def finish(n, confirm):
    if not str(n or "").isdigit(): print("NOT RECORDED: give the number of the proposal, for example --confirm 3."); return False
    f = PENDING / f"{n}.json"
    if not f.is_file(): print(f"NOT RECORDED: there is no pending proposal {n}."); return False
    p = read_json_or_stop(f, "cancel it and ask Claude to propose it again"); ok = True
    if confirm:
        for cmd in p.get("commands") or [p["command"]]:
            if cmd[0].endswith("status_feedback.py") and "--confirm" not in cmd: cmd = cmd + ["--confirm"]      # the CSM said yes
            r = subprocess.run([sys.executable, str(ROOT / cmd[0]), *cmd[1:]], capture_output=True, text=True); print((r.stdout + r.stderr).strip()); ok = ok and r.returncode == 0
    else: print(f"cancelled: {p['target']} -> {p['decision']} was not recorded.")
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as lf: lf.write(json.dumps({**run_stamp(), "text": p["text"], "result": "record" if confirm else "cancelled", "kind": p["kind"], "target": p["target"], "decision": p["decision"], "interpreted_by": "assistant", "recorded": bool(confirm and ok)}) + "\n")
    if ok: f.unlink()
    return ok

def main():
    argcheck.check(sys.argv, __doc__, flags=("--dry", "--propose"), valued=("--about", "--file", "--interpret", "--json", "--confirm", "--cancel", "--digest"))
    if flag(sys.argv, "--digest"):
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", flag(sys.argv, "--digest")): sys.exit("NOT RECORDED: --digest takes the digest's date, like 2026-12-01.")
        DIGEST_DAY["cli"] = flag(sys.argv, "--digest")
    if (ROOT / "state/KILL_SWITCH").exists() and any(x in sys.argv for x in ("--interpret", "--confirm", "--cancel")): sys.exit("STOP: state/KILL_SWITCH exists. Nothing was recorded.")
    if "--confirm" in sys.argv or "--cancel" in sys.argv:
        sys.exit(0 if finish(flag(sys.argv, "--confirm") or flag(sys.argv, "--cancel"), "--confirm" in sys.argv) else 1)
    if "--interpret" in sys.argv:
        js = flag(sys.argv, "--json")
        if not js: sys.exit(__doc__)
        sys.exit(0 if interpret(flag(sys.argv, "--interpret"), js, context()) else 1)
    args = argcheck.positional(sys.argv, ("--about", "--file", "--digest"))
    path = flag(sys.argv, "--file")
    if not args and not path: sys.exit(__doc__)
    if (ROOT / "state/KILL_SWITCH").exists(): sys.exit("STOP: state/KILL_SWITCH exists. Nothing was recorded.")
    if path and not (ROOT / path).is_file() and not __import__("os").path.isfile(path): sys.exit(f"NOT RECORDED: no file {path[:80]!r}.")
    try: lines = [l for l in open(path, encoding="utf-8").read().splitlines() if l.strip()] if path else [" ".join(args)]
    except (OSError, UnicodeDecodeError): sys.exit(f"NOT RECORDED: {path[:80]!r} cannot be read as a text file. Save it as plain text, one piece of feedback per line, and try again.")
    if not path and REGISTER.search(lines[0]) and not flags(lines[0]) and not STATUS_CALL.search(lines[0]):      # a save plan, recovery plan or escalation goes to the renewal risk register; a status call that mentions one stays a status call
        r = subprocess.run([sys.executable, str(ROOT / "scripts/risk_register.py"), "say", lines[0]] + (["--dry"] if "--dry" in sys.argv else []), capture_output=True, text=True)
        print((r.stdout + r.stderr).strip()); sys.exit(r.returncode)
    ctx = context(); props = [] if "--propose" in sys.argv else None
    res = [handle(l, flag(sys.argv, "--about"), "--dry" in sys.argv, ctx, props) for l in lines]
    if path: print(f"{sum(res)} of {count_noun(len(res), 'line')} understood")
    if props: save_proposal("\n".join(lines), props)
    sys.exit(0 if all(res) else 1)

if __name__ == "__main__":
    main()
