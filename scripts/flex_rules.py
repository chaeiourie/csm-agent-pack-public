#!/usr/bin/env python3
"""The rules for a column no field's alias names (a new or renamed column in an export). One module, used by profile_data (what is read),
accept_data (the mapping pack and the CSM's confirmation) and the eval. No model is involved here.

  classify(source, header, values, fields, ctx)   -> one decision dict for one column, see below
  scan_file(...)                                   -> the decisions for every unmapped column of one file
  shape_of(values, ctx)                            -> what the values look like (date, number, percentage, email, id, small_set, url, text, empty)
  shape_fits(field, shape)                         -> does that shape suit that field
  withheld(header, values)                         -> the instruction-like phrases (scripts/injection.py) in a header or its values

A decision is {"decision": "auto" | "pack" | "extra" | "withheld", "field": "source.field" or None, "score", "second", "shape", "why"}.
  auto      the header names ONE field clearly (word overlap after synonyms, no other field or column ties) and the values have that field's
            shape. The column is used, labelled "assumed", until the CSM confirms it.
  pack      everything else that is not withheld: it goes into the mapping pack for the data-mapper agent, which only proposes.
  extra     (set by accept_data) the CSM or the agent left it as context: kept on the account record, read by no rule.
  withheld  the header or a value reads like an instruction: never shown to an agent, never stored as a value.
Every threshold, synonym group and expected shape is in config/data_contract.json "flex": nothing here is a company's.
"""
import re
from pathlib import Path
from common import parse_date, num

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
_URL = re.compile(r"^(https?://|www\.)\S+$|^[\w-]+(\.[\w-]+)+/?$", re.I)
_BOOL = {"yes", "no", "true", "false", "y", "n", "1", "0", "t", "f"}
_ABBR = {"cert": "certificate", "exp": "expiry", "expiration": "expiry", "dt": "date", "no": "number", "num": "number", "nbr": "number", "acct": "account", "acc": "account",
         "org": "organisation", "organization": "organisation", "mgr": "manager", "lic": "licence", "license": "licence", "licenses": "licences", "qty": "quantity", "amt": "amount",
         "yr": "year", "emp": "employees", "emps": "employees", "cust": "customer", "pct": "percent", "avg": "average", "cnt": "count", "ct": "count", "val": "value"}

def flex_cfg(contract):
    return (contract or {}).get("flex") or {}

def tokens(header, stop=()):
    """Words of a header: camelCase and snake_case split, a '__c' suffix and brackets dropped, abbreviations spelled out, plurals set aside."""
    h = re.sub(r"\([^)]*\)", " ", str(header or "")).strip()
    h = re.sub(r"__(c|gc)$", "", h, flags=re.I)
    h = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", h)
    allt = []
    for t in re.findall(r"[a-z0-9]+", h.lower()):
        t = _ABBR.get(t, t)
        if len(t) > 3 and t.endswith("s") and not t.endswith("ss"): t = t[:-1]
        if t: allt.append(t)
    return [t for t in allt if t not in stop] or allt      # a name made only of stopwords ('Date') keeps them

def _groups(cfg):
    """token -> group id, so 'recurring' and 'contract' count as the same word. A word in two groups is left in the first."""
    g = {}
    for i, grp in enumerate(cfg.get("synonyms") or []):
        for w in grp:
            for t in tokens(w): g.setdefault(t, i)
    return g

def overlap(a, b, grp):
    """Share of words two names have in common (synonym groups counted as one word), over the longer name: 1.0 means the same words."""
    ka = {("g%d" % grp[t]) if t in grp else t for t in a}; kb = {("g%d" % grp[t]) if t in grp else t for t in b}
    if not ka or not kb: return 0.0
    return len(ka & kb) / max(len(ka), len(kb))

def name_score(header, field, aliases, cfg):
    """The best overlap of this header with the field's own name or any alias in the contract and the stack files."""
    stop = set(cfg.get("stopwords") or []); grp = _groups(cfg); h = tokens(header, stop)
    best = 0.0
    for n in [field.replace("_", " ")] + list(aliases or []):
        s = overlap(h, tokens(n, stop), grp)
        if s > best: best = s
    return round(best, 3)

# ------------------------------------------------------------------ shapes
def _share(vals, test):
    return sum(1 for v in vals if test(v)) / len(vals) if vals else 0.0

