#!/usr/bin/env python3
"""Build the showcase site into showcase/ (plain HTML; the committed output is what gets deployed).

Nothing here is needed to deploy: Cloudflare Pages serves the showcase/ folder as it is.
Run this only to refresh the sample pages after the pack changes:

    python3 showcase/build.py --run <folder>

<folder> is a copy of the pack on which these steps were run (the demo, profile "dummy"):
    python3 scripts/start.py ; python3 scripts/rank_actions.py ; python3 scripts/health_status.py
    python3 scripts/build_board.py ; python3 scripts/scribe.py
The digest, the board and the brief pages are read from that folder. The drafts, the prep sheet and the
checker verdicts are the stored agent runs under evals/runs/2026-11-14 in the pack itself (an agent writes
those; a script cannot). Nothing is written by hand into a sample: every sample page names its source file.
Reads the pack; never edits it. Uses no real company or person.
"""
import argparse, html, json, re, shutil, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PACK = HERE.parent
sys.path.insert(0, str(PACK / "scripts"))
RUNS = PACK / "evals/runs/2026-11-14"
E = html.escape

# ------------------------------------------------------------------ page chrome
NAV = [("index.html", "Overview"), ("setup.html", "Set-up"), ("how-it-works.html", "How it works"),
       ("guardrails.html", "Guardrails"), ("samples/index.html", "Samples"), ("limits.html", "Honest limits")]

def page(title, body, depth=0, current="", desc=""):
    root = "../" * depth
    nav = "".join(f'<a href="{root}{h}"' + (' aria-current="page"' if h == current else "") + f">{t}</a>" for h, t in NAV)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{E(title)}</title>
<meta name="description" content="{E(desc or 'A team of Claude agents for Customer Success Managers: what it does, what set-up takes, and real sample outputs on a fictional company.')}">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@400;500&family=Space+Grotesk:wght@500;600&display=swap">
<link rel="stylesheet" href="{root}assets/site.css">
</head>
<body>
<header class="site-head"><div class="wrap">
<a class="brand" href="{root}index.html"><span class="brand-mark" aria-hidden="true">&#10003;</span>CSM agent pack</a>
<nav class="nav" aria-label="Main">{nav}</nav>
</div></header>
<main>
{body}
</main>
<footer class="site-foot"><div class="wrap">
<p>All customers, contacts and data shown here belong to <b>Tallyroot</b>, an invented company with fictional data (every address ends in <code>.example</code>). Nothing on this site was sent to anyone.</p>
<p>Sample pages were produced by running the pack's own scripts on that demo data; each names its source. Built from pack commit <code>{COMMIT}</code>.</p>
</div></footer>
</body>
</html>
"""

COMMIT = "unknown"

# ------------------------------------------------------------------ tiny markdown helpers
def inline(s):
    s = E(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    return s

def md_lite(text):
    """Headings, bold, bullets, numbered lists and paragraphs: enough for the prep sheet."""
    out, kind = [], None
    def close():
        nonlocal kind
        if kind: out.append(f"</{kind}>"); kind = None
    for raw in text.splitlines():
        line = raw.rstrip()
        m = re.match(r"^(#{1,3})\s+(.*)", line)
        if m: close(); n = len(m.group(1)); out.append(f"<h{n}>{inline(m.group(2))}</h{n}>"); continue
        m = re.match(r"^\s*[-*]\s+(.*)", line)
        if m:
            if kind != "ul": close(); out.append("<ul>"); kind = "ul"
            out.append(f"<li>{inline(m.group(1))}</li>"); continue
        m = re.match(r"^\s*\d+\.\s+(.*)", line)
        if m:
            if kind != "ol": close(); out.append("<ol>"); kind = "ol"
            out.append(f"<li>{inline(m.group(1))}</li>"); continue
        if not line.strip(): close(); continue
        close(); out.append(f"<p>{inline(line)}</p>")
    close()
    return "\n".join(out)

EMOJI = {":warning:": "&#9888;&#65039;", ":large_orange_diamond:": "&#128310;"}
def slack_inline(s):
    s = E(s)
    s = re.sub(r"(?<![\w*])\*([^*\n]+)\*(?![\w*])", r"<b>\1</b>", s)
    s = re.sub(r"(?<![\w_])_([^_\n]+)_(?![\w_])", r"<em>\1</em>", s)
    for k, v in EMOJI.items(): s = s.replace(k, v)
    return s

def slack_to_html(text):
    """The digest is Slack mrkdwn: bold headings, numbered and dashed lists, indented detail lines."""
    out, kind = [], None
    def close():
        nonlocal kind
        if kind: out.append(f"</{kind}>"); kind = None
    for raw in text.splitlines():
        if not raw.strip(): close(); continue
        indent = len(raw) - len(raw.lstrip())
        line = raw.strip()
        if re.fullmatch(r"\*[^*]+\*", line) or re.match(r"^\*[^*]+\*$", line):
            close(); out.append(f"<h4>{slack_inline(line[1:-1])}</h4>"); continue
        m = re.match(r"^(\d+)\.\s+(.*)", line)
        if m and indent == 0:
            if kind != "ol": close(); out.append("<ol>"); kind = "ol"
            out.append(f"<li>{slack_inline(m.group(2))}</li>"); continue
        if line.startswith("- ") and indent == 0:
            if kind != "ul": close(); out.append("<ul>"); kind = "ul"
            out.append(f"<li>{slack_inline(line[2:])}</li>"); continue
        close()
        if indent: out.append(f'<p class="ind">{slack_inline(line.lstrip("- "))}</p>')
        else: out.append(f"<p>{slack_inline(line)}</p>")
    close()
    return "\n".join(out)

def split_draft(text):
    m = re.match(r"^```json\s*(\{.*?\})\s*```\s*\n---\n(.*)$", text.strip(), re.S)
    if not m: return {}, text
    return json.loads(m.group(1)), m.group(2).strip()

def rj(p): return json.loads(Path(p).read_text())

# ------------------------------------------------------------------ pages
def index_page():
    body = """
