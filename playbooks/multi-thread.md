# multi-thread: Reach the buyer or sponsor before the renewal

| | |
|---|---|
| Message type | internal |
| Automatic sending | never sent automatically |

*Words in double curly brackets are filled from config/company.json when the play is read. To read the filled version: `python3 scripts/render_playbook.py <play>`.*

## Trigger
Green, on watch (reviewed) with Q-02 (nobody senior in touch) or Q-09 (renewal some way off, no renewal opportunity).

## Goal
Tell the AE, with the reasons and dates, that the account is green but rests on one contact and the person who signs off on the renewal (economic buyer or executive sponsor on record) has not been in touch, so the AE and CSM can reach them before the renewal.

## Check first
- The signs in the watch entry (actions/queue.json), their dates in the fact sheet's watch facts, and the reviewed signals in signals/quiet/. If the watch entry has a `check_in_to` person, the CSM may also send the green-check-in (listed in `also_plays`).
- Who is on record as Economic Buyer or Executive Sponsor, with their last activity; a successor named in csm_notes counts.
- Renewal date and whether a renewal opportunity exists, from the account record.
- Channel model: direct, partner-led, distributor or unknown; for the last three, align with the partner named in the fact sheet first.

## Steps for the CSM
1. Tell the AE which signs fired, in an internal note: at most three reasons, strongest first. {{topic}} is those reasons; every date comes from the fact sheet's watch facts, copied as written.
2. Agree who reaches the buyer or sponsor and how: an introduction through the current champion, a joint check-in, or the AE alone.
3. Plan the meeting with the sponsor (see exec-reconnect) when Q-02 is the lead reason.
4. No customer message is drafted from this play: the customer-facing step is green-check-in, if the CSM chooses it.

## Internal tasks
- Timeline entry.
- CTA for the AE: the watch entry's `step` line ("Ask the AE (<name>) to set up a call with the person who signs off on the renewal (<name>, <title>) before <renewal date>"), due by the entry's `talk_by` date (the renewal date minus the renewal window, worked out by script). When `talk_by` is not available, leave the due date out.
- Who is told: the AE (internal note, audience ae); the partner first where the channel is partner-led, distributor or unknown.
- The CSM logs: who was told, the date, the agreed route.

## Drafting guidance
There is no wording to copy here. Write the note fresh, in your own words, from the fact sheet, after weighing this guidance against your own read of the account. Where your read points somewhere else, follow it and say why in the plan.

A note to the AE: this account looks healthy, but signs from different parts of the relationship point the same way. List at most three, each from a dated watch fact. Ask to reach the person who signs off on the renewal. Propose nothing about cost or terms. For a partner-led, distributor or unknown channel, the partner hears first.
## Do not
- Never state or promise a price, discount, contract term or renewal outcome.
- Never send this to the customer or to the customer's contacts.
- Do not present the reasons as certain: each is an indicator with a date, and the reviewer may have dismissed some.
- Do not tell the AE to bypass the champion.

## Exit condition
The AE has taken it and a conversation with the buyer or sponsor is booked or held, or the reasons have cleared.
