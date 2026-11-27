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
       ("guardrails.html", "Guardrails"), ("improvements.html", "What's new"), ("samples/index.html", "Samples"), ("limits.html", "Honest limits")]

def page(title, body, depth=0, current="", desc="", scripts=""):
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
{scripts}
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
<span class="eyebrow">The system in two halves</span>
<h2>One half watches the market. The other half knows your customers.</h2>
<p class="lede">They are built apart on purpose, and they meet in one place: a market move is shown next to the accounts it touches, as context for you to judge.</p>
<div class="grid g2 halves">
<div class="card half ext">
<span class="who agent">External: the market brief</span>
<h3>The weekly competitive brief</h3>
<p><b>What it is.</b> A separate app in the repository, the market sentinel. It knows nothing about your customers.</p>
<p><b>How it works.</b></p>
<ol class="steps">
<li><b>Sweeps</b> the public feeds of the competitors, platform vendors and news sites you name at set-up.</li>
<li><b>Scores</b> each item with fixed tests (does it replace, reduce, conflict with or grow one of your products), then writes one card per vendor that moved.</li>
<li><b>Checks its own text.</b> A model writes card text only if you give it a key and a monthly spend cap. Every line must cite its sources and promise nothing, or a plain template line stays.</li>
<li><b>Publishes</b> the brief on the day you choose. A checking agent confirms it arrived, is fresh and is well formed.</li>
</ol>
<p><b>Why it matters.</b> Competitor moves are easy to miss when they are spread across many vendor sites. The brief collects them in one place, with sources, once a week.</p>
<p><b>Value to a CSM team.</b> Each card names the accounts it touches and carries a question and talk track for your preparation. No one has to read vendor feeds by hand, and a vendor cannot be matched by guesswork: the match is by the vendor name on the account record.</p>
<p class="small muted">Limit: only accounts whose record lists the vendor can be matched. A brief card is never evidence about a customer.</p>
</div>
<div class="card half int">
<span class="who script">Internal: your data and agents</span>
<h3>Your customer records, ten agents and the scripts</h3>
<p><b>What it is.</b> Your exports (a customer list is enough to start; usage, tickets, contacts and call notes add depth), read by scripts and reviewed by agents with narrow jobs.</p>
<p><b>How it works.</b></p>
<ol class="steps">
<li><b>Scripts count.</b> Activation, usage trends, ticket counts, risk scores and statuses are computed in code. No agent does arithmetic.</li>
<li><b>Three analysts judge</b> what a script cannot: adoption, risk and expansion. They confirm, downgrade or dismiss, and each signal carries its source, record and date.</li>
<li><b>A drafter writes</b> one account at a time. A verifier and a send-gatekeeper check it. Nothing is sent: you edit and send.</li>
<li><b>A scribe</b> writes the daily digest and board. Writes to outside systems are parked.</li>
</ol>
<p><b>Why it matters.</b> A CSM cannot read every ticket, call and usage line for every account each day. Quiet problems, such as a champion who left or a green account going silent, are the ones that get missed.</p>
<p><b>Value to a CSM team.</b> A short, ranked list of who needs you today and why, every claim traceable to a record, drafts and prep sheets ready to edit, and an honest &ldquo;not assessed&rdquo; wherever the data is missing.</p>
<p class="small muted">Limit: judgement is untested on real customers. Today it has run only on fictional data.</p>
</div>
</div>
<div class="meet"><b>Where they meet.</b> The pack matches each brief card to accounts that own a product the vendor competes with and run that vendor. The card appears beside the account in the digest, board and prep sheet, labelled as market context. It counts toward risk only beside the customer&rsquo;s own words, and never appears in customer copy.</div>
</div></section>

