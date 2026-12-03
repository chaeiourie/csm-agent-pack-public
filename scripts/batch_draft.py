#!/usr/bin/env python3
"""/batch-draft: turn ONE approved template and a list of accounts into per-account draft requests for the engagement-drafter. No model.
It never sends and never creates a Gmail draft: it writes the requests; the drafter writes drafts in the usual format, the verifier checks
each one and the gatekeeper and the CSM decide, exactly as for any scale draft.

Usage: python3 scripts/batch_draft.py plan --template <file> --list <csv from list_accounts.py>
       python3 scripts/batch_draft.py show [<batch id>]

Template file: plain text. Header lines first, then a blank line, then the body.
    approved: <who approved this text>, <YYYY-MM-DD>
    subject: <subject, at most the company's subject limit>
    (blank line)
    <body; the only placeholders are {first_name} and {account_name}>
No "approved:" line, or a banned or pressure phrase (price, discount, roadmap, ... from config/company.json drafts), or any other placeholder:
refused, nothing planned. Accounts are skipped, with the reason listed: white glove (bespoke, never a batch), Red status or an open P1 ticket,
no usable recipient, on do-not-contact, a recipient who left or bounced. Output: state/batch/<run date>/<batch id>/requests.jsonl and plan.md.
"""
import csv, hashlib, json, re, sys
from datetime import date
from pathlib import Path
from common import ROOT, company, today, load_json, accounts, metrics, flag, plural as count_noun
import list_accounts

ALLOWED = {"first_name", "account_name"}

def parse_template(text):
    head, _, body = text.partition("\n\n"); meta = {}
    for line in head.splitlines():
        if ":" in line: k, v = line.split(":", 1); meta[k.strip().lower()] = v.strip()
    return meta, body.strip()

def check_template(meta, body, cfg):
    errs = []
    m = re.match(r"^(.+),\s*(\d{4}-\d{2}-\d{2})$", meta.get("approved", ""))
    if not m: errs.append("no 'approved: <who>, <YYYY-MM-DD>' line: a template must be approved by a person before it is used for many accounts")
    else:
        try: date.fromisoformat(m.group(2))
        except ValueError: errs.append("the approval date is not a real date")
    d = cfg.get("drafts") or {}
    if not meta.get("subject"): errs.append("no 'subject:' line")
    elif len(meta["subject"]) > d.get("subject_max_chars", 60): errs.append(f"subject longer than {d.get('subject_max_chars', 60)} characters")
    if not body: errs.append("empty body")
    low = " ".join((meta.get("subject", "") + " " + body).lower().split())
    for w in list(d.get("banned_phrases") or []) + list(d.get("pressure_phrases") or []):
        if w.lower() in low and w not in ("risk score", "risk band", "health score"): errs.append(f"contains the banned phrase '{w}'")
    for ph in set(re.findall(r"\{([^}]*)\}", meta.get("subject", "") + " " + body)):
        if ph not in ALLOWED: errs.append(f"unknown placeholder {{{ph}}} (allowed: {', '.join('{' + a + '}' for a in sorted(ALLOWED))})")
    return errs

