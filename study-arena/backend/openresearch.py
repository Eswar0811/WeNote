"""Keyless, free research sources, mapped onto the blueprint's source lanes.

This is what replaces Anthropic's web-search tool when you run on a free or local model, and it also gives demo mode
REAL links with REAL abstracts instead of search-page stubs. Every adapter is defensive: a network failure returns [].
Summaries are extractive (first sentences of the source's own abstract), so nothing is invented.
"""
import os
import re
import xml.etree.ElementTree as ET
from urllib.parse import quote_plus

import httpx

UA = {"User-Agent": "StudyArena/1.0 (learning app)"}


def _get(url, params=None, timeout=8):
    r = httpx.get(url, params=params, headers=UA, timeout=timeout, follow_redirects=True)
    r.raise_for_status()
    return r


def _clean(t):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t or "")).strip()


def _first(text, n=230):
    text = _clean(text)
    if len(text) <= n:
        return text
    cut = text[:n]
    return (cut[:cut.rfind(" ")] if " " in cut else cut) + "…"


def _item(url, title, abstract="", date=""):
    return {"url": url, "title": _clean(title), "page_age": str(date or ""), "takeaway": _first(abstract),
            "quote": _first(abstract.split(". ")[0] if abstract else "", 150) if abstract else ""}


def wikipedia(q):
    d = _get("https://en.wikipedia.org/w/api.php", {"action": "query", "generator": "search", "gsrsearch": q, "gsrlimit": 5,
             "prop": "extracts|info", "exintro": 1, "explaintext": 1, "exsentences": 3, "inprop": "url", "format": "json"}).json()
    pages = sorted(d.get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
    return [_item(p["fullurl"], p["title"] + " (Wikipedia)", p.get("extract", "")) for p in pages if p.get("fullurl")]


def crossref(q, kind="journal-article"):
    f = {"query": q, "rows": 6, "select": "title,URL,abstract,issued,container-title,DOI"}
    if kind:
        f["filter"] = "type:" + kind
    out = []
    for w in _get("https://api.crossref.org/works", f).json()["message"]["items"]:
        title = (w.get("title") or [""])[0]
        if not title:
            continue
        yr = (w.get("issued", {}).get("date-parts") or [[""]])[0][0]
        venue = (w.get("container-title") or [""])[0]
        out.append(_item(w.get("URL"), title, w.get("abstract") or (f"Published in {venue}." if venue else ""), yr))
    return out


def arxiv(q):
    root = ET.fromstring(_get("https://export.arxiv.org/api/query", {"search_query": f"all:{q}", "max_results": 6, "sortBy": "relevance"}).text)
    ns = {"a": "http://www.w3.org/2005/Atom"}
    out = []
    for e in root.findall("a:entry", ns):
        out.append(_item(e.findtext("a:id", "", ns), e.findtext("a:title", "", ns), e.findtext("a:summary", "", ns), (e.findtext("a:published", "", ns) or "")[:4]))
    return out


def gdelt(q):
    d = _get("https://api.gdeltproject.org/api/v2/doc/doc", {"query": q, "mode": "artlist", "maxrecords": 8, "format": "json", "sort": "datedesc"}).json()
    return [_item(a["url"], a.get("title", ""), "News headline from " + a.get("domain", "") + ".", (a.get("seendate") or "")[:8]) for a in d.get("articles", []) if a.get("url")]


def worldbank(q):
    d = _get("https://search.worldbank.org/api/v2/wds", {"format": "json", "qterm": q, "rows": 6, "fl": "display_title,url,docdt,abstracts"}).json()
    out = []
    for doc in (d.get("documents") or {}).values():
        if isinstance(doc, dict) and doc.get("url"):
            ab = doc.get("abstracts")
            out.append(_item(doc["url"], doc.get("display_title", ""), ab.get("cdata!", "") if isinstance(ab, dict) else (ab or ""), (doc.get("docdt") or "")[:4]))
    return out


def openalex(q):
    key = os.environ.get("ARENA_OPENALEX_KEY")
    if not key:
        return []
    out = []
    for w in _get("https://api.openalex.org/works", {"search": q, "per-page": 6, "api_key": key}).json().get("results", []):
        inv = w.get("abstract_inverted_index") or {}
        words = sorted(((i, t) for t, pos in inv.items() for i in pos))
        out.append(_item(w.get("doi") or w.get("id"), w.get("display_name", ""), " ".join(t for _, t in words), w.get("publication_year")))
    return out


LANE_ADAPTERS = {
    "teaching": [wikipedia],
    "working_papers": [arxiv, lambda q: crossref(q, "posted-content")],
    "journals": [crossref, openalex],
    "official_data": [worldbank],
    "policy": [lambda q: crossref(q + " policy", None), openalex],
    "news": [gdelt],
}


def search(lane_key, topic):
    """Return up to ~8 results for a lane. Never raises."""
    if os.environ.get("ARENA_OFFLINE") == "1":
        return []
    out = []
    for fn in LANE_ADAPTERS.get(lane_key, [wikipedia]):
        try:
            out += fn(topic)
        except Exception:
            continue
    return [x for x in out if x.get("url") and x.get("title")]


def extractive_brief(agent_name, role_title, sub_question, items):
    if not items:
        return "", ""
    best = items[0]
    brief = f"{agent_name} ({role_title}) looked at: {sub_question} Found {len(items)} sources. " + " ".join(f"{i['title']}: {i['takeaway']}" for i in items[:3])
    return brief[:900], f"Start from {best['title']}: {best['takeaway'][:140]}"
