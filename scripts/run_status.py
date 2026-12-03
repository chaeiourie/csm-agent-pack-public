#!/usr/bin/env python3
"""Run status (WI-03): each step leaves one small JSON file saying what ran, whether it failed, and how old its input is, so the
morning view, the board, the weekly page and deliver.py can lead with a failure, a stale input or a stop instead of looking finished.

Usage: python3 scripts/run_status.py            print the lines /today, the board and deliver.py lead with (nothing when all is well)
       python3 scripts/run_status.py --json     every step's status file, as JSON

Files: state/run_status/<step>.json, one per step, written whole (temp file, then rename): a reader never sees half a file.
  ingest       run date, exit code, account count, sources read (or the STOP message); "running" while it works
  fetch_brief  run date, week, age in days (worked out by the script), result (ok, stale, not_connected, refused, none)
  scribe       run date, finished or stopped, and why
  merge_<kind> run date, complete or not, the candidate rows no analyst decided (scripts/presettle.py merge)
No model. Nothing is sent; nothing outside state/run_status/ is written.
"""
import json, os, sys
from datetime import datetime, timezone
from common import ROOT, today, load_json
from common import plural as count_noun

DIR = "state/run_status"


def _now(): return datetime.now(timezone.utc).isoformat(timespec="seconds")


def write(step, **fields):
    """Replace state/run_status/<step>.json in one step. Never raises: a status file that cannot be written must not stop the step it describes."""
    try:
        rec = {"step": step, "run_date": today().isoformat(), "at": _now(), **fields}
        d = ROOT / DIR; d.mkdir(parents=True, exist_ok=True)
        tmp = d / f".{step}.json.tmp{os.getpid()}"
        tmp.write_text(json.dumps(rec, indent=1) + "\n", encoding="utf-8"); os.replace(tmp, d / f"{step}.json")
        return rec
    except Exception:
        return None


def read(step):
    """The step's status as a dict, None when there is no file, or {"status": "unreadable"} for a damaged file or one that is not an object."""
    try: d = load_json(f"{DIR}/{step}.json")
    except (ValueError, OSError, UnicodeDecodeError): return {"step": step, "status": "unreadable"}
    if d is None: return None
    return d if isinstance(d, dict) else {"step": step, "status": "unreadable"}

def _int(v): return v if isinstance(v, int) and not isinstance(v, bool) else None


def _short(text, n=220):
    t = " ".join(str(text or "").split())
    return t if len(t) <= n else t[: n - 3] + "..."


def ingest_lines(day):
    s = read("ingest")
    if not s: return []
    when = s.get("run_date")
    if s.get("status") == "unreadable": return ["The last ingest left a status file that cannot be read (state/run_status/ingest.json): whether it finished is not known. Run python3 scripts/ingest.py again."]
    if s.get("status") == "running":
        return [f"The last ingest (run date {when}, started {s.get('at')}) did not finish: it was interrupted, or is still running. "
                "The account files are the ones from the ingest before it. Run python3 scripts/ingest.py again."]
    if s.get("exit_code") not in (0, None):
        return [f"The last ingest FAILED (run date {when}): {_short(s.get('message') or 'no message recorded')}. Nothing in the account files changed: "
                "everything below is from the ingest before it."]
    if when and when != day:
        return [f"The account data is stale: the newest ingest is from {when}, not {day}. Everything below rests on that older data."]
    return []


def brief_lines(day):
    s = read("fetch_brief")
    if not s: return []
    if s.get("status") == "unreadable": return ["The brief check left a status file that cannot be read (state/run_status/fetch_brief.json): how old the brief is, is not known."]
    r = s.get("result"); wk = s.get("week") or "unknown week"; age = _int(s.get("age_days")); lim = _int(s.get("max_age_days"))
    if r == "stale":
        age_w = age if age is not None else "an unknown number of"; lim_w = lim if lim is not None else "not set"      # no nested quotes in f-strings: the pack runs on 3.11
        return [f"The competitive brief is stale: week {wk}, built {age_w} days before the run date (limit {lim_w}). Brief cards are last week's or older."]
    if r == "refused": return [f"The competitive brief was refused ({_short(s.get('message'))}); brief cards use whatever older brief is in the inbox (week {wk}), or none."]
    if r == "none": return ["No competitive brief could be found: competitor-news checks (R-12, R-13, E-06) are not assessed."]
    if r == "not_connected" and age is not None and lim is not None and age > lim:
        return [f"The brief publisher is not connected and the brief in the inbox (week {wk}) is {age} days old (limit {lim}): it is stale."]
    return []


