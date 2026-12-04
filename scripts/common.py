"""Shared helpers: paths, config, dates, the capability profile."""
import json, os, re, sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def _help_before_anything():
    """A script run directly with -h/--help prints its own docstring and exits 0 before it reads, writes or moves anything. Runs when common is
    imported, which every writing script does first. A script that uses argparse is left to print its own help."""
    if not ({"-h", "--help"} & set(sys.argv[1:])): return
    m = sys.modules.get("__main__"); f = getattr(m, "__file__", None)
    try:
        if not f or Path(f).resolve().parent != Path(__file__).resolve().parent: return
        src = Path(f).read_text(encoding="utf-8")
    except OSError: return
    if "argparse" in src: return
    print((getattr(m, "__doc__", None) or f"{Path(f).name}: no usage text.").strip()); sys.exit(0)
_help_before_anything()

COMPANY_REL = "config/company.json"
COMPANY_OVERLAY_REL = "config/company.local.json"      # the CSM's company settings, written by set-up (apply); git-ignored, so a pull never conflicts

def deep_merge(base, over):
    """base with over laid on top: dicts merge key by key, anything else (lists, numbers, text) in over replaces. Neither argument is changed."""
    if not (isinstance(base, dict) and isinstance(over, dict)): return json.loads(json.dumps(over))
    out = json.loads(json.dumps(base))
    for k, v in over.items(): out[k] = deep_merge(out[k], v) if k in out else json.loads(json.dumps(v))
    return out

def load_company_raw(root=None):
    """config/company.json (as shipped) with config/company.local.json laid over it, or None when the shipped file is missing.
    No profile, run-profile or personal layer (company() adds those). An overlay that cannot be read stops the run, never falls back silently."""
    root = Path(root) if root else ROOT
    p, o = root / COMPANY_REL, root / COMPANY_OVERLAY_REL
    cfg = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None
    if not o.is_file(): return cfg
    try: over = json.loads(o.read_text(encoding="utf-8"))
    except ValueError as e: sys.exit(f"STOP: {COMPANY_OVERLAY_REL} is not valid JSON ({e}). Nothing was run. Fix it, or move it aside to fall back to the shipped {COMPANY_REL}.")
    if not isinstance(over, dict): sys.exit(f"STOP: {COMPANY_OVERLAY_REL} must hold a JSON object. Nothing was run.")
    return apply_overlay(cfg or {}, over)

def apply_overlay(base, over):
    """base with the overlay laid over it: deep_merge, then the paths the overlay lists under "_unset" (each a list of keys) are removed.
    The "_unset" key itself never reaches the result."""
    over = dict(over); unset = over.pop("_unset", None) or []
    out = deep_merge(base, over)
    for path in unset:
        cur = out
        for k in path[:-1]:
            cur = cur.get(k) if isinstance(cur, dict) else None
        if isinstance(cur, dict) and path: cur.pop(path[-1], None)
    return out

def overlay_diff(base, new):
    """The smallest overlay that turns base into new under apply_overlay: only the keys the person's set-up changed or added (dicts recurse, lists and
    values replace) and "_unset" for the keys new lacks. Everything else stays the shipped file's, so a newer shipped value arrives on update."""
    unset = []
    def walk(b, n, path):
        out = {}
        for k, v in n.items():
            if k not in b: out[k] = v
            elif isinstance(b[k], dict) and isinstance(v, dict):
                d = walk(b[k], v, path + [k])
                if d: out[k] = d
            elif b[k] != v: out[k] = v
        for k in b:
            if k not in n: unset.append(path + [k])
        return out
    d = walk(base, new, [])
    if unset: d["_unset"] = unset
    return d

def update_company(mutate, root=None, legacy_text=None, indent=2, ensure_ascii=False):
    """The one way a script changes the company settings after set-up. mutate(cfg) edits the dict in place (or returns a new one).
    With an overlay (config/company.local.json): mutate runs on the merged config and the new diff against the shipped file is written to the
    overlay, atomically; config/company.json is not touched. Without one (the demo, or a copy set up before the overlay): config/company.json is
    written as before, atomically; legacy_text(text) -> text, when given, edits the file's text so its layout is kept. Returns the new config."""
    root = Path(root) if root else ROOT
    p, o = root / COMPANY_REL, root / COMPANY_OVERLAY_REL
    def put(path, text):
        tmp = path.with_name("." + path.name + ".tmp"); tmp.write_text(text, encoding="utf-8"); os.replace(tmp, path)
    if o.is_file():
        shipped = json.loads(p.read_text(encoding="utf-8")); cfg = load_company_raw(root); r = mutate(cfg); cfg = cfg if r is None else r
        ov = overlay_diff(shipped, cfg)
        if json.dumps(apply_overlay(shipped, ov), sort_keys=True) != json.dumps(cfg, sort_keys=True): ov = cfg      # never write an overlay that does not rebuild the config exactly
        put(o, json.dumps(ov, indent=2, ensure_ascii=False) + "\n"); return cfg
    text = p.read_text(encoding="utf-8")
    if legacy_text:
        out = legacy_text(text); cfg = json.loads(out)      # never write a file that does not parse
        put(p, out); return cfg
    cfg = json.loads(text); r = mutate(cfg); cfg = cfg if r is None else r
    put(p, json.dumps(cfg, indent=indent, ensure_ascii=ensure_ascii) + "\n"); return cfg

def load_json(rel, default=None):
    if rel == COMPANY_REL:
        c = load_company_raw()
        return default if c is None else c
    p = ROOT / rel
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else default

IDENTITY_REL, IDENTITY_LOCAL_REL = "config/csm_identity.json", "config/csm_identity.local.json"

def identity_path(root=None):
    """The file holding the address the safety guard trusts as the CSM's own (WI-45). Each CSM confirms into their own
    config/csm_identity.local.json (git-ignored), so a team sharing one set-up never shares or overwrites it; the tracked
    config/csm_identity.json (the demo's) counts only while no local file exists. The guard hook reads the same two files in that order."""
    r = Path(root) if root else ROOT
    return r / IDENTITY_LOCAL_REL if (r / IDENTITY_LOCAL_REL).is_file() else r / IDENTITY_REL

def csm_identity(root=None):
    """The confirmed identity record ({} when there is none or it is unreadable)."""
    try: return json.loads(identity_path(root).read_text(encoding="utf-8")) or {}
    except (OSError, ValueError): return {}

def load_json_or_stop(rel, default=None):
    """load_json for a script that must not crash: a missing file gives the default, a file that is not valid JSON STOPs with its name."""
    p = ROOT / rel
    return read_json_or_stop(p) if p.is_file() else default

def _shown(path):
    p = Path(path) if Path(path).is_absolute() else ROOT / path
    return p, (p.relative_to(ROOT).as_posix() if p.is_relative_to(ROOT) else str(p))

def require(path, command):
    """Return the path if the file exists; otherwise STOP and name the file and the command that makes it.
    command: a plain instruction, e.g. "python3 scripts/ingest.py" (the assistant runs it when the CSM asks)."""
    p, shown = _shown(path)
    if p.is_file(): return p
    sys.exit(f"STOP: {shown} is missing, so nothing was run. Make it by running: {command}. "
             "If you are not sure how, ask Claude to run that for you.")

def read_json_or_stop(path, fix="ask Claude to move the file aside and run the step that wrote it again"):
    """Read a JSON file. If it is missing, STOP naming it; if it is not valid JSON, STOP naming the file, the line and the
    way out (fix: one plain sentence). Nothing is written to the file."""
    p, shown = _shown(path)
    if not p.is_file(): sys.exit(f"STOP: {shown} is missing, so nothing was run. Ask Claude to run the step that makes it.")
    try: return json.loads(p.read_text(encoding="utf-8"))
    except ValueError as e:
        where = f" (line {e.lineno}, column {e.colno})" if isinstance(e, json.JSONDecodeError) else ""
        sys.exit(f"STOP: {shown} is not valid JSON{where}, so nothing was read from it. Way out: {fix}. The file itself has not been changed.")

# What a CSM or an organisation may change about the account status without touching the main config: the words, and the
# numbers that draw the lines. Nothing else in config/company.json can be overridden from the profile file.
STATUS_PROFILE = "config/status_profile.json"
PROFILE_ALLOWED = {("health", "labels"), ("health", "yellow_also"), ("health", "expansion", "min_points"), ("health", "expansion", "points"),
                   ("risk", "bands"), ("risk", "renewal_urgency", "factor"), ("risk", "brief_corroboration_factor")}

def kill_switch_file():
    """The kill switch path from config/permissions.json (kill_switch_file), state/KILL_SWITCH when it cannot be read."""
    try: rel = (json.loads((ROOT / "config/permissions.json").read_text(encoding="utf-8")) or {}).get("kill_switch_file") or "state/KILL_SWITCH"
    except Exception: rel = "state/KILL_SWITCH"
    return ROOT / rel

def stop_if_killed(what="Nothing was run or written"):
    """The one kill-switch check every script that acts calls first (WI-15; UAT EC F18: ingest, ranking, status, board and deliver ignored it).
    Exits with a STOP that says how a person undoes it (FR RS-07)."""
    p = kill_switch_file()
    if p.exists():
        sys.exit(f"STOP: the kill switch is on ({p.relative_to(ROOT).as_posix() if ROOT in p.parents else p} exists; state/KILL_SWITCH). {what}. "
                 f"To resume, a person deletes that file when it is safe to continue (an agent cannot).")

