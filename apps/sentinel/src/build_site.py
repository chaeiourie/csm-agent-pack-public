#!/usr/bin/env python3
"""Build the brief pages from week.json, and keep the week archive.

    python3 src/build_site.py --site <dist folder> --week <monday> [--reason "<why>"]

Reads <state>/week.json (it must be the week asked for) and writes:

  <state>/store/week-of-<monday>.week.json   the week, as the agent pack reads it (unchanged copy of week.json)
  <state>/store/week-of-<monday>.md          the same week as Markdown, for reading
  <state>/store/weeks.json                   every stored week, newest first
  <site>/index.html                          the newest week at a glance, with links to every week
  <site>/months.html                         every month that has a week
  <site>/YYYY/MM/index.html                  a month hub: its weeks and the vendors that moved
  <site>/YYYY/MM/week-of-DD-month.html       one page per stored week
  <site>/YYYY/MM/week-of-DD-month-manager.html   only when brief.audience is csm_and_manager; never linked from a CSM page
  <site>/assets/site.css, 404.html, robots.txt

Every page is built from stored week files only. Nothing is deployed here.
"""
from __future__ import annotations

import argparse
import html
import json
import shutil
import sys
from datetime import date, datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "engine"))
import market as mk
from sentinel_paths import STATE, STORE

e = lambda s: html.escape(str(s if s is not None else ""), quote=True)
TEST_WORD = {"replace": "could displace", "reduce": "could shrink or unbundle", "conflict": "could cause friction", "grow": "opens a conversation"}

