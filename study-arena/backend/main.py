"""FastAPI app: JSON API + static front end."""
import os

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import db, engine, llm
from .catalog import LANES, MODELS, MODES, ROLES, TTS

app = FastAPI(title="Study Arena")
FRONT = os.path.join(os.path.dirname(__file__), "..", "frontend")


class NewSession(BaseModel):
    topic: str
    mode_id: str
    sources: list[dict] = []


class Panel(BaseModel):
    agents: list[dict]


class Warmup(BaseModel):
    answers: list[str] = []
    position: str = ""


class TurnIn(BaseModel):
    user_text: str | None = None
    addressed: int | None = None
    action: str | None = None


class EndIn(BaseModel):
    recall: str = ""
    verdict: str = ""


class KeyIn(BaseModel):
    key: str


class SettingsIn(BaseModel):
    provider: str
    base_url: str = ""
    model: str = ""
    key: str = ""
    openalex: str = ""


class Commit(BaseModel):
    cand: dict


class Answer(BaseModel):
    correct: bool
    confidence: str | None = None
    typed: str = ""


def need(sid):
    s = engine.full_session(sid)
    if not s:
        raise HTTPException(404, "no such session")
    return s


@app.get("/api/config")
def config():
    return {"live": llm.live(), "llm_error": llm.last_error, "provider": llm.provider(), "modes": MODES, "lanes": LANES, "models": MODELS,
            "roles": {k: {**v, "key": k, "tts": TTS[k][0]} for k, v in ROLES.items()}}


@app.get("/api/home")
def home():
    recent = db.query("SELECT s.id, s.mode_id, s.status, s.started_at, t.title FROM sessions s JOIN topics t ON t.id=s.topic_id "
                      "ORDER BY s.id DESC LIMIT 6")
    return {"due": len(engine.due_cards(500)), "recent": recent, "streak": engine.streak()}


@app.post("/api/sessions")
def create(body: NewSession):
    if not body.topic.strip():
        raise HTTPException(400, "topic required")
    if body.mode_id not in {m["id"] for m in MODES}:
        raise HTTPException(400, "unknown mode")
    return engine.full_session(engine.create_session(body.topic, body.mode_id, body.sources))


@app.get("/api/sessions/{sid}")
def get_session(sid: int):
    return need(sid)


@app.put("/api/sessions/{sid}/panel")
def set_panel(sid: int, body: Panel):
    sess = need(sid)
    seats = [{"role": a["role"], "name": a.get("name") or ROLES[a["role"]]["name"], "model": a.get("model") or ROLES[a["role"]]["model"],
              "lane": a.get("lane") or None, "stance": a.get("stance"), "voice": ROLES[a["role"]]["voice"]} for a in body.agents]
    if sess["mode"]["solo_or_group"] == "group" and not any(s["role"] == "chair" for s in seats):
        raise HTTPException(400, "a group panel needs a chair")
    try:
        engine.save_panel(sid, seats)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return engine.full_session(sid)


@app.post("/api/sessions/{sid}/research")
def research(sid: int):
    need(sid)
    engine.start_research(sid)
    return engine.full_session(sid)


@app.post("/api/sessions/{sid}/warmup")
def warmup(sid: int, body: Warmup):
    need(sid)
    engine.save_warmup(sid, body.answers, body.position)
    return {"ok": True}


@app.post("/api/sessions/{sid}/live")
def live(sid: int):
    s = need(sid)
    if s["status"] not in ("warmup", "live"):
        raise HTTPException(400, "research not finished")
    engine.go_live(sid)
    return engine.full_session(sid)


@app.post("/api/sessions/{sid}/turn")
def turn(sid: int, body: TurnIn):
    need(sid)
    try:
        return engine.take_turn(sid, body.user_text, body.addressed, body.action)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/sessions/{sid}/turn/prefetch")
def prefetch(sid: int):
    need(sid)
    try:
        return {"cand": engine.propose_turn(sid)}
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/sessions/{sid}/turn/commit")
def commit(sid: int, body: Commit):
    need(sid)
    try:
        return engine.commit_turn(sid, body.cand)
    except ValueError as e:
        raise HTTPException(409, str(e))


@app.get("/api/settings")
def get_settings():
    return {**llm.settings(), "live": llm.live(), "error": llm.last_error}