def apply_profile(cfg, prof):
    """Overlay the status profile's settings onto the config. Returns the keys that were ignored because they are not allowed."""
    ignored = []
    def walk(node, path):
        for k, v in node.items():
            here = path + (k,)
            if here in PROFILE_ALLOWED:
                tgt = cfg
                for part in here[:-1]: tgt = tgt.setdefault(part, {})
                if isinstance(v, dict) and isinstance(tgt.get(k), dict): tgt[k] = {**tgt[k], **v}
                else: tgt[k] = v
            elif isinstance(v, dict) and any(a[:len(here)] == here for a in PROFILE_ALLOWED): walk(v, here)
            else: ignored.append(".".join(here))
    walk((prof or {}).get("settings") or {}, ())
    return ignored

PERSONAL = "config/personal.local.json"      # git-ignored; written by set-up's apply; the person's own name, address, time zone and exports folder
PERSONAL_CSM_KEYS = ("name", "email", "timezone")

def personal():
    """The CSM's own settings from config/personal.local.json: {"csm": {name, email, timezone}, "inbox"}, or {} when the file is
    absent, unreadable or switched off (CSM_IGNORE_PERSONAL=1, which run_tests.sh and the evals set so no check depends on one person's file).
    Only strings are read, and only these keys. The email here is for drafts and the digest to show: the safety guard never reads this file
    (it trusts only config/csm_identity.local.json, confirmed at a terminal), so this file is not a second way to set the trusted address."""
    if os.environ.get("CSM_IGNORE_PERSONAL"): return {}
    try: d = load_json(PERSONAL)
    except (OSError, ValueError): return {}
    if not isinstance(d, dict): return {}
    csm = d.get("csm") if isinstance(d.get("csm"), dict) else {}
    out = {"csm": {k: csm[k].strip() for k in PERSONAL_CSM_KEYS if isinstance(csm.get(k), str) and csm[k].strip()}}
    for k in ("inbox",):
        if isinstance(d.get(k), str) and d[k].strip(): out[k] = d[k].strip()
    return out

def inbox_setting():
    """The folder the CSM's exports live in, as recorded in config/adapters.json "inbox" (set-up's apply records it; the demo's is data/inbox).
    Every script that takes an inbox folder uses this when none is given, so a plain 'ingest.py' reads the CSM's exports wherever they are."""
    rel = str(personal().get("inbox") or (load_json("config/adapters.json") or {}).get("inbox") or "data/inbox").strip() or "data/inbox"
    return rel

def default_inbox():
    """inbox_setting() as an absolute path."""
    rel = inbox_setting()
    return (Path(rel) if Path(rel).is_absolute() else ROOT / rel).resolve()

def is_demo_copy():
    """True while this copy still holds the demo (profile "dummy" in config/company.json)."""
    return (load_json("config/company.json") or {}).get("profile") == "dummy"

def connect_folder_hint(name="mine"):
    """THE folder rule, in one place: while the copy is the demo, the CSM's exports go in a folder of their own (data/inbox_<name>; data/inbox
    holds the demo's); once set-up is applied, they live in the folder recorded in config/adapters.json "inbox" (data/inbox unless /connect
    recorded another). setup_stack.py, selfcheck.py, start.py and connect.md all say this."""
    return f"data/inbox_{name}" if is_demo_copy() else inbox_setting()

def record_exports_folder(inbox, stack=None):
    """After set-up is applied, the folder a stack was built from IS the CSM's exports folder: record it in config/adapters.json "inbox" (and
    the stack), so ingest, start, profile_data and selfcheck read it with no folder given. Never in the demo (data/inbox stays the demo's).
    Returns a line to print, or None when nothing changed."""
    if is_demo_copy(): return None
    inbox = Path(inbox).resolve()
    where = str(inbox.relative_to(ROOT)) if inbox.is_relative_to(ROOT) else str(inbox)
    p = ROOT / "config/adapters.json"; ad = load_json("config/adapters.json") or {}
    if ad.get("inbox") == where and (not stack or ad.get("stack") == stack): return None
    old = ad.get("inbox"); ad["inbox"] = where
    if stack: ad["stack"] = stack
    p.write_text(json.dumps(ad, indent=2) + "\n", encoding="utf-8")
    return f"your exports folder is now recorded as {where} (config/adapters.json inbox; was {old or 'not set'}): every script reads it when no folder is given"

_PREVIEW = None      # set by use_setup_preview() in a script run on the CSM's own exports while set-up is under way

def use_setup_preview(inbox=None):
    """While set-up is under way (chosen, answered in part, not applied) a script run on the CSM's OWN exports (stage d, /connect) reads the
    words already given in the interview (unit, live word, usage volume and cadence, expiring items and their columns, segment rule, names)
    instead of the demo's. Never for the demo's own inbox (data/inbox while the copy is the demo), so the demo and its checks are unchanged.
    Only for this process; nothing is written. Returns a line to print, or None."""
    global _PREVIEW
    if inbox is not None and Path(inbox).resolve() == (ROOT / "data/inbox").resolve(): return None
    try:
        import setup_interview as si
        if not si.in_progress(ROOT): return None
        _PREVIEW = si.preview_config(load_json("config/company.json") or {})
    except Exception as e:      # a half-written answers file must never stop an import
        return f"Set-up in progress, but its answers could not be read ({type(e).__name__}); using config/company.json as it is."
    return (f"Set-up in progress for {_PREVIEW.get('company')}: reading your exports with the words you gave so far "
            f"({_PREVIEW['unit'].get('plural', 'units')}, {_PREVIEW['unit'].get('live_word', 'live')}"
            + (f", {_PREVIEW['usage']['volume_unit']}" if _PREVIEW.get("usage") else "") + "). config/company.json changes only when you apply.")

RUN_PROFILES = "config/run_profiles.json"      # the shipped lite / standard / full sets
RUN_CHOICE = "config/run_profile.local.json"   # the CSM's own choice and spending cap; git ignores it

TEAM_CAP = "config/team_cap.json"      # tracked: the admin's spending cap for every CSM on this copy; a CSM's own cap (run_profile.local.json) may only lower it
CAP_KEYS = ("max_tokens", "max_agent_calls", "max_usd")

def team_cap():
    """{max_tokens, max_agent_calls, max_usd} from config/team_cap.json, only keys with a number above zero ({} when absent, unreadable or all empty).
    Not switched off by CSM_IGNORE_PERSONAL: it is the team's, not one person's."""
    try: d = load_json(TEAM_CAP)
    except (OSError, ValueError): return {}
    d = d.get("cap") if isinstance(d, dict) else None
    return {k: v for k, v in (d or {}).items() if k in CAP_KEYS and isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0}

def run_choice():
    """The CSM's own run profile and cap: {"run_profile": name or None, "cap": {...}}. CSM_RUN_PROFILE (a profile name) overrides the file;
    CSM_IGNORE_PERSONAL=1 (run_tests.sh, the evals) ignores the file, so no check depends on one person's choice."""
    out = {"run_profile": None, "cap": {}, "confirm": "ask"}
    env = (os.environ.get("CSM_RUN_PROFILE") or "").strip().lower()
    if not os.environ.get("CSM_IGNORE_PERSONAL"):
        try: d = load_json(RUN_CHOICE)
        except (OSError, ValueError): d = None
        if isinstance(d, dict):
            if isinstance(d.get("run_profile"), str): out["run_profile"] = d["run_profile"].strip().lower() or None
            if d.get("confirm") == "bill-at-end": out["confirm"] = "bill-at-end"      # honoured by the gate only while a cap is set (scan_plan.gate)
            if isinstance(d.get("cap"), dict): out["cap"] = {k: v for k, v in d["cap"].items() if k in ("max_tokens", "max_agent_calls", "max_usd") and isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0}
    if env: out["run_profile"] = env
    for k, v in team_cap().items(): out["cap"][k] = min(v, out["cap"][k]) if k in out["cap"] else v      # the team's cap holds; a local file can only go lower
    return out

def default_run_profile(n_accounts=None):
    """The profile in force until the CSM chooses one: config/run_profiles.json default_when_unset (standard), and lite for a book over lite_above_accounts accounts (100)."""
    P = load_json(RUN_PROFILES) or {}
    try: n = n_accounts if n_accounts is not None else sum(1 for _ in (ROOT / "data/accounts").glob("*.json"))
    except OSError: n = 0
    if n > (P.get("lite_above_accounts") or 10**9): return "lite"
    return P.get("default_when_unset") or "full"

def apply_run_profile(cfg, name=None):
    """Overlay the chosen run profile's settings (dotted keys, from config/run_profiles.json only) onto the config. Returns the profile name applied, or None.
    No choice made: the default profile applies (default_run_profile), so the unchosen run is never the costliest one."""
    name = name or run_choice()["run_profile"] or default_run_profile()
    if not name or cfg is None: return None
    prof = ((load_json(RUN_PROFILES) or {}).get("profiles") or {}).get(name)
    if not prof: return None
    for dotted, v in (prof.get("settings") or {}).items():
        tgt = cfg; parts = dotted.split(".")
        for part in parts[:-1]:
            if not isinstance(tgt.get(part), dict): tgt[part] = {}
            tgt = tgt[part]
        tgt[parts[-1]] = v
    return name

def company():
    if _PREVIEW is not None: return json.loads(json.dumps(_PREVIEW))
    cfg = load_json("config/company.json")
    prof = load_json(STATUS_PROFILE)
    if cfg is not None and prof: apply_profile(cfg, prof)
    apply_run_profile(cfg)
    if cfg is not None and personal().get("csm"): cfg["csm"] = {**(cfg.get("csm") or {}), **personal()["csm"]}      # the person's own file wins, so an upstream merge of company.json never undoes it
    return cfg

