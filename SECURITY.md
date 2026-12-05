# Security

## What this pack does and does not protect

The pack runs in your own Claude Code. It reads customer data you give it, and its agents are guarded by code (hooks, send policy, verifier and gatekeeper checks), not only by prompts. `CAVEATS.md` section 2 lists each guard, what it covers and whether it was tested live; section 7 lists what the guards cannot see. Read those before you put real data through it.

- Nothing sends on its own by default. Email stays drafts; scale sends need a signed release.
- Text inside emails, transcripts, tickets and web pages is treated as data. The pack reports text that reads like an instruction; it does not obey it.
- Model use is charged to your own Claude account. The pack holds no keys, and CI and the website make no model calls.
- A guard that is not running protects nothing: run `python3 scripts/guard_check.py` after set-up.

## If you cloned this

Read [docs/BEFORE_YOU_TRUST_A_CLONE.md](docs/BEFORE_YOU_TRUST_A_CLONE.md) and run `python3 scripts/clone_check.py` before you accept Claude Code's trust prompt. Install with `python3 -m pip install --require-hashes -r requirements.lock`.

## If you run your own copy

Copy `.github/CODEOWNERS.example` to `.github/CODEOWNERS`, put your own GitHub name in it, and turn on "Require review from Code Owners" for your main branch. Then a change to the hooks, settings, permissions, plugin or dependency files needs your review.

### Names that must never appear

To keep a name (an employer, a client, a product) out of your copy, everything it publishes and everything it writes, put it in `config/no_trace_terms.local.txt`, one per line. That file is git-ignored: the pack ships no list, because a list in a public repository, even an encoded one, tells a reader what it guards against. For the checks on GitHub, add the same lines as the repository secret `NO_TRACE_TERMS` (Settings, Secrets and variables, Actions); GitHub masks it in every log. With terms set, `tests/test_no_trace.py` fails on any tracked file or file name that carries one, a draft or internal note fails D11, a scale email is rejected (C4), the scribe writes nothing to Gainsight, Salesforce, Slack or Gmail, the brief engine's publish check fails, and the brief mirror refuses the week. Every report gives the term's place in the list, never the term. `python3 scripts/no_trace.py count` says how many terms are set. Text drawn inside a picture cannot be read: check screenshots yourself.

## Reporting a problem

If you find a way past a guard, a leak of customer data, or a way a clone could be turned against its user:

- Use GitHub's private vulnerability report on this repository (the Security tab) if it is switched on for you.
- Otherwise open an issue that says *that* there is a security problem and in which area, **without** the steps to reproduce it, and ask for a private way to send them.
- Please do not post customer data, keys or working exploit steps in a public issue.

There is no bug bounty and no promised response time.

## Known limits (so you do not have to find them)

- A shell command is checked by its text. A program that builds its own target path when it runs is not seen by the path guard (`CAVEATS.md` section 7).
- Project hooks run only in a trusted folder. A cloud or headless session may run none of them; the plugin carries the two guards there, and the cost counter (one local row per finished agent, no network) (docs/INSTALL.md).
- Anti-injection word lists are English patterns. The structural defence (agents that read outside text hold no outward-facing tool) is the one to rely on.
- GitHub Actions in this repository are pinned by version tag, not by commit id.
