"""Claude wrapper. Live when ANTHROPIC_API_KEY is set; otherwise callers use demo.py."""
import json
import os
import re

from .catalog import MODELS

SESSION_BUDGET_USD = float(os.environ.get("ARENA_SESSION_BUDGET", "4.0"))


def live() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY")) and os.environ.get("ARENA_FORCE_DEMO") != "1"


_client = None
last_error = None   # surfaced in the UI so a bad key is visible, not silent


def load_env():
    """Read study-arena/.env (KEY=value lines) so a key saved from the Settings screen survives restarts."""
    path = os.path.join(os.path.dirname(__file__), "..", ".env")
    if os.path.exists(path):
        for line in open(path):
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.strip().split("=", 1)
                os.environ.setdefault(k, v)


def save_key(key):
    global _client, last_error
    key = key.strip()
    path = os.path.join(os.path.dirname(__file__), "..", ".env")
    with open(path, "w") as f:
        f.write(f"ANTHROPIC_API_KEY={key}\n")
    os.chmod(path, 0o600)
    os.environ["ANTHROPIC_API_KEY"] = key
    _client, last_error = None, None


load_env()


def client():
    global _client
    if _client is None:
        import anthropic
        _client = anthropic.Anthropic()
    return _client


def cost_of(model_key, usage) -> float:
    m = MODELS[model_key]
    inp = (getattr(usage, "input_tokens", 0) or 0) + (getattr(usage, "cache_creation_input_tokens", 0) or 0)
    cached = getattr(usage, "cache_read_input_tokens", 0) or 0
    out = getattr(usage, "output_tokens", 0) or 0
    searches = 0
    stu = getattr(usage, "server_tool_use", None)
    if stu:
        searches = getattr(stu, "web_search_requests", 0) or 0
    return (inp * m["in"] + cached * m["in"] * 0.1 + out * m["out"]) / 1e6 + searches * 0.01


def complete(model_key, system, messages, max_tokens=600):
    """Return (text, cost_usd). Raises on API failure; callers fall back to demo."""
    r = client().messages.create(model=MODELS[model_key]["id"], max_tokens=max_tokens,
                                 system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                                 messages=messages)
    text = "".join(b.text for b in r.content if b.type == "text")
    return text, cost_of(model_key, r.usage)


def research(model_key, system, prompt, domains, max_uses=8):
    """Web search restricted to `domains`. Returns (text, [ {url,title,page_age} ], cost)."""
    tool = {"type": "web_search_20250305", "name": "web_search", "max_uses": max_uses}
    if domains:
        tool["allowed_domains"] = domains
    r = client().messages.create(model=MODELS[model_key]["id"], max_tokens=2500, system=system,
                                 messages=[{"role": "user", "content": prompt}], tools=[tool])
    text, results = "", []
    for b in r.content:
        if b.type == "text":
            text += b.text
        elif b.type == "web_search_tool_result" and isinstance(b.content, list):
            for x in b.content:
                results.append({"url": x.url, "title": x.title, "page_age": getattr(x, "page_age", "") or ""})
    return text, results, cost_of(model_key, r.usage)


def parse_json(text, default=None):
    """Pull the first JSON object/array out of model text."""
    if not text:
        return default
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    blob = m.group(1) if m else text
    for opener, closer in (("{", "}"), ("[", "]")):
        i, j = blob.find(opener), blob.rfind(closer)
        if i != -1 and j > i:
            try:
                return json.loads(blob[i:j + 1])
            except ValueError:
                continue
    return default
