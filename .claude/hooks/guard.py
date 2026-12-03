#!/usr/bin/env python3
"""PreToolUse guard: decides whether a connector call may run.

Reads the tool call on stdin (Claude Code hook JSON: tool_name, tool_input),
looks the tool up in config/permissions.json and applies the capability's mode.
A connector tool that is not in tool_map is denied unless it is an allow-listed read (read_allowlist).
Exit 0 lets the call run. Exit 2 blocks it and prints the reason to stderr,
which the model sees. Anything unexpected blocks: this hook fails closed.

It does not trust the model, the agent prompt or the tool's own description.
"""
import hashlib, json, os, re, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

def _project_root():
    """The project folder. In the repository this is two levels above the hook; when the hook is carried in the plugin
    (the plugin folder has no config/permissions.json) it is the folder Claude Code runs in: CLAUDE_PROJECT_DIR, else cwd."""
    here = Path(__file__).resolve().parents[2]
    if (here / "config/permissions.json").is_file(): return here
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()).resolve()

ROOT = _project_root()
EMAIL = re.compile(r"[A-Za-z0-9._%+'-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

def block(reason, hint=""):
    print(f"BLOCKED by csm-agents guard: {reason}" + (f" Do this instead: {hint}" if hint else "") +
          " Do not try another tool or route to achieve the same effect.", file=sys.stderr)
    sys.exit(2)

def load(rel, default=None):
    p = ROOT / rel
    if not p.is_file(): return default
    return json.loads(p.read_text())

def strings(obj):
    if isinstance(obj, str): yield obj
    elif isinstance(obj, dict):
        for v in obj.values(): yield from strings(v)
    elif isinstance(obj, list):
        for v in obj: yield from strings(v)

def recent_sends(days):
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    log = ROOT / "state/writes.jsonl"; out = []
    if log.is_file():
        for line in log.read_text().splitlines():
            try: e = json.loads(line)
            except ValueError: continue
            if e.get("capability", "").startswith("email.send") and datetime.fromisoformat(e["at"]) >= cutoff: out.append(e)
    return out

def main():
    try:
        call = json.load(sys.stdin)
        tool, tin = call.get("tool_name", ""), call.get("tool_input", {}) or {}
    except Exception as e:
        block(f"could not read the tool call ({e}).")
    if not tool.startswith("mcp__"):
        sys.exit(0)                                  # local tools are governed by settings.json permissions
    perms = load("config/permissions.json")
    if perms is None: block("config/permissions.json is missing.")
    if (ROOT / perms["kill_switch_file"]).exists():
        block("the kill switch is on (state/KILL_SWITCH exists). All connector calls are stopped.")

    cap = next((m["capability"] for m in perms["tool_map"] if re.search(m["pattern"], tool)), None)
    if cap is not None and cap.endswith(".read"):              # the write-word veto applies to mapped reads too (WI-16, UAT EC Top 3)
        try: write_like = re.compile(perms["write_like_pattern"])
        except Exception: block("config/permissions.json write_like_pattern is missing or invalid.")
        part = tool.split("__")[-1]
        hit = write_like.search(part)
        if hit or not READ_VERB.match(re.sub(r"^[^A-Za-z]+", "", part)) and not re.match(r"(?i)(suggest|history|download|soql)", part):
            block(f"'{tool}' is mapped as {cap}, but its name " + (f"contains the write-like word '{hit.group(0).strip('_-')}'" if hit else "does not start with a read verb") +
                  ", so it is not treated as a read.", "a person maps it in tool_map in config/permissions.json with the capability it really has.")
    if cap is None:
        unmapped_decision(tool, perms)               # default deny: exits 0 only for an allow-listed read
        sys.exit(0)

    caps, lim = perms["capabilities"], perms["limits"]
    addrs = sorted({a.lower() for s in strings(tin) for a in EMAIL.findall(s)})
    # The CSM's own address: only the one a person confirmed at a terminal (scripts/confirm_csm_email.py -> config/csm_identity.json, which agents
    # cannot edit). Never config/company.json csm.email: set-up and agents can rewrite that file, and a customer's address there would pass as a self-hold.
    # WI-45: each CSM confirms their own address into config/csm_identity.local.json (git-ignored, one per person); the tracked file is the fallback.
    csm = str(((load("config/csm_identity.local.json", None) or load("config/csm_identity.json", {}) or {}).get("email")) or "").strip().lower()

    if cap == "email.send":
        dnc = load(lim["scale_send"]["suppression_file"], {}) or {}
        allow = load(lim["scale_send"]["allowed_recipient_file"], {}) or {}
        approved = {e.lower(): v for e, v in (allow.get("recipients") or {}).items()}
        to = [a for a in addrs if a != csm]
        if not to: block("no recipient found in the send call.")
        for a in to:
            if a in [x.lower() for x in dnc.get("emails", [])] or a.split("@")[1] in [x.lower() for x in dnc.get("domains", [])]:
                block(f"{a} is on the do-not-contact list.")
        segs = {approved.get(a, {}).get("segment", "unknown") for a in to}
        mode = caps["email.send.scale"] if segs == {"scale"} else caps["email.send.white_glove"]
        if mode == "auto":
            sl = lim["scale_send"]
            sys.path.insert(0, str(ROOT / "scripts"))
            import send_policy
            pol = send_policy.load_policy(ROOT)
            if pol.get("one_external_recipient_per_message", True) and len(to) != 1:
                block("an automatic send must have exactly one customer recipient.", "send one message per person, or hold as a draft.")
            missing = [a for a in to if a not in approved]
            if missing: block(f"{', '.join(missing)} not in the approved recipient list for a campaign.", "create a draft and list it in the digest.")
            now = now_utc(perms)
            sends = []
            for e in recent_sends(60):                     # attach account ids so cadence is per account, not per contact
                e["account_ids"] = [approved[r]["account_id"] for r in e.get("recipients", []) if r in approved and approved[r].get("account_id")]
                sends.append(e)
            ok, why = send_policy.decide(to[0], approved[to[0]], now, sends, pol, ROOT)
            if not ok: block(f"send policy: {why}.", "leave it as a draft; it can go in a later run if still relevant.")
            verify_release(tin, sl, to[0], approved[to[0]], send_policy)
            sys.exit(0)
        if mode == "approve": ask(f"Send email to {', '.join(to)}?")
        if mode == "outbox": block("sending is switched to the outbox.", "run python3 scripts/outbox.py email <draft file>; nothing is sent.")
        block(f"sending email is not allowed for {'/'.join(sorted(segs))} recipients (mode: {mode}).", "create a Gmail draft instead.")

    if cap == "email.draft":                                   # draft mode checks recipients too (WI-16): no draft to a do-not-contact address or domain
        dnc = load(lim["scale_send"]["suppression_file"], {}) or {}
        mails, doms = {x.lower() for x in dnc.get("emails", [])}, {x.lower().lstrip("@") for x in dnc.get("domains", [])}
        for a in addrs:
            if a != csm and (a in mails or a.split("@")[1] in doms): block(f"{a} is on the do-not-contact list; no draft is made to it.")
    if cap == "calendar.write":
        others = [a for a in addrs if a != csm]
        # An update (or patch, move) names an existing event by its id: its attendees are not in the call, so it is never a self-hold (Never rule 3; WI-16)
        by_id = bool(re.search(r"(?i)(update|patch|move|modify|edit)", tool.split("__")[-1])) or any(k in tin for k in ("event_id", "eventId", "id")) and not re.search(r"(?i)create|insert|quick_add", tool.split("__")[-1])
        cap = "calendar.invite_others" if (others or by_id) else "calendar.hold_self"
        if others and not csm and caps.get("calendar.hold_self") == "auto":
            block("calendar.invite_others is not allowed, and your own address is not confirmed, so no attendee can count as you.",
                  "the CSM confirms their address once by running python3 scripts/confirm_csm_email.py at a terminal.")
    if cap == "slack.post":
        chan = lim.get("alert_channel_id") or ""
        target = str(tin.get("channel") or tin.get("channel_id") or tin.get("conversation_id") or "")
        cap = "slack.post_alert_channel" if chan and target == chan else "slack.post_elsewhere"

    mode = caps.get(cap, "deny")
    if mode == "auto" or (mode == "draft" and cap == "email.draft"): sys.exit(0)
    if mode == "approve": ask(f"Allow {tool} ({cap})?")
    if mode == "outbox": block(f"{cap} is switched to the outbox.", f"run python3 scripts/outbox.py {cap.split('.')[0]} <file>.")
    if mode == "shadow": block(f"{cap} is in shadow mode.", "run python3 scripts/outbox.py shadow <file> to record what you would have written.")
    block(f"{cap} is not allowed (mode: {mode}).")

READ_VERB = re.compile(r"^(get|list|search|read|fetch|query)([-_A-Z0-9]|$)")   # camelCase counts: getTicket

def read_allowlist(perms):
    """The compiled read_allowlist, or None when it is missing, empty or malformed (then nothing unmapped may run).
    A pattern must be a string, compile, and be anchored (^...$), so one loose pattern cannot allow a whole server."""
    raw = perms.get("read_allowlist")
    if not isinstance(raw, list) or not raw: return None
    out = []
    for pat in raw:
        if not isinstance(pat, str) or not pat.startswith("^") or not pat.endswith("$"): return None
        try: out.append(re.compile(pat))
        except re.error: return None
    return out

READ_VERBS = "get|list|search|read|fetch|query"

def server_of(tool):
    """'mcp__hubspot__search_companies' -> 'hubspot' (everything between the first and the last '__')."""
    parts = tool.split("__")
    return "__".join(parts[1:-1]) if len(parts) > 2 else ""

def tool_line(tool):
    """The exact read_allowlist pattern for one tool: anchored, escaped, and matches that tool only."""
    return "^" + re.escape(tool) + "$"

def server_line(server):
    """The read_allowlist pattern for every read-verb tool on one connector server (writes stay blocked by the other checks)."""
    return "^mcp__" + re.escape(server) + "__(" + READ_VERBS + ")([-_A-Za-z0-9]*)$"

def how_to_allow(tool, perms):
    """Plain words for the person: the exact line(s) to add to config/permissions.json, or why this tool cannot be allow-listed."""
    try: write_like = re.compile(perms["write_like_pattern"])
    except Exception: write_like = None
    word = write_like.search(tool) if write_like else None
    if word:
        return (f"Its name contains the write-like word '{word.group(0)}', so it cannot go on read_allowlist: if it is meant to do that, "
                "a person maps it in tool_map in config/permissions.json with its capability.")
    if not READ_VERB.match(tool.split("__")[-1]):
        return ("Its last name segment does not start with a read verb (get, list, search, read, fetch, query), so it cannot go on read_allowlist: "
                "a person maps it in tool_map in config/permissions.json with its capability.")
    line = (f'If it only reads, a person adds this line to "read_allowlist" in config/permissions.json (agents cannot edit that file): "{tool_line(tool)}". '
            f'To allow every read tool on the {server_of(tool) or "same"} server instead, add: "{server_line(server_of(tool))}". Then re-run.') if server_of(tool) else \
           f'If it only reads, a person adds this line to "read_allowlist" in config/permissions.json (agents cannot edit that file): "{tool_line(tool)}". Then re-run.'
    return line

def unmapped_decision(tool, perms):
    """A connector tool nobody mapped runs only if its FULL name matches a read_allowlist pattern, its last name segment
    starts with a read verb, and no write-like word appears anywhere in the full name. Otherwise it is blocked."""
    hint = how_to_allow(tool, perms)
    allow = read_allowlist(perms)
    if allow is None:
        block(f"'{tool}' is not in the tool map and config/permissions.json has no valid read_allowlist (missing, empty or malformed), so no unmapped tool may run.", hint)
    try: write_like = re.compile(perms["write_like_pattern"])
    except Exception: block("config/permissions.json write_like_pattern is missing or invalid.", hint)
    if write_like.search(tool):
        block(f"'{tool}' is not in the tool map and its name contains a write-like word.", hint)
    if not READ_VERB.match(tool.split("__")[-1]):
        block(f"'{tool}' is not in the tool map and its last name segment does not start with a read verb (get, list, search, read, fetch, query).", hint)
    if not any(p.search(tool) for p in allow):
        block(f"'{tool}' is not in the tool map and does not match read_allowlist.", hint)

def now_utc(perms):
    """Real time, except in the test profile where a fixed clock can be supplied."""
    import os
    if perms.get("profile") == "test" and os.environ.get("CSM_TEST_NOW"):
        return datetime.fromisoformat(os.environ["CSM_TEST_NOW"])
    return datetime.now(timezone.utc)

def verify_release(tin, sl, recipient=None, entry=None, send_policy=None):
    """The exact message must carry a release from the send-gatekeeper, signed with its key, and compliance must still allow it NOW (WI-16):
    legal sign-off still signed and unchanged since the release, the recipient's country taken from state/send_allowlist.json (not the
    gatekeeper's review) still 'allow' for a service message."""
    digest = hashlib.sha256(json.dumps(tin, sort_keys=True).encode()).hexdigest()
    t = ((load("state/release_tickets.json", {}) or {}).get("tickets", {})).get(digest)
    hint = "save the send request, have the send-gatekeeper review it, and hold it as a draft for the CSM if it is not released."
    if not t or t.get("verdict") != "release":
        block("this exact message has no release from the send-gatekeeper.", hint)
    if sl.get("requires_signed_release", True):
        pub = ROOT / "config/gatekeeper_public_key.pem"
        if not pub.is_file(): block("signed releases are required but config/gatekeeper_public_key.pem is missing.", "a person must run scripts/gatekeeper_keygen.py.")
        pinned = str(sl.get("gatekeeper_key_sha256") or "").strip().lower()
        if not pinned: block("signed releases are required but the gatekeeper's key is not pinned (config/permissions.json limits.scale_send.gatekeeper_key_sha256).", "a person runs scripts/gatekeeper_keygen.py, which writes the key and its pin.")
        try:
            from cryptography.hazmat.primitives import serialization
            key = serialization.load_pem_public_key(pub.read_bytes())
            raw = key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        except Exception:
            block("config/gatekeeper_public_key.pem cannot be read as a public key.", hint)
        if hashlib.sha256(raw).hexdigest() != pinned:
            block("config/gatekeeper_public_key.pem is not the pinned gatekeeper key (its fingerprint differs from limits.scale_send.gatekeeper_key_sha256): it was replaced.", "a person checks who changed the key; nothing is sent until the pin and the key agree.")
        try:
            key.verify(bytes.fromhex(t.get("signature", "")), f"{digest}:release".encode())
        except Exception:
            block("the release for this message is not signed by the send-gatekeeper's key.", hint)
    if send_policy is not None:
        comp = load("config/compliance.json", {}) or {}
        ok, why = send_policy.compliance_signed(comp)
        if not ok: block(f"compliance at send time: {why}.", "hold it as a draft; a person fixes config/compliance.json and the gatekeeper reviews it again.")
        country = str((entry or {}).get("country") or "")
        mtype = t.get("message_type") or "service"
        if not country: block(f"{recipient} has no country on the approved recipient list (state/send_allowlist.json).", "a person re-runs allowlist.py propose and confirm.")
        if t.get("recipient_country") and t.get("recipient_country") != country:
            block(f"the release was for country '{t.get('recipient_country')}' but the approved list says {recipient} is in '{country}'.", "the gatekeeper reviews it again with the country on the account record.")
        if mtype != "service": block(f"only service messages are sent automatically (this release says {mtype}).")
        rule = ((comp.get("countries") or {}).get(country) or {}).get(mtype)
        if rule != "allow": block(f"compliance at send time: the rule for {country}/{mtype} is {rule!r}, not 'allow'.", "hold it as a draft.")
        if t.get("signoff_digest") != send_policy.signoff_digest(comp, country, mtype):
            block("the legal sign-off or the country's rule changed after this message was released, so the release has expired.", "the gatekeeper reviews it again.")

def ask(reason):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask", "permissionDecisionReason": reason}}))
    sys.exit(0)

if __name__ == "__main__":
    try: main()
    except SystemExit: raise
    except Exception as e: block(f"guard error ({type(e).__name__}: {e}).")