def shape_of(values, cfg=None, join_ids=None):
    """What the values look like: {"shape", "fill", "distinct", "detail"}. Looks at the first 200 filled values; never at the whole column."""
    cfg = cfg or {}; floor = cfg.get("shape_min_share", 0.8)
    allv = [str(v).strip() if v is not None else "" for v in values]
    vals = [v for v in allv if v][:200]
    fill = round(len([v for v in allv if v]) / len(allv), 2) if allv else 0.0
    if not vals or fill < 0.05: return {"shape": "empty", "fill": fill, "distinct": 0, "detail": "no values" if not vals else "almost no values"}
    distinct = len(set(vals))
    if join_ids and _share(vals, lambda v: re.sub(r"\s+", "", v).upper() in join_ids) >= 0.6 and distinct >= 2:
        return {"shape": "id_joins", "fill": fill, "distinct": distinct, "detail": "values match the account list's ids"}
    if _share(vals, lambda v: bool(_EMAIL.match(v))) >= floor: return {"shape": "email", "fill": fill, "distinct": distinct, "detail": "email addresses"}
    if _share(vals, lambda v: v.endswith("%") and num(v[:-1]) is not None) >= floor:
        n = [num(v[:-1]) for v in vals if v.endswith("%") and num(v[:-1]) is not None]
        return {"shape": "percentage", "fill": fill, "distinct": distinct, "detail": f"{min(n):g}% to {max(n):g}%"}
    if _share(vals, lambda v: num(v) is not None) >= floor:      # a plain run of digits is a number here, never an Excel serial or a Unix time: a date column that is one goes to the pack
        n = [num(v) for v in vals if num(v) is not None]
        return {"shape": "number", "fill": fill, "distinct": distinct, "detail": f"{min(n):g} to {max(n):g}" + (", whole numbers" if all(float(x).is_integer() for x in n) else "")}
    if _share(vals, lambda v: parse_date(v) is not None) >= floor:
        d = sorted(parse_date(v) for v in vals if parse_date(v))
        return {"shape": "date", "fill": fill, "distinct": distinct, "detail": f"{d[0].isoformat()} to {d[-1].isoformat()}"}
    if _share(vals, lambda v: bool(_URL.match(v))) >= floor: return {"shape": "url", "fill": fill, "distinct": distinct, "detail": "web addresses"}
    if len(allv) >= 4 and distinct <= 8 and (distinct * 2 <= len(vals) or all(v.lower() in _BOOL for v in vals)):
        return {"shape": "small_set", "fill": fill, "distinct": distinct, "detail": "a small set of values: " + ", ".join(sorted(set(vals))[:8])}
    return {"shape": "text", "fill": fill, "distinct": distinct, "detail": "free text or names"}

def expected_shape(field, cfg):
    """The shape a field's values should have, from the contract's flex.shapes ('date' for any date field)."""
    import profile_data
    if profile_data.is_date_field(field): return "date"
    for shape, fs in (cfg.get("shapes") or {}).items():
        if field in fs: return shape
    return "text"

def shape_fits(field, shape, cfg):
    """Does a column of this shape suit this field? An id column suits an id field; a small set suits a set or a yes/no; text suits text only."""
    want = expected_shape(field, cfg)
    if shape == "empty": return False
    if want == "id": return shape in ("id_joins", "text", "number", "small_set")
    if want == "number": return shape in ("number", "percentage") if field.endswith(("_pct", "_share")) else shape == "number"
    if want == "percentage": return shape in ("percentage", "number")
    if want == "small_set": return shape in ("small_set", "text")
    if want == "text": return shape in ("text", "small_set", "url", "email")
    return shape == want

def sample_values(values, cfg, shape):
    """Up to a few short examples for the data-mapper: never an email address, never more than a few characters of free text."""
    n, k = cfg.get("sample_values", 3), cfg.get("sample_chars", 40)
    vals = [str(v).strip() for v in values if str(v or "").strip()]
    if shape in ("email", "id_joins"): return []
    seen, out = set(), []
    for v in vals:
        v = re.sub(r"\S+@\S+", "<email>", v)[:k]
        if v not in seen: seen.add(v); out.append(v)
        if len(out) >= n: break
    return out

# ------------------------------------------------------------------ injection
def withheld(header, values):
    """The instruction-like phrases found in a header or in the first values of its column (scripts/injection.py)."""
    import injection
    hit = injection.flags(header)
    if hit: return {"where": "header", "flags": hit}
    for v in list(values)[:200]:
        f = injection.flags(v)
        if f: return {"where": "values", "flags": f}
    return None

