# maps-key-renewal: mapping-service API key expiring or expired

| | |
|---|---|
| Message type | service |
| Automatic sending | eligible once the CSM has graduated the class and legal has signed; until then every message is held as a draft |

*Example play for the demo company's own expiring item. Set-up replaces it with one play per expiring item you name (from playbooks/_templates/dependency-renewal.md).*

*Words in double curly brackets are filled from config/company.json when the play is read. To read the filled version: `python3 scripts/render_playbook.py <play>`.*

## Trigger
A-16

## Goal
Get the mapping-service API key renewed.

## Check first
- Expiry date.
- Admin contact.

## Steps for the CSM
1. Send the reminder with the how-to link.

## Internal tasks
- Timeline entry.

## Draft template
A starting point, not a script. Use the account's own facts; leave out any line you cannot evidence.

```text
Subject: Your mapping-service API key expires on {{date}}

Hi {{first_name}},

The mapping-service API key for {{account_name}} expires on {{date}}. After that, route planning and travel times in {{core_product}} stop working until it is renewed.

The steps are here: {{resource_link}}

{{csm_name}}
Customer Success, {{company}}
```

## Do not
- Do not send to an executive.

## Exit condition
The key's expiry date moves out.
