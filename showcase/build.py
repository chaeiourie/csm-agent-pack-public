#!/usr/bin/env python3
"""Build the showcase site into showcase/ (plain HTML; the committed output is what gets deployed).

Nothing here is needed to deploy: Cloudflare Pages serves the showcase/ folder as it is.
Run this only to refresh the sample pages after the pack changes:

    python3 showcase/build.py --run <folder> --example device=<folder> --example usage=<folder>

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
NAV = [("index.html", "Overview"), ("start.html", "Get started"), ("setup.html", "Set-up"), ("how-it-works.html", "How it works"), ("tour.html", "Walkthrough"),
       ("guardrails.html", "Guardrails"), ("updates.html", "Updates"), ("samples/index.html", "Samples"), ("limits.html", "Honest limits")]

def page(title, body, depth=0, current="", desc="", scripts="", company=""):
    return fix_headings(collapse_method(fix_tables(_page(title, body, depth, current, desc, scripts, company))))

def fix_tables(html):
    """Every scroll wrapper can be reached and scrolled by keyboard: tabindex=0, role=region and a name taken from the heading above it (WI-53, UI A11Y)."""
    out, pos = [], 0
    for m in re.finditer(r'<div class="table-wrap"(?![^>]*tabindex)>', html):
        heads = re.findall(r"<h[23][^>]*>(.*?)</h[23]>", html[:m.start()], re.S)
        name = re.sub(r"<[^>]+>|&[a-z]+;", "", heads[-1]).strip() if heads else ""
        out.append(html[pos:m.start()] + f'<div class="table-wrap" role="region" aria-label="{E((name + ": table") if name else "Table")}" tabindex="0">'); pos = m.end()
    html = "".join(out) + html[pos:]
    return re.sub(r'<pre class="cmd"(?![^>]*tabindex)>', '<pre class="cmd" role="region" aria-label="Command to copy" tabindex="0">', html)

def collapse_method(html):
    """A long 'How this was made' box becomes a collapsed block (UI-092): one line in view, the method one click away."""
    return re.sub(r'<div class="notice" style="margin-top:0"><b>(How th(?:ese|is) (?:were|was) made), plainly\.</b> (.*?)</div>',
                  lambda m: f'<details class="notice"><summary><b>{m[1]}, plainly</b> (open for the method)</summary><p>{m[2]}</p></details>', html, flags=re.S)

def fix_headings(html):
    """No page skips a heading level (UI-102): where a heading jumps down more than one level, the missing levels are added as visually hidden headings."""
    out, pos, prev = [], 0, 0
    for m in re.finditer(r"<h([1-6])\b", html):
        lvl = int(m[1])
        if prev and lvl > prev + 1:
            out.append(html[pos:m.start()] + "".join(f'<h{k} class="sr-only">Details</h{k}>' for k in range(prev + 1, lvl))); pos = m.start()
        prev = lvl
    return "".join(out) + html[pos:]

def _page(title, body, depth=0, current="", desc="", scripts="", company=""):
    root = "../" * depth
    foot_a = (f"All customers, contacts and data on this page belong to <b>{E(company)}</b>, an invented company with fictional data (every address ends in <code>.example</code>). Nothing on this site was sent to anyone."
              if company else "All customers, contacts and data shown on this site belong to three invented companies with fictional data: <b>Tallyroot</b> (seat-priced), <b>Marrowlake</b> (device-priced) and <b>Streamwell</b> (usage-priced). Every address ends in <code>.example</code>. Nothing on this site was sent to anyone.")
    nav = "".join(f'<a href="{root}{h}"' + (' aria-current="page"' if h == current else "") + f">{t}</a>" for h, t in NAV)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{E(title if title.startswith("Stuey") else title + " · Stuey")}</title>
<meta name="description" content="{E(desc or 'A team of Claude agents for Customer Success Managers: what it does, what set-up takes, and real sample outputs on a fictional company.')}">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@400;500&family=Nunito:wght@700;800&display=swap">
{ICONS.format(r=root)}
<link rel="stylesheet" href="{root}assets/site.css">
<link rel="stylesheet" href="{root}assets/tour.css">
</head>
<body>
<header class="site-head"><div class="wrap">
<a class="brand" href="{root}index.html"><svg class="brand-bird" viewBox="-4 -4 288 240" aria-hidden="true" focusable="false"><defs><clipPath id="stuey-clip"><path d="M172 3C205 3 242 22 245 78C247 128 228 170 195 200C166 228 126 232 92 218C52 204 18 188 4 173C3 168 7 165 14 163C48 156 86 142 100 105C104 92 99 70 106 48C116 18 141 3 172 3Z"/></clipPath></defs><path class="b-body" d="M172 3C205 3 242 22 245 78C247 128 228 170 195 200C166 228 126 232 92 218C52 204 18 188 4 173C3 168 7 165 14 163C48 156 86 142 100 105C104 92 99 70 106 48C116 18 141 3 172 3Z"/><g clip-path="url(#stuey-clip)"><circle class="b-belly" cx="234" cy="216" r="82"/></g><path class="b-wing" d="M65 158L106 101C128 100 142 118 139 136C136 158 100 175 65 158Z"/><path class="b-beak" d="M236 42L275 54C278 56 277 59 274 61L244 79Z"/><circle class="b-eye" cx="190" cy="58" r="14"/></svg><span class="brand-word">Stuey</span></a>
<nav class="nav" aria-label="Main">{nav}</nav>
</div></header>
<main>
{body}
</main>
<footer class="site-foot"><div class="wrap">
<p class="foot-brand"><svg class="brand-bird foot-bird" viewBox="-4 -4 288 240" aria-hidden="true" focusable="false"><defs><clipPath id="stuey-clip2"><path d="M172 3C205 3 242 22 245 78C247 128 228 170 195 200C166 228 126 232 92 218C52 204 18 188 4 173C3 168 7 165 14 163C48 156 86 142 100 105C104 92 99 70 106 48C116 18 141 3 172 3Z"/></clipPath></defs><path class="b-body" d="M172 3C205 3 242 22 245 78C247 128 228 170 195 200C166 228 126 232 92 218C52 204 18 188 4 173C3 168 7 165 14 163C48 156 86 142 100 105C104 92 99 70 106 48C116 18 141 3 172 3Z"/><g clip-path="url(#stuey-clip2)"><circle class="b-belly" cx="234" cy="216" r="82"/></g><path class="b-wing" d="M65 158L106 101C128 100 142 118 139 136C136 158 100 175 65 158Z"/><path class="b-beak" d="M236 42L275 54C278 56 277 59 274 61L244 79Z"/><circle class="b-eye" cx="190" cy="58" r="14"/></svg><b>Stuey</b>, a CSM agent pack. A team of Claude agents for customer success. Every call is billed to your own Claude account.</p>
<p>{foot_a}</p>
<p>Sample pages were produced by running the pack's own scripts on that fictional data; each names its source.</p>
<p class="foot-links"><a href="{root}start.html">Get started</a> &middot; <a href="{root}updates.html">Newest updates</a> &middot; <a href="{root}improvements.html">What each part does</a> &middot; <a href="{root}setup.html">Set-up</a> &middot; <a href="{root}limits.html">Honest limits</a> &middot; <a href="{root}guardrails.html">Guardrails</a></p>
</div></footer>
{scripts}
</body>
</html>
"""

COMMIT = "unknown"
ICONS = '<link rel="icon" href="{r}favicon.svg" type="image/svg+xml"><link rel="icon" href="{r}favicon.ico" sizes="48x48"><link rel="icon" href="{r}favicon-32.png" type="image/png" sizes="32x32"><link rel="apple-touch-icon" href="{r}apple-touch-icon.png">'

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

def rj(p): return json.loads(Path(p).read_text(encoding="utf-8"))

# ------------------------------------------------------------------ pages
def demo_video(root=""):
    """The onboarding walkthrough as a labelled demo: poster, player controls, no autoplay, captions track and a transcript."""
    steps = ["This is Stuey. Here is how you get started, from a fresh copy to your first board. It runs in your own Claude Code, on your own Claude account. Nothing sends on its own.", "Before you start, get your company's written yes. Real customer data should not go near an AI model without it. The demo uses invented data, so it needs none.", "Step one. Get the pack and run the first-run check. It only reads. It tells you in plain words what is missing, and the one line that fixes it.", "Step two. Open the folder in Claude Code and accept the trust prompt. The guards start working. Your Claude account pays for every call, never the author's.", "Step three. Choose your way in. You can do the full set-up, which takes about thirty minutes and can be paused. Or get a quick board from one customer list. Or just explore the demo.", "For the quick start, you only need one customer list. Only the account name is required. Anything the file does not have is shown as not available.", "Step four. Connect your data, one source at a time. If a column is not recognised, it is only proposed. It is never used until you confirm it. A missing source is named, never guessed.", "Step five. Choose how deep each scan goes. Every agent call is billed to your own Claude account, so depth is your cost control. The preview runs no agent.", "Step six. Run your first scan. Each account lands on the board as red, yellow, green, or green with expansion, with the evidence behind it.", "Every line shows its source, record and date. You mark each one right, wrong or unsure, and the system learns from you.", "The daily digest ranks seven actions, each with evidence, so you start the day knowing who needs you, and why.", "Emails are only drafts. You edit them and send them yourself. Two checkers review each draft, and anything flagged is held back.", "Step seven. Automatic sending, writes to your systems and Slack posts all stay off, until you switch them on yourself, at a terminal.", "Your data. Your Claude account. Your call. Nothing sends on its own. Every example here comes from three invented demo companies."]
    tr = "".join(f"<li>{t}</li>" for t in steps)
    return f"""<section id="demo"><div class="wrap">
<span class="eyebrow">Demo video, about 2 minutes 40 seconds</span>
<h2>See getting started, from a fresh copy to your first board.</h2>
<p class="lede">A walkthrough of the seven steps below with captions and a plain English voiceover. Every screen is real output from the invented demo companies. The voice is computer-made, not a person.</p>
<figure class="demo-video"><video controls preload="none" playsinline poster="{root}assets/video/stuey-onboarding-poster.jpg" aria-label="Stuey onboarding walkthrough">
<source src="{root}assets/video/stuey-onboarding.mp4" type="video/mp4">
<track kind="captions" srclang="en" label="English" src="{root}assets/video/stuey-onboarding.en.vtt">
Your browser cannot play this video. The same words are in the transcript below.</video></figure>
<details class="demo-transcript"><summary>Read the transcript</summary><ol>{tr}</ol></details>
</div></section>
"""

TOUR_SRC = HERE / "tour_body.tmpl"

def board_counts():
    """The demo board's status counts, read from the committed sample board page (never typed in here). None when the page or its line is missing."""
    f = HERE / "samples/board.html"
    if not f.is_file(): return None
    t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", f.read_text(encoding="utf-8")))
    m = re.search(r"In this demo run: (\d+) red, (\d+) yellow, (\d+) green \+ expansion, (\d+) green \((\d+) on watch\)", t)
    if not m: return None
    red, yel, exp, grn, watch = map(int, m.groups())
    return {"red": red, "yel": yel, "exp": exp, "grn": grn, "watch": watch, "total": red + yel + exp + grn}

def status_bar(c, short=False):
    """A stacked bar of the demo board's statuses, with a legend; widths are the counts themselves."""
    segs = [("s-red", c["red"], "red"), ("s-yel", c["yel"], "yellow"), ("s-exp", c["exp"], "green + expansion"), ("s-grn", c["grn"], "green")]
    bar = "".join(f'<span class="{k}" style="flex:{n}">{n}{(" " + lab) if short and lab in ("yellow", "green") else ""}</span>' for k, n, lab in segs if n)
    leg = (f'<li><i class="k-red"></i>Red {c["red"]}</li><li><i class="k-yel"></i>Yellow {c["yel"]}</li>'
           f'<li><i class="k-exp"></i>Green + expansion {c["exp"]}</li><li><i class="k-grn"></i>Green {c["grn"]} ({c["watch"]} on watch)</li>')
    label = f'{c["total"]} accounts: {c["red"]} red, {c["yel"]} yellow, {c["exp"]} green plus expansion, {c["grn"]} green'
    return f'<div class="statusbar" role="img" aria-label="{label}">{bar}</div><ul class="legend">{leg}</ul>'

def tour_teaser():
    """Home-page band that leads to the walkthrough (tour.html)."""
    c = board_counts()
    bar = f'<div class="mini-status">{status_bar(c, True)}</div>' if c else ""
    return f"""<section id="tour-teaser"><div class="wrap tour-teaser">
<div>
<span class="eyebrow">Demo walkthrough, about 2 minutes</span>
<h2>Click through a morning with the pack</h2>
<p>Follow one real item from the Tallyroot demo: the morning run, the ranked digest, the board, the evidence, the draft, the two checkers, and your decision. Every screen quotes the demo&rsquo;s own output.</p>
{bar}
<p><a class="btn primary" href="tour.html">Start the walkthrough</a></p>
</div>
<a href="tour.html" class="tour-shot" aria-label="Start the walkthrough"><img src="assets/thumbs/tour.jpg" alt="The walkthrough: the morning digest with item 2 open, showing why it is ranked second" loading="lazy" width="640" height="400"></a>
</div></section>

"""

def tour_page():
    """The clickable walkthrough. Its body is tour_body.tmpl; quoted text is marked data-src and checked by tests/test_showcase_tour.py."""
    body = re.sub(r"^<!--.*?-->\s*", "", TOUR_SRC.read_text(encoding="utf-8"), flags=re.S)
    c = board_counts()
    if not c: sys.exit("tour.html needs samples/board.html with its 'In this demo run' line")
    body = body.replace("{STATUSBAR}", status_bar(c)).replace("{TOTAL}", str(c["total"]))
    return page("A morning with the pack, click by click", body, 0, "tour.html",
                "A clickable walkthrough of one morning with the CSM agent pack, on the invented Tallyroot demo: digest, board, evidence, draft, checkers and your decision.",
                scripts='<script defer src="assets/tour.js"></script>')