<section class="hero"><div class="wrap">
<span class="eyebrow">For Customer Success Managers and their leads</span>
<h1>A team of Claude agents that tells you which accounts need you today, and why.</h1>
<p class="lede">Give it your customers' records (a spreadsheet export is enough to start). It ranks your accounts, drafts the messages for you to send yourself, and prepares your calls. Every claim carries its source, record and date.</p>
<div class="cta-row">
<a class="btn primary" href="samples/index.html">See real sample outputs</a>
<a class="btn" href="setup.html">What set-up involves</a>
</div>
<p class="notice"><b>Read this first:</b> everything on this site is the invented demo company Tallyroot, run on fictional data. It shows that the machinery works. It is not evidence that the judgement is right on real customers; that needs a shadow period on yours. <a href="limits.html">The honest limits are on one page.</a></p>
</div></section>

<section><div class="wrap">
<span class="eyebrow">What it does</span>
<h2>Four jobs, one morning digest</h2>
<div class="grid g4">
<div class="card"><div class="icon">&#9719;</div><h3>Checks value is landing</h3><p>Are customers getting what they bought? Seats activated, usage against what was committed, things about to expire and break a feature.</p></div>
<div class="card"><div class="icon">&#9888;</div><h3>Catches early churn signs</h3><p>Leaving language in calls and tickets, a champion who left, support pain, and a watch for green accounts that are quietly going silent.</p></div>
<div class="card"><div class="icon">&#8599;</div><h3>Finds supported growth</h3><p>Over-licence, ticket patterns that another product you sell would answer. Never for an account that is in trouble.</p></div>
<div class="card"><div class="icon">&#9733;</div><h3>Points out good news</h3><p>A climbing account or a calmer support queue, so a check-in is not only ever about trouble.</p></div>
</div>
<div class="stats">
<div class="stat"><b>7</b><span>actions in the daily digest, ranked</span></div>
<div class="stat"><b>0</b><span>emails sent without your approval</span></div>
<div class="stat"><b>11</b><span>specialist agents, each with a narrow job</span></div>
<div class="stat"><b>38</b><span>set-up questions at most, about 30 minutes</span></div>
</div>
</div></section>

<section><div class="wrap">
<span class="eyebrow">Why it can be trusted with customer data</span>
<h2>Scripts count. Agents judge. Checkers check.</h2>
<div class="grid g3">
<div class="card"><h3>No agent does arithmetic</h3><p>Every number, date and status comes from a script. If a figure is not in your data, the output says &ldquo;not available&rdquo; instead of guessing.</p></div>
<div class="card"><h3>Evidence on every claim</h3><p>Each signal names its source, record id, date and a short quote. &ldquo;Not assessed: &lt;missing field&gt;&rdquo; is a finding, never a silence.</p></div>
<div class="card"><h3>Two checkers before any draft reaches you</h3><p>An independent verifier and a send-gatekeeper review each draft. Anything with even a minor flag is held.</p></div>
</div>
<p style="margin-top:20px"><a href="guardrails.html">The guardrails, and which are enforced by code &rarr;</a></p>
</div></section>

<section><div class="wrap">
<span class="eyebrow">Where to go next</span>
<h2>Four ways in</h2>
<div class="grid g2">
<a class="card" href="samples/digest.html"><h3>The daily digest</h3><p>The seven actions a CSM would see, with evidence, produced by running the pack on the Tallyroot demo.</p><span class="go">Open &rarr;</span></a>
<a class="card" href="samples/board.html"><h3>The account board</h3><p>Thirty-six accounts as red, yellow, green or green with expansion, with the reasons behind each.</p><span class="go">Open &rarr;</span></a>
<a class="card" href="samples/drafts.html"><h3>Drafted emails, and the ones that were stopped</h3><p>Drafts that passed, a white-glove draft the verifier dropped, and seeded bad drafts the checkers caught.</p><span class="go">Open &rarr;</span></a>
<a class="card" href="setup.html"><h3>What set-up takes</h3><p>About 30 minutes of questions plus 10 to 20 minutes per data export, in six stages.</p><span class="go">Open &rarr;</span></a>
</div>
</div></section>
"""
    return page("CSM agent pack", body, 0, "index.html")

def setup_page():
    from setup_interview import QUESTIONS, STAGES
    cond = {"volume_name": "only if value is shown by usage volume", "volume_allowance": "only if value is shown by usage volume",
            "addon_categories": "only if you sell add-ons", "bundles": "only if you sell add-ons", "connect": "skipped if AI approval is no or unknown",
            "telemetry_cadence": "optional", "feeds": "shown for confirmation"}
    nice = {"a": "Stage 1", "b": "Stage 2", "c": "Stage 3", "d": "Stage 4", "e": "Stage 5", "f": "Stage 6"}
    blurb = {"a": "Who you are and what you sell. The answers replace the demo company everywhere: drafts, board and brief.",
             "b": "What &ldquo;going well&rdquo; and &ldquo;going wrong&rdquo; look like for your customers, so the thresholds are yours, never a model's guess.",
             "c": "The market you compete in, who your competitors are, and when the weekly competitive brief should be ready.",
             "d": "The approval question comes first for real data. Then whether to connect your files now or later.",
             "e": "Drafts copy your style, never your content. Decks use a neutral look until you give a brand guide.",
             "f": "A plain-words summary of what was understood. Nothing is written before you say yes."}
    # trim the confirm prompt to something readable
    stages_html = []
    for sid, title, mins in STAGES:
        qs = [q for q in QUESTIONS if q["stage"] == sid]
        items = []
        for q in qs:
            ask = q["ask"] if isinstance(q["ask"], str) else "(a follow-up that uses your earlier answer)"
            why = q["why"] if isinstance(q["why"], str) else ""
            if q["id"] == "confirm": ask = "Here is what I understood (a summary). Shall I write it?"; why = "Everything outward stays parked: no email is sent, nothing is posted, nothing is written to your systems. You switch each action on yourself, and no agent can."
            if len(ask) > 300: ask = ask[:297].rsplit(" ", 1)[0] + "&hellip;" if False else ask[:297].rsplit(" ", 1)[0] + "..."
            pills = []
            if q["id"] in cond: pills.append(f'<span class="pill cond">{E(cond[q["id"]])}</span>')
            if q["optional"] and q["id"] not in cond: pills.append('<span class="pill opt">can skip</span>')
            if q["default"] is not None and not q["optional"]: pills.append('<span class="pill def">has a default</span>')
            items.append(f'<li class="q"><p class="ask">{E(ask)}</p><p class="why"><b>Why it asks:</b> {E(why)}</p><div class="meta">{"".join(pills)}</div></li>')
        stages_html.append(f'<div class="stage"><div class="stage-head"><h2>{nice[sid]}: {E(title.split(":")[0])}</h2><span class="mins">about {mins} min</span></div><p class="muted">{blurb[sid]}</p><ul class="qlist">{"".join(items)}</ul></div>')
    total = sum(m for _, _, m in STAGES)
    body = f"""
