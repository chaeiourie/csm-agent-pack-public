#!/usr/bin/env python3
"""Model usage is billed to the person running the pack, never to the repository's owner or anyone else.

The agents run inside the CSM's own Claude Code, so their usage falls on that account by design. This suite fails when a tracked file
carries a key-like secret, when a script calls a model API directly (only the market sentinel's opt-in model step may, with a key read from
the environment), when a workflow other than the sentinel's can see a model key, or when the showcase site or its Worker config could call a model.
Run: python3 tests/test_no_secrets.py
"""
import re, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{str(detail)[:400]}]" if detail and not ok else ""))
    if not ok: fails.append(name)

# key shapes are built from pieces so this file never matches itself
KEY_SHAPES = [("Anthropic key", "sk" + "-ant-[A-Za-z0-9_-]{20,}"), ("generic sk- key", r"\bsk" + "-[A-Za-z0-9]{32,}"), ("GitHub token", r"\bgh[pousr]" + "_[A-Za-z0-9]{30,}"),
              ("GitHub fine-grained token", "github" + "_pat_[A-Za-z0-9_]{20,}"), ("AWS key id", r"\bAK" + "IA[0-9A-Z]{16}\\b"), ("Slack token", r"\bxox[abprs]" + "-[A-Za-z0-9-]{10,}"),
              ("Google API key", r"\bAI" + "za[0-9A-Za-z_-]{35}"), ("private key block", "-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE" + " KEY-----\\s*[A-Za-z0-9+/=\\n]{60,}"),
              ("bearer value", r"[Bb]earer\s+[A-Za-z0-9._-]{30,}")]
OTHER = "open" + "ai"      # other providers, spelled in pieces
DIRECT_CALL = re.compile(r"(^\s*(import|from)\s+(anthropic|" + OTHER + r")\b)|api\.anthropic\.com|api\." + OTHER + r"\.com|generativelanguage\.googleapis\.com", re.M)
BAKED_CRED = re.compile(r"""(api_key|auth_token|x-api-key|authorization)["']?\s*[:=]\s*["'][^"'$\s{]{12,}["']""", re.I)
ONLY_MODEL_FILE = {"apps/sentinel/engine/llm.py"}        # the sentinel's opt-in model step: a key from the environment, a monthly spend cap, off without a key

def tracked():
    r = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True)
    files = [x for x in r.stdout.splitlines() if x] if r.returncode == 0 else [str(p.relative_to(ROOT)) for p in ROOT.rglob("*") if p.is_file() and ".git" not in p.parts]
    return [f for f in files if (ROOT / f).is_file()]
def text(f):
    try: return (ROOT / f).read_bytes().decode("utf-8")
    except (UnicodeDecodeError, OSError): return None

def secrets_in(t): return [n for n, rx in KEY_SHAPES if re.search(rx, t)]

files = tracked()
this = "tests/test_no_secrets.py"
hits = [(f, n) for f in files if f != this and (t := text(f)) is not None for n in secrets_in(t)]
check("no tracked file carries a key-like secret (API keys, tokens, private keys, bearer values)", not hits, hits[:5])

# the scanner itself must catch a planted one (so a broken pattern list cannot pass quietly)
planted = {"Anthropic key": "sk" + "-ant-" + "a1B2c3D4e5F6g7H8i9J0k1", "GitHub token": "gh" + "p_" + "A" * 36, "private key block": "-----BEGIN RSA PRIVATE" + " KEY-----\n" + "QUJD" * 20}
check("the scanner flags a planted key of each shape", all(k in secrets_in(v) for k, v in planted.items()), [k for k, v in planted.items() if k not in secrets_in(v)])
check("a baked-in credential next to a model call is flagged", bool(BAKED_CRED.search('client = Client(api_key="abcdefghijklmnop1234")')) and not BAKED_CRED.search('api_key=os.environ["X"]') and not BAKED_CRED.search('ANTHROPIC_API_KEY: ${{ secrets.MODEL_API_KEY }}'))
check("a direct model API call is flagged", bool(DIRECT_CALL.search("import anthropic\n")) and bool(DIRECT_CALL.search("curl https://api.anthropic.com/v1/messages")) and not DIRECT_CALL.search("# the anthropic package is optional"))