CSS = """:root{--bg:#ffffff;--fg:#1f2130;--muted:#655f55;--line:#e1ccb1;--card:#ffffff;--accent:#1f2130;--warn:#9a3b1f;--neg:#dc5318;--chip:#f5eee2;--turq:#06acd3;--band:#1f2130;--shadow:0 8px 28px rgba(31,33,48,.07)}
@media (prefers-color-scheme: dark){:root{--bg:#1f2130;--fg:#f3e9da;--muted:#b9ae9e;--line:#3d4158;--card:#272a3d;--accent:#e1ccb1;--warn:#f0a080;--chip:#30344a;--band:#171925;--shadow:none}}
*{box-sizing:border-box}body{margin:0;background:linear-gradient(var(--band) 0 64px,var(--bg) 64px);color:var(--fg);font:16px/1.6 system-ui,"Segoe UI",Roboto,sans-serif}
/* Stuey look (30 Nov 2026), CSS only: navy header band with the bird, rounded type, soft panels. Delete the block between the two markers to go back. */
/*stuey-look*/
h1,h2,h3{font-family:ui-rounded,"SF Pro Rounded",Nunito,system-ui,sans-serif;font-weight:800;letter-spacing:-.02em;line-height:1.2}
main{max-width:920px;margin:0 auto;padding:0 16px 64px}a{color:var(--accent);text-underline-offset:2px}
nav{height:64px;display:flex;align-items:center;gap:6px;margin-bottom:28px}
nav::before{content:"";width:34px;height:28px;margin-right:10px;background:url("data:image/svg+xml,%3Csvg%20xmlns=%22http://www.w3.org/2000/svg%22%20viewBox=%22-4%20-4%20288%20240%22%3E%3Cdefs%3E%3CclipPath%20id=%22s%22%3E%3Cpath%20d=%22M172%203C205%203%20242%2022%20245%2078C247%20128%20228%20170%20195%20200C166%20228%20126%20232%2092%20218C52%20204%2018%20188%204%20173C3%20168%207%20165%2014%20163C48%20156%2086%20142%20100%20105C104%2092%2099%2070%20106%2048C116%2018%20141%203%20172%203Z%22/%3E%3C/clipPath%3E%3C/defs%3E%3Cpath%20d=%22M172%203C205%203%20242%2022%20245%2078C247%20128%20228%20170%20195%20200C166%20228%20126%20232%2092%20218C52%20204%2018%20188%204%20173C3%20168%207%20165%2014%20163C48%20156%2086%20142%20100%20105C104%2092%2099%2070%20106%2048C116%2018%20141%203%20172%203Z%22%20fill=%22%23FFFFFF%22/%3E%3Cg%20clip-path=%22url%28%23s%29%22%3E%3Ccircle%20cx=%22234%22%20cy=%22216%22%20r=%2282%22%20fill=%22%23E1CCB1%22/%3E%3C/g%3E%3Cpath%20d=%22M65%20158L106%20101C128%20100%20142%20118%20139%20136C136%20158%20100%20175%2065%20158Z%22%20fill=%22%2306ACD3%22/%3E%3Cpath%20d=%22M236%2042L275%2054C278%2056%20277%2059%20274%2061L244%2079Z%22%20fill=%22%23E1CCB1%22/%3E%3Ccircle%20cx=%22190%22%20cy=%2258%22%20r=%2214%22%20fill=%22%2306ACD3%22/%3E%3C/svg%3E") center/contain no-repeat}
nav a{margin:0;padding:6px 14px;border-radius:999px;color:#e1ccb1;text-decoration:none;font-size:.95rem;font-weight:600}
nav a:hover,nav a:focus-visible{background:rgba(225,204,177,.16);color:#fff}
h1{font-size:clamp(1.8rem,4.4vw,2.4rem);margin:.1em 0 .3em}
h2{font-size:1.3rem;margin:2.2em 0 .7em;padding:0 0 0 12px;border:0;border-left:4px solid var(--turq)}
.muted{color:var(--muted)}.lead{font-size:1.15rem}
.chip{display:inline-block;background:var(--chip);border:1px solid var(--line);border-radius:999px;padding:1px 11px;margin:2px 4px 2px 0;font-size:.85rem}
.card{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:16px 20px;margin:14px 0;box-shadow:var(--shadow)}.card h3{margin:.1em 0 .4em;font-size:1.1rem}
.p-critical,.p-high{color:var(--warn)}.p-critical{font-weight:700}
.p-critical::before,.p-high::before{content:"";display:inline-block;width:8px;height:8px;margin-right:7px;background:var(--neg);transform:rotate(45deg);vertical-align:1px}
.src{font-size:.85rem}
table{border-collapse:separate;border-spacing:0;width:100%;border:1px solid var(--line);border-radius:14px;overflow:hidden;background:var(--card)}
th{background:var(--chip);font-size:.78rem;text-transform:uppercase;letter-spacing:.06em;color:var(--muted)}
td,th{border-bottom:1px solid var(--line);padding:9px 12px;text-align:left;vertical-align:top}tr:last-child td{border-bottom:0}
.note{border-left:4px solid var(--turq);border-radius:0 12px 12px 0;padding:8px 14px;background:var(--card)}
/*end-stuey-look*/
"""


def monday(s: str) -> date:
    return date.fromisoformat(s)


def slug(week: str) -> str:
    d = monday(week)
    return f"{d.year}/{d.month:02d}/week-of-{d.day:02d}-{d.strftime('%B').lower()}"


def label(week: str) -> str:
    d = monday(week)
    return f"Week of {d.day} {d.strftime('%B %Y')}"


MONTHS_LINK = True


def nav_months(up: str) -> str:
    return f"<a href=\"{up}months.html\">Months</a>" if MONTHS_LINK else ""


