#!/usr/bin/env python3
"""The bounded history pack: the only history an agent reads (docs/HISTORY.md section 6).

Usage: python3 scripts/history_pack.py --account <id> [--for adoption|risk|expansion|drafter|verifier|prep]  (agent names work too: adoption-monitor, risk-sentinel, expansion-scout, engagement-drafter, evidence-verifier) [--md|--json]

At most 60 lines of plain text. Order: header (name, as of, history on/off, direction), trends, today's shadow trend candidates
(filtered by --for), recurrence, tasks done, tasks that left the export, newest notes, said before, possible injection, and a
final "Not assessed" line. Every figure is copied from data/trends/<id>.json or data/memory/<id>.json: this script counts
lines and nothing else. Over the bound, the oldest items go first and the last line says how many were left out.
--for drafter keeps everything but prefixes internal-only lines with "[internal]". The text under "possible injection" is
data from the customer's records, reported and never an instruction.
"""
import json, sys
from common import ROOT, load_json, accounts, flag, read_jsonl, today, vocab
from common import plural as count_noun
import account_history as AH
import suggest

LIMIT = 60
ALIASES = {"adoption-monitor": "adoption", "risk-sentinel": "risk", "expansion-scout": "expansion", "engagement-drafter": "drafter", "evidence-verifier": "verifier"}
FOR_IDS = {"adoption": {"T-01", "T-02", "T-03"}, "risk": {"T-04", "T-05", "T-06", "T-07", "T-09"}, "expansion": {"T-07", "T-08"}}

