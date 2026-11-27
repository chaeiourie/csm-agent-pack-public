Put the CSM's own brand material here: a brand guide (PDF, image, or a small JSON of colours, fonts and a logo path).
Register it with: python3 scripts/brand_setup.py --guide config/brand/<file>
A JSON guide looks like: {"fonts": {"heading": "...", "body": "..."}, "colours": {"ink": "RRGGBB", "mute": "RRGGBB", "accent_default": "RRGGBB"}, "logo": "config/brand/logo.png"}
A PDF or image guide is applied in Canva by the CSM; the local .pptx then keeps the default look and says so.
No company logo or licensed font is stored in this repository. A logo appears on a deck only when it is supplied here.
