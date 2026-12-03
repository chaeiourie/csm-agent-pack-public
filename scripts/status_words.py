"""One place that reads the words of an export value (contact status, role, ticket priority, ticket status).

An export spells the same value many ways ("Active", "active", " ACTIVE "). Every comparison against such a value goes through
here, so a case or a space never changes a status, a risk score or a customer-safe mark.
"""
import re
from common import plural as count_noun

ACTIVE = ("active", "current", "employed", "enabled", "live", "in post", "yes")
GONE = ("inactive", "left", "former", "departed", "removed", "leaver", "disabled", "deactivated", "terminated", "resigned", "bounced")
CHAMPION_ROLES = ("champion", "executive sponsor", "exec sponsor", "sponsor", "economic buyer")
P1_WORDS = ("p1", "sev1", "sev-1", "sev 1", "critical", "urgent")

def norm(v):
    """Lower case, trimmed, inner runs of spaces, underscores and hyphens read as one space ("Executive_Sponsor" == "executive sponsor")."""
    return re.sub(r"[\s_\-]+", " ", str(v if v is not None else "")).strip().lower()

def contact_active(c):
    """A contact with no status is taken as active (nothing says otherwise). Any other value is active only when it says so."""
    s = norm((c or {}).get("status"))
    return s == "" or s in ACTIVE

def role_is_champion(c):
    return norm((c or {}).get("role")) in CHAMPION_ROLES

def is_p1(priority):
    p = norm(priority).replace(" ", "")
    return p in tuple(w.replace(" ", "") for w in P1_WORDS)

def ticket_is_open(t):
    return norm(t.get("status")) != "closed" and not t.get("closed")

def open_state_known(tickets):
    """True for an empty list (nothing to doubt). False when no ticket carries a status or a closed date: the export cannot say what is open or closed."""
    return not tickets or any(norm(t.get("status")) or t.get("closed") for t in tickets)

def open_state_note(account=None):
    """The one plain statement for a ticket export that cannot say what is open or closed, read from the account's `tickets_open_state` (ingest), or, with no
    account, the capabilities' `ticket_state` (profile): 'open or closed: not available, the ticket export has no status or closed column'. '' when the export says."""
    why = (account or {}).get("tickets_open_state")
    if not why and account is None:
        from common import load_json
        why = (load_json("state/capabilities.json", {}) or {}).get("ticket_state")
    if not why: return ""
    why = re.sub(r"^not available:?\s*", "", str(why)).split(", so ")[0].strip()
    return "open or closed: not available" + (f", {why}" if why else "")

def open_known_for(aid):
    """True when the account's ticket export says what is open (or when there is no ticket list at all: nothing to doubt)."""
    from common import load_json
    a = load_json(f"data/accounts/{aid}.json", {}) or {}
    return a.get("tickets") is None or (not a.get("tickets_open_state") and open_state_known(a.get("tickets")))

def open_p1_text(aid, n):
    """'2 open P1 ticket(s)' when the export says what is open; otherwise the count with the plain statement that open or closed is not available."""
    if open_known_for(aid): return f"{count_noun(n, 'open P1 ticket')}"
    from common import load_json
    note = open_state_note(load_json(f"data/accounts/{aid}.json", {}) or {}) or "open or closed: not available, the ticket export has no status"
    return f"{count_noun(n, 'P1 ticket')} ({note})"