ICON_LINK = '<link rel="icon" href="data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%22-4%20-4%20288%20240%22%3E%3Cstyle%3E%40media%20%28prefers-color-scheme%3Adark%29%7B.k%7Bfill%3A%23fff%7D%7D%3C%2Fstyle%3E%3Cdefs%3E%3CclipPath%20id%3D%22s%22%3E%3Cpath%20d%3D%22M172%203C205%203%20242%2022%20245%2078C247%20128%20228%20170%20195%20200C166%20228%20126%20232%2092%20218C52%20204%2018%20188%204%20173C3%20168%207%20165%2014%20163C48%20156%2086%20142%20100%20105C104%2092%2099%2070%20106%2048C116%2018%20141%203%20172%203Z%22%2F%3E%3C%2FclipPath%3E%3C%2Fdefs%3E%3Cpath%20class%3D%22k%22%20d%3D%22M172%203C205%203%20242%2022%20245%2078C247%20128%20228%20170%20195%20200C166%20228%20126%20232%2092%20218C52%20204%2018%20188%204%20173C3%20168%207%20165%2014%20163C48%20156%2086%20142%20100%20105C104%2092%2099%2070%20106%2048C116%2018%20141%203%20172%203Z%22%20fill%3D%22%231F2130%22%2F%3E%3Cg%20clip-path%3D%22url%28%23s%29%22%3E%3Ccircle%20cx%3D%22234%22%20cy%3D%22216%22%20r%3D%2282%22%20fill%3D%22%23E1CCB1%22%2F%3E%3C%2Fg%3E%3Cpath%20d%3D%22M65%20158L106%20101C128%20100%20142%20118%20139%20136C136%20158%20100%20175%2065%20158Z%22%20fill%3D%22%2306ACD3%22%2F%3E%3Cpath%20d%3D%22M236%2042L275%2054C278%2056%20277%2059%20274%2061L244%2079Z%22%20fill%3D%22%23E1CCB1%22%2F%3E%3Ccircle%20cx%3D%22190%22%20cy%3D%2258%22%20r%3D%2214%22%20fill%3D%22%2306ACD3%22%2F%3E%3C%2Fsvg%3E" type="image/svg+xml">'


def page(title: str, body: str, depth: int) -> str:
    up = "../" * depth
    return (f"<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            f"<meta name=\"robots\" content=\"noindex\">{ICON_LINK}<title>{e(title)}</title><link rel=\"stylesheet\" href=\"{up}assets/site.css\"></head>"
            f"<body><main><nav><a href=\"{up}index.html\">Latest</a>{nav_months(up)}</nav>\n{body}\n</main></body></html>\n")


def _sources(src) -> str:
    if not src:
        return ""
    items = src.items() if isinstance(src, dict) else enumerate(src, 1)
    return "<p class=\"src\">Sources: " + " ".join(f"<a href=\"{e(u)}\">[{e(k)}]</a>" for k, u in items) + "</p>"


def _guidance(row: dict) -> str:
    fs = row.get("field_sources") or {}
    label_ = {"model": "model text, checked against its sources", "template": "template text (no model wrote this line)"}
    out = []
    for f, name in (("why_it_matters", "Why it matters"), ("talk_track", "Talk track"), ("customer_question", "Ask the customer"), ("next_step", "Next step")):
        if row.get(f):
            out.append(f"<p><strong>{name}:</strong> {e(row[f])} <span class=\"muted\">({label_.get(fs.get(f), 'template text')})</span></p>")
    return "".join(out)


def _dated(r: dict) -> str:
    """The item's own publish date, so a reader can tell a week-old item from a month-old one."""
    d = str(r.get("published") or "")[:10]
    return f" <span class=\"muted\">(published {e(d)})</span>" if d else " <span class=\"muted\">(no publish date)</span>"


def _claim(r: dict) -> str:
    if not r.get("vendor_claims"):
        return ""
    return (f"<p class=\"note\"><strong>The vendor's own claim, not verified:</strong> {e(', '.join(r['vendor_claims']))}. "
            "Never repeat it to a customer as fact.</p>")


