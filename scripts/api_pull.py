#!/usr/bin/env python3
"""Pull records from any REST API into the inbox as CSV, so a tool with no export and no connector still works.

Usage: python3 scripts/api_pull.py config/api_sources/<name>.json [--dry] [--since <date|last>]
The source file says where to fetch, how to page, and where to write. No code is written per tool:

  {"name": "crm-companies", "capability": "salesforce.read", "url": "https://api.example.example/v3/companies?limit=100",
   "auth": {"header": "Authorization", "prefix": "Bearer ", "env": "CRM_API_TOKEN"},        (or "auth": "managed": the environment's
   "records_path": "results",                                                                 network secret adds the header itself)
   "next": {"in": "body", "path": "paging.next.link"},      also {"in": "header", "name": "Link"}, {"in": "page", "param": "page"} or omit
   "write_to": "crm/companies.csv", "max_pages": 50,
   "since_param": "updated_after", "since_format": "%Y-%m-%dT%H:%M:%SZ", "id_column": "id"}      (only for --since)

--since asks only for records changed after a time: the source names the API's parameter (since_param) and its format
(since_format: a strftime pattern, or "epoch" / "epoch_ms"). "last" is the start time of the previous successful pull, kept
in state/api_pulls.json; a failed pull does not move it. The rows are merged into the existing inbox file by id_column
(a changed record replaces its old row, a new one is added) instead of replacing the file.

Rules it keeps: the key is read from an environment variable or left to the environment's secret store, and is
never written anywhere; only the host in "url" is ever contacted, and a next-page link to another host is refused;
only GET; the capability named must be "auto" in config/permissions.json; the kill switch stops it. Nested fields
become dotted column names ("properties.name"), which scripts/setup_stack.py then maps like any other header.
"""
import csv, json, os, re, sys, urllib.request
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlencode, parse_qsl, urlunsplit
from common import ROOT, flag, load_json, load_json_or_stop, read_json_or_stop
from common import plural as count_noun

def dig(o, path):
    for k in [x for x in (path or "").split(".") if x]:
        o = o.get(k) if isinstance(o, dict) else None
        if o is None: return None
    return o

def flat(o, pre=""):
    out = {}
    for k, v in o.items():
        if isinstance(v, dict): out.update(flat(v, f"{pre}{k}."))
        else: out[f"{pre}{k}"] = "; ".join(map(str, v)) if isinstance(v, list) else ("" if v is None else v)
    return out

def http_get(url, headers):
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers, method="GET"), timeout=30) as r:
        return json.loads(r.read().decode("utf-8", "replace")), dict(r.headers)

def with_param(url, k, v):
    u = urlsplit(url); q = dict(parse_qsl(u.query)); q[k] = v
    return urlunsplit(u._replace(query=urlencode(q)))

def since_value(when, fmt=None):
    """A date or ISO time as the API wants it. A time without a zone is read as UTC."""
    t = datetime.fromisoformat(str(when).replace("Z", "+00:00"))
    t = t.replace(tzinfo=timezone.utc) if t.tzinfo is None else t
    if fmt in ("epoch", "epoch_ms"): return str(int(t.timestamp() * (1000 if fmt == "epoch_ms" else 1)))
    return t.astimezone(timezone.utc).strftime(fmt or "%Y-%m-%dT%H:%M:%SZ")

def pull(cfg, get=http_get, env=os.environ, since=None):
    host = urlsplit(cfg["url"]).netloc; headers = {"Accept": "application/json", "User-Agent": "csm-agent-pack-pull/1"}
    auth = cfg.get("auth")
    if isinstance(auth, dict):
        tok = env.get(auth["env"])
        if not tok: raise SystemExit(f"STOP: environment variable {auth['env']} is not set. Store the key as a secret in the environment; never in a file.")
        headers[auth.get("header", "Authorization")] = auth.get("prefix", "") + tok
    first = with_param(cfg["url"], cfg["since_param"], since) if since else cfg["url"]
    rows, url, page, nxt = [], first, 1, cfg.get("next") or {}
    for _ in range(cfg.get("max_pages", 50)):
        if urlsplit(url).netloc != host: raise SystemExit(f"STOP: next page points at another host ({urlsplit(url).netloc}); refused.")
        body, rh = get(url, headers)
        recs = dig(body, cfg.get("records_path")) if cfg.get("records_path") else body
        if not isinstance(recs, list) or not recs: break
        rows += [flat(r) for r in recs if isinstance(r, dict)]
        if nxt.get("in") == "body": url = dig(body, nxt["path"])
        elif nxt.get("in") == "header":
            m = re.search(r'<([^>]+)>;\s*rel="next"', rh.get(nxt.get("name", "Link"), "") or ""); url = m.group(1) if m else None
        elif nxt.get("in") == "page":
            page += 1; u = urlsplit(first); q = dict(parse_qsl(u.query)); q[nxt.get("param", "page")] = str(page); url = urlunsplit(u._replace(query=urlencode(q)))
        else: url = None
        if not url: break
        if url.startswith("/"): url = f"{urlsplit(cfg['url']).scheme}://{host}{url}"
    return rows

