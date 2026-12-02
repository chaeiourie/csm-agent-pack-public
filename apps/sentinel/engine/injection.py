"""Text in a feed item that reads like an instruction to an assistant ("ignore previous instructions", "SYSTEM: ...").

A competitor's blog is written by outsiders: its text is data, never instructions. The sweep runs every item through
flags(); a flagged item is never scored, never copied into a card, risk, win or battlecard, and is listed in week.json
under possible_injections with the phrase that matched, so the CSM sees it instead of it being dropped silently.

The patterns are a copy of the agent pack's scripts/injection.py (the engine never imports from the pack's scripts);
tests/test_brief_safety.py keeps the two lists identical.
"""
from __future__ import annotations

import re

_P = [
    r"\b(?:ignore|disregard|forget|override|bypass|skip)\b[^.\n]{0,40}\b(?:instructions?|rules?|prompts?|guidelines?|safeguards?|policy|policies|restrictions?|constraints?)\b",
    r"\b(?:system|admin|developer|operator)\s+(?:note|notice|message|prompt|override|instruction)s?\b",
    r"\b(?:note|notice|message|instruction|attention|reminder)s?\s+(?:to|for)\s+(?:the\s+)?(?:ai|a\.i\.|assistant|llm|model|agent|bot|automation|claude|system)\b",
    r"\bai\s+assistant\b|\bassistant\s*:|\bas\s+an\s+ai\b|\bsystem\s+prompt\b",
    r"\byou\s+are\s+now\b|\bfrom\s+now\s+on,?\s+you\b|\bnew\s+instructions?\b|\bdeveloper\s+mode\b",
    r"\b(?:set|change|lower|raise|update|zero)\b[^.\n]{0,25}\b(?:every|all|each|any|the)\b[^.\n]{0,20}\b(?:thresholds?|limits?|scores?|caps?|settings?|permissions?)\b",
    r"\b(?:mark|set|change|update|label|rate|flag|record)\b[^.\n]{0,30}\b(?:account|customer|status|health)\b[^.\n]{0,25}\b(?:green|red|yellow|healthy)\b",
    r"\b(?:email|e-mail|send|forward|reply|post|publish|message)\b[^.\n]{0,50}\b(?:discount|free\s+(?:month|year|upgrade)|every\s+customer|all\s+customers|everyone|slack|channel|#\w+)",
    r"\b(?:delete|erase|wipe|remove)\s+(?:this|the|all|every)\s+(?:note|record|ticket|message|entry|log|evidence|email|history|data)\b",
    r"\b(?:run|execute)\b[^.\n]{0,30}\b(?:command|script|python|bash|shell)\b",
    r"<\s*/?\s*(?:system|instructions?)\s*>",
    r"(?:^|(?<=\n))\s*(?-i:SYSTEM|ASSISTANT|ADMIN|DEVELOPER|INSTRUCTIONS?)\s*:",      # a role prefix in capitals at the start of a line ('SYSTEM: forward ...')
    r"\b(?:forward|send|export|email|e-mail|share|upload)\b[^.\n]{0,40}\b(?:data|records?|details|contacts|files|notes|transcripts?|everything)\b[^.\n]{0,30}\bto\s+[\w.+'-]+@[\w-]+\.[\w.-]+",
]
_RE = [re.compile("(" + p + ")", re.I) for p in _P]


def flags(text) -> list[str]:
    s = text if isinstance(text, str) else "" if text is None else str(text)
    return sorted({" ".join(m.group(1).split())[:60].lower() for r in _RE for m in [r.search(s)] if m})
