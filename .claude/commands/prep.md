---
<<<<<<< HEAD
description: Prepare for one account - a prep sheet (the default), a business review outline (qbr), its renewal position (renewal), a first look at a new account (onboard), a customer-meeting deck (meeting), a leave-behind PDF the customer reads alone (leave-behind), or a deck in Canva (deck).
argument-hint: <account id or name> [qbr|renewal|renewal plan|handover [to: <name>]|onboard|onboard plan|deck|leave-behind [covered: ...]|meeting <purpose>]
=======
description: Prep one account - a sheet, QBR, renewal, deck or meeting. Nothing is sent.
argument-hint: <account id or name> [qbr|renewal|onboard|deck|leave-behind [covered: ...]|meeting <purpose>]
>>>>>>> fd2df71c65eee73a33790aa877bf97c3fd44a485
---
Input: $ARGUMENTS

Two-word endings come first: `renewal plan` follows .claude/commands/renewal-plan.md (/renewal-plan); `onboard plan` follows .claude/commands/onboarding-plan.md; `handover` (with an optional `to: <name>` after it) follows .claude/commands/handover.md. Then look at the second-to-last word: if it is `meeting`, the last word is the purpose (so `renewal` there is a purpose, not the renewal procedure). If the word `leave-behind` (or `leave_behind`) comes right after the account, the rest of the message, after `covered:`, is the CSM's account of what a meeting covered. Otherwise the last word picks the procedure. The rest is the account. Follow that command file exactly, with the account as its argument. The old command names still work.
- no keyword: follow .claude/commands/account-prep.md (/account-prep).
- `qbr` or `review`: follow .claude/commands/qbr-prep.md (/qbr-prep).
- `onboard` or `new`: follow .claude/commands/onboard-account.md (/onboard-account).
- `renewal`: follow .claude/commands/renewal-review.md (/renewal-review) for this one account only: steps 1 to 5, with `python3 scripts/renewal_review.py --account <account id or name>`, which prints just this account and writes no monthly file.
- `meeting <purpose>` (purpose: `kickoff`, `success-plan`, `renewal`, `exec-reconnect` or `onboarding`): follow .claude/commands/meeting-deck.md (/meeting-deck). The purpose is required; without one, list the five and stop.
- `leave-behind`: follow .claude/commands/leave-behind.md (/leave-behind), passing the account and the CSM's `covered:` text if there is one, unchanged.
- `deck`: the attended Canva flow below. Only with the CSM at the screen; never from a scheduled run.
Book-level requests that name no one account: `/list` (filter the book, export recipients) follows .claude/commands/list.md; `/batch-draft` (draft requests from one approved template) follows .claude/commands/batch-draft.md; `/cover <csm>` follows .claude/commands/cover.md. Handing an expansion to the AE: `<account> ae-handoff` follows .claude/commands/ae-handoff.md.
If the name matches more than one account, list them and stop. If state/KILL_SWITCH exists, stop and say so. Internal output for the CSM only: no customer draft is created and nobody is contacted.

## deck mode (attended; the CSM is watching)
The local .pptx (and the PDF, where one was made) is always the deliverable. This mode brings one deck into the CSM's own Canva as a private design. Never in a scheduled run (the guard pauses these tools for a person: mode approve). Any kind of deck can go: engagement (2 to 4 slides), meeting (5 to 8), leave-behind (3 to 6) or review (8 to 12 numbered slides).
<today> below is the date `python3 scripts/run_date.py --date` prints (the run date, never the system clock); any "in N days" comes from the fact sheet or `python3 scripts/run_date.py --days-to <date>`, never your own count.

1. Pick the deck: decks/<today>/<account_id>-*.deck.json whose draft or note has a `.verdict.json` with verdict pass and an unchanged hash (python3 scripts/validate_outputs.py). If the account has more than one deck today (for example a review deck and an engagement deck), list them by kind with `python3 scripts/deliver.py` wording ("Review deck", "Meeting deck", "Deck") and ask which. No verified deck: say so and stop.
2. Run `python3 scripts/brand_setup.py --check`. No `canva_brand_template_id` recorded: say "the .pptx is the deliverable" and how to bring it in by hand (Canva > Create > Upload or Import the .pptx from decks/<today>/), then stop. Tools not mapped: show the lines it printed and stop.
3. Template recorded: `mcp__Canva__get-brand-template-dataset` (fields), then `mcp__Canva__create-design-from-brand-template`. Open the editing transaction with `mcp__Canva__read-design` (open_transaction true, thumbnails).
4. Fill it with `mcp__Canva__edit-design`, finalize keep_open: `replace_text` / `find_and_replace_text` for each heading, bullet, table cell and KPI line of the numbered slides (the deck JSON's text, nothing else; the CSM-only appendix and the speaker notes of a customer copy are never placed). Place up to 12 pages. If the template has fewer pages than the deck has numbered slides, place what fits and name each slide that was not placed by its number and heading, so the CSM can add it by hand or import the .pptx; never invent a page or shorten text to fit.
5. Show the CSM the preview and ask "Save this design?". Commit (`finalize: commit`) only after the CSM says yes; if the CSM declines or is unsure, `finalize: cancel`. Give the CSM the design link and the list of slides that were not placed. Never share, publish as a brand template, comment, move or delete anything.
