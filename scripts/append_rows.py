#!/usr/bin/env python3
"""Add reviewed rows to today's signals file and validate it, in one script call (no shell loops, heredoc Python or pipes).

Usage: python3 scripts/append_rows.py <target> <rows file>
  <target>     signals/<adoption|risk|expansion|wins|quiet>/<today>.jsonl, or <today>.part<NAME>.jsonl for a parallel batch
  <rows file>  state/scratch/<name>.jsonl: the rows you wrote with the Write tool, one JSON object per line

It refuses the whole batch, and changes nothing, when a line is not a JSON object, has no signal_id, carries a signal_id already in
the target or twice in the batch, or has a trigger of another kind (an adoption file takes A-/X- rows, risk R-/X-, expansion E-/X-,
wins W-, quiet Q-). It then writes the target and runs scripts/validate.py on it. If that is not "valid", the target is put back as
it was and the problems are printed: fix the rows file and run it again. Exit 0 only when the rows were added and the file is valid.
It never writes a candidates file, another day's file, or anything outside signals/.
"""
import json, re, subprocess, sys
from pathlib import Path
from common import ROOT, today, plural as count_noun

PREFIX = {"adoption": ("A-", "X-"), "risk": ("R-", "X-"), "expansion": ("E-", "X-"), "wins": ("W-",), "quiet": ("Q-",)}

def _inside(raw, folder):
    p = Path(raw); p = p if p.is_absolute() else ROOT / p
    try: return p.resolve().relative_to((ROOT / folder).resolve()).as_posix()
    except ValueError: return None

def run(target, rows_file, day=None):
    day = day or today().isoformat()
    rel = _inside(target, "signals")
    m = re.fullmatch(r"(adoption|risk|expansion|wins|quiet)/(\d{4}-\d{2}-\d{2})(\.part[A-Za-z0-9]+)?\.jsonl", rel or "")
    if not m: return 1, f"STOP: {target} is not a reviewed signals file (signals/<kind>/<date>.jsonl or .part<NAME>.jsonl). Nothing was written."
    if m.group(2) != day: return 1, f"STOP: {target} is not for the run date {day}. Nothing was written."
    src = _inside(rows_file, "state/scratch")
    if not src or not (ROOT / "state/scratch" / src).is_file(): return 1, f"STOP: the rows file must be an existing file under state/scratch/ ({rows_file}). Nothing was written."
    kind = m.group(1); tgt = ROOT / "signals" / rel
    old = tgt.read_text(encoding="utf-8") if tgt.is_file() else None
    have = {json.loads(l).get("signal_id") for l in (old or "").splitlines() if l.strip()}
    new, seen, errs = [], set(), []
    for n, line in enumerate((ROOT / "state/scratch" / src).read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip(): continue
        try: r = json.loads(line)
        except ValueError as e: errs.append(f"line {n}: not JSON ({e})"); continue
        if not isinstance(r, dict) or not r.get("signal_id"): errs.append(f"line {n}: not a row with a signal_id"); continue
        sid = r["signal_id"]
        if sid in have: errs.append(f"line {n}: {sid} is already in {rel}")
        elif sid in seen: errs.append(f"line {n}: {sid} is twice in the rows file")
        if not str(r.get("trigger_id") or "").startswith(PREFIX[kind]): errs.append(f"line {n}: trigger {r.get('trigger_id')!r} does not belong in a {kind} file")
        seen.add(sid); new.append(r)
    if errs: return 1, "NOT ADDED: " + "; ".join(errs[:20]) + ". Nothing was written."
    if not new: return 1, "NOT ADDED: the rows file holds no rows. Nothing was written."
    tgt.parent.mkdir(parents=True, exist_ok=True)
    tgt.write_text((old or "") + ("" if not old or old.endswith("\n") else "\n") + "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in new), encoding="utf-8")
    v = subprocess.run([sys.executable, str(ROOT / "scripts/validate.py"), str(tgt)], cwd=ROOT, capture_output=True, text=True)
    out = (v.stdout + v.stderr).strip()
    if v.returncode or not out.endswith("valid") or "problem" in out.splitlines()[-1]:
        if old is None: tgt.unlink()
        else: tgt.write_text(old, encoding="utf-8")
        return 1, f"NOT ADDED: {rel} did not validate with these rows, so it was put back as it was:\n{out[-1500:]}"
    return 0, f"added {count_noun(len(new), 'row')} to signals/{rel}; validate.py: valid"

if __name__ == "__main__":
    if (ROOT / "state/KILL_SWITCH").exists(): sys.exit("STOP: state/KILL_SWITCH exists. Nothing was written.")
    if len(sys.argv) != 3: sys.exit(__doc__)
    code, msg = run(sys.argv[1], sys.argv[2]); print(msg); sys.exit(code)