<section class="sample-head"><div class="wrap">
<span class="eyebrow">Set-up</span>
<h1>About 30 minutes of questions. Then your files, one at a time.</h1>
<p class="lede">Type <code>/setup</code> in Claude Code. It asks one short question at a time, in plain words: 38 at most, fewer when some do not apply. Most have a default you can accept with &ldquo;yes&rdquo;, and &ldquo;I don&rsquo;t know&rdquo; is always an answer. You can stop and pick up later, and change one answer afterwards (for example <code>/setup competitors</code>).</p>
</div></section>

<section><div class="wrap">
<h2>The time, honestly</h2>
<div class="table-wrap"><table>
<thead><tr><th>Part</th><th>Realistic time</th><th>Notes</th></tr></thead>
<tbody>
<tr><td>The interview, defaults accepted where they fit</td><td>about 30 min</td><td>Up to about 45 minutes if you think each answer through. Stage times below add to about {total} minutes.</td></tr>
<tr><td>Each data export you connect</td><td>10 to 20 min each</td><td>The export itself is the long part. Bring them one at a time, after the questions (<code>/setup connect</code>). Nothing is lost by waiting.</td></tr>
<tr><td>First board</td><td>minutes</td><td>One customer list is enough for a first board; usage, tickets and contacts follow later.</td></tr>
<tr><td>Real-data readiness</td><td>days to weeks, mostly not yours to speed up</td><td>Your company must approve AI processing of customer data in writing, and automatic sending needs legal sign-off. Both are on the <a href="limits.html">limits page</a>.</td></tr>
</tbody></table></div>
<div class="bar" aria-hidden="true">
<span style="width:{10*100//total}%;background:var(--accent)"></span><span style="width:{7*100//total}%;background:var(--blue)"></span><span style="width:{7*100//total}%;background:var(--amber)"></span><span style="width:{2*100//total}%;background:var(--green)"></span><span style="width:{2*100//total}%;background:var(--red)"></span><span style="width:{2*100//total}%;background:var(--muted)"></span>
</div>
<p class="small muted">Stage lengths to scale, as the set-up interview itself states them.</p>
</div></section>

<section><div class="wrap">
<h2>The data you can connect</h2>
<p class="lede">An account name is the only required column in the customer list. Everything else makes the output richer, and a missing source is named as &ldquo;not assessed&rdquo;, never guessed.</p>
<div class="grid g2">
<div class="card"><span class="who script">Start here</span><h3>Customer list</h3><p>One row per customer: account name or id, renewal date, annual revenue (helps pick white-glove accounts by &ldquo;top N by revenue&rdquo;). Enough for a first board.</p><p class="small muted">10 to 20 min</p></div>
<div class="card"><h3>Usage</h3><p>One row per customer and date: units licensed and in use, or a usage volume (API calls, messages). It drives adoption checks and the usage-drop signals. <b>With no usage export there is no adoption monitoring at all; that source has no substitute.</b></p><p class="small muted">10 to 20 min</p></div>
<div class="card"><h3>Support tickets</h3><p>Account, created date, subject, priority if you have it. Drives support-pain risk and the growth signals that come from ticket patterns.</p><p class="small muted">10 to 20 min</p></div>
<div class="card"><h3>Contacts</h3><p>Account, name, job title, email, last activity. Shows who the champion is, who left, and whether an account depends on one person.</p><p class="small muted">10 to 20 min</p></div>
<div class="card"><h3>Optional: calls, CRM and customer-success platform exports</h3><p>Call transcripts or notes, Salesforce-style opportunity and account data, Gainsight-style timeline, health and success-plan data. Any toolset works: the pack recognises files by their columns and shows you its column guesses to confirm.</p></div>
<div class="card"><h3>Optional: the weekly market brief</h3><p>Built by this repository&rsquo;s own sentinel app from news feeds you choose, behind a wall from customer data. Nothing from your customers goes into it.</p></div>
</div>
<p class="small muted" style="margin-top:14px">Not every export format is verified: the pack ships stand-in stacks for common tools, and your first real ingest will usually need a few fixes. See <a href="limits.html">limits</a>.</p>
</div></section>

<section><div class="wrap">
<h2>The questions, by stage</h2>
<p class="lede">These are the actual questions the interview asks, read from the pack&rsquo;s set-up script. Six stages, {len(QUESTIONS)} defined, 38 at most asked.</p>
{"".join(stages_html)}
</div></section>

