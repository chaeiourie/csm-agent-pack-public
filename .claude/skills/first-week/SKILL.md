---
name: first-week
description: A short guide for a CSM's first week with the pack - what to run on which day, what to look at, what never happens on its own. Read when the CSM asks where to start or what to do next.
---
# First week

For the CSM. Offer this once when asked "where do I start?" or "what next?". Use the CSM's own account names from the files, never the demo's.

**Before day 1.** If the copy is still the demo, `/setup` (about 30 minutes, resumable) turns it into your company. Files you connect are extra, 10 to 20 minutes each. Short on time? `/start <your-file.csv>` with one customer list shows your own accounts and a first board in minutes, before set-up (until `/setup` it uses the demo company's wording and competitor list). Nothing is sent without you: a message is always a draft you send yourself unless you graduate a class later and the send-gatekeeper releases each message; white-glove mail is never sent.

**Day 1: see your portfolio.** Give `/start` the path of your customer list, wherever it is (if set-up told you to, say `/setup connect` first; until set-up is applied, keep your own exports out of `data/inbox`, which holds the demo's files). Or use `/connect` to add one source at a time; columns it is unsure about are shown to you as guesses to confirm, and it says what can and cannot be assessed. Then open `site/board.html` (after a run): each account's status and the evidence behind it. `/why "<account>"` explains any status in plain words. Disagree with a few: tell the assistant in your own words, for example `/tell <account> is red for me, they asked for a contract copy`.

**Day 2: what is missing.** Read the "not assessed" lines (in `state/capabilities.md`, after a run): each names a field your exports lack. Ask the assistant "which optional fields am I missing, and where do I get them?" (it runs the check for you). Fix the one that unlocks the most.

**Day 3: one real account.** `/prep <account>` for a prep sheet before a call; `/prep <account> qbr` for a review outline. Check every number against the evidence it cites.

**Day 4: the daily scan.** `/scan`; each morning after, `/today` is one page of what needs you, in the order to look. Read the digest top to bottom: the opening says what matters and why, then the actions in order. Drafts are written for you to edit and send yourself (they land in `drafts/<date>/`, after a run); the digest, `outbox/slack/<date>/digest.md`, says where each one is.

**Day 5: tell it what you did.** `/tell` on what you did with each action, in your own words. Save plans go the same way: "<account> plan is ..., owner me, due 5 Dec" fills the renewal risk register. This is what tunes the status lines and, later, the weekly `/review`.

**Weekly after that.** Monday `/scan weekly` after the brief publishes. Monthly `/scan renewals`. Friday `/review`.

**If a scheduled scan did not run** (cloud scheduled tasks only; Claude Code on the web): open the scheduled-task list. A task whose last run failed, did not run or needs input says so in the list, and its History gives the reason for a failed run. A task's own page labels a connector that needs connecting or was removed, a common reason a cloud run stalls. A scan scheduled on this computer (cron) has no such list: `/today` shows when the last scan finished; ask the assistant to show the schedule. The task list itself is yours to read; the assistant cannot see it.

**If something stops**, ask "what stopped?"; **if a code is unclear**, ask "what does R-06 mean?". You never need to type a command yourself; the assistant runs the scripts. The few steps only a person may do at a terminal (confirming who automatic emails may go to, graduating a class, applying a status tuning) say so when you reach them: open a terminal in this folder (in VS Code: Terminal, New Terminal; on a Mac: the Terminal app, then `cd` to the folder), type the line it gives you, and paste the result back here. The guides behind those answers: `.claude/skills/troubleshooting/SKILL.md` (what stopped), `docs/GLOSSARY.md` (everyday words), `.claude/skills/glossary/SKILL.md` (codes), `.claude/skills/command-reference/SKILL.md` (every script).