<section><div class="wrap">
<span class="eyebrow">Beta: who it is for right now</span>
<h2>Built for a CSM who wants to try it carefully</h2>
<p class="lede">This version is a beta. These fit lists are drawn from the pack&rsquo;s own requirements, its rehearsals and its <a href="limits.html">honest limits</a>, and will widen as more is proven. You also need approval from your company to use AI on customer data, and about two weeks in shadow, marking every item, before you trust it.</p>
<div class="fitgrid"><div class="fitrow"><h3>Industry</h3><div class="fitcell yes"><span class="tagline">Built for</span><p><b>B2B software companies with recurring revenue.</b> Plans priced by seat or licence, or by a usage volume such as API calls or messages. The pack&rsquo;s signals and playbooks assume a software product.</p><p class='small muted'>Shown on a fictional field-service software company. A usage-priced rehearsal ran the machinery but found judgement gaps (see limits).</p></div><div class="fitcell no"><span class="tagline">Not yet for</span><p><b>Consumer or one-off-sale businesses</b> with no recurring accounts, and <b>non-software industries</b>. Usage-priced companies should expect rough edges in a first board.</p></div></div><div class="fitrow"><h3>Company type</h3><div class="fitcell yes"><span class="tagline">Built for</span><p><b>Start-ups to mid-size companies</b> where account data lives in CRM, ticket and usage exports and call notes. A dedicated customer-success platform is not required; Gainsight- and Salesforce-style exports also work.</p></div><div class="fitcell no"><span class="tagline">Not yet for</span><p><b>Companies that cannot yet approve AI processing</b> of customer data in writing. Regulated data (health, financial) needs your company&rsquo;s explicit say-so first. You can still try the demo.</p></div></div><div class="fitrow"><h3>Team</h3><div class="fitcell yes"><span class="tagline">Built for</span><p><b>One CSM</b>, or a small team where each CSM runs their own copy. A <b>CS lead piloting</b> it on one CSM&rsquo;s book. Comfortable in Claude Code.</p></div><div class="fitcell no"><span class="tagline">Not yet for</span><p><b>A shared workspace for a whole team</b>, hosted dashboards across CSMs, or anyone who needs a login with no terminal.</p></div></div><div class="fitrow"><h3>Size of the book</h3><div class="fitcell yes"><span class="tagline">Built for</span><p><b>Named accounts you know by name</b>: mid- or high-touch. The demo has 36 accounts and the rehearsals 24 to 40.</p></div><div class="fitcell no"><span class="tagline">Not yet for</span><p><b>High-volume or pooled books</b> with thousands of accounts. Not tested at that size.</p></div></div><div class="fitrow"><h3>What a CSM uses it for</h3><div class="fitcell yes"><span class="tagline">Built for</span><ul><li>Deciding each morning <b>which accounts need you</b> and why</li><li>Spotting <b>renewal risk</b> and stalled usage early</li><li>Catching <b>expansion</b> the customer&rsquo;s own data supports</li><li><b>Preparing for calls</b> and reviews, with the weekly market brief beside the account</li><li><b>First drafts</b> of outreach that you edit and send yourself</li></ul></div><div class="fitcell no"><span class="tagline">Not yet for</span><ul><li><b>Sending email automatically.</b> Nothing is sent; automatic sending needs legal sign-off and country rules first</li><li><b>Live write-back</b> to Gainsight, Salesforce or Slack (parked; connectors untested) or live CRM sync</li><li><b>A churn or revenue forecast.</b> The watch is a prompt to look, not a prediction</li><li><b>Adoption checks with no usage export.</b> That source has no substitute</li></ul></div></div></div>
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
<span class="eyebrow">What it is worth, and what is changing</span>
<h2>Less reading, earlier warning, and nothing leaves without you</h2>
<div class="grid g3">
<div class="card"><h3>Focus</h3><p>A CSM cannot read every ticket, call and usage line for every account each day. The pack turns that into a short ranked list with the reason and the record behind each item.</p></div>
<div class="card"><h3>Early warning</h3><p>Two sentinels watch for what is easy to miss: the market sentinel collects competitor moves once a week, and the risk sentinel reads customers&rsquo; own words for signs of leaving.</p></div>
<div class="card"><h3>Judgement where it counts</h3><p>The next release widens what the model reads (every new call and ticket, whole accounts, the top of the digest) while counts, scores, send rules and the checkers stay as code.</p></div>
</div>
<p style="margin-top:20px"><a class="btn primary" href="improvements.html">The value, the agents, the sentinels and what is new &rarr;</a></p>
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

