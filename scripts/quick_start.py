#!/usr/bin/env python3
"""Keep the demo out of the CSM's own data on a quick start (WI-01). Called by scripts/start.py (/start <one customer list>) before weekly.py reads the list.
scripts/weekly.py run directly (the scheduled weekly path, and the tests of it) does not move the demo.

In the demo profile, the first quick start:
  - keeps the shipped demo config in demo/config (scripts/setup_interview.py snapshot_demo, as /setup does), so the checks still run on the demo;
  - moves every demo file a run reads out of the way, exactly as /setup's apply does (setup_interview.archive_demo): the demo's exports, reviewed
    signals, board, brief pages and run output go to demo/ and demo/_runtime/, and git stops tracking those paths;
  - marks config/company.json as profile "quick_start" and drops the demo's pinned date, so "today" is the real date in the CSM's time zone
    (scripts/run_date.py says so). Wording, thresholds and competitors stay the demo's until /setup: every view says that once.
On a later quick start with a different list it says how many accounts are replaced by how many, moves the earlier list's reviewed signals
and board aside (printing the undo command) and tags the portfolio, so feedback recorded against one list is never read against another.
It never sends anything and never touches the CSM's file.

Usage (normally called by weekly.py): python3 scripts/quick_start.py status
"""
import hashlib, json, shutil, sys
from pathlib import Path
from common import ROOT, load_json, today

BANNER = "Your own customer list on the demo's set-up: wording, thresholds and competitors are still the demo's until /setup."
PROFILE = "quick_start"
PREPARED = []      # the lines prepare() returned in this process, for weekly.py to print first


def _cfg_path(): return ROOT / "config/company.json"


def _write_cfg(cfg):
    """Write the three keys this module owns (profile, today_override, quick_start) into config/company.json, keeping the rest of the
    file as the CSM and /setup wrote it, line for line. Atomic (temp file, then replace)."""
    import re
    p = _cfg_path(); text = p.read_text(encoding="utf-8")
    text = re.sub(r'^(\s*)"profile":\s*"[^"]*"', lambda m: f'{m.group(1)}"profile": "{cfg["profile"]}"', text, count=1, flags=re.M)
    if "today_override" not in cfg: text = re.sub(r'^\s*"today_override":[^\n]*\n', "", text, count=1, flags=re.M)
    line = '"quick_start": ' + json.dumps(cfg.get("quick_start") or {}, ensure_ascii=False)
    if re.search(r'^\s*"quick_start":', text, re.M): text = re.sub(r'^(\s*)"quick_start":[^\n]*?(,?)$', lambda m: m.group(1) + line + m.group(2), text, count=1, flags=re.M)
    else: text = re.sub(r'^(\s*)("profile":[^\n]*,)$', lambda m: f"{m.group(1)}{m.group(2)}\n{m.group(1)}{line},", text, count=1, flags=re.M)
    json.loads(text)      # never leave a file that does not parse
    tmp = p.with_suffix(".json.tmp"); tmp.write_text(text, encoding="utf-8"); tmp.replace(p)


def is_quick_start(cfg=None):
    return ((cfg if cfg is not None else load_json("config/company.json")) or {}).get("profile") == PROFILE


def portfolio_id(names):
    """A short id for one customer list: the same names in any order give the same id."""
    return hashlib.sha256("\n".join(sorted(" ".join(str(n).casefold().split()) for n in names)).encode("utf-8")).hexdigest()[:10]


def prepare(src):
    """Before the first quick start in the demo: move the demo aside and leave the demo profile. Lines to print."""
    cfg = load_json("config/company.json") or {}
    if cfg.get("profile") != "dummy": return []
    import suggest, weekly      # a file weekly.py would refuse (Excel, no account-name column, unreadable) moves nothing: weekly says why it stops
    try:
        if suggest.excel_stop(Path(src)): return []
        heads, _rows = weekly.read_csv(Path(src)); mapped, _g = weekly.map_headers(heads)
        if "name" not in mapped.values(): return []
    except (Exception, SystemExit): return []
    import setup_interview as S
    S.snapshot_demo()
    moved = S.archive_demo({})
    cfg["profile"] = PROFILE; cfg.pop("today_override", None)
    cfg["quick_start"] = {"file": Path(src).name, "started": today().isoformat(), "note": BANNER}
    _write_cfg(cfg)
    return ["Quick start: the demo's customers, signals, board and pages were moved to demo/ so none of them mixes with yours "
            "(demo/ keeps them for the checks; /setup can still be run at any time)."] + [f"  {l}" for l in moved] + \
           [f"Run date: {today().isoformat()}, today in your time zone (the demo's pinned date no longer applies).", BANNER]


def after_ingest(names):
    """After the list is read: record which portfolio this is; when it replaces an earlier one, say so and move that one's outputs aside."""
    cfg = load_json("config/company.json") or {}
    if not is_quick_start(cfg): return []
    qs = cfg.setdefault("quick_start", {}); new = portfolio_id(names); old = qs.get("portfolio"); out = []
    if old and old != new:
        out.append(f"This list replaces the earlier one: replacing {qs.get('accounts', 'an unknown number of')} accounts with {len(names)}.")
        day = today().isoformat(); dest = ROOT / "state/superseded" / day / f"portfolio-{old}"
        for rel in [f"signals/{k}/{day}.jsonl" for k in ("adoption", "risk", "expansion", "wins", "quiet", "review")] + ["site/board.html", "actions/queue.json"]:
            p = ROOT / rel
            if p.is_file():
                d = dest / rel; d.parent.mkdir(parents=True, exist_ok=True); shutil.move(str(p), str(d))
                out.append(f"  moved aside (from the earlier list): {rel}. To undo: mv {d.relative_to(ROOT)} {rel}")
        out.append("  The board is rebuilt from this list on the next /scan; feedback is tagged with the list it was given on.")
    qs.update({"portfolio": new, "accounts": len(names), "replaced": old if old and old != new else qs.get("replaced")})
    _write_cfg(cfg)
    return out


if __name__ == "__main__":
    if sys.argv[1:] != ["status"]: print(__doc__); sys.exit(0 if any(a in ("-h", "--help") for a in sys.argv[1:]) else 2)
    c = load_json("config/company.json") or {}
    print(json.dumps({"quick_start": is_quick_start(c), **(c.get("quick_start") or {})}, indent=1))
