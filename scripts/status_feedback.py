#!/usr/bin/env python3
"""Record what the CSM would have called an account: the feedback the status thresholds learn from.

Usage: python3 scripts/status_feedback.py <account id or exact name> <red|yellow|green|green_expansion|agree|withdraw> [why] [--until YYYY-MM-DD] --confirm
       python3 scripts/status_feedback.py --list

Without --confirm it only says what it would record ("Would record: ..."), and writes nothing: a call is recorded only once the CSM
has seen it. The call words are read in any letter case; amber means yellow, "green+expansion" means green_expansion.
"agree" records that the status the script gave is the one the CSM would give. "withdraw" takes the CSM's latest call on the account
back (a withdrawal row is added; nothing is deleted). Each line is appended to reviews/status_feedback.jsonl with a snapshot of what
the script saw that day (score, open P1, adoption signal, expansion points), so later tuning can replay it. The latest call per account
counts: the same call twice the same day is recorded once, and a changed call says what it replaces. A call that differs from the
computed status is the CSM's own call on that account (scripts/status_override.py): shown beside the computed status everywhere, until
the computed status changes or the --until date, whichever comes first. "agree" or "withdraw" ends it. Nothing changes until a person runs
scripts/tune_status.py and applies a proposal. Record exactly what the CSM said; never infer a call. Never edit the file by hand.
"""
import json, sys
from datetime import date
from common import ROOT, today, load_json, company, run_stamp
from common import plural as count_noun
import suggest, argcheck
import health_status as H
import status_override as override

LOG = ROOT / "reviews/status_feedback.jsonl"
WITHDRAWN = "withdrawn"
ALIAS = {"amber": "yellow", "green+expansion": "green_expansion", "green + expansion": "green_expansion", "green expansion": "green_expansion",
         "green-expansion": "green_expansion", "withdrawn": "withdraw", "undo": "withdraw", "cancel": "withdraw"}

def read():
    return [json.loads(l) for l in LOG.read_text(encoding="utf-8").splitlines() if l.strip()] if LOG.is_file() else []

def latest_calls(rows=None):
    """{account id: the call that counts} (the newest row per account; an account whose newest row is a withdrawal has no call)."""
    by = {}
    for r in read() if rows is None else rows: by[r["account_id"]] = r
    return {k: v for k, v in by.items() if v.get("csm_status") != WITHDRAWN}

def until_arg():
    """--until YYYY-MM-DD (optional): how long the CSM's call holds. None when it is not given."""
    if "--until" not in sys.argv: return None
    i = sys.argv.index("--until"); val = sys.argv[i + 1] if i + 1 < len(sys.argv) else ""
    try: date.fromisoformat(val)
    except ValueError: sys.exit("NOT RECORDED: --until needs a date written YYYY-MM-DD, for example --until 2026-12-31. Nothing was written.")
    return val

def main():
    argcheck.check(sys.argv, __doc__, flags=("--list", "--confirm"), valued=("--until",))
    until = until_arg()
    if "--list" in sys.argv:
        rows = read()
        for r in rows: print(f"{r['date']} {r['account_name']}: " + ("call taken back" if r["csm_status"] == WITHDRAWN else f"script said {r['script_status']}, CSM says {r['csm_status']}") + (f" ({r['why']})" if r.get("why") else ""))
        print(f"{count_noun(len(latest_calls(rows)), 'account')} with a call that counts ({count_noun(len(rows), 'line')} on record; the latest per account counts)"); return
    pos = argcheck.positional(sys.argv, valued=("--until",))
    word = " ".join(pos[1:2]).strip().lower() if len(pos) >= 2 else ""
    word = ALIAS.get(word, word)
    if len(pos) < 2 or word not in [k for k in H.ORDER if k != "not_assessed"] + ["agree", "withdraw"]:
        sys.exit((f"NOT RECORDED: '{pos[1][:40]}' is not a status. " if len(pos) >= 2 else "NOT RECORDED: ") +
                 "Say one of: red, yellow (or amber), green, green_expansion (Green + expansion), agree, or withdraw.\n\n" + __doc__)
    if (ROOT / "state/KILL_SWITCH").exists(): sys.exit("STOP: state/KILL_SWITCH exists. Nothing was recorded.")
    day = today().isoformat(); h = load_json(f"state/health/{day}.json")
    if not h: sys.exit(f"STOP: state/health/{day}.json not found. Run python3 scripts/health_status.py first.")
    aid = next((k for k, v in h["accounts"].items() if pos[0] in (k, v["account_name"])), None)
    if not aid:
        pr = [(k, v["account_name"]) for k, v in h["accounts"].items()]; aid = suggest.resolve(pos[0], pr)
    if not aid:
        near = " or ".join(n for i, n in suggest.close(pos[0], pr))
        sys.exit(f"account {pos[0]!r} not found in today's status." + (f" Did you mean {near}?" if near else " Run python3 scripts/health_status.py --md to list the accounts."))
    v = h["accounts"][aid]; why = " ".join(pos[2:]) or None
    prior = latest_calls().get(aid)
    if word == "withdraw":
        if not prior: sys.exit(f"NOT RECORDED: there is no call on {v['account_name']} to take back.")
        call = WITHDRAWN
    else: call = v["status"] if word == "agree" else word
    if word == "withdraw" and until: sys.exit("NOT RECORDED: --until goes with a call, not with withdraw. Nothing was written.")
    if prior and call != WITHDRAWN and prior["csm_status"] == call and prior.get("date") == day and (prior.get("why") or None) == why and (prior.get("until") or None) == until:
        print(f"Already recorded: you call {v['account_name']} {call} ({day}). Nothing added; the same call counts once."); return
    if "--confirm" not in sys.argv:
        print(f"Would record: " + (f"take back your call on {v['account_name']} ({prior['csm_status']}, {prior['date']})" if call == WITHDRAWN else f"{v['account_name']}: script said {v['status']}, CSM says {call}")
              + (f". Reason kept: '{why[:120]}'" if why and call != WITHDRAWN else "") + (f". Holds until {until}" if until else "") + ". Nothing was written; add --confirm once the CSM has said yes.")
        return
    LOG.parent.mkdir(exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps({**run_stamp(), "date": day, "account_id": aid, "account_name": v["account_name"], "segment": v["segment"],
                            "script_status": v["status"], "csm_status": call, "why": why, "until": until, "features": v["features"], "reasons": v["reasons"]}) + "\n")
    n = len(latest_calls())
    if call == WITHDRAWN:
        print(f"recorded: your call on {v['account_name']} ({prior['csm_status']}, {prior['date']}) is taken back and no longer counts. {count_noun(n, 'account')} with a call on record."); return
    print(f"recorded: {v['account_name']}: script said {v['status']}, CSM says {call}." + (f" Reason kept: '{why[:120]}'." if why else "") + f" {count_noun(n, 'account')} with a call on record; tune with python3 scripts/tune_status.py")
    if prior and prior["csm_status"] != call: print(f"This replaces your earlier call ({prior['csm_status']} on {prior['date']} -> {call}). Your latest call is the one that counts.")
    if call != v["status"]: print(f"Shown everywhere as: {override.beside(v['status'], override.for_account(aid, v['status']), H.labels(company()))}, until the computed status changes" + (f" or {until}" if until else "") + ".")
    print(f"To take it back: /feedback undo {v['account_name']}")

if __name__ == "__main__":
    main()