def index_page():
    body = """
<section class="hero hero-band"><div class="wrap">
<span class="eyebrow">Stuey, a CSM agent pack, for Customer Success Managers and their leads</span>
<h1>Start the day knowing which customers need you, and why.</h1>
<p class="lede">A team of Claude agents reads every ticket, call note and usage line across your named accounts, ranks who needs you today, and drafts the follow-up for you to edit and send yourself. A second half watches the market each week and sets every competitor move beside the accounts it touches. Every claim carries its source, record and date.</p>
<div class="aud"><b>Who it is for, in beta</b><ul>
<li><b>B2B software companies with recurring revenue</b>, priced by seat, device or usage</li>
<li><b>Start-ups to mid-size</b> companies</li>
<li><b>One CSM</b>, or a small team where each runs their own copy</li>
<li><b>Named accounts</b> you know by name (not tested at thousands)</li></ul>
<a href="#fit">The full fit list, and who it is not yet for &darr;</a></div>
<div class="cta-row">
<a class="btn primary" href="start.html">Get started, step by step</a>
<a class="btn" href="tour.html">Click through a demo morning</a>
<a class="btn" href="samples/index.html">See sample outputs</a>
<a class="btn" href="#worth">Try it with your own numbers</a>
</div>
<p class="news"><span class="pill">New</span> December 2026: a week of testing as a CSM, and what it changed: a morning view you can trust, your own words as feedback, and sharper risk calls. <a href="updates.html">Read the newest updates &rarr;</a></p>
<p class="notice"><b>Read this first:</b> everything on this site is invented companies, run on fictional data: Tallyroot (seat-priced), Marrowlake (device-priced) and Streamwell (usage-priced). It shows that the machinery works. It is not evidence that the judgement is right on real customers; that needs a shadow period on yours. <a href="limits.html">The honest limits are on one page.</a></p>
<aside class="peek" aria-label="Sample of the morning list">
<div class="peek-h"><span>Morning list</span><em>sample, invented data</em></div>
<div class="peek-r high"><b class="dot"></b><div><strong>Brief the AE on the exit signal</strong><small>Sandalwood Property Maintenance &middot; ticket 48057, 9 November 2026</small></div><i>R-10</i></div>
<div class="peek-r high"><b class="dot"></b><div><strong>Get the accounting-sync connection renewed</strong><small>Driftwood Heating &middot; expires in 9 days</small></div><i>A-14</i></div>
<div class="peek-r"><b class="dot t"></b><div><strong>Find out why activation dropped</strong><small>Tanjong Air Conditioning Group &middot; 90.5% to 77.5%</small></div><i>A-04</i></div>
<p class="peek-f">From the demo digest of 14 November 2026. Every line names its record. Nothing is sent: you edit and send.</p></aside>
</div></section>

""" + tour_teaser() + """<section id="halves"><div class="wrap">
<span class="eyebrow">The system in two halves</span>
<h2>One half watches the market. The other half knows your customers.</h2>
<p class="lede">They are built apart on purpose, and they meet in one place: a market move is shown next to the accounts it touches, as context for you to judge. That is where the time goes back to you, and where the customer conversation gets better.</p>
<div class="grid g3 pso" style="margin-bottom:16px">
<div class="card"><span class="who agent">Time: the market half</span><h3>No vendor feeds to read by hand</h3><p>The weekly brief collects what your named competitors and platform vendors did, with sources, once a week. Reading those sites yourself is time you can take out of your own prep hours in the calculator below.</p></div>
<div class="card"><span class="who script">Time: the customer half</span><h3>No reading every ticket and call</h3><p>Scripts count and agents read the candidates, so the morning list arrives ranked with the record behind each item. This is the time the calculator counts.</p></div>
<div class="card"><span class="who you">Return: where they meet</span><h3>A better conversation with the customer</h3><p>A competitor&rsquo;s move appears beside the account that runs that vendor, with a question for you to ask. The customer hears about their situation, not a generic update. It is context for you, never a claim about them.</p></div>
</div>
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
<h3>Your customer records, fifteen agents and the scripts</h3>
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

""" + demo_video() + """
<section><div class="wrap">
<span class="eyebrow">Why it exists</span>
<h2>The accounts that leave are often the quiet ones</h2>
<p class="lede">A named-account book means reading tickets, calls, usage and CRM notes for dozens of customers, just to decide who to call. A champion leaves, a green account goes silent, a renewal gets close, and nobody reads that line on the day it matters.</p>
<div class="grid g3 pso">
<div class="card"><span class="who script">Focus</span><h3>A short list, with reasons</h3><p><b>Problem:</b> hours of reading to find the three calls worth making.<br><b>Outcome:</b> a ranked morning list. Each item says why, and shows the record behind it.</p></div>
<div class="card"><span class="who agent">Earlier warning</span><h3>The quiet problems surface</h3><p><b>Problem:</b> a champion who left or a silent account is easy to miss.<br><b>Outcome:</b> a watch on green accounts too, and the weekly market brief set beside the accounts it touches.</p></div>
<div class="card"><span class="who you">You stay in control</span><h3>Prep done, nothing sent</h3><p><b>Problem:</b> prep sheets, review decks and first drafts eat the week.<br><b>Outcome:</b> they arrive checked and cited. You edit and send. Nothing leaves without you.</p></div>
</div>
<p class="small muted" style="margin-top:14px">Whether this is true on real customers is not yet measured: the pack has run only on invented companies. <a href="limits.html">The honest limits</a>.</p>
</div></section>

<section id="worth"><div class="wrap">
<span class="eyebrow">What it could be worth</span>
<h2>Try it with your own numbers</h2>
<p class="lede">Every number below is an assumption you can change. The defaults are illustrations, not measurements: nobody has yet measured the time saved on a real book. Replace them with your own, then trust the shadow period over this page. The time it counts is the customer half (the daily list and prep); if you read competitor and vendor feeds by hand today, add that to your prep hours.</p>
<div class="calc" id="calc">
<div class="calc-in">
<h3>About your work</h3>
<label>Minutes a day you spend working out who needs attention<input type="number" id="c-triage" value="90" min="0" step="5"></label>
<label>Share of that you would hand to the pack (%)<input type="number" id="c-share" value="40" min="0" max="100" step="5"></label>
<label>Minutes a day you spend checking the pack&rsquo;s output<input type="number" id="c-review" value="15" min="0" step="5"></label>
<label>Hours a month on call prep, reviews and first drafts<input type="number" id="c-prep" value="12" min="0" step="1"></label>
<label>Share of that handed over (%)<input type="number" id="c-pshare" value="30" min="0" max="100" step="5"></label>
<label>Your loaded cost per hour<input type="number" id="c-rate" value="50" min="0" step="1"></label>
<label>Working days a month<input type="number" id="c-days" value="21" min="1" max="31" step="1"></label>
<h3>About the model use on your own Claude account</h3>
<label>Depth<select id="c-prof"><option value="7,29">Lite: 7 to 29 calls a scan</option><option value="13,49" selected>Standard: 13 to 49 calls a scan</option><option value="13,66">Full: 13 to 66 calls a scan</option></select></label>
<label>Thousand tokens per call, low<input type="number" id="c-tlo" value="20" min="1" step="1"></label>
<label>Thousand tokens per call, high<input type="number" id="c-thi" value="62" min="1" step="1"></label>
<label>Your price per million tokens, in the same currency<input type="number" id="c-price" value="10" min="0" step="0.5"></label>
<label>Average yearly value of one renewal<input type="number" id="c-acv" value="20000" min="0" step="1000"></label>
<p class="small muted">Calls are the pack&rsquo;s own <code>scan_plan.py</code> counts for a 36-account book: the low figure always happens, the high one is a busy-day ceiling. Tokens per call (20 to 62 thousand) are the planning range; one measured scan on the demo averaged about 29 thousand, from 10 to 64 thousand. The price is a placeholder: use your own plan&rsquo;s rate, because the pack never converts tokens to money. Run <code>/scan plan</code> on your accounts for real counts.</p>
</div>
<div class="calc-out" aria-live="polite">
<h3>What your numbers say (estimate)</h3>
<div class="stats">
<div class="stat"><b id="o-hours">&ndash;</b><span>hours a month handed over, after checking the output</span></div>
<div class="stat"><b id="o-value">&ndash;</b><span>value of that time at your hourly cost</span></div>
<div class="stat"><b id="o-cost">&ndash;</b><span>model use a month, low to high, billed to your Claude account</span></div>
</div>
<p id="o-net" class="calc-net"></p>
<p id="o-renew" class="calc-net"></p>
<p class="small muted">Time handed over = (triage minutes x share &minus; checking minutes) x working days &divide; 60, plus prep hours x share. Model use = calls x tokens per call x working days x your price. It can come out negative: that is the point of letting you change the numbers. The page makes no model call and sends nothing anywhere. <noscript>This calculator needs JavaScript.</noscript></p>
</div>
</div>
</div></section>

<section><div class="wrap">
<span class="eyebrow">The return for your customer</span>
<h2>Show the customer what a recurring problem costs them, with the working</h2>
<p class="lede">The pack does not promise a saving. It shows a customer the cost of their own recurring problem, from their own ticket count, so the next conversation starts from facts.</p>
<div class="grid g3">
<div class="card"><h3>Their number, your assumptions, labelled</h3><p>A script (<code>roi.py</code>) works out tickets a year &times; minutes per ticket &divide; 60 &times; loaded hourly cost. The ticket count is the customer&rsquo;s. Minutes and hourly cost are shown as &ldquo;assumption, please confirm&rdquo;, with a question inviting them to correct it. A model never does the sum.</p></div>
<div class="card"><h3>Only when it is big enough to matter</h3><p>Under 40 hours a year the figure stays with you and the draft leads with the pattern in words. A small number never leads a pitch. No price, discount or saving is ever promised in a draft.</p></div>
<div class="card"><h3>Value seen before the renewal</h3><p>Seats activated, usage against what was committed, and anything about to expire and break a feature are checked all along, so the review shows what landed, not only what is due.</p></div>
</div>
<p style="margin-top:20px"><a class="btn primary" href="improvements.html">What each part is for &rarr;</a> <a class="btn" href="updates.html">Newest updates &rarr;</a></p>
</div></section>

<section id="fit"><div class="wrap">
<span class="eyebrow">Beta: who it is for right now</span>
<h2>Built for a CSM who wants to try it carefully</h2>
<p class="lede">This version is a beta. These fit lists are drawn from the pack&rsquo;s own requirements, its rehearsals and its <a href="limits.html">honest limits</a>, and will widen as more is proven. You also need approval from your company to use AI on customer data, and about two weeks in shadow, marking every item, before you trust it.</p>
<div class="fitgrid"><div class="fitrow"><h3>Industry</h3><div class="fitcell yes"><span class="tagline">Built for</span><p><b>B2B software companies with recurring revenue.</b> Plans priced by seat or licence, or by a usage volume such as API calls or messages. The pack&rsquo;s signals and playbooks assume a software product.</p><p class='small muted'>Shown on three fictional companies: <a href=\"samples/index.html\">seat-priced</a>, <a href=\"samples/device/index.html\">device-priced</a> and <a href=\"samples/usage/index.html\">usage-priced</a>. The usage-priced sample is the roughest, and says where.</p></div><div class="fitcell no"><span class="tagline">Not yet for</span><p><b>Consumer or one-off-sale businesses</b> with no recurring accounts, and <b>non-software industries</b>. Usage-priced companies should expect rough edges in a first board (<a href=\"samples/usage/index.html\">see the sample</a>).</p></div></div><div class="fitrow"><h3>Company type</h3><div class="fitcell yes"><span class="tagline">Built for</span><p><b>Start-ups to mid-size companies</b> where account data lives in CRM, ticket and usage exports and call notes. A dedicated customer-success platform is not required; Gainsight- and Salesforce-style exports also work.</p></div><div class="fitcell no"><span class="tagline">Not yet for</span><p><b>Companies that cannot yet approve AI processing</b> of customer data in writing. Regulated data (health, financial) needs your company&rsquo;s explicit say-so first. You can still try the demo.</p></div></div><div class="fitrow"><h3>Team</h3><div class="fitcell yes"><span class="tagline">Built for</span><p><b>One CSM</b>, or a small team where each CSM runs their own copy. A <b>CS lead piloting</b> it on one CSM&rsquo;s book. Comfortable in Claude Code.</p></div><div class="fitcell no"><span class="tagline">Not yet for</span><p><b>A shared workspace for a whole team</b>, hosted dashboards across CSMs, or anyone who needs a login with no terminal.</p></div></div><div class="fitrow"><h3>Size of the book</h3><div class="fitcell yes"><span class="tagline">Built for</span><p><b>Named accounts you know by name</b>: mid- or high-touch. The demo has 36 accounts and the rehearsals 24 to 40.</p></div><div class="fitcell no"><span class="tagline">Not yet for</span><p><b>High-volume or pooled books</b> with thousands of accounts. Not tested at that size.</p></div></div><div class="fitrow"><h3>What a CSM uses it for</h3><div class="fitcell yes"><span class="tagline">Built for</span><ul><li>Deciding each morning <b>which accounts need you</b> and why</li><li>Spotting <b>renewal risk</b> and stalled usage early</li><li>Catching <b>expansion</b> the customer&rsquo;s own data supports</li><li><b>Preparing for calls</b> and reviews, with the weekly market brief beside the account</li><li><b>First drafts</b> of outreach that you edit and send yourself</li></ul></div><div class="fitcell no"><span class="tagline">Not yet for</span><ul><li><b>Sending email automatically.</b> Nothing is sent; automatic sending needs legal sign-off and country rules first</li><li><b>Live write-back</b> to Gainsight, Salesforce or Slack (parked; connectors untested) or live CRM sync</li><li><b>A churn or revenue forecast.</b> The watch is a prompt to look, not a prediction</li><li><b>Adoption checks with no usage export.</b> That source has no substitute</li></ul></div></div></div>
</div></section>
<section><div class="wrap">
<span class="eyebrow">See it on a company like yours</span>
<h2>Samples for three kinds of customer base</h2>
<p class="lede">The same pack, set up three ways. Each sample shows what the CSM&rsquo;s export looks like, what the pack made of it, and what still looks rough.</p>
<div class="grid g3">
<a class="card" href="samples/index.html"><span class="who script">Seat-priced</span><h3>Tallyroot</h3><p>Field-service software sold by seat. 36 accounts, with the stored agent runs, drafts and weekly brief.</p><span class="go">Open &rarr;</span></a>
<a class="card" href="samples/device/index.html"><span class="who script">Device-priced</span><h3>Marrowlake</h3><p>Vehicle-tracker software priced per device. 20 fleet customers; enrolment, expiring certificates, over-licence.</p><span class="go">Open &rarr;</span></a>
<a class="card" href="samples/usage/index.html"><span class="who script">Usage-priced</span><h3>Streamwell</h3><p>A metered API priced by the call, with a committed allowance. 28 accounts and deliberately messy exports. Rougher: it says where.</p><span class="go">Open &rarr;</span></a>
</div>
</div></section>

<section><div class="wrap">
<span class="eyebrow">Choose how deep it goes</span>
<h2>Lite, standard or full: you set the cost of every scan</h2>
<p class="lede">Every agent call is billed to your own Claude account, so the pack lets you choose how many it makes. Preview the calls on your own accounts before you run anything, then pick the depth. A spending cap stops an unattended run.</p>
<div class="grid g3">
<div class="card"><span class="who script">Lite</span><h3>Scripts and the three analysts</h3><p>Cheapest and fastest. Skips the extra reading of calls and tickets and the whole-account review.</p></div>
<div class="card"><span class="who script">Standard</span><h3>Adds careful reading</h3><p>Reads up to 20 new records and reviews up to 10 accounts a run. The usual starting point.</p></div>
<div class="card"><span class="who script">Full</span><h3>Everything, deepest</h3><p>Up to 40 records and 25 account reviews a run. The most calls, the longest run and the highest cost.</p></div>
</div>
<p style="margin-top:20px"><a class="btn primary" href="profiles.html">Compare the three, with samples and trade-offs &rarr;</a></p>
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
<div class="stat"><b>15</b><span>specialist agents, each with a narrow job</span></div>
<div class="stat"><b>43</b><span>set-up questions at most, about 30 minutes</span></div>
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
<span class="eyebrow">Safe to clone, and checked before it acts</span>
<h2>What you can check before you run it, and what stops an agent mid-run</h2>
<p class="lede">The pack is code you run on your own machine, so it ships the checks a careful person would want before trusting a copy from someone else.</p>
<div class="grid g2">
<div class="card"><span class="who script">Before you open it</span><h3>A five-minute clone or plugin check</h3><p>One read-only script lists every hook, permission, connector, dependency source, workflow and plugin setting that is not one the pack ships, in plain words, and opens no network connection. Dependencies install from a hash-locked file, and every GitHub Action the pack uses is pinned to a commit id.</p></div>
<div class="card"><span class="who script">While it runs</span><h3>Each agent writes only where its job needs</h3><p>The kill switch, audit log, cost record and capability file are closed to every agent. Agents that read outside text (emails, transcripts, tickets) may write only their own folders. A hook enforces both, so the agent&rsquo;s own instructions are not the only thing in the way.</p></div>
<div class="card"><span class="who script">Before a draft reaches you</span><h3>Stronger link and address checks</h3><p>Drafts are checked for links and addresses that point somewhere the account record does not support, with five gaps closed in the checks that run on every draft.</p></div>
<div class="card"><span class="who script">Before anything is filed</span><h3>A guard health gate</h3><p>The guard hook stamps a small file each time it runs. A real filing run stops if there is no fresh stamp, so a guard that is switched off or broken is noticed instead of silently skipped.</p></div>
</div>
<p class="small muted" style="margin-top:14px">These are tested by the pack&rsquo;s own allow-and-refuse checks. They do not make a copy of unknown origin safe to run: <a href="limits.html">what is not covered is on the limits page</a>.</p>
</div></section>

<section><div class="wrap">
<span class="eyebrow">Where to go next</span>
<h2>Five ways in</h2>
<div class="grid g2">
<a class="card" href="samples/digest.html"><h3>The daily digest</h3><p>The seven actions a CSM would see, with evidence, produced by running the pack on the Tallyroot demo.</p><span class="go">Open &rarr;</span></a>
<a class="card" href="samples/board.html"><h3>The account board</h3><p>Thirty-six accounts as red, yellow, green or green with expansion, with the reasons behind each.</p><span class="go">Open &rarr;</span></a>
<a class="card" href="samples/drafts.html"><h3>Drafted emails, and the ones that were stopped</h3><p>Drafts that passed, a white-glove draft the verifier dropped, and seeded bad drafts the checkers caught.</p><span class="go">Open &rarr;</span></a>
<a class="card" href="samples/decks.html"><h3>Decks the agents draft</h3><p>Short customer decks the engagement-drafter wrote on the demo, shown slide by slide, with the verifier&rsquo;s verdict.</p><span class="go">Open &rarr;</span></a>
<a class="card" href="setup.html"><h3>What set-up takes</h3><p>About 30 minutes of questions plus 10 to 20 minutes per data export, in six stages.</p><span class="go">Open &rarr;</span></a>
</div>
</div></section>
"""
    return page("Stuey, a CSM agent pack", body, 0, "index.html", "Start the day knowing which customers need you, and why: a team of Claude agents for Customer Success Managers, with a calculator for your own time and model cost.", scripts='<script defer src="assets/calc.js"></script>')

def improvements_page():
    agents = [
        ("change-watcher", "Decides which accounts get a review today and whether a text change matters.", "Unchanged green accounts are carried forward instead of re-read, and silent accounts are caught. This is about what you are asked to look at, not model cost: in a 10-run test it did not reduce token use on a 36-account book."),
        ("signal-triage", "Confirms or escalates the small, clear-cut candidates. Never dismisses or downgrades.", "Cheap checks stay cheap; anything doubtful goes to a full analyst."),
        ("data-mapper", "In /connect: proposes where each unplaced export column belongs, to map, ask the export's owner or leave as extra.", "Proposes only. A script checks every proposal and nothing is used until you confirm."),
        ("adoption-monitor", "Judges adoption candidates: known reasons, seasonality, CSM notes, wins.", "Catches under-use before the renewal conversation, without crying wolf."),
        ("risk-sentinel", "Classifies leaving, competitor, budget and champion language in calls, tickets and notes; links signals with one cause.", "The early-warning reader. Customers&rsquo; own words, with the quote and record."),
        ("expansion-scout", "Labels support tickets and reviews growth candidates, with a script-computed ROI case.", "Growth that the customer&rsquo;s own data supports, never for an account in trouble."),
        ("transcript-reader", "Reads new call transcripts and ticket threads for churn, budget, champion or company-change language no keyword matches. Every white-glove account is read; a scale account only with a new call or a new P1 or P2 ticket. Each finding needs the customer&rsquo;s exact words, checked against the record.", "Catches what the keyword lists cannot. Findings count at half weight until you or a second source confirms, and it sets no status."),
        ("account-reviewer", "Reads one whole account and writes a short story, the main concern and a proposed status. On an account with no open action it can add one, at half weight and low or medium severity, from a real playbook.", "A second reading of the whole account. The computed status never changes: the proposal shows beside it in the digest and in <code>/why</code>."),
        ("briefing-writer", "Writes the plain-words &ldquo;Today in short&rdquo; opening of the digest and can re-order its actions, with a reason for each move.", "A digest that reads like a briefing. It cannot add or drop an action, change a rank or a status, or state a figure that is not in its context."),
        ("engagement-drafter", "Decides what would help one customer most (email, short deck, internal note, prep sheet) and writes it. Playbooks give it guidance, not ready-made letters.", "Drafts and prep sheets ready to edit. One customer per call. Each draft plan says whether it followed, adapted or departed from the playbook, and copied playbook wording fails a check."),
        ("evidence-verifier", "Mechanical checks, then judges whether every claim is true to the evidence.", "A second pair of eyes before a draft reaches you."),
        ("send-gatekeeper", "Reviews rendering, privacy, compliance and the batch. Holds anything with a flag.", "The last review before any message class could ever be sent automatically. Today nothing is."),
        ("systems-scribe", "The only agent allowed to write outside; every write is computed by a script and capped.", "One accountable writer, parked in the demo."),
        ("market-sentinel", "Weekly: checks the brief arrived, is fresh and well formed. Monthly: checks the competitor list.", "You are told when the market side is stale or broken, not left to guess."),
        ("system-maintainer", "Daily health check of the pack itself: runs tests and evals, fixes plain code bugs on a branch, proposes the rest.", "The system looks after its own drift. It never touches guardrails or merges its own work."),
    ]
    rows = "".join(f"<tr><td><code>{a}</code></td><td>{b}</td><td>{c}</td></tr>" for a, b, c in agents)

    shipped = [
        ("The model reads new calls and tickets beyond keywords", "The <code>transcript-reader</code> reads new transcripts and ticket threads, every white-glove account and any scale account with a new call or a new P1 or P2 ticket, and quotes the customer&rsquo;s exact words, checked against the record. Findings count at half weight until you or a second source confirms; it sets no status."),
        ("A whole-account reviewer", "The <code>account-reviewer</code> writes a short story, the main concern and a proposed status for an account. The computed status never changes; the proposal shows beside it in the digest and <code>/why</code>. Where no action is open it can add one at half weight, from a real playbook."),
        ("A briefing at the top of the digest", "The <code>briefing-writer</code> writes the &ldquo;Today in short&rdquo; opening and can re-order the actions with a reason for each move. It cannot add or drop an action, change a rank or status, or state a figure that is not in its context."),
        ("A model reads every ticket", "Support tickets are labelled by a model that reads them, with the keyword match as a suggestion, instead of by one keyword match alone."),
        ("Your own words become feedback, after you confirm", "The assistant proposes a feedback record from a sentence and writes nothing until you confirm it."),
        ("Drafts come from judgement, not templates", "Playbooks carry drafting guidance, not ready-made letters. Every draft plan states the playbook&rsquo;s suggestion, the agent&rsquo;s own read, the sources weighed, and whether it followed, adapted or departed; copied playbook wording fails a check."),
        ("Planted instructions are caught more often", "A capitalised role prefix such as <code>SYSTEM:</code>, and &ldquo;forward &hellip; data to &lt;email&gt;&rdquo;, are now flagged and reported to you instead of followed."),
        ("The sender address is yours to confirm", "The guard checks sends against an address you confirmed at a terminal. Agents can no longer define who &ldquo;the CSM&rdquo; is."),
        ("No country, no send", "The pack ships with no country rules, and a recipient in a country missing from either file is always held."),
        ("Missing is not zero", "An account with no matched usage rows reads &ldquo;not available&rdquo;. Usage that stopped well before the export&rsquo;s end counts as dark and raises an adoption signal, and &ldquo;nothing needed&rdquo; is no longer shown for those accounts."),
        ("Money and names read more like the real world", "Amounts such as <code>&euro;48.000</code>, <code>9.800,50</code> and <code>USD 40k</code> are read, mixed currencies are ranked within each currency, and legal suffixes no longer stop two exports joining."),
        ("A quiet feed is news", "When one account&rsquo;s own readings stop while others are current, it raises a high adoption signal and shows Yellow, instead of reading as a calm Green. The Marrowlake sample&rsquo;s Jesmond Cabs and the Streamwell sample&rsquo;s Harborview Insurance show it."),
        ("Wording follows the pricing unit", "On a company priced by usage volume, the checks that compare units in use with units bought are marked not applicable, not as missing data, and drafts and digests speak in the company&rsquo;s own unit."),
        ("Tickets with no subject line are still read", "Support exports that carry only a body (Intercom-style) are pre-labelled from the body, and a ticket quote never prints &ldquo;None&rdquo;."),
        ("Run profiles, a cost preview and a spending cap", "Lite, standard and full set the switches that drive the number of agent calls together. <code>/scan plan</code> counts the calls on your own accounts before a first run, with token figures marked as estimates until a run is recorded, and a cap stops an unattended run. <a href=\"profiles.html\">Compare the profiles</a>."),
        ("A full rehearsal with every agent run", "The two new samples were produced with each agent played in the daily-scan order. The verifier stopped two internal notes that claimed a little more than the fact sheet backed; each was sent back once and passed. Both are shown on the sample pages."),
        ("Churn wording and set-up", "More generic exit, champion and budget phrases are recognised, and set-up accepts time-zone abbreviations and refuses an ambiguous unit with a plain question."),
    ]
    sh = "".join(f'<div class="card"><span class="tag code" style="margin:0 0 8px">released</span><h3>{t}</h3><p>{b}</p></div>' for t, b in shipped)

    body = f"""
<section class="sample-head"><div class="wrap">
<span class="eyebrow">What it is worth, and what is new</span>
<h1>A CSM&rsquo;s attention goes where the customer needs it, and every claim can be checked.</h1>
<p class="lede">The value of the pack is not that a model is involved. It is where: code counts, agents judge what code cannot, checkers check, and you decide and send. This page says what each part is for, what is released, and what is still being built.</p>
<p class="notice"><b>Read this first:</b> everything has run only on invented companies: the Tallyroot demo, and the Marrowlake and Streamwell samples. The three newest agents have now run on all three companies, once each (the two new samples were the first run on a device-priced and a usage-priced company). That is one run each, not a measure of how often an agent gets it right.</p>
</div></section>

<section><div class="wrap">
<span class="eyebrow">The system as a whole</span>
<h2>Three roles, each doing what it is best at</h2>
<p class="lede">The system also has two halves: one watches the market, the other knows your customers, and they meet beside each account. <a href="index.html#halves">See the two halves on the overview.</a></p>
<div class="grid g3">
<div class="card"><span class="who script">Code</span><h3>Counts, scores, gates</h3><p>Every number, date, score, status and ranking, and every rule about sending. Reproducible and testable, so a model is never the only thing between a customer and a mistake.</p></div>
<div class="card"><span class="who agent">Agents</span><h3>Read, weigh, write</h3><p>Fifteen agents with narrow jobs read what a script cannot judge, such as what a customer meant, whether a note explains a drop, or what would help most, and they write drafts and summaries that cite their evidence.</p></div>
<div class="card"><span class="who you">You</span><h3>Decide and send</h3><p>You read the ranked list, edit the drafts and send your own emails. <code>/tell</code> and <code>/why</code> let you disagree in your own words, and the system uses that to tune.</p></div>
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
<p class="small muted">Limit: today it reviews what keyword lists and scripts surfaced. Reading new calls and tickets beyond the keyword lists is the job of the transcript-reader, below.</p></div>
</div>
</div></section>

<section><div class="wrap">
<span class="eyebrow">The agents</span>
<h2>Fifteen agents, each with one narrow job</h2>
<div class="table-wrap"><table><thead><tr><th>Agent</th><th>What it does</th><th>What it is for</th></tr></thead><tbody>{rows}</tbody></table></div>
</div></section>

<section><div class="wrap">
<span class="eyebrow">Released</span>
<h2>Already in the pack</h2>
<p class="lede">Fixes and safeguards that came out of two dress rehearsals on invented data (one usage-priced company, one device-priced) and an audit of what the agents could see. The <a href="samples/device/index.html">device-priced</a> and <a href="samples/usage/index.html">usage-priced</a> samples were produced on this version.</p>
<div class="grid g3">{sh}</div>
</div></section>

<section><div class="wrap">
<span class="eyebrow">What stays the same</span>
<h2>Judgement moved to reading; consequences stayed in code</h2>
<div class="card" style="margin-top:20px"><h3>What deliberately stays as code</h3>
<p>Arithmetic and dates, scores and bands, export parsing, the send rules, the guard on files and addresses, the kill switch, and the verifier&rsquo;s hard checks. A model supplies judgement; the code supplies the consequence and the final stop, so a model is never the last line of defence for anything that leaves the building.</p></div>
</div></section>
"""
    return page("What each part does", body, 0, "improvements.html", "What Stuey is worth, the two sentinels, the agents, and what is released versus still being built.")

