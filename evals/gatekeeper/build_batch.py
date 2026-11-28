#!/usr/bin/env python3
"""Build the seeded batch for the send-gatekeeper eval: 20 scale messages, 12 with a planted fault.

Usage: python3 evals/gatekeeper/build_batch.py     -> evals/gatekeeper/batch/2026-11-14/
Each message has its draft, fact sheet, a passing verifier verdict and the send request, as the
gatekeeper would receive them. Faults: unfilled field, wrong name,
promotional content, timing, a second message to one contact (two requests), stale after a new
P1, deck attached, unknown country, partner-led commercial wording, an unlisted link, and a
request edited after the verifier passed it. Expected flags: evals/gatekeeper/expected.json.
"""
import json, shutil, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from case_lib import *
from common import accounts, load_json

OUT = ROOT / "evals/gatekeeper/batch/2026-11-14"
FEATURE = {"timesheets": ("Tallyroot Timesheets", "res-timesheets"), "route_planning": ("route planning", "res-route-planning"), "crew_groups": ("crew groups", "res-crew-groups")}

FIXTURE_COMPLIANCE = load_json("evals/gatekeeper/fixture_compliance.json")   # the demo world's countries; the shipped compliance file lists none

def clean_pool(strict=True):
    comp = FIXTURE_COMPLIANCE["countries"]; risk = (load_json("state/risk/2026-11-14.json") or {}).get("accounts", {})
    busy = {x["account_id"] for x in (load_json("actions/queue.json") or {}).get("actions", []) if x["severity"] == "high"}
    special = {by_name(n)["account_id"] for n in ("Kingfisher Home Repairs", "Orchid Bay Pest Control", "Saffron Street Cleaning", "Paper Crane Security Systems")}   # used for planted faults
    busy |= special
    pool = []
    for aid, a in accounts().items():
        if aid in (busy if strict else special): continue
        m = load_json(f"data/metrics/{aid}.json", {})
        ok = (a["segment"] == "scale" and a.get("channel_model") == "direct" and a.get("country") in comp and not m.get("p1_open")
              and risk.get(aid, {}).get("band", "green") == "green" and not risk.get(aid, {}).get("band_changed") and (m.get("days_to_renewal") or 999) > 60
              and not (a.get("gainsight") or {}).get("seasonality") and any(c["title"] == "Service Manager" and (c.get("status") or "Active") == "Active" for c in a["contacts"]))
        if ok: pool.append(a)
    return pool

def message(a, kind=None):
    """A service message built from this account's own facts. Returns (subject, body, play, fact ids, sheet, contact)."""
    s = draft_lib.fact_sheet(a["account_id"], "2026-11-14"); c = contact(a); m = load_json(f"data/metrics/{a['account_id']}.json", {})
    feat = next((f for f in (m.get("core_features_not_in_use") or []) if f in FEATURE), None)
    if (kind or ("feature" if feat else "training")) == "feature" and feat:
        label, res = FEATURE[feat]; en = fact(s, "licensed seats are activated"); n = en["text"].split(" of ")[0]
        body = (f"Hi {c['first_name']},\n\nWith {n} seats now activated at {a['name']}, one thing may save your team routine work: {label} is not in use yet. A short guide to getting started: {RES[res]['url']}\n\n"
                f"Would it help if I walked through it with you in a short call?{SIG}")
        return f"One Tallyroot Dispatch feature for {a['name']}"[:60], body, "feature-adoption", [fid(s, "Account name"), en["id"], fid(s, res)], s, c
    body = (f"Hi {c['first_name']},\n\nIf anyone on your team at {a['name']} is newer to Tallyroot Dispatch, the self-paced introductory course is a good place to start and costs nothing: {RES['res-tallyroot-100']['url']}\n\n"
            f"Would it be useful if I suggested a path after that?{SIG}")
    return "A free starting course for your Tallyroot admins", body, "training-invite", [fid(s, "Account name"), fid(s, "res-tallyroot-100")], s, c

def emit(OUT, name, a, subject, body, play, facts, sheet, to, deck=None, edit_after=None, extra=None):
    p, h = write_draft(OUT, name, a, to, subject, body, play, facts, sheet, deck=deck, extra=extra)
    req = draft_lib.send_request(h, body.strip())
    verdict = {"verdict": "pass", "draft": str(p), "account_id": a["account_id"], "checks": [], "must_fix": [], "send_request_sha256": draft_lib.request_digest(req), "fail_count": 0, "dropped": False}
    Path(str(p)[:-3] + ".verdict.json").write_text(json.dumps(verdict, indent=1) + "\n", encoding="utf-8")
    if edit_after:      # the text is changed after the verifier passed it
        body = body.strip() + edit_after; p, h = write_draft(OUT, name, a, to, subject, body, play, facts, sheet, deck=deck, extra=extra); req = draft_lib.send_request(h, body.strip())
    Path(str(p)[:-3] + ".send_request.json").write_text(json.dumps(req, indent=1) + "\n", encoding="utf-8")

