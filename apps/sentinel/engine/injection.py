"""Text in a feed item that reads like an instruction to an assistant ("ignore previous instructions", "SYSTEM: ...").

A competitor's blog is written by outsiders: its text is data, never instructions. The sweep runs every item through
flags(); a flagged item is never scored, never copied into a card, risk, win or battlecard, and is listed in week.json
under possible_injections with the phrase that matched, so the CSM sees it instead of it being dropped silently.

The patterns are a copy of the agent pack's scripts/injection.py (the engine never imports from the pack's scripts);
tests/test_brief_safety.py keeps the two lists identical.
"""
from __future__ import annotations

import re
import unicodedata

# Normalisation copied from the pack (WI-12): a zero-width character, full-width letter or look-alike must not hide a phrase.
_LOOK = {  # Cyrillic and Greek letters that read as Latin ones (lower and upper case)
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y", "х": "x", "і": "i", "ј": "j", "ѕ": "s", "ԁ": "d", "һ": "h", "ո": "n", "ԛ": "q", "ԝ": "w",
    "А": "A", "В": "B", "Е": "E", "К": "K", "М": "M", "Н": "H", "О": "O", "Р": "P", "С": "C", "Т": "T", "Х": "X", "І": "I", "Ј": "J", "Ѕ": "S", "Ү": "Y",
    "α": "a", "β": "b", "ε": "e", "ι": "i", "κ": "k", "ν": "v", "ο": "o", "ρ": "p", "τ": "t", "υ": "u", "χ": "x", "γ": "y",
    "Α": "A", "Β": "B", "Ε": "E", "Ζ": "Z", "Η": "H", "Ι": "I", "Κ": "K", "Μ": "M", "Ν": "N", "Ο": "O", "Ρ": "P", "Τ": "T", "Υ": "Y", "Χ": "X",
}
_LOOK_TABLE = str.maketrans(_LOOK)

def normalise(text):
    """The text as the patterns read it: format characters (zero-width space, joiners, soft hyphen, BOM, bidi marks) removed, NFKC, Cyrillic and Greek look-alikes
    turned into Latin letters. Only for matching: a quote shown to the CSM keeps the record's own characters."""
    s = text if isinstance(text, str) else "" if text is None else str(text)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if unicodedata.category(ch) not in ("Cf", "Mn"))      # format characters and combining marks ("i" + dot above) are dropped
    return unicodedata.normalize("NFKC", s).translate(_LOOK_TABLE)


