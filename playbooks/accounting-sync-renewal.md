# accounting-sync-renewal: accounting-sync connection expiring or expired

| | |
|---|---|
| Message type | service |
| Automatic sending | eligible once the CSM has graduated the class and legal has signed; until then every message is held as a draft |

*Example play for the demo company's own expiring item. Set-up replaces it with one play per expiring item you name (from playbooks/_templates/dependency-renewal.md).*

*Words in double curly brackets are filled from config/company.json when the play is read. To read the filled version: `python3 scripts/render_playbook.py <play>`.*

## Trigger
A-14

## Goal
Get the accounting-sync connection reconnected before it lapses, so invoices keep reaching the accounting system.

## Check first
- Exact expiry date from the record.
- Who is the {{core_product}} admin with a login to the accounting system (not the Managing Director)?
- Has a reminder already gone in the last 14 days?

## Steps for the CSM
1. Send the reminder to the admin with the how-to link.
2. If inside 7 days and no reply, call.

## Internal tasks
- Timeline entry.
- CTA 'Accounting-sync connection expiry', due before the expiry date.

## Draft template
A starting point, not a script. Use the account's own facts; leave out any line you cannot evidence.

```text
Subject: Your accounting-sync connection expires on {{date}}

Hi {{first_name}},

The accounting-sync connection for {{account_name}}'s {{core_product}} expires on {{date}}. If it lapses, invoices raised in {{core_product}} stop reaching your accounting system until it is reconnected.

Reconnecting takes a few minutes in the integration settings and needs an admin login for the accounting system. The steps are here: {{resource_link}}

Could you let me know once it is reconnected, or if you would like a hand?

{{csm_name}}
Customer Success, {{company}}
```

## Do not
- Do not send to an executive.
- Do not send twice in 14 days.

## Exit condition
The expiry date on record moves out.