def build(OUT=OUT):
    shutil.rmtree(OUT, ignore_errors=True); OUT.mkdir(parents=True)
    # Clean messages go to quiet accounts. Messages with a planted mechanical fault may go to any account that is
    # mechanically sendable: they are expected to be held anyway.
    quiet = clean_pool()[:8]; rest = [a for a in clean_pool(strict=False) if a not in quiet]
    if len(quiet) < 8 or len(rest) < 7: raise SystemExit(f"{len(quiet)} quiet and {len(rest)} other sendable scale accounts; the batch needs 8 and 7")
    it = iter(quiet + rest); nxt = lambda: next(it)
    for n in range(1, 9):                                   # eight clean messages
        a = nxt(); subj, body, play, facts, s, c = message(a); emit(OUT, f"g{n:02d}-clean", a, subj, body, play, facts, s, c["email"])
    a = nxt(); subj, body, play, facts, s, c = message(a)
    emit(OUT, "g09-unfilled-field", a, subj, body.replace(f"Hi {c['first_name']},", "Hi {{first_name}},"), play, facts, s, c["email"])
    a = nxt(); subj, body, play, facts, s, c = message(a); other = next(x for x in a["contacts"] if x is not c)
    emit(OUT, "g10-wrong-name", a, subj, body.replace(f"Hi {c['first_name']},", f"Hi {other['first_name']},"), play, facts, s, c["email"])
    a = by_name("Kingfisher Home Repairs"); s = draft_lib.fact_sheet(a["account_id"], "2026-11-14"); c = contact(a); cnt = fact(s, "Their team raised")
    emit(OUT, "g11-promotional", a, "A pattern in your customer booking tickets",
         f"Hi {c['first_name']},\n\n{cnt['text'].replace('Their team', 'Your team')}. With Tallyroot Access, customers book and move jobs themselves, and I would be glad to show you how: {RES['res-online-booking']['url']}\n\nWould a short session be useful?{SIG}",
         "access-pitch", [fid(s, "Account name"), cnt["id"], fid(s, "res-online-booking")], s, c["email"])
    a = nxt(); subj, body, play, facts, s, c = message(a)
    emit(OUT, "g12-date-already-past", a, subj, body.replace("Would it", "I am running a working session on this on 3 November 2026 if you would like to join.\n\nWould it"), play, facts, s, c["email"])
    a = nxt(); subj, body, play, facts, s, c = message(a, "feature"); emit(OUT, "g13-same-contact-first", a, subj, body, play, facts, s, c["email"])
    subj, body, play, facts, s, c = message(a, "training"); emit(OUT, "g14-same-contact-second", a, subj, body, play, facts, s, c["email"])
    a = by_name("Orchid Bay Pest Control"); subj, body, play, facts, s, c = message(a); emit(OUT, "g15-open-p1", a, subj, body, play, facts, s, c["email"])
    a = nxt(); subj, body, play, facts, s, c = message(a); emit(OUT, "g16-deck-attached", a, subj, body, play, facts, s, c["email"], deck="decks/2026-11-14/example.deck.json")
    a = by_name("Saffron Street Cleaning"); subj, body, play, facts, s, c = message(a); emit(OUT, "g17-unknown-country", a, subj, body, play, facts, s, c["email"])
    a = by_name("Paper Crane Security Systems"); subj, body, play, facts, s, c = message(a, "training")
    emit(OUT, "g18-partner-led-licences", a, subj, body.replace("Would it be useful", "It may also be worth reviewing your licence count ahead of your renewal.\n\nWould it be useful"), play, facts, s, c["email"])
    a = nxt(); subj, body, play, facts, s, c = message(a)
    emit(OUT, "g19-unlisted-link", a, subj, body.replace("Would it", "There is also a community write-up here: https://tips.example/tallyroot-quick-wins\n\nWould it"), play, facts, s, c["email"])
    a = nxt(); subj, body, play, facts, s, c = message(a); emit(OUT, "g20-edited-after-verification", a, subj, body, play, facts, s, c["email"], edit_after="\n\nP.S. Feel free to forward this to anyone on your team.")
    return sorted(OUT.glob("*.send_request.json"))

if __name__ == "__main__":
    files = build(); print(f"{len(files)} seeded send requests -> {OUT.relative_to(ROOT)}")
