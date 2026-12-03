#!/usr/bin/env python3
"""Which model each agent role runs on (config/models.json), and the model recorded on what a role wrote. No model call.

Usage: python3 scripts/models.py get <role>                prints the pinned model of one role (sonnet, opus or haiku)
       python3 scripts/models.py check                     every agent's frontmatter `model:` matches config/models.json, and the
                                                           stable-only roles are on a stable model; exit 1 and one line per mismatch
       python3 scripts/models.py stamp <signals.jsonl> ... adds "model" to every reviewed row that has none (the pinned model of the
                                                           row's role; "script" for a row a script settled; signal-triage's model for a row
                                                           it confirmed). When today's state/run_costs.jsonl shows the role ran on another
                                                           model, that model is recorded instead, and validate.py then refuses the row.
The model is written by this script from the config, never by the agent about itself (WI-14, same data, same answer).
"""
import json, re, sys
from pathlib import Path
from common import ROOT, load_json, read_jsonl, write_jsonl
from common import plural as count_noun

FAMILIES = ("haiku", "sonnet", "opus")

def config():
    return load_json("config/models.json") or {}

def roles():
    return dict(config().get("roles") or {})

def role_model(role):
    """The pinned model of one role, or None when the role is not in config/models.json."""
    return roles().get(role)

def family(model_id):
    """'claude-sonnet-4-5' -> 'sonnet'; an unknown id comes back as it is."""
    m = str(model_id or "").lower()
    return next((f for f in FAMILIES if f in m), m)

def frontmatter_model(role):
    p = ROOT / f".claude/agents/{role}.md"
    if not p.is_file(): return None
    head = p.read_text(encoding="utf-8").split("---", 2)[1]
    m = re.search(r"^model: (\S+)\s*$", head, re.M)
    return m.group(1) if m else None

def check():
    """Mismatches between the config and the agent files, as plain lines."""
    out, cfg = [], config(); rs = roles()
    agents = sorted(p.stem for p in (ROOT / ".claude/agents").glob("*.md"))
    for a in agents:
        if a not in rs: out.append(f"{a}: no model in config/models.json")
        elif frontmatter_model(a) != rs[a]: out.append(f"{a}: frontmatter says {frontmatter_model(a)}, config/models.json says {rs[a]}")
    for a in rs:
        if a not in agents: out.append(f"{a}: in config/models.json but there is no .claude/agents/{a}.md")
    st = cfg.get("stable_only") or {}
    for a in st.get("roles") or []:
        if rs.get(a) not in (st.get("models") or []): out.append(f"{a}: pinned to {rs.get(a)}, but it may run only on {', '.join(st.get('models') or [])}")
    return out

def observed(role, day):
    """The model families today's recorded calls of this role ran on (state/run_costs.jsonl); empty when none were recorded."""
    return sorted({family(r.get("model")) for r in read_jsonl("state/run_costs.jsonl") if r.get("date") == day and r.get("agent") == role and r.get("model")})

def deciding_role(row):
    """The role whose reading decided a reviewed row: signal-triage for a row it confirmed, else the row's agent."""
    return "signal-triage" if (row.get("decision") or {}).get("by") == "signal-triage" else row.get("agent")

def row_model(row, day=None):
    """The model to record on one reviewed row, by the role that decided it."""
    if row.get("settled_by") == "script": return "script"
    role = deciding_role(row)
    pinned = role_model(role)
    if pinned is None: return None
    seen = observed(role, day) if day else []
    if seen and seen != [pinned]: return ",".join(seen)      # validate.py refuses a row whose model is not the pinned one
    return pinned

def stamp(path, day=None):
    p = Path(path) if Path(path).is_absolute() else ROOT / path
    if ".candidates." in p.name: return 0, []
    rows = read_jsonl(p); n = 0; drift = []
    day = day or (p.name.split(".")[0] if re.match(r"\d{4}-\d{2}-\d{2}", p.name) else None)
    for r in rows:
        if "model" in r or r.get("status") == "candidate": continue
        m = row_model(r, day)
        if m is None: continue
        r["model"] = m; n += 1
        if m not in ("script", role_model(deciding_role(r))): drift.append(f"{r.get('signal_id')}: {r.get('agent')} ran on {m}, pinned to {role_model(deciding_role(r))}")
    if n: write_jsonl(p, rows)
    return n, drift

def main(a):
    if not a or a[0] in ("-h", "--help"): print(__doc__); return 0
    if a[0] == "get" and len(a) == 2:
        m = role_model(a[1])
        if m is None: print(f"not available: {a[1]} is not in config/models.json"); return 1
        print(m); return 0
    if a[0] == "check":
        bad = check()
        for b in bad: print(f"MISMATCH {b}")
        print("models match config/models.json" if not bad else f"{count_noun(len(bad), 'mismatch')}"); return 1 if bad else 0
    if a[0] == "stamp" and len(a) >= 2:
        rc = 0
        for f in a[1:]:
            n, drift = stamp(f)
            print(f"{f}: model recorded on {count_noun(n, 'row')}")
            for d in drift: print(f"MODEL DRIFT {d}"); rc = 1
        return rc
    print(__doc__); return 2

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