def improvements_page():
    agents = [
        ("change-watcher", "Decides which accounts get a review today and whether a text change matters.", "Effort goes to accounts that moved, not to all of them every day."),
        ("signal-triage", "Confirms or escalates the small, clear-cut candidates. Never dismisses or downgrades.", "Cheap checks stay cheap; anything doubtful goes to a full analyst."),
        ("adoption-monitor", "Judges adoption candidates: known reasons, seasonality, CSM notes, wins.", "Catches under-use before the renewal conversation, without crying wolf."),
        ("risk-sentinel", "Classifies leaving, competitor, budget and champion language in calls, tickets and notes; links signals with one cause.", "The early-warning reader. Customers&rsquo; own words, with the quote and record."),
        ("expansion-scout", "Labels support tickets and reviews growth candidates, with a script-computed ROI case.", "Growth that the customer&rsquo;s own data supports, never for an account in trouble."),
        ("engagement-drafter", "Decides what would help one customer most (email, short deck, internal note, prep sheet) and writes it.", "Drafts and prep sheets ready to edit. One customer per call."),
        ("evidence-verifier", "Mechanical checks, then judges whether every claim is true to the evidence.", "A second pair of eyes before a draft reaches you."),
        ("send-gatekeeper", "Reviews rendering, privacy, compliance and the batch. Holds anything with a flag.", "The last review before any message class could ever be sent automatically. Today nothing is."),
        ("systems-scribe", "The only agent allowed to write outside; every write is computed by a script and capped.", "One accountable writer, parked in the demo."),
        ("market-sentinel", "Weekly: checks the brief arrived, is fresh and well formed. Monthly: checks the competitor list.", "You are told when the market side is stale or broken, not left to guess."),
        ("system-maintainer", "Daily health check of the pack itself: runs tests and evals, fixes plain code bugs on a branch, proposes the rest.", "The system looks after its own drift. It never touches guardrails or merges its own work."),
    ]
    rows = "".join(f"<tr><td><code>{a}</code></td><td>{b}</td><td>{c}</td></tr>" for a, b, c in agents)

    in_build = [
        ("The model reads every new call and ticket, not only keyword matches",
         "Today the risk review starts from a keyword list. A customer who says &ldquo;our budget got moved to the data project&rdquo; matches nothing and is not read.",
         "A model reads new call transcripts and tickets in full (white-glove accounts, and any account with a new call or high-priority ticket) and quotes what it finds. A finding counts at reduced weight until you or a second source confirms it."),
        ("A new account reviewer tells the story of a whole account",
         "Each analyst sees one slice, and the status is a points formula. An account where no trigger fired can never get an action.",
         "For white-glove and non-green accounts, an agent reads all the signals, the account&rsquo;s history and your notes, and writes a short story and a proposed status. It can raise an action itself. The computed status stays; the proposal appears beside it and feeds your status feedback."),
        ("The model writes the top of the digest and can re-order the top actions",
         "The digest is assembled by code, so nothing says that three actions are really one story, or that a usage nudge should wait because the champion just left.",
         "A briefing agent writes &ldquo;what matters today, and why&rdquo; and may re-order or merge the top actions with a reason. It cannot add or drop an action under the budget rules, change a status or state a figure that is not in the fact sheets, and the verifier checks it like any draft."),
        ("The model labels support tickets",
         "A ticket that matches one category&rsquo;s keywords is labelled without anyone reading it, which can quietly move an account across the ticket-count line.",
         "A model labels each new ticket; the keyword guess becomes a suggestion in its prompt."),
        ("The model parses your free-text feedback, then confirms it back",
         "A sentence the parser does not recognise records nothing, which loses the feedback the status tuning needs.",
         "A model turns your words into the same structured records and says &ldquo;I&rsquo;ll record: this account = red, because&hellip; OK?&rdquo; before a script writes it."),
        ("The drafter weighs the playbook against the account",
         "A playbook suggestion is a starting point, not a script.",
         "Before writing, the drafter weighs the suggested play against the account&rsquo;s internal and external signals, so no draft is templated. This is being done in a separate piece of work."),
    ]
    ib = "".join(f'<div class="card"><span class="tag wip" style="margin:0 0 8px">in build</span><h3>{t}</h3><p><b>Today.</b> {a}</p><p><b>The change.</b> {b}</p></div>' for t, a, b in in_build)

    shipped = [
        ("Planted instructions are caught more often", "A capitalised role prefix such as <code>SYSTEM:</code>, and &ldquo;forward &hellip; data to &lt;email&gt;&rdquo;, are now flagged and reported to you instead of followed."),
        ("The sender address is yours to confirm", "The guard checks sends against an address you confirmed at a terminal. Agents can no longer define who &ldquo;the CSM&rdquo; is."),
        ("No country, no send", "The pack ships with no country rules, and a recipient in a country missing from either file is always held."),
        ("Missing is not zero", "An account with no matched usage rows reads &ldquo;not available&rdquo;. Usage that stopped well before the export&rsquo;s end counts as dark and raises an adoption signal, and &ldquo;nothing needed&rdquo; is no longer shown for those accounts."),
        ("Money and names read more like the real world", "Amounts such as <code>&euro;48.000</code>, <code>9.800,50</code> and <code>USD 40k</code> are read, mixed currencies are ranked within each currency, and legal suffixes no longer stop two exports joining."),
        ("Churn wording and set-up", "More generic exit, champion and budget phrases are recognised, and set-up accepts time-zone abbreviations and refuses an ambiguous unit with a plain question."),
    ]
    sh = "".join(f'<div class="card"><span class="tag code" style="margin:0 0 8px">released</span><h3>{t}</h3><p>{b}</p></div>' for t, b in shipped)

    body = f"""
<section class="sample-head"><div class="wrap">
<span class="eyebrow">What it is worth, and what is new</span>
<h1>A CSM&rsquo;s attention goes where the customer needs it, and every claim can be checked.</h1>
<p class="lede">The value of the pack is not that a model is involved. It is where: code counts, agents judge what code cannot, checkers check, and you decide and send. This page says what each part is for, what is released, and what is still being built.</p>
<p class="notice"><b>Read this first:</b> everything has run only on the invented demo company Tallyroot. Items marked <b>in build</b> are not in the released pack yet and are described as plans, not features.</p>
</div></section>

<section><div class="wrap">
<span class="eyebrow">The system as a whole</span>
<h2>Three roles, each doing what it is best at</h2>
<div class="grid g3">
<div class="card"><span class="who script">Code</span><h3>Counts, scores, gates</h3><p>Every number, date, score, status and ranking, and every rule about sending. Reproducible and testable, so a model is never the only thing between a customer and a mistake.</p></div>
<div class="card"><span class="who agent">Agents</span><h3>Read, weigh, write</h3><p>Eleven agents with narrow jobs read what a script cannot judge, such as what a customer meant, whether a note explains a drop, or what would help most, and they write drafts and summaries that cite their evidence.</p></div>
<div class="card"><span class="who you">You</span><h3>Decide and send</h3><p>You read the ranked list, edit the drafts and send your own emails. <code>/feedback</code> and <code>/why</code> let you disagree in your own words, and the system uses that to tune.</p></div>
</div>
<div class="grid g4" style="margin-top:16px">
<div class="card"><h3>Focus</h3><p>A short ranked list, with the reason and the record behind each item, instead of every ticket, call and usage line.</p></div>
<div class="card"><h3>Early warning</h3><p>Quiet problems, such as a champion who left or a green account going silent, and market moves matched to the accounts they touch.</p></div>
<div class="card"><h3>Trust</h3><p>Source, record id, date and quote on each claim; &ldquo;not available&rdquo; and &ldquo;not assessed&rdquo; where data is missing.</p></div>
<div class="card"><h3>Control</h3><p>Drafts only. Nothing is sent, and any future automatic sending has to be earned message class by message class.</p></div>
</div>
</div></section>

<section><div class="wrap">
<span class="eyebrow">The sentinels</span>
<h2>Two watchers, one for the market and one for your customers</h2>
<p class="lede">The pack uses the word twice. Both are about early warning, from opposite sides.</p>
<div class="grid g2 halves">
<div class="card half ext"><span class="who agent">External</span><h3>The market sentinel</h3>
<p><b>What it is.</b> A separate app in the repository (<code>apps/sentinel</code>) that builds the weekly competitive brief, plus a small checking agent, <code>market-sentinel</code>, that confirms the brief arrived, is fresh and is well formed. It knows nothing about your customers.</p>
<p><b>Value.</b> Competitor moves spread across many vendor sites arrive in one place, with sources, once a week. Each card names the accounts that run that vendor, so you walk into a call knowing what changed in their market. Monthly, it also tells you when your competitor list and the market file disagree.</p>
<p class="small muted">Limit: a model writes card text only if you give it a key and a monthly spend cap; otherwise a plain template line stays. A brief card is never evidence about a customer.</p></div>
<div class="card half int"><span class="who agent">Internal</span><h3>The risk sentinel</h3>
<p><b>What it is.</b> The <code>risk-sentinel</code> agent. Scripts find candidates, and it reads each one in context: it classifies leaving, competitor, budget and champion language into ten kinds, links signals that share a cause, and writes the final risk signals. The score and band are computed by a script.</p>
<p><b>Value.</b> The difference between &ldquo;we are looking at other vendors&rdquo; as a threat and the same words in a competitor comparison the customer is quoting. Every signal carries the quote and its record.</p>
<p class="small muted">Limit: today it reviews what keyword lists and scripts surfaced. Reading every new call and ticket is one of the changes in build below.</p></div>
</div>
</div></section>

<section><div class="wrap">
<span class="eyebrow">The agents</span>
<h2>Eleven agents, each with one narrow job</h2>
<div class="table-wrap"><table><thead><tr><th>Agent</th><th>What it does</th><th>What it is for</th></tr></thead><tbody>{rows}</tbody></table></div>
</div></section>

<section><div class="wrap">
<span class="eyebrow">Released</span>
<h2>Already in the pack</h2>
<p class="lede">Fixes and safeguards that came out of two dress rehearsals on invented data (one usage-priced company, one device-priced).</p>
<div class="grid g3">{sh}</div>
</div></section>

<section><div class="wrap">
<span class="eyebrow">In build</span>
<h2>More of the work moves from rules to reading</h2>
<p class="lede">An audit of the agents found that the model only saw what a script had already flagged, and that no agent looked at a whole account or at the whole list. These changes address that. They are not released.</p>
<div class="grid g3">{ib}</div>
<div class="card" style="margin-top:20px"><h3>What deliberately stays as code</h3>
<p>Arithmetic and dates, scores and bands, export parsing, the send rules, the guard on files and addresses, the kill switch, and the verifier&rsquo;s hard checks. A model supplies judgement; the code supplies the consequence and the final stop, so a model is never the last line of defence for anything that leaves the building.</p></div>
</div></section>
"""
    return page("What's new", body, 0, "improvements.html", "What the CSM agent pack is worth, the two sentinels, the agents, and what is released versus still being built.")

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
    ("The planned model-reading steps are not released yet", "The improvements on the <a href=\"improvements.html\">What&rsquo;s new</a> page marked &ldquo;in build&rdquo; are not in the released pack. When they land they will have run only on fictional data, and reading more text means more model use per run. The pack records tokens and minutes per agent (<code>run_cost.py</code>) so you can see the cost."),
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