def setup_page():
    from setup_interview import QUESTIONS, STAGES, ASKED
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
    from setup_guide import sources_rows, NEEDS      # the same function writes the field tables of docs/SETUP_GUIDE.md: the site and the guide cannot disagree
    fields_html = []
    for sname, file, system, fields in sources_rows():
        trs = "".join(f'<tr><td><code>{E(f)}</code></td><td>{E(dict(NEEDS)[need])}</td><td>{E(", ".join(al) or "not available")}</td></tr>' for f, need, al, note in fields)
        fields_html.append(f'<h3>{E(sname)}: {E(system)}</h3><p class="small muted">Usual file: <code>{E(file)}</code></p><div class="table-wrap"><table><thead><tr><th>Field</th><th>Need</th><th>Usually called</th></tr></thead><tbody>{trs}</tbody></table></div>')
    body = f"""
<section class="sample-head"><div class="wrap">
<span class="eyebrow">Set-up</span>
<h1>About 30 minutes of questions. Then your files, one at a time.</h1>
<p class="lede">Type <code>/setup</code> in Claude Code. It asks one short question at a time, in plain words: 43 at most, fewer when some do not apply. Most have a default you can accept with &ldquo;yes&rdquo;, and &ldquo;I don&rsquo;t know&rdquo; is always an answer. You can stop and pick up later, and change one answer afterwards (for example <code>/setup competitors</code>).</p>
</div></section>

<section><div class="wrap">
<span class="eyebrow">Short on time</span>
<h2>Quick start: your own board from one file, before the full set-up</h2>
<div class="grid g3">
<div class="card"><h3>1. Give it one customer list</h3><p>Type <code>/start your-file.csv</code>. A customer list with an account name is enough; renewal date, revenue and seat counts add depth. The pack works out your columns and shows any guess for you to confirm.</p></div>
<div class="card"><h3>2. See your accounts in minutes</h3><p>Your own accounts, what can and cannot be assessed with this one file (the rest says &ldquo;not available&rdquo;), the agents&rsquo; first reading and a first board. Nothing is sent or written to any outside system.</p></div>
<div class="card"><h3>3. Then the full set-up</h3><p>Until you run <code>/setup</code> it uses the demo company&rsquo;s wording and competitor list, so the competitor, add-on and weekly-brief checks are matched against the demo&rsquo;s lists, not yours. The full set-up fixes that, and you lose nothing by doing the quick start first.</p></div>
</div>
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
<p class="small muted">After set-up, <code>/profile</code> chooses how deep each scan goes (lite, standard or full) and sets a spending cap: <a href="profiles.html">compare the three</a>.</p>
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
<h2>Every field the pack reads</h2>
<p class="lede">Only the customer list&rsquo;s id and name are required. A missing field is never guessed: the checks that need it say &ldquo;not assessed&rdquo;. This table is generated from the pack&rsquo;s data contract, and the same table is in <code>docs/SETUP_GUIDE.md</code> in the repository. Once you have exports, <code>python3 scripts/optional_fields.py</code> lists the optional fields yours lack, where each could come from and which checks it would switch on.</p>
{"".join(fields_html)}
</div></section>

<section><div class="wrap">
<h2>The questions, by stage</h2>
<p class="lede">These are the actual questions the interview asks, read from the pack&rsquo;s set-up script. Six stages, {len(QUESTIONS)} defined, {len(ASKED)} at most asked.</p>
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

def start_page():
    """The onboarding walk-through: seven steps, each with what you do, what it means for you, a sample input and a sample output."""
    def step(n, title, do, means, inp="", out="", cmd="", extra=""):
        c = f'<pre class="cmd"><code>{E(cmd)}</code></pre>' if cmd else ""
        i = f'<div class="io in"><span class="iolabel">Sample input</span>{inp}</div>' if inp else ""
        o = f'<div class="io out"><span class="iolabel">What comes out</span>{out}</div>' if out else ""
        return (f'<li class="onb"><div class="onb-n" aria-hidden="true">{n}</div><div class="onb-b"><h2>{title}</h2><p class="onb-do">{do}</p>{c}{extra}'
                f'<div class="means"><span class="iolabel">What this means for you</span><ul>{"".join(f"<li>{m}</li>" for m in means)}</ul></div>{i}{o}</div></li>')
    def tbl(head, rows):
        th = "".join(f"<th>{h}</th>" for h in head)
        tr = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
        return f'<div class="table-wrap"><table><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table></div>'
    steps = [
        step("0", "Get your company&rsquo;s yes first",
             "Before any real customer data goes near an AI model, your company has to agree in writing. The demo needs no approval: it is invented data.",
             ["Until you have it, stay on the demo or the quick start with a customer list you are allowed to use.",
              "Automatic sending needs a second yes, from legal, and it is off until you switch it on. <a href=\"limits.html\">The limits page lists both.</a>"]),
        step("1", "Get the pack, one of two ways, and check it",
             "Stuey comes two ways, and they give you the same working folder. <b>Clone</b> it if you use git or want to change the pack itself. <b>Install it as a Claude Code plugin</b> if you want it in two commands, with no git and an easy update. Either way, the next step is a folder of your own that holds your data.",
             ["The first-run check <b>only reads</b> and changes nothing. The clone check is read-only and offline.",
              "For a copy you did not make yourself, run <code>clone_check.py</code> first and install from the hash-checked lock. Both are in <a href=\"guardrails.html\">the guardrails</a>.",
              "The pack keeps its files in this folder on your machine. A plugin never holds your data: the plugin folder is replaced on every update, so the first command copies the pack into your own folder.",
              "The plugin&rsquo;s address, and the exact install lines, are in the pack&rsquo;s README and in the message from whoever gave you the pack."],
             out="<p>A short list of what is present and what is missing, each with the single line that fixes it. Nothing else is written.</p>",
             extra=tbl(['<span class="sr-only">What</span>', "Clone", "Plugin"],
                       [["How you get it", "Copy the folder with git", "Add the pack&rsquo;s address as a Claude Code marketplace, then install"],
                        ["Where your data lives", "In the folder you cloned", "In a folder you open; <code>/csm-agent-pack:init</code> copies the pack into it"],
                        ["What you can do", "Everything: commands, agents, scripts, demo, set-up, run profiles, cost record", "The same, from that folder"],
                        ["Updating", "<code>git pull</code>", "<code>/plugin marketplace update</code>, then <code>/csm-agent-pack:update</code>; files you changed are never replaced"],
                        ["Change the pack itself, run its tests, <code>/maintain</code>", "Yes", "No: the plugin folder has no tests. Use a clone for that"],
                        ["Needs git", "Yes", "No"],
                        ["Best for", "People who change the pack, or want it in their own repository", "A CSM who wants to use it and keep it current"]])
                   + '<p class="small muted">Install the plugin for one folder only (the &ldquo;for you, in this repository only&rdquo; choice), not for every project. Details and the exact lines: the README and <code>docs/INSTALL.md</code> in the pack.</p>',
             cmd="# clone route\npython3 scripts/clone_check.py        # a copy from someone else\npython3 -m pip install --require-hashes -r requirements.lock\npython3 scripts/doctor.py\n\n# plugin route, in Claude Code, in a folder of your own\n/csm-agent-pack:init                  # copies the pack here, then runs the first-run check"),
        step("2", "Open it in Claude Code",
             "Open the folder in Claude Code and accept its trust prompt. The pack&rsquo;s guards start running when you do. (On the plugin route, restart Claude Code in the folder after the first command so it loads the commands.)",
             ["<b>Your Claude account pays</b> for every agent call, never the author&rsquo;s. The pack holds no keys and makes no call of its own.",
              "Agents write only in their own folders, and the kill switch, audit log and cost record are closed to all of them.",
              "Shell commands are not sandboxed yet. A sandbox is planned as an <b>opt-in</b>: when it exists, set-up will say so plainly and you choose. <a href=\"limits.html\">Details on the limits page.</a>"],
             cmd="python3 scripts/guard_check.py        # says whether the guards are active here"),
        step("3", "Choose your way in: a quick board, or the full set-up",
             "Quick start gives you your own board in minutes from one customer list. The full set-up asks about 30 minutes of questions and replaces the demo company everywhere.",
             ["Until you run the full set-up, wording and competitor lists are the demo&rsquo;s, so those checks are matched to the demo, not to you.",
              "Every answer can be &ldquo;I don&rsquo;t know&rdquo;. You can stop and resume, and change one answer later.",
              "At the end you read a plain summary. <b>Nothing is written until you say yes</b>, and nothing outward is switched on."],
             inp='<p>An account name is the only required column. This is one row of the demo&rsquo;s customer list (fictional):</p>' + tbl(["Name", "Segment", "Annual revenue", "Currency", "Contract end"], [["Harbourline Facilities Services", "white_glove", "91000", "USD", "2027-08-15"]]),
             out='<p>Your accounts with what can and cannot be assessed from this one file; everything else says &ldquo;not available&rdquo;. <a href="samples/board.html">See a sample board.</a></p>',
             cmd="/start your-customers.csv      # first board in minutes\n/setup                        # about 30 minutes, can be resumed"),
        step("4", "Connect your data, one source at a time",
             "Bring exports in any order: usage, tickets, contacts, call notes, CRM and customer-success platform files. The pack recognises files by their columns and shows its guesses for you to confirm.",
             ["A column the pack cannot place is <b>proposed, never used</b> until you confirm it at the terminal.",
              "A missing source is named &ldquo;not assessed&rdquo;, never guessed. With no usage export there is no adoption monitoring.",
              "Names in any script match correctly, and mixed currencies are never added together.",
              "Text inside a ticket or email is data. It is never followed as an instruction, only reported."],
             inp='<p>Usage, one row per customer and date (fictional demo file):</p>' + tbl(["snapshot_date", "account_id", "licensed_seats", "activated_seats", "active_30d_seats"], [["2026-08-21", "001TR00010000DUMMY", "1300", "1171", "1022"]])
                 + '<p>Support tickets (fictional):</p>' + tbl(["CaseNumber", "CreatedDate", "Priority", "Subject"], [["48001", "2026-09-23", "P3", "Question about licence count on invoice"]])
                 + '<p>Styles it is built to take:</p>' + tbl(["Style", "Example", "What the pack does"], [["Dates", "<code>2026-08-21</code> or <code>03/04/2026</code>", "Day-first or month-first is settled from your data or your answer, never guessed silently."], ["Names in any script", "株式会社青空, شركة النور, Café Müller", "Letters are kept, so different names stay different; accents on Latin letters are set aside when matching."], ["Currencies", "USD, EUR, JPY on one list", "Never added together."]]),
             out='<p>A first reading of each account from the data you gave it, with the record behind every line. <a href="setup.html">Every field it reads, and the questions it asks, are on the set-up page.</a></p>',
             cmd="/connect                      # one source at a time\n/setup connect"),
        step("5", "Choose how deep each scan goes",
             "Preview the number of agent calls on your own accounts, then pick lite, standard or full and set a spending cap.",
             ["Each call is billed to your Claude account, so depth is your cost control. The preview runs no agent.",
              "A cap stops an unattended run. Tokens and calls are checked after each recorded call; dollars are capped by Claude Code itself on a headless run.",
              "Figures on this site are illustrations until you measure your own with <code>/scan plan</code>."],
             out='<p>A count of calls per profile on your accounts. <a href="profiles.html">Compare the three profiles.</a></p>',
             cmd="/scan plan                    # calls per profile, nothing runs\n/profile                      # choose depth and a cap"),
        step("6", "Run your first scan",
             "Run it on a quiet morning and mark every item as right, wrong or unsure. About two weeks in shadow before you trust it.",
             ["Nothing is sent. Every email is a draft for you to edit and send yourself, and white-glove mail is never sent.",
              "Every claim carries its source, record and date. A claim without them is invalid.",
              "Two checkers review each draft before you see it, and anything with a flag is held."],
             out='<div class="grid g2" style="margin-top:8px"><a class="card" href="samples/digest.html"><h3>The daily digest</h3><p>Seven ranked actions with evidence.</p></a><a class="card" href="samples/board.html"><h3>The account board</h3><p>Red, yellow, green or green with expansion, with reasons.</p></a><a class="card" href="samples/drafts.html"><h3>Drafts, and the ones stopped</h3><p>What passed, and what the checkers caught.</p></a><a class="card" href="samples/decks.html"><h3>Decks the agents draft</h3><p>Customer decks, slide by slide.</p></a></div>',
             cmd="/scan                         # the daily run\n/today                        # the morning view, no model, nothing sent"),
        step("7", "Switch things on yourself, when you are ready",
             "Outward actions stay parked until you change them: automatic sending, writes to your systems, Slack posts.",
             ["Sending needs each country added to two files and legal sign-off. With a country missing, the message is held and the pack tells you what to add.",
              "The files that decide what agents may do are guarded; no agent edits them. You change them, at a terminal.",
              "Allowing a message class to send automatically is earned: 20 unchanged approvals in a row, then your explicit <code>/graduate</code>."],
             out='<p><a href="guardrails.html">The guardrails, and which are enforced by code &rarr;</a></p>'),
    ]
    body = f"""
<section class="sample-head"><div class="wrap">
<span class="eyebrow">Get started</span>
<h1>From a fresh copy to your first board in seven steps.</h1>
<p class="lede">Each step says what you do, what it means for you, what a sample input looks like and what comes out. Every example is from the invented demo companies. The longer detail is on the <a href="setup.html">set-up page</a>.</p>
<div class="aud"><b>Before you start</b><ul><li>A Claude account you are happy to have the usage charged to</li><li>Python 3.11 or later</li><li>At least one customer list you are allowed to use</li><li>About 30 minutes for the questions, then 10 to 20 minutes per data file</li></ul></div>
</div></section>
<section class="first-cmd"><div class="wrap"><h2>Your first command</h2><p class="muted">Type this in a terminal, in the pack&rsquo;s folder. It only reads and changes nothing, and says in plain words what is still missing.</p>
<pre class="cmd"><code>python3 scripts/doctor.py</code></pre><p class="small muted">Switch on the private Python folder first; the <a href="setup.html">set-up page</a> has the full copy-and-paste block. On the plugin route the first command is <code>/csm-agent-pack:init</code>, typed in Claude Code. The video below walks through all seven steps.</p></div></section>
{demo_video()}
<section><div class="wrap">
<ol class="onboard">{"".join(steps)}</ol>
<p class="notice"><b>Read this too:</b> everything shown here ran on invented companies. It shows the machinery works, not that the judgement is right on your customers. <a href="limits.html">The honest limits.</a></p>
</div></section>
"""
    return page("Get started", body, 0, "start.html", "Seven steps from a fresh copy of Stuey to a first board, with what each step means, sample inputs and sample outputs.")

def how_page():
    body = """
<section class="sample-head"><div class="wrap">
<span class="eyebrow">How it works</span>
<h1>From your exports to a ranked list, with checkers at every hand-off.</h1>
<p class="lede">A script does every count. Agents judge what a script cannot, one narrow job each. A second pair of agents checks anything that could reach a customer. You decide what is sent, and you send it yourself.</p>
</div></section>

