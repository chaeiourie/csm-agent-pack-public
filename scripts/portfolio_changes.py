#!/usr/bin/env python3
"""What changed in the account list since the last run: accounts that arrived, accounts that left, renames and segment moves. No model.

Usage: python3 scripts/portfolio_changes.py [--help]      -> state/portfolio_changes/<today>.json, and prints the changes in words

The daily ranking (scripts/rank_actions.py) writes it on every run, so an account that leaves the export is said once, by name, instead
of silently dropping out of every view. Each file keeps the account list of that run; the next run compares against the newest earlier file.
An account that left and one that arrived under a link (the same name under a new id, or the CSM's "<A> and <B> are the same customer";
scripts/account_links.py) is listed once as relinked: its decisions, parked dates and status calls carry over to the new id. A link is
undone by saying "<A> and <B> are different customers". A left/arrived pair with the same name that is not linked (more than one account
has that name, or the CSM said they differ) stays a possible id change.
It changes nothing in data/ and writes to no outside system.
"""
import json, re, sys
from common import ROOT, today, load_json, accounts

DIR = "state/portfolio_changes"


def _norm(n): return " ".join(re.sub(r"[^\w]+", " ", str(n or "").casefold()).split())


def previous(day):
    d = ROOT / DIR
    files = sorted(p.stem for p in d.glob("*.json")) if d.is_dir() else []
    files = [f for f in files if re.fullmatch(r"\d{4}-\d{2}-\d{2}", f) and f < day]
    return (files[-1], load_json(f"{DIR}/{files[-1]}.json") or {}) if files else (None, {})


def build(day=None, accs=None):
    day = day or today().isoformat(); accs = accounts() if accs is None else accs
    now = {k: {"name": a.get("name"), "segment": a.get("segment")} for k, a in sorted(accs.items())}
    pdate, prev = previous(day); before = prev.get("accounts") or {}
    out = {"date": day, "previous_date": pdate, "accounts": now, "added": [], "left": [], "renamed": [], "segment_changed": [], "possible_id_change": [], "relinked": []}
    if not pdate:
        out["note"] = "first record of the account list: nothing to compare with yet"
        return out
    out["added"] = [{"account_id": k, "name": v["name"]} for k, v in now.items() if k not in before]
    out["left"] = [{"account_id": k, "name": v.get("name")} for k, v in sorted(before.items()) if k not in now]
    out["renamed"] = [{"account_id": k, "from": before[k].get("name"), "to": v["name"]} for k, v in now.items() if k in before and before[k].get("name") != v["name"]]
    out["segment_changed"] = [{"account_id": k, "name": v["name"], "from": before[k].get("segment"), "to": v["segment"]} for k, v in now.items() if k in before and before[k].get("segment") != v["segment"]]
    try:
        import account_links; lk = account_links.links()
    except Exception: lk = {}
    for l in list(out["left"]):
        t = (lk.get(l["account_id"]) or {}).get("to")
        if t and t in now:
            out["left"].remove(l); out["added"] = [a for a in out["added"] if a["account_id"] != t]
            out["relinked"].append({"old_id": l["account_id"], "new_id": t, "from": l["name"], "to": now[t]["name"], "why": lk[l["account_id"]]["why"]})
    try:
        out["possible_same_customer"] = [x for x in account_links.same_name_unlinked(lk) if x["new_id"] in {a["account_id"] for a in out["added"]}]
    except Exception: out["possible_same_customer"] = []
    for l in out["left"]:
        for a in out["added"]:
            if _norm(l["name"]) and _norm(l["name"]) == _norm(a["name"]):
                out["possible_id_change"].append({"name": a["name"], "old_id": l["account_id"], "new_id": a["account_id"]})
    return out


def lines(ch):
    """The changes in words, one per line (empty when nothing changed)."""
    if not ch or not ch.get("previous_date"): return []
    seg = lambda s: str(s or "not available").replace("_", " ")
    out = [f"{x['name']} left your account list (it was there on {ch['previous_date']}); its history and any recovery plan are kept" for x in ch.get("left") or []]
    out += [f"{x['name']} is new in your account list" for x in ch.get("added") or []]
    out += [f"{x['from']} is now named {x['to']}" for x in ch.get("renamed") or []]
    out += [f"{x['name']} moved from {seg(x['from'])} to {seg(x['to'])}" for x in ch.get("segment_changed") or []]
    out += [f"{x['from']} is now {x['to']} under a new id ({x['old_id']} -> {x['new_id']}" + (", you said they are one customer" if x.get("why") == "you said" else ", same name")
            + f"): your decisions, parked dates and status calls carry over. If they are different customers, say '{x['from']} and {x['to']} are different customers'"
            for x in ch.get("relinked") or []]
    out += [f"{x['name']} is new in your list, and an account with the same name ({x['old_id']}) was last in it on {x['last_seen']}: possibly the same"
            f" customer, so nothing was linked. If it is, say '{x['old_id']} and {x['name']} are the same customer'" for x in ch.get("possible_same_customer") or []]
    out += [f"{x['name']} left under one id and came back under another ({x['old_id']} -> {x['new_id']}): possibly the same customer; its earlier history stays under the old id" for x in ch.get("possible_id_change") or []]
    return out


def write(day=None):
    ch = build(day); p = ROOT / DIR / f"{ch['date']}.json"; p.parent.mkdir(parents=True, exist_ok=True)
    try:
        import account_links; account_links.record(ch["date"])      # a same-name link found today keeps holding on later days
    except Exception: pass
    p.write_text(json.dumps(ch, indent=1) + "\n", encoding="utf-8")
    return ch


def main():
    if any(a in ("-h", "--help") for a in sys.argv[1:]): print(__doc__.strip()); return 0
    if sys.argv[1:]: sys.exit(f"unknown option {sys.argv[1]!r}. Use --help.")
    ch = write(); ls = lines(ch)
    print("\n".join(ls) if ls else (ch.get("note") or f"No change in the account list since {ch['previous_date']}."))
    return 0


if __name__ == "__main__":
    sys.exit(main())