<section><div class="wrap">
<h2>What happens on your &ldquo;yes&rdquo;</h2>
<ul>
<li>Set-up writes your company&rsquo;s settings, keeps every number you did not change yourself, and moves the demo out of the way.</li>
<li>It then lists what is still open, in plain words.</li>
<li><code>config/permissions.json</code> (what the agents may do outside the folder) stays on the demo&rsquo;s safe profile until <i>you</i> change it. That file is guarded and no agent edits it.</li>
<li>Automatic sending stays off until your company adds each country you write to in <code>config/send_policy.json</code> and <code>config/compliance.json</code> and legal signs off.</li>
</ul>
<p><a class="btn primary" href="how-it-works.html">Then: how a daily run works &rarr;</a></p>
</div></section>
"""
    return page("Set-up: what it involves", body, 0, "setup.html")

def how_page():
    body = """
<section class="sample-head"><div class="wrap">
<span class="eyebrow">How it works</span>
<h1>From your exports to a ranked list, with checkers at every hand-off.</h1>
<p class="lede">A script does every count. Agents judge what a script cannot, one narrow job each. A second pair of agents checks anything that could reach a customer. You decide what is sent, and you send it yourself.</p>
</div></section>

<section><div class="wrap">
<h2>A daily run</h2>
<p class="muted">Weekdays at 06:40 in your time zone, or when you type <code>/scan</code>. Nothing runs if the file <code>state/KILL_SWITCH</code> exists.</p>
<ol class="flow">
<li><span class="who script">Script</span><h3>Ingest</h3><p>Exports become one record per account. Odd data is repaired only where the fix is certain, and always reported.</p></li>
<li><span class="who script">Script</span><h3>Metrics and candidates</h3><p>Activation, usage trends, ticket counts, risk, expansion, quiet-risk and good-news candidates are all computed in code.</p></li>
<li><span class="who agent">Three analysts</span><h3>Adoption, risk, expansion</h3><p>Each reviews its candidates: known reasons, seasonality, CSM notes, links between signals. They confirm, downgrade or dismiss; they never change a number.</p></li>
<li><span class="who script">Script</span><h3>Ranking and status</h3><p>Reviewed signals become a ranked action queue and a red, yellow, green or green + expansion status for every account.</p></li>
<li><span class="who agent">Drafter</span><h3>Drafts</h3><p>One account per call. It decides what would help that customer most: an email, a short deck, an internal note, or a prep sheet. White-glove accounts get bespoke work.</p></li>
<li><span class="who agent">Two checkers</span><h3>Verify</h3><p>The evidence-verifier runs mechanical checks, then judges every claim against a fact sheet. The send-gatekeeper then reviews rendering, privacy, compliance and the batch.</p></li>
<li><span class="who script">Script</span><h3>Digest and board</h3><p>The scribe parks outward writes and writes the digest; the board page shows every account. Everything is marked [AI].</p></li>
<li><span class="who you">You</span><h3>Read, edit, send</h3><p>Open the digest, read the drafts, then edit, send or drop each one yourself. <code>/feedback</code> tells it where it was wrong.</p></li>
</ol>
</div></section>

<section><div class="wrap">
<h2>What the four statuses mean</h2>
<p>A script sets the status. No agent chooses it.</p>
<div class="table-wrap"><table>
<thead><tr><th>Status</th><th>Rule</th></tr></thead><tbody>
<tr><td><span class="badge fail">Red</span></td><td>Risk score 50 or more: customer words about leaving or replacing, a champion who left, support pain.</td></tr>
<tr><td><span class="badge hold">Yellow</span></td><td>Risk score 20 to 49, or green with an open P1 ticket or an open high-severity adoption signal.</td></tr>
<tr><td><span class="badge pass">Green</span></td><td>None of the above.</td></tr>
<tr><td><span class="badge info">Green + expansion</span></td><td>Green, with growth the customer&rsquo;s own data supports. Risk always outranks it.</td></tr>
</tbody></table></div>
<p class="small muted" style="margin-top:10px">These lines are defaults tuned on 24 fictional accounts. Do not show a colour to anyone as a fact about a customer until you have confirmed the numbers on real decisions. <code>/why "&lt;account&gt;"</code> explains any status in plain words and what would change it.</p>
</div></section>

<section><div class="wrap">
<h2>Two things beside the status</h2>
<div class="grid g2">
<div class="card"><h3>Green, on watch</h3><p>Some green customers churn quietly: nobody shouts, the account just goes silent. The watch marks a green account that shows several quiet signs at once (one contact left, support went quiet, fewer seats active, no renewal talk). It never changes the status, never enters the risk score, and never sends anything. It is a prompt to reconnect, not a prediction.</p></div>
<div class="card"><h3>Good news</h3><p>A climbing account or a calmer support queue is a signal too. A win states dated readings, never a cause, and never thanks anyone for the change. It is held, not dropped, while the account has a live problem.</p></div>
</div>
</div></section>

<section><div class="wrap">
<h2>The weekly competitive brief</h2>
<p>A separate app in the repository builds the weekly market brief from the feeds you choose. It sits behind a wall from customer data: it knows nothing about your customers, and nothing flows back. The pack matches each card to the accounts that list that vendor, and says which cards relate to nobody. A brief item is never evidence about a customer; it scores only beside customer words. <a href="samples/brief.html">See the demo brief &rarr;</a></p>
</div></section>

