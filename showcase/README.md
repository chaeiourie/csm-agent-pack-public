# Showcase site

Plain static HTML, committed as built. No build step, no dependencies.

## Cloudflare settings (Workers static assets, as in your build log)

`wrangler.jsonc` at the repo root (Worker name `csm-agent-pack`, matching the dashboard) serves only `showcase/` (nothing else in the repo is uploaded; `showcase/.assetsignore` keeps `build.py` and this file out).

| Setting | Value |
|---|---|
| Production branch | the branch holding `wrangler.jsonc` (this work: `a topic branch`, later `main` once it exists) |
| Build command | leave empty |
| Deploy command | `npx wrangler deploy` |
| Root directory | `/` |

The `pip install -r requirements.txt` line in your log is Cloudflare's auto-detection and is harmless.
If you use the Pages (not Workers) flow instead: framework none, build command empty, output directory `showcase`.

## Refreshing the samples

Three companies are shown: Tallyroot (the seat-priced demo), Marrowlake (device-priced) and Streamwell (usage-priced).
Rebase on `main` first, then:

```
python3 showcase/examples/run_example.py device <folder-a>   # throwaway copy, set up for Marrowlake, script steps run
python3 showcase/examples/run_example.py usage  <folder-b>   # the same for Streamwell
# a throwaway copy of the pack for the demo: start.py, rank_actions.py, health_status.py, build_board.py, scribe.py
python3 showcase/build.py --run <demo copy> --example device=<folder-a> --example usage=<folder-b>
```

`build.py` reads those copies and writes only inside `showcase/`. The two example companies show agent output when
`showcase/examples/agent_runs/<kind>/` holds a saved run: a person plays the model agents in the daily-scan order in the
copy `run_example.py` made (transcript-reader, adoption-monitor, risk-sentinel, expansion-scout, the quiet-risk review,
account-reviewer, briefing-writer, engagement-drafter, evidence-verifier, send-gatekeeper; then `scribe.py` without `--dry`
to write the digest), then saves their files with
`python3 showcase/examples/save_agent_run.py device|usage <copy> [<draft file name>=<first fail verdict json>]`.
Without a saved run the page says the agents were not run and shows no drafts. Nothing is hand-written into the pages.
Their data comes from `showcase/examples/gen_*.py` (fixed seed, every address `.example`). The "works" and "still rough"
notes on an example page are printed only when the run's own output (or a saved agent file) still shows them.
The run-profiles page (`profiles.html`) is built from `config/run_profiles.json` and `showcase/examples/profile_samples.json`, which `python3 showcase/examples/profile_samples.py <demo copy> <device copy> <usage copy>` writes from the same three copies (call counts from `scripts/scan_plan.py`'s own plan, with no recorded costs read, and what the stored agent runs show the transcript-reader and account-reviewer produced). `python3 showcase/build.py --profiles-only` rebuilds just that page and the pages that link to it, with no copies needed.
`--refresh-brief` also replaces the mirrored brief pages (off by default). `python3 tests/test_showcase.py` checks the result.

## The walkthrough, the swimlane and the thumbnails

- `tour.html` (the clickable "A morning with the pack" walkthrough) is built from `tour_body.tmpl` by `python3 showcase/build.py --static-only`.
  Every quote in it carries `data-src="<sample page>"`; `tests/test_showcase_tour.py` fails when a quote is no longer on that page, so refresh
  the walkthrough text after the samples change. The status bar (also on the home page) is read from the sample board's own counts.
- The how-it-works diagram is drawn by `assets/lanes.js` from the daily-run list (each step has a `data-lane`); the list stays as the text.
- Sample-card previews live in `assets/thumbs/`. After the sample pages change, refresh them with
  `(cd showcase && python3 -m http.server 8765) &` then `node showcase/thumbs.mjs` (needs Playwright with Chromium).
- `tour_body.tmpl` and `thumbs.mjs` are in `.assetsignore`, so they are not published.