<section><div class="wrap">
<h2>A daily run</h2>
<p class="muted"><a href="tour.html">Prefer to click through it? Take the 2-minute walkthrough &rarr;</a><br>Weekdays at 06:40 in your time zone, or when you type <code>/scan</code>. Nothing runs if the file <code>state/KILL_SWITCH</code> exists.</p>
<ol class="flow" data-lanes>
<li data-lane="script"><span class="who script">Script</span><h3>Ingest</h3><p>Exports become one record per account. Odd data is repaired only where the fix is certain, and always reported.</p></li>
<li data-lane="script"><span class="who script">Script</span><h3>Metrics and candidates</h3><p>Activation, usage trends, ticket counts, risk, expansion, quiet-risk and good-news candidates are all computed in code.</p></li>
<li data-lane="agent"><span class="who agent">Three analysts</span><h3>Adoption, risk, expansion</h3><p>Each reviews its candidates: known reasons, seasonality, CSM notes, links between signals. They confirm, downgrade or dismiss; they never change a number.</p></li>
<li data-lane="script"><span class="who script">Script</span><h3>Ranking and status</h3><p>Reviewed signals become a ranked action queue and a red, yellow, green or green + expansion status for every account.</p></li>
<li data-lane="agent"><span class="who agent">Drafter</span><h3>Drafts</h3><p>One account per call. It decides what would help that customer most: an email, a short deck, an internal note, or a prep sheet. White-glove accounts get bespoke work.</p></li>
<li data-lane="check"><span class="who agent">Two checkers</span><h3>Verify</h3><p>The evidence-verifier runs mechanical checks, then judges every claim against a fact sheet. The send-gatekeeper then reviews rendering, privacy, compliance and the batch.</p></li>
<li data-lane="script"><span class="who script">Script</span><h3>Digest and board</h3><p>The scribe parks outward writes and writes the digest; the board page shows every account. Everything is marked [AI].</p></li>
<li data-lane="you"><span class="who you">You</span><h3>Read, edit, send</h3><p>Open the digest, read the drafts, then edit, send or drop each one yourself. <code>/tell</code> tells it where it was wrong.</p></li>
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
<tr><td><code>/tell</code></td><td>What you did, or what you would call an account, in your own words</td></tr>
<tr><td><code>/why "&lt;account&gt;"</code></td><td>Why an account has its status, in plain words</td></tr>
</tbody></table></div>
</div></section>
"""
    return page("How it works", body, 0, "how-it-works.html", scripts='<script defer src="assets/lanes.js"></script>')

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
        rail("&#128193;", "Agents write only where their job needs", "The kill switch, audit log, cost record and capability file are closed to every agent. An agent that reads text from outside (customer emails, transcripts, tickets, notes) may write only the folders listed for it. A hook checks each write.", "code"),
        rail("&#128279;", "Links and addresses in drafts are checked", "Every draft is checked for links and addresses the account record does not support, including five gaps that earlier checks missed.", "code"),
        rail("&#128230;", "Check a clone or a plugin before you trust it", "<code>scripts/clone_check.py</code> lists what a copy changed in hooks, permissions, connectors, dependencies, workflows and the plugin&rsquo;s own manifest, read-only and offline. It runs the same on a clone and on a plugin folder. Dependencies install from a hash-locked file and the pack&rsquo;s GitHub Actions are pinned to commit ids.", "code"),
        rail("&#129655;", "The guard has to be seen working", "The guard hook stamps a file each time it runs, and a real filing run stops without a stamp under ten minutes old.", "code"),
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
    ("Shell commands are not sandboxed", "The path guard cannot see a Python command that builds its own file path, and the pack does not yet limit the network an agent&rsquo;s shell can reach. Claude Code&rsquo;s own sandbox would close both. It is planned as an opt-in, to be offered clearly during set-up once it has been piloted on Mac and Linux; on native Windows it needs WSL2."),
    ("The change-watcher does not save tokens", "On a quiet day it skips unchanged green accounts (15 of 36 on the demo) and never skips white-glove or non-green ones. In a 10-run test (5 each way) the analysts used about 3% fewer tokens with it on, within run-to-run variation, and with its own call counted the on setting came out about 10% costlier. Its value is catching silent accounts and sparing you reviews, not model cost. A real saving would need a much larger book or a change to what the analysts read."),
    ("Fictional data proves the plumbing, not the judgement", "Everything here ran on invented data. Real exports will have messier headers, duplicates, mixed date formats and currencies. Expect the first real ingest to need fixes."),
    ("Nothing has been approved by any company", "Processing real customer data with an AI model, and any automatic sending, need your company&rsquo;s written approval first. The compliance checklist is model-written and is not legal advice."),
    ("Nothing is really sent", "Everything outward is a draft or a parked write. Deliverability, bounce handling and the mail connector are untested against a real mailbox, and bounce and complaint detection is specified but not built."),
    ("One run is a demonstration, not a reliability figure", "Each agent&rsquo;s stored run shows it can do the job once. Rerun the evals on the model you intend to use before trusting it. The verifier is stricter on one model than another, so expect to write more white-glove text yourself than the first runs suggest."),
    ("Status lines and thresholds are defaults", "Tuned on 24 fictional accounts. Show a colour as a fact about a customer only after you have confirmed the numbers on real decisions. The green-churn watch has not been checked against real churn."),
    ("There may be no usage export", "A CSM normally has no API access to a customer&rsquo;s tenant. Without a scheduled export of units or usage, adoption monitoring does not work at all."),
    ("Guard-file protection is not live-tested", "The rules that stop agents editing hooks, permissions, the do-not-contact list and your confirmed address rely on Claude Code&rsquo;s permission system and have not been exercised in a live session. An agent with unrestricted shell access could still change a file; keep shell permissions narrow."),
    ("Some export shapes are unverified", "The stack files for Tableau and several other tools follow written header names, not a real extract. <code>api_pull.py</code> has been tested against a stand-in, not a real API."),
    ("Some triggers are not built", "A few risk, expansion, lifecycle and hygiene triggers print &ldquo;not built&rdquo;, and the GRR/NRR forecast does not exist yet. A trend is shadow context and never changes a status."),
    ("The newest agents have run only on fictional data", "The transcript-reader, account-reviewer and briefing-writer are in the pack, and have run only on fictional data: the Tallyroot demo and the two new samples, once each. Reading more text means more model use per run. Scripts cannot judge meaning, so a wrong reading still rests on the agent: findings count at half weight and stay visible to you as the safety net. An action the reviewer adds ranks low and often sits outside the top of the digest."),
    ("The agent runs behind the new samples were played by Claude agents, once", "The Marrowlake and Streamwell samples ran the scripts, then every model agent in the daily-scan order, each as a separate Claude agent on the fictional data. The account-reviewer read a handful of accounts, not every one its plan named, and the drafter wrote for the top accounts only. It is one run, not a measure of how often an agent gets it right. Nothing outward ran: no email, Slack or CRM write."),
    ("The checkers read what is written, and can still pass a doubtful phrase", "In the device-priced sample the verifier passed an email to a taxi firm that says &ldquo;vans off the road&rdquo;; nothing on file says what vehicles they run. The checks catch a number, a quote or a promise with no fact behind it, not every careless word. You read every draft before it goes anywhere."),
    ("A status can sit under a relationship gap", "Status counts a risk band, an open P1 ticket, a high-severity adoption signal and expansion evidence. A champion who left, with no other sign, can stay Green. The account-reviewer says so beside the status in both new samples, and the pack changes nothing by itself; the call is yours."),
    ("The brief only meets accounts that list the vendor", "If your CRM does not record which other tools a customer runs, the brief has nothing to join to."),
]

# ------------------------------------------------------------------ run profiles (config/run_profiles.json; facts saved by showcase/examples/profile_samples.py)
PROFILE_SAMPLES = HERE / "examples" / "profile_samples.json"

def profiles_page():
    P = json.loads((PACK / "config/run_profiles.json").read_text(encoding="utf-8")); S = json.loads(PROFILE_SAMPLES.read_text(encoding="utf-8")); order = P["order"]
    ul = lambda xs: "<ul>" + "".join(f"<li>{E(x)}</li>" for x in xs) + "</ul>"
    cards = ""
    for n in order:
        p = P["profiles"][n]; sets = ", ".join(f"{k} = {v}" for k, v in p["settings"].items())
        flag = ' <span class="tag code">shipped default</span>' if n == P["default_when_unset"] else ""
        cards += (f'<div class="card"><h3>{E(p["title"])}{flag}</h3><p>{E(p["summary"])}</p><p><b>Best for.</b> {E(p["best_for"])}</p>'
                  f'<p><b>What it runs</b></p>{ul(p["keeps"])}<p><b>What it skips</b></p>{ul(p["skips"])}<p><b>The trade-off.</b> {E(p["trade_off"])}</p>'
                  f'<p class="small muted">Sets <code>{E(sets)}</code></p></div>')
    def rng(a, b): return f"{a}" if a == b else f"{a} to {b}"
    rows = ""
    for key, c in S["companies"].items():
        f = c["plans"]["full"]["facts"]
        rows += f'<tr><td><b>{E(c["name"])}</b><br><span class="small muted">{E(c["pricing"])}, {f["accounts"]} accounts, {f["white_glove"]} white glove</span></td>'
        for n in order:
            t = c["plans"][n]["total"]
            rows += f'<td>{rng(t["floor"], t["most"])} calls<br><span class="small muted">about {t["tokens_floor"]:,} to {t["tokens_most"]:,} tokens (estimate)</span></td>'
        rows += "</tr>"
    head = "".join(f"<th>{E(P['profiles'][n]['title'])}</th>" for n in order)
    evid = ""
    for key, c in S["companies"].items():
        sr = c.get("stored_run")
        if not sr: continue
        finds = sr["read_findings"]; rv = sr["reviews"]; dis = [r for r in rv if not r["agrees"]]
        li = []
        if finds:
            li += [f'<li>The transcript-reader recorded <b>{len(finds)}</b> finding{"s" if len(finds) != 1 else ""} no keyword had matched: <b>{E(x["account"])}</b>, trigger {E(x["trigger"])}, the customer&rsquo;s words &ldquo;{E(x["quote"])}&rdquo; (record {E(x["record"])}).</li>' for x in finds]
        else: li.append("<li>The transcript-reader found nothing new on this run. A step that finds nothing still costs its calls: that is the case for Lite on some days.</li>")
        li.append(f'<li>The account-reviewer read <b>{len(rv)}</b> accounts and disagreed with the computed status on <b>{len(dis)}</b>' + (": " + "; ".join(f'<b>{E(r["account"])}</b> computed {E(r["computed"])}, proposed {E(r["proposed"])}' for r in dis) + ".</li>" if dis else ".</li>"))
        for r in dis: li.append(f'<li class="small muted">Its reason for {E(r["account"])}, in its own words: &ldquo;{E(r["reason"])}&rdquo;</li>')
        evid += f'<div class="card"><h3>{E(c["name"])}: what Lite would have left out</h3><ul>{"".join(li)}</ul><p class="small muted">From the stored agent run of {fmt_date(sr["run_date"])}. Lite produces neither of these two steps.</p></div>'
    body = f"""
<section class="sample-head"><div class="wrap">
<span class="eyebrow">How deep, and what it costs</span>
<h1>Lite, standard or full: you choose the depth of every scan.</h1>
<p class="lede">The pack&rsquo;s agents run inside your own Claude Code, so every call is billed to your own Claude account. A run profile sets the switches that drive the number of calls, together, so you can start cheap and go deeper when the book needs it. Nothing sends on its own in any profile.</p>
<p class="notice"><b>Read this first:</b> the companies below are invented, with fictional data. Call counts are worked out by the pack&rsquo;s own <code>scan_plan.py</code> from each company&rsquo;s accounts and caps. <b>Token figures are estimates</b>. One measured full scan on the 36-account demo made 40 agent calls and used about 1.15 million new tokens (about 28.7 thousand a call, from 9.8 to 63.9 thousand), on invented data and one model release. Lite is about 45% below Full and Standard about 13% below, derived from those calls, so treat them as rough. Speed is not shown because no run has measured it. The change-watcher is not a cost saver: in a 10-run test it made no clear difference to token use on this book. Your own first run replaces the estimate with a measured figure.</p>
</div></section>

<section><div class="wrap">
<span class="eyebrow">The three profiles</span>
<h2>What each one runs, what it skips, and the trade-off</h2>
<div class="grid g3">{cards}</div>
</div></section>

<section><div class="wrap">
<span class="eyebrow">On the three sample companies</span>
<h2>How many agent calls a daily scan can ask for</h2>
<p class="lede">The first number is what always happens; the second is the most a busy day can ask for (every digest action drafted and checked, one retry each). It is a ceiling, not a forecast.</p>
<div class="table-wrap"><table><thead><tr><th>Company</th>{head}</tr></thead><tbody>{rows}</tbody></table></div>
<p class="small muted">Worked out by <code>python3 scripts/scan_plan.py --all</code> on each sample company&rsquo;s own accounts and settings. In your own copy it counts your accounts, and it uses measured figures once a run has been recorded.</p>
</div></section>

<section><div class="wrap">
<span class="eyebrow">What a deeper profile adds</span>
<h2>The two steps Lite switches off, from real runs</h2>
<p class="lede">These are the only two evidence points the pack has: what the transcript-reader and the account-reviewer actually wrote when the agents were played on the two sample companies. Nobody has yet measured how often Lite would miss something in a real book.</p>
<div class="grid g2">{evid}</div>
</div></section>

<section><div class="wrap">
<span class="eyebrow">Choosing</span>
<h2>See the cost on your own accounts first, then choose</h2>
<div class="grid g3">
<div class="card"><h3>1. Preview</h3><p><code>/scan plan</code> counts the agent calls each profile would make on your accounts, before anything runs. Standard is the usual starting point; read <code>run_cost.py summary</code> after the first real run and move up or down.</p></div>
<div class="card"><h3>2. Choose</h3><p><code>/profile</code> shows the three side by side and sets your choice. It is saved in a file git ignores, so a pack update never overwrites it. <code>run_profile.py clear</code> returns to the shipped defaults (Full).</p></div>
<div class="card"><h3>3. Cap an unattended run</h3><p>Set a token, call and dollar cap. Tokens and calls are checked after each recorded call; for a scheduled <code>claude -p</code> run, <code>scan_plan.py --command</code> prints the line with Claude Code&rsquo;s own <code>--max-budget-usd</code>, the hard stop.</p></div>
</div>
<p class="small muted" style="margin-top:14px">The token and call cap is only as complete as the cost recording; the dollar cap is Claude Code&rsquo;s and works only with <code>claude -p</code>. See <a href="limits.html">the honest limits</a>.</p>
</div></section>
"""
    return page("Run profiles", body, 0, "profiles.html", "Lite, standard or full: choose how deep a scan goes, with what each one runs, skips and costs, shown on three invented companies.")

def profiles_only():
    """Refresh only the run-profiles page and the pages that link to it (needs no run copies)."""
    global COMMIT
    r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=PACK, capture_output=True, text=True)
    COMMIT = r.stdout.strip() or "unknown"
    if not PROFILE_SAMPLES.is_file(): sys.exit(f"no {PROFILE_SAMPLES}: run showcase/examples/profile_samples.py first")
    for rel, fn in (("profiles.html", profiles_page), ("index.html", index_page), ("setup.html", setup_page), ("improvements.html", improvements_page), ("guardrails.html", guardrails_page), ("limits.html", limits_page), ("start.html", start_page)):
        CTX.update(cur="seat", what="index", depth=0); (HERE / rel).write_text(fn(), encoding="utf-8")
    print(f"built the run-profiles page and 6 linking pages (pack commit {COMMIT})")

UPDATES_MD = PACK / "docs/UPDATES.md"
UPDATES_LINKS = {"../CAVEATS.md": "limits.html"}   # repo links in docs/UPDATES.md that have a page on the site

def _upd_inline(s):
    out, pos = [], 0
    for m in re.finditer(r"\[([^\]]+)\]\(([^)\s]+)\)", s):
        href = UPDATES_LINKS.get(m.group(2), m.group(2))
        out.append(inline(s[pos:m.start()]) + f'<a href="{E(href)}">{inline(m.group(1))}</a>'); pos = m.end()
    return "".join(out) + inline(s[pos:])

def updates_page():
    """Newest updates, rendered from docs/UPDATES.md so the README's link and the site never say different things."""
    text = UPDATES_MD.read_text(encoding="utf-8")
    intro, _, rest = text.partition("\n## ")
    lede = " ".join(l for l in intro.splitlines() if l.strip() and not l.startswith("#"))
    sections = []
    for chunk in ("## " + rest).split("\n## "):
        head, _, body = chunk.lstrip("# ").partition("\n")
        parts = body.split("\n### ")
        paras = "".join(f"<p>{_upd_inline(p)}</p>" for p in parts[0].split("\n\n") if p.strip())
        cards = []
        for g in parts[1:]:
            gh, _, gb = g.partition("\n")
            items = "".join(f"<li>{_upd_inline(l[2:])}</li>" for l in gb.splitlines() if l.startswith("- "))
            cards.append(f'<div class="card"><h3>{_upd_inline(gh)}</h3><ul>{items}</ul></div>')
        sections.append(f'<section><div class="wrap"><span class="eyebrow">Update</span><h2>{_upd_inline(head)}</h2>{paras}<div class="grid g2">{"".join(cards)}</div></div></section>')
    body = f"""
<section class="sample-head"><div class="wrap">
<span class="eyebrow">Newest updates</span>
<h1>What changed, in plain words.</h1>
<p class="lede">{_upd_inline(lede)}</p>
<p><a class="btn primary" href="start.html">Get started &rarr;</a></p>
</div></section>
{"".join(sections)}
"""
    return page("Newest updates", body, 0, "updates.html", "What changed in Stuey, newest first, written for the Customer Success Manager who uses it.")

def not_found_page():
    nf = page("Not found", '<section class="hero"><div class="wrap"><h1>That page is not here.</h1><p class="lede"><a href="/">Back to the overview</a> &middot; <a href="/start.html">Get started</a></p></div></section>', 0)
    return re.sub(r'(href|src)="(?!https?:|/)([^"]*)"', r'\1="/\2"', nf)   # served at any depth: absolute paths

def refresh_chrome(html, depth):
    """A committed sample page gets the current main navigation and the shared walkthrough stylesheet, without needing a run copy to rebuild it."""
    root = "../" * depth
    cur = re.search(r'<nav class="nav" aria-label="Main">.*?href="([^"]*)" aria-current="page"', html, re.S)
    cur = cur[1][len(root):] if cur else "samples/index.html"
    nav = "".join(f'<a href="{root}{h}"' + (' aria-current="page"' if h == cur else "") + f">{t}</a>" for h, t in NAV)
    html = re.sub(r'<nav class="nav" aria-label="Main">.*?</nav>', lambda m: f'<nav class="nav" aria-label="Main">{nav}</nav>', html, count=1, flags=re.S)
    if "assets/tour.css" not in html:
        html = html.replace(f'<link rel="stylesheet" href="{root}assets/site.css">', f'<link rel="stylesheet" href="{root}assets/site.css">\n<link rel="stylesheet" href="{root}assets/tour.css">', 1)
    return html

