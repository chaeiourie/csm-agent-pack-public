```json
{
  "to": "aiko.tan@larkspurfacilities.example",
  "cc": [],
  "subject": "A pattern in your customer booking tickets",
  "account_id": "001TR01010000DUMMY",
  "action_ids": ["act-001TR01010000DUMMY-E-02-2026-11-14", "act-001TR01010000DUMMY-E-05-2026-11-14"],
  "segment": "white_glove",
  "play": "access-pitch",
  "message_class": "access-pitch/v1/en",
  "deck": "decks/2026-11-14/001TR01010000DUMMY-booking-pattern.deck.json",
  "facts_used": ["F1", "F2", "F3", "F18", "F21", "F22", "F36"],
  "web_facts": [],
  "assumptions": ["Aiko is the right first contact: Champion and the raise_with contact on the E-02 action."],
  "csm_must_check": [
    "Tell the AE before sending; channel is direct, so no partner step.",
    "Decide whether to invite Hemi Fraser (Operations Director) to the session; the E-05 new-office signal is to be raised with Hemi.",
    "Review the 4-slide deck before the session; it carries one [CONFIRM] line on the new office that must be checked or removed before presenting.",
    "The deck is for presenting in person; do not attach it to this email."
  ]
}
```
---
Hi Aiko,

Your team raised 6 customer booking tickets in the last 90 days: 2 in September, 3 in October, 1 in November. I wondered whether that matches what the helpdesk sees day to day.

It also touches the objective in our success plan, Self-serve onboarding for every new starter. This guide covers the basics: Taking booking calls off the office phone, https://learn.tallyroot.example/guides/online-booking

Would half an hour together be useful to walk through those tickets and the options for Larkspur Facilities? I would bring a short view of the tickets per month.

Sam Rivera
Customer Success, Tallyroot
