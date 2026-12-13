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


class Commit(BaseModel):
    cand: dict


class Answer(BaseModel):
    correct: bool


def need(sid):
    s = engine.full_session(sid)
    if not s:
        raise HTTPException(404, "no such session")
    return s


@app.get("/api/config")
def config():
    return {"live": llm.live(), "llm_error": llm.last_error, "modes": MODES, "lanes": LANES, "models": MODELS,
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


@app.post("/api/settings/key")
def set_key(body: KeyIn):
    if not body.key.strip().startswith("sk-"):
        raise HTTPException(400, "That does not look like an Anthropic API key (it should start with sk-).")
    llm.save_key(body.key)
    return {"live": llm.live()}


@app.delete("/api/settings/key")
def del_key():
    os.environ.pop("ANTHROPIC_API_KEY", None)
    p = os.path.join(os.path.dirname(__file__), "..", ".env")
    if os.path.exists(p):
        os.remove(p)
    llm._client = None
    return {"live": llm.live()}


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
        return engine.answer_card(cid, body.correct)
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