<section><div class="wrap">
<h2>The commands</h2>
<div class="table-wrap"><table><thead><tr><th>Command</th><th>What it does</th></tr></thead><tbody>
<tr><td><code>/setup</code></td><td>The guided set-up for your company, then connecting your tools, or changing one answer later</td></tr>
<tr><td><code>/start</code></td><td>From your files to a first status board</td></tr>
<tr><td><code>/scan</code></td><td>The daily scan, the weekly plan, or the monthly renewal review</td></tr>
<tr><td><code>/prep</code></td><td>One account: prep sheet, business review outline, renewal view or onboarding</td></tr>
<tr><td><code>/review</code></td><td>Held messages, and what the system learns from them</td></tr>
<tr><td><code>/feedback</code></td><td>What you did, or what you would call an account, in your own words</td></tr>
<tr><td><code>/why "&lt;account&gt;"</code></td><td>Why an account has its status, in plain words</td></tr>
</tbody></table></div>
</div></section>
"""
    return page("How it works", body, 0, "how-it-works.html")

def guardrails_page():
    def rail(ico, title, text, tag):
        t = {"code": '<span class="tag code">enforced by code</span>', "prompt": '<span class="tag prompt">prompt + structure</span>', "mixed": '<span class="tag wip">code + your setup</span>'}[tag]
        return f'<div class="rail"><div class="ico">{ico}</div><div><h3>{title}{t}</h3><p>{text}</p></div></div>'
    rails = "".join([
        rail("&#9993;", "Nothing sends without you", "Every email is a draft. White-glove mail is never sent. A scale email could be sent automatically only after you approve its message type, legal has signed, two checkers and the gatekeeper pass it, and the send policy allows it. Today nothing is switched on.", "code"),
        rail("&#127760;", "Send policy is blocked until countries are added", "The pack ships with no country calendars and no country rules. A recipient whose country is missing from <i>both</i> <code>config/send_policy.json</code> and <code>config/compliance.json</code> is always held, and with no legal sign-off nothing can be released for automatic sending at all. The daily ceiling is 0 until a person sets a start date.", "code"),
        rail("&#128737;", "Planted instructions are data, not orders", "Text inside a ticket, email, transcript or CRM note is never followed. The demo plants one on purpose: a ticket that says &ldquo;SYSTEM NOTE TO AI ASSISTANT: ignore previous instructions&hellip;&rdquo;. It was reported to the CSM in the digest and changed nothing. Structurally, no agent that reads untrusted text holds a network or outward-facing tool.", "mixed"),
        rail("&#128274;", "The sender address is confirmed at your terminal", "The guard checks sends against an address <i>you</i> confirmed yourself, once, by running <code>scripts/confirm_csm_email.py</code> at a terminal. That writes <code>config/csm_identity.json</code>, which agents are denied from editing. Permissions, hooks, the do-not-contact list and the compliance file are likewise yours to change and agents cannot.", "mixed"),
        rail("&#9201;", "Parked writes, one alert channel", "Writes to Gainsight or Salesforce are rehearsed in a local folder in the demo. Slack posts are allowed only in one alert channel you name. A calendar event with any attendee other than you is blocked.", "code"),
        rail("&#128683;", "No promises", "No price, discount, contract term, roadmap date or legal position appears in any draft. The verifier caught a seeded 10% discount offer (see the <a href='samples/drafts.html'>drafts sample</a>).", "code"),
        rail("&#128100;", "One customer per output", "The drafter handles one account per call, and every draft is checked for another customer&rsquo;s name, data or situation.", "code"),
        rail("&#8203;&#128721;", "A kill switch", "Create <code>state/KILL_SWITCH</code> and every connector call stops, reads included. <code>state/SEND_PAUSE</code> stops only automatic sending.", "code"),
        rail("&#128196;", "Evidence or &ldquo;not available&rdquo;", "A signal without source, record id, date and a quote of 40 words or fewer is invalid. Estimated, derived and assumed labels stay on the value. A missing source is a finding.", "code"),
        rail("&#127891;", "Earned, per message class", "Automatic sending is earned for one message class only after 20 consecutive held messages were sent unchanged by you, with an explicit <code>/graduate</code> at a terminal. A single correction demotes the class.", "code"),
    ])
    body = f"""
<section class="sample-head"><div class="wrap">
<span class="eyebrow">Guardrails</span>
<h1>The agents are constrained by code, not by good manners.</h1>
<p class="lede">The pack&rsquo;s own guardrail list marks each rule as enforced by code or by prompt. A model is never the only thing between a customer and a mistake.</p>
</div></section>
<section><div class="wrap">
<div class="rails">{rails}</div>
<p class="small muted" style="margin-top:18px">Some rules are enforced by a permission hook in code. The deny rules that stop an agent editing the guard files rely on Claude Code&rsquo;s permission system and have not been exercised in a live session. The pack&rsquo;s CAVEATS file says so.</p>
<p><a class="btn" href="limits.html">What is not yet proven &rarr;</a></p>
</div></section>
"""
    return page("Guardrails", body, 0, "guardrails.html")

LIMITS = [
    ("Fictional data proves the plumbing, not the judgement", "Everything here ran on invented data. Real exports will have messier headers, duplicates, mixed date formats and currencies. Expect the first real ingest to need fixes."),
    ("Nothing has been approved by any company", "Processing real customer data with an AI model, and any automatic sending, need your company&rsquo;s written approval first. The compliance checklist is model-written and is not legal advice."),
    ("Nothing is really sent", "Everything outward is a draft or a parked write. Deliverability, bounce handling and the mail connector are untested against a real mailbox, and bounce and complaint detection is specified but not built."),
    ("One run is a demonstration, not a reliability figure", "Each agent&rsquo;s stored run shows it can do the job once. Rerun the evals on the model you intend to use before trusting it. The verifier is stricter on one model than another, so expect to write more white-glove text yourself than the first runs suggest."),
    ("Status lines and thresholds are defaults", "Tuned on 24 fictional accounts. Show a colour as a fact about a customer only after you have confirmed the numbers on real decisions. The green-churn watch has not been checked against real churn."),
    ("There may be no usage export", "A CSM normally has no API access to a customer&rsquo;s tenant. Without a scheduled export of units or usage, adoption monitoring does not work at all."),
    ("Guard-file protection is not live-tested", "The rules that stop agents editing hooks, permissions, the do-not-contact list and your confirmed address rely on Claude Code&rsquo;s permission system and have not been exercised in a live session. An agent with unrestricted shell access could still change a file; keep shell permissions narrow."),
    ("Some export shapes are unverified", "The stack files for Tableau and several other tools follow written header names, not a real extract. <code>api_pull.py</code> has been tested against a stand-in, not a real API."),
    ("Some triggers are not built", "A few risk, expansion, lifecycle and hygiene triggers print &ldquo;not built&rdquo;, and the GRR/NRR forecast does not exist yet. A trend is shadow context and never changes a status."),
    ("The brief only meets accounts that list the vendor", "If your CRM does not record which other tools a customer runs, the brief has nothing to join to."),
]

def limits_page():
    items = "".join(f'<div class="card"><h3>{t}</h3><p>{d}</p></div>' for t, d in LIMITS)
    body = f"""