def week_body(w: dict) -> str:
    off = set(w.get("sections_off") or [])
    b = [f"<h1>{e(w.get('label') or label(w['week']))}</h1>",
         f"<p class=\"muted\">The {e(w.get('company'))} market brief. Built {e(str(w.get('built_at') or '')[:10])}. It knows nothing about customers: match it to your accounts yourself.</p>"]
    if w.get("headline"):
        b.append(f"<p class=\"lead\"><strong>{e(w['headline'])}</strong></p>")
    if w.get("decision"):
        b.append(f"<div class=\"note\"><strong>Decision of the week:</strong> {e(w['decision'])}</div>")
    if w.get("summary"):
        b.append(f"<p>{e(w['summary'])}</p>")
    if "risks" not in off:
        b.append(f"<h2 id=\"risks\">Top risks, last 30 days ({len(w.get('risks') or [])})</h2>")
        b += [f"<div class=\"card\"><h3>{e(r['vendor'])}: <a href=\"{e(r['link'])}\">{e(r['title'])}</a>{_dated(r)}</h3><p>{e(r['line'])}</p>{_claim(r)}{_guidance(r)}</div>" for r in w.get("risks") or []] or ["<p class=\"muted\">No risk item in the last 30 days.</p>"]
    if "wins" not in off:
        b.append(f"<h2 id=\"wins\">Top openings, last 30 days ({len(w.get('wins') or [])})</h2>")
        b += [f"<div class=\"card\"><h3>{e(r['vendor'])}: <a href=\"{e(r['link'])}\">{e(r['title'])}</a>{_dated(r)}</h3><p>{e(r['line'])}</p>{_claim(r)}{_guidance(r)}</div>" for r in w.get("wins") or []] or ["<p class=\"muted\">No opening in the last 30 days.</p>"]
    if w.get("incidents"):
        b.append(f"<h2 id=\"incidents\">Internal context: incidents and regulatory matters ({len(w['incidents'])})</h2>"
                 "<p class=\"note\">A vendor's own breach, outage, vulnerability or regulatory action. For your awareness only: never a talking point, "
                 "a customer question or a risk on your accounts.</p>")
        b += [f"<div class=\"card\"><h3>{e(r['vendor'])}: <a href=\"{e(r['link'])}\">{e(r['title'])}</a>{_dated(r)}</h3><p>{e(r['line'])}</p>{_guidance(r)}</div>" for r in w["incidents"]]
    if "vendor_cards" not in off:
        b.append(f"<h2 id=\"cards\">Vendors that moved this week ({len(w.get('cards') or [])})</h2>")
        for c in w.get("cards") or []:
            tests = "".join(f"<span class=\"chip\">{e(t)}: {e(TEST_WORD.get(t, ''))}</span>" for t in c.get("tests") or [])
            mods = ", ".join(c.get("modules") or []) or "none named"
            via = f" <span class=\"muted\">(reported by {e(c['reported_by'])})</span>" if c.get("reported_by") else ""
            b.append(f"<div class=\"card\"><h3>{e(c['vendor'])}: <a href=\"{e(c['link'])}\">{e(c['title'])}</a>{via}{_dated(c)}</h3>{_claim(c)}"
                     f"<p><span class=\"p-{e(c.get('priority'))}\">{e(c.get('priority'))} priority</span> (score {e(c.get('score'))}); products: {e(mods)}; {tests}</p>"
                     f"{_guidance(c)}" + ("<ul>" + "".join(f"<li>{e(x)}</li>" for x in c.get("counter_arguments") or []) + "</ul>" if c.get("counter_arguments") else "")
                     + _sources(c.get("sources")) + "</div>")
        if not w.get("cards"):
            st_ = w.get("stats") or {}
            b.append("<p class=\"muted\">" + ("Nothing was read this week, so nothing can be said about the market." if not st_.get("items_scanned") else
                     f"No tracked vendor published a qualifying change this week ({e(st_.get('items_scanned'))} items read).") + "</p>")
    sa = w.get("set_aside") or {}
    if sa.get("count"):
        b.append(f"<h2 id=\"set-aside\">Items set aside this week ({e(sa['count'])})</h2><ul>"
                 + "".join(f"<li>{e(x['vendor'])}: <a href=\"{e(x['link'])}\">{e(x['title'])}</a>{_dated(x)}: {e(x['reason'])}</li>" for x in sa.get("items") or [])
                 + "</ul>" + (f"<p class=\"muted\">The first {len(sa.get('items') or [])} are listed.</p>" if sa["count"] > len(sa.get("items") or []) else ""))
    if w.get("possible_injections"):
        b.append(f"<h2 id=\"injections\">Possible injected instructions ({len(w['possible_injections'])})</h2>"
                 "<p class=\"note\">These feed items contain text that reads like an instruction to an assistant. They were not used anywhere in this brief. "
                 "Their text is not shown here.</p><ul>"
                 + "".join(f"<li>{e(x['vendor'])}: <a href=\"{e(x['link'])}\">{e(x['link'])}</a>{_dated(x)}, matched: {e(', '.join(x.get('matched') or []))}</li>" for x in w["possible_injections"]) + "</ul>")
    if "battlecards" not in off:
        b.append("<h2 id=\"battlecards\">Battlecards</h2>")
        for bc in w.get("battlecards") or []:
            titles = bc.get("source_titles") or {}
            b.append(f"<div class=\"card\"><h3>Answering {e(bc['vendor'])}</h3><ul>" + "".join(f"<li>{e(l)}</li>" for l in bc.get("lines") or []) + "</ul>"
                     + "<p class=\"src\">From your own pages: " + " ".join(f"<a href=\"{e(u)}\">[{e(k)}] {e(titles.get(k, ''))}</a>" for k, u in (bc.get("sources") or {}).items()) + "</p></div>")
        if w.get("battlecards_note"):
            b.append(f"<p class=\"note\">{e(w['battlecards_note'])}</p>")
    wow = w.get("week_over_week") or {}
    if "week_over_week" not in off and wow:
        if wow.get("first_run"):
            b.append("<h2>Since last week</h2><p class=\"muted\">This is the first stored week: nothing to compare with yet.</p>")
        else:
            b.append(f"<h2>Since last week</h2><p>Moved this week and not in the week of {e(wow.get('previous_week'))}: {e(', '.join(wow.get('new') or []) or 'none')}. "
                     f"Moved then and quiet now: {e(', '.join(wow.get('quiet_again') or []) or 'none')}.</p>")
    f = w.get("feeds") or {}
    if "feed_health" not in off and f:
        rows = "".join(f"<tr><td>{e(p.get('name', k))}</td><td>{e(p['live'])} of {e(p['feeds'])} feeds live</td><td>{'watched' if p['status'] == 'watched' else ('<strong>not watched</strong>: no feed was added for this category yet' if not p['feeds'] else '<strong>not watched</strong>: its feeds returned no items')}</td></tr>"
                       for k, p in (f.get("pillars") or {}).items())
        b.append(f"<h2 id=\"feeds\">Feed health</h2><table><tr><th>Pillar</th><th>Feeds</th><th>Status</th></tr>{rows}</table>"
                 f"<p class=\"muted\">Feeds with no items: {e(', '.join(f.get('empty') or []) or 'none')}. Unreachable: {e(', '.join(f.get('unreachable') or []) or 'none')}. Went empty since the last sweep: {e(', '.join(f.get('went_empty') or []) or 'none')}."
                 + (f" Quiet, probably inactive (newest item older than 90 days): {e(', '.join(f['quiet']))}." if f.get("quiet") else "") + "</p>")
        if f.get("not_watched_yet"):
            b.append(f"<p class=\"note\"><strong>Not watched yet</strong> (no feed has been confirmed for them): {e(', '.join(f['not_watched_yet']))}. "
                     "The brief carries nothing about these until a feed is added to config/market.json.</p>")
        if f.get("not_read"):
            b.append(f"<p class=\"note\"><strong>Not read this week</strong> ({e(f.get('not_read_reason') or 'no feed was read')}): {e(', '.join(f['not_read']))}.</p>")
    m = w.get("model") or {}
    s = w.get("stats") or {}
    b.append(f"<h2 id=\"how\">How this brief was generated</h2><p>The sweep read {e(s.get('feeds_ok'))} of {e(s.get('feeds_polled'))} feeds and scanned {e(s.get('items_scanned'))} items. "
             f"Each item was scored on four tests (replace, reduce, conflict, grow) from config/market.json. Model step: {e(m.get('status'))}.</p>")
    return "\n".join(b)