@app.post("/api/settings")
def put_settings(body: SettingsIn):
    if body.provider == "none":
        llm.clear_all()
    elif body.provider == "anthropic":
        if not (body.key.strip() or os.environ.get("ANTHROPIC_API_KEY")):
            raise HTTPException(400, "Paste your Anthropic API key (starts with sk-ant-).")
        llm.save_settings("anthropic", key=body.key, openalex=body.openalex)
    else:
        if not body.base_url.strip() or not body.model.strip():
            raise HTTPException(400, "Base URL and model name are required.")
        llm.save_settings(body.provider, body.base_url, body.model, body.key, body.openalex)
    return {"live": llm.live(), "provider": llm.provider()}


@app.post("/api/settings/test")
def test_settings():
    try:
        text, _ = llm.complete("haiku", "Reply with one word.", [{"role": "user", "content": "Say: ready"}], 20)
        llm.last_error = None
        return {"ok": True, "reply": text[:80]}
    except Exception as e:
        llm.last_error = str(e)[:300]
        return {"ok": False, "error": llm.last_error}


@app.get("/api/sessions/{sid}/export.md")
def export_md(sid: int):
    need(sid)
    return Response(engine.export_markdown(sid), media_type="text/markdown",
                    headers={"Content-Disposition": f'attachment; filename="study-arena-{sid}.md"'})


@app.get("/api/cards/export.tsv")
def export_cards(session_id: int | None = None):
    return Response(engine.export_cards_tsv(session_id), media_type="text/tab-separated-values",
                    headers={"Content-Disposition": 'attachment; filename="study-arena-cards.tsv"'})


@app.post("/api/sessions/{sid}/phase/next")
def phase_next(sid: int):
    need(sid)
    engine.next_phase(sid)
    return engine.full_session(sid)


@app.post("/api/sessions/{sid}/pin")
def pin(sid: int, body: TurnIn):
    need(sid)
    engine.pin(sid, body.user_text or "")
    return engine.idea_board(sid)


@app.post("/api/sessions/{sid}/end")
def end(sid: int, body: EndIn):
    s = need(sid)
    if s["status"] == "ended":
        return s["minutes"]
    return engine.end_call(sid, body.recall, body.verdict)


@app.get("/api/sessions/{sid}/transcript")
def transcript(sid: int):
    s = need(sid)
    return [engine._turn_view(t, s) for t in engine._turns(sid)]


@app.get("/api/reviews/due")
def due():
    return engine.due_cards()


@app.post("/api/cards/{cid}/answer")
def card_answer(cid: int, body: Answer):
    try:
        return engine.answer_card(cid, body.correct, body.confidence, body.typed)
    except KeyError:
        raise HTTPException(404, "no such card")


@app.get("/api/progress")
def progress():
    return engine.progress()




# ---------- neural text-to-speech (optional; the UI falls back to browser voices) ----------
_tts_cache, _tts_status = {}, {"ok": None, "at": 0.0}
_ALLOWED = {v[0]: v for v in TTS.values()}


async def _synth(text, voice, rate, pitch):
    import edge_tts
    comm = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch)
    out = bytearray()
    async for ch in comm.stream():
        if ch["type"] == "audio":
            out += ch["data"]
    return bytes(out)


@app.get("/api/tts")
async def tts(text: str, voice: str):
    import asyncio
    if voice not in _ALLOWED or not text.strip() or len(text) > 700:
        raise HTTPException(400, "bad voice or text")
    key = (text, voice)
    if key not in _tts_cache:
        try:
            _tts_cache[key] = await asyncio.wait_for(_synth(text, *_ALLOWED[voice]), 15)
        except Exception as e:
            raise HTTPException(503, f"tts unavailable: {e}")
        if not _tts_cache[key]:
            raise HTTPException(503, "tts returned no audio")
        if len(_tts_cache) > 300:
            _tts_cache.pop(next(iter(_tts_cache)))
    return Response(_tts_cache[key], media_type="audio/mpeg", headers={"Cache-Control": "max-age=3600"})


@app.get("/api/tts/status")
async def tts_status():
    import asyncio, time
    if _tts_status["ok"] is None or (not _tts_status["ok"] and time.time() - _tts_status["at"] > 60):
        try:
            data = await asyncio.wait_for(_synth("Hello", *_ALLOWED["en-US-JennyNeural"]), 8)
            _tts_status["ok"] = bool(data)
        except Exception:
            _tts_status["ok"] = False
        _tts_status["at"] = time.time()
    return {"neural": _tts_status["ok"]}


app.mount("/static", StaticFiles(directory=FRONT), name="static")


@app.get("/")
def index():
    return FileResponse(os.path.join(FRONT, "index.html"))