def fetch(cfg, since=None, get=http_get, env=os.environ, inbox=None, state=None):
    """Pull and write one source. since: None, a date or time, or "last". Saves the start time only after a successful write."""
    state = Path(state or ROOT / "state/api_pulls.json"); saved = json.loads(state.read_text(encoding="utf-8")) if state.is_file() else {}
    out = Path(inbox or ROOT / load_json("config/adapters.json")["inbox"]) / cfg["write_to"]; note = ""
    if since == "last":
        since = (saved.get(cfg["name"]) or {}).get("last_success")
        if not since: note = " (no earlier successful pull on record: everything was pulled)"
    if since and not (cfg.get("since_param") and cfg.get("id_column")): raise SystemExit(f"STOP: {cfg['name']}: --since needs since_param and id_column in the source file.")
    started = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    rows = pull(cfg, get, env, since_value(since, cfg.get("since_format")) if since else None)
    if not rows and not since: raise SystemExit(f"{cfg['name']}: the API returned no records. Nothing written: an empty file would look like 'no customers'.")
    if since and out.is_file():
        idc = cfg["id_column"]
        if any(str(r.get(idc) or "") == "" for r in rows): raise SystemExit(f"STOP: {cfg['name']}: a record has no {idc}, so it cannot be merged. Nothing written.")
        with out.open(newline="", encoding="utf-8") as fh: by = {r.get(idc): r for r in csv.DictReader(fh)}
        n_new = sum(1 for r in rows if str(r[idc]) not in by)
        by.update({str(r[idc]): r for r in rows}); merged = list(by.values()); how = f"{len(rows)} changed since {since} ({n_new} new), merged by {idc}: {len(merged)} in the file"
    else: merged, how = rows, f"{count_noun(len(rows), 'record')}"
    if merged:
        out.parent.mkdir(parents=True, exist_ok=True); cols = list(dict.fromkeys(k for r in merged for k in r))
        with out.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=cols, restval=""); w.writeheader(); w.writerows(merged)
    saved[cfg["name"]] = {"last_success": started, "rows": len(rows), "since": since}
    state.parent.mkdir(parents=True, exist_ok=True); state.write_text(json.dumps(saved, indent=1) + "\n", encoding="utf-8")
    return rows, f"{cfg['name']}: {how} -> {cfg['write_to']}{note}"

def main():
    if len(sys.argv) < 2: sys.exit("usage: api_pull.py config/api_sources/<name>.json [--dry] [--since <date|last>]")
    src = Path(sys.argv[1])
    if not src.is_file(): sys.exit(f"STOP: no source file {sys.argv[1][:80]!r}, so nothing was fetched. Name a file in config/api_sources/ (ask Claude to list them).")
    cfg = read_json_or_stop(src, "fix the file's JSON (or ask Claude to rewrite it from the usage in scripts/api_pull.py)")
    if not isinstance(cfg, dict) or not all(isinstance(cfg.get(k), str) and cfg.get(k) for k in ("name", "url", "write_to")):
        sys.exit(f"STOP: {sys.argv[1][:80]} is not a source file: it must be a JSON object with name, url and write_to. Nothing was fetched. See the usage in scripts/api_pull.py.")
    perms = load_json_or_stop("config/permissions.json") or {}
    if (ROOT / perms.get("kill_switch_file", "state/KILL_SWITCH")).exists(): sys.exit("STOP: the kill switch is on. Nothing fetched.")
    cap = cfg.get("capability"); mode = (perms.get("capabilities") or {}).get(cap, "deny") if cap else "deny"
    if mode != "auto": sys.exit(f"not fetched: capability '{cap}' is '{mode}' in config/permissions.json. Name a read capability that is allowed.")
    if not cfg["url"].startswith("https://") and not cfg.get("allow_http_for_tests"): sys.exit("STOP: only https URLs are fetched.")
    since = flag(sys.argv, "--since")
    if "--dry" in sys.argv:
        if since == "last": since = ((load_json("state/api_pulls.json") or {}).get(cfg["name"]) or {}).get("last_success")
        rows = pull(cfg, since=since_value(since, cfg.get("since_format")) if since else None)
        print(f"{cfg['name']}: {count_noun(len(rows), 'record')} would be written to {cfg['write_to']}" + (f" (changed since {since})" if since else "") + f"; columns: {list(rows[0])[:12] if rows else []}"); return
    rows, msg = fetch(cfg, since); print(msg + ". Now run scripts/setup_stack.py or scripts/ingest.py.")

if __name__ == "__main__":
    main()
