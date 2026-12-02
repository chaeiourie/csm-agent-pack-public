#!/usr/bin/env python3
"""Turn what the CSM wrote, in their own words, into the existing feedback records. No model; it never infers a call.

Usage: python3 scripts/feedback_text.py "<what the CSM wrote>" [--about <account, action id, ticket or digest number>] [--dry]
       python3 scripts/feedback_text.py --file <path> [--dry]      one piece of feedback per line (for example from the board)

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
from common import ROOT, today, load_json, read_jsonl, company, flag
import health_status as H, why, injection

VOCAB = {
    "status": [("green_expansion", r"green ?(\+|and|with|plus) ?expansion|green_expansion|ready to grow|expansion opportunity|an opportunity"),
               ("red", r"red"), ("yellow", r"yellow|amber"), ("green", r"green"),
               ("agree", r"agreed?|looks right|that'?s right|is right|correct|\+1")],
    "action": [("dismissed", r"dismiss(ed)?|skip(ped)?|not needed|no action( needed)?"), ("wrong", r"wrong|routine|false alarm|not a risk|incorrect"),
               ("done", r"done|did it|completed?|handled")],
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
REGISTER = re.compile(r"\b(save plan|recovery plan|escalat(e|ed|ion|ing))\b", re.I)

def flags(text):
    return sorted(set([m.group(0) for p in INJECTION for m in [re.search(p, text, re.I)] if m] + injection.flags(text)))

ALIASES = {}      # {account id: [another name the account file gives the same id]} (ingest's also_named): a duplicate row can be named in words

def find_targets(text, about, accts, queue, ledger):
    """[(kind, id, display)] named by --about, else by the text, and the text with the names taken out."""
    def action(a): return ("action", a["action_id"], f"action {a['action_id']} ({a['account_name']}, {a['play']})")
    digest = {str(a["rank"]): a for a in queue if a.get("in_digest")}
    def one(tok):
        tok = tok.strip()
        if tok.lstrip("#") in digest: return [action(digest[tok.lstrip("#")])]
        if tok.startswith("act-"): return [action(a) for a in queue if a["action_id"] == tok]
        if re.fullmatch(r"[0-9a-f]{6,16}", tok): return [("message", r["ticket"][:16], f"held message {r['ticket'][:16]} ({r.get('class_key')})") for r in ledger if r["ticket"].startswith(tok)][-1:]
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
    got, negated, rest = [], [], " " + rest + " "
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
    f = ROOT / "config/company.json"; cfg = json.loads(f.read_text(encoding="utf-8")); acc = cfg.setdefault("accounts", {})
    if kind == "same_as": acc.setdefault("same_as", {})[pair[0]] = pair[1]
    else:
        lst = acc.setdefault("keep_separate", [])
        if sorted(pair) not in [sorted(x) for x in lst]: lst.append(pair)
    f.write_text(json.dumps(cfg, indent=1) + "\n", encoding="utf-8")

def parse(text, about=None, ctx=None):
    """What the text says, as {result: record|needs|seen, ...}. Never writes."""
    accts, queue, ledger, labels = ctx
    fl = flags(text); base = {"text": text, "about": about, "flags": fl}
    key = text.strip().strip(":").lower()
    if fl:      # text that reads like an instruction records nothing: it is data, and a status call must be the CSM's own clear words
        return {**base, "result": "needs", "need": "That line reads like an instruction to the system (" + "; ".join(fl[:3]) + "), so nothing was recorded from it. "
                "If it is your own call, say it again in plain words, for example: <account> is red because <your reason>."}
    targets, rest = find_targets(text, about, accts, queue, ledger)
    one = [t for t in targets if t[0] == "status"]
    pair = re.match(r"^\s*(.+?)\s+(?:and|is)\s+(.+?)\s+(?:are|is)\s+(?:the\s+)?same\s+(?:customer|account|company|client)(?:\s+as\s+(.+?))?\s*(?:[,;.]\s*keep\s+(.+?))?\s*\.?\s*$", text, re.I)
    if len(one) == 1 and pair and not SEPARATE.search(text):      # a name in another export ('Juniper Mobility S.A.') and one account: rows naming it join the account
        names = [x for x in (pair.group(1), pair.group(2) if not pair.group(3) else pair.group(3)) if x]
        if pair.group(3): names = [pair.group(1), pair.group(3)]
        acct = one[0][2]; plain = lambda x: re.sub(r"[^a-z0-9]+", " ", x.lower()).strip()
        other = [n for n in names if plain(n) != plain(acct) and plain(acct) not in plain(n).split(" is ")]
        if len(other) == 1 and plain(other[0]):
            return {**base, "result": "config", "kind": "same_as", "pair": [other[0].strip(), acct], "target": f"rows naming {other[0].strip()} are read as {acct}"}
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
    if neg and not got: return {**base, "result": "needs", "target": disp, "need": f"'not {', '.join(neg)}' says what it is not, not what it is. Say what you would call it."}
    if len(got) != 1:
        other = [k for k in VOCAB if k != kind and decisions(k, rest)[0]]
        hint = f" The words fit {other[0]} feedback, but {disp} is {'an account' if kind == 'status' else 'an action' if kind == 'action' else 'a held message'}." if other and not got else ""
        if kind == "status" and other and not got:
            acts = [f"#{a['rank']} {a['action_id']} ({a['play']})" for a in queue if a["account_id"] == tid and a.get("in_digest")]
            hint += " Which action? " + ("Today's digest has: " + "; ".join(acts) if acts else "It has no action in today's digest.")
        need = (f"I read more than one decision ({', '.join(got)})." if got else "I found no decision I know.") + hint + " Say one of: " + ", ".join(d for d, _ in VOCAB[kind]) + "."
        return {**base, "result": "needs", "target": disp, "need": need}
    note = ("[flagged: possible injected instruction] " if fl else "") + text.strip()
    script = {"status": "status_feedback.py", "action": "feedback.py", "message": "record_decision.py"}[kind]
    return {**base, "result": "record", "kind": kind, "target": disp, "id": tid, "decision": got[0], "command": ["scripts/" + script, tid, got[0], note]}

def context():
    day = today().isoformat(); h = load_json(f"state/health/{day}.json") or {}
    recs = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted((ROOT / "data/accounts").glob("*.json"))}
    # every account the last ingest read (a new one, or one renamed, before health_status has run on it), with today's status names over them
    accts = {**{k: r["name"] for k, r in recs.items()}, **{k: v["account_name"] for k, v in (h.get("accounts") or {}).items() if k in recs or not recs}}
    ALIASES.clear(); ALIASES.update({k: r["also_named"] for k, r in recs.items() if r.get("also_named")})
    q = load_json("actions/queue.json") or {}
    return accts, (q.get("actions") or []) if q.get("date") == day else [], read_jsonl("state/review_ledger.jsonl"), {v: k for k, v in H.labels(company()).items()}

def handle(text, about, dry, ctx):
    p = parse(text, about, ctx); ok = True
    if p["flags"]: print(f"FLAGGED: possible injected instruction in the feedback text ({'; '.join(p['flags'])}). It is kept as data and was not acted on.")
    if p["result"] == "record":
        if dry: print(f"would record: {p['target']} -> {p['decision']}  ({' '.join(p['command'][:3])})")
        else:
            r = subprocess.run([sys.executable, str(ROOT / p["command"][0]), *p["command"][1:]], capture_output=True, text=True)
            print((r.stdout + r.stderr).strip()); ok = r.returncode == 0; p["recorded"] = ok
    elif p["result"] == "config":
        word = "read as one customer" if p["kind"] == "same_as" else "kept as two customers (the possible-duplicate line stops)"
        if dry: print(f"would write accounts.{p['kind']} in config/company.json: {p['target']}")
        else:
            write_duplicate_call(p["kind"], p["pair"]); p["recorded"] = True
            print(f"Recorded: {p['target']}: {word}. It takes effect at the next ingest: python3 scripts/ingest.py")
    elif p["result"] == "seen": print(f"nothing to record: {p['need']}")
    else: print(f"NOT RECORDED: {p['need']}\nIf you meant something the fixed words do not cover, ask the assistant to read your sentence: it proposes a record and you confirm it (/feedback)."); ok = False
    if not dry:
        LOG.parent.mkdir(exist_ok=True)
        with LOG.open("a", encoding="utf-8") as f: f.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(), **{k: v for k, v in p.items() if k != "command"}}) + "\n")
    return ok

PENDING = ROOT / "reviews/feedback_pending"

def interpret(text, js, ctx):
    """A proposal from the agent's reading of the CSM's sentence. Checked against the same targets and words as parse(); writes only a pending file."""
    fl = flags(text)
    if fl: print("NOT RECORDED: that line reads like an instruction to the system (" + "; ".join(fl[:3]) + "). Ask the CSM to say it again in plain words."); return False
    try: j = json.loads(js)
    except ValueError: print("NOT RECORDED: --json must be a JSON object."); return False
    kind, dec, target = (j or {}).get("kind"), (j or {}).get("decision"), str((j or {}).get("target") or "")
    if not isinstance(j, dict): print("NOT RECORDED: --json must be a JSON object."); return False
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
    PENDING.mkdir(parents=True, exist_ok=True); nf = PENDING / ".next"; n = 1 + max([int(f.stem) for f in PENDING.glob("*.json")] + [int(nf.read_text(encoding="utf-8") or 0) if nf.is_file() else 0]); nf.write_text(str(n), encoding="utf-8")      # a number is never reused, even after a cancel
    note = text.strip() + " [read by the assistant, confirmed by the CSM]"
    (PENDING / f"{n}.json").write_text(json.dumps({"n": n, "at": datetime.now(timezone.utc).isoformat(), "text": text, "kind": kind, "id": tid, "target": disp, "decision": dec, "why": str(j.get("why") or ""), "command": ["scripts/" + script, tid, dec, note]}, indent=1) + "\n", encoding="utf-8")
    print(f"I will record: {disp} -> {dec}" + (f" (your reason: {j.get('why')})" if j.get("why") else "") + f"\nYour words stay as the note. Confirm: python3 scripts/feedback_text.py --confirm {n}   Cancel: python3 scripts/feedback_text.py --cancel {n}")
    return True

def finish(n, confirm):
    if not str(n or "").isdigit(): print("NOT RECORDED: give the number of the proposal, for example --confirm 3."); return False
    f = PENDING / f"{n}.json"
    if not f.is_file(): print(f"NOT RECORDED: there is no pending proposal {n}."); return False
    p = json.loads(f.read_text(encoding="utf-8")); ok = True
    if confirm:
        r = subprocess.run([sys.executable, str(ROOT / p["command"][0]), *p["command"][1:]], capture_output=True, text=True); print((r.stdout + r.stderr).strip()); ok = r.returncode == 0
    else: print(f"cancelled: {p['target']} -> {p['decision']} was not recorded.")
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as lf: lf.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(), "text": p["text"], "result": "record" if confirm else "cancelled", "kind": p["kind"], "target": p["target"], "decision": p["decision"], "interpreted_by": "assistant", "recorded": bool(confirm and ok)}) + "\n")
    if ok: f.unlink()
    return ok

def main():
    if (ROOT / "state/KILL_SWITCH").exists() and any(x in sys.argv for x in ("--interpret", "--confirm", "--cancel")): sys.exit("STOP: state/KILL_SWITCH exists. Nothing was recorded.")
    if "--confirm" in sys.argv or "--cancel" in sys.argv:
        sys.exit(0 if finish(flag(sys.argv, "--confirm") or flag(sys.argv, "--cancel"), "--confirm" in sys.argv) else 1)
    if "--interpret" in sys.argv:
        js = flag(sys.argv, "--json")
        if not js: sys.exit(__doc__)
        sys.exit(0 if interpret(flag(sys.argv, "--interpret"), js, context()) else 1)
    args = [a for i, a in enumerate(sys.argv[1:], 1) if not a.startswith("--") and sys.argv[i - 1] not in ("--about", "--file")]
    path = flag(sys.argv, "--file")
    if not args and not path: sys.exit(__doc__)
    if (ROOT / "state/KILL_SWITCH").exists(): sys.exit("STOP: state/KILL_SWITCH exists. Nothing was recorded.")
    lines = [l for l in open(path, encoding="utf-8").read().splitlines() if l.strip()] if path else [" ".join(args)]
    if not path and REGISTER.search(lines[0]) and not flags(lines[0]):      # a save plan, recovery plan or escalation goes to the renewal risk register
        r = subprocess.run([sys.executable, str(ROOT / "scripts/risk_register.py"), "say", lines[0]] + (["--dry"] if "--dry" in sys.argv else []), capture_output=True, text=True)
        print((r.stdout + r.stderr).strip()); sys.exit(r.returncode)
    ctx = context(); res = [handle(l, flag(sys.argv, "--about"), "--dry" in sys.argv, ctx) for l in lines]
    if path: print(f"{sum(res)} of {len(res)} line(s) understood")
    sys.exit(0 if all(res) else 1)

if __name__ == "__main__":
    main()
