#!/usr/bin/env python3
"""The exact lines a person adds to config/permissions.json so the guard lets a connector's read tools run.

The guard is default deny: a connector tool that is not in tool_map runs only if it matches read_allowlist. Agents cannot edit
config/permissions.json, so set-up prints what to add and the CSM (or their admin) pastes it. This script only prints; it never
writes any file.

  python3 scripts/connector_lines.py hubspot zendesk            one line per connector server (every read-verb tool on it)
  python3 scripts/connector_lines.py mcp__hubspot__search_companies   the one line for exactly that tool
  python3 scripts/connector_lines.py --stack <name>             the servers a config/stacks/<name>.json lists under connectors.read

Writes back to a system (create a note, update a property) are never allow-listed: map each write tool in tool_map with its capability.
"""
import importlib.util, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("csm_guard", ROOT / ".claude/hooks/guard.py")
guard = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(guard)
SERVER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")

def servers_in(strings):
    """Server names from text such as 'mcp__hubspot__* search and get tools': in order, without repeats."""
    out = []
    for s in strings:
        for m in re.finditer(r"mcp__([A-Za-z0-9][A-Za-z0-9-]*(?:_[A-Za-z0-9-]+)*?)__", str(s)):
            if m.group(1) not in out: out.append(m.group(1))
    return out

def status(tool, perms):
    """'mapped' (tool_map handles it), 'allowed' (read_allowlist already lets it run) or 'blocked'."""
    if any(re.search(m["pattern"], tool) for m in perms.get("tool_map", [])): return "mapped"
    allow = guard.read_allowlist(perms)
    if allow and guard.READ_VERB.match(tool.split("__")[-1]) and not re.search(perms.get("write_like_pattern", "(?!)"), tool) and any(p.search(tool) for p in allow): return "allowed"
    return "blocked"

def lines_for(items, perms):
    """(printable lines, ok). An item is a server name or a full tool name."""
    out, ok = [], True
    for it in items:
        if it.startswith("mcp__"):
            if status(it, perms) != "blocked": out.append(f"{it}: nothing to add ({status(it, perms)} already)."); continue
            hint = guard.how_to_allow(it, perms)
            if hint.startswith("If it only reads"): out.append(f'{it}: add to "read_allowlist":\n    "{guard.tool_line(it)}"')
            else: out.append(f"{it}: {hint}"); ok = False
        elif SERVER.match(it):
            probe = f"mcp__{it}__get_x"
            if status(probe, perms) == "mapped": out.append(f"{it}: its tools are already in tool_map; check each tool's capability there (a read tool needs no allowlist line)."); continue
            if re.search(perms.get("write_like_pattern", "(?!)"), probe.split("__")[1]):
                out.append(f"{it}: the server name contains a write-like word, so the guard blocks every tool on it. Map the tools you need in tool_map instead."); ok = False; continue
            if status(probe, perms) == "allowed": out.append(f"{it}: nothing to add (read_allowlist already covers its read tools)."); continue
            out.append(f'{it}: add to "read_allowlist":\n    "{guard.server_line(it)}"')
        else:
            out.append(f"{it}: not a server name (letters, digits, - and _ only) or a full tool name (mcp__server__tool)."); ok = False
    return out, ok

def main(argv):
    perms = json.loads((ROOT / "config/permissions.json").read_text(encoding="utf-8"))
    items = []
    args = list(argv)
    while args:
        a = args.pop(0)
        if a == "--stack":
            if not args: print("--stack needs a name"); return 2
            f = ROOT / "config/stacks" / f"{args.pop(0)}.json"
            if not f.is_file(): print(f"no such stack file: {f.relative_to(ROOT)}"); return 2
            items += servers_in((json.loads(f.read_text(encoding="utf-8")).get("connectors") or {}).get("read") or [])
        else: items.append(a)
    items = list(dict.fromkeys(items))
    if not items:
        print(__doc__); return 2
    out, ok = lines_for(items, perms)
    print("Connector lines for config/permissions.json. Agents cannot edit that file: you (or your admin) paste these in, then re-run.\n"
          "Only read tools are allowed this way. To let a tool write back to your system, map it in tool_map with its capability instead.\n")
    print("\n".join(out))
    return 0 if ok else 1

if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]): print((__doc__ or "").strip()); sys.exit(0)      # usage, before anything is read or written
    sys.exit(main(sys.argv[1:]))
