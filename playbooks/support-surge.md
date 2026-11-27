# support-surge: Tickets rising

| | |
|---|---|
| Message type | service |
| Automatic sending | eligible once the CSM has graduated the class and legal has signed; until then every message is held as a draft |

*Words in double curly brackets are filled from config/company.json when the play is read. To read the filled version: `python3 scripts/render_playbook.py <play>`.*

## Trigger
T-05 context, used by an analyst who already has a signal

## Goal
Ask the customer one question about what changed, when tickets are rising.

## Check first
- The dated ticket counts on the fact sheet (shadow context only).
- Any open P1 or P2: if one exists, use support-escalation first and send nothing here.
- A known cause such as a rollout or an app release; if known, do not ask.

## Steps for the CSM
1. Look at the tickets: one incident or a pattern?
2. Ask one question: what changed on their side recently.
3. Offer a short call only if they want one.

## Internal tasks
- Timeline entry.
- The CSM logs: the counts used, the answer, the date.

## Draft template
A starting point, not a script. Use the account's own facts; leave out any line you cannot evidence.

```text
Subject: A question about recent {{core_product}} tickets

Hi {{first_name}},

{{topic}} I would like to make sure your team is not stuck on anything.

Has anything changed on your side recently, such as a new rollout or a change to settings? A line or two is plenty.

{{csm_name}}
Customer Success, {{company}}
```

## Do not
- Do not write a signal or change a status from the trend alone.
- Do not guess a cause or blame a release.
- No pitch while any P1 is open.

## Exit condition
The customer has answered and any ticket pattern is handed to support, or the question is recorded as unanswered.
