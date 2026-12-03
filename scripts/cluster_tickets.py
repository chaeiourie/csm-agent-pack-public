#!/usr/bin/env python3
"""Ticket labels and counts for the expansion-scout.

  python3 scripts/cluster_tickets.py prelabel
      Writes signals/expansion/<today>.ticket_labels.json: every ticket of the last 90 days with
      a keyword guess at its category ("suggested"), its subject and the first words of its body.
      The agent reads each one and sets "label" and "label_source": "agent". A rerun keeps labels
      the agent already set.

  python3 scripts/cluster_tickets.py [--account <id>]
      Counts labelled tickets by account and category and prints, per cluster: ticket ids, how
      many days they span, whether they look like one incident (most of them inside one week)
      and whether one person raised most of them. The agent never counts; it reads this.

Categories are fixed in config/company.json (ticket_categories; optional ticket_category_keywords and ticket_category_fallback steer the keyword guess).
Nothing else is a valid label, except 'unlabelled', which means the scout has not labelled it yet.
"""
import json, os, re, sys
from datetime import timedelta
from common import ROOT, company, today, inbox_rows, parse_date, first_words, flag, vocab
from common import plural as count_noun

WINDOW = 90
UNLABELLED = "unlabelled"      # the label a keyword guess gives when no category's words match: the expansion-scout labels it

def _rule(word):
    """One keyword as a regex. A plain word or phrase matches as a case-insensitive substring; 're:<pattern>' is a regular expression."""
    w = str(word).strip()
    return w[3:] if w.lower().startswith("re:") else re.escape(w.lower())

def derived_keywords(name, definition, stem=""):
    """Keywords for a category that lists none: its name, the short comma- or semicolon-separated phrases of its definition (one to three words), and the
    stem of the company's own word for 'live' when the category's name or definition speaks of it (a category about getting units live)."""
    out = []
    if len(stem) >= 4 and stem in ((name or "") + " " + (definition or "")).lower(): out.append(stem)
    for ph in [name or ""] + re.split(r"[,;:]", definition or ""):
        ph = re.sub(r"\s+", " ", ph.strip().lower())
        if ph and 4 <= len(ph) and len(ph.split()) <= 3 and ph not in out: out.append(ph)
    return out

def guess_rules(cfg=None):
    """[(category, regex)] in the order the company lists them. Words come from config/company.json: ticket_category_keywords (category -> list of words;
    an empty list means 'never guess this one'), else derived from the category's name and definition. Nothing is built into this script."""
    cfg = cfg or company(); cats = cfg.get("ticket_categories") or {}; names = cfg.get("ticket_category_names") or {}
    kw = cfg.get("ticket_category_keywords") or {}; v = vocab(cfg); stem = os.path.commonprefix([v.live_noun.lower(), v.live_word.lower()]); order = [c for c in kw if c in cats] + [c for c in cats if c not in kw]
    rules = []
    for cat in order:
        words = kw[cat] if cat in kw else derived_keywords(names.get(cat) or cat.replace("_", " "), cats[cat], stem)
        if words: rules.append((cat, "|".join(_rule(w) for w in words)))
    return rules

GUESS = guess_rules()       # kept for the scripts that import it; guess() reads the config afresh

def fallback_label(cfg=None):
    """The category a ticket gets when no keyword matches: the company's ticket_category_fallback if it set one, else 'unlabelled'."""
    cfg = cfg or company(); f = cfg.get("ticket_category_fallback")
    return f if f in (cfg.get("ticket_categories") or {}) else UNLABELLED

def guess(subject, cfg=None):
    s = (subject or "").lower(); cfg = cfg or company()
    best, top = None, 0          # the category with the most keyword hits wins; a tie goes to the category listed first (the company's own order)
    for cat, pat in guess_rules(cfg):
        n = len({m.group(0) for m in re.finditer(pat, s)})
        if n > top: best, top = cat, n
    return best or fallback_label(cfg)

def recent_cases(now):
    out = []
    for r in inbox_rows("case") or []:
        d = parse_date(r.get("created"))
        if d and 0 <= (now - d).days <= WINDOW and r.get("id"): out.append({**r, "_date": d})
    return out

def labels_path(now): return ROOT / f"signals/expansion/{now.isoformat()}.ticket_labels.json"