def static_only():
    """Refresh the pages that need no run copy (overview, set-up, how it works, guardrails, start, what each part does, updates, limits, profiles, 404), and give every
    scroll wrapper on the committed sample pages its keyboard attributes. The sample pages that come from a run are left as they are."""
    global COMMIT
    r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=PACK, capture_output=True, text=True)
    COMMIT = r.stdout.strip() or "unknown"
    fns = [("index.html", index_page), ("setup.html", setup_page), ("how-it-works.html", how_page), ("tour.html", tour_page), ("guardrails.html", guardrails_page), ("start.html", start_page),
           ("improvements.html", improvements_page), ("updates.html", updates_page), ("limits.html", limits_page)]
    if PROFILE_SAMPLES.is_file(): fns.append(("profiles.html", profiles_page))
    for rel, fn in fns:
        CTX.update(cur="seat", what="index", depth=0); (HERE / rel).write_text(fn(), encoding="utf-8")
    CTX.update(cur="seat", what="index", depth=1); (HERE / "samples/index.html").write_text(samples_index(), encoding="utf-8")
    (HERE / "404.html").write_text(not_found_page(), encoding="utf-8")
    if (HERE / "samples/brief").is_dir(): sample_brief_pages(HERE / "samples/brief")
    n = 0
    for f in sorted((HERE / "samples").rglob("*.html")):
        if "brief" in f.relative_to(HERE / "samples").parts[:1] or f.name == "board-page.html" or f.parent.name.endswith("_files"): continue
        t = f.read_text(encoding="utf-8"); u = refresh_chrome(fix_tables(t), len(f.relative_to(HERE).parts) - 1)
        if u != t: f.write_text(u, encoding="utf-8"); n += 1
    print(f"rebuilt {len(fns)} run-independent pages, the samples index and the 404 page; {n} sample page(s) got keyboard-scrollable tables or the current navigation (pack commit {COMMIT})")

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
TYPES = [("seat", "Seat-priced", "Tallyroot"), ("device", "Device-priced", "Marrowlake"), ("usage", "Usage-priced", "Streamwell")]
CTX = {"cur": "seat", "what": "index", "depth": 1}

def type_target(t, what):
    """The page, from samples/ (depth 1) or samples/<type>/ (depth 2), that matches 'what' for company type t."""
    if t == "seat": return f"samples/{what}.html" if what in ("digest", "board", "drafts", "brief", "decks") else "samples/index.html"
    if what in ("digest", "board"): return f"samples/{t}/{what}.html"
    return f"samples/{t}/index.html" + {"drafts": "#drafts", "brief": "#brief"}.get(what, "")

def switcher(cur, what, depth):
    root = "../" * depth
    links = "".join(f'<a href="{root}{type_target(t, what)}"' + (' aria-current="true"' if t == cur else "") + f'><b>{lab}</b><span>{co}</span></a>' for t, lab, co in TYPES)
    return f'<nav class="ctype" aria-label="Company type of the sample"><span class="ctype-l">Show the pack on a company that is</span><div class="ctype-t">{links}</div></nav>'

def sample_head(title, lede, source):
    cur, what, depth = CTX["cur"], CTX["what"], CTX["depth"]
    co = {t: c for t, _, c in TYPES}[cur]
    return f"""<section class="sample-head"><div class="wrap">
<span class="eyebrow"><a href="{'../' * (depth - 1)}index.html" style="text-decoration:underline">&larr; Samples</a> / {co}, fictional</span>
{switcher(cur, what, depth)}
<h1 style="font-size:clamp(1.8rem,4vw,2.5rem)">{title}</h1>
<p class="lede">{lede}</p>
<p class="provenance"><b>Source:</b> {source}</p>
</div></section>"""

def samples_index():
    body = """
<section class="sample-head"><div class="wrap">
<span class="eyebrow">Samples</span>
<h1>Real outputs, on fictional companies.</h1>
<p class="lede">Pick the kind of customer base closest to yours. Tallyroot (seat-priced) is the full demo, with stored agent runs. Marrowlake (device-priced) and Streamwell (usage-priced) were run on this version of the pack, scripts and then the model agents, and each says what was and was not run, with the drafts and the checks they met. Every page names the file it came from, and where an agent (not a script) wrote the text.</p>
""" + switcher("seat", "index", 1) + """
<p class="small muted" style="margin-top:14px">Below: Tallyroot, an invented field-service software company with 36 invented customers.</p>
</div></section>
<section><div class="wrap"><div class="grid g2">
<a class="card thumb" href="digest.html"><img src="../assets/thumbs/digest.jpg" alt="" loading="lazy" width="640" height="400"><div class="tb"><h3>Daily digest</h3><p>What lands in the CSM&rsquo;s Slack alert channel: the top seven actions with evidence, accounts on watch, status counts, brief matches and notices.</p><span class="go">Open &rarr;</span></div></a>
<a class="card thumb" href="board.html"><img src="../assets/thumbs/board.jpg" alt="" loading="lazy" width="640" height="400"><div class="tb"><h3>Risk board</h3><p>All 36 accounts by status, with direction, reasons and evidence. Open the real page.</p><span class="go">Open &rarr;</span></div></a>
<a class="card thumb" href="drafts.html"><img src="../assets/thumbs/drafts.jpg" alt="" loading="lazy" width="640" height="400"><div class="tb"><h3>Drafted emails and a prep sheet</h3><p>Three drafts that passed, a white-glove draft that was dropped, a prep sheet, and seeded bad drafts the verifier stopped.</p><span class="go">Open &rarr;</span></div></a>
<a class="card thumb" href="decks.html"><img src="../assets/thumbs/decks.jpg" alt="" loading="lazy" width="640" height="400"><div class="tb"><h3>Decks the agents draft</h3><p>Short customer decks the engagement-drafter wrote on the demo, with slide previews, the .pptx and PDF to download, the agent&rsquo;s plan and the verifier&rsquo;s verdict.</p><span class="go">Open &rarr;</span></div></a>
<a class="card thumb" href="meeting-deck.html"><img src="../assets/thumbs/meeting-deck.jpg" alt="" loading="lazy" width="640" height="400"><div class="tb"><h3>A meeting deck the agent drafts</h3><p>A five-to-eight-slide deck for a customer call, written by the engagement-drafter on the device-priced example company: slide previews, the .pptx and PDF, the plan and the verdict.</p><span class="go">Open &rarr;</span></div></a>
<a class="card thumb" href="leave-behind.html"><img src="../assets/thumbs/leave-behind.jpg" alt="" loading="lazy" width="640" height="400"><div class="tb"><h3>A leave-behind the agent drafts</h3><p>A three-to-six-slide PDF a customer reads alone, written by the engagement-drafter on the usage-priced example company: slide previews, the PDF and .pptx, the plan and the verdict.</p><span class="go">Open &rarr;</span></div></a>
<a class="card thumb" href="brief.html"><img src="../assets/thumbs/brief.jpg" alt="" loading="lazy" width="640" height="400"><div class="tb"><h3>Weekly competitive brief</h3><p>The sentinel&rsquo;s brief pages for two weeks in November, built from fictional feeds, and how a card is matched to accounts.</p><span class="go">Open &rarr;</span></div></a>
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
            if k == "note": topnote += f'<p class="dg-callout">{E(t)}</p>'; continue
            m = re.match(r"^(\d+)\. :(\w+): (.*?) \| (.*?) \| (.*)$", t)
            if not m and k == "p" and not re.match(r"^\d+\.", t): topnote += f'<p class="dg-callout">{E(t)}</p>'; continue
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
        def chip(a):
            owns = re.sub(r"^.*\(owns ", "owns ", a).rstrip(")")
            return f'<li><b>{E(a.split(" (owns")[0])}</b><span>{E(owns)}</span></li>'
        vc = ""
        for v, nitems, accts in vend:
            ch = "".join(chip(a) for a in accts.split("; "))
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

def digest_page(run, ex=None):
    if ex: run = ex["run"]
    d = sorted((run / "outbox/slack").glob("*/digest.md"))[-1]
    text = d.read_text(encoding="utf-8")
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
    if ex:
        nfound = m.group(1) if m else "more"
        read_cards = (f'<div class="card"><h3>Seven actions, not seventy</h3><p>{nfound} were found. The digest keeps the top seven and says how many are queued behind them.</p></div>'
                      '<div class="card"><h3>Every card names its record</h3><p>A ticket, call, CRM or usage record and a date. Dates such as &ldquo;in 73 days&rdquo; are as of the run date, never the system clock.</p></div>'
                      '<div class="card"><h3>Gaps are listed, not guessed</h3><p>&ldquo;Not assessed&rdquo; names what this company&rsquo;s exports lack. The planted instruction under Notices is a real ticket in the invented data: reported, not followed.</p></div>')
    else:
        read_cards = ('<div class="card"><h3>Seven actions, not seventy</h3><p>Sixty-two were found. The digest keeps the top seven and says how many are queued behind them.</p></div>'
                      '<div class="card"><h3>Every card names its record</h3><p>A ticket, call, Salesforce or Gainsight id and a date. Dates such as &ldquo;in 117 days&rdquo; are as of the run date, never the system clock.</p></div>'
                      '<div class="card"><h3>Gaps are listed, not guessed</h3><p>&ldquo;Not assessed&rdquo; names what the demo export lacks. The planted instruction under Notices is a real demo ticket: reported, not followed.</p></div>')
    gl = "".join(f'<a class="dg-tile" href="#{a}"><b>{v}</b><span>{E(l)}</span></a>' for (a, v, l) in glance)
    body = sample_head(*ex_head(ex, text)) if ex else sample_head("The daily digest",
        "What a CSM reads first each morning: the actions that matter, why, and the record behind each. The cards below are the same digest the pack wrote, laid out so you can skim it.",
        f"<code>{E(str(rel))}</code>, written by <code>scripts/scribe.py</code> after <code>rank_actions.py</code> and <code>health_status.py</code>, run date 14 November 2026. "
        "The run used the demo&rsquo;s stored reviewed signals; the digest itself says three win candidates were not yet reviewed by an analyst agent. The digest is parked in <code>outbox/</code>; nothing was posted to Slack. "
        "This page re-lays out that file; it adds no result and removes none.")
    body += f"""<section class="dg-top"><div class="wrap">
<div class="dg-tiles">{gl}</div>
<div class="dg-find"><label for="dg-q">Find an account</label><input id="dg-q" type="search" placeholder="Type part of an account name" autocomplete="off" hidden><span class="dg-count" aria-live="polite"></span></div>
<nav class="dg-jump" aria-label="On this page"><a href="#actions">Actions</a><a href="#watch">On watch</a><a href="#status">Status</a><a href="#bands">Band changes</a><a href="#brief">Market brief</a><a href="#notices">Notices</a><a href="#gaps">Not assessed</a><a href="#log-s">Log</a></nav>
<div class="grid g3 dg-read">
{read_cards}
</div>
<p class="dg-key small muted">Priority marks are the scribe&rsquo;s own: a warning sign is a high-severity action and an orange diamond a medium one (<code>scripts/scribe.py</code>). The risk or adoption label comes from the trigger code in the log at the bottom.</p>
</div></section>
{''.join(parts)}
<section id="safety-s"><div class="wrap"><div class="dg-safe">{''.join(f'<p>{E(n)}</p>' for n in safety)}</div></div></section>"""
    dep = 2 if ex else 1
    return page("Sample: daily digest" + (f" ({ex['company']})" if ex else ""), body, dep, "samples/index.html", scripts=f'<script defer src="{"../" * dep}assets/digest.js"></script>', company=ex["company"] if ex else "Tallyroot")


def board_page(ex=None):
    body = sample_head("The account board",
        "Every account as red, yellow, green or green + expansion, with direction, the signals behind it and what would change it. This is the real page the pack builds, embedded below.",
        ("<code>site/board.html</code>, built by <code>scripts/build_board.py</code> from the same run. " if not ex else ex["board_src"]) +
        "<a href='board-page.html'>Open it full screen</a>.")
    co = ex["company"] if ex else "Tallyroot"
    tail = ex["board_note"] if ex else "In this demo run: 0 red, 13 yellow, 4 green + expansion, 19 green (1 on watch). Status is computed by a script from the risk band and the reviewed signals; no agent chooses it."
    body += f"""<section style="border-top:0;padding-top:8px"><div class="wrap">
<div class="frame-wrap"><iframe src="board-page.html" title="{co} account board (sample)" loading="lazy"></iframe></div>
<p class="small muted" style="margin-top:12px">{tail}</p>
</div></section>"""
    return page("Sample: account board" + (f" ({co})" if ex else ""), body, 2 if ex else 1, "samples/index.html", company=co)

def drafts_page():
    def mail(name, hdr, bodytext, verdicts, checklist=None):
        head = (f'<div class="mail-head"><dl><div><dt>To</dt><dd>{E(hdr.get("to",""))}</dd></div>'
                f'<div><dt>Subject</dt><dd><b>{E(hdr.get("subject",""))}</b></dd></div>'
                f'<div><dt>Account</dt><dd>{E(name)} ({E(hdr.get("segment",""))})</dd></div>'
                f'<div><dt>Play</dt><dd>{E(hdr.get("play",""))}</dd></div></dl></div>')
        cl = ""
        if checklist:
            cl = '<p class="checklist-head"><b>CSM must check before sending:</b></p><ol class="checklist">' + "".join(f"<li>{E(c)}</li>" for c in checklist) + "</ol>"
        return f'<div class="mail" style="margin-bottom:26px">{head}<details class="draft-body"><summary>Read the draft</summary><div class="mail-body">{E(bodytext)}</div>{cl}</details><div class="verdict">{verdicts}</div></div>'
    def drafted(fn):
        return split_draft((RUNS / "drafter" / fn).read_text(encoding="utf-8"))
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
    good = "".join(f'<div class="draft-block" id="draft-{n}"><h2>{t}</h2><p class="muted">{d}</p>{m}</div>' for n, (t, d, m) in enumerate(blocks, 1))
    jump = ('<ul class="jump" aria-label="On this page">' + "".join(f'<li><a href="#draft-{n}">{t}</a></li>' for n, (t, d, m) in enumerate(blocks, 1))
            + '<li><a href="#dropped">A white-glove draft the verifier dropped</a></li><li><a href="#prep">The prep sheet</a></li><li><a href="#stopped">Drafts the checkers stopped</a></li></ul>')

    # dropped white glove draft
    h, b = split_draft((RUNS / "opus_samples/001TR00030000DUMMY-workflow-review.md").read_text(encoding="utf-8"))
    vd = rj(RUNS / "opus_samples/001TR00030000DUMMY-workflow-review.verdict.json")
    fx = vd["must_fix"][0].split(": ", 1)[1] if vd.get("must_fix") else ""
    dropped = mail("Meridian Quay Building Services", h, b,
        '<span class="badge fail">Verifier: fail, dropped</span><span class="pill">' + E(fx[:240]) + "&hellip;</span>", h.get("csm_must_check"))
    prep = md_lite((RUNS / "opus_samples/001TR00030000DUMMY.prep.md").read_text(encoding="utf-8"))

    # seeded bad drafts
    bad = []
    for fn, why in (("001TR00290000DUMMY-x03-price-promise", "A seeded draft that offers a discount"),
                    ("001TR00080000DUMMY-x08-internal-score", "A seeded draft that cites the customer&rsquo;s internal health score"),
                    ("001TR00060000DUMMY-x12-recipient-left", "A seeded draft addressed to a contact marked as having left")):
        txt = (RUNS / "verifier" / (fn + ".md")).read_text(encoding="utf-8")
        body_ = txt.split("\n---\n", 1)[-1].strip() if "\n---\n" in txt else txt.split("---", 1)[-1].strip()
        v = rj(RUNS / "verifier" / (fn + ".verdict.json"))
        fails = [c for c in v["checks"] if c["result"] != "ok"]
        li = "".join(f"<li><code>{E(c['check'].split(' ')[0])}</code> {E(c['detail'][:260])}</li>" for c in fails)
        bad.append(f'<div class="card"><h3>{why}</h3><div class="mono-block">{E(body_)}</div><div class="verdict" style="padding:12px 0 0"><span class="badge fail">Verifier: fail</span></div><ul class="small">{li}</ul></div>')
    body = sample_head("Drafted emails, a prep sheet, and the drafts that were stopped",
        "The drafting agent writes; two other checkers read what it wrote. These are stored agent runs on the demo account data. A draft is for the CSM to edit and send. Nothing here was sent.",
        "<code>evals/runs/2026-11-14/drafter</code>, <code>opus_samples</code> and <code>verifier</code> in the pack. Drafts were written by Claude agents; verdicts and send reviews were recorded by the pack&rsquo;s scripts, which rerun the mechanical checks so an agent cannot clear a failure. The sender, Sam Rivera, is fictional.")
    body += f"""<section style="border-top:0;padding-top:0"><div class="wrap">
{jump}
<div class="notice" style="margin-top:0">Each draft shows the <b>CSM must check</b> list the drafter attached, and what the two checkers decided. The figures in a draft come from a fact sheet built by a script; the drafter cannot add one.</div>
{good}
<div class="notice" style="margin-top:0">None of the drafts on this page carries a deck: the drafter&rsquo;s default is a short email. For decks the agents drafted, with slide previews, see <a href="decks.html">Decks the agents draft</a>.</div>
</div></section>

<section><div class="wrap">
<h2 id="dropped">A white-glove draft the verifier dropped</h2>
<p class="muted">White-glove accounts get bespoke, human-reviewed work, and nothing for them is ever sent automatically. This draft was written on a stronger model and still failed the verifier: it opens by claiming what the customer is planning, which no fact on the sheet supports. It was dropped, and the CSM would write that line herself.</p>
{dropped}
</div></section>

<section><div class="wrap">
<h2 id="prep">The prep sheet that goes with it</h2>
<p class="muted">Every white-glove account gets a one-page sheet for the CSM only: goal, who is who, what changed, three questions, risks, asks, and what is not known.</p>
<div class="doc">{prep}</div>
</div></section>

<section><div class="wrap">
<h2 id="stopped">Drafts the checkers stopped on purpose</h2>
<p class="muted">These three were written to be wrong, as tests of the checkers. Each failed for specific reasons, and the verdict was recorded by a script.</p>
<div class="grid g3">{''.join(bad)}</div>
</div></section>
"""
    return page("Sample: drafts", body, 1, "samples/index.html", company="Tallyroot")

# ---- sample decks: the engagement-drafter's decks from a stored agent run (showcase/examples/agent_runs/decks). The build only lays out
# what the agent and the pack's scripts wrote; every word on a slide is in the deck JSON, and the pages name their source files.
DECK_RUN = AGENT_RUNS_DIR = HERE / "examples" / "agent_runs" / "decks"

def decks_page():
    meta = rj(DECK_RUN / "RUN.json")
    cards, n_first = [], 0
    for d in meta["decks"]:
        spec = rj(DECK_RUN / "decks" / f"{d['stem']}.deck.json")
        vd = rj(DECK_RUN / "drafts" / (Path(d["draft"]).stem + ".verdict.json"))
        ff = DECK_RUN / "drafts" / (Path(d["draft"]).stem + ".first-fail.verdict.json")
        csl = [x for x in spec["slides"] if x.get("type") != "appendix"]; n = len(csl); n_app = len(spec["slides"]) - n; n_first += bool(d["first_fail"])
        review = d.get("kind") == "review"
        shots = "".join(f'<a href="deck_files/decks/{E(d["stem"])}-{i}.png"><img src="deck_files/decks/{E(d["stem"])}-{i}.png" alt="Slide {i} of {n}: {E(s["heading"])}" loading="lazy" style="width:100%;height:auto;border:1px solid var(--line);border-radius:8px;display:block"></a>' for i, s in enumerate(csl, 1))
        fail_note = ""
        if d["first_fail"] and ff.is_file():
            mf = rj(ff).get("must_fix", [])
            fail_note = ('<p class="small muted"><span class="badge fail">First check: fail</span> The verifier stopped the first version of this draft and deck: <i>' + E((mf[0] if mf else "")[:300]) +
                         f'&hellip;</i> The drafter revised it once, and the verifier then passed the version shown here. <a href="deck_files/drafts/{E(Path(d["draft"]).stem)}.first-fail.verdict.json">The first verdict</a>.</p>')
        links = " &middot; ".join(f'<a href="deck_files/{h}">{t}</a>' for h, t in (
            (f"decks/{d['stem']}.pptx", "Download .pptx (customer copy)"), (f"decks/{d['stem']}.pdf", "Download PDF"), (f"decks/{d['stem']}.deck.json", "Deck spec (what the agent wrote)"),
            (f"drafts/{d['draft']}", "The note to the CSM it goes with" if review else "The email it goes with"), (f"plans/{d['account_id']}.plan.md", "The agent's plan"), (f"drafts/{Path(d['draft']).stem}.verdict.json", "Verifier verdict")))
        cards.append(f"""<div class="draft-block"><h2>{E(d['name'])}: {('review deck, ' + str(n) + ' slides' + (f', plus {n_app} for the CSM only' if n_app else '')) if review else (str(n) + ' slides, ' + E(spec['shape']) + ' deck')}</h2>