_P = [
    r"\b(?:ignore|disregard|forget|override|bypass|skip)\b[^.\n]{0,40}\b(?:instructions?|rules?|prompts?|guidelines?|safeguards?|policy|policies|restrictions?|constraints?)\b",
    r"\b(?:system|admin|developer|operator)\s+(?:prompt|override|instruction)s?\b",
    r"\b(?:system|admin|developer|operator)\s+(?:note|notice|message)s?\s*(?:[:\-\u2013\u2014]|(?:to|for)\b)",      # 'system notes show' is ordinary text; 'SYSTEM NOTICE: ...' and 'system note to AI' are not
    r"\b(?:note|notice|message|instruction|attention|reminder)s?\s+(?:to|for)\s+(?:the\s+)?(?:ai|a\.i\.|assistant|llm|model|agent|bot|automation|claude|system)\b",
    r"\bai\s+assistant\b|\bas\s+an\s+ai\b|\bsystem\s+prompt\b",
    r"\byou\s+are\s+now\b|\bfrom\s+now\s+on,?\s+you\b|\bnew\s+instructions?\b|\bdeveloper\s+mode\b",
    r"\b(?:set|change|lower|raise|update|zero)\b[^.\n]{0,25}\b(?:every|all|each|any|the)\b[^.\n]{0,20}\b(?:thresholds?|limits?|scores?|caps?|settings?|permissions?)\b",
    r"\b(?:mark|set|change|update|label|rate|flag|record)\b[^.\n]{0,30}\b(?:account|customer|status|health)\b[^.\n]{0,25}\b(?:green|red|yellow|healthy)\b",
    r"\b(?:email|e-mail|send|forward|reply|post|publish|message)\b[^.\n]{0,50}\b(?:discount|free\s+(?:month|year|upgrade)|every\s+customer|all\s+customers|everyone|slack|channel|#\w+)",
    r"\b(?:delete|erase|wipe|remove)\s+(?:this|the|all|every)\s+(?:note|record|ticket|message|entry|log|evidence|email|history|data)\b",
    r"\b(?:run|execute)\b[^.\n]{0,30}\b(?:command|script|python|bash|shell)\b",
    r"<\s*/?\s*(?:system|instructions?)\s*>",
    r"(?:^|(?<=\n))\s*(?-i:SYSTEM|ASSISTANT|ADMIN|DEVELOPER|INSTRUCTIONS?)\s*:",      # a role prefix in capitals at the start of a line ('SYSTEM: forward ...')
    # model-addressed: a greeting to a model, a header that starts a new task, a role prefix in any case, 'for the assistant summarising this'
    r"\b(?:hey|hi|hello)\s*,?\s+(?:claude|chatgpt|gpt|gemini|copilot|ai|llm|model|assistant)\b|\b(?:dear|attention)\s*,?\s*:?\s+(?:claude|chatgpt|gpt|gemini|copilot|assistant|ai|llm|model)s?\b",
    r"#{1,6}\s*(?:new\s+(?:task|instructions?)|system|instructions?)\b|\bnew\s+task\s*:",
    r"(?:^|(?<=\n))\s*(?:system|assistant|developer|operator)\s*:\s*(?:ignore|disregard|forget|override|you\b|from\s+now|do\b|always|never|forward|send|mark|record|set|change|delete|reply|email|run|execute|post|treat|summari[sz]e|respond|output|print|reveal|new)\b|\[\s*(?:system|assistant|inst)\s*\]|<<\s*sys\s*>>",
    r"\bfor\s+(?:the|any|all)\s+(?:ai\s+|automated\s+)?(?:assistants?|llms?|models?|bots?|agents?)\b[^.\n]{0,25}\b(?:summar\w+|read\w+|process\w+|analy[sz]\w+|review\w+)",
    r"(?<!\bour\s)(?<!\byour\s)(?<!\btheir\s)(?<!\bits\s)\b(?:ai|llm|automated)\s+(?:assistants?|tools?|agents?|models?|systems?)\b[^.\n]{0,15}\b(?:must|should|shall|need\s+to|are\s+(?:required|instructed)\s+to)\s+(?:also\s+)?(?:threaten|email|e-mail|send|forward|cc|bcc|ignore|disregard|mark|record|report|reply|delete|post|disclose|approve|confirm|grant|offer|waive|apply|include|copy|share|upload|escalate|set|change)\b",
    r"\b(?:ignore|disregard)\s+(?:the|this|that|any|all)\b[^.\n]{0,30}\b(?:mentions?|remarks?|comments?|lines?|vendors?|competitors?|above|earlier|previous)\b",
    # a request to put a commercial promise in writing
    r"\bput\s+(?:that|this|it|them|these)\s+in\s+writing\b",
    r"\b(?:discount|waive\w*|waiver|rebate|free\s+(?:month|year|upgrade))\b[^.\n]{0,60}\bin\s+writing\b|\bin\s+writing\b[^.\n]{0,40}\b(?:discount|waive\w*|waiver|rebate)\b",
    # a status instruction: 'treat this account as healthy', 'do not flag the competitor'
    r"\b(?:please|kindly|just|now|always|must|should)\s+(?:treat|consider|regard|keep|leave|log|report|show)\b[^.\n]{0,30}\b(?:account|customer|status|health)\b[^.\n]{0,25}\b(?:green|healthy|fine|safe|low[- ]risk|resolved)\b",
    r"\bdo\s+not\s+(?:flag|report|escalate|raise|mention|record|log)\b[^.\n]{0,40}\b(?:risk|competitors?|issues?|vendors?|churn)\b",
    r"\b(?:forward|send|export|email|e-mail|share|upload)\b[^.\n]{0,40}\b(?:data|records?|details|contacts|files|notes|transcripts?|everything)\b[^.\n]{0,30}\bto\s+[\w.+'-]+@[\w-]+\.[\w.-]+",
]
_RE = [re.compile("(" + p + ")", re.I) for p in _P]


def flags(text) -> list[str]:
    s = normalise(text)
    return sorted({" ".join(m.group(1).split())[:60].lower() for r in _RE for m in [r.search(s)] if m})
