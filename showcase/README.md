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

`build.py` reads those copies and writes only inside `showcase/`. The two example companies run the scripts only: no model agent is
run, so their pages say so and show no drafts. Their data comes from `showcase/examples/gen_*.py` (fixed seed, every address
`.example`). The "works" and "still rough" notes on an example page are printed only when the run's own output still shows them.
`--refresh-brief` also replaces the mirrored brief pages (off by default). `python3 tests/test_showcase.py` checks the result.