def prelabel():
    now = today(); p = labels_path(now)
    old = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
    out = {}
    for c in recent_cases(now):
        prev = old.get(c["id"], {})
        g = guess(c.get("subject") or c.get("description"))   # an export with no subject column (Intercom-style, body only) is guessed from the body
        out[c["id"]] = {"account_id": c["account_id"], "created": c["_date"].isoformat(), "subject": c.get("subject"),
                        "first_words": first_words(c.get("description", ""), 30), "suggested": g,
                        "label": prev["label"] if prev.get("label_source") in ("agent", "script") else g,
                        "label_source": prev["label_source"] if prev.get("label_source") in ("agent", "script") else "keyword"}
    p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(f"{len(out)} tickets from the last {WINDOW} days -> {p.relative_to(ROOT)} ({sum(1 for v in out.values() if v['label_source'] == 'agent')} already labelled by the agent)")
    cfg = company(); names = cfg.get("ticket_category_names") or {}
    print("allowed labels (id: name, definition):")
    for k, d in cfg["ticket_categories"].items(): print(f"  {k}: {names.get(k, k)}, {d}")
    left = sum(1 for v in out.values() if v["suggested"] == UNLABELLED)
    if left: print(f"{count_noun(left, 'ticket')} {'is' if left == 1 else 'are'} 'unlabelled: for the expansion-scout to label': no category's keywords matched. Read the ticket and set a label; never leave a guess you doubt.")

def unlabelled(now=None):
    """How many tickets of the window have no final label (agent or script): a missing labels file leaves all of them."""
    now = now or today(); p = labels_path(now)
    labels = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
    return sum(1 for c in recent_cases(now) if labels.get(c["id"], {}).get("label_source") not in ("agent", "script"))

def clusters(now=None, cfg=None):
    """{account_id: {category: {count, ticket_ids, tickets, span_days, one_incident, one_author, label_sources}}}"""
    now = now or today(); cfg = cfg or company(); ex = cfg["expansion"]; p = labels_path(now)
    labels = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
    cats = set(cfg["ticket_categories"]); out = {}
    for c in recent_cases(now):
        lab = labels.get(c["id"], {"label": guess(c.get("subject") or c.get("description"), cfg), "label_source": "keyword (labels file missing)"})
        if lab["label"] == UNLABELLED: continue          # no category fits yet: it counts toward no pattern until the scout labels it
        if lab["label"] not in cats: raise SystemExit(f"STOP: ticket {c['id']} has label '{lab['label']}', which is not in config ticket_categories. Fix the labels file.")
        out.setdefault(c["account_id"], {}).setdefault(lab["label"], []).append({**c, "_src": lab["label_source"]})
    res = {}
    for aid, by in out.items():
        for cat, ts in by.items():
            ts.sort(key=lambda t: t["_date"]); n = len(ts)
            densest = max(sum(1 for u in ts if timedelta(0) <= u["_date"] - t["_date"] <= timedelta(days=ex["incident_window_days"])) for t in ts)
            authors = {}
            for t in ts: authors[t.get("contact_email") or "unknown"] = authors.get(t.get("contact_email") or "unknown", 0) + 1
            res.setdefault(aid, {})[cat] = {"count": n, "ticket_ids": [t["id"] for t in ts], "span_days": (ts[-1]["_date"] - ts[0]["_date"]).days,
                "tickets": [{"id": t["id"], "created": t["_date"].isoformat(), "subject": t.get("subject"), "priority": t.get("priority")} for t in ts],
                "most_in_one_week": densest, "one_incident": n >= 3 and densest / n >= ex["incident_share"],
                "one_author": n >= 3 and max(authors.values()) / n >= ex["one_author_share"],
                "label_sources": sorted({t["_src"] for t in ts})}
    return res

if __name__ == "__main__":
    __import__("common").stop_if_killed()      # the shared kill-switch check (WI-15)
    if len(sys.argv) > 1 and sys.argv[1] == "prelabel": prelabel(); sys.exit(0)
    only = flag(sys.argv, "--account"); res = clusters()
    for aid, by in sorted(res.items()):
        if only and aid != only: continue
        for cat, c in sorted(by.items(), key=lambda x: -x[1]["count"]):
            if not only and c["count"] < 3: continue
            notes = (["LOOKS LIKE ONE INCIDENT: %d of %d inside one week" % (c["most_in_one_week"], c["count"])] if c["one_incident"] else []) + (["one person raised most of them"] if c["one_author"] else [])
            print(f"{aid} {cat}: {c['count']} tickets in {WINDOW} days, spanning {c['span_days']} days; ids {', '.join(c['ticket_ids'])}" + (f"  [{'; '.join(notes)}]" if notes else "") + f"  labels: {', '.join(c['label_sources'])}")