def manager_body(w: dict) -> str:
    m = w.get("model") or {}
    return "\n".join([f"<h1>{e(w.get('label'))}: team view</h1>",
                      f"<p>{len(w.get('cards') or [])} vendors moved; {len(w.get('risks') or [])} risks; {len(w.get('wins') or [])} openings.</p>",
                      f"<p><strong>Decision for the team:</strong> {e(w.get('decision') or 'not written this week')}</p>",
                      "<ul>" + "".join(f"<li>{e(r['vendor'])}: {e(r['line'])}</li>" for r in w.get("risks") or []) + "</ul>",
                      f"<p class=\"muted\">Model spend this month: {e(m.get('month_spend_usd'))} USD of a {e(m.get('spend_cap_usd'))} USD cap.</p>"])


def to_markdown(w: dict) -> str:
    out = [f"# {w.get('label')}", "", f"The {w.get('company')} market brief. Built {w.get('built_at')}.", ""]
    for k, t in (("headline", "Headline"), ("decision", "Decision of the week"), ("summary", "Summary")):
        if w.get(k):
            out += [f"**{t}:** {w[k]}", ""]
    for key, t in (("risks", "Top risks, last 30 days"), ("wins", "Top openings, last 30 days"), ("incidents", "Internal context: incidents and regulatory matters (never customer text)")):
        if key == "incidents" and not w.get(key): continue
        out += [f"## {t}", ""] + [f"- {r['line']} (published {str(r.get('published') or '')[:10] or 'no date'}; {r['link']})" for r in w.get(key) or []] + [""]
    out += ["## Vendors that moved", ""]
    for c in w.get("cards") or []:
        out += [f"### {c['vendor']}: {c['title']}", "", f"{c.get('priority')} priority, score {c.get('score')}; tests: {', '.join(c.get('tests') or []) or 'none'}; products: {', '.join(c.get('modules') or []) or 'none named'}", "",
                f"- Why it matters: {c.get('why_it_matters')}", f"- Talk track: {c.get('talk_track')}", f"- Ask the customer: {c.get('customer_question')}",
                f"- Next step: {c.get('next_step')}", f"- Source: {c.get('link')}", ""]
    out += ["## Battlecards", ""]
    for bc in w.get("battlecards") or []:
        out += [f"### Answering {bc['vendor']}", ""] + [f"- {l}" for l in bc.get("lines") or []] + [f"- [{k}] {u}" for k, u in (bc.get("sources") or {}).items()] + [""]
    if w.get("battlecards_note"):
        out += [w["battlecards_note"], ""]
    out += [f"Model step: {(w.get('model') or {}).get('status')}", ""]
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", required=True)
    ap.add_argument("--week", required=True)
    ap.add_argument("--reason", default="build")
    a = ap.parse_args(argv)
    try:
        w = json.loads((STATE / "week.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        print("no week.json in the state folder"); return 1
    if w.get("week") != a.week:
        print(f"week.json is for {w.get('week')}, not {a.week}: rebuild the week first"); return 1
    try:
        audience = mk.load()["brief"]["audience"]
    except Exception:
        audience = w.get("audience") or "csm"
    STORE.mkdir(parents=True, exist_ok=True)
    (STORE / f"week-of-{a.week}.week.json").write_text(json.dumps(w, indent=1, ensure_ascii=False), encoding="utf-8")
    (STORE / f"week-of-{a.week}.md").write_text(to_markdown(w), encoding="utf-8")
    weeks = []
    for f in sorted(STORE.glob("week-of-*.week.json"), reverse=True):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            continue
        weeks.append(d)
    index = [{"week": d["week"], "label": d.get("label") or label(d["week"]), "built_at": d.get("built_at"), "cards": len(d.get("cards") or []),
              "headline": d.get("headline", ""), "page": slug(d["week"]) + ".html"} for d in weeks]
    (STORE / "weeks.json").write_text(json.dumps(index, indent=1, ensure_ascii=False), encoding="utf-8")

    global MONTHS_LINK
    MONTHS_LINK = "month_view" not in set(w.get("sections_off") or [])
    site = Path(a.site)
    if site.exists():
        shutil.rmtree(site)
    (site / "assets").mkdir(parents=True)
    (site / "assets" / "site.css").write_text(CSS, encoding="utf-8")
    (site / "robots.txt").write_text("User-agent: *\nDisallow: /\n", encoding="utf-8")
    (site / "404.html").write_text(page("Not found", "<h1>Not found</h1><p>This page does not exist. <a href=\"index.html\">The latest week</a>.</p>", 0), encoding="utf-8")
    months: dict[str, list[dict]] = {}
    for d in weeks:
        s = slug(d["week"]); months.setdefault(s.rsplit("/", 1)[0], []).append(d)
        out = site / f"{s}.html"; out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(page(d.get("label") or label(d["week"]), week_body(d), 2), encoding="utf-8")
        if audience == "csm_and_manager":
            (site / f"{s}-manager.html").write_text(page((d.get("label") or "") + " (team view)", manager_body(d), 2), encoding="utf-8")
    month_view = "month_view" not in set(w.get("sections_off") or [])
    for ym, ws in (months.items() if month_view else []):
        y, mo = ym.split("/")
        title = date(int(y), int(mo), 1).strftime("%B %Y")
        rows = "".join(f"<li><a href=\"{e(slug(d['week']).rsplit('/', 1)[1])}.html\">{e(d.get('label'))}</a>: {e(', '.join(c['vendor'] for c in d.get('cards') or []) or 'no vendor moved')}</li>" for d in ws)
        (site / ym / "index.html").write_text(page(title, f"<h1>{e(title)}</h1><p>The weeks of this month and the vendors that moved.</p><ul>{rows}</ul>", 2), encoding="utf-8")
    mrows = "".join(f"<li><a href=\"{e(ym)}/index.html\">{e(date(int(ym[:4]), int(ym[5:7]), 1).strftime('%B %Y'))}</a> ({len(ws)} week{'s' if len(ws) != 1 else ''})</li>" for ym, ws in months.items())
    if month_view:
        (site / "months.html").write_text(page("Months", f"<h1>Months</h1><ul>{mrows}</ul>", 0), encoding="utf-8")
    latest = weeks[0] if weeks else w
    cards = "".join(f"<li><strong>{e(c['vendor'])}</strong> ({e(c.get('priority'))}): {e(c['title'])}</li>" for c in latest.get("cards") or [])
    allw = "".join(f"<li><a href=\"{e(i['page'])}\">{e(i['label'])}</a></li>" for i in index)
    (site / "index.html").write_text(page(f"{latest.get('company', '')} market brief", (
        f"<h1>{e(latest.get('company', ''))} market brief</h1><p class=\"muted\">Latest: <a href=\"{e(slug(latest['week']))}.html\">{e(latest.get('label'))}</a></p>"
        + (f"<p class=\"lead\"><strong>{e(latest['headline'])}</strong></p>" if latest.get("headline") else "")
        + f"<h2>Vendors that moved</h2><ul>{cards or '<li>none this week</li>'}</ul><h2>Every week</h2><ul>{allw}</ul>"), 0), encoding="utf-8")
    (STATE / "build_log.json").write_text(json.dumps({"built_at": datetime.now(timezone.utc).isoformat(), "week": a.week, "reason": a.reason,
                                                      "pages": sorted(str(p.relative_to(site)) for p in site.rglob("*") if p.is_file())}, indent=1), encoding="utf-8")
    print(f"built {sum(1 for _ in site.rglob('*.html'))} page(s) into {site}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