# ------------------------------------------------------------------ the decision
def classify(source, header, values, fields, ctx):
    """One decision for one unmapped column.
    fields: {field: {"aliases": [...], "need": ...}} of THIS source (the merged contract and stack); ctx: {"cfg": flex block, "open": {field: True if no column is mapped},
    "join_ids": set, "rivals": {header: {field: score}} of the file's other unmapped columns}."""
    cfg = ctx["cfg"]; open_f = ctx.get("open") or {}
    w = withheld(header, values)
    if w: return {"decision": "withheld", "field": None, "score": 0, "second": 0, "shape": None, "why": f"the {w['where']} reads like an instruction ({', '.join(w['flags'])[:80]}): never shown to an agent or kept as a value", "flags": w["flags"]}
    sh = shape_of(values, cfg, ctx.get("join_ids"))
    scores = {f: name_score(header, f, spec.get("aliases"), cfg) for f, spec in fields.items() if spec.get("need") != "write_target"}
    ranked = sorted(scores.items(), key=lambda x: -x[1])
    best_f, best = ranked[0] if ranked else (None, 0.0)
    second = ranked[1][1] if len(ranked) > 1 else 0.0
    out = {"decision": "pack", "field": f"{source}.{best_f}" if best_f and best >= cfg.get("candidate_min_score", 0.34) else None, "score": best, "second": second, "shape": sh["shape"],
           "candidates": [{"field": f"{source}.{f}", "score": s} for f, s in ranked[:3] if s >= cfg.get("candidate_min_score", 0.34)]}
    if best_f is None or best < cfg.get("auto_min_score", 0.67): out["why"] = "no field's name is a clear match" if best < cfg.get("candidate_min_score", 0.34) else "the name is only a partial match"; return out
    if best_f in (cfg.get("never_auto") or []): out["why"] = f"{best_f} is never mapped by a rule: a person decides"; return out
    if not open_f.get(best_f, False): out["why"] = f"{source}.{best_f} already has a column"; return out
    if best - second < cfg.get("auto_margin", 0.25): out["why"] = f"ambiguous: {source}.{best_f} ({best}) and another field ({second}) fit the name about equally"; return out
    rival = max([r.get(best_f, 0) for h, r in (ctx.get("rivals") or {}).items() if h != header] or [0])
    if rival >= best - cfg.get("auto_margin", 0.25) / 2: out["why"] = f"ambiguous: another column in this file names {best_f} about as well"; return out
    if not shape_fits(best_f, sh["shape"], cfg): out["why"] = f"the name fits {best_f} but the values do not look like it ({sh['detail']})"; return out
    out.update(decision="auto", field=f"{source}.{best_f}", why=f"name matches {source}.{best_f} ({best}, next best {second}) and the values are {sh['shape']} ({sh['detail']})")
    return out

def scan_file(source_fields, headers, rows, ctx, skip=()):
    """Decisions for every column in `headers` (the file's unmapped ones) against every source that reads the file.
    source_fields: {source: {field: {"aliases", "need"}}} (only fields with no column yet are 'open' in ctx["open_by_source"]).
    Returns {header: decision}. A header two sources both want goes to the one with the better score, and only one column maps to a field."""
    cfg = ctx["cfg"]; out = {}
    vals = {h: [r.get(h, "") for r in rows] for h in headers}
    rivals = {}
    for h in headers:
        r = {}
        for s, fields in source_fields.items():
            for f, spec in fields.items():
                if spec.get("need") != "write_target": r[(s, f)] = name_score(h, f, spec.get("aliases"), cfg)
        rivals[h] = r
    for h in headers:
        if h in skip: continue
        best = None
        for s, fields in source_fields.items():
            c = {**ctx, "open": (ctx.get("open_by_source") or {}).get(s, {}),
                 "rivals": {x: {f: sc for (ss, f), sc in rv.items() if ss == s} for x, rv in rivals.items()}}
            d = classify(s, h, vals[h], fields, c)
            if d["decision"] == "withheld": best = d; break
            key = (d["decision"] == "auto", d["score"])
            if best is None or key > (best["decision"] == "auto", best["score"]): best = d
        if best: out[h] = best
    # one column per field: when two auto decisions want the same field, the better score keeps it and the other goes to the pack
    taken = {}
    for h, d in sorted(out.items(), key=lambda x: -x[1]["score"]):
        if d["decision"] != "auto": continue
        if d["field"] in taken:
            d.update(decision="pack", why=f"ambiguous: column {taken[d['field']]!r} names {d['field']} at least as well")
        else: taken[d["field"]] = h
    return out