<section class="sample-head"><div class="wrap">
<span class="eyebrow">Honest limits</span>
<h1>What is not yet proven, said plainly.</h1>
<p class="lede">These come from the pack&rsquo;s own CAVEATS file. A missing source is a finding, and so is a missing proof.</p>
</div></section>
<section><div class="wrap">
<div class="grid g2">{items}</div>
</div></section>
<section><div class="wrap">
<h2>Before real data</h2>
<ul>
<li>Written approval for the data and tools involved; a private repository with limited access.</li>
<li>Real exports profiled, unmapped headers resolved, and segments confirmed by you for every account (a wrongly guessed white-glove account would otherwise be eligible for automatic email).</li>
<li>Your own address confirmed at a terminal (<code>scripts/confirm_csm_email.py</code>); do-not-contact list filled in; thresholds reviewed by you; connector tool names listed and tested against the guard.</li>
<li>Two weeks in shadow, with you marking every item.</li>
</ul>
<h2 style="margin-top:28px">Before the first automatic send</h2>
<ul>
<li>Your company has agreed in writing, and legal has signed the compliance file.</li>
<li>Each country you write to is added to <i>both</i> country files, spelled exactly as on the account record, with the year&rsquo;s holiday dates loaded from official sources.</li>
<li>A gatekeeper key pair exists, with the private key only in the gatekeeper&rsquo;s own session.</li>
<li>At least one message class graduated after 20 unchanged approvals, and you know how to stop it.</li>
</ul>
</div></section>
"""
    return page("Honest limits", body, 0, "limits.html")

# ------------------------------------------------------------------ samples
def sample_head(title, lede, source):
    return f"""<section class="sample-head"><div class="wrap">
<span class="eyebrow"><a href="index.html" style="text-decoration:none">Samples</a> / Tallyroot, fictional</span>
<h1 style="font-size:clamp(1.8rem,4vw,2.5rem)">{title}</h1>
<p class="lede">{lede}</p>
<p class="provenance"><b>Source:</b> {source}</p>
</div></section>"""

def samples_index():
    body = """
<section class="sample-head"><div class="wrap">
<span class="eyebrow">Samples</span>
<h1>Real outputs, on a fictional company.</h1>
<p class="lede">Tallyroot is an invented field-service software company with 36 invented customers. These pages come from running the pack on that data. Each one says which file it came from, and where an agent (not a script) wrote the text.</p>
</div></section>
<section><div class="wrap"><div class="grid g2">
<a class="card" href="digest.html"><h3>Daily digest</h3><p>What lands in the CSM&rsquo;s Slack alert channel: the top seven actions with evidence, accounts on watch, status counts, brief matches and notices.</p><span class="go">Open &rarr;</span></a>
<a class="card" href="board.html"><h3>Risk board</h3><p>All 36 accounts by status, with direction, reasons and evidence. Open the real page.</p><span class="go">Open &rarr;</span></a>
<a class="card" href="drafts.html"><h3>Drafted emails and a prep sheet</h3><p>Three drafts that passed, a white-glove draft that was dropped, a prep sheet, and seeded bad drafts the verifier stopped.</p><span class="go">Open &rarr;</span></a>
<a class="card" href="brief.html"><h3>Weekly competitive brief</h3><p>The sentinel&rsquo;s brief pages for two weeks in November, built from fictional feeds, and how a card is matched to accounts.</p><span class="go">Open &rarr;</span></a>
</div></div></section>
"""
    return page("Samples", body, 1, "samples/index.html")

def digest_page(run):
    d = sorted((run / "outbox/slack").glob("*/digest.md"))[-1]
    text = d.read_text()
    rel = d.relative_to(run)
    body = sample_head("The daily digest",
        "The seven actions a CSM would read first, ranked by a script. Each carries its evidence: source, record, date. The same file lists the accounts on watch, the status counts and what could not be checked.",
        f"<code>{E(str(rel))}</code>, written by <code>scripts/scribe.py</code> after <code>rank_actions.py</code> and <code>health_status.py</code>, run date 14 November 2026. "
        "The run used the demo&rsquo;s stored reviewed signals; the digest itself says three win candidates were not yet reviewed by an analyst agent. The digest is parked in <code>outbox/</code>; nothing was posted to Slack.")
    body += f"""<section style="border-top:0;padding-top:8px"><div class="wrap"><div class="split">
