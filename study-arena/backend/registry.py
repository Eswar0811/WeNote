"""Source registry: normalise URLs, map preprint versions to DOIs, reject duplicates.

The database also enforces uniqueness (see ux_sources_* indexes), so a race between
two agent threads can never insert the same source twice.
"""
import difflib
import re
import sqlite3
import threading
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from . import db

TRACKING_PREFIXES = ("utm_", "mc_", "fbclid", "gclid", "ref", "ref_src", "source", "cmpid", "spm", "igshid")
TITLE_THRESHOLD = 0.9
_lock = threading.Lock()


def normalise_url(url: str) -> str:
    url = (url or "").strip()
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", url):
        url = "https://" + url
    p = urlparse(url)
    host = p.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    host = re.sub(r":(80|443)$", "", host)
    q = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=False)
         if not k.lower().startswith(TRACKING_PREFIXES)]
    q.sort()
    path = re.sub(r"/{2,}", "/", p.path).rstrip("/")
    path = re.sub(r"/index\.(html?|php)$", "", path)
    return urlunparse(("https", host, path, "", urlencode(q), ""))


def extract_doi(url: str):
    """Return a canonical DOI for a URL, mapping arXiv / NBER / SSRN versions of one paper."""
    u = (url or "").strip()
    m = re.search(r"(10\.\d{4,9}/[^\s?#]+)", u)
    if m and ("doi.org" in u or "doi=" in u or "/doi/" in u):
        return m.group(1).lower().rstrip("/.")
    m = re.search(r"arxiv\.org/(?:abs|pdf)/([\w.\-/]+?)(?:v\d+)?(?:\.pdf)?(?:$|[?#])", u)
    if m:
        return ("10.48550/arxiv." + m.group(1)).lower()
    m = re.search(r"nber\.org/papers/(w\d+)", u)
    if m:
        return "10.3386/" + m.group(1).lower()
    m = re.search(r"ssrn\.com/.*abstract_?id=(\d+)", u) or re.search(r"papers\.ssrn\.com/sol3/papers\.cfm\?abstract_id=(\d+)", u)
    if m:
        return "10.2139/ssrn." + m.group(1)
    return None


def _norm_title(t: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", (t or "").lower()).strip()


def title_similarity(a: str, b: str) -> float:
    a, b = _norm_title(a), _norm_title(b)
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def register(session_id, agent_id, url, title="", published="", takeaway="", quote="", tags=None):
    """Try to register a source. Returns (accepted: bool, reason: str, source: dict|None)."""
    if not url:
        return False, "no url", None
    norm = normalise_url(url)
    doi = extract_doi(url)
    site = urlparse(norm).netloc
    with _lock:
        if db.one("SELECT id FROM sources WHERE session_id=? AND url_norm=?", (session_id, norm)):
            return False, "duplicate url", None
        if doi and db.one("SELECT id FROM sources WHERE session_id=? AND doi=?", (session_id, doi)):
            return False, "duplicate doi (same paper, other host)", None
        for row in db.query("SELECT id,title FROM sources WHERE session_id=?", (session_id,)):
            if title and title_similarity(title, row["title"]) > TITLE_THRESHOLD:
                return False, "near-duplicate title", None
        try:
            cur = db.execute(
                "INSERT INTO sources(session_id,agent_id,url,url_norm,doi,title,site,published,takeaway,quote,tags) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (session_id, agent_id, url, norm, doi, title or site, site, published or "",
                 takeaway or "", (quote or "")[:150], db_json(tags or [])))
        except sqlite3.IntegrityError:
            return False, "duplicate (database)", None
        return True, "ok", db.one("SELECT * FROM sources WHERE id=?", (cur.lastrowid,))


def db_json(v):
    import json
    return json.dumps(v)