def merge_lines(day):
    out = []
    for kind in ("risk", "adoption", "expansion"):
        s = read(f"merge_{kind}")
        if s and s.get("status") == "unreadable": out.append(f"The {kind} merge left a status file that cannot be read (state/run_status/merge_{kind}.json): whether the {kind} review is complete is not known."); continue
        if not s or s.get("complete", True) or s.get("run_date") != day: continue
        u = s.get("undecided"); n = len(u) if isinstance(u, list) else 0
        out.append(f"{kind} review incomplete: {count_noun(n, 'row')}. An analyst batch was never written, so {count_noun(n, kind + ' candidate row')} {'has' if n == 1 else 'have'} no decision"
                   + (" (the risk score carries them at the script's own reading until a person or the analyst decides them)" if kind == "risk" else "")
                   + f". Write the missing batch and run python3 scripts/presettle.py merge {kind} again.")
    rk = None
    if not any(l.startswith("risk ") for l in out):
        try: rk = load_json(f"state/risk/{day}.json")
        except (ValueError, OSError, UnicodeDecodeError): out.append(f"The risk score file state/risk/{day}.json cannot be read: whether the risk review is complete is not known.")
    inc = rk.get("incomplete") if isinstance(rk, dict) else None
    if isinstance(inc, dict):      # the score itself found undecided rows (merge was never run, or the day file was written another way)
        out.append(f"risk review incomplete: {inc.get('undecided')} rows. No analyst decided them; the risk score carries them at the script's own reading. "
                   "Write the missing batch and run python3 scripts/presettle.py merge risk, then python3 scripts/compute_risk.py score.")
    return out


def scribe_lines(day):
    s = read("scribe")
    if s and s.get("status") == "unreadable": return ["The scribe left a status file that cannot be read (state/run_status/scribe.json): whether it finished is not known."]
    if not s or s.get("status") != "stopped": return []
    return [f"The scribe stopped (run date {s.get('run_date')}): {_short(s.get('why'), 400)}. Today's writes and alerts were not filed; run python3 scripts/scribe.py again once that is fixed."]


def run_lines(day):
    """The last unfinished tracked run, whatever its date (in progress or stopped), and a missed working day."""
    try:
        import run_tracker
        return run_tracker.unfinished_lines(day) + run_tracker.missed_day_lines(day)
    except Exception as ex:
        return [f"The run tracker could not be read ({type(ex).__name__}): whether the last run finished is not known."]


def lead_lines(day=None, runs=True):
    """Every failure, staleness or stop, plainest first. Empty when there is nothing to say."""
    day = day or today().isoformat(); out = []
    for name, fn in (("ingest", ingest_lines), ("analyst merge", merge_lines), ("scribe", scribe_lines), ("run tracker", run_lines if runs else None), ("brief", brief_lines)):
        if fn is None: continue
        try: out += fn(day)
        except Exception as ex: out.append(f"The {name} status could not be read ({type(ex).__name__}): whether it finished is not known.")
    return out


def banner_html(day=None):
    """One block for the top of the board and the weekly page; empty when nothing failed, went stale or stopped."""
    import html
    lines = lead_lines(day)
    if not lines: return ""
    return ('<div class="run-status" role="alert" data-run-status style="border:2px solid #b42318;border-radius:8px;padding:8px 12px;margin:8px 0">'
            '<b>Before anything else:</b> ' + " ".join(html.escape(l) for l in lines) + "</div>")


if __name__ == "__main__":
    a = sys.argv[1:]
    if any(x in ("-h", "--help") for x in a): sys.exit(__doc__)
    if "--json" in a:
        d = ROOT / DIR
        print(json.dumps({p.stem: read(p.stem) for p in sorted(d.glob("*.json"))} if d.is_dir() else {}, indent=1)); sys.exit(0)
    ls = lead_lines()
    print("\n".join(ls) if ls else "Nothing failed, went stale or stopped.")