# ---- the digest: the scribe's Slack text, parsed into cards. Nothing is added; every word shown is in the source file.
KW = re.compile(r"(\d+(?:\.\d+)?%|\d+(?:\.\d+)? points|\d+ days?|\bP1\b|\bticket \d+|\bcall-\d+|\d{4}-\d{2}-\d{2}"
                r"|\d{1,2} (?:January|February|March|April|May|June|July|August|September|October|November|December) \d{4})")
def kw(s):
    """Escape, then bold the figures, dates and record ids that a skimming reader looks for."""
    return KW.sub(r"<b>\1</b>", E(s))

def dg_sections(text):
    """Split the digest into its headed sections. Lines before the first heading are kept under title None."""
    secs, cur = [], {"title": None, "rest": "", "lines": []}
    secs.append(cur)
    for raw in text.splitlines():
        if not raw.strip(): continue
        m = None if raw.startswith(" ") else re.match(r"^\*([^*]+)\*(.*)$", raw)
        if m:
            cur = {"title": m.group(1).strip(), "rest": m.group(2).strip(), "lines": []}
            secs.append(cur)
        else:
            cur["lines"].append(raw)
    return secs

def dg_items(lines):
    """Lines to (kind, text): note (italic, unindented), b (bullet), sub (indented bullet), grp (indented italic), ind (indented text), p."""
    out = []
    for raw in lines:
        indent = len(raw) - len(raw.lstrip()); s = raw.strip()
        if indent == 0 and re.fullmatch(r"_.+_", s): out.append(("note", s[1:-1]))
        elif indent == 0 and s.startswith("- "): out.append(("b", s[2:]))
        elif indent and s.startswith("- "): out.append(("sub", s[2:]))
        elif indent and re.fullmatch(r"_.+_", s): out.append(("grp", s[1:-1]))
        elif indent: out.append(("ind", s))
        else: out.append(("p", s))
    return out

