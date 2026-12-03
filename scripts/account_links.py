#!/usr/bin/env python3
"""Which earlier account id is the same customer as an account today, so the CSM's decisions follow a renamed or re-keyed account. No model.

Usage: python3 scripts/account_links.py [--help]      prints each link in words, one per line

An account keeps its id while its row keeps its id (a CRM id column), and an export without an id column gives each name one id for good
(WI-17: scripts/profile_data.py stable_ids, state/account_ids.json). An id still changes when the CRM re-keys an account, or when a
name-only export renames it. The CSM's decisions (actions/history.jsonl), status calls (reviews/status_feedback.jsonl) and the run
records (actions/runs/) are keyed by account id, so without a link a re-keyed account starts again with nothing decided.

A link joins an id that is no longer in the account list to one that is, and comes from one of two places:
  - you said so: config accounts.same_as names the two (by name or id, in either order), written by /feedback
    ("Acme Ltd and Acme Group are the same customer, keep Acme Group"; scripts/feedback_text.py);
  - the same name: an id that left the list and an account in it today carry the same name (case, spacing and punctuation set aside),
    and exactly one account today has that name.
A link is undone by saying the two are different customers (config accounts.keep_separate), or by taking the same_as line out.
Earlier names come from the account lists each run keeps (state/portfolio_changes/), the id registry (state/account_ids.json) and the
names on the decision rows. Nothing is rewritten on disk: readers map an old id to today's id when they read (daily_loop.py,
status_override.py, loop_view.py, portfolio_changes.py).
"""
import json, re, sys
from common import ROOT, load_json, read_jsonl, company

PC_DIR = "state/portfolio_changes"
REGISTRY = "state/account_ids.json"
HISTORY = "actions/history.jsonl"
STATUS_LOG = "reviews/status_feedback.jsonl"
_CACHE = {}


def _n(x):
    return " ".join(re.sub(r"[^\w]+", " ", str(x or "").casefold()).split())


def _current():
    """{account id: name} of the accounts in the list today (data/accounts)."""
    d = ROOT / "data/accounts"
    out = {}
    for p in sorted(d.glob("*.json")) if d.is_dir() else []:
        try: out[p.stem] = (json.loads(p.read_text(encoding="utf-8")) or {}).get("name") or p.stem
        except (OSError, ValueError): out[p.stem] = p.stem
    return out


def _signature():
    parts = []
    for rel in ("data/accounts", PC_DIR, "config/company.json", REGISTRY, HISTORY, STATUS_LOG):
        p = ROOT / rel
        try: st = p.stat(); parts.append((rel, st.st_mtime_ns, st.st_size))
        except OSError: parts.append((rel, None, None))
    return tuple(parts)


def _past_names():
    """{account id: its last known name} for every id on a run's account list or a decision row (the id registry names an id that has no name)."""
    names = {}
    d = ROOT / PC_DIR
    for p in sorted(d.glob("*.json")) if d.is_dir() else []:
        for k, v in ((load_json(f"{PC_DIR}/{p.name}") or {}).get("accounts") or {}).items():
            if (v or {}).get("name"): names[k] = v["name"]
    for f in (HISTORY, STATUS_LOG):
        for r in read_jsonl(f):
            if r.get("account_id") and not names.get(r["account_id"]): names[r["account_id"]] = r.get("account_name")
    reg = {i: nm for nm, i in ((load_json(REGISTRY) or {}).get("ids") or {}).items()}      # a name for an id that has none (a name-only export's id)
    return {k: v or reg.get(k) or k for k, v in names.items()}


def build():
    """{old id: {"to": today's id, "why": "you said" | "same name", "from_name", "to_name"}}."""
    now = _current(); past = _past_names()
    acc = (company() or {}).get("accounts") or {}
    sep = [{_n(x) for x in p} for p in acc.get("keep_separate") or [] if isinstance(p, list)]
    def separate(old, new):
        keys_old = {_n(old), _n(past.get(old))}; keys_new = {_n(new), _n(now.get(new))}
        return any(s & keys_old and s & keys_new for s in sep)
    by_name_now = {}
    for k, v in now.items(): by_name_now.setdefault(_n(v), []).append(k)
    def resolve(x):
        """(current ids, old ids) a name or id points at."""
        nx = _n(x)
        cur = [k for k, v in now.items() if _n(k) == nx or _n(v) == nx]
        old = [k for k, v in past.items() if k not in now and (_n(k) == nx or _n(v) == nx)]
        return cur, old
    out = {}
    for a, b in (acc.get("same_as") or {}).items():
        ca, oa = resolve(a); cb, ob = resolve(b)
        for cur, old in ((cb, oa), (ca, ob)):
            if len(cur) == 1 and old:
                for o in old:
                    if not separate(o, cur[0]):
                        out[o] = {"to": cur[0], "why": "you said", "from_name": past.get(o) or o, "to_name": now[cur[0]]}
    for o, nm in past.items():
        if o in now or o in out: continue
        hit = by_name_now.get(_n(nm)) or []
        if len(hit) == 1 and _n(nm) and not separate(o, hit[0]):
            out[o] = {"to": hit[0], "why": "same name", "from_name": nm, "to_name": now[hit[0]]}
    return out


def links():
    """build(), read once per process while the files it reads are unchanged."""
    sig = _signature()
    if _CACHE.get("sig") != sig: _CACHE["sig"], _CACHE["links"] = sig, build()
    return _CACHE["links"]


def canon(aid):
    """Today's id for an account id (the id itself when it has no link)."""
    l = links().get(aid)
    return l["to"] if l else aid


def rekey(row, key="account_id"):
    """A copy of a row whose account id is today's id; the earlier id and name are kept as was_account_id / was_account_name."""
    l = links().get((row or {}).get(key))
    if not l: return row
    out = {**row, key: l["to"], "was_" + key: row[key]}
    if "account_name" in row: out["account_name"], out["was_account_name"] = l["to_name"], row.get("account_name")
    if isinstance(row.get("evidence_keys"), list):      # a record named by the old id is the same record under the new one (a "wrong" stays closed)
        out["evidence_keys"] = sorted({str(k).replace(row[key], l["to"]) for k in row["evidence_keys"]})
    return out


def lines(lk=None):
    lk = links() if lk is None else lk
    out = []
    for o, l in sorted(lk.items(), key=lambda kv: str(kv[1]["to_name"])):
        how = "you said they are the same customer" if l["why"] == "you said" else "the same name under a new id"
        out.append(f"{l['from_name']} is now {l['to_name']} ({how}): your decisions, parked dates and status calls carry over")
    return out


def main():
    if any(a in ("-h", "--help") for a in sys.argv[1:]): print(__doc__.strip()); return 0
    if sys.argv[1:]: sys.exit(f"unknown option {sys.argv[1]!r}. Use --help.")
    ls = lines()
    print("\n".join(ls) if ls else "No renamed or re-keyed account is linked.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