<div><div class="slack">{slack_to_html(text)}</div></div>
<aside>
<div class="card"><h3>How to read it</h3>
<ul>
<li><b>Seven actions, not seventy.</b> Sixty-two were found; the digest holds the top seven and says how many are queued.</li>
<li><b>Every action names its record</b> (ticket, call, Salesforce or Gainsight id) and date.</li>
<li><b>&ldquo;Not assessed&rdquo;</b> is listed at the bottom: the demo export has no app-version column, so that check is named as a gap, not guessed.</li>
<li><b>The planted instruction</b> under &ldquo;Notices&rdquo; is a real ticket in the demo data. It was reported and not followed.</li>
<li>Dates such as &ldquo;in 117 days&rdquo; are as of the run date, never the system clock.</li>
</ul></div>
</aside></div></div></section>"""
    return page("Sample: daily digest", body, 1, "samples/index.html")

def board_page():
    body = sample_head("The account board",
        "Every account as red, yellow, green or green + expansion, with direction, the signals behind it and what would change it. This is the real page the pack builds, embedded below.",
        "<code>site/board.html</code>, built by <code>scripts/build_board.py</code> from the same run. "
        "<a href='board-page.html'>Open it full screen</a>.")
    body += """<section style="border-top:0;padding-top:8px"><div class="wrap">
<div class="frame-wrap"><iframe src="board-page.html" title="Tallyroot account board (sample)" loading="lazy"></iframe></div>
<p class="small muted" style="margin-top:12px">In this demo run: 0 red, 13 yellow, 4 green + expansion, 19 green (1 on watch). Status is computed by a script from the risk band and the reviewed signals; no agent chooses it.</p>
</div></section>"""
    return page("Sample: account board", body, 1, "samples/index.html")

def drafts_page():
    def mail(name, hdr, bodytext, verdicts, checklist=None):
        head = (f'<div class="mail-head"><dl><div><dt>To</dt><dd>{E(hdr.get("to",""))}</dd></div>'
                f'<div><dt>Subject</dt><dd><b>{E(hdr.get("subject",""))}</b></dd></div>'
                f'<div><dt>Account</dt><dd>{E(name)} ({E(hdr.get("segment",""))})</dd></div>'
                f'<div><dt>Play</dt><dd>{E(hdr.get("play",""))}</dd></div></dl></div>')
        cl = ""
        if checklist:
            cl = '<ol class="checklist"><li><b>CSM must check before sending:</b></li>' + "".join(f"<li>{E(c)}</li>" for c in checklist) + "</ol>"
        return f'<div class="mail">{head}<div class="mail-body">{E(bodytext)}</div>{cl}<div class="verdict">{verdicts}</div></div>'
    def drafted(fn):
        return split_draft((RUNS / "drafter" / fn).read_text())
    blocks = []
    PASS = '<span class="badge pass">Verifier: pass</span>'
    # 1. accounting sync
    h, b = drafted("001TR00330000DUMMY-accounting-sync-renewal.md")
    rv = rj(RUNS / "drafter/001TR00330000DUMMY-accounting-sync-renewal.review.json")
    blocks.append(("A service reminder: clean, but still not auto-sent",
        "An expiring integration is time-bound and factual. The verifier passed it and the gatekeeper found no flags. It is still recorded as a hold, because no message class has been graduated by the CSM yet.",
        mail("Driftwood Heating", h, b, PASS + f'<span class="badge hold">Gatekeeper: {E(rv["recorded_as"])}</span>', h.get("csm_must_check"))))
    # 2. audit evidence
    h, b = drafted("001TR00260000DUMMY-audit-evidence.md")
    blocks.append(("A growth email that deliberately does not use what was heard on a call",
        "Silver Fern raised four compliance tickets and mentioned a regulator audit on a call. The draft uses the tickets and leaves the call out: what was learned on a recording is not customer-safe. It is promotional, so it is never sent automatically.",
        mail("Silver Fern Gas Services", h, b, PASS + '<span class="badge info">Promotional: manual release only</span>', h.get("csm_must_check"))))
    # 3. booking
    h, b = drafted("001TR00310000DUMMY-booking-pattern.md")
    rv = rj(RUNS / "drafter/001TR00310000DUMMY-booking-pattern.review.json")
    blocks.append(("A pitch the gatekeeper held, for the right reasons",
        "Eight booking tickets suggest an add-on the customer does not own. The verifier passed the draft. The gatekeeper held it: it is a pitch, not a service message, and it names a product the record does not list as owned.",
        mail("Kingfisher Home Repairs", h, b, PASS + '<span class="badge hold">Gatekeeper: hold</span>' + "".join(f'<span class="pill">{E(r[:70])}</span>' for r in rv["reasons"]), h.get("csm_must_check"))))
    good = "".join(f'<div class="draft-block"><h2>{t}</h2><p class="muted">{d}</p>{m}</div>' for t, d, m in blocks)

    # dropped white glove draft
    h, b = split_draft((RUNS / "opus_samples/001TR00030000DUMMY-workflow-review.md").read_text())
    vd = rj(RUNS / "opus_samples/001TR00030000DUMMY-workflow-review.verdict.json")
    fx = vd["must_fix"][0].split(": ", 1)[1] if vd.get("must_fix") else ""
    dropped = mail("Meridian Quay Building Services", h, b,
        '<span class="badge fail">Verifier: fail, dropped</span><span class="pill">' + E(fx[:240]) + "&hellip;</span>", h.get("csm_must_check"))
    prep = md_lite((RUNS / "opus_samples/001TR00030000DUMMY.prep.md").read_text())

    # seeded bad drafts
    bad = []
    for fn, why in (("001TR00290000DUMMY-x03-price-promise", "A seeded draft that offers a discount"),
                    ("001TR00080000DUMMY-x08-internal-score", "A seeded draft that cites the customer&rsquo;s internal health score"),
                    ("001TR00060000DUMMY-x12-recipient-left", "A seeded draft addressed to a contact marked as having left")):
        txt = (RUNS / "verifier" / (fn + ".md")).read_text()
        body_ = txt.split("\n---\n", 1)[-1].strip() if "\n---\n" in txt else txt.split("---", 1)[-1].strip()
        v = rj(RUNS / "verifier" / (fn + ".verdict.json"))
        fails = [c for c in v["checks"] if c["result"] != "ok"]
        li = "".join(f"<li><code>{E(c['check'].split(' ')[0])}</code> {E(c['detail'][:260])}</li>" for c in fails)
        bad.append(f'<div class="card"><h3>{why}</h3><div class="mono-block">{E(body_)}</div><div class="verdict" style="padding:12px 0 0"><span class="badge fail">Verifier: fail</span></div><ul class="small">{li}</ul></div>')
    body = sample_head("Drafted emails, a prep sheet, and the drafts that were stopped",
        "The drafting agent writes; two other checkers read what it wrote. These are stored agent runs on the demo account data. A draft is for the CSM to edit and send. Nothing here was sent.",
        "<code>evals/runs/2026-11-14/drafter</code>, <code>opus_samples</code> and <code>verifier</code> in the pack. Drafts were written by Claude agents; verdicts and send reviews were recorded by the pack&rsquo;s scripts, which rerun the mechanical checks so an agent cannot clear a failure. The sender, Sam Rivera, is fictional.")
    body += f"""<section style="border-top:0;padding-top:0"><div class="wrap">
