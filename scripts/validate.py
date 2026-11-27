#!/usr/bin/env python3
"""Check signal files before anything downstream trusts them.

Usage: python3 scripts/validate.py <file.jsonl> [more files]
Exits 1 and lists every problem if any line is invalid. No dependencies.
"""
import json, re, sys
from pathlib import Path
from common import ROOT, contract as _contract

REQUIRED = ["signal_id", "account_id", "segment", "agent", "trigger_id", "severity", "summary", "evidence", "confidence", "status"]
SEVERITY = {"info", "low", "medium", "high"}
STATUS = {"candidate", "confirmed", "downgraded", "dismissed"}

def RUN_DATE():
    """The run date (the pinned or computed 'as of' date), as text; '' when it cannot be read, in which case no date is judged late."""
    try:
        from common import today
        return today().isoformat()
    except Exception: return ""

PLACEHOLDER = re.compile(r"\bNone\s*%|\(None\b|\bn/a\s+of\b|\bof\s+n/a\b|\bn/a\s*%|\bnan\s*%|\bNone\s+(points|licensed|of\s+\d)")

def check(sig, known_accounts, known_triggers):
    errs = []
    for k in REQUIRED:
        if k not in sig: errs.append(f"missing field '{k}'")
    if errs: return errs
    if sig["account_id"] not in known_accounts: errs.append(f"unknown account_id {sig['account_id']}")
    tid = sig["trigger_id"]
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]*", str(sig["signal_id"])): errs.append(f"signal_id {sig['signal_id']!r} is not slug-safe (letters, digits, dot, underscore, colon, hyphen; no spaces)")
    if tid not in known_triggers and not re.fullmatch(r"[A-Z]-(00|TREND|BAND)|X-(NEW|INJECTION|NOTE|REVIEW)|T-0[1-9]|W-0[1-6]|Q-(0[1-9]|1[0-7])", tid): errs.append(f"unknown trigger_id {tid}")
    if sig["severity"] not in SEVERITY: errs.append(f"severity must be one of {sorted(SEVERITY)}")
    if sig["status"] not in STATUS: errs.append(f"status must be one of {sorted(STATUS)}")
    if sig["segment"] not in ("white_glove", "scale"): errs.append("segment must be white_glove or scale")
    if sig["confidence"] not in (0.5, 0.75, 1.0): errs.append("confidence must be 0.5, 0.75 or 1.0")
    ev = sig["evidence"]
    if not isinstance(ev, list) or not ev: errs.append("no evidence: a signal without evidence is not allowed")
    else:
        for i, e in enumerate(ev):
            for k in ("source", "date", "quote"):
                if not e.get(k): errs.append(f"evidence[{i}] missing '{k}'")
            d = str(e.get("date") or "")
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", d) and d > RUN_DATE(): errs.append(f"evidence[{i}] date {d} is after the run date {RUN_DATE()}: an evidence date is the record's own date or \"not available\", never a future date")
            if len(str(e.get("quote", "")).split()) > 40: errs.append(f"evidence[{i}] quote is over 40 words")
    # a missing value printed inside a sentence ("active n/a of 180 licensed (None%)"): a script wrote a placeholder where it should say "not available"
    for where, text in [("summary", sig.get("summary"))] + [(f"evidence[{i}] quote", e.get("quote")) for i, e in enumerate(ev if isinstance(ev, list) else []) if isinstance(e, dict)]:
        hit = PLACEHOLDER.search(str(text or ""))
        if hit: errs.append(f"{where} prints a missing value inside a sentence ({hit.group(0)!r}): write \"not available\" or leave the measure out")
    # Optional fields. "for" and "shadow" belong to the trend script's shadow candidates (docs/HISTORY.md section 5).
    if "for" in sig and sig["for"] not in ("adoption", "risk", "expansion"): errs.append("'for' must be adoption, risk or expansion")
    if "shadow" in sig and not isinstance(sig["shadow"], bool): errs.append("'shadow' must be true or false")
    if re.fullmatch(r"T-0[1-9]", tid) and sum(1 for e in ev if isinstance(e, dict) and e.get("date")) < 2:   # a trend rests on two dated points
        errs.append("a T- signal needs at least two dated evidence entries")
    # A win (docs/WINS.md): "kind": "win"; two dated points, except W-04 and W-05, which may rest on the dated record.
    if re.fullmatch(r"W-0[1-6]", tid):
        if sig.get("kind") != "win": errs.append("a W- signal needs \"kind\": \"win\"")
        if sum(1 for e in ev if isinstance(e, dict) and e.get("date")) < (1 if tid in ("W-04", "W-05") else 2):
            errs.append("a W- signal needs at least two dated evidence entries (W-04 and W-05: the dated record)")
    # A quiet-risk indicator (docs/GREEN_CHURN.md): "kind": "watch", a family, points, dated evidence. Never a risk signal.
    if re.fullmatch(r"Q-(0[1-9]|1[0-7])", tid):
        if sig.get("kind") != "watch": errs.append("a Q- signal needs \"kind\": \"watch\"")
        if sig.get("family") not in ("relationship", "engagement", "usage", "commercial"): errs.append("a Q- signal needs family relationship, engagement, usage or commercial")
        if not isinstance(sig.get("points"), int) or isinstance(sig.get("points"), bool) or sig["points"] < 1: errs.append("a Q- signal needs whole-number points of at least 1")
        for i, e in enumerate(ev if isinstance(ev, list) else []):
            if isinstance(e, dict) and not e.get("record_id"): errs.append(f"evidence[{i}] missing 'record_id'")
    if re.fullmatch(r"Q-(0[1-9]|1[0-7])", tid):
        if "doubt" in sig and not isinstance(sig["doubt"], str): errs.append("'doubt' must be a string")
        if "judgement_reason" in sig and not isinstance(sig["judgement_reason"], str): errs.append("'judgement_reason' must be a string")
        if "also_open" in sig and not (isinstance(sig["also_open"], list) and all(isinstance(x, str) for x in sig["also_open"])): errs.append("'also_open' must be a list of trigger ids")
    if sig["status"] in ("downgraded", "dismissed") and not sig.get("judgement_reason"): errs.append("a downgraded or dismissed signal needs judgement_reason")
    if tid == "X-NEW" and "hypothesis" not in sig["summary"].lower(): errs.append("an X-NEW signal must be labelled a hypothesis in its summary")
    if tid == "X-NOTE" and sig["status"] == "confirmed": errs.append("an X-NOTE row is dismissed or re-filed under the trigger the note shows; it is never confirmed as it stands")
    if "from_candidate" in sig and not isinstance(sig["from_candidate"], str): errs.append("from_candidate must be a signal id")
    return errs

