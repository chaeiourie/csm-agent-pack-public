---
name: deck-builder
user-invocable: false
description: The deck JSON spec, the rules the renderer enforces, and worked examples of deck shapes. Used by engagement-drafter before building any deck.
---
# Deck builder

A deck is two to four slides that let the customer see, weigh or show something an email cannot carry. Decide whether one helps before reading further; most actions need none.

1. Write `decks/<today>/<account_id>-<slug>.deck.json`, the path `python3 scripts/draft_name.py <action_id> --deck` prints (never a name of your own; WI-14). Example (invented customer and figures; use only the fact sheet's):
```json
{
  "account_id": "ACC-0003",
  "intent": "Help the team be audit-ready before the regulator's February visit, using what they already own.",
  "shape": "Prepare",
  "why_this_shape": "They named a date and a need; nothing is being sold.",
  "left_out": "Any product they do not own. The ROI figure: below the minimum for customer copy.",
  "slides": [
    {"heading": "Your team has asked for audit evidence four times in three months",
     "bullets": ["Four requests about compliance evidence since August", "Each needed a report built by hand"],
     "chart": null, "notes": "Open with their situation. Do not mention how long the report takes unless they raise it.", "evidence": ["F17"]},
    {"heading": "Three reports cover what an auditor usually asks to see",
     "bullets": ["Inspection records completed per site", "Sites missing a completed checklist", "Audit trail gaps by month"],
     "chart": null, "notes": "All available in what they own today.", "evidence": []},
    {"heading": "A working session next week gets the reports ready",
     "bullets": ["30 minutes with your admin", "Guide: Producing compliance evidence for an audit"],
     "chart": null, "notes": "One ask.", "evidence": ["F28"]}
  ]
}
```
2. Rules the renderer enforces (`python3 scripts/render_deck.py <deck.json> [--pdf]` refuses otherwise):
   - **`footer`**: write one, in every deck of every kind. It is a plain line for the customer's file saying who prepared the deck and for whom, with the CSM's name and the customer's company name exactly as the fact sheet's `deck_names` fact gives them; the renderer prints it as written and adds only the page number. No internal wording (draft, CSM, review, status, risk, score, "not sent"); no figure unless the fact is listed in `footer_evidence`. The renderer refuses a deck with no footer and refuses to render when no CSM name is on file (it says what to add: run /setup and answer csm_name, or set csm.name in config/company.json); no script ever writes a footer. Check K10 fails a missing footer, a missing or altered name, an uncited figure and internal wording;
   - `kind` is `engagement` (the default when you leave it out) for the deck beside an email; the other kinds (`review`, `meeting`, `leave_behind`) have their own slide counts in `config/deck_kinds.json` and their own guidance, which arrives with their skills. For an engagement deck: two to four slides;
   - each heading is a sentence that states the slide's point; at most four bullets of at most 25 words;
   - every number in a heading, bullet or chart appears in a fact listed in that slide's `evidence`, and that fact is customer-safe;
   - `shape` is Grow, Fix, Prove, Prepare, Decide, Recover or Composed; Grow is refused unless the fact sheet's Account status line says "Growth conversation: OPEN";
   - a chart is `{"type": "bar" or "line", "title": "...", "categories": ["Aug", "Sep"], "values": [3, 5], "unit": "tickets"}` with values copied from facts. A bar chart always starts at zero and the renderer refuses any other baseline: bar length is the quantity, so a cut-off axis exaggerates a change. A line chart starts at zero too; if the zoomed view is the point, say so: add `"axis_min": 70` and an `"axis_note"` in your own words that the slide prints (for example that the axis does not start at zero); a drop drawn from a cut-off axis is a claim you have to make plainly;
   - other slide types, for decks that have room for them: `"type": "title"` or `"section"` (heading, `subtitle`), `"agenda"` (`items`, 2 to 8, at most 12 words each), `"table"` (`{"columns": [...], "rows": [[...]]}`, 2 to 6 columns, up to 8 rows, cells of at most 15 words; a missing figure is the cell text "not available", never blank), `"kpi"` (`kpis`: up to four `{"label", "value", "note"}` tiles, each one fact), `"chart"` (a full-width chart), and `"appendix"` (the CSM's copy only, last, never in the customer file; it may cite facts that are not customer-safe, and every number still needs its fact). Every word in all of them is yours; the renderer adds only the page number.
3. Shapes, as patterns to adapt:
   - **Grow**: what we understand about your business / what your data shows / next steps / how we would do it.
   - **Fix**: what we noticed, in their numbers / the steps that resolve it / the best two or three resources / an offer of a working session. Education; no pitch.
   - **Prove**: the goals agreed / the evidence for each / what is still open / what next year could add.
   - **Prepare**: what is coming and when / where they stand today / steps and owners / where to get help.
   - **Decide**: the decision as they framed it / what each option means for their environment, stated fairly / questions worth asking any vendor / our view. Never a claim about a competitor that is not checked evidence.
   - **Recover**: what happened / what was done / what has changed / how we will check in.
   - **Composed** from mixed signals: compliance tickets, an audit date and a growth plan add up to "be audit-ready by February", a Prepare deck that happens to mention tooling, not a pitch.
4. Lead with their situation, not our product. One idea per slide.
5. Put the deck path in the draft header (`"deck": "decks/<today>/<file>.deck.json"`). In the plan, state the intent, why this shape, what you left out, and the exact number of slides. If you say "three slides" anywhere, the deck must have three.
6. Brand: run `python3 scripts/brand_setup.py --choose` and put its answer in the deck JSON as `"brand": {"source": "user_guide | canva_brand_template | default", "why": "..."}` (the checklist is in the drafter's file). The look comes from config/deck_theme.json; the rules above never change with it. A missing Canva or Figma connector never blocks the deck: the local .pptx is always built, and Canva is only for the CSM at the screen (/prep <account> deck); neither you nor the scribe touches it.
7. `render_deck.py` writes two files: `<name>.pptx` is the customer copy (empty notes pane, no evidence ids) and `<name>-INTERNAL.csm.pptx` is the CSM's copy (a red INTERNAL banner on every slide) with your speaker notes and evidence. Only the customer copy (`<name>.pptx`, or its `for-customer/` copy) may ever go to the customer; `.csm.pptx` is for the CSM only and is never attached. Put nothing in `notes` you would not show the CSM, and nothing the customer must see only in `notes`.
   The same customer copy is also written as `for-customer/<Customer name> - <deck>.pptx` (and `.pdf`) beside it: the file the CSM attaches, named for the customer and never for the account id. The id-first names stay because the morning views find a deck by them.
8. A deck is never sent automatically. Any message carrying one is held for the CSM.
9. Footer, date and look by kind (one place, UI-076). Footer: one plain line, "Prepared by <CSM> for <customer>" for review, meeting and engagement decks; for a leave-behind "A page put together by <CSM> for <customer>". The title slide's subtitle carries the as-of date, as the fact sheet gives it. A review or meeting deck with an agenda follows it with a section slide that names the first topic, and the agenda's items are numbered in their wording ("1. Where you started") with the same number leading the heading of the slide that covers it (UI-073). The renderer gives each kind its own look: the theme's own accent (review, engagement), a thin side bar (meeting) or a band across the top (leave-behind). Headings are at most 100 characters; a longer one is refused.
10. Own PowerPoint template: `python3 scripts/brand_setup.py --pptx-template <file.pptx>` (clear it with `none`). The first slide layout of that file is used for every slide; sizes, fonts and colours are still written on each run. Whether it looks right in PowerPoint needs a person with PowerPoint to open one rendered deck (W-22).

The three most likely mistakes:
0. Putting "not available" or a bare plan status ("On track") on a customer slide. A gap goes in an appendix slide or the notes, or becomes a question on the slide; a status carries its dated reading (check K13). Percentage charts use a unit of "%" and the renderer caps the axis at 100. The rule is conservative and unsure cases are refused: "unavailable", "not yet available", "TBD" and "n/a" count as not available; a status line (on track, at risk, complete) passes when it holds a figure of its own ("complete across all 12 sites", "4 points ahead of the 2026 target") or the word "reading" or "measured"; a bare year, quarter or date ("as of Q3") is not a reading; a line that ends in a question is not a status; a KPI tile with a due date must say "target" (or give the measured reading) so a goal never reads as a result.
1. Building a deck because one was possible. If an email carries it, no deck.
2. A slide count in the plan or email that differs from the deck.
3. A number on a slide with no fact id behind it.

## A Grow deck (when the fact sheet says "Growth conversation: OPEN")

A Grow deck is something the CSM presents in person and edits first. It is held for the CSM like every deck. Build it from the expansion signal the status rests on:

1. **Slide 1, their situation in their numbers**: the ticket pattern, the live share against licence, with the customer-safe count facts. Use the "by month" fact for a bar chart when the sheet has one.
2. **Slide 2, what that costs them or what is changing**: the ROI fact only if it is customer-safe, with its "assumed" and "estimated" labels kept. Growth the customer told us about on a call (a new office, hiring) may appear as one paraphrased line that starts "[CONFIRM]" for the CSM to check before presenting. Never quote the call and never write how we know.
3. **Slide 3, the option**: you may name the product the expansion signal proposes (its `product`, or the play: a licence review, a plan review), as an option to explore together and what it would change for the pattern on slide 1. No price, discount, contract term or roadmap date. For a commercial play (licence true-up, plan consolidation) say the account executive joins that conversation; where the channel is partner-led or a distributor, name the partner step first.
4. **Slide 4 (optional), one next step**: a working session, a date to propose, who should attend (the `raise_with` buyer).
- A brief opener never appears on a slide. Put the brief's question for the customer in the speaker notes of the slide it fits, reworded, with no claim about any vendor.
- If the account runs a competitor alongside by its own account (coexisting), do not characterise that product. Describe only what the customer's own tickets and numbers show.

Rules for decks with a [CONFIRM] line and for notes:
- **One [CONFIRM] line per deck**, and a heading counts as a line. It may carry growth or a need the customer stated on a call, reworded, with no number, place or date from the call. List the fact it rests on in that slide's `evidence` even though the fact is not customer-safe (the renderer only refuses figures from such facts). No other slide, heading or bullet may take that growth for granted: the deck must still make sense if the CSM deletes the line.
- **Say only what the fact says.** "A new office" is not "new starters to set up".
- **Speaker notes are for the CSM**, not customer copy: they may carry the reworded brief question and routing notes (channel, who joins), never another customer's data.
- **A count broken down by month** is written "2 in September, 3 in October", never "September 2, October 3", which reads as dates.
- When there is no customer-safe cost figure and no growth line, leave slide 2 out: three slides are fine.

## Wins
A deck that shows wins uses the Prove or Grow shape and puts the two dated readings on one slide, with the customer's own actions beside them and what is next as a question. It never claims that the company, a feature or a task caused the change: "two readings, not a cause". A win held by an open risk does not go on a slide. A reference or case-study ask never appears in a deck and is never automatic.

## The deck checklist (whenever you decide a deck helps)
The decision to make a deck stays yours. Once you have decided, work through
this in order. You never call Canva or Figma: you have local tools only. You
write the deck JSON and say which brand source applies; the CSM does the rest.
1. Brand guide: use the brand the CSM gave. If none is recorded, build the deck
   anyway with the default look, and the CSM is asked for their guide once.
2. Canva brand template: if config/deck_theme.json records a
   canva_brand_template_id, the deck is built from it. You write the same deck JSON
   and render the local file; the CSM brings it into Canva with /prep <account> deck,
   at the screen, never in a scheduled run.
3. Canva or Figma not connected: build the deck today with the default look (the
   local .pptx renderer). Never wait for, or mention as a blocker, a missing connector.
4. Default look when there is no brand guide: default design guidelines
   (theme default in config/deck_theme.json, applied by render_deck.py).
Do it with: python3 scripts/brand_setup.py --choose  (prints the source and why,
no model). Add to the deck JSON: "brand": {"source": "<user_guide | canva_brand_template | default>", "why": "<the why it printed>"}.
5. Footer: write it. Put a `"footer"` in the deck JSON: one plain line saying who prepared the deck and for whom, with both names copied exactly from the
   fact sheet's `deck_names` fact (for example "Prepared by <CSM name> for <customer company name>" is one good shape, in your own words if you prefer), no internal wording and
   no figure unless its fact is in `footer_evidence`. Then quote it in the draft's `csm_must_check` ("Confirm the deck footer reads: ...") so the CSM confirms it (D25).
   If the fact sheet says no CSM name is on file, say so and ask the CSM to add it (/setup, the csm_name answer, or csm.name in config/company.json) and re-run; never write a name yourself.
6. Checks K1 to K12 (scripts/deck_checks.py) run on every deck, so write to them: the kind's slide count (K1); an agenda whose items each
   show up in a later heading (K2); every number from a customer-safe fact the slide cites (K3); nothing in the customer copy but what a customer
   reads, no notes, no fact ids, no appendix (K4); no price, discount, contract term, roadmap date or legal wording (K5); no other customer's
   name anywhere, notes included (K6); a trend slide that cites a series fact or says "not assessed: <n> snapshots", with the same dates in the
   heading and the bars (K7); a PDF as long as the customer deck (K8); a footer you wrote with both names exactly as the fact sheet gives them, no internal wording and no uncited figure (K10); no product the customer does not own on a slide, except a Grow deck while the growth conversation is open (K11); and, for a leave-behind, no placeholder wording and a closing slide that says what happens next (K12); and no "not available" or bare plan status on a customer slide (K13). A script writes none of your words.
Then python3 scripts/render_deck.py as before. If python3 scripts/brand_setup.py --ask-line
prints a line (the look is still the default and nobody has been asked), put that line
at the end of the plan, once. Do not ask anything else about brand; you cannot ask
questions mid-run, and a missing brand is never a reason to skip the deck.
