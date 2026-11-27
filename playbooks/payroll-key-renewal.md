# payroll-key-renewal: payroll-sync key expiring or expired

| | |
|---|---|
| Message type | service |
| Automatic sending | eligible once the CSM has graduated the class and legal has signed; until then every message is held as a draft |

*Example play for the demo company's own expiring item. Set-up replaces it with one play per expiring item you name (from playbooks/_templates/dependency-renewal.md).*

*Words in double curly brackets are filled from config/company.json when the play is read. To read the filled version: `python3 scripts/render_playbook.py <play>`.*

## Trigger
A-15

## Goal
Get the key renewed so new starters from payroll are picked up automatically.

## Check first
- Expiry date.
- Linked low-{{live_noun}} signal (A-02)?
- Admin contact.

## Steps for the CSM
1. Send the reminder with the how-to link.
2. If A-02 is linked, say {{live_noun}} should recover after renewal; do not promise it.

## Internal tasks
- Timeline entry.
- CTA due before expiry.

## Draft template
A starting point, not a script. Use the account's own facts; leave out any line you cannot evidence.

```text
Subject: Your payroll-sync key needs renewing

Hi {{first_name}},

The payroll-sync key that links your payroll system to {{account_name}}'s {{core_product}} needs renewing ({{date}}). Until it is renewed, new starters added in payroll will not appear in {{core_product}}, and timesheets will not reach payroll.

The steps are here: {{resource_link}}

Would you like a hand with it?

{{csm_name}}
Customer Success, {{company}}
```

## Do not
- Do not send to an executive.

## Exit condition
The key's expiry date moves out.
