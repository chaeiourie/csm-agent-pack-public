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
  - the same name, at once: an id that was on the account list of the run just before and has left it today, while exactly one account
    today carries the same name (case, spacing and punctuation set aside). The link is then kept in state/account_links.json, so it holds
    on later days. An id that left on an earlier run (a customer that churned and came back months later, or another company with the
    same name) is never linked by itself: portfolio_changes.py says it may be the same customer and how to link it in words.
A link is undone by saying the two are different customers (config accounts.keep_separate), or by taking the same_as line out.
Earlier names come from the account lists each run keeps (state/portfolio_changes/), the id registry (state/account_ids.json) and the
names on the decision rows. Nothing is rewritten on disk: readers map an old id to today's id when they read (daily_loop.py,
status_override.py, loop_view.py, portfolio_changes.py).
"""
import json, re, sys
from common import ROOT, load_json, read_jsonl, company, today

PC_DIR = "state/portfolio_changes"
REGISTRY = "state/account_ids.json"
STORED = "state/account_links.json"      # same-name links found on the run an id left, kept so they hold on later days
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
    for rel in ("data/accounts", PC_DIR, "config/company.json", REGISTRY, HISTORY, STATUS_LOG, STORED):
        p = ROOT / rel
        try: st = p.stat(); parts.append((rel, st.st_mtime_ns, st.st_size))
        except OSError: parts.append((rel, None, None))
    return tuple(parts) + (today().isoformat(),)


LAST_SEEN = {}

def _prev_ids():
    """The ids on the account list of the newest run before today (state/portfolio_changes/<date>.json), or an empty set."""
    d = ROOT / PC_DIR; day = today().isoformat()
    files = sorted(p.stem for p in d.glob("*.json") if re.fullmatch(r"\d{4}-\d{2}-\d{2}", p.stem) and p.stem < day) if d.is_dir() else []
    return set(((load_json(f"{PC_DIR}/{files[-1]}.json") or {}).get("accounts") or {})) if files else set()


def _past_names():
    """{account id: its last known name} for every id on a run's account list or a decision row (the id registry names an id that has no name).
    LAST_SEEN gets the last run date each id was on a list."""
    names = {}; LAST_SEEN.clear()
    d = ROOT / PC_DIR
    for p in sorted(d.glob("*.json")) if d.is_dir() else []:
        for k, v in ((load_json(f"{PC_DIR}/{p.name}") or {}).get("accounts") or {}).items():
            if (v or {}).get("name"): names[k] = v["name"]
            LAST_SEEN[k] = p.stem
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
    stored = (load_json(STORED) or {}).get("links") or {}
    for o, s in stored.items():      # same-name links found on the day the old id left
        t = (s or {}).get("to")
        if o in now or o in out or t not in now or separate(o, t): continue
        out[o] = {"to": t, "why": "same name", "from_name": s.get("from_name") or past.get(o) or o, "to_name": now[t]}
    prev = _prev_ids()
    for o, nm in past.items():
        if o in now or o in out or o not in prev: continue      # only an id that was on the run just before and left today
        hit = by_name_now.get(_n(nm)) or []
        if len(hit) == 1 and _n(nm) and not separate(o, hit[0]):
            out[o] = {"to": hit[0], "why": "same name", "from_name": nm, "to_name": now[hit[0]]}
    return out


def same_name_unlinked(lk=None):
    """[{old_id, name, new_id, last_seen}]: an id that left on an earlier run (not the one just before), with no link, whose name exactly one
    account today carries. Never linked by itself; portfolio_changes.py says it in words."""
    lk = links() if lk is None else lk
    now = _current(); past = _past_names(); by = {}
    for k, v in now.items(): by.setdefault(_n(v), []).append(k)
    out = []
    for o, nm in sorted(past.items()):
        hit = by.get(_n(nm)) or []
        if o in now or o in lk or len(hit) != 1 or not _n(nm): continue
        out.append({"old_id": o, "name": now[hit[0]], "new_id": hit[0], "last_seen": LAST_SEEN.get(o) or "not available"})
    return out


def record(day=None):
    """Keep today's same-name links in state/account_links.json, so they hold once the old id is no longer on the run just before."""
    lk = {o: l for o, l in links().items() if l["why"] == "same name"}
    st = load_json(STORED) or {}; have = st.get("links") or {}; new = False
    for o, l in lk.items():
        if have.get(o, {}).get("to") != l["to"]: have[o] = {"to": l["to"], "from_name": l["from_name"], "since": day or today().isoformat()}; new = True
    if new:
        p = ROOT / STORED; p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"_about": "same-name links found on the run an account id left (scripts/account_links.py); undo with '<A> and <B> are different customers'", "links": have}, indent=1) + "\n", encoding="utf-8")


def links():
    """build(), read once per process while the files it reads are unchanged."""
    sig = _signature()
    if _CACHE.get("sig") != sig: _CACHE["sig"], _CACHE["links"] = sig, build()
    return _CACHE["links"]


def canon(aid):
    """Today's id for an account id (the id itself when it has no link)."""
    l = links().get(aid)
    return l["to"] if l else aid


def _swap_key(k, old, new):
    """An evidence key 'source|record id' whose record id IS the old account id gets the new one; any other key is left exactly as it is
    (an id that only appears inside another token is never rewritten)."""
    src, sep, rec = str(k).partition("|")
    return f"{src}|{new}" if sep and rec == old else str(k)


def rekey(row, key="account_id"):
    """A copy of a row whose account id is today's id; the earlier id and name are kept as was_account_id / was_account_name."""
    l = links().get((row or {}).get(key))
    if not l: return row
    out = {**row, key: l["to"], "was_" + key: row[key]}
    if "account_name" in row: out["account_name"], out["was_account_name"] = l["to_name"], row.get("account_name")
    if isinstance(row.get("evidence_keys"), list):      # a record named by the old id is the same record under the new one (a "wrong" stays closed)
        out["evidence_keys"] = sorted({_swap_key(k, row[key], l["to"]) for k in row["evidence_keys"]})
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
