```json
{
  "to": "aiko.khan@driftwoodheating.example",
  "cc": [],
  "subject": "Accounting-sync connection ends on 23 November 2026",
  "account_id": "001TR00330000DUMMY",
  "action_ids": ["act-001TR00330000DUMMY-A-14-2026-11-14"],
  "segment": "scale",
  "play": "accounting-sync-renewal",
  "message_class": "accounting-sync-renewal/v1/en",
  "deck": null,
  "facts_used": ["F1", "F2", "F3", "F5", "F9", "F21", "F22"],
  "web_facts": [],
  "assumptions": ["Aiko Khan is, or can route this to, the Tallyroot Dispatch admin who holds an admin login for the accounting system."],
  "csm_must_check": ["Confirm Aiko is the right admin, or who holds the accounting login; the contact list names no admin.", "Confirm no reminder went out in the last 14 days (no outbox record available).", "If no reply within 7 days of expiry, call (playbook)."]
}
```
---
Hi Aiko,

The accounting-sync connection in Tallyroot Dispatch expires on 23 November 2026. If it is not reconnected, invoices stop reaching your accounting system.

It is reconnected in the integration settings, and it needs an admin login for the accounting system. The steps are here (about 10 minutes): https://learn.tallyroot.example/guides/reconnect-accounting-sync

Could you let me know once it is done, or if you would like me to help? If someone else holds the accounting login, please pass this on to them.

Sam Rivera
Customer Success, Tallyroot