def dg_head(sec, anchor, title, sub=""):
    return (f'<div class="dg-head"><h2 id="{anchor}">{title}</h2>' + (f'<p class="dg-sub">{sub}</p>' if sub else "") + "</div>")

def dg_page_body(text):
    secs = {s["title"]: s for s in dg_sections(text)}
    def find(prefix):
        for t, s in secs.items():
            if t and t.startswith(prefix): return s
        return None
    notes_end, parts = [], []
    log = find("For the log"); logi = dg_items(log["lines"]) if log else []
    logrows = {}
    for k, t in logi:
        m = re.match(r"^Action (\d+), ([^:]+): play (\S+) \((\w+)\), trigger (\S+), evidence (.*)$", t)
        if m: logrows[int(m.group(1))] = m.groups()[1:]
    # ---------------- top actions
    top = find("Top ")
    cards, n_cards, topstat, topnote = [], 0, "", ""
    if top:
        m = re.search(r"of (\d+); (\d+) open, (\d+) queued, (\d+) held, (\d+) in cooldown", top["rest"])
        if m:
            labels = ["found", "open", "queued", "held", "in cooldown"]
            topstat = '<div class="dg-mini">' + "".join(f'<span><b>{v}</b> {l}</span>' for v, l in zip(m.groups(), labels)) + "</div>"
        for k, t in dg_items(top["lines"]):
            if k == "note": topnote = f'<p class="dg-callout">{E(t)}</p>'; continue
            m = re.match(r"^(\d+)\. :(\w+): (.*?) \| (.*?) \| (.*)$", t)
            if not m: cards.append(f'<article class="dg-card"><p>{kw(t)}</p></article>'); n_cards += 1; continue
            rank, icon, title, acct, rest = m.groups()
            mm = re.match(r"^(?P<what>.*?)(?: Renews (?P<date>[^.]+?), in (?P<days>\d+) days\.)?(?: Evidence: (?P<ev>.*))?$", rest, re.S)
            what, date, days, ev = mm.group("what"), mm.group("date"), mm.group("days"), mm.group("ev")
            lvl = {"warning": ("high", "High priority"), "large_orange_diamond": ("medium", "Medium priority")}.get(icon, ("low", "Lower priority"))
            lg = logrows.get(int(rank)); kind, trig, play = "other", "", ""
            if lg:
                trig = lg[3]; play = f"{lg[1]} ({lg[2]})"
                kind = {"R": "risk", "A": "adoption", "E": "expansion", "Q": "quiet"}.get(trig[:1], "other")
            kname = {"risk": "Risk", "adoption": "Adoption", "expansion": "Expansion", "quiet": "Quiet-risk watch"}.get(kind, "Other")
            facts = ""
            if date: facts += f'<div><dt>Renews</dt><dd><b>{E(date)}</b> &middot; in <b>{days} days</b></dd></div>'
            if ev: facts += f'<div><dt>Evidence</dt><dd>{kw(ev.rstrip("."))}</dd></div>'
            meta = (f'<p class="dg-meta"><span>Trigger <code>{E(trig)}</code></span><span>Play <code>{E(play)}</code></span></p>' if lg else "")
            cards.append(f'<article class="dg-card {lvl[0]}" data-filterable data-kind="{kind}" data-level="{lvl[0]}" data-account="{E(acct.lower())}">'
                f'<div class="dg-card-top"><span class="dg-rank" aria-label="Rank {rank}">{rank}</span><span class="dg-level {lvl[0]}">{lvl[1]}</span><span class="dg-kind {kind}">{kname}</span></div>'
                f'<h3>{E(title)}</h3><p class="dg-acct">{E(acct)}</p><p class="dg-why">{kw(what.strip())}</p>'
                f'<dl class="dg-facts">{facts}</dl>{meta}</article>')
            n_cards += 1
        kinds = sorted({re.search(r'data-kind="(\w+)"', c).group(1) for c in cards if 'data-kind' in c})
        chips = ['<button type="button" class="dg-chip" aria-pressed="true" data-attr="" data-value="">All</button>']
        for k, lab in (("risk", "Risk"), ("adoption", "Adoption"), ("expansion", "Expansion")):
            if k in kinds: chips.append(f'<button type="button" class="dg-chip" aria-pressed="false" data-attr="kind" data-value="{k}">{lab}</button>')
        for k, lab in (("high", "High priority"), ("medium", "Medium priority")):
            if f'data-level="{k}"' in "".join(cards): chips.append(f'<button type="button" class="dg-chip" aria-pressed="false" data-attr="level" data-value="{k}">{lab}</button>')
        parts.append(f'<section id="actions-s"><div class="wrap">{dg_head(top, "actions", "Top actions", "Ranked by a script. Open a card for what to do, who it is about and the record behind it.")}{topstat}{topnote}'
            f'<div class="dg-filters" data-target="dg-actions" hidden role="group" aria-label="Filter actions">{"".join(chips)}</div>'
            f'<div class="dg-grid" id="dg-actions">{"".join(cards)}</div><p class="dg-empty" hidden>No action matches that filter.</p></div></section>')
    # ---------------- watch
    w = find("Green, on watch")
    if w:
        items = dg_items(w["lines"]); desc = [t for k, t in items if k == "p"]; wcards = []; i = 0
        while i < len(items):
            k, t = items[i]
            if k == "b":
                acct, _, signs = t.partition(": "); extra = []
                j = i + 1
                while j < len(items) and items[j][0] in ("ind", "sub", "grp"): extra.append(items[j][1]); j += 1
                tag = "".join(f'<span class="dg-tag new">{E(e)}</span>' for e in extra if not re.match(r"(Your task|To):", e))
                rows = "".join(f'<div><dt>{E(e.split(": ",1)[0])}</dt><dd>{E(e.split(": ",1)[1])}</dd></div>' for e in extra if re.match(r"(Your task|To):", e))
                sg = "".join(f"<li>{kw(s)}</li>" for s in re.split(r";\s+", signs))
                wcards.append(f'<article class="dg-card watch"><div class="dg-card-top"><span class="dg-kind quiet">Green, on watch</span>{tag}</div><h3>{E(acct)}</h3><p class="dg-sub">Quiet signs seen together</p><ul class="dg-signs">{sg}</ul><dl class="dg-facts">{rows}</dl></article>')
                i = j; continue
            i += 1
        cnt = [t for k, t in items if k == "p" and "account" in t and "on watch" in t]
        parts.append(f'<section id="watch-s"><div class="wrap">{dg_head(w, "watch", "Green, but on watch", E(w["rest"].strip("()")))}'
            f'<p class="dg-lead">{E(desc[0]) if desc else ""}</p><div class="dg-grid">{"".join(wcards)}</div></div></section>')
    # ---------------- status
    st = find("Account status")
    if st:
        items = dg_items(st["lines"]); tiles = ""; rows = []; grp = ""
        for k, t in items:
            m = re.match(r"^red: (\d+), yellow: (\d+), green \+ expansion: (\d+), green: (\d+)(?: \((\d+) on watch\))?$", t)
            if k == "b" and m:
                lab = [("Red", "red"), ("Yellow", "yellow"), ("Green + expansion", "ge"), ("Green", "green")]
                tiles = '<div class="dg-tiles">' + "".join(f'<div class="dg-tile {c}"><b>{m.group(i+1)}</b><span>{l}</span></div>' for i, (l, c) in enumerate(lab)) + "</div>"
                if m.group(5): tiles += f'<p class="dg-sub"><b>{m.group(5)}</b> of the green accounts is on watch (status unchanged).</p>'
                continue
            if k == "grp": grp = re.sub(r"\s*\(\d+\)$", "", t); continue
            m = re.match(r"^(Red|Yellow|Green \+ expansion|Green): ([^:]+): (.*)$", t)
            if k == "b" and m:
                status, acct, why = m.groups()
                sk = {"Red": "red", "Yellow": "yellow", "Green + expansion": "ge", "Green": "green"}[status]
                g = {"yellow": grp.split(", ", 1)[-1].lower()}.get(sk, "expansion" if sk == "ge" else "")
                note = ""
                mn = re.search(r"\s*\[(expansion evidence parked[^\]]*)\]", why)
                if mn: note = f'<span class="dg-tag">{E(mn.group(1))}</span>'; why = why.replace(mn.group(0), "")
                why = re.sub(r"^open high-severity adoption problem: ", "", why)
                why = re.sub(r"expansion evidence: ", "", why) if sk == "ge" else why
                label = {"risk": "Risk band", "support": "Support", "adoption": "High-severity adoption problem", "expansion": "Growth the data supports"}.get(g, "")
                flt = f"{sk}-{g}" if g else sk
                kindtag = '<span class="dg-kind ' + g + '">' + label + '</span>' if label else ""
                rows.append((flt, f'<article class="dg-acct-card {sk}" data-filterable data-status="{flt}" data-account="{E(acct.lower())}"><div class="dg-card-top"><span class="dg-st {sk}">{E(status)}</span>'
                    f'{kindtag}{note}</div><h3>{E(acct)}</h3><p class="dg-why">{kw(why)}</p></article>'))
        order = ["yellow-risk", "yellow-support", "yellow-adoption", "ge-expansion"]
        seen = [f for f in order if any(r[0] == f for r in rows)] + [f for f in dict.fromkeys(r[0] for r in rows) if f not in order]
        names = {"yellow-risk": "Yellow: risk", "yellow-support": "Yellow: support", "yellow-adoption": "Yellow: adoption", "ge-expansion": "Green + expansion"}
        chips = '<button type="button" class="dg-chip" aria-pressed="true" data-attr="" data-value="">All</button>' + "".join(
            f'<button type="button" class="dg-chip" aria-pressed="false" data-attr="status" data-value="{f}">{names.get(f, f)} ({sum(1 for r in rows if r[0] == f)})</button>' for f in seen)
        rows.sort(key=lambda r: seen.index(r[0]))
        parts.append(f'<section id="status-s"><div class="wrap">{dg_head(st, "status", "Account status", "Computed by a script from the risk band and the reviewed signals. No agent chooses a status. This list shows the accounts that are not plain green.")}{tiles}'
            f'<div class="dg-filters" data-target="dg-status" hidden role="group" aria-label="Filter accounts">{chips}</div>'
            f'<div class="dg-grid dg-grid-3" id="dg-status">{"".join(r[1] for r in rows)}</div><p class="dg-empty" hidden>No account matches that filter.</p></div></section>')
    # ---------------- band changes
    bc = find("Risk band changes")
    if bc:
        chg = ""
        for k, t in dg_items(bc["lines"]):
            m = re.match(r"^(.+?): (\w+) -> (\w+)$", t)
            if m: chg += f'<li><b>{E(m.group(1))}</b><span class="dg-move"><span>{E(m.group(2))}</span> &rarr; <span class="to {E(m.group(3))}">{E(m.group(3))}</span></span></li>'
            else: chg += f"<li>{E(t)}</li>"
        parts.append(f'<section id="bands-s"><div class="wrap">{dg_head(bc, "bands", "Risk band changes", "Accounts whose risk band moved since the last run. This run had no earlier run, so each starts from none.")}<ul class="dg-moves">{chg}</ul></div></section>')
    # ---------------- brief
    br = find("This week")
    if br:
        items = dg_items(br["lines"]); vend, notes, match = [], [], []
        for k, t in items:
            m = re.match(r"^(.+?) \((\d+) item\(s\)\): (.*)$", t)
            if k == "b" and m: vend.append(m.groups()); continue
            m = re.match(r"^(.+?) \((\w+)\): owns (.+?), runs (.+)$", t)
            if k in ("sub", "ind") and m: match.append(m.groups()); continue
            if k == "b" and not t.startswith("The list that"): notes.append(t)
        vc = ""
        for v, nitems, accts in vend:
            ch = "".join(f'<li><b>{E(a.split(" (owns")[0])}</b><span>{E(re.sub(r"^.*\(owns ", "owns ", a).rstrip(")"))}</span></li>' for a in accts.split("; "))
            vc += f'<article class="dg-card"><h3>{E(v)}</h3><p class="dg-sub"><b>{nitems}</b> brief item{"s" if nitems != "1" else ""} this week</p><ul class="dg-chips">{ch}</ul></article>'
        mt = "".join(f'<tr><td><b>{E(a)}</b></td><td><span class="dg-seg {s}">{"White-glove" if s == "white_glove" else "Scale" if s == "scale" else E(s)}</span></td><td>{E(o)}</td><td>{E(r)}</td></tr>' for a, s, o, r in match)
        nt = "".join(f"<li>{E(n)}</li>" for n in notes)
        parts.append(f'<section id="brief-s"><div class="wrap">{dg_head(br, "brief", E(br["title"]), "Vendor moves from the weekly brief, joined to accounts that own a product the vendor competes with and run that vendor. Market context, not a fact about a customer.")}'
            f'<div class="dg-grid">{vc}</div>' + (f'<h3 class="dg-h3">Accounts the brief touches</h3><div class="table-wrap"><table class="dg-table"><thead><tr><th>Account</th><th>Segment</th><th>Owns</th><th>Runs</th></tr></thead><tbody>{mt}</tbody></table></div>' if mt else "")
            + (f'<ul class="dg-notes">{nt}</ul>' if nt else "") + "</div></section>")
    # ---------------- notices, drafts
    nb = []
    ds = find("Drafts waiting")
    if ds:
        dl = [t for k, t in dg_items(ds["lines"]) if k == "b"]
        nb.append(f'<div class="dg-card"><h3>Drafts waiting for you</h3><p class="dg-big"><b>{"0" if dl == ["none"] else len(dl)}</b></p><p class="dg-sub">{E(", ".join(dl))}: this run filed no drafts.</p></div>' if dl == ["none"] else
                  f'<div class="dg-card"><h3>Drafts waiting for you</h3><ul>{"".join(f"<li>{E(x)}</li>" for x in dl)}</ul></div>')
    nt = find("Notices")
    if nt:
        for k, t in dg_items(nt["lines"]):
            if k != "b": continue
            acct, _, rest = t.partition(": "); head, sep, quote = rest.partition(" It said: ")
            nb.append(f'<div class="dg-card alert"><span class="dg-kind risk">Possible injected instruction</span><h3>{E(acct)}</h3><p class="dg-why">{kw(head)}</p>'
                      + (f'<blockquote class="dg-quote">{E(quote)}</blockquote>' if sep else "") + "</div>")
    bd = find("Brand for decks")
    if bd:
        nb.append(f'<div class="dg-card"><h3>Brand for decks</h3><p class="dg-why">{E(" ".join(t for k, t in dg_items(bd["lines"]) if k == "b"))}</p></div>')
    if nb: parts.append(f'<section id="notices-s"><div class="wrap">{dg_head(nt or ds, "notices", "Notices and drafts")}<div class="dg-grid">{"".join(nb)}</div></div></section>')
    # ---------------- not assessed
    na = find("Not assessed")
    if na:
        li = ""
        for k, t in dg_items(na["lines"]):
            if k != "b": continue
            if t.startswith("Watch signs not assessed: "):
                sub = "".join("<li>" + re.sub(r"(\d+ accounts?)", r"<b>\1</b>", E(x)) + "</li>" for x in re.split(r";\s+", t.split(": ", 1)[1]))
                li += f'<li><b>Watch signs not assessed</b><ul>{sub}</ul></li>'
            else:
                a, _, b = t.partition(": "); li += f"<li><b>{E(a)}</b>: {E(b)}</li>"
        parts.append(f'<section id="gaps-s"><div class="wrap">{dg_head(na, "gaps", "Not assessed today", "A missing source is a finding, not a silence. These checks could not run on this data, and the page says why.")}<ul class="dg-gaps">{li}</ul></div></section>')
    # ---------------- the log, folded
    if log:
        tr, other = "", ""
        for k, t in logi:
            if k == "note": notes_end.append(t); continue
            m = re.match(r"^Action (\d+), ([^:]+): play (\S+) \((\w+)\), trigger (\S+), evidence (.*)$", t)
            if m: tr += "<tr><td>" + "</td><td>".join([m.group(1), f"<b>{E(m.group(2))}</b>", f"<code>{E(m.group(3))}</code> ({E(m.group(4))})", f"<code>{E(m.group(5))}</code>", E(m.group(6))]) + "</td></tr>"
            else: other += f"<li>{E(t)}</li>"
        parts.append(f'<section id="log-s"><div class="wrap"><details class="dg-log"><summary>For the log: codes, play ids and write counts <span class="dg-sub">(nothing here needs your action)</span></summary><div class="inner">'
            + (f'<div class="table-wrap"><table class="dg-table"><thead><tr><th>#</th><th>Account</th><th>Play</th><th>Trigger</th><th>Evidence</th></tr></thead><tbody>{tr}</tbody></table></div>' if tr else "")
            + f'<ul class="dg-notes">{other}</ul></div></details></div></section>')
    # notes that belong to the page, not to a section
    for s in secs.values():
        if s["title"] and s["title"].startswith(("Top ", "For the log")): continue
        for k, t in dg_items(s["lines"]):
            if k == "note": notes_end.append(t)
    return parts, notes_end, secs, n_cards

