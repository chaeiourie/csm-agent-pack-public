#!/usr/bin/env python3
"""Record the send-gatekeeper's decision on one outbound message.

Usage: python3 scripts/release.py <send_request.json> <release|hold|reject> <review.json>
  send_request.json  the exact tool input the sender will use (recipients, subject, body)
  review.json        the gatekeeper's review: checks run, flags, class key, reasons

Writes a ticket keyed by the hash of the send request to state/release_tickets.json.
The guard hook lets a send through only when a ticket with verdict "release"
exists for exactly that message, so any edit after review needs a new review.
A release is downgraded to a hold here when: the review contains any flag; the
message class has not been graduated by the CSM; config/compliance.json has no
legal sign-off (a filled-in one: "pending" or the blank template never counts) or does not allow the recipient's country (taken from
state/send_allowlist.json, never from the review) and message type; the message is
not a service message; this session lacks the gatekeeper's signing key
(GATEKEEPER_PRIVATE_KEY_PEM); or the message is drawn as a random audit sample.
"""
import hashlib, json, os, random, sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts")); __import__("common").stop_if_killed("Nothing was released or recorded")      # the shared kill-switch check (WI-15)
if len(sys.argv) != 4 or sys.argv[2] not in ("release", "hold", "reject"):
    sys.exit("usage: release.py <send_request.json> <release|hold|reject> <review.json>")
req = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")); verdict = sys.argv[2]; review = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))
perms = json.loads((ROOT / "config/permissions.json").read_text(encoding="utf-8"))["limits"]["scale_send"]
reason = ""
if verdict == "release":
    cls = review.get("class_key", "")
    graduated = json.loads((ROOT / "state/graduated_classes.json").read_text(encoding="utf-8")).get("classes", {}) if (ROOT / "state/graduated_classes.json").is_file() else {}
    if review.get("flags"): verdict, reason = "hold", "review has flags; any flag means the CSM decides"
    elif cls not in graduated: verdict, reason = "hold", f"class '{cls}' has not been graduated by the CSM yet"
    elif random.random() < perms.get("audit_hold_rate", 0.1): verdict, reason = "hold", "random audit sample"
comp = json.loads((ROOT / "config/compliance.json").read_text(encoding="utf-8"))
import send_policy
allow = (json.loads((ROOT / "state/send_allowlist.json").read_text(encoding="utf-8")) if (ROOT / "state/send_allowlist.json").is_file() else {}).get("recipients") or {}
_to = req.get("to") or req.get("recipients") or []
_to = [x.strip().lower() for x in (_to if isinstance(_to, list) else [_to]) if isinstance(x, str)]
list_country = (allow.get(_to[0]) or {}).get("country") if len(_to) == 1 else None      # WI-16: the country comes from the approved list (the account), not the review
country, mtype = list_country, review.get("message_type")
signed, why_unsigned = send_policy.compliance_signed(comp)
if verdict == "release":
    rule = (comp["countries"].get(country) or {}).get(mtype)
    if not signed: verdict, reason = "hold", f"{why_unsigned}; nothing may be auto-sent"
    elif not country: verdict, reason = "hold", "the recipient is not on the approved list (state/send_allowlist.json) with a country, so no country rule can apply"
    elif review.get("recipient_country") and review.get("recipient_country") != country: verdict, reason = "hold", f"the review says the recipient is in '{review.get('recipient_country')}' but the approved list (the account record) says '{country}'"
    elif mtype != "service": verdict, reason = "hold", "only service messages may be auto-sent; promotional content is always held"
    elif review.get("play") in perms.get("blocked_plays", []): verdict, reason = "hold", f"play '{review.get('play')}' is never sent automatically (commercial, defensive or escalation)"
    elif rule is None: verdict, reason = "hold", f"'{country}' is not in config/compliance.json: add it there (its rule) and in config/send_policy.json (its calendar), spelled as on the account record"
    elif rule != "allow": verdict, reason = "hold", f"compliance rule for {country}/{mtype} is '{rule}', not 'allow'"
digest = hashlib.sha256(json.dumps(req, sort_keys=True).encode()).hexdigest()
signature = ""
if verdict == "release":
    pem = os.environ.get("GATEKEEPER_PRIVATE_KEY_PEM")
    if not pem: verdict, reason = "hold", "this session does not hold the gatekeeper signing key, so it cannot release"
    else:
        from cryptography.hazmat.primitives import serialization
        signature = serialization.load_pem_private_key(pem.encode(), password=None).sign(f"{digest}:release".encode()).hex()
        # WI-16: verify against the committed, pinned public key before anything is recorded. A wrong key printed "release" and was recorded.
        try:
            import hashlib as _h
            pubp = ROOT / "config/gatekeeper_public_key.pem"
            if not pubp.is_file(): raise ValueError("config/gatekeeper_public_key.pem is missing")
            pub = serialization.load_pem_public_key(pubp.read_bytes())
            pin = str(perms.get("gatekeeper_key_sha256") or "").strip().lower()
            if not pin or _h.sha256(pub.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).hexdigest() != pin:
                raise ValueError("config/gatekeeper_public_key.pem is not the pinned key (limits.scale_send.gatekeeper_key_sha256)")
            pub.verify(bytes.fromhex(signature), f"{digest}:release".encode())
        except Exception as e:
            sys.exit(f"REFUSED: this session's key does not match the gatekeeper's public key ({type(e).__name__}{': ' + str(e) if str(e) else ''}). Nothing was released or recorded.")
p = ROOT / "state/release_tickets.json"
data = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {"tickets": {}}
data["tickets"][digest] = {"verdict": verdict, "at": datetime.now(timezone.utc).isoformat(), "class_key": review.get("class_key", ""),
                           "flags": review.get("flags", []), "downgrade_reason": reason, "signature": signature,
                           "recipient_country": country, "message_type": mtype, "signoff_digest": send_policy.signoff_digest(comp, country, mtype)}
p.parent.mkdir(exist_ok=True); p.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
with (ROOT / "state/review_ledger.jsonl").open("a", encoding="utf-8") as f:
    f.write(json.dumps({"at": data["tickets"][digest]["at"], "ticket": digest[:16], "gatekeeper_verdict": verdict, "class_key": review.get("class_key", ""),
                        "flags": review.get("flags", []), "csm_decision": None, "csm_edit_summary": None}) + "\n")
print(f"{verdict}" + (f" ({reason})" if reason else ""))