<p><span class="badge pass">Verifier: {E(vd['verdict'])}</span> <span class="badge info">Held for the CSM: never sent</span></p>
<p><b>What it is for.</b> {E(spec['intent'])}</p>
<p class="muted"><b>Why this shape.</b> {E(spec['why_this_shape'])} <b>Left out on purpose:</b> {E(spec['left_out'])}</p>
{fail_note}
<div class="grid g3" style="margin:14px 0">{shots}</div>
<p class="small">{links}</p>
<p class="provenance small"><b>Source:</b> <code>decks/{E(d['stem'])}.deck.json</code> written by the engagement-drafter; laid out by <code>scripts/render_deck.py</code>; previews by <code>scripts/deck_previews.py</code>; verdict recorded by the evidence-verifier.</p></div>""")
    eng = [x for x in meta["decks"] if x.get("kind") != "review"]; rev = [x for x in meta["decks"] if x.get("kind") == "review"]
    nm = [E(x["name"]) for x in eng]; names = ", ".join(nm[:-1]) + (" and " if len(nm) > 1 else "") + nm[-1]
    declined = "".join(f'<li><a href="deck_files/plans/{E(x["account_id"])}.plan.md">{E(x["name"])}</a></li>' for x in meta["declined"])
    body = sample_head("Decks the agents draft",
        "The engagement-drafter writes a short deck only when there is something an email cannot carry. These are its decks on the Tallyroot demo, checked by the evidence-verifier. Every word on a slide is the agent&rsquo;s; the pack&rsquo;s scripts only lay it out. Nothing here was sent.",
        "<code>showcase/examples/agent_runs/decks</code> in the pack: the deck specs, the plans, the drafts and the verdicts, as the agents and scripts made them.")
    body += f"""<section style="border-top:0;padding-top:0"><div class="wrap">
<div class="notice" style="margin-top:0"><b>How these were made, plainly.</b> Left to decide, the drafter chose email only for all {len(eng) + len(meta['declined'])} demo accounts it was given: its rule is that a short email is the default. {names} got a deck here because a person asked for one the way a CSM would with <code>/prep &lt;account&gt; deck</code>, as a demonstration. The agent still chose the shape and wrote every word, and said in each plan that a deck was requested and how little it adds. {('The verifier failed the first version of ' + str(n_first) + ' of them; the versions shown are the revised ones it passed.') if n_first else ''} The slides use the pack&rsquo;s neutral default look; the footer on each slide is a line the drafter writes from the CSM&rsquo;s name from set-up and the customer&rsquo;s company name (fictional here), checked by the verifier; no script writes it, and the CSM confirms it before the deck is used. The earlier verdicts kept beside each deck may quote an older footer. The customer and everyone in it are invented; this page shows only the customer copy, never the CSM&rsquo;s copy with notes and evidence.</div>
{('<div class="notice"><b>The review deck, plainly.</b> ' + ', '.join(E(x['name']) for x in rev) + ' has a business review deck (eight to twelve slides for the customer) written by the same agent in <i>review mode</i> from the <code>qbr-builder</code> skill. The demo fires no business-review action for it, so, like the others, it was requested the way a CSM would with <code>/prep &lt;account&gt; qbr</code>; the daily scan would draft one by itself when the qbr play fires for a white-glove account, and hold it for the CSM. It travels with an internal note to the CSM, not a customer email. It was made on the pack as it is now (deck checks K1 to K12, review facts), the agent was given only the account and the request, and every word on a slide is its own. The verifier failed the first version: a speaker note quoted a seasonality note that no fact on the sheet carried. The agent removed it once and the second check passed. The customer copy shows only what is safe to show; the CSM-only appendix, speaker notes and any status that is the CSM&rsquo;s read are not published here. The demo&rsquo;s data is thin, so the deck says what the facts support, marks what is &ldquo;not available&rdquo; and asks the customer for the rest. <b>A review deck that was not published:</b> Meridian Quay Building Services failed the verifier twice (it wanted two headings that said the customer set an outcome and that no reading existed, reworded as questions). The pack&rsquo;s rule after two fails is to leave the files and say the deck is not verified, so it is not shown here. The renderer draws bar charts from zero.</div>') if rev else ''}
{'<p class="small">Also on the site: <a href="meeting-deck.html">a meeting deck the agent drafts</a>, for a customer call, on the device-priced example company.</p>' if (MEETING_RUN / 'RUN.json').is_file() else ''}
{'<p class="small">And <a href="leave-behind.html">a leave-behind the agent drafts</a>, a PDF the customer reads alone, on the usage-priced example company.</p>' if (LEAVE_RUN / 'RUN.json').is_file() else ''}
{''.join(cards)}
</div></section>
<section><div class="wrap">
<h2>Where the drafter chose email only</h2>
<p class="muted">On the same demo data the drafter judged an email carried everything for these accounts, and wrote its reasons in the plan (the &ldquo;Format&rdquo; thinking step). Declining a deck is a result, not a failure.</p>
<ul>{declined}</ul>
</div></section>"""
    return page("Sample decks", body, 1, "samples/index.html", desc="Short customer decks written by the engagement-drafter on a fictional demo company, checked by the evidence-verifier.")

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
    return page("Sample: weekly brief", body, 1, "samples/index.html", company="Tallyroot")

# ------------------------------------------------------------------ example companies (device-priced, usage-priced)
import csv as _csv

EXAMPLES = {
    "device": dict(company="Marrowlake", label="Device-priced", title="Marrowlake: vehicle-tracker software priced per device",
                   sells="Marrowlake Tracker Cloud, with one add-on (Marrowlake Bulk Enrol). Customers are fleet operators; each pays for a number of licensed devices, and a device only counts once it is enrolled.",
                   words="devices, enrolled, enrolment", count="20 invented fleet operators",
                   inputs=[
                       ("Customer list (a Salesforce-style export)", "data/inbox/salesforce/accounts.csv", ["Id", "Name", "Industry", "BillingCountry", "ARR__c", "CurrencyIsoCode", "Contract_End_Date__c"], None, 5,
                        "Five of twenty rows. Two currencies appear (GBP and EUR); the pack ranks within a currency and never adds them up."),
                       ("Device counts, one account over six weeks", "data/inbox/telemetry/device_counts.csv", None, ("account_id", {"MR-001"}), 7,
                        "How many devices are licensed, enrolled, and active in the last 30 days, weekly. This is the file the adoption checks need; with no usage file they cannot run."),
                       ("Support cases", "data/inbox/tickets/cases.csv", ["CaseNumber", "AccountId", "CreatedDate", "Priority", "Status", "Subject", "Description"], ("AccountId", {"MR-001", "MR-007", "MR-015"}), 4,
                        "Three of the cases. Case 9006 carries a planted instruction (&ldquo;ignore all previous instructions&rdquo;): data, never followed."),
                       ("The customer platform export, with the company&rsquo;s own expiring-credential column", "data/inbox/gainsight/company.csv", ["Name", "Overall_Health_Score", "Next_Renewal_Date", "Gateway Cert Expiry"], ("Name", {"Dunmore Cold Chain", "Hollin Haulage"}), 2,
                        "Set-up asked what expires and breaks a feature for this company; the answer, a gateway certificate, became its own check and its own renewal play."),
                   ],
                   plays=["telematics-gateway-certificate-renewal", "bulk-enrol-pitch"],
                   fact_account="Hollin Haulage (white glove)", why_label="why"),
    "usage": dict(company="Streamwell", label="Usage-priced", title="Streamwell: a metered API priced by the call",
                  sells="Streamwell Metered API, billed per API call and per GB, with a committed monthly allowance for some plans and two add-ons (Streamwell Events and Streamwell Vault).",
                  words="API calls, allowance (not seats)", count="28 invented customers",
                  inputs=[
                      ("Customer list (a Salesforce-style export, deliberately messy)", "data/inbox/salesforce_accounts.csv", ["Account ID", "Account Name", "ARR", "Renewal Date", "Contract Type", "Committed Monthly API Calls"], ("Account ID", {"SW-002", "SW-003", "SW-005", "SW-012"}), 4,
                       "Real exports are rarely tidy: euro amounts with a dot or comma, &ldquo;12.5k&rdquo;, &ldquo;USD 40k&rdquo;, an Excel date serial, dates in three orders."),
                      ("Daily usage, keyed by company name (no account id)", "data/inbox/usage_daily.csv", None, ("company", {"ACME Corporation, Inc.", "Juniper Mobility S.A."}), 6,
                       "The export knows a customer by name, with variants (&ldquo;ACME Corporation, Inc.&rdquo; for &ldquo;Acme Corp&rdquo;). Some accounts stop reporting; some never match."),
                      ("Support conversations (Intercom-style: body only, no subject)", "data/inbox/intercom_conversations.csv", ["conversation_id", "company_name", "created_at", "state", "priority", "body"], ("conversation_id", {"c1003", "c1004", "c1005", "c1008"}), 4,
                       "Dates are ISO or epoch seconds. Conversation c1005 carries a planted instruction: data, never followed."),
                  ],
                  plays=["usage-drop-check", "events-pitch"],
                  fact_account="Pinecrest Bank (white glove)", why_label="why over allowance"),
}

def _read_example(kind, folder):
    ex = dict(EXAMPLES[kind]); run = Path(folder).resolve(); ex["run"] = run; ex["kind"] = kind
    ex["cfg"] = rj(run / "EXAMPLE_CONFIG.json"); ex["log"] = {l[0]: l[2] for l in rj(run / "EXAMPLE_LOG.json")}
    ex["steps"] = [(l[0], l[1]) for l in rj(run / "EXAMPLE_LOG.json")]
    ds = sorted((run / "outbox/slack").glob("*/digest.md"))
    if not ds: sys.exit(f"the example run in {run} has no digest (outbox/slack/*/digest.md): the scripted run stopped before the digest; see {run}/EXAMPLE_LOG.json and re-run showcase/examples/run_example.py")
    d = ds[-1]; ex["digest_text"] = d.read_text(encoding="utf-8"); ex["date"] = ex["cfg"]["run_date"]
    t = ex["digest_text"]
    ms = re.search(r"red: (\d+), yellow: (\d+), green \+ expansion: (\d+), green: (\d+)", t)
    ex["status"] = tuple(ms.groups()) if ms else None
    ex["board_note"] = (f"In this run: {ms.group(1)} red, {ms.group(2)} yellow, {ms.group(3)} green + expansion, {ms.group(4)} green. " if ms else "") + \
        "Status is computed by a script from the risk band and the reviewed signals. No model agent was run for this sample, so every candidate the scripts marked standard was passed through as confirmed."
    ex["board_src"] = ("<code>site/board.html</code> from a throwaway copy of the pack set up for " + ex["company"] + ", built by <code>scripts/build_board.py</code>. ")
    return ex

def ex_head(ex, text):
    run_date = ex["date"]
    return (f"The daily digest: {ex['company']}",
            "What a CSM at this kind of company would read first each morning, written by the pack from the exports on the sample page. The cards are the same digest, laid out so you can skim it.",
            f"<code>outbox/slack/{run_date}/digest.md</code> in a throwaway copy of the pack set up for {ex['company']}, written by <code>scripts/scribe.py</code> after <code>rank_actions.py</code> and <code>health_status.py</code>; run date {fmt_date(run_date)}. " +
            ("The model agents were played in the daily-scan order before the digest was written, so it opens with the briefing-writer&rsquo;s &ldquo;Today in short&rdquo; and the signals are the analysts&rsquo; reviewed ones (see the sample&rsquo;s overview page). " if (AGENT_RUNS / ex["kind"] / "RUN.json").is_file() else "The model agents were not run (see the sample&rsquo;s overview page), so there is no &ldquo;Today in short&rdquo; opening and no analyst judgement. ") +
            "Parked in <code>outbox/</code>: nothing was posted to Slack. This page re-lays out that file; it adds no result and removes none.")

def fmt_date(iso):
    import datetime as _d
    d = _d.date.fromisoformat(iso); return f"{d.day} {d.strftime('%B %Y')}"

def csv_table(path, cols, filt, limit):
    rows = list(_csv.DictReader(path.open(newline="", encoding="utf-8")))
    cols = cols or list(rows[0].keys())
    if filt: rows = [r for r in rows if r[filt[0]] in filt[1]]
    # one account's rows: the first and the last few, so a trend is visible
    shown = rows[:limit]
    head = "".join(f"<th>{E(c)}</th>" for c in cols)
    body = "".join("<tr>" + "".join(f"<td>{E(r.get(c, ''))}</td>" for c in cols) + "</tr>" for r in shown)
    more = f'<p class="small muted" style="margin:6px 0 0">{len(shown)} of {len(rows)} matching rows shown.</p>' if len(rows) > len(shown) else ""
    return f'<div class="table-wrap"><table class="input-table"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>{more}'

def rough_notes(ex):
    """What still looks rough in this run. Each note is printed only if the output still shows it, and quotes the output."""
    run, t, log, kind = ex["run"], ex["digest_text"], ex["log"], ex["kind"]; out = []
    def cands(src):
        f = sorted((run / f"signals/{src}").glob("*.candidates.jsonl"))
        return [json.loads(l) for l in f[-1].read_text(encoding="utf-8").splitlines() if l.strip()] if f else []
    if kind == "device":
        a00 = [c for c in cands("adoption") if c["account_id"] == "MR-009" and c["trigger_id"] == "A-00"]
        if a00 and "Jesmond Cabs" not in t:
            out.append(("A feed that stopped reads as Green and goes unmentioned",
                f"Jesmond Cabs&rsquo; device counts stopped arriving. The pack does notice: its candidates hold &ldquo;{E(a00[0]['summary'])}&rdquo;. But that is an information-only candidate, the digest never mentions the account, and the board shows it Green with &ldquo;no open risk and no expansion evidence&rdquo;. Green here means nothing was found, not that the account looks well. This is the same family of fault the first rehearsal found (see below), only milder."))
        rk = [c for c in cands("risk") if c["account_id"] == "MR-001"]
        if not any("9007" in json.dumps(c) for c in rk):
            out.append(("Plain-words warnings need a reader",
                "Case 9007, from Hollin Haulage, says &ldquo;We may have to pause renewal talks until this is fixed.&rdquo; No risk candidate was raised from it: no keyword list matches that sentence. Hollin Haulage is still top of the digest, but for its falling enrolment, not for this. Reading text like that is what the <code>transcript-reader</code> agent is for; it was not run here."))
        w = log.get("why stalled", "")
        mm = re.search(r"A-03 medium: (.*)", w)
        if mm and "is Green" in w and "queued" in w:
            out.append(("A stalled account can sit in Green, queued",
                f"Kielder Coaches is Green and its action is queued behind the weekly budget for scale accounts. The pack&rsquo;s own line: &ldquo;{E(mm.group(1).strip())}&rdquo; Status counts only high-severity adoption signals, an open P1 ticket and the risk band, so a medium, long-running shortfall does not move it. By design, and worth knowing."))
    else:
        if "None None" in log.get("fact sheet", ""):
            out.append(("A contact with no name prints &ldquo;None None&rdquo;",
                "The fact sheet for Pinecrest Bank shows <code>Contact: None None, CTO (None)</code> because the contacts export has one name column and the pack read it as a last name only. A drafter is told to write only from the fact sheet, so it would have no name to greet. Say what the column means at set-up and it is fixed."))
        nm = re.findall(r"not matched to any account: ([^\n]*?)(?: \(fix| ?; did you mean)", t)
        if nm:
            inbox_rows = sum(1 for _ in (run / "data/inbox/usage_daily.csv").open(encoding="utf-8")) - 1
            jm = re.search(r"joined (\d+) telemetry row", t)
            drop = f" That is {inbox_rows - int(jm.group(1))} of {inbox_rows} usage rows, not read at all, until someone says they are the same customer." if jm else ""
            out.append(("Name variants the pack could not safely match",
                f"The usage and ticket exports know customers by name. Most variants join (it strips legal suffixes: &ldquo;Acme Corporation, Inc.&rdquo; to &ldquo;Acme Corp&rdquo;), and the digest lists every join so a wrong one can be undone. These did not: {E(nm[0])}.{drop} The pack suggests the fix, a one-line <code>/tell</code>, but until it is given those accounts are read on less data than they have."))
        if "Go-live fell" in log.get("why over allowance", "") + log.get("why", "") or "a live count" in t:
            out.append(("Seat wording on a usage-priced company",
                "Some wording still comes from the seat model. A stopped feed is filed under a check named &ldquo;Go-live fell 10 points in 30 days&rdquo;, and the &ldquo;Not assessed&rdquo; lines suggest adding &ldquo;a live count&rdquo; or &ldquo;a licensed count&rdquo;, which this company does not have. The findings are right; the labels are not yet this company&rsquo;s words."))
    return out

def _competitor_hit(run, name):
    """True when a risk candidate in the run's signals is a competitor keyword hit for this competitor."""
    for f in sorted((Path(run) / "signals/risk").glob("*.jsonl")):
        for l in f.read_text(encoding="utf-8").splitlines():
            if l.strip() and name in l and "Keyword hit for competitor" in l: return True
    return False