# no script, agent or test calls a model API directly, except the sentinel's own opt-in step (apps/sentinel/tests only fake the environment)
code = [f for f in files if f.endswith((".py", ".sh", ".js", ".yml", ".yaml", ".html", ".jsonc")) and f != this and not f.startswith("apps/sentinel/tests/")]
direct = [f for f in code if f not in ONLY_MODEL_FILE and (t := text(f)) is not None and DIRECT_CALL.search(t)]
check("no script, page or workflow calls a model API directly (only the sentinel's opt-in model step may)", not direct, direct)
llm = text("apps/sentinel/engine/llm.py") or ""
check("the sentinel's model step reads its key from the environment, never from a literal, and is off without one", not BAKED_CRED.search(llm) and "os.environ" in llm and "no model key in this environment" in llm and "monthly_spend_cap_usd" in llm)
bakes = [f for f in files if f != this and (t := text(f)) is not None and f.endswith((".py", ".sh", ".js", ".yml", ".yaml", ".html", ".jsonc", ".json")) and not f.startswith("apps/sentinel/tests/") and BAKED_CRED.search(t)]
check("no file bakes a credential value in beside an api_key, auth_token or authorization name", not bakes, bakes[:5])

# CI: only the sentinel's weekly workflow may see a model key, and only as the repository secret MODEL_API_KEY (off when the secret is not added)
wf = [f for f in files if f.startswith(".github/workflows/")]
model_words = re.compile(r"ANTHROPIC|MODEL_API_KEY|anthropic", re.I)
others = [f for f in wf if f != ".github/workflows/sentinel-weekly.yml" and model_words.search(text(f) or "")]
check("no workflow other than the sentinel's weekly one mentions a model key or package", not others, others)
sw = text(".github/workflows/sentinel-weekly.yml") or ""
lines = [l.strip() for l in sw.splitlines() if re.match(r"\s*ANTHROPIC\w*:", l)]
check("the weekly workflow gives the model key only as ANTHROPIC_API_KEY: ${{ secrets.MODEL_API_KEY }}, so without that secret no model runs", lines and all(l == "ANTHROPIC_API_KEY: ${{ secrets.MODEL_API_KEY }}" for l in lines), lines)
used = {m for f in wf for m in re.findall(r"secrets\.([A-Za-z0-9_]+)", text(f) or "")}
check("workflows use no secret but MODEL_API_KEY, NO_TRACE_TERMS (the owner's no-trace terms, only as CSM_NO_TRACE_TERMS) and the built-in GITHUB_TOKEN",
      used <= {"MODEL_API_KEY", "NO_TRACE_TERMS", "GITHUB_TOKEN"}
      and all(l.strip() == "CSM_NO_TRACE_TERMS: ${{ secrets.NO_TRACE_TERMS }}" for f in wf for l in (text(f) or "").splitlines() if "secrets.NO_TRACE_TERMS" in l), used)
check("every workflow that is not the sentinel's installs and runs no model package", all("anthropic" not in (text(f) or "").lower() for f in wf if "sentinel" not in f))

# the showcase site and its Worker: static pages, no model, no secret
site = [f for f in files if f.startswith("showcase/") and f.endswith((".html", ".js"))]
net = [f for f in site if re.search(r"fetch\(\s*[\"'`]https?:|XMLHttpRequest|api\.anthropic|ANTHROPIC|" + OTHER, text(f) or "", re.I)]
check("no showcase page or script calls out to a model or any other host", not net, net)
wr = text("wrangler.jsonc") or ""
check("the Worker config serves static files only: no AI binding, no vars, no secrets", '"assets"' in wr and not re.search(r'"(ai|vars|secrets|services|kv_namespaces|d1_databases|durable_objects)"\s*:', re.sub(r"//.*", "", wr)), wr[:200])

# the Claude Code settings carry no key and no custom key helper: usage stays on whoever runs the session
st = text(".claude/settings.json") or ""
check("the Claude Code settings hold no API key, auth token or key helper", not re.search(r"ANTHROPIC_(API_KEY|AUTH_TOKEN)|apiKeyHelper", st))
mcp = text(".mcp.json.example") or ""
check("the connector example holds placeholders only (no key, token or bearer value)", not secrets_in(mcp) and "Never put a key" in mcp)

if fails: print(f"\n{len(fails)} failed"); sys.exit(1)
print("\nall passed")