def plan(argv):
    tp, lp = flag(argv, "--template"), flag(argv, "--list")
    if not tp or not lp: print("STOP: give --template <file> and --list <csv>."); return 2
    tpath = Path(tp) if tp.startswith("/") else ROOT / tp; lpath = Path(lp) if lp.startswith("/") else ROOT / lp
    if not tpath.is_file() or not lpath.is_file(): print(f"STOP: file not found ({tpath if not tpath.is_file() else lpath})."); return 2
    cfg = company(); text = tpath.read_text(encoding="utf-8"); meta, body = parse_template(text)
    errs = check_template(meta, body, cfg)
    if errs: print("STOP: the template is not usable. Nothing planned."); [print(f"- {e}") for e in errs]; return 2
    day = today().isoformat()
    if not (ROOT / f"state/health/{day}.json").is_file():
        print(f"STOP: there is no account status for {day} (state/health/{day}.json), so Red accounts cannot be told apart. Run /scan (or python3 scripts/health_status.py) first. Nothing planned."); return 2
    d = load_json("config/do_not_contact.json") or {}
    dnc = {"account_ids": {str(x) for x in d.get("account_ids") or []}, "emails": {str(x).lower() for x in d.get("emails") or []}, "domains": {str(x).lower() for x in d.get("domains") or []}}
    health = (load_json(f"state/health/{day}.json") or {}).get("accounts") or {}; accts = accounts()
    with lpath.open(encoding="utf-8", newline="") as f: ids = [r["account_id"] for r in csv.DictReader(f) if r.get("account_id")]
    bid = hashlib.sha256((text + "\n" + "\n".join(sorted(set(ids)))).encode()).hexdigest()[:8]
    reqs, skipped = [], {}
    def skip(aid, why): skipped.setdefault(why, []).append(accts.get(aid, {}).get("name") or aid)
    for aid in dict.fromkeys(ids):
        a = accts.get(aid)
        if not a: skip(aid, "not an account in this book"); continue
        m = metrics(aid) or {}
        if a.get("segment") == "white_glove": skip(aid, "white glove: bespoke, never a batch"); continue
        if (health.get(aid) or {}).get("status") == "red" or m.get("p1_open"): skip(aid, "Red status or an open P1 ticket: a form message is wrong for it"); continue
        c, why = list_accounts.recipient(a, dnc)
        if why: skip(aid, why); continue
        first = c.get("first_name") or ""
        if not first: skip(aid, "recipient has no first name on record"); continue
        fill = lambda t: t.replace("{first_name}", first).replace("{account_name}", a.get("name") or "")
        reqs.append({"batch_id": bid, "account_id": aid, "account_name": a.get("name"), "segment": a.get("segment"), "country": a.get("country"),
                     "to": c["email"], "recipient_role": c.get("role"), "subject": fill(meta["subject"]), "body": fill(body), "approved": meta["approved"],
                     "class_key": f"batch-{bid}/v1/en", "instruction": "Draft only. Write a draft in the draft-email format from this approved text, changing only what the account's facts require; the verifier and gatekeeper still run; never send."})
    out = ROOT / f"state/batch/{day}/{bid}"; out.mkdir(parents=True, exist_ok=True)
    (out / "requests.jsonl").write_text("".join(json.dumps(r) + "\n" for r in reqs), encoding="utf-8")
    L = [f"# Batch {bid}, {day}", f"Template approved: {meta['approved']}. Subject: {meta['subject']}", f"{count_noun(len(reqs), 'draft request')} planned from {count_noun(len(set(ids)), 'account')} listed. Nothing was sent or drafted in Gmail.", ""]
    L += [f"- Skipped, {why}: {len(n)} ({', '.join(n[:5])}{' and ' + str(len(n) - 5) + ' more' if len(n) > 5 else ''})" for why, n in skipped.items()]
    (out / "plan.md").write_text("\n".join(L) + "\n", encoding="utf-8"); print("\n".join(L)); print(f"\nRequests: {out / 'requests.jsonl'}")
    return 0

def show(argv):
    day = today().isoformat(); base = ROOT / f"state/batch/{day}"
    ids = sorted(p.name for p in base.glob("*") if p.is_dir()) if base.is_dir() else []
    bid = argv[0] if argv else (ids[-1] if ids else None)
    if bid and not re.fullmatch(r"[0-9a-f]{8}", bid): print("STOP: a batch id is 8 letters and digits, as the plan printed it."); return 2
    if not bid or not (base / bid / "plan.md").is_file(): print("No batch planned for this run date."); return 0
    print((base / bid / "plan.md").read_text(encoding="utf-8"), end=""); return 0

def main(argv):
    if not argv or any(a in ("-h", "--help") for a in argv): print(__doc__); return 0 if argv else 2
    return plan(argv[1:]) if argv[0] == "plan" else show(argv[1:]) if argv[0] == "show" else (print("STOP: plan | show") or 2)

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
