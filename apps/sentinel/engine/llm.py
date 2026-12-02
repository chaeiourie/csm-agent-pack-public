"""Stage 4: the model step. Writes <state>/llm/latest.json: model text for cards, risks, wins, the week's headline
and the battlecards, each line checked before it is kept.

It never runs in an offline replay, without a model key, without the anthropic package, or once the month's spend
reaches brief.monthly_spend_cap_usd. Then status says why ("model step skipped: ...") and the brief keeps its
template text (guidance.py). Model ids per job come from brief.models; prompts are the templates in prompts.py,
filled from config/market.json.

Every model line must cite the sources it was given ([S1], or [P1] for battlecards), may state a figure only when
that figure is in a cited source, may name no tracked vendor that its sources do not name, and may not promise a
price, discount, contract term or roadmap date. A line that fails is dropped and the template line is used for that
field; the rejection is recorded.

    python3 llm.py            run the model step on the current analysis
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import faultlog
import injection
import market as mk
import prompts
from sentinel_paths import STATE

DIR = STATE / "llm"
LATEST = DIR / "latest.json"
LEDGER = DIR / "usage_ledger.jsonl"
MODEL_KEYS = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")
PROMISES = re.compile(r"\b(discount|\d+\s?% off|guarantee[ds]?|free of charge|we will (ship|deliver|release)|roadmap|coming in Q[1-4]|price (match|freeze))\b", re.I)
CITE = re.compile(r"\[([SP]\d+)\]")


def has_key() -> bool:
    return any(os.environ.get(k) for k in MODEL_KEYS)


def month_spend(now: datetime | None = None) -> float:
    month = (now or datetime.now(timezone.utc)).strftime("%Y-%m")
    total = 0.0
    try:
        for line in LEDGER.read_text(encoding="utf-8").splitlines():
            d = json.loads(line) if line.strip() else {}
            if str(d.get("run_at", "")).startswith(month):
                total += float(d.get("cost_usd") or 0)
    except FileNotFoundError:
        pass
    return round(total, 4)


def skip_reason(m) -> str | None:
    if os.environ.get("SENTINEL_OFFLINE") == "1":
        return "model step skipped: offline replay (no model key is used)"
    if not has_key():
        return "model step skipped: no model key in this environment"
    cap = float(m["brief"]["monthly_spend_cap_usd"])
    if cap <= 0:
        return "model step skipped: the monthly spend cap is 0"
    spent = month_spend()
    if spent >= cap:
        return f"model step skipped: this month's spend ({spent:.2f} USD) has reached the cap ({cap:.2f} USD)"
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return "model step skipped: the anthropic package is not installed (pip install anthropic)"
    return None


# ---------------------------------------------------------------- checks
def verify(text: str, index: dict[str, str], m, own_vendor: str = "") -> list[str]:
    """Problems with one model line. index: citation key -> the source text it may rely on."""
    out = []
    t = (text or "").strip()
    if not t:
        return ["empty"]
    keys = CITE.findall(t)
    if not keys:
        out.append("cites no source")
    bad = [k for k in keys if k not in index]
    if bad:
        out.append(f"cites a source it was not given ({', '.join(sorted(set(bad)))})")
    cited = " ".join(index.get(k, "") for k in keys).lower()
    for num in re.findall(r"\d[\d,.]*%?", CITE.sub(" ", t)):
        if num.strip(".,").lower() not in cited:
            out.append(f"states a figure ({num}) that its cited sources do not"); break
    for v in mk.vendors_named(m, t):
        if v["name"] != own_vendor and v["name"].lower() not in cited and not any(a.lower() in cited for a in v["aliases"]):
            out.append(f"names {v['name']}, which its sources do not"); break
    if PROMISES.search(t):
        out.append("makes a commercial or roadmap promise")
    if injection.flags(t):
        out.append("reads like an instruction to an assistant (possible injected instruction)")
    return out


# ---------------------------------------------------------------- calls
def _client():
    import anthropic
    return anthropic.Anthropic()


def _ask(client, model: str, system: str, user: str) -> tuple[dict | None, dict]:
    """One request; (parsed JSON or None, usage)."""
    resp = client.beta.messages.create(model=model, max_tokens=16000, system=system, betas=["server-side-fallback-2026-07-01"],
                                       fallbacks="default", messages=[{"role": "user", "content": user}])
    usage = {"input": getattr(resp.usage, "input_tokens", 0) or 0, "output": getattr(resp.usage, "output_tokens", 0) or 0}
    if resp.stop_reason == "refusal":
        return None, usage
    text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
    mt = re.search(r"\{[\s\S]*\}", text)
    try:
        return (json.loads(mt.group(0)) if mt else None), usage
    except ValueError:
        return None, usage


def _cost(m, model: str, usage: dict) -> float:
    p = m["brief"]["model_prices_usd_per_mtok"].get(model) or {"input": 0, "output": 0}
    return usage["input"] / 1e6 * float(p["input"]) + usage["output"] / 1e6 * float(p["output"])


def run(m, cards: list[dict], risks: list[dict], wins: list[dict], battle: dict, week: str) -> dict:
    rec = {"week": week, "status": "", "calls": 0, "cost_usd": 0.0, "by_model": {}, "rejected": [], "items": {},
           "week_summary": {}, "battlecards": {}, "prompt_version": prompts.VERSION}
    why = skip_reason(m)
    if why:
        rec["status"] = why
        return rec
    cap = float(m["brief"]["monthly_spend_cap_usd"]) - month_spend()
    client = _client()
    models = m["brief"]["models"]

    def call(job: str, user: str):
        model = models[job]
        if rec["cost_usd"] >= cap:
            return None
        try:
            out, usage = _ask(client, model, prompts.system(m), user)
        except Exception as e:
            faultlog.note("llm", e); rec["rejected"].append({"job": job, "why": f"call failed: {type(e).__name__}"}); return None
        c = _cost(m, model, usage)
        rec["calls"] += 1; rec["cost_usd"] = round(rec["cost_usd"] + c, 4)
        bm = rec["by_model"].setdefault(model, {"calls": 0, "input": 0, "output": 0, "cost_usd": 0.0})
        bm["calls"] += 1; bm["input"] += usage["input"]; bm["output"] += usage["output"]; bm["cost_usd"] = round(bm["cost_usd"] + c, 4)
        return out

    def keep(key: str, fields: dict, index: dict, own: str):
        kept = {}
        for f, v in (fields or {}).items():
            if isinstance(v, list):
                good = [x for x in v if isinstance(x, str) and not verify(x, index, m, own)]
                if good: kept[f] = good
                continue
            probs = verify(v if isinstance(v, str) else "", index, m, own)
            if probs:
                rec["rejected"].append({"item": key, "field": f, "why": probs})
            else:
                kept[f] = v
        return kept

    for c in cards:
        index = {"S1": f"{c['vendor']} {c['title']} {c.get('summary', '')}"}
        out = call("cards", prompts.card(m, c))
        if out:
            k = f"card|{c['vendor']}|{c['title']}"
            rec["items"][k] = {**keep(k, out, index, c["vendor"]), "sources": {"S1": c["link"]}}
    for side, rows in (("risk", risks), ("win", wins)):
        for r in rows:
            index = {"S1": f"{r['vendor']} {r['title']} {r.get('summary', '')}"}
            out = call("cards", prompts.item(m, r, side))
            if out:
                k = f"{side}|{r['vendor']}|{r['title']}"
                rec["items"][k] = {**keep(k, out, index, r["vendor"]), "sources": {"S1": r["link"]}}
    if cards:
        index, srcs = {}, {}
        for i, c in enumerate(cards, 1):
            index[f"S{i}"] = f"{c['vendor']} {c['title']} {c.get('summary', '')}"; srcs[f"S{i}"] = c["link"]
        out = call("summary", prompts.week(m, cards, risks, wins))
        if out:
            rec["week_summary"] = {**keep("week", {k: out.get(k) for k in ("headline", "summary", "decision") if out.get(k)}, index, ""), "sources": srcs}
    for b in battle.get("battlecards") or []:
        cache_idx = {p["source"]: p["text"] for p in b["points"]}
        out = call("battlecards", prompts.battlecard(m, b))
        if out and isinstance(out.get("points"), list):
            good = []
            for line in out["points"]:
                probs = verify(line if isinstance(line, str) else "", cache_idx, m, "")
                if probs:
                    rec["rejected"].append({"item": f"battlecard|{b['vendor']}", "why": probs})
                else:
                    good.append(line)
            if good:
                rec["battlecards"][b["vendor"]] = good
    rec["status"] = "ok" if rec["calls"] else "model step skipped: the spend cap left no room for a call"
    with LEDGER.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"run_at": datetime.now(timezone.utc).isoformat(), "week": week, "calls": rec["calls"],
                             "cost_usd": rec["cost_usd"], "by_model": rec["by_model"]}) + "\n")
    return rec


def load_latest() -> dict:
    try:
        return json.loads(LATEST.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}


def main() -> int:
    import analysis
    DIR.mkdir(parents=True, exist_ok=True)
    m = mk.load()
    a = analysis.load()
    rec = run(m, a["cards"], a["risks"], a["wins"], a["battle"], a["week"])
    LATEST.write_text(json.dumps(rec, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"  model step: {rec['status']}" + (f" ({rec['calls']} calls, {rec['cost_usd']:.4f} USD, {len(rec['rejected'])} line(s) rejected)" if rec["calls"] else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
