```json
{
  "to": "marc@pinecrest.example",
  "cc": [],
  "subject": "A change in Pinecrest Bank's API calls",
  "account_id": "SW-016",
  "action_ids": ["act-SW-016-A-04-2026-11-25"],
  "segment": "white_glove",
  "play": "usage-drop-check",
  "message_class": "usage-drop-check/v1/en",
  "deck": null,
  "facts_used": ["F1", "F2", "F3", "F15"],
  "web_facts": [],
  "assumptions": ["Marc is the right person to ask; he is the only contact on record and his title is CTO."],
  "csm_must_check": [
    "Add the contact first name: the fact sheet has no name for this contact (greeting placeholder).",
    "Align with the AE, Dana Roy, before sending: the renewal and a competitor mention are open on this account.",
    "No resource link is on file; none is offered.",
    "Confirm nothing about renewal, price or term goes into this message."
  ]
}
```
---
Hi [CONFIRM: first name],

API calls from Pinecrest Bank fell 38.0% (2,304,727 to 1,429,662): the 30 days to 2026-11-25 against the 30 days before.

There may be a good reason, such as a planned pause or a change in how your systems send calls. If so, I would simply like to know, so that I read the numbers the right way.

If the change was not planned, I would be glad to look into it with you. Could we find a short slot in the next week or two to go through it together?

Jo Park
Customer Success, Streamwell
