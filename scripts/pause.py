#!/usr/bin/env python3
"""Pause the scans (leave, holiday, a freeze) and resume them. No model; it writes only state/SCAN_PAUSE.

Usage: python3 scripts/pause.py pause [until <date>] [--reason "text"]   stop every scan from starting; with a date they start again on it
       python3 scripts/pause.py resume                                   remove the pause
       python3 scripts/pause.py status                                   say whether scans are paused (and whether the kill switch is on)
       python3 scripts/pause.py check                                    exit 2 with a STOP line while paused or the kill switch is on

While paused, /scan, /daily-scan, /weekly-plan, /renewal-review and the scheduled runs refuse to start (scripts/run_tracker.py start and begin,
and scripts/scan_plan.py --gate, call this). Reading (/today, /why, /prep) still works on what the last run left. A pause is not the kill
switch (state/KILL_SWITCH, a person's emergency stop for everything) and not the send pause (state/SEND_PAUSE, sending only).
"""
import json, sys
from datetime import date
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
FILE = "state/SCAN_PAUSE"

def _today():
    """The run date (common.today(): csm.timezone, or the pinned demo date), never a clock of this file's own."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import common
    return common.today()

def _read(root):
    try: d = json.loads((Path(root) / FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError): return None
    return d if isinstance(d, dict) else {}

def active(root=ROOT, day=None):
    """The pause that is in force, as {since, until (or None), reason}, or None. A pause with a date ends on that date."""
    d = _read(root)
    if d is None: return None
    u = d.get("until")
    if u:
        try:
            if (day or _today()) >= date.fromisoformat(u): return None
        except ValueError: pass
    return d

def line(root=ROOT, day=None):
    """One plain sentence for a person, or None when scans are not paused."""
    d = active(root, day)
    if d is None: return None
    return ("Scans are paused" + (f" until {d['until']}" if d.get("until") else " until you say /resume") + (f" ({d['reason']})" if d.get("reason") else "")
            + ". No scan starts while this lasts; /today and /why still show what the last run left.")

def kill_line(root=ROOT):
    return "The kill switch is on (state/KILL_SWITCH): nothing runs or is written until a person removes it." if (Path(root) / "state/KILL_SWITCH").exists() else None

def _parse_until(words):
    s = " ".join(words).strip()
    if not s: return None
    try:
        import common
        d = common.parse_date(s)
    except Exception:
        d = None
    if d is None: sys.exit(f"STOP: I could not read {s!r} as a date. Say it like 2026-12-20 or 20 Dec 2026. Nothing was paused.")
    return d

def cmd_pause(args):
    reason = None
    if "--reason" in args:
        i = args.index("--reason"); reason = " ".join(args[i + 1:]).strip() or None; args = args[:i]
    if args[:1] and args[0].lower() == "until":
        args = args[1:]
        if not args: sys.exit("STOP: 'until' needs a date, for example: pause until 2026-12-20. Nothing was paused.")
    until = _parse_until(args) if args else None
    now = _today()
    if until is not None and until <= now: sys.exit(f"STOP: {until.isoformat()} is not after today ({now.isoformat()}). Nothing was paused.")
    p = ROOT / FILE; p.parent.mkdir(parents=True, exist_ok=True)
    import common
    d = {**common.run_stamp(), "since": now.isoformat(), "until": until.isoformat() if until else None, "reason": reason}
    p.write_text(json.dumps(d, indent=1) + "\n", encoding="utf-8")
    print(line() or "paused")
    print("Nothing was sent or changed anywhere else. Say /resume to start scans again" + (" (they also start again on that date)." if until else "."))

def cmd_resume():
    p = ROOT / FILE
    if not p.exists(): print("Scans were not paused. Nothing changed."); return
    p.unlink(); print("Scans are resumed. The next /scan will ask before it runs.")

def main(a):
    c = a[:1]
    if c == ["pause"]: cmd_pause(a[1:])
    elif c == ["resume"]: cmd_resume()
    elif c == ["status"]:
        print(kill_line() or "The kill switch is off.")
        print(line() or "Scans are not paused.")
    elif c == ["check"]:
        k = kill_line(); l = line()
        if k or l: print("STOP: " + " ".join(x for x in (k, l) if x)); sys.exit(2)
        print("not paused")
    else: sys.exit(__doc__)

if __name__ == "__main__":
    if {"-h", "--help"} & set(sys.argv[1:]): print((__doc__ or "").strip()); sys.exit(0)      # usage, before anything is read or written
    main(sys.argv[1:])