NUMS = lambda t: set(re.findall(r"\d+(?:\.\d+)?", t))

def number_drift(path):
    """Same rule as the risk, adoption and expansion run evals: a rewritten summary may not carry a number that is not in
    the script's candidate, the account's metrics and record (and, for expansion, the account's call transcripts)."""
    path = Path(path); kind = path.parent.name
    cf = path.with_name(path.name.replace(".jsonl", ".candidates.jsonl"))
    if kind not in ("risk", "adoption", "expansion") or ".candidates." in path.name or not cf.is_file(): return []
    rows = lambda p: [json.loads(l) for l in p.read_text().splitlines() if l.strip()]
    cands = {c["signal_id"]: c for c in rows(cf)}; out = []
    # A shadow trend candidate is script output too: an analyst who cites one as supporting evidence may quote its figures.
    # (every analyst had to strip the trend's own numbers out of the summary to pass.)
    tf = ROOT / "signals/trend" / cf.name
    trend = {}
    for t in (rows(tf) if tf.is_file() else []): trend[t["account_id"]] = trend.get(t["account_id"], "") + json.dumps(t)
    for s in rows(path):
        i = s.get("signal_id")
        if i not in cands: continue
        a = cands[i]["account_id"]; mf, af = ROOT / "data/metrics" / f"{a}.json", ROOT / "data/accounts" / f"{a}.json"
        if not (mf.is_file() and af.is_file()): continue
        if kind == "expansion":
            rec = json.loads(af.read_text())
            calls = "".join((ROOT / c["transcript"]).read_text() for c in rec.get("calls") or [] if (ROOT / c["transcript"]).is_file())
            ok = NUMS(json.dumps(cands[i]) + mf.read_text() + json.dumps(rec) + calls + trend.get(a, ""))
        else:
            ok = NUMS("".join(json.dumps(c) for c in cands.values() if c["account_id"] == a) + mf.read_text() + af.read_text() + trend.get(a, ""))
        extra = sorted(NUMS(str(s.get("summary", ""))) - ok)
        if extra: out.append((i, extra))
    return out

def main(paths):
    contract = _contract()
    triggers = {u["id"] for u in contract["use_cases"]}
    accounts = {p.stem for p in (ROOT / "data/accounts").glob("*.json")}
    bad = 0
    for path in paths:
        if not Path(path).is_file():
            near = sorted(p.name for p in Path(path).parent.glob("*.jsonl"))[:3] if Path(path).parent.is_dir() else []
            print(f"not found: {path}" + (f" (files there: {', '.join(near)})" if near else "")); return 1
        for n, line in enumerate(Path(path).read_text().splitlines(), 1):
            if not line.strip(): continue
            try: sig = json.loads(line)
            except ValueError as e: print(f"{path}:{n}: not JSON ({e})"); bad += 1; continue
            for err in check(sig, accounts, triggers): print(f"{path}:{n}: {err}"); bad += 1
            fc = sig.get("from_candidate"); cf = Path(path).with_name(Path(path).name.replace(".jsonl", ".candidates.jsonl"))
            if fc and ".candidates." not in str(path) and cf.is_file():       # a re-filed row must name a note-review candidate of the same account
                src = {json.loads(l)["signal_id"]: json.loads(l) for l in cf.read_text().splitlines() if l.strip()}.get(fc)
                if not src or src["trigger_id"] != "X-NOTE" or src["account_id"] != sig.get("account_id"):
                    print(f"{path}:{n}: from_candidate {fc} is not an X-NOTE candidate of this account"); bad += 1
                elif "scores" in sig:
                    print(f"{path}:{n}: a row re-filed from an X-NOTE candidate must not carry a 'scores' field (the note row's \"scores\": false belongs to the note, not to the trigger it shows); remove it so the trigger scores"); bad += 1
        for i, extra in number_drift(path):
            print(f"{path}: {i}: summary has number(s) {extra} absent from the script's output and the account's data"); bad += 1
    print("valid" if not bad else f"{bad} problem(s)")
    return 1 if bad else 0

if __name__ == "__main__":
    if len(sys.argv) < 2: sys.exit("usage: validate.py <file.jsonl> ...")
    sys.exit(main(sys.argv[1:]))
