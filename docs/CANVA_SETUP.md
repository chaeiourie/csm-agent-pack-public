# Canva for decks: what the owner adds, and how it is used

Status: **not enabled.** Decks are built locally as `.pptx` files by `scripts/render_deck.py`. Nothing here is needed for that. This page is for the owner who wants the CSM to be able to bring a deck into their own Canva.

Print the same lines any time: `python3 scripts/brand_setup.py --check`.

## Who does what
- The engagement-drafter decides whether a deck helps, picks the brand source with `python3 scripts/brand_setup.py --choose`, and writes the deck JSON. Local tools only.
- Scheduled runs (daily scan, weekly plan) and the systems-scribe never touch Canva and upload nothing, from a connector or from the shell. The scribe lists each verified deck's local `.pptx` in the digest next to its draft, and, when a Canva brand template id is recorded, one line: "Open in Canva: run /prep <account> deck while you are at the screen."
- Canva is used only by `/prep <account> deck`, in an attended session. It reads the verified deck JSON, creates a private design from the recorded brand template, fills it with `edit-design`, shows the CSM the preview and commits only after the CSM says yes; a decline cancels. With no template recorded the `.pptx` is the deliverable and the command says how to import it by hand.

## Lines to add to config/permissions.json (only the owner edits that file)
Under `capabilities`:
```json
"canva.design_write": "approve",
"canva.read": "auto",
"canva.publish_template": "deny",
"canva.comment": "deny",
"canva.move": "deny",
"canva.delete": "deny",
"canva.upload": "deny",
"canva.other": "deny"
```
Append to `tool_map`, in this order (the guard takes the first pattern that matches; the catch-all is last):
```json
{"capability": "canva.publish_template", "pattern": "^mcp__Canva__(publish-brand-template|create-brand-template-draft)$"},
{"capability": "canva.comment", "pattern": "^mcp__Canva__(comment-on-design|reply-to-comment)$"},
{"capability": "canva.move", "pattern": "^mcp__Canva__move-item-to-folder$"},
{"capability": "canva.delete", "pattern": "(?i)^mcp__Canva__.*(delete|remove)"},
{"capability": "canva.upload", "pattern": "^mcp__Canva__(create-upload-url|upload-asset-from-url|import-design-from-url)$"},
{"capability": "canva.design_write", "pattern": "^mcp__Canva__(create-design-from-brand-template|edit-design)$"},
{"capability": "canva.read", "pattern": "^mcp__Canva__(search-brand-templates|get-brand-template-dataset|read-design)$"},
{"capability": "canva.other", "pattern": "^mcp__Canva__"}
```
## Why these modes
- `approve` for `create-design-from-brand-template` and `edit-design`: the guard pauses for a person, so a scheduled run never gets through. `edit-design` is not matched by the guard's write-like pattern, so without an explicit line it would pass silently: it must be mapped.
- `auto` for `search-brand-templates`, `get-brand-template-dataset`, `read-design`: none is write-like, so the guard would pass them unmapped anyway; they are mapped only so the check can see them. `read-design` opens the editing transaction whose thumbnail is the preview.
- `deny` for publish, template draft, comment, reply, move, delete and remove, every upload and import (`create-upload-url`, `upload-asset-from-url`, `import-design-from-url`), and, through the catch-all, `create-design`, folders, copy, merge and anything else.

## Known limits
- The connector has no autofill tool, so the fill is done with `edit-design` text operations on the template's pages. Up to 12 numbered slides are placed (a review deck has 8 to 12); the appendix and speaker notes are never placed. Slides beyond the template's page count are named to the CSM by number and heading, not invented or squeezed in.
- Figma is not used.
- This puts one customer's data into the CSM's own Canva (CAVEATS.md): confirm the company allows it before mapping the tools.