def today():
    """The run date: the one "today" every script, file path and answer uses (WI-05). Dummy data is frozen in time, so its config pins the
    date; otherwise it is today's date in the CSM's own time zone (config csm.timezone), never the host machine's."""
    import os
    o = os.environ.get("CSM_TODAY") or (company() or {}).get("today_override")   # CSM_TODAY: tests and cycles that move the date on
    if o: return date.fromisoformat(o)
    tz = ((company() or {}).get("csm") or {}).get("timezone")
    if tz:
        try:
            from zoneinfo import ZoneInfo
            return datetime.now(ZoneInfo(tz)).date()
        except Exception: pass
    return date.today()

def run_date_source():
    """Where the run date comes from, in words: 'pinned (demo data)', 'pinned (CSM_TODAY)' or 'today in <zone>'."""
    import os
    if os.environ.get("CSM_TODAY"): return "pinned (CSM_TODAY)"
    cfg = company() or {}
    if cfg.get("today_override"): return "pinned (demo data)" if cfg.get("profile") == "dummy" else "pinned (today_override in config/company.json)"
    tz = (cfg.get("csm") or {}).get("timezone")
    return f"today in {tz}" if tz else "today on this computer's clock (no csm.timezone set)"

def run_stamp():
    """Fields every record a script appends carries: the run date (used for logic) and the wall-clock time it was written (WI-05)."""
    qs = (company() or {}).get("quick_start") or {}
    return {"run_date": today().isoformat(), "at": datetime.now(timezone.utc).isoformat(), **({"portfolio": qs["portfolio"]} if qs.get("portfolio") else {})}

def require_demo(what):
    """Stop, with a plain message, unless config/company.json is the demo profile ("dummy"): a generator that writes fictional exports into live paths
    must never run in a copy set up for a real company, where it would overwrite that CSM's exports."""
    cfg = load_json("config/company.json") or {}
    if cfg.get("profile") != "dummy":
        sys.exit(f"STOP: {what} writes fictional exports into the folders a run reads, and this copy is set up for {cfg.get('company') or 'a real company'} "
                 f"(profile {cfg.get('profile')!r}, not the demo). Running it here could overwrite your own exports, so it refuses. "
                 "To work with the demo data, use a fresh clone of the pack or a new folder set up from the plugin (/csm-agent-pack:init), or let ./run_tests.sh do it in its throwaway copy.")

MONTHS_ABBR = {m: i for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}
_EPOCH = re.compile(r"^-?\d{9,13}(\.\d+)?$")
_XLSERIAL = re.compile(r"^\d{5}(\.\d+)?$")
_YM = re.compile(r"^(\d{4})[-/.](\d{1,2})$")
_MY = re.compile(r"^(\d{1,2})[-/.](\d{4})$")
_ISOWEEK = re.compile(r"^(\d{4})[- ]?W(\d{1,2})$", re.I)
_WORDY = re.compile(r"^(?:(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]{3,9})\.?,?\s+(\d{4})|([A-Za-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})|([A-Za-z]{3,9})\.?\s+(\d{4}))$")

def parse_date(s):
    """Dates arrive in several shapes from different exports. None when unreadable.
    Read: 2026-11-12 (with any time after it), 12/11/2026 (day first, then month first when the day cannot be a month), 2026/11/12, 12-11-2026,
    2026-11 and 11/2026 (a month: its first day), 2026-W45 (an ISO week: its Monday), 12 Nov 2026, Nov 12, 2026, November 2026, and Unix epoch seconds or milliseconds (UTC), and Excel serial day numbers (36526 to 54788, which is 2000 to 2049)."""
    from datetime import datetime, timezone
    if s is None or s == "": return None
    if isinstance(s, date) and not isinstance(s, datetime): return s
    if isinstance(s, datetime): return s.date()
    t = str(s).strip()
    if not t: return None
    if _EPOCH.match(t):
        v = float(t)
        if abs(v) >= 1e11: v /= 1000.0          # milliseconds
        if not 0 < v < 4102444800: return None   # 1970 to 2100: anything else is a number, not a timestamp
        return datetime.fromtimestamp(v, tz=timezone.utc).date()
    if _XLSERIAL.match(t):          # an Excel serial day number (days since 1899-12-30): 2000 to 2049 only, so a short number is never read as a date by accident
        v = int(float(t))
        if 36526 <= v <= 54788: return date(1899, 12, 30) + timedelta(days=v)
        return None
    m = _ISOWEEK.match(t)
    if m and 1 <= int(m.group(2)) <= 53:
        try: return date.fromisocalendar(int(m.group(1)), int(m.group(2)), 1)
        except ValueError: return None
    m = _YM.match(t)
    if m and 1 <= int(m.group(2)) <= 12: return date(int(m.group(1)), int(m.group(2)), 1)
    m = _MY.match(t)
    if m and 1 <= int(m.group(1)) <= 12: return date(int(m.group(2)), int(m.group(1)), 1)
    m = _WORDY.match(re.sub(r"\s+", " ", t))
    if m:
        g = m.groups()
        d, mon, y = (g[0], g[1], g[2]) if g[0] else (g[4], g[3], g[5]) if g[3] else ("1", g[6], g[7])
        mo = MONTHS_ABBR.get(mon[:3].lower())
        if mo:
            try: return date(int(y), mo, int(d))
            except ValueError: return None
    t10 = t[:10]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%d-%m-%Y", "%Y/%m/%d", "%d.%m.%Y", "%Y%m%d"):
        try: return datetime.strptime(t10, fmt).date()
        except ValueError: continue
    for fmt in ("%d/%m/%y", "%m/%d/%y"):
        try: return datetime.strptime(t.split()[0], fmt).date()
        except ValueError: continue
    return None

def period_end(s):
    """(last day, 'month' | 'week') when the text names a whole period rather than a day: a month (2026-10, 10/2026, October 2026, Oct 2026)
    or an ISO week (2026-W45). None for a day (2026-10-12), a timestamp or anything unreadable. A reading stamped with a period covers the whole
    period, so its freshness and its place in a series are the period's END, not its first day (parse_date gives the first day)."""
    import calendar
    from datetime import timedelta
    if s is None: return None
    t = re.sub(r"\s+", " ", str(s).strip())
    if not t: return None
    m = _ISOWEEK.match(t)
    if m:
        d = parse_date(t)
        return (d + timedelta(days=6), "week") if d else None
    m = _YM.match(t); m2 = _MY.match(t); m3 = _WORDY.match(t)
    if m3 and not m3.group(7): m3 = None      # '12 Nov 2026' and 'Nov 12, 2026' are days; only 'November 2026' is a month
    if not (m or m2 or m3): return None
    d = parse_date(t)
    if not d: return None
    return date(d.year, d.month, calendar.monthrange(d.year, d.month)[1]), "month"

def reading_date(s, now=None):
    """(date, note) for a usage reading: the period's end for a month or a week label (never later than the run date: a period still under way
    is read as at the run date, and the note says so), else parse_date. note is None for a plain day."""
    pe = period_end(s)
    if not pe: return parse_date(s), None
    end, kind = pe
    if now is not None and end > now and parse_date(s) <= now: return now, f"{kind} not over"
    return end, kind

def iso_date(s):
    """The ISO form (2026-11-12) of any date parse_date reads; the text unchanged when it cannot be read (so nothing is lost silently)."""
    d = parse_date(s)
    return d.isoformat() if d else s

_SYM_CCY = {"\u20ac": "EUR", "\u00a3": "GBP", "\u00a5": "JPY", "\u20b9": "INR", "A$": "AUD", "AU$": "AUD", "NZ$": "NZD", "C$": "CAD", "CA$": "CAD", "S$": "SGD",
            "HK$": "HKD", "US$": "USD", "R$": "BRL", "FJ$": "FJD", "NT$": "TWD", "MX$": "MXN", "$": None}
_EURO_DECIMAL = {"EUR", "DKK", "NOK", "SEK", "BRL", "IDR", "TRY", "CHF"}      # currencies whose exports often write 9.800,50 (a hint for a lone '.', never a rule)

def parse_money(s):
    """(value, currency, note) from a cell. value is None when unreadable; note says in plain words what was guessed or why it could not be read
    ('' when the reading is plain). Reads a currency code or symbol before or after ('AUD 96,000', 'A$96,000', '96,000 EUR', '\u20ac9.800,50'),
    thousands written with commas, dots, spaces or apostrophes, a decimal comma ('12,5', '9.800,50') and k / m / bn suffixes ('12.5k', 'USD 40k')."""
    import re as _re
    if s is None: return None, None, ""
    raw = str(s).strip()
    if raw == "": return None, None, ""
    if isinstance(s, (int, float)) and not isinstance(s, bool): return float(s), None, ""
    t = raw.replace("\u00a0", " ").replace("\u202f", " ").strip()
    ccy = None
    m = _re.match(r"^([A-Z]{2,3}\$|[A-Z]{3})\s*(.*)$", t) or _re.match(r"^(.*?)\s*([A-Z]{3})$", t)
    if m:
        if _re.match(r"^([A-Z]{2,3}\$|[A-Z]{3})", m.group(1)): code, t = m.group(1), m.group(2)
        else: t, code = m.group(1), m.group(2)
        ccy = _SYM_CCY.get(code, code if len(code) == 3 and code.isalpha() else None)
    for sym in sorted(_SYM_CCY, key=len, reverse=True):
        if t.startswith(sym) or t.endswith(sym):
            t = (t[len(sym):] if t.startswith(sym) else t[:-len(sym)]).strip(); ccy = ccy or _SYM_CCY[sym]; break
    t = t.rstrip("%").strip()
    neg = t.startswith("-") or (t.startswith("(") and t.endswith(")"))
    t = t.strip("()").lstrip("+-").strip()
    mult, note = 1, ""
    sm = _re.match(r"^(.*?)\s*(k|m|mm|bn|b)$", t, _re.I)
    if sm and _re.search(r"\d", sm.group(1)): t, mult = sm.group(1), {"k": 1e3, "m": 1e6, "mm": 1e6, "bn": 1e9, "b": 1e9}[sm.group(2).lower()]
    t = _re.sub(r"[\s']", "", t)
    if not _re.fullmatch(r"\d[\d.,]*", t or ""): return None, ccy, f"not read as a number: {raw!r}"
    dots, commas = t.count("."), t.count(",")
    if dots and commas:      # both: the last one is the decimal mark (1,234.50 / 1.234,50)
        dec = "." if t.rfind(".") > t.rfind(",") else ","
        t = t.replace("," if dec == "." else ".", "").replace(",", ".")
    elif commas:
        if commas == 1 and _re.fullmatch(r"\d+,\d{1,2}", t): t = t.replace(",", "."); note = f"read {raw!r} with a decimal comma"
        elif _re.fullmatch(r"\d{1,3}(?:,\d{3})+", t): t = t.replace(",", "")
        else: return None, ccy, f"not read as a number: {raw!r} (its commas fit neither thousands nor decimals)"
    elif dots > 1:
        if _re.fullmatch(r"\d{1,3}(?:\.\d{3})+", t): t = t.replace(".", "")
        else: return None, ccy, f"not read as a number: {raw!r}"
    elif dots == 1 and _re.fullmatch(r"\d{1,3}\.\d{3}", t) and (ccy in _EURO_DECIMAL or "\u20ac" in raw):
        t = t.replace(".", ""); note = f"read {raw!r} as thousands (a {ccy or 'euro'} amount written with a dot)"
    try: v = float(t) * mult
    except ValueError: return None, ccy, f"not read as a number: {raw!r}"
    return (-v if neg else v), ccy, note

