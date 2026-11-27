```json
{
  "to": "aiko.khan@driftwoodheating.example",
  "cc": [],
  "subject": "Accounting-sync connection expires on 23 November 2026",
  "account_id": "001TR00330000DUMMY",
  "action_ids": ["act-001TR00330000DUMMY-A-14-2026-11-14"],
  "segment": "scale",
  "play": "accounting-sync-renewal",
  "message_class": "accounting-sync-renewal/v1/en",
  "deck": null,
  "facts_used": ["F1", "F2", "F3", "F5", "F9", "F21", "F22"],
  "web_facts": [],
  "assumptions": ["Aiko Khan is the person who can reconnect it, or can pass it to the Tallyroot Dispatch admin with an accounting-system login."],
  "csm_must_check": ["Confirm Aiko is the right admin, or who at Driftwood holds the accounting-system login.", "Confirm no reminder went out in the last 14 days.", "If no reply and inside 7 days, call."]
}
```
---
Hi Aiko,

The accounting-sync connection in Tallyroot Dispatch for Driftwood Heating expires on 23 November 2026. It is reconnected in the integration settings with an admin login for the accounting system. If it lapses, invoices stop reaching the accounting system.

The steps are here, and the guide takes about 10 minutes: https://learn.tallyroot.example/guides/reconnect-accounting-sync

Could you let me know once it is reconnected, or if you would like a hand? If someone else holds the accounting login, please pass this on to them.

Sam Rivera
Customer Success, Tallyroot