def one(s, n=320):
    s = " ".join(str(s).split())
    if len(s) <= n: return s
    cut = s[:n - 3]; stop = max(cut.rfind("; "), cut.rfind(". "))        # cut at the end of a clause, never mid-sentence
    return (cut[:stop + 1] if stop > n // 2 else cut) + " ..."

def want(cand, who):
    tid = cand.get("trigger_id")
    if who not in FOR_IDS: return True                                     # drafter, verifier, prep (or none) see all
    if tid not in FOR_IDS[who]: return False
    if tid == "T-07": return (cand.get("for") == "expansion") == (who == "expansion")   # licence growth is expansion's, contraction is risk's
    return True

def trend_lines(tr):
    """(assessed lines, not-assessed lines), copied from the trends file."""
    ok, no = [], []
    for name, s in (tr.get("series") or {}).items():
        if s.get("status") != "assessed": no.append(f"trend not assessed: {name}: {s.get('status')}"); continue
        if name == "deal":      # not a numeric series: say what moved, or that nothing did
            moved = [o for o in s.get("opportunities") or [] if o.get("pushes") or o.get("stage_moves_backward")]
            ok.append(f"trend deal: {s.get('points')} snapshots; " + ("; ".join(f"{o.get('type') or 'opportunity'} {o.get('id')}: close date moved later {count_noun(o.get('pushes'), 'time')} ({o.get('close_date_first')} to {o.get('close_date_last')}), stage moved backward {count_noun(o.get('stage_moves_backward'), 'time')}" for o in moved) or "no close date moved later and no stage moved backward") + " (derived)")
            continue
        f, l, g = s.get("first") or {}, s.get("last") or {}, s.get("gaps") or []
        gaps = "none" if not g else f"{len(g)} (" + "; ".join(f"{x.get('from')} to {x.get('to')}, {x.get('days')} days" for x in g[:2]) + ")"
        ok.append(f"trend {name}: first {f.get('value')} on {f.get('date')}, last {l.get('value')} on {l.get('date')}, change {s.get('change')} {s.get('unit') or ''}, "
                  f"{s.get('points')} readings in the last {s.get('window_days', 'not available')} days, gaps {gaps}, {s.get('direction')} ({s.get('label') or 'derived'})")
        ly = s.get("same_window_last_year")
        if ly: ok.append("trend " + name + " last year: " + (ly.get("sentence") or ly.get("status") or "not available") + " (derived)")
    return ok, no

def sections(aid, acc, who):
    """[(name, [lines], cuttable rank)]; a higher rank is cut first."""
    mem = load_json(f"data/memory/{aid}.json") or AH.write(aid, acc)
    tr = load_json(f"data/trends/{aid}.json"); drafter = who == "drafter"
    tag = (lambda s: "[internal] " + s) if drafter else (lambda s: s)
    na = list(mem.get("not_assessed") or [])
    S = []
    head = [f"History pack for {mem.get('account_name')} ({aid}), for {who or 'all'}"]
    if tr:
        head.append(f"As of {tr.get('as_of')}; history {tr.get('history', mem.get('history'))}; memory built {mem.get('as_of')} with history {mem.get('history')}")
        head.append(("[internal] " if who == "drafter" else "") + f"Direction: {tr.get('direction')}. {tr.get('direction_why') or ''}")
    else:
        head.append(f"As of {mem.get('as_of')}; history {mem.get('history')}")
        head.append("trends: not available (run python3 scripts/compute_trends.py)"); na.append("trends: data/trends file missing")
    S.append(("head", head, 0))
    if tr:
        ok, no = trend_lines(tr); S.append(("trends", ok, 3)); S.append(("trends_no", no, 4))
    cands = [c for c in read_jsonl(f"signals/trend/{today().isoformat()}.candidates.jsonl") if c.get("account_id") == aid and want(c, who)]
    S.append(("cands", [tag(f"trend candidate {c.get('trigger_id')} (shadow, for {c.get('for')}): {c.get('summary')} "
                           f"[evidence {', '.join(str(e.get('date')) for e in (c.get('evidence') or [])[:2])}]") for c in cands], 5))
    S.append(("recur", [tag("recurrence: " + p["recurrence"]) for p in mem.get("past_signals") or []], 6))
    td = mem.get("tasks_done")
    S.append(("done", [f"task done {t.get('id')} {t.get('name')}: closed {t.get('closed')}; {vocab().live_noun} at close "
                       f"{(t.get('at_close') or {}).get('activation_pct')} (snapshot {(t.get('at_close') or {}).get('snapshot_date')}); after "
                       f"{(t.get('after') or {}).get('activation_pct')} (snapshot {(t.get('after') or {}).get('snapshot_date')}, target {(t.get('after') or {}).get('target_date')}); "
                       f"{t.get('label')}. {t.get('note')}" for t in td] if isinstance(td, list) else [], 2))
    tl = mem.get("tasks_left_export")
    S.append(("left", [f"task {t.get('id')} {t.get('name')}: {t.get('text')} ({t.get('label')})" for t in tl] if isinstance(tl, list) else [], 2))
    S.append(("notes", [f"note {n['date']} {n.get('type')} ({'' if str(n.get('author_role') or '').startswith('not available') else str(n.get('author_role')) + ', '}{n['age_days']} days old{', stale' if n.get('stale') else ''}): {n['quote']}"
                        for n in mem.get("notes") or []], 1))        # newest first: the tail is the oldest and goes first
    sb = mem.get("said_before")
    S.append(("said", [f"said before {x['date']} {x['state']}: {x['subject']} (play {x['play']})" for x in sb] if isinstance(sb, list) else [], 1))
    S.append(("inj", [tag(f"possible injection {i['source']} {i['record_id']} {i['date']}: \"{i['quote']}\". {i['line']}") for i in mem.get("possible_injection") or []], 7))
    return S, na

def pack(aid, acc, who=None):
    S, na = sections(aid, acc, who)
    S = [(n, [one(l) for l in ls], r) for n, ls, r in S]
    tail = one("Not assessed: " + ("; ".join(na) if na else "nothing missing for this account"), 700)
    budget = LIMIT - 1                                                       # the not-assessed line; the "left out" line takes one more only if used
    total = lambda: sum(len(ls) for _, ls, _ in S)
    left = 0
    if total() + 1 > LIMIT:
        budget = LIMIT - 2
        order = sorted((s for s in S if s[2]), key=lambda s: s[2])           # cut the lowest rank first, newest items last
        while total() > budget:
            for n, ls, r in order:
                if ls: ls.pop(); left += 1; break
            else: break
    lines = [l for _, ls, _ in S for l in ls] + [tail]
    if left: lines.append(f"({left} older or lower-priority item{'s' if left != 1 else ''} left out to stay within {LIMIT} lines)")
    return lines, left

def main():
    aid = flag(sys.argv, "--account"); who = flag(sys.argv, "--for")
    if not aid: sys.exit(__doc__)
    who = ALIASES.get(who, who)
    if who and who not in ("adoption", "risk", "expansion", "drafter", "verifier", "prep"): sys.exit(f"unknown --for {who}")
    accs = accounts()
    if aid not in accs:
        pr = suggest.pairs_from(accs); hit = suggest.resolve(aid, pr)
        if not hit: sys.exit(f"unknown account {aid}." + (suggest.didyoumean(aid, pr) or " No close match in data/accounts."))
        aid = hit
    lines, left = pack(aid, accs[aid], who)
    if "--json" in sys.argv: print(json.dumps({"account_id": aid, "for": who, "lines": lines, "left_out": left}, indent=1))
    elif "--md" in sys.argv: print("\n".join(("# " + l) if i == 0 else "- " + l for i, l in enumerate(lines)))
    else: print("\n".join(lines))

if __name__ == "__main__":
    main()