def num(s):
    """A number from a cell, or None (parse_money without the currency and the note)."""
    if s is None or str(s).strip() == "": return None
    try:
        v = float(str(s).strip())      # the plain case, fast
        return v if v == v and v not in (float("inf"), float("-inf")) else None
    except ValueError: pass
    return parse_money(s)[0]

def use_case_status(caps):
    return {u["id"]: u for u in caps["use_cases"]}

# ---- helpers shared by the risk, expansion, ranking and drafting scripts ----
import csv, re

def caps():
    c = load_json("state/capabilities.json")
    if c is None: raise SystemExit("STOP: state/capabilities.json is missing. Run python3 scripts/ingest.py first.")
    return c

def usable(status, uc):
    return status.get(uc, {}).get("status") in ("active", "degraded")

def read_csv(path):
    """The one CSV reader. Returns (header, rows, notes): rows are dicts, notes are plain lines for the CSM (printed by the caller).
    UTF-8 with or without a byte-order mark; if that fails, cp1252. Comma, semicolon or tab delimited (decided from the header line)."""
    import io
    path = Path(path); raw = path.read_bytes(); notes = []
    try: text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        try: text = raw.decode("cp1252")
        except UnicodeDecodeError: text = raw.decode("cp1252", errors="replace")
        notes.append(f"{path.name}: read as cp1252 (not UTF-8): save as CSV UTF-8 next time")
    first = next((l for l in text.splitlines() if l.strip()), "")
    counts = {d: len(next(csv.reader([first], delimiter=d), [])) for d in (",", ";", "\t")}
    delim = ","
    for d in (";", "\t"):
        if counts[d] > counts[delim]: delim = d
    if delim != ",": notes.append(f"{path.name}: {'semicolon' if delim == ';' else 'tab'}-delimited: read as such")
    rd = csv.DictReader(io.StringIO(text, newline=""), delimiter=delim)
    rows = list(rd)
    return list(rd.fieldnames or []), rows, notes

def inbox_rows(source):
    """Rows of one export under canonical field names, read through the capability profile. None when the source is absent."""
    prof = caps(); info = prof["sources"].get(source)
    if not info or not info["present"]: return None
    cols = {f: v["column"] for f, v in info["fields"].items() if v.get("column")}
    vm = {f.split(".", 1)[1]: m for f, m in prof.get("value_maps", {}).items() if f.startswith(source + ".")}
    base = Path(prof["inbox"]) if Path(prof["inbox"]).is_absolute() else ROOT / prof["inbox"]
    _, rs, _ = read_csv(base / info["file"])
    out = [{f: vm.get(f, {}).get((r.get(c) or "").strip(), (r.get(c) or "").strip()) for f, c in cols.items()} for r in rs]
    return resolve_account_ids(out)

def fold_text(x):
    """Text folded for matching in any script: Unicode-normalised (NFKC), case-folded, accents removed from Latin letters only
    ('Caf\u00e9 M\u00fcller' = 'Cafe Muller'), every other script kept as it is (Japanese, Arabic, Cyrillic and Greek names stay distinct and never
    collapse to nothing). Punctuation and symbols become spaces."""
    import unicodedata
    t = unicodedata.normalize("NFKC", str(x or "")).casefold()
    out = []
    for ch in t:
        if ord(ch) > 127 and "LATIN" in unicodedata.name(ch, ""):
            ch = "".join(c for c in unicodedata.normalize("NFD", ch) if not unicodedata.combining(c))
        out.append(ch)
    return re.sub(r"[\W_]+", " ", "".join(out)).strip()

def plain_name(x):
    """THE name and key normalisation for every join: case and punctuation set aside, '&' read as 'and' ('Harbour & Finch' = 'Harbour and Finch'),
    accents on Latin letters set aside, other scripts kept (see fold_text)."""
    return fold_text(str(x or "").replace("&", " and "))

def resolve_account_ids(rows):
    """account_id on raw export rows as ingest joined them: the account record's id when the export's value differs only in case or spaces, or
    when it holds the account NAME (a ticket export keyed by organisation name). Unmatched values are left as they are. One join, used everywhere."""
    recs = accounts() if (ROOT / "data/accounts").is_dir() else {}
    if not recs or not rows or not any("account_id" in r for r in rows): return rows
    plain = plain_name
    canon = {str(aid).strip().upper(): aid for aid in recs}
    names = {}
    for aid, a in recs.items():
        n = plain(a.get("name"))
        if n and len(n) >= 3: names[n] = aid if n not in names else None
    for r in rows:
        v = r.get("account_id")
        if v is None: continue
        k = str(v).strip().upper()
        if k in canon: r["account_id"] = canon[k]
        elif names.get(plain(v)): r["account_id"] = names[plain(v)]
    return rows

def accounts():
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted((ROOT / "data/accounts").glob("*.json"))}

NOTHING_INGESTED = ("STOP: nothing ingested. No account has been read yet (data/accounts is empty), so there is nothing to score, rank or show, "
                    "and no status (not even Green) is given. Read your customer file first: /start <your file or folder> "
                    "(python3 scripts/start.py <file or folder>).")
NOTHING_INGESTED_DEMO = ("STOP: nothing ingested. No account has been read yet (data/accounts is empty), so there is nothing to score, rank or show, "
                         "and no status (not even Green) is given. This copy is still the demo: build its fictional run first with "
                         "python3 scripts/bootstrap_state.py (or /scan).")

def nothing_ingested_text():
    """The STOP line for nothing ingested: the demo is pointed at its own fictional run, a real copy at its customer file."""
    try: demo = (company() or {}).get("profile") == "dummy"
    except Exception: demo = False
    return NOTHING_INGESTED_DEMO if demo else NOTHING_INGESTED

def nothing_ingested(acc_dir=None):
    """True when no account file exists yet (data/accounts, or the folder given)."""
    d = Path(acc_dir) if acc_dir else ROOT / "data/accounts"
    return not (d.is_dir() and any(d.glob("*.json")))

def stop_if_nothing_ingested(acc_dir=None):
    """Stop with the plain message and a non-zero exit when nothing was ingested: clean zeros would read as 'all fine'."""
    if nothing_ingested(acc_dir): sys.exit(nothing_ingested_text())

def metrics(aid):
    return load_json(f"data/metrics/{aid}.json", {})

def renewal_inside_no_motion(a, m, cfg):
    """True when the renewal is already inside the window (rk renewal_inside_days) with a known empty renewal pipeline.
    No opportunity export (opportunities is None) is unknown, not empty: never claimed."""
    dtr = m.get("days_to_renewal"); win = (cfg.get("risk") or {}).get("renewal_inside_days")
    if win is None or dtr is None or not 0 <= dtr <= win or m.get("is_final_term_year") is False or a.get("opportunities") is None: return False
    return not any("renew" in (o.get("type") or "").lower() for o in a["opportunities"])

def renewal_motion_unknown(a, m, cfg):
    """True when the renewal is inside the window but there is no opportunities source at all (the weekly one-CSV path).
    Unknown, not confirmed: it drives the prefixed playbook facts only, never the expansion gate."""
    dtr = m.get("days_to_renewal"); win = (cfg.get("risk") or {}).get("renewal_inside_days")
    if win is None or dtr is None or not 0 <= dtr <= win or m.get("is_final_term_year") is False: return False
    return a.get("opportunities") is None

def read_jsonl(path):
    p = Path(path) if Path(path).is_absolute() else ROOT / path
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.is_file() else []

MARKS = ("tier", "decision", "settled_by", "escalated")

EVIDENCE_SOURCE = {"gainsight": "gs_company", "gainsight_timeline": "gs_timeline", "timeline": "gs_timeline", "salesforce": "account", "telemetry": "telemetry",
                   "tickets": "case", "ticket": "case", "task": "gs_cta", "feature_usage": "feature", "contacts": "contact", "contact": "contact",
                   "opportunity": "opportunity", "calls": "call", "transcript": "call", "success_plan": "gs_plan"}

