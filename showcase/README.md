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

Run the demo steps in a throwaway copy of the pack, then `python3 showcase/build.py --run <copy>`
(steps are listed at the top of `build.py`). It reads the pack and writes only inside `showcase/`.
