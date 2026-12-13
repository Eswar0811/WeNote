"""SQLite storage: the eight tables from the blueprint (plus a few session columns)."""
import json
import os
import sqlite3
import threading
import time

DB_PATH = os.environ.get("ARENA_DB", os.path.join(os.path.dirname(__file__), "..", "arena.db"))
_lock = threading.RLock()
_conn = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, name TEXT, level TEXT, settings TEXT DEFAULT '{}');
CREATE TABLE IF NOT EXISTS topics (id INTEGER PRIMARY KEY, user_id INTEGER, title TEXT, syllabus_chapter TEXT, mastery REAL DEFAULT 0,
  UNIQUE(user_id, title));
CREATE TABLE IF NOT EXISTS modes (id TEXT PRIMARY KEY, method TEXT, solo_or_group TEXT, phases TEXT, agent_roles TEXT);
CREATE TABLE IF NOT EXISTS sessions (id INTEGER PRIMARY KEY, topic_id INTEGER, mode_id TEXT, status TEXT,
  started_at REAL, ended_at REAL, pretest TEXT, recall TEXT, verdict TEXT,
  phase_idx INTEGER DEFAULT 0, minutes TEXT, cost REAL DEFAULT 0, extra TEXT DEFAULT '{}');
CREATE TABLE IF NOT EXISTS agents (id INTEGER PRIMARY KEY, session_id INTEGER, role TEXT, name TEXT, model TEXT,
  voice TEXT, lane TEXT, stance TEXT, status TEXT DEFAULT 'idle', brief TEXT, position TEXT);
CREATE TABLE IF NOT EXISTS sources (id INTEGER PRIMARY KEY, session_id INTEGER, agent_id INTEGER, url TEXT, url_norm TEXT,
  doi TEXT, title TEXT, site TEXT, published TEXT, takeaway TEXT, quote TEXT, tags TEXT DEFAULT '[]');
CREATE UNIQUE INDEX IF NOT EXISTS ux_sources_url ON sources(session_id, url_norm);
CREATE UNIQUE INDEX IF NOT EXISTS ux_sources_doi ON sources(session_id, doi) WHERE doi IS NOT NULL;
CREATE TABLE IF NOT EXISTS turns (id INTEGER PRIMARY KEY, session_id INTEGER, speaker TEXT, agent_id INTEGER, text TEXT,
  cited_source_ids TEXT DEFAULT '[]', audio_url TEXT, t REAL, kind TEXT DEFAULT 'say', phase TEXT);
CREATE TABLE IF NOT EXISTS cards (id INTEGER PRIMARY KEY, user_id INTEGER, topic_id INTEGER, session_id INTEGER,
  question TEXT, answer TEXT, box INTEGER DEFAULT 1, due_at REAL, history TEXT DEFAULT '[]');
"""


def conn():
    global _conn
    if _conn is None:
        _conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _conn.executescript(SCHEMA)
        if not _conn.execute("SELECT 1 FROM users").fetchone():
            _conn.execute("INSERT INTO users(id,name,level) VALUES (1,'Learner','beginner')")
        _conn.commit()
    return _conn


def reset(path=None):
    """Close and re-point the connection (used by tests)."""
    global _conn, DB_PATH
    if _conn is not None:
        _conn.close()
        _conn = None
    if path:
        DB_PATH = path


def execute(sql, args=()):
    with _lock:
        c = conn()
        cur = c.execute(sql, args)
        c.commit()
        return cur


def query(sql, args=()):
    with _lock:
        return [dict(r) for r in conn().execute(sql, args).fetchall()]


def one(sql, args=()):
    rows = query(sql, args)
    return rows[0] if rows else None


def jl(v, default=None):
    if v is None or v == "":
        return default
    try:
        return json.loads(v)
    except (TypeError, ValueError):
        return default


def now():
    return time.time()
