# Words you will meet first

A short list for a CSM in the first week. It uses the pack's own words, in plain language. For the signal codes (R-06, Q-07, W-02 and so on) and the send-review checks, ask Claude "what does R-06 mean?" or read [`.claude/skills/glossary/SKILL.md`](../.claude/skills/glossary/SKILL.md).

| Word | What it means |
|---|---|
| **Account** | One customer company, one row in your customer list. |
| **White-glove** | An account you handle by hand. The pack reviews every white-glove account on every run, writes a bespoke prep sheet and draft, and never sends anything to it: you edit and send yourself. Set-up asks which accounts are white-glove; without a white-glove column or list, the top accounts by revenue are white-glove, and every account is when there is no revenue to rank by. |
| **Scale** | An account you handle with light touch. The pack acts only when a threshold is crossed, keeps to a weekly budget and writes short drafts from the account's own facts. Only a scale message class that you have graduated can ever go out without you reading it first. |
| **Segment** | Whether an account is white-glove or scale. |
| **Run, scan** | One pass over your accounts: the daily scan (weekdays), the weekly plan (after the weekly brief) or the monthly renewal review. Start one with `/scan`. |
| **Signal** | One piece of evidence about an account, with its source, record and date: a reason for concern (risk), for growth (expansion) or for celebration (a win). A signal never changes anything by itself. |
| **Status** | An account's red, yellow or green (or green + expansion), set by a script from its risk score and the signals you have reviewed. No agent chooses it. `/why "<account>"` explains any status. |
| **Watch** | A marker on a green account that shows several quiet signs at once (nobody shouts, the account just goes silent). It never changes the status. |
| **Win** | Good news about an account, such as rising use or a calmer support queue. It never changes the status and never claims a cause. |
| **Action** | One thing the pack suggests you do for one account, in ranked order. |
| **Draft** | A message, note or prep sheet written for you. Drafts are files for you to edit; by default nothing is sent. |
| **Held** | A draft the verifier or the send-gatekeeper stopped, or that belongs to a message class not yet graduated. It waits for you in `/review`. |
| **Verifier, send-gatekeeper** | The two checking agents. The verifier checks every claim in a draft against its evidence. The send-gatekeeper is the last check on a scale message, and its signed release is needed before anything is sent automatically. |
| **Message class** | A kind of scale message, for example a service reminder. Classes are graduated one at a time. |
| **Graduate** | To let one message class send itself after you have reviewed 20 of them unchanged. Even then, each message needs the send-gatekeeper's release, one in ten is still held as an audit sample, and legal's sign-off must be on file. Only you, at a terminal, can graduate a class (`/review graduate <class>`). |
| **Board** | The daily status page, `site/board.html` (after a run): each account's status and the evidence behind it. |
| **Digest** | The daily summary, `outbox/slack/<date>/digest.md` (after a run): what matters today and why, then the actions in order. It is a file for you; it is posted nowhere except the one alert channel an administrator allows. |
| **Brief** | The weekly competitor brief: public news about your competitors, matched to your accounts. It arrives on the day you chose at set-up. |
| **Not assessed** | A check that could not run because a field is missing from your data. It names the missing field, and nothing is guessed. See `state/capabilities.md` (after a run). |
| **Demo, Tallyroot** | The invented company and fictional customers the pack starts with, so you can look around. `/setup` replaces them with yours. |
| **Export** | A spreadsheet or CSV from your customer system. One customer list is enough to start (`/start`). |
| **Kill switch** | The file `state/KILL_SWITCH`. While it exists, everything stops. |
| **Guard, hook** | Safety checks that run before an agent uses a tool, such as sending, writing to a customer system or editing its own rules. An administrator should check them before real data is used; see the box at the top of [`CAVEATS.md`](../CAVEATS.md). |