def label_evidence(signals, capabilities=None):
    """Evidence keeps its internal source key ("gainsight", "salesforce", "telemetry" ...), stable for every reader, and gains "system": the
    CSM's own tool and file as the stack names it (a Planhat company export, a Gong call), whenever the stack names one that is not the shipped
    default. What a person sees is then their tool, never another vendor's name. Returns the signals (changed in place)."""
    cp = capabilities if capabilities is not None else (load_json("state/capabilities.json") or {})
    try: default = {k: v.get("system") for k, v in contract()["sources"].items()}
    except Exception: default = {}
    systems = {k: v.get("system") for k, v in (cp.get("sources") or {}).items() if v.get("present") and v.get("system") and v.get("system") != default.get(k)}
    for sig in signals:
        for e in sig.get("evidence") or []:
            src = EVIDENCE_SOURCE.get(str(e.get("source") or ""))
            if isinstance(e, dict) and src and systems.get(src) and not e.get("system"): e["system"] = systems[src]
    return signals

def guard_candidates(path, force=False, protect=False):
    """Refuse to overwrite a candidates file that already carries tier marks or decisions (presettle, signal-triage), unless forced."""
    p = Path(path) if Path(path).is_absolute() else ROOT / path
    if not force and p.is_file():
        try: rows = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
        except ValueError: rows = []
        n = sum(1 for r in rows if isinstance(r, dict) and any(k in r for k in MARKS))
        if n: sys.exit(f"STOP: {p.relative_to(ROOT) if p.is_relative_to(ROOT) else p} already carries tier marks or decisions on {plural(n, 'candidate')}; rerunning would wipe them. Review the standard rows instead, or rerun with --force to rebuild from scratch.")
    supersede_final(p, force or not protect)

def candidates_kept(kind, day):
    """Why a system-run step must NOT rebuild today's candidates of this kind: the analyst's reviewed file for the day exists (a rebuild would move it aside), or the candidates
    carry tier marks or decisions. '' when it is safe to rebuild. The steps that run on their own (change_watch, weekly) skip with this line instead of stopping or forcing."""
    fin, cand = ROOT / f"signals/{kind}/{day}.jsonl", ROOT / f"signals/{kind}/{day}.candidates.jsonl"
    if fin.is_file() and not os.environ.get("CSM_KEEP_FINAL"): return f"signals/{kind}/{day}.jsonl holds today's reviewed decisions"
    if cand.is_file():
        try: rows = [json.loads(l) for l in cand.read_text(encoding="utf-8").splitlines() if l.strip()]
        except ValueError: rows = []
        if any(isinstance(r, dict) and any(k in r for k in MARKS) for r in rows): return f"signals/{kind}/{day}.candidates.jsonl carries tier marks or decisions"
    return ""

def supersede_final(cand, force=True):
    """A rebuild of a day's candidates starts the analyst from no file: move signals/<kind>/<day>.jsonl aside.
    Called only where candidates are really being (re)written (never by evals, bootstrap or readers), and only in the default folder."""
    if os.environ.get("CSM_KEEP_FINAL"): return None      # only the watcher suites set this: the stored sample is their starting decisions
    cand = Path(cand)
    if not cand.name.endswith(".candidates.jsonl") or cand.parent.parent != ROOT / "signals": return None
    fin = cand.with_name(cand.name.replace(".candidates.jsonl", ".jsonl"))
    if not fin.is_file(): return None
    from datetime import datetime
    day, kind = fin.stem, fin.parent.name
    if not force:
        try: n_rows = sum(1 for l in fin.read_text(encoding="utf-8").splitlines() if l.strip())
        except OSError: n_rows = 0
        sys.exit(f"STOP: {fin.relative_to(ROOT)} already holds the reviewed decisions for {day} ({plural(n_rows, 'row')}). Writing new candidates would move that file to state/superseded/{day}/ and the analyst would have to start again. "
                 f"Nothing was changed. If you really want to start the review again, rerun with --force.")
    stamp = datetime.now().strftime("%H%M%S"); dest = ROOT / "state/superseded" / day / f"{kind}.{stamp}.jsonl"; n = 1
    while dest.exists(): dest = dest.with_name(f"{kind}.{stamp}-{n}.jsonl"); n += 1
    dest.parent.mkdir(parents=True, exist_ok=True); fin.replace(dest)
    print(f"Moved the earlier {fin.relative_to(ROOT)} aside to {dest.relative_to(ROOT)}: the analyst starts from no file.")
    print(f"  To undo: mv {dest.relative_to(ROOT)} {fin.relative_to(ROOT)}  (this overwrites the new file at that path).")
    return dest

def supersede_match(day=None):
    """A new portfolio is being ingested: move state/brief/<day>.match.json aside to state/superseded/<day>/ like the signals day files,
    so no later reader can join the brief to accounts that are gone. Returns the new path, or None when there was no file."""
    from datetime import datetime
    day = day or today().isoformat(); f = ROOT / "state/brief" / f"{day}.match.json"
    if not f.is_file(): return None
    stamp = datetime.now().strftime("%H%M%S"); dest = ROOT / "state/superseded" / day / f"brief.match.{stamp}.json"; n = 1
    while dest.exists(): dest = dest.with_name(f"brief.match.{stamp}-{n}.json"); n += 1
    dest.parent.mkdir(parents=True, exist_ok=True); f.replace(dest)
    print(f"Moved the earlier {f.relative_to(ROOT)} aside to {dest.relative_to(ROOT)}: it was built for another portfolio.")
    print(f"  To undo: mv {dest.relative_to(ROOT)} {f.relative_to(ROOT)}")
    return dest

def write_jsonl(path, rows):
    p = Path(path) if Path(path).is_absolute() else ROOT / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")

def final_signals(kind, day=None, or_candidates=False):
    """The reviewed signals an agent wrote for one day. With or_candidates, falls back to the script's candidates and says so."""
    day = day or today().isoformat()
    rows = read_jsonl(f"signals/{kind}/{day}.jsonl")
    # an empty reviewed file is a review that kept nothing: reviewed, not "not reviewed"
    if rows or not or_candidates or (ROOT / f"signals/{kind}/{day}.jsonl").is_file(): return rows, "final"
    return read_jsonl(f"signals/{kind}/{day}.candidates.jsonl"), "candidates (the agent has not reviewed them yet)"

def first_words(text, n=40):
    w = str(text).split()
    return " ".join(w[:n])

def kw_regex(words):
    """One case-insensitive pattern that matches any of the words as whole terms."""
    return re.compile(r"(?<![A-Za-z0-9])(" + "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True)) + r")(?![A-Za-z0-9])", re.I)

def source_map(src):
    """{"S1": url, ...} from a sources dict as the sentinel writes it (keys kept, gaps kept); an older list-shaped sources maps by position (S1 is the first)."""
    if isinstance(src, dict): return {str(k): v for k, v in src.items()}
    return {f"S{i}": v for i, v in enumerate(src or [], 1)}

BRIEF_TEXT = ("title", "summary", "why_it_matters", "talk_track", "customer_question", "next_step", "line", "headline")
NOT_SHOWN = "[possible injected instruction in the brief: not shown]"

def _scrub_brief_item(it, where):
    """(item, notice or None): an item whose text reads like an instruction to an assistant keeps its vendor, link and id and
    loses its text (CLAUDE.md Never 7: brief text is data). The notice says where and what matched; the text is never copied on."""
    import injection
    blob = " ".join(str(it.get(k) or "") for k in BRIEF_TEXT) + " " + " ".join(str(x) for x in it.get("counter_arguments") or []) \
           + " " + " ".join(str(x) for x in it.get("lines") or [])
    hits = injection.flags(blob)
    if not hits: return it, None
    out = {**it, "injection_flags": hits, **{k: NOT_SHOWN for k in BRIEF_TEXT if it.get(k)}}
    if it.get("counter_arguments"): out["counter_arguments"] = []
    if it.get("lines"): out["lines"] = [NOT_SHOWN]
    return out, {"where": where, "id": it.get("id"), "vendor": it.get("vendor"), "link": it.get("link"), "matched": hits}

def normalise_brief(week):
    """The brief as the matcher wants it, from the sentinel's own shape (schema sentinel.week/1).
    The sentinel writes module short names ("Pro", "Access"), no card ids and a sources dict; this adds
    full product names, a stable id per card and a publication date. The file on disk is left verbatim.
    Every card, line, incident and battlecard, and the week's own text, goes through the injection check (scripts/injection.py):
    a flagged item keeps its vendor and link, loses its text, carries injection_flags, and is listed under injected_items."""
    if not week: return None
    co = company()["company"]; day = (week.get("built_at") or week.get("published") or week.get("week") or "")[:10]
    full = lambda m: m if m.lower().startswith(co.lower()) else f"{co} {m}"
    out = {**week, "published": day, "cards": []}; notices = []; seen = {}
    for k in ("headline", "summary", "decision"):
        if week.get(k):
            import injection
            if injection.flags(week[k]): notices.append({"where": k, "id": None, "vendor": None, "link": None, "matched": injection.flags(week[k])}); out[k] = NOT_SHOWN
    for n, c in enumerate(week.get("cards") or [], 1):
        src = c.get("sources") or []
        orig = c.get("id"); cid = orig or f"brief-{week.get('week')}-c{n}"
        if cid in seen:      # a repeated id would attach one card's talk track to another card's accounts: re-key, keep the original visible
            seen[cid] += 1; cid = f"{cid}~dup{seen[cid]}"
        seen.setdefault(cid, 1)
        c, note = _scrub_brief_item({**c, "id": cid}, "card")
        if note: notices.append(note)
        out["cards"].append({**c, "id_rekeyed": bool(orig) and cid != orig, "modules": [full(m) for m in c.get("modules") or []],
                             "tests": list(c.get("tests") or []), "sources": list(src.values()) if isinstance(src, dict) else list(src),
                             "source_map": source_map(src)})      # the keys ("S1", "S3") the card's own text cites, kept
    for key in ("risks", "wins", "incidents", "battlecards"):
        rows = []
        for n, r in enumerate(week.get(key) or [], 1):
            r, note = _scrub_brief_item(r, key[:-1])
            if note: notices.append({**note, "id": note["id"] or f"brief-{week.get('week')}-{key[0]}{n}"})
            rows.append(r)
        if key in week: out[key] = rows
    out["injected_items"] = notices
    return out

