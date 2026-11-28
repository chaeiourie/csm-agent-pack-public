```json
{
  "to": "rhona.cross@dunmorecoldchain.example",
  "cc": [],
  "subject": "Gateway certificate expiring 27 November 2026",
  "account_id": "MR-003",
  "action_ids": ["act-MR-003-A-14-2026-11-20"],
  "segment": "white_glove",
  "play": "telematics-gateway-certificate-renewal",
  "message_class": "telematics-gateway-certificate-renewal/v1/en",
  "deck": null,
  "facts_used": ["F1", "F2", "F3", "F5", "F8"],
  "web_facts": [],
  "assumptions": ["Rhona is the right person, or can pass this to whoever holds the certificate."],
  "csm_must_check": ["Confirm who administers Marrowlake Tracker Cloud for Dunmore; the export gives roles Champion and User only, so the recipient is a best guess.", "Confirm no reminder went in the last 14 days (no outbox record available).", "No renewal guide link is on file in config/resources.json; the email offers a walk-through instead.", "Confirm what depends on the gateway certificate before saying so to the customer."]
}
```
---
Hi Rhona,

The telematics gateway certificate on your Marrowlake Tracker Cloud account expires on 27 November 2026.

I do not want it to lapse unnoticed. If you hold it, I can go through the renewal steps with you on a short call. If someone else on your team looks after it, could you point me to them, or pass this on?

Would a short call this week work?

Jo Whitcombe
Customer Success, Marrowlake
