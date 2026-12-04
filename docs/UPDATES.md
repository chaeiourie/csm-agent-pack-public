# Newest updates

What changed in Stuey, newest first, written for the Customer Success Manager who uses it.

## December 2026: what you log goes to your CRM

- **Your name greets you, and the pack asks before it saves to git.** If your copy is set up but your name is not saved yet, the first message of each session now reminds you once, so nothing goes out signed with the demo name. And Claude no longer saves files to git on its own: the daily scan keeps its results on the `runtime` branch through one script that saves only the scan's own files, never your other changes, and never uploads anything.

- **Choose where your logs go.** What you record with `/log` (a call, a note, a handover or a new contact) can go to Gainsight, Salesforce, both or neither: say `/log crm salesforce` (or gainsight, both, none). Gainsight gets a timeline entry; Salesforce gets one Task on the account. Nothing else in your CRM is created or changed, and until your owner switches these writes on they are only rehearsed, never sent. Gong calls are read; your notes go to Gainsight or Salesforce.

## December 2026: a week of testing as a CSM, and what we fixed

In early December the whole pack was tested the way a Customer Success Manager would use it: installing it, setting it up, running a working week (Monday plan, daily scans, Friday review, month-end renewals), preparing calls and decks, and trying to break it with messy files and planted instructions. The testers were Claude agents playing CSM personas on three different models, working on the invented demo companies.

The safety rules held throughout: nothing was sent, nothing was promised, and planted instructions were refused. What needed work was what you see every morning. These are the changes you will notice.

### Your morning view you can trust

- **Your customers and the demo's never mix.** The quick start moves the demo company out of the way before it reads your customer list.
- **"Not assessed" instead of a false Green.** An account that was not checked, or whose run stopped part-way, now says so. It never shows Green.
- **Every page says what ran and how old it is.** If a run failed or the data is stale, the board, `/today` and the digest tell you at the top.
- **Nothing urgent drops off.** High-severity actions stay on `/today` until you deal with them. Say "show the next 10 actions" to see what is queued behind the digest.
- **One date for "today", and one name for each renewal.** Every script uses the same run date and your time zone, and a renewal is called the same thing everywhere.
- **One ranked list on every surface.** The board, `/today`, the digest and the weekly page show the same order, with a plain reason for each place ("ranked #2 because ...").

### Your word counts

- **Tell it what you did, in your own words.** `/tell` (it was `/feedback`) turns a sentence like "done with Kopi Lane's renewal email" into a record, shows it to you first, and writes only on your yes. "undo" takes it back.
- **Your status call shows everywhere.** When you call an account Red or Green yourself, the board, `/why` and the digest show your call beside the computed one, and it is saved rather than kept only in your browser.
- **Log a call or a note.** `/log` records a call, a note, a new contact or a handover for one account.
- **The Friday review learns from what you actually changed.** Lessons are proposed from your real corrections, and you confirm each one.

### Better judgement on risk

- **"How do we leave?" is never Yellow.** Explicit exit, notice-period, data-export and budget-cut language now puts an account at Red on every model tested.
- **Planted text can't make an account look safer.** An instruction hidden in an email or call note can no longer lower a risk; it is reported to you as a possible injected instruction.
- **Same data, same answer.** Repeat runs on the same data now reach the same status, and quotes must match their source word for word.

### The board, drafts and decks

- **A rebuilt board.** One ranked list first, counts and "jump to account" at the top, plain words before codes, and it works on a phone and with a keyboard.
- **Held messages look held,** with the reason and what would release them.
- **Drafts are easy to find, read and act on.**
- **Decks you can show without re-checking,** in a meeting (`/prep <account> meeting <purpose>`) or as a leave-behind the customer reads alone (`/prep <account> leave-behind`).

### Set-up and day-to-day use

- **An install a non-engineer can follow.** The README's "Start here" block is copy-and-paste, says which lines go in the terminal and which in Claude Code, and `doctor.py` says in plain words what is still missing.
- **A greeting on your first message** offers the full set-up, the quick start or the demo, once.
- **The cost before the spend.** A scan shows its estimate (agent calls, dollars, minutes) and waits for your yes. `/pause` stops all scans for leave; `/resume` starts them again.
- **Run without pausing, and get the bill at the end.** If you would rather not be asked before each scan, say "yes, and don't ask again" (or `/profile`). The scan still shows its estimate, then runs; when it finishes it shows what it really used. This needs a spending cap, and `/profile confirm ask` brings the question back.
- **Scheduled runs that really run.** `/schedule` sets up the daily, weekly and monthly runs, with a spending cap.
- **Updates no longer break your set-up.** Your own settings live in files that updates never overwrite.
- **Undo set-up** and go back to the demo at any time; your exports and answers are kept, never deleted.
- **Error messages say what to do next,** and every script answers `--help`.

### New jobs it can help with

- **Handover and cover:** `/handover` builds the pack for one account, `/cover` lists a colleague's accounts while you cover them.
- **Planning:** `/renewal-plan`, `/onboarding-plan` and `/ae-handoff` (an expansion handed to the AE).
- **Working at volume:** `/list` filters your accounts and exports recipients; `/batch-draft` drafts one approved template for many accounts (never white-glove, Red or P1 accounts).
- **Your week:** `/week` shows what you did and what is coming, from your own logs.
- **For team leads:** the weekly plan ends with a renewal forecast and a five-line summary to paste to your lead.

### The weekly competitive brief

- **Fresh briefs publish on time.** A timing bug that refused about two thirds of fresh briefs is fixed.
- **Bad news about a competitor stays internal.** A breach or a regulator letter is never turned into a talk track, and a vendor's own claims are labelled "not verified".
- **Battlecards reach your prep sheets,** beside the accounts that run that vendor.
- **It finds more on its own.** Set-up proposes competitor pages for you to confirm, and the brief checks more pages on each site.

### Still to be proven

- Everything so far has run on invented companies. Live Gmail, Gainsight, Salesforce and Slack, real sends and real web search for the brief were not part of this test.
- Decks still need a check in real PowerPoint for fonts and wrapping.
- Before you trust it on real customers, run it in shadow for about two weeks and mark every item. The [honest limits](../CAVEATS.md) say more.
