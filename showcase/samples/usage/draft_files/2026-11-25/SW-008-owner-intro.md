```json
{
  "to": "tom@harborview.example",
  "cc": [],
  "subject": "Who looks after Streamwell for Harborview now?",
  "account_id": "SW-008",
  "action_ids": ["act-SW-008-R-04-2026-11-25", "act-SW-008-A-04-2026-11-25"],
  "segment": "white_glove",
  "play": "champion-change",
  "message_class": "champion-change/v1/en",
  "deck": null,
  "facts_used": ["F1", "F2", "F5"],
  "web_facts": [],
  "assumptions": [],
  "csm_must_check": ["Tom's first name is not on the export: fill the greeting.", "Confirm Tom is the right person to ask; no successor is named anywhere (F3, F4).", "Do not mention the departed contact or where they went.", "No resource link is configured; none is used.", "Confirm the API call feed before any usage question goes to the customer (F13 may be a broken feed)."]
}
```
---
Hi [CONFIRM: Tom's first name],

I am writing to make sure I am speaking with the right people at Harborview Insurance. Could you tell me who now owns your Streamwell account day to day, and who should be on our list for updates?

Once I know, I would be glad to set up a short onboarding review with that person: a walk through how the account is set up and where we can help. Twenty to thirty minutes would be enough.

Would you reply with a name, or point me to the right person?

Jo Park
Customer Success, Streamwell