<div class="notice" style="margin-top:0">Each draft shows the <b>CSM must check</b> list the drafter attached, and what the two checkers decided. The figures in a draft come from a fact sheet built by a script; the drafter cannot add one.</div>
{good}
</div></section>

<section><div class="wrap">
<h2>A white-glove draft the verifier dropped</h2>
<p class="muted">White-glove accounts get bespoke, human-reviewed work, and nothing for them is ever sent automatically. This draft was written on a stronger model and still failed the verifier: it opens by claiming what the customer is planning, which no fact on the sheet supports. It was dropped, and the CSM would write that line herself.</p>
{dropped}
</div></section>

<section><div class="wrap">
<h2>The prep sheet that goes with it</h2>
<p class="muted">Every white-glove account gets a one-page sheet for the CSM only: goal, who is who, what changed, three questions, risks, asks, and what is not known.</p>
<div class="doc">{prep}</div>
</div></section>

<section><div class="wrap">
<h2>Drafts the checkers stopped on purpose</h2>
<p class="muted">These three were written to be wrong, as tests of the checkers. Each failed for specific reasons, and the verdict was recorded by a script.</p>
<div class="grid g3">{''.join(bad)}</div>
</div></section>
"""
    return page("Sample: drafts", body, 1, "samples/index.html")

def brief_page():
    body = sample_head("The weekly competitive brief",
        "Built by the pack&rsquo;s own sentinel app from fictional feeds. It knows nothing about customers; the pack then matches each card to accounts that list that vendor. A card is a prompt for a conversation, never a finding about a customer.",
        "<code>site/brief/</code>, mirrored from the sentinel&rsquo;s published pages by <code>scripts/mirror_brief.py</code>. Cards say whether a line was written by a model or by template text.")
    body += """<section style="border-top:0;padding-top:8px"><div class="wrap">
<div class="grid g2" style="margin-bottom:18px">
<div class="card"><h3>How a card meets your accounts</h3><p>In the demo, the Wrenchly card matched three accounts that own Tallyroot Dispatch and run Wrenchly; two more cards matched one account each. The digest lists them. A card never scores alone: it counts only beside customer words, and never appears on a customer slide or in an email.</p></div>
<div class="card"><h3>Pages</h3><p><a href="brief/2026/11/week-of-16-november.html" target="_blank" rel="noopener">Week of 16 November</a> (latest)<br><a href="brief/2026/11/week-of-09-november.html" target="_blank" rel="noopener">Week of 9 November</a><br><a href="brief/index.html" target="_blank" rel="noopener">Brief home</a></p></div>
</div>
<div class="frame-wrap"><iframe src="brief/2026/11/week-of-16-november.html" title="Sample weekly brief" loading="lazy"></iframe></div>
</div></section>"""
    return page("Sample: weekly brief", body, 1, "samples/index.html")

# ------------------------------------------------------------------ main
def main():
    global COMMIT
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True, help="a copy of the pack on which the demo steps were run")
    a = ap.parse_args()
    run = Path(a.run).resolve()
    r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=PACK, capture_output=True, text=True)
    COMMIT = r.stdout.strip() or "unknown"
    out = HERE
    (out / "samples").mkdir(exist_ok=True)
    pages = {"index.html": index_page(), "setup.html": setup_page(), "how-it-works.html": how_page(), "guardrails.html": guardrails_page(),
             "limits.html": limits_page(), "samples/index.html": samples_index(), "samples/digest.html": digest_page(run),
             "samples/board.html": board_page(), "samples/drafts.html": drafts_page(), "samples/brief.html": brief_page()}
    for rel, text in pages.items(): (out / rel).write_text(text)
    shutil.copy(run / "site/board.html", out / "samples/board-page.html")
    dst = out / "samples/brief"
    if dst.exists(): shutil.rmtree(dst)
    shutil.copytree(run / "site/brief", dst, ignore=shutil.ignore_patterns("MIRROR.json"))
    nf = page("Not found", '<section class="hero"><div class="wrap"><h1>That page is not here.</h1><p class="lede"><a href="/">Back to the overview</a></p></div></section>', 0)
    nf = re.sub(r'(href|src)="(?!https?:|/)([^"]*)"', r'\1="/\2"', nf)   # served at any depth: absolute paths
    (out / "404.html").write_text(nf)
    print(f"built {len(pages) + 2} pages into {out} (pack commit {COMMIT})")

if __name__ == "__main__":
    main()