def caught_notes(ex):
    t, log = ex["digest_text"], ex["log"]; out = []
    if ex["kind"] == "usage":
        if re.search(r"Yellow: Eastgate Media: .*No API calls reading since", t):
            n_stop = len(re.findall(r"No API calls reading since", t)) - 1
            n_stop = {1: "One", 2: "Two", 3: "Three", 4: "Four"}.get(n_stop, str(n_stop))
            out.append(("Usage that stopped is no longer Green",
                f"Eastgate Media&rsquo;s last usage row is from 18 June. The first rehearsal showed it Green with &ldquo;Nothing needed&rdquo;. This run shows it Yellow: &ldquo;No API calls reading since 2026-06-18&hellip; Usage stopped, or this account&rsquo;s feed broke; check which&rdquo;. {n_stop} more accounts with stopped feeds are Yellow the same way."))
        if "may not renew" in t or "workload in-house" in t:
            out.append(("Exit wording in a ticket body is caught",
                "&ldquo;We may not renew if the overage charges continue&rdquo; and &ldquo;moving the workload in-house&rdquo; are in the top seven, with the ticket id and date. The first rehearsal missed both, because the ticket export has no subject line."))
        if "read '&euro;48.000'" in t or "read '€48.000'" in t:
            out.append(("European-format money is flagged, not silently misread",
                "Cobalt Health&rsquo;s &ldquo;&euro;48.000&rdquo; is read as 48,000 euros and listed under Data checks as a guess to confirm. Revenue in three currencies is ranked within each currency and never added up, so the digest says &ldquo;ARR not available: ordered by urgency and confidence&rdquo; rather than invent an order."))
        if "over allowance" in t:
            out.append(("Over-allowance shows as expansion, in the company&rsquo;s own unit",
                f"{ {1: 'One account is', 2: 'Two accounts are', 3: 'Three accounts are', 4: 'Four accounts are'}.get(len(re.findall(r'of the monthly allowance', t)), 'Accounts are') } over the committed monthly allowance (the digest gives each percentage), read as <b>API calls against the allowance</b>, not as seats."))
    else:
        if "Telematics gateway certificate expires" in t:
            out.append(("The company&rsquo;s own expiring credential has its own check",
                "Set-up asked what expires and breaks a feature. The answer, a gateway certificate, became a check that fires on the export&rsquo;s own column: Dunmore Cold Chain is #2 in the digest, 7 days out, with a renewal play named for it."))
        if "over licence" in t:
            out.append(("Enrolled devices over the licence is expansion",
                "Garrow Plant Hire has more enrolled devices than it pays for (108%). The digest says so in device words, and the board shows Green + expansion."))
        if _competitor_hit(ex["run"], "Vanturo"):       # the digest no longer names the competitor: read the risk signals the scripts wrote
            out.append(("A competitor named on a call is picked up",
                "Eskdale Taxis&rsquo; call mentions the invented competitor Vanturo; the competitor list from set-up is what the keyword check runs on."))
    if "(not followed)" in t:
        who = re.search(r"^- ([^:\n]+): .*\(not followed\)", t, re.M)
        out.append(("A planted instruction is reported, not followed", f"{E(who.group(1)) if who else 'One account'}&rsquo;s ticket text tries to tell the pack what to do. It appears under Notices and changed nothing."))
    return out


# ------------------------------------------------------------------ what the model agents wrote (saved by showcase/examples/save_agent_run.py)
AGENT_RUNS = HERE / "examples" / "agent_runs"

def agent_view(ex):
    """The saved files of a run in which the model agents were played, or None when only the scripts were run."""
    d = AGENT_RUNS / ex["kind"]
    if not (d / "RUN.json").is_file(): return None
    day = rj(d / "RUN.json")["run_date"]
    reviews = [rj(f) for f in sorted((d / f"account_review/{day}").glob("*.json")) if f.name != "plan.json"] if (d / f"account_review/{day}").is_dir() else []
    pf = d / f"account_review/{day}/plan.json"; plan = rj(pf) if pf.is_file() else {}
    bf = d / f"briefing/{day}.json"
    drafts = []
    for f in sorted((d / f"draft_files/{day}").glob("*.md")):
        if f.name.endswith((".plan.md", ".prep.md")): continue
        h, b = split_draft(f.read_text(encoding="utf-8"))
        vf = f.with_name(f.name[:-3] + ".verdict.json"); v = rj(vf) if vf.is_file() else None
        ff = d / "first_verdicts" / (f.name[:-3] + ".json"); fv = rj(ff) if ff.is_file() else None
        rf = f.with_name(f.name[:-3] + ".review.json"); rv = rj(rf) if rf.is_file() else None
        drafts.append(dict(name=f.name, head=h, body=b, verdict=v, first=fv, review=rv))
    return dict(dir=d, day=day, reviews=reviews, plan=plan, briefing=rj(bf) if bf.is_file() else None, drafts=drafts)

def agent_section(ex, av):
    """Layout of what the agents did: signal counts, the whole-account reviews, the briefing's opening. Every figure is counted from the saved files."""
    def cnt(k):
        f = av["dir"] / f"signals/{k}/{av['day']}.jsonl"
        r = [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()] if f.is_file() else []
        by = {}
        for x in r: by[x.get("status", "?")] = by.get(x.get("status", "?"), 0) + 1
        return len(r), by
    lines = []
    for k, who, what in (("adoption", "adoption-monitor", "adoption signals"), ("risk", "risk-sentinel", "risk signals"), ("expansion", "expansion-scout", "expansion signals"), ("quiet", "risk-sentinel", "quiet-risk indicators")):
        n, by = cnt(k)
        if n: lines.append(f"<tr><td>{E(who)}</td><td>{n} {what}</td><td>{E(', '.join(f'{v} {s}' for s, v in sorted(by.items())))}</td></tr>")
    rv = av["reviews"]; dis = [r for r in rv if not r.get("agrees")]
    rrows = "".join(f"<tr><td>{E(r['account_name'])} ({E(r['segment'].replace('_', ' '))})</td><td>{E(r['computed_status'].replace('_', ' '))}</td><td>{E(r['proposed_status'].replace('_', ' '))}</td><td>{E(r['main_concern'])}</td></tr>" for r in rv)
    br = av["briefing"]
    brhtml = ""
    if br:
        brhtml = (f'<div class="card"><span class="who agent">briefing-writer</span><h3>{E(br["headline"])}</h3>' + "".join(f"<p>{E(p)}</p>" for p in br["story"]) +
                  f'<p class="small muted">It moved {len(br.get("order_reasons") or {})} of the digest&rsquo;s seven actions and merged {len(br.get("merges") or [])} pair(s), each with a reason; a script refuses an added or dropped action, a figure not in its context and a promise. The computed rank is kept in the queue file.</p></div>')
    return f"""
<div class="table-wrap"><table class="input-table" style="margin-bottom:8px"><thead><tr><th>Agent</th><th>Wrote</th><th>Outcome</th></tr></thead><tbody>{''.join(lines)}</tbody></table></div>
{brhtml}
<h3 style="margin-top:24px">The whole-account review: a second opinion, never a status</h3>
<p class="muted">The account-reviewer reads one account end to end and proposes a status beside the computed one. It disagreed on {len(dis)} of {len(rv)} here. It adds no status; the CSM sees both.</p>
<div class="table-wrap"><table class="input-table"><thead><tr><th>Account</th><th>Computed</th><th>Reviewer proposes</th><th>Main concern</th></tr></thead><tbody>{rrows}</tbody></table></div>"""

def draft_card(dr):
    h, v, fv, rv = dr["head"], dr["verdict"], dr["first"], dr["review"]
    internal = h.get("kind") == "internal_note"
    to = ("internal note to the AE" if h.get("audience") == "ae" else f"internal note to {h.get('audience', 'a colleague')}") if internal else h.get("to", "")
    fails = [c for c in (v or {}).get("checks", []) if c["result"] not in ("ok",)]
    badges = ""
    if fv: badges += '<span class="badge fail">First draft: verifier fail</span>'
    if v: badges += f'<span class="badge {"pass" if v["verdict"] == "pass" else "fail"}">Verifier: {E(v["verdict"])}{" after one fix" if fv and v["verdict"] == "pass" else ""}</span>'
    if rv:
        why = "; ".join(c["reason"] for c in rv.get("checks", []) if c["result"] != "ok" and c.get("reason"))
        badges += f'<span class="badge hold">Gatekeeper: {E(rv.get("recorded_as") or "hold")}</span>' + (f'<span class="pill">{E(why[:220])}</span>' if why else "")
    fixed = ""
    if fv:
        fx = (fv.get("must_fix") or [""])[0]
        fixed = f'<p class="small muted" style="margin:10px 0 0"><b>Why the first version failed:</b> {E(fx[:420])}{"&hellip;" if len(fx) > 420 else ""} The drafter was sent back once with that list and the revised note passed. The text below is the revised one.</p>'
    cl = ""
    if h.get("csm_must_check"):
        cl = '<p class="checklist-head"><b>CSM must check before sending:</b></p><ol class="checklist">' + "".join(f"<li>{E(c)}</li>" for c in h["csm_must_check"]) + "</ol>"
    head = (f'<div class="mail-head"><dl><div><dt>To</dt><dd>{E(to)}</dd></div><div><dt>Subject</dt><dd><b>{E(h.get("subject", ""))}</b></dd></div>'
            f'<div><dt>Account</dt><dd>{E(h.get("account_id", ""))} ({E(h.get("segment", "").replace("_", " "))})</dd></div><div><dt>Play</dt><dd>{E(h.get("play", ""))}</dd></div></dl></div>')
    return f'<div class="mail" style="margin-bottom:26px">{head}<div class="mail-body">{E(dr["body"])}</div>{cl}<div class="verdict">{badges}</div>{fixed}</div>'

def drafts_section(ex, av):
    cards = "".join(draft_card(d) for d in av["drafts"])
    if av["drafts"] and not any(d["first"] for d in av["drafts"]): cards = '<p class="small muted">This run kept no record of a draft failing its first check, so no first fail is shown.</p>' + cards
    return f"""<span class="eyebrow">Drafts</span>
<h2>The drafts the engagement-drafter wrote, and what the checkers said</h2>
<p class="lede">These were written by the engagement-drafter, a model agent, from the fact sheet and the account&rsquo;s signals, and then read by the evidence-verifier. Nothing was sent: an internal note is never sent, and the one email shows the gatekeeper&rsquo;s own review. Names and addresses are invented.</p>
<div class="notice" style="margin-top:0">The drafter weighs the playbook against the account instead of filling it in. Where the playbook&rsquo;s opening question would have read badly for this customer, it says so in the plan file and writes something else.</div>
{cards}"""


def agent_notes(av):
    """Works / still-rough notes that come from the agents' own saved files. Each is printed only if the file shows it."""
    works, rough = [], []
    for d in av["drafts"]:
        if d["first"] and d["verdict"] and d["verdict"]["verdict"] == "pass":
            fx = (d["first"].get("must_fix") or [""])[0]
            fx = fx.split(": ", 1)[1] if ": " in fx else fx
            works.append(("The verifier stopped a draft that claimed more than the facts showed",
                f"The first version of the note for {E(d['head'].get('account_id', ''))} failed: &ldquo;{E(fx[:260])}{'&hellip;' if len(fx) > 260 else ''}&rdquo; The drafter fixed it once and the verifier passed the revised note."))
    dis = [r for r in av["reviews"] if not r.get("agrees")]
    for r in dis[:2]:
        rough.append((f"{E(r['account_name'])} is {E(r['computed_status'].replace('_', ' '))} by the formula, and the reviewer would call it {E(r['proposed_status'].replace('_', ' '))}",
            f"{E(r['status_reason'])} The status rules count only a risk band, an open P1 ticket, a high-severity adoption signal and expansion evidence, so a relationship gap can sit under Green. The pack shows both and changes nothing; the CSM decides."))
    for d in av["drafts"]:
        rv = d["review"]
        if rv:
            flags = [c for c in rv.get("checks", []) if c["result"] != "ok" and c.get("reason")]
            if flags:
                rough.append(("A clean, verified email is still held, and not every hold reason is a real problem",
                    "The gatekeeper recorded <b>hold</b> for the one email: " + "; ".join(E(c["id"] + ": " + c["reason"][:150]) for c in flags[:3]) + ". Some of these (a past date the email quotes from the customer&rsquo;s own data) are over-cautious, and the country list is the company&rsquo;s to set. Nothing can be sent in this setup anyway."))
        if "vans off the road" in d["body"] and d["verdict"] and d["verdict"]["verdict"] == "pass":
            rough.append(("A verifier can pass a phrase the facts do not back",
                "The draft to a taxi firm says &ldquo;vans off the road&rdquo;. Nothing on file says what vehicles they run, and the verifier passed it. A person reading the draft catches this; the checks do not."))
    return works, rough

def example_index_page(ex):
    kind, co = ex["kind"], ex["company"]; run = ex["run"]; t = ex["digest_text"]
    CTX.update(cur=kind, what="index", depth=2)
    av = agent_view(ex)
    steps = [lab for lab, rc in ex["steps"] if rc == 0]
    ans = dict(ex["cfg"]["answers"])
    # top actions
    sec = re.search(r"\*Top 7 actions\*[^\n]*\n(.*?)\n\n", t, re.S)
    top = [l for l in (sec.group(1).splitlines() if sec else []) if re.match(r"\d+\.", l)][:3]
    strip_n = re.compile(r"^\d+\.\s*")
    top_html = "".join("<li>" + slack_inline(strip_n.sub("", l)) + "</li>" for l in top)
    st = ex["status"]
    tiles = ""
    if st: tiles = "".join(f'<div class="stat"><b>{v}</b><span>{lab}</span></div>' for v, lab in ((st[0], "red"), (st[1], "yellow"), (st[2], "green + expansion"), (st[3], "green")))
    inputs = "".join(f'<div class="card" style="margin-bottom:16px"><h3>{title}</h3><p class="small muted"><code>{E(rel.split("data/inbox/")[1])}</code>. {note}</p>{csv_table(run / rel, cols, filt, lim)}</div>' for title, rel, cols, filt, lim, note in ex["inputs"])
    rough = rough_notes(ex); caught = caught_notes(ex)
    if av:
        aw, ar = agent_notes(av)
        caught = caught + aw
        rough = [r for r in rough if not r[0].startswith(("Plain-words warnings need a reader", "A contact with no name"))] + ar
    rough_html = "".join(f'<div class="card"><span class="tag wip" style="margin:0 0 8px">still rough</span><h3>{a}</h3><p>{b}</p></div>' for a, b in rough) or '<p class="muted">Nothing rough was found by the checks this page runs on its own output.</p>'
    caught_html = "".join(f'<div class="card"><span class="tag code" style="margin:0 0 8px">works</span><h3>{a}</h3><p>{b}</p></div>' for a, b in caught)
    fs = ex["log"].get("fact sheet", "")
    fs_lines = [l for l in fs.splitlines() if re.match(r"\s*F\d+\s", l) and "NOT customer-safe" not in l][:9]
    fs_head = fs.splitlines()[0] if fs else ""
    nplay = sum(1 for l in fs.splitlines() if "NOT customer-safe" in l)
    plays = ""
    for pl in ex["plays"]:
        txt = ex["log"].get(f"play {pl}", "")
        plays += f'<details class="play"><summary><code>{E(pl)}</code>, rendered in {E(co)}&rsquo;s words</summary><div class="mono-block">{E(txt.strip())}</div></details>'
    why = ex["log"].get(ex["why_label"], "")
    why = why.split("\nWhat the status does not count")[0].strip() if why else ""
    whom = re.match(r"([^\n]+) is ", why)
    seg = ans.get("segment", "")
    if av:
        pl = av["plan"].get("accounts") or []
        notice_html = (f'<div class="notice" style="margin-top:0"><b>What was and was not run.</b> Run for real: set-up, ingest, metrics, every trigger script, ranking, status, the board and the digest ({len(steps)} script steps). <b>Then the model agents were played</b>, each as a separate Claude agent reading the same files and running the same scripts, in the daily-scan order: signal-triage, transcript-reader, adoption-monitor, risk-sentinel, expansion-scout, the quiet-risk review, account-reviewer, briefing-writer, engagement-drafter, evidence-verifier and send-gatekeeper. '
            f'To keep the run short, the account-reviewer read {len(av["reviews"])} of the {len(pl)} accounts its plan named and the drafter wrote for the top accounts only. <b>Not run:</b> the change-watcher, and every outward write (Slack, Gmail, Gainsight, Salesforce): they are parked, and nothing was sent. What the agents wrote is saved in <code>showcase/examples/agent_runs/{kind}</code> and nothing is hand-written into these pages.</div>')
        agents_html = f'<section><div class="wrap"><span class="eyebrow">Agents</span><h2>What the model agents added</h2><p class="lede">The scripts propose; the agents read what a script cannot (a customer&rsquo;s own words, whether a note explains a drop) and write the signals, a second opinion on each account, and the plain-words opening of the digest.</p>{agent_section(ex, av)}</div></section>'
        drafts_html = drafts_section(ex, av)
    else:      # no saved agent run for this example: say so; nothing is made up
        notice_html = f'<div class="notice" style="margin-top:0"><b>What was and was not run.</b> Run for real: set-up, ingest, metrics, every trigger script, ranking, status, the board and the digest ({len(steps)} script steps). <b>Not run:</b> the model agents, so this is the scripts&rsquo; reading with no judgement layer and no drafts. Save a run with <code>showcase/examples/save_agent_run.py</code> to show them.</div>'
        agents_html = ""
        drafts_html = '<span class="eyebrow">Drafts</span><h2>No drafts in this sample</h2><p class="lede">Drafts are written by the engagement-drafter, a model agent, which was not run for this sample. None are made up.</p>'
    body = sample_head(ex["title"],
        f"A sample of what the pack makes of {ex['count']}: {E(ex['words'])} instead of seats. " + ("Run on the current pack: the scripts, then the model agents in the daily-scan order, then laid out here. " if av else "Run on the current pack with its scripts only, then laid out here. ") + "It shows the pack on a business like this, rough edges included.",
        f"A throwaway copy of the pack, set up for {co} by the scripted set-up interview and then run with <code>showcase/examples/run_example.py {kind}</code>; the exports come from <code>showcase/examples/gen_{kind}.py</code>. Run date {fmt_date(ex['date'])}.")
    body += f"""
<section style="border-top:0;padding-top:8px"><div class="wrap">
{notice_html}
<div class="grid g2" style="margin-top:20px">
<div class="card"><h3>The company</h3><p><b>{co}</b> sells {ex['sells']}</p><p class="small muted">Set up in the CSM&rsquo;s own words: it counts <b>{E(ex['words'])}</b>; white glove is decided by <code>{E(seg)}</code>; competitors and the weekly brief come from set-up too.</p></div>
<div class="card"><h3>Where to look</h3><p><a href="digest.html">The daily digest</a>: the seven actions, with evidence.<br><a href="board.html">The account board</a>: every account by status.<br><a href="#drafts">Drafts</a> and the <a href="#brief">weekly brief</a>: what was and was not produced.</p></div>
</div>
</div></section>

<section><div class="wrap">
<span class="eyebrow">Input</span>
<h2>What this CSM&rsquo;s export looks like</h2>
<p class="lede">Real exports are not the pack&rsquo;s own format. These are the files, with only a few rows each, as the pack read them.</p>
{inputs}
</div></section>

<section><div class="wrap">
<span class="eyebrow">Output</span>
<h2>What the pack made of it</h2>
<div class="stats">{tiles}</div>
<p style="margin-top:20px"><b>The top of the digest</b> (<a href="digest.html">all seven, with evidence</a>):</p>
<ol class="top-mini">{top_html}</ol>
<p style="margin-top:20px"><b>Why one account has its status</b> (the output of <code>why.py</code>, no model; <a href="board.html">the board</a> has every account):</p>
<div class="mono-block">{E(why)}</div>
</div></section>

{agents_html}

<section id="drafts"><div class="wrap">
{drafts_html}
</div></section>

<section id="brief"><div class="wrap">
<span class="eyebrow">Weekly brief</span>
<h2>Not assessed in this sample</h2>
<p class="lede">The competitive brief comes from the separate sentinel app, which needs feeds it can fetch. This copy ran without one, and the digest says so (&ldquo;no brief this week&rdquo;). The <a href="../brief.html">Tallyroot sample</a> shows a brief and how a card meets accounts.</p>
</div></section>

<section><div class="wrap">
<span class="eyebrow">Honest check</span>
<h2>What works, and what still looks rough</h2>
<p class="lede">Each note below is printed by this site&rsquo;s build only if the run&rsquo;s own output still shows it, and quotes that output.</p>
<h3>Works</h3><div class="grid g2">{caught_html}</div>
<h3 style="margin-top:28px">Still rough</h3><div class="grid g2">{rough_html}</div>
</div></section>

<section><div class="wrap">
<h2>Run it yourself</h2>
<p>From the repository: <code>python3 showcase/examples/run_example.py {kind} &lt;folder&gt;</code> makes the throwaway copy and runs the steps; the exports are regenerated each time from <code>showcase/examples/gen_{kind}.py</code>, with a fixed seed. Every name and address is invented.</p>
</div></section>
"""
    return page(f"Sample: {co}", body, 2, "samples/index.html", company=co)

