"""Language-model access with two interchangeable providers.

* anthropic  - Claude through the Messages API, with the native, domain-restricted web search tool.
* openai     - any OpenAI-compatible chat endpoint: Ollama (local, free), Groq, OpenRouter, Gemini's
               compatibility endpoint, LM Studio, vLLM ... Web research then comes from openresearch.py.
Config lives in environment variables / study-arena/.env, editable from the Settings dialog.
"""
import json
import os
import re

import httpx

from .catalog import MODELS

SESSION_BUDGET_USD = float(os.environ.get("ARENA_SESSION_BUDGET", "4.0"))
ENV_PATH = os.path.join(os.path.dirname(__file__), "..", ".env")
KEYS = ("ARENA_PROVIDER", "ARENA_BASE_URL", "ARENA_MODEL", "ARENA_API_KEY", "ANTHROPIC_API_KEY", "ARENA_OPENALEX_KEY")
last_error = None   # surfaced in the UI so a bad key or a dead local server is visible, not silent
_client = None

PRESETS = {   # base URLs are the providers' documented OpenAI-compatible endpoints; model names change often: edit them
    "ollama": {"label": "Ollama (local, free, offline)", "base_url": "http://localhost:11434/v1", "model": "llama3.1", "needs_key": False},
    "groq": {"label": "Groq (free tier)", "base_url": "https://api.groq.com/openai/v1", "model": "llama-3.3-70b-versatile", "needs_key": True},
    "openrouter": {"label": "OpenRouter (free models)", "base_url": "https://openrouter.ai/api/v1", "model": "meta-llama/llama-3.3-70b-instruct:free", "needs_key": True},
    "gemini": {"label": "Google Gemini (free tier)", "base_url": "https://generativelanguage.googleapis.com/v1beta/openai", "model": "gemini-2.5-flash", "needs_key": True},
    "custom": {"label": "Custom OpenAI-compatible", "base_url": "", "model": "", "needs_key": False},
}


def load_env():
    if os.path.exists(ENV_PATH):
        for line in open(ENV_PATH):
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.strip().split("=", 1)
                os.environ.setdefault(k, v)


load_env()


def settings():
    return {"provider": provider(), "base_url": os.environ.get("ARENA_BASE_URL", ""), "model": os.environ.get("ARENA_MODEL", ""),
            "has_key": bool(os.environ.get("ARENA_API_KEY") or os.environ.get("ANTHROPIC_API_KEY")),
            "has_openalex": bool(os.environ.get("ARENA_OPENALEX_KEY")), "presets": PRESETS}


def save_settings(provider_name, base_url="", model="", key="", openalex=""):
    """Persist to .env (mode 600) and apply immediately."""
    global _client, last_error
    env = {}
    if os.path.exists(ENV_PATH):
        for line in open(ENV_PATH):
            if "=" in line:
                k, v = line.strip().split("=", 1)
                env[k] = v
    for k in KEYS:
        env.pop(k, None) if provider_name == "none" and k != "ARENA_OPENALEX_KEY" else None
    if provider_name == "anthropic":
        if key.strip():
            env["ANTHROPIC_API_KEY"] = key.strip()
        env["ARENA_PROVIDER"] = "anthropic"
        for k in ("ARENA_BASE_URL", "ARENA_MODEL", "ARENA_API_KEY"):
            env.pop(k, None)
    elif provider_name in PRESETS:
        env.update({"ARENA_PROVIDER": "openai", "ARENA_BASE_URL": base_url.strip().rstrip("/"), "ARENA_MODEL": model.strip()})
        if key.strip():
            env["ARENA_API_KEY"] = key.strip()
    if openalex.strip():
        env["ARENA_OPENALEX_KEY"] = openalex.strip()
    for k in KEYS:
        os.environ.pop(k, None)
    os.environ.update(env)
    with open(ENV_PATH, "w") as f:
        f.write("".join(f"{k}={v}\n" for k, v in env.items()))
    os.chmod(ENV_PATH, 0o600)
    _client, last_error = None, None


def clear_all():
    global _client
    for k in KEYS:
        os.environ.pop(k, None)
    if os.path.exists(ENV_PATH):
        os.remove(ENV_PATH)
    _client = None


def provider():
    """'anthropic', 'openai' (compatible endpoint) or 'none' (demo mode)."""
    if os.environ.get("ARENA_FORCE_DEMO") == "1":
        return "none"
    p = os.environ.get("ARENA_PROVIDER")
    if p == "openai" and os.environ.get("ARENA_BASE_URL") and os.environ.get("ARENA_MODEL"):
        return "openai"
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "anthropic"
    return "none"


def live() -> bool:
    return provider() != "none"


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
    stu = getattr(usage, "server_tool_use", None)
    searches = (getattr(stu, "web_search_requests", 0) or 0) if stu else 0
    return (inp * m["in"] + cached * m["in"] * 0.1 + out * m["out"]) / 1e6 + searches * 0.01


def _openai_chat(system, messages, max_tokens):
    base, key = os.environ["ARENA_BASE_URL"].rstrip("/"), os.environ.get("ARENA_API_KEY", "ollama")
    body = {"model": os.environ["ARENA_MODEL"], "max_tokens": max_tokens, "temperature": 0.7,
            "messages": [{"role": "system", "content": system}] + messages}
    r = httpx.post(base + "/chat/completions", json=body, headers={"Authorization": f"Bearer {key}"}, timeout=120)
    if r.status_code >= 400:
        raise RuntimeError(f"{r.status_code}: {r.text[:200]}")
    text = r.json()["choices"][0]["message"]["content"] or ""
    return re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()   # reasoning models: drop the thinking


def complete(model_key, system, messages, max_tokens=600):
    """Return (text, cost_usd). Raises on failure; callers fall back to scripted demo text."""
    if provider() == "openai":
        return _openai_chat(system, messages, max_tokens), 0.0
    r = client().messages.create(model=MODELS[model_key]["id"], max_tokens=max_tokens,
                                 system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                                 messages=messages)
    return "".join(b.text for b in r.content if b.type == "text"), cost_of(model_key, r.usage)


def research(model_key, system, prompt, domains, max_uses=8):
    """Anthropic only: web search restricted to `domains`. Returns (text, [{url,title,page_age}], cost)."""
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