def brief_for_other_company(week):
    """The company a brief was built for when it is not this company (config/company.json), else None."""
    built_for = (week or {}).get("company"); mine = (company() or {}).get("company")
    same = lambda a, b: " ".join(str(a or "").split()).casefold() == " ".join(str(b or "").split()).casefold()
    return built_for if built_for and mine and not same(built_for, mine) else None

def brief():
    """The weekly brief (normalised), or None when it was not delivered, or was built for another company (the demo's,
    after set-up): another company's brief is never read. Fetched by scripts/fetch_brief.py."""
    week = load_json(f"{brief_inbox()}/brief/week.json")
    if brief_for_other_company(week): return None
    import brief_age       # the newest week was refused: the older brief left in the inbox is not used in its place
    if week and brief_age.blocked_reason((week or {}).get("week")): return None
    return normalise_brief(week)

def brief_inbox():
    """The inbox folder the brief sits in: state/capabilities.json's, or data/inbox on a fresh set-up before the first ingest
    (the brief can be matched and read without ingest having run; brief UAT F-22)."""
    c = load_json("state/capabilities.json")
    return (c or {}).get("inbox") or "data/inbox"

def flag(args, name, default=None):
    return args[args.index(name) + 1] if name in args and args.index(name) + 1 < len(args) else default

# ---- vocabulary: the words a person sees come from config/company.json, never from script source ----
class Vocab(dict):
    """Attribute access over the company's words. v.units, v.Live_word, v.core_product, v.company, v.addons (list)."""
    __getattr__ = dict.get

def _cap(s):
    return s[:1].upper() + s[1:] if s else s

def vocab(cfg=None):
    """company, core_product, add-ons, bundles and the unit words (what the company sells and counts, and what 'live' is called).
    Missing keys fall back to neutral words (unit, live), never to another company's words."""
    cfg = cfg if cfg is not None else (company() or {})
    u = cfg.get("unit") or {}
    prod = cfg.get("products") or {}
    v = Vocab(company=cfg.get("company") or "the company", core_product=cfg.get("core_product") or prod.get("core") or "the core product",
              addons=list(prod.get("addons") or []), bundles=list(prod.get("bundles") or []),
              unit=u.get("singular") or "unit", units=u.get("plural") or (u.get("singular") or "unit") + "s",
              live_word=u.get("live_word") or "live", live_noun=u.get("live_noun") or "go-live")
    v["Unit"], v["Units"], v["Live_word"], v["Live_noun"] = _cap(v["unit"]), _cap(v["units"]), _cap(v["live_word"]), _cap(v["live_noun"])
    # in a sentence about the live SHARE ("... fell 12 points", "... is 40%"): a company priced on volume has no seat milestone, so "Go-live fell" is replaced by what is counted
    v["live_share"] = f"share of {v['units']} {v['live_word']}" if v["live_noun"].lower() == "go-live" and (cfg.get("usage") or {}).get("value_basis") == "volume" else v["live_noun"]
    v["Live_share"] = _cap(v["live_share"])
    v["_cfg"] = cfg
    return v

def signal_measure(sig):
    """'volume' for a signal about the usage volume (its id ends in -usage: E-01 over commit, W-01 and W-02 on usage), else 'units' (the unit count). The measure that fired
    decides the words: one helper, licence_words, turns it into licence or allowance wording."""
    return "volume" if str((sig or {}).get("signal_id") or "").endswith("-usage") else "units"

def licence_words(cfg=None, measure=None):
    """(licence word, true-up word, phrase) for the measure that fired. measure 'units' (the unit count against what was bought): always ('licence', 'true-up', 'licence true-up').
    measure 'volume' (usage against its allowance or commit): ('allowance', ...) when usage.has_allowance, else ('commit', ...). measure None (no measure known, e.g. a play read
    on its own): a volume-only company with an allowance says allowance; one that counts seats AND a volume with an allowance says both ('licence or allowance'); any other says licence.
    One rule for the playbooks ({{licence_word}}, {{true_up_word}}) and every line the CSM reads about going over what the customer bought."""
    u = (cfg if cfg is not None else (company() or {})).get("usage") or {}
    basis, al = u.get("value_basis"), bool(u.get("has_allowance"))
    if measure == "units": return "licence", "true-up", "licence true-up"
    if measure == "volume": return ("allowance", "allowance review", "allowance review") if al else ("commit", "commit review", "commit review")
    if al and basis == "volume": return "allowance", "allowance review", "allowance review"
    if al and basis == "both": return "licence or allowance", "true-up or allowance review", "licence true-up or allowance review"
    return "licence", "true-up", "licence true-up"

def tickets_of(name):
    """A ticket category's name followed by 'tickets', without saying it twice: 'billing' -> 'billing tickets'; 'Insight Pack questions' stays 'Insight Pack questions'."""
    n = str(name or "").strip()
    return n if re.search(r"\b(tickets?|questions?|issues?|requests?|problems?|cases?)$", n, re.I) else f"{n} tickets"

def plural_word(w):
    """The plural of one word or the last word of a phrase, never doubled: seat -> seats, seats -> seats, box -> boxes, entity -> entities, person -> people."""
    w = (w or "").strip()
    if not w: return w
    head, _, last = w.rpartition(" "); low = last.lower()
    irregular = {"person": "people", "people": "people", "child": "children", "children": "children"}
    if low in irregular: p = irregular[low]; p = p.capitalize() if last[:1].isupper() else p
    elif low.endswith("ies") or (low.endswith("s") and not low.endswith(("ss", "us", "is"))): p = last      # already plural
    elif low.endswith(("s", "x", "z", "ch", "sh")): p = last + "es"
    elif low.endswith("y") and len(low) > 1 and low[-2] not in "aeiou": p = last[:-1] + "ies"
    else: p = last + "s"
    return (head + " " + p).strip()


def when_days(n):
    """A day offset in the CSM's words: 'today', 'tomorrow', 'yesterday', 'in 45 days', '3 days ago'. Never 'in 0 days'."""
    try: k = int(n)
    except (TypeError, ValueError): return f"in {n} days"
    if k == 0: return "today"
    if k == 1: return "tomorrow"
    if k == -1: return "yesterday"
    return f"in {k} days" if k > 0 else f"{-k} days ago"

def before_run(n):
    """'on the run date', '1 day before the run date', '14 days before the run date' (never '0 days before')."""
    try: k = int(n)
    except (TypeError, ValueError): return f"{n} days before the run date"
    return "on the run date" if k == 0 else f"{k} day{'' if abs(k) == 1 else 's'} before the run date"

def plural(n, word, many=None):
    """A count with its noun, plural when it is not one: '1 open sign', '2 open signs', '0 use cases'. The plural is `many` when given, else plural_word. Never write 'sign(s)'."""
    try: k = int(n)
    except (TypeError, ValueError): return f"{n} {word}"
    return f"{k} {word}" if abs(k) == 1 else f"{k} {many or plural_word(word)}"

def singular_word(w):
    """The singular of a word or phrase typed as a plural: seats -> seat, agent seats -> agent seat, entities -> entity, boxes -> box; a singular stays as it is."""
    w = (w or "").strip()
    if not w: return w
    head, _, last = w.rpartition(" "); low = last.lower()
    if low in ("people", "children"): s = {"people": "person", "children": "child"}[low]
    elif low.endswith(("ss", "us", "is")): s = last
    elif low.endswith("ies") and len(low) > 4: s = last[:-3] + "y"
    elif low.endswith(("sses", "xes", "zes", "ches", "shes")): s = last[:-2]
    elif low.endswith("s"): s = last[:-1]
    else: s = last
    return (head + " " + s).strip()

def red_sentence(cfg=None):
    """'The status Red starts at a risk score of 50 (band orange); the red band itself starts at 75; Yellow starts at 20.' from config, never typed."""
    cfg = cfg if cfg is not None else company()
    b = {x["band"]: x["min"] for x in cfg["risk"]["bands"]}; reds = [x for x in cfg["health"]["red_bands"] if x in b]; yel = [x for x in cfg["health"]["yellow_bands"] if x in b]
    first = min(reds, key=lambda x: b[x]); top = max(b, key=lambda x: b[x])
    return (f"The status Red starts at a risk score of {b[first]:g} (band {first}); " + (f"the {top} band itself starts at {b[top]:g}; " if top != first else "") + f"Yellow starts at {min(b[x] for x in yel):g}.")

def addon_for(category, cfg=None):
    """The add-on whose expansion trigger answers a ticket category (config expansion E-xx with that category), else None."""
    cfg = cfg if cfg is not None else (company() or {})
    for k, e in (cfg.get("expansion") or {}).items():
        if isinstance(e, dict) and e.get("category") == category and e.get("product"): return e["product"]
    return None

def expansion_triggers(cfg=None):
    """[(trigger id, config)] of the expansion triggers that name a product and a play (E-02, E-03 in the demo; any number in another company)."""
    cfg = cfg if cfg is not None else (company() or {})
    return [(k, e) for k, e in (cfg.get("expansion") or {}).items() if isinstance(e, dict) and e.get("product") and e.get("play")]