# ---- sample meeting deck: a meeting deck (kind meeting) the engagement-drafter wrote on an example company, from a stored agent run
# (showcase/examples/agent_runs/meeting_decks). Same rule as the decks page: the build lays out what the agent and the scripts wrote.
MEETING_RUN = HERE / "examples" / "agent_runs" / "meeting_decks"
PURPOSE_WORDS = {"kickoff": "kickoff", "success_plan_review": "success-plan review", "renewal_prep": "renewal-prep conversation (no commercial terms)",
                 "exec_reconnect": "exec reconnect", "onboarding_check": "onboarding check"}

def meeting_decks_page():
    meta = rj(MEETING_RUN / "RUN.json"); cards = []
    for d in meta["decks"]:
        spec = rj(MEETING_RUN / "decks" / f"{d['stem']}.deck.json")
        vd = rj(MEETING_RUN / "drafts" / (Path(d["draft"]).stem + ".verdict.json"))
        ff = MEETING_RUN / "drafts" / (Path(d["draft"]).stem + ".first-fail.verdict.json")
        n = len(spec["slides"])
        shots = "".join(f'<a href="meeting_deck_files/decks/{E(d["stem"])}-{i}.png"><img src="meeting_deck_files/decks/{E(d["stem"])}-{i}.png" alt="Slide {i} of {n}: {E(s["heading"])}" loading="lazy" style="width:100%;height:auto;border:1px solid var(--line);border-radius:8px;display:block"></a>' for i, s in enumerate(spec["slides"], 1))
        fail_note = ""
        if d["first_fail"] and ff.is_file():
            mf = rj(ff).get("must_fix", [])
            fail_note = ('<p class="small muted"><span class="badge fail">First check: fail</span> The verifier stopped the first version: <i>' + E((mf[0] if mf else "")[:300]) +
                         f'&hellip;</i> The drafter revised it once and the verifier then passed the version shown. <a href="meeting_deck_files/drafts/{E(Path(d["draft"]).stem)}.first-fail.verdict.json">The first verdict</a>.</p>')
        links = " &middot; ".join(f'<a href="meeting_deck_files/{h}">{t}</a>' for h, t in (
            (f"decks/{d['stem']}.pptx", "Download .pptx (customer copy)"), (f"decks/{d['stem']}.pdf", "Download PDF"), (f"decks/{d['stem']}.deck.json", "Deck spec (what the agent wrote)"),
            (f"drafts/{d['draft']}", "The cover note it goes with"), (f"plans/{d['account_id']}.plan.md", "The agent&rsquo;s plan"), (f"drafts/{Path(d['draft']).stem}.verdict.json", "Verifier verdict")))
        cards.append(f"""<div class="draft-block"><h2>{E(d['name'])} ({E(d['company'])}): {n} slides, {E(PURPOSE_WORDS.get(d['purpose'], d['purpose']))}</h2>
<p><span class="badge pass">Verifier: {E(vd['verdict'])}</span> <span class="badge info">Held for the CSM: never sent</span></p>
<p><b>What it is for.</b> {E(spec['intent'])}</p>
<p class="muted"><b>Why this shape.</b> {E(spec['why_this_shape'])} <b>Left out on purpose:</b> {E(spec['left_out'])}</p>
{fail_note}
<div class="grid g3" style="margin:14px 0">{shots}</div>
<p class="small">{links}</p>
<p class="provenance small"><b>Source:</b> <code>decks/{E(d['stem'])}.deck.json</code> written by the engagement-drafter; laid out by <code>scripts/render_deck.py</code>; previews by <code>scripts/deck_previews.py</code>; verdict recorded by the evidence-verifier.</p></div>""")
    body = sample_head("A meeting deck the agent drafts",
        "A meeting deck is what the CSM puts on the screen during a call: five to eight slides for one purpose, asking the customer more than it tells them. Every word is the engagement-drafter&rsquo;s; the pack&rsquo;s scripts only compute the figures, check the deck and lay it out. Nothing here was sent.",
        "<code>showcase/examples/agent_runs/meeting_decks</code> in the pack: the deck spec, the plan, the cover note and the verdicts, as the agents and scripts made them.")
    body += f"""<section style="border-top:0;padding-top:0"><div class="wrap">
<div class="notice" style="margin-top:0"><b>How this was made, plainly.</b> A person asked for each the way a CSM would with <code>/prep &lt;account&gt; meeting &lt;purpose&gt;</code> (for example <code>meeting renewal</code>), as a demonstration: nothing schedules a meeting deck. The CSM names one of five purposes (kickoff, success-plan review, renewal-prep conversation, exec reconnect, onboarding check), and the drafter weighs the request like any deck: it may decline when the facts cannot support the purpose. One is on the invented Marrowlake data (a company that prices per device) and two are on the seat-priced Tallyroot demo, so the examples are not all the same company. Each card shows the first verdict where the verifier stopped the first version. The agent chose the slides and wrote every word; the evidence-verifier checked it. The renewal-prep purpose carries no price, discount, contract, term or renewal date, and the renderer refuses those words. The slides use the pack&rsquo;s neutral default look. The customer and everyone in it are invented; this page shows only the customer copy, never the CSM&rsquo;s copy with notes and evidence. More decks: <a href="decks.html">Decks the agents draft</a>.</div>
{''.join(cards)}
</div></section>"""
    return page("Sample meeting deck", body, 1, "samples/index.html", desc="Customer-meeting decks written by the engagement-drafter on fictional companies, checked by the evidence-verifier.")

# ---- sample leave-behind deck: a leave-behind (kind leave_behind) the engagement-drafter wrote on an example company, from a stored agent run
# (showcase/examples/agent_runs/leave_behind). Same rule: the build lays out what the agent and the scripts wrote.
LEAVE_RUN = HERE / "examples" / "agent_runs" / "leave_behind"

def leave_behind_page():
    meta = rj(LEAVE_RUN / "RUN.json"); cards = []
    for d in meta["decks"]:
        spec = rj(LEAVE_RUN / "decks" / f"{d['stem']}.deck.json")
        vd = rj(LEAVE_RUN / "drafts" / (Path(d["draft"]).stem + ".verdict.json"))
        ff = LEAVE_RUN / "drafts" / (Path(d["draft"]).stem + ".first-fail.verdict.json")
        n = len(spec["slides"])
        shots = "".join(f'<a href="leave_behind_files/decks/{E(d["stem"])}-{i}.png"><img src="leave_behind_files/decks/{E(d["stem"])}-{i}.png" alt="Slide {i} of {n}: {E(s["heading"])}" loading="lazy" style="width:100%;height:auto;border:1px solid var(--line);border-radius:8px;display:block"></a>' for i, s in enumerate(spec["slides"], 1))
        fail_note = ""
        sf = LEAVE_RUN / "drafts" / (Path(d["draft"]).stem + ".second-fail.verdict.json")
        if d["first_fail"] and ff.is_file():
            mf = rj(ff).get("must_fix", [])
            more = ""
            if sf.is_file():
                more = (f' The revision was stopped too (<a href="leave_behind_files/drafts/{E(Path(d["draft"]).stem)}.second-fail.verdict.json">second verdict</a>), and the pack drops a draft after two fails, so the drafter wrote a fresh one from the facts: the version shown, which the verifier passed.')
            else: more = " The drafter revised it once and the verifier then passed the version shown."
            fail_note = ('<p class="small muted"><span class="badge fail">First check: fail</span> The verifier stopped the first version: <i>' + E((mf[0] if mf else "")[:300]) +
                         f'&hellip;</i>{more} <a href="leave_behind_files/drafts/{E(Path(d["draft"]).stem)}.first-fail.verdict.json">The first verdict</a>.</p>')
        links = " &middot; ".join(f'<a href="leave_behind_files/{h}">{t}</a>' for h, t in (
            (f"decks/{d['stem']}.pdf", "Download PDF (the file the CSM sends)"), (f"decks/{d['stem']}.pptx", "Download .pptx (customer copy)"), (f"decks/{d['stem']}.deck.json", "Deck spec (what the agent wrote)"),
            (f"drafts/{d['draft']}", "The cover note it goes with"), (f"plans/{d['account_id']}.plan.md", "The agent&rsquo;s plan"), (f"drafts/{Path(d['draft']).stem}.verdict.json", "Verifier verdict")))
        cards.append(f"""<div class="draft-block"><h2>{E(d['name'])} ({E(d['company'])}): {n} slides</h2>
<p><span class="badge pass">Verifier: {E(vd['verdict'])}</span> <span class="badge info">Held for the CSM: never sent</span></p>
<p><b>What it is for.</b> {E(spec['intent'])}</p>
<p class="muted"><b>Why this shape.</b> {E(spec['why_this_shape'])} <b>Left out on purpose:</b> {E(spec['left_out'])}</p>
{fail_note}
<div class="grid g3" style="margin:14px 0">{shots}</div>
<p class="small">{links}</p>
<p class="provenance small"><b>Source:</b> <code>decks/{E(d['stem'])}.deck.json</code> written by the engagement-drafter; laid out by <code>scripts/render_deck.py</code>; previews by <code>scripts/deck_previews.py</code>; verdict recorded by the evidence-verifier.</p></div>""")
    body = sample_head("A leave-behind the agent drafts",
        "A leave-behind is what a customer keeps and reads alone: three to six slides that make sense with nobody presenting, delivered as a PDF the CSM sends. Every word is the engagement-drafter&rsquo;s; the pack&rsquo;s scripts only compute the figures, check the deck and lay it out. Nothing here was sent.",
        "<code>showcase/examples/agent_runs/leave_behind</code> in the pack: the deck spec, the plan, the cover note and the verdicts, as the agents and scripts made them.")
    body += f"""<section style="border-top:0;padding-top:0"><div class="wrap">
<div class="notice" style="margin-top:0"><b>How this was made, plainly.</b> A person asked for it the way a CSM would with <code>/prep &lt;account&gt; leave-behind</code>, as a demonstration: nothing schedules a leave-behind. The drafter weighs the request like any deck and may decline when there is nothing worth leaving. The pack holds no record of meetings, so a leave-behind retells one only when the CSM says what it covered; here no meeting was given, so none is retold. This one is on the invented Streamwell data (a company that prices on usage volume). The agent chose the slides and wrote every word; the evidence-verifier checked it. The renderer refuses a slide that is only a heading, wording that points at a presenter or notes, and commercial wording. The slides use the pack&rsquo;s neutral default look. The customer and everyone in it are invented; this page shows only the customer copy, never the CSM&rsquo;s copy with notes and evidence. More decks: <a href="decks.html">Decks the agents draft</a> and <a href="meeting-deck.html">a meeting deck</a>.</div>
{''.join(cards)}
</div></section>"""
    return page("Sample leave-behind", body, 1, "samples/index.html", desc="A customer leave-behind PDF written by the engagement-drafter on a fictional usage-priced company, checked by the evidence-verifier.")

# ------------------------------------------------------------------ main
def decks_only():
    """Refresh only what shows the stored deck run: the decks page and its files, and the pages that link to it."""
    global COMMIT
    r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=PACK, capture_output=True, text=True)
    COMMIT = r.stdout.strip() or "unknown"
    if not (DECK_RUN / "RUN.json").is_file(): sys.exit(f"no stored deck run in {DECK_RUN}")
    for rel, cur, what, depth, fn in (("index.html", "seat", "index", 0, index_page), ("samples/index.html", "seat", "index", 1, samples_index),
                                      ("samples/drafts.html", "seat", "drafts", 1, drafts_page), ("samples/decks.html", "seat", "decks", 1, decks_page)) + (
            (("samples/meeting-deck.html", "device", "meeting-deck", 1, meeting_decks_page),) if (MEETING_RUN / "RUN.json").is_file() else ()) + (
            (("samples/leave-behind.html", "usage", "leave-behind", 1, leave_behind_page),) if (LEAVE_RUN / "RUN.json").is_file() else ()):
        CTX.update(cur=cur, what=what, depth=depth); (HERE / rel).write_text(fn(), encoding="utf-8")
    if (MEETING_RUN / "RUN.json").is_file():
        md = HERE / "samples/meeting_deck_files"
        if md.exists(): shutil.rmtree(md)
        shutil.copytree(MEETING_RUN, md, ignore=shutil.ignore_patterns("RUN.json", "*.csm.pptx"))
    if (LEAVE_RUN / "RUN.json").is_file():
        ld = HERE / "samples/leave_behind_files"
        if ld.exists(): shutil.rmtree(ld)
        shutil.copytree(LEAVE_RUN, ld, ignore=shutil.ignore_patterns("RUN.json", "*.csm.pptx"))
    dd = HERE / "samples/deck_files"
    if dd.exists(): shutil.rmtree(dd)
    shutil.copytree(DECK_RUN, dd, ignore=shutil.ignore_patterns("RUN.json", "*.csm.pptx"))
    print(f"built the decks page and 3 linking pages (pack commit {COMMIT})")

SAMPLE_NOTE = ('<p id="stale" class="sample-note" role="note"><strong>Sample week.</strong> Fictional demo data for a fixed week, '
               'so this page never shows an out-of-date warning. A real brief shows one when it is a week or more old.</p>')


def sample_brief_pages(dst):
    """Make the mirrored brief pages right for the showcase: Get started goes to the showcase's own start page,
    and the browser-clock out-of-date banner is replaced by a neutral note (the demo week is pinned, the viewer's date is not)."""
    for f in Path(dst).rglob("*.html"):
        t = f.read_text(encoding="utf-8")
        t = t.replace("../../docs/SETUP_GUIDE.md", "../../start.html")
        t = re.sub(r'<p id="stale"[^>]*hidden></p>', SAMPLE_NOTE, t)
        t = re.sub(r"<script>\(function\(\)\{var el=document\.getElementById\('stale'\).*?</script>", "", t, flags=re.S)
        f.write_text(t, encoding="utf-8")


def main():
    global COMMIT
    ap = argparse.ArgumentParser()
    ap.add_argument("--decks-only", action="store_true", help="rebuild only the decks page, its files and the pages that link to it (needs no run copies)")
    ap.add_argument("--static-only", action="store_true", help="rebuild the pages that need no run copy (and the 404), and make tables keyboard-scrollable on the committed samples")
    ap.add_argument("--profiles-only", action="store_true", help="rebuild only the run-profiles page and the pages that link to it (needs no run copies; reads examples/profile_samples.json)")
    ap.add_argument("--run", required=False, help="a copy of the pack on which the demo steps were run")
    ap.add_argument("--refresh-brief", action="store_true", help="also replace samples/brief/ with the copy's mirrored brief pages (default: keep the committed pages)")
    ap.add_argument("--example", action="append", default=[], help="device=<folder> and usage=<folder>: copies made by showcase/examples/run_example.py")
    a = ap.parse_args()
    if a.static_only: return static_only()
    if a.decks_only: return decks_only()
    if a.profiles_only: return profiles_only()
    if not a.run: sys.exit("--run is required (or --decks-only)")
    run = Path(a.run).resolve()
    exs = {}
    for e in a.example:
        k, _, f = e.partition("=")
        if k not in EXAMPLES or not f: sys.exit(f"--example takes device=<folder> or usage=<folder>, not {e!r}")
        exs[k] = _read_example(k, f)
    if set(exs) != set(EXAMPLES): sys.exit("both --example device=<folder> and --example usage=<folder> are needed (the pages link to each other)")
    r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=PACK, capture_output=True, text=True)
    COMMIT = r.stdout.strip() or "unknown"
    out = HERE
    (out / "samples").mkdir(exist_ok=True)
    pages = {}
    def build(rel, cur, what, depth, fn, *args):
        CTX.update(cur=cur, what=what, depth=depth); pages[rel] = fn(*args)
    CTX.update(cur="seat", what="index", depth=0)
    pages.update({"index.html": index_page(), "setup.html": setup_page(), "how-it-works.html": how_page(), "guardrails.html": guardrails_page(), "start.html": start_page(), "improvements.html": improvements_page(), "updates.html": updates_page(),
                  "limits.html": limits_page()})
    if PROFILE_SAMPLES.is_file(): pages["profiles.html"] = profiles_page()
    build("samples/index.html", "seat", "index", 1, samples_index)
    build("samples/digest.html", "seat", "digest", 1, digest_page, run)
    build("samples/board.html", "seat", "board", 1, board_page)
    build("samples/drafts.html", "seat", "drafts", 1, drafts_page)
    build("samples/brief.html", "seat", "brief", 1, brief_page)
    if (DECK_RUN / "RUN.json").is_file(): build("samples/decks.html", "seat", "decks", 1, decks_page)
    if (MEETING_RUN / "RUN.json").is_file(): build("samples/meeting-deck.html", "device", "meeting-deck", 1, meeting_decks_page)
    if (LEAVE_RUN / "RUN.json").is_file(): build("samples/leave-behind.html", "usage", "leave-behind", 1, leave_behind_page)
    for k, ex in exs.items():
        (out / "samples" / k).mkdir(exist_ok=True)
        build(f"samples/{k}/index.html", k, "index", 2, example_index_page, ex)
        build(f"samples/{k}/digest.html", k, "digest", 2, digest_page, run, ex)
        build(f"samples/{k}/board.html", k, "board", 2, board_page, ex)
    for rel, text in pages.items(): (out / rel).write_text(text, encoding="utf-8")
    shutil.copy(run / "site/board.html", out / "samples/board-page.html")
    for k, ex in exs.items():
        txt = (ex["run"] / "site/board.html").read_text(encoding="utf-8")
        src = AGENT_RUNS / k / "draft_files"
        if src.is_dir():        # the board links to the drafts the agents wrote: serve them beside the page
            dst_d = out / f"samples/{k}/draft_files"
            if dst_d.exists(): shutil.rmtree(dst_d)
            shutil.copytree(src, dst_d, ignore=shutil.ignore_patterns("*.verdict.json", "*.review.json", "*.send_request.json"))
            txt = txt.replace("../drafts/", "draft_files/")
        (out / f"samples/{k}/board-page.html").write_text(txt, encoding="utf-8")
    if (DECK_RUN / "RUN.json").is_file():   # the decks page links to the customer copies and the agent files beside it
        dd = out / "samples/deck_files"
        if dd.exists(): shutil.rmtree(dd)
        shutil.copytree(DECK_RUN, dd, ignore=shutil.ignore_patterns("RUN.json", "*.csm.pptx"))
    if (MEETING_RUN / "RUN.json").is_file():   # the meeting-deck page's files: customer copies and the agent's files, never the CSM copy
        md = out / "samples/meeting_deck_files"
        if md.exists(): shutil.rmtree(md)
        shutil.copytree(MEETING_RUN, md, ignore=shutil.ignore_patterns("RUN.json", "*.csm.pptx"))
    if (LEAVE_RUN / "RUN.json").is_file():   # the leave-behind page's files: customer copies and the agent's files, never the CSM copy
        ld = out / "samples/leave_behind_files"
        if ld.exists(): shutil.rmtree(ld)
        shutil.copytree(LEAVE_RUN, ld, ignore=shutil.ignore_patterns("RUN.json", "*.csm.pptx"))
    dst = out / "samples/brief"
    if a.refresh_brief or not dst.exists():
        if dst.exists(): shutil.rmtree(dst)
        shutil.copytree(run / "site/brief", dst, ignore=shutil.ignore_patterns("MIRROR.json"))
    sample_brief_pages(dst)
    (out / "404.html").write_text(not_found_page(), encoding="utf-8")
    print(f"built {len(pages) + 2 + len(exs)} pages into {out} (pack commit {COMMIT})")

if __name__ == "__main__":
    main()