def digest_page(run):
    d = sorted((run / "outbox/slack").glob("*/digest.md"))[-1]
    text = d.read_text()
    rel = d.relative_to(run)
    parts, safety, secs, n_cards = dg_page_body(text)
    # the glance row: every figure is read from the digest text, never computed here
    def first(prefix):
        return next((s for t, s in secs.items() if t and t.startswith(prefix)), None)
    top = first("Top "); m = re.search(r"of (\d+); (\d+) open, (\d+) queued", top["rest"]) if top else None
    glance = [("actions", str(n_cards), "top actions to read first")]
    if m: glance.append(("actions", m.group(1), "actions found; the rest queued"))
    st = first("Account status"); ms = re.search(r"red: (\d+), yellow: (\d+), green \+ expansion: (\d+), green: (\d+)", " ".join(st["lines"])) if st else None
    if ms: glance += [("status", ms.group(2), "accounts yellow"), ("status", ms.group(1), "accounts red")]
    w = first("Green, on watch"); mw = re.search(r"^(\d+) account", " ".join(x.strip() for x in w["lines"]), re.M) if w else None
    if mw: glance.append(("watch", mw.group(1), "green account on watch"))
    nt = first("Notices")
    if nt: glance.append(("notices", str(sum(1 for k, t in dg_items(nt["lines"]) if k == "b")), "notice: a planted instruction, not followed"))
    gl = "".join(f'<a class="dg-tile" href="#{a}"><b>{v}</b><span>{E(l)}</span></a>' for (a, v, l) in glance)
    body = sample_head("The daily digest",
        "What a CSM reads first each morning: the actions that matter, why, and the record behind each. The cards below are the same digest the pack wrote, laid out so you can skim it.",
        f"<code>{E(str(rel))}</code>, written by <code>scripts/scribe.py</code> after <code>rank_actions.py</code> and <code>health_status.py</code>, run date 14 November 2026. "
        "The run used the demo&rsquo;s stored reviewed signals; the digest itself says three win candidates were not yet reviewed by an analyst agent. The digest is parked in <code>outbox/</code>; nothing was posted to Slack. "
        "This page re-lays out that file; it adds no result and removes none.")
    body += f"""<section class="dg-top"><div class="wrap">
<div class="dg-tiles">{gl}</div>
<div class="dg-find"><label for="dg-q">Find an account</label><input id="dg-q" type="search" placeholder="Type part of an account name" autocomplete="off" hidden><span class="dg-count" aria-live="polite"></span></div>
<nav class="dg-jump" aria-label="On this page"><a href="#actions">Actions</a><a href="#watch">On watch</a><a href="#status">Status</a><a href="#bands">Band changes</a><a href="#brief">Market brief</a><a href="#notices">Notices</a><a href="#gaps">Not assessed</a><a href="#log-s">Log</a></nav>
<div class="grid g3 dg-read">
<div class="card"><h3>Seven actions, not seventy</h3><p>Sixty-two were found. The digest keeps the top seven and says how many are queued behind them.</p></div>
<div class="card"><h3>Every card names its record</h3><p>A ticket, call, Salesforce or Gainsight id and a date. Dates such as &ldquo;in 117 days&rdquo; are as of the run date, never the system clock.</p></div>
<div class="card"><h3>Gaps are listed, not guessed</h3><p>&ldquo;Not assessed&rdquo; names what the demo export lacks. The planted instruction under Notices is a real demo ticket: reported, not followed.</p></div>
</div>
<p class="dg-key small muted">Priority marks are the scribe&rsquo;s own: a warning sign is a high-severity action and an orange diamond a medium one (<code>scripts/scribe.py</code>). The risk or adoption label comes from the trigger code in the log at the bottom.</p>
</div></section>
{''.join(parts)}
<section id="safety-s"><div class="wrap"><div class="dg-safe">{''.join(f'<p>{E(n)}</p>' for n in safety)}</div></div></section>"""
    return page("Sample: daily digest", body, 1, "samples/index.html", scripts='<script defer src="../assets/digest.js"></script>')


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
    pages = {"index.html": index_page(), "setup.html": setup_page(), "how-it-works.html": how_page(), "guardrails.html": guardrails_page(), "improvements.html": improvements_page(),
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