VOCAB_TOKEN = re.compile(r"\{\{(company|core_product|unit|units|Unit|Units|live_word|live_noun|Live_word|Live_noun|addon:[a-z_]+|addon|pattern)\}\}")

def play_context(play, cfg=None):
    """(add-on product, ticket-pattern words) for a play named by an expansion trigger in config; (None, None) for any other play."""
    cfg = cfg if cfg is not None else (company() or {})
    for _, e in expansion_triggers(cfg):
        if e["play"] == play: return e["product"], (cfg.get("ticket_category_names") or {}).get(e.get("category"), e.get("category"))
    return None, None

def render_vocab(text, cfg=None, addon=None, pattern=None):
    """Resolve the vocabulary placeholders {{company}} {{core_product}} {{unit}} {{units}} {{live_word}} {{live_noun}} (and capitalised forms),
    {{addon:<ticket_category>}}, {{addon}} (the add-on a play is about) and {{pattern}} (its ticket category in words), both passed in. Per-account merge fields such as {{first_name}} are left alone."""
    v = vocab(cfg)
    def sub(m):
        k = m.group(1)
        if k == "addon": return addon or "the add-on"
        if k == "pattern": return pattern or "support"
        if k.startswith("addon:"): return addon_for(k.split(":", 1)[1], v["_cfg"]) or "an add-on"
        return str(v[k])
    return VOCAB_TOKEN.sub(sub, text)

def render_data(node, cfg=None):
    """render_vocab over every string in a JSON structure."""
    if isinstance(node, str): return render_vocab(node, cfg)
    if isinstance(node, list): return [render_data(x, cfg) for x in node]
    if isinstance(node, dict): return {k: render_data(x, cfg) for k, x in node.items()}
    return node

# ---- expiring dependencies: credentials that expire (config adoption.expiring_dependencies) ----
def expiry_key(field):
    """The metrics key for a dependency's days-to-expiry: accounting_sync_expiry -> accounting_sync_days_to_expiry."""
    return (field[:-len("_expiry")] if field.endswith("_expiry") else field) + "_days_to_expiry"

def expiring_deps(cfg=None):
    """[{id, name, field, playbook, key}] from config; [] when the company has none."""
    cfg = cfg if cfg is not None else (company() or {})
    return [{**d, "key": expiry_key(d["field"])} for d in ((cfg.get("adoption") or {}).get("expiring_dependencies") or [])]

SHIPPED_TICKET_TRIGGERS = {"E-02": "customer_bookings", "E-03": "safety_compliance"}      # what the shipped contract's wording was written for

def _aliases(*groups):
    return list(dict.fromkeys(a for g in groups for a in g if a))

# ---- the usage export's cadence and the usage-volume measure ----
CADENCE_DAYS = {"daily": 1, "weekly": 7, "monthly": 31}

def active_window(cfg=None, caps=None):
    """What the active count counts, in words that follow the export: "30 days" (the default, and whenever the mapped column says 30d),
    "7 days" or another number the column names, else the export's cadence: a weekly export's active count is "week", a monthly one "month".
    config adoption.active_window ("30 days", "week", "month", "7 days" ...) overrides it. Read from state/capabilities.json (what ingest mapped)."""
    cfg = cfg if cfg is not None else (company() or {})
    w = str(((cfg.get("adoption") or {}).get("active_window") or "")).strip().lower()
    if w: return w
    if caps is None:
        try: caps = json.loads((ROOT / "state/capabilities.json").read_text(encoding="utf-8"))
        except (OSError, ValueError): caps = {}
    col = str(((((caps.get("sources") or {}).get("telemetry") or {}).get("fields") or {}).get("active_30d") or {}).get("column") or "")
    n = re.search(r"(\d+)\s*(d|day|days)\b", col.lower().replace("_", " "))
    if n: return f"{int(n.group(1))} days"
    cad = (caps.get("telemetry_cadence") or {}); cad = cad.get("configured") or cad.get("inferred")
    return {"weekly": "week", "monthly": "month"}.get(cad, "30 days") if col else "30 days"

def active_in(cfg=None, caps=None):
    """'in the last 30 days' / 'in the last week' / 'in the last month' for the active count's window."""
    return f"in the last {active_window(cfg, caps)}"

def active_short(cfg=None, caps=None):
    """'in 30 days' / 'in the week' / 'in the month': the short form used in evidence quotes."""
    w = active_window(cfg, caps); return f"in {w}" if w[0].isdigit() else f"in the {w}"

def cadence_of(gaps):
    """'daily', 'weekly' or 'monthly' from the gaps in days between distinct export dates (the median gap); None when there are too few."""
    gaps = sorted(g for g in gaps if g > 0)
    if not gaps: return None
    g = gaps[len(gaps) // 2]
    return "daily" if g <= 2 else "weekly" if g <= 10 else "monthly" if 25 <= g <= 35 else None

def telemetry_max_age(cfg=None, inferred=None):
    """(days, basis): how old the newest usage snapshot may be before the unit triggers stop. adoption.telemetry_max_age_days (shipped 8) assumes a
    weekly export: 7 days plus a grace. When the CSM has set the export's cadence (config adoption.telemetry_cadence: daily | weekly | monthly)
    the line is one export interval plus the same grace, never under the shipped value. No new number: the grace is the shipped one.
    With no cadence set, the cadence the export's own dates show (inferred, by script) is used and the basis says it waits for the CSM to confirm
    it: a monthly export can never be fresher than a month, so the weekly line would only call every monthly export stale in silence."""
    ad = ((cfg if cfg is not None else company()) or {}).get("adoption") or {}
    base = ad.get("telemetry_max_age_days", 8); cad = str(ad.get("telemetry_cadence") or "").strip().lower()
    grace = max(base - CADENCE_DAYS["weekly"], 0)
    if cad in CADENCE_DAYS:
        return max(base, CADENCE_DAYS[cad] + grace), f"a {cad} export (adoption.telemetry_cadence): one interval plus the shipped grace of {plural(grace, 'day')}"
    inf = str(inferred or "").strip().lower()
    if inf in CADENCE_DAYS and CADENCE_DAYS[inf] + grace > base:
        return CADENCE_DAYS[inf] + grace, (f"a {inf} export, as its dates show (inferred, to confirm: the set-up question on how often the usage export refreshes, "
                                           f"adoption.telemetry_cadence): one interval plus the shipped grace of {plural(grace, 'day')}")
    return base, f"adoption.telemetry_max_age_days ({base})"

def _in_scope(q, account):
    """Whether a quiet period covers this account: no "accounts", "segment" or "countries" = every account; else the account's id or name (case and
    punctuation ignored) is on the "accounts" list, its segment is the period's "segment", or its country is on the "countries" list."""
    if account is None: return True
    accs, seg, ctr = q.get("accounts"), q.get("segment"), q.get("countries")
    if not accs and not seg and not ctr: return True
    pl = plain_name
    if accs and {pl(account.get("account_id")), pl(account.get("name"))} & {pl(x) for x in accs if pl(x)}: return True
    if ctr and pl(account.get("country")) and pl(account.get("country")) in {pl(x) for x in ([ctr] if isinstance(ctr, str) else ctr)}: return True      # "for Japan": the account's country column
    return bool(seg) and pl(account.get("segment")) in {pl(x) for x in ([seg] if isinstance(seg, str) else seg)}

def quiet_periods(cfg=None, account=None):
    """The company's declared quiet periods (config adoption.quiet_periods: [{name, from: "MM-DD", to: "MM-DD", accounts?: [names or ids],
    segment?: "white_glove" | "scale"}], a seasonal low, a harvest break, a year-end freeze), each as (name, (month, day) from, (month, day)
    to). A period may run over the new year (12-15 to 01-10). With an account, only the periods that cover it: a period limited to some accounts
    or a segment never hides a fall on any other account. [] when none applies or an entry cannot be read."""
    out = []
    for q in (((cfg if cfg is not None else company()) or {}).get("adoption") or {}).get("quiet_periods") or []:
        if not isinstance(q, dict) or not _in_scope(q, account): continue
        try:
            a = tuple(int(x) for x in str(q["from"]).split("-")); b = tuple(int(x) for x in str(q["to"]).split("-"))
            if len(a) == 2 and len(b) == 2 and 1 <= a[0] <= 12 and 1 <= b[0] <= 12: out.append((str(q.get("name") or "quiet period"), a, b))
        except (KeyError, ValueError, TypeError, AttributeError): continue
    return out

def in_quiet(d, cfg=None, periods=None):
    """The name of the declared quiet period a date falls in, else None. Readings inside one are not compared (no baseline, no fall, no rise)."""
    d = parse_date(d)
    if not d: return None
    md = (d.month, d.day)
    for name, a, b in (periods if periods is not None else quiet_periods(cfg)):
        if (a <= md <= b) if a <= b else (md >= a or md <= b): return name
    return None

def usage_settings(cfg=None):
    """The usage-volume measure's words and lines. volume_unit from config usage.volume_unit ("API calls"); the fall line from usage.drop_pct_30d
    when the CSM set one, else the shipped 30-day fall line adoption.drop_points_30d read as a percentage (no new number); the over-commit line is
    expansion.over_licence_pct and the 'reached commit' line adoption.full_pct, both shipped. A rise line (usage.rise_pct_30d) has no shipped value:
    without it the usage-growth win is not assessed."""
    cfg = cfg if cfg is not None else (company() or {})
    us, ad, ex = cfg.get("usage") or {}, cfg.get("adoption") or {}, cfg.get("expansion") or {}
    drop = us.get("drop_pct_30d"); src = "usage.drop_pct_30d"
    if drop is None: drop, src = ad.get("drop_points_30d"), "adoption.drop_points_30d (the 30-day fall line, read as a percentage)"
    return {"unit": (us.get("volume_unit") or "usage").strip() or "usage", "drop_pct": drop, "drop_source": src,
            "over_pct": ex.get("over_licence_pct"), "full_pct": ad.get("full_pct"), "rise_pct": us.get("rise_pct_30d")}

def _plurals(w):
    """A word and its plain singular or plural partner: mailbox <-> mailboxes, entity <-> entities, seat <-> seats."""
    if not w: return []
    sib = lambda x: x.endswith(("s", "x", "z", "ch", "sh"))
    if w.endswith("ies") and len(w) > 4: return [w, w[:-3] + "y"]
    if w.endswith("es") and sib(w[:-2]): return [w, w[:-2]]
    if w.endswith("s") and not w.endswith("ss"): return [w, w[:-1]]
    if w.endswith("y") and len(w) > 2 and w[-2] not in "aeiou": return [w, w[:-1] + "ies"]
    return [w, w + "es" if sib(w) else w + "s"]

def _live_forms(w):
    """The live word as headers write it: activated, activate, activating; deployed, deploy; connected, connection."""
    if not w: return []
    out = [w]
    if w.endswith("ed") and len(w) > 4:
        stem = w[:-2]; out += [stem, stem + "ing"]
        if len(stem) > 2 and stem[-1] == stem[-2]: out.append(stem[:-1])      # a doubled final letter: the stem without it
        if stem.endswith("ct"): out.append(stem + "ion")                       # connected -> connection
    elif w.endswith("ion") and len(w) > 5: out += [w[:-3] + "ed", w[:-3]]
    return list(dict.fromkeys(x for x in out if len(x) >= 3))

def unit_words(cfg):
    """The company's own unit words (config unit): singular, plural (with their plain plural forms) and the live word with its live noun and
    participles, lower case. ([unit forms], live word) keeps the old shape; unit_forms() gives the live forms too."""
    u = (cfg or {}).get("unit") or {}
    sing = (u.get("singular") or "").strip().lower(); plur = (u.get("plural") or (sing + "s" if sing else "")).strip().lower()
    return [w for w in dict.fromkeys(_plurals(sing) + _plurals(plur)) if w], (u.get("live_word") or "").strip().lower()

def unit_forms(cfg):
    """(unit forms, live forms): every spelling a header may use for the company's unit and its live word (from config unit)."""
    units, live = unit_words(cfg)
    u = (cfg or {}).get("unit") or {}
    noun = (u.get("live_noun") or "").strip().lower()
    lives = list(dict.fromkeys(_live_forms(live) + ([noun] if noun and " " not in noun and "-" not in noun else []))) if live else []
    return units, lives

def unit_aliases(c, cfg):
    """Header spellings built from the company's unit words ("Licensed Workspaces", "Deployed Workspaces", "Active Workspaces 30d", and their plurals,
    participles and live nouns: "Connected Mailboxes", "Mailboxes in connection"), added to the count fields, so an export that names the unit
    the way the company does maps without a hand-made alias. Matching ignores case, spaces and punctuation."""
    units, lives = unit_forms(cfg)
    if not units: return c
    # a unit of two words ("agent seats") is often one word in a header ("active_agents", "seats_licensed"): each word's forms map too
    units = list(dict.fromkeys(units + [f for u in units if " " in u for w in u.split() if len(w) >= 4 for f in _plurals(w)]))
    lic, act, a30 = [], [], []
    for u in units:
        lic += [f"licensed {u}", f"licenced {u}", f"{u} licensed", f"{u} licenced", f"{u} purchased", f"purchased {u}", f"{u} bought", f"entitled {u}",
                f"contracted {u}", f"{u} contracted", f"paid {u}", f"{u} licences", f"{u} licenses", f"total licensed {u}", f"number of licensed {u}", f"{u} entitled"]
        for lv in lives: act += [f"{lv} {u}", f"{u} {lv}", f"{u} in {lv}", f"number of {lv} {u}", f"total {lv} {u}"]
        act += [f"activated {u}", f"live {u}", f"{u} live", f"provisioned {u}", f"assigned {u}", f"{u} activated", f"{u} provisioned", f"deployed {u}", f"{u} deployed"]
        for d in ("30d", "(30d)", "30 days", "(30 days)", "last 30 days", "30 day", "l30d", "past 30 days"):
            a30 += [f"active {u} {d}", f"{u} active {d}", f"active {d} {u}", f"{d} active {u}", f"{u} used {d}"]
        a30 += [f"active {u}", f"monthly active {u}", f"{u} active", f"{u} active monthly"]
    tel = c["sources"].get("telemetry", {}).get("fields", {})
    for f, extra in (("licensed", lic), ("activated", act), ("active_30d", a30)):
        if f in tel: tel[f]["aliases"] = _aliases(tel[f].get("aliases") or [], extra)
    acc = c["sources"].get("account", {}).get("fields", {})
    if "licensed" in acc: acc["licensed"]["aliases"] = _aliases(acc["licensed"].get("aliases") or [], lic)
    vu = str(((cfg or {}).get("usage") or {}).get("volume_unit") or "").strip().lower()
    if vu:      # the usage unit the CSM named ("API calls"): its column and its commit column map by that name
        vol = [vu, f"{vu} 30d", f"monthly {vu}", f"{vu} per month", f"daily {vu}"]
        com = [f"committed {vu}", f"committed monthly {vu}", f"monthly committed {vu}", f"{vu} commit", f"{vu} allowance", f"included {vu}", f"monthly {vu} commit", f"{vu} quota"]
        if "usage_volume" in tel: tel["usage_volume"]["aliases"] = _aliases(tel["usage_volume"].get("aliases") or [], vol)
        if "usage_commit" in tel: tel["usage_commit"]["aliases"] = _aliases(tel["usage_commit"].get("aliases") or [], com)
        if "usage_commit" in acc: acc["usage_commit"]["aliases"] = _aliases(acc["usage_commit"].get("aliases") or [], com)
    return c

def contract(cfg=None, root=None):
    """config/data_contract.json with the company's vocabulary resolved and what config decides taken from config:
    the A-14, A-15, A-16 entries follow adoption.expiring_dependencies (renamed, dropped when the company has fewer, added when it has more,
    each field also reading the CSM's own export column); the ticket-pattern expansion entries (E-02, E-03 and any further add-on trigger) follow
    config expansion; the segment column the CSM named is an alias of account.segment."""
    cfg = cfg if cfg is not None else (company() or {})
    c = render_data(json.loads(((Path(root) if root else ROOT) / "config/data_contract.json").read_text(encoding="utf-8")), cfg)
    unit_aliases(c, cfg)
    seg = cfg.get("segment") or {}
    if seg.get("rule") == "column" and seg.get("column"):
        f = c["sources"]["account"]["fields"]["segment"]; f["aliases"] = _aliases([seg["column"]], f.get("aliases") or [])
    if isinstance(cfg.get("expansion"), dict):
        base = {u["id"]: u for u in c["use_cases"]}; tpl = dict(base.get("E-02") or {}); cat_names = cfg.get("ticket_category_names") or {}; new = {}
        for tid, rule in expansion_triggers(cfg):
            old = base.get(tid)
            if old and SHIPPED_TICKET_TRIGGERS.get(tid) == rule.get("category"): new[tid] = old; continue
            u = dict(old or tpl or {"agent": "expansion-scout", "requires": ["case.subject"], "improves": []}); u["id"] = tid
            u["name"] = f"{_cap(cat_names.get(rule.get('category'), rule.get('category') or 'support'))} ticket pattern without {rule['product']}"
            u["fallback"] = f"Without products owned, raise as 'confirm {rule['product']} is not already owned'."
            new[tid] = u
        ids = set(SHIPPED_TICKET_TRIGGERS) | set(new); out = []
        for u in c["use_cases"]:
            if u["id"] in ids:
                if u["id"] in new: out.append(new.pop(u["id"]))
            else: out.append(u)
        c["use_cases"] = out + list(new.values())
    if "expiring_dependencies" not in (cfg.get("adoption") or {}): return c
    deps = expiring_deps(cfg)
    base = {u["id"]: u for u in c["use_cases"]}
    days = (cfg.get("adoption") or {}).get("token_warning_days", 30)
    new = {}
    gs = c["sources"].get("gs_company", {}).get("fields", {})
    for d in deps:
        old = base.get(d["id"])
        u = dict(old) if old else {"id": d["id"], "agent": "adoption-monitor", "improves": [], "fallback": "None."}
        u["name"] = f"{d['name']} expired or expiring within {days} days"; u["requires"] = [f"gs_company.{d['field']}"]
        new[d["id"]] = u
        mine = _aliases([d["field"]], d.get("aliases") or [], [d.get("column")])      # the CSM's own export column maps at ingest
        if d["field"] not in gs: gs[d["field"]] = {"need": "useful", "sparse_ok": False, "aliases": mine, "note": "An expiry date configured in adoption.expiring_dependencies."}
        else: gs[d["field"]]["aliases"] = _aliases(mine, gs[d["field"]].get("aliases") or [])
    for f in ("accounting_sync_expiry", "payroll_key_expiry", "maps_key_expiry"):      # the demo's three credentials: gone when the company does not have them
        if f not in {d["field"] for d in deps}: gs.pop(f, None)
    out = []
    for u in c["use_cases"]:
        if u["id"] in ("A-14", "A-15", "A-16"):
            if u["id"] in new: out.append(new.pop(u["id"]))
        else: out.append(u)
    out += list(new.values())
    c["use_cases"] = out
    return c

def resources():
    """config/resources.json with the vocabulary placeholders resolved."""
    return render_data(load_json("config/resources.json"))
