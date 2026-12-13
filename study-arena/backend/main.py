"""FastAPI app: JSON API + static front end."""
import os

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import db, engine, llm
from .catalog import LANES, MODELS, MODES, ROLES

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


class Answer(BaseModel):
    correct: bool


def need(sid):
    s = engine.full_session(sid)
    if not s:
        raise HTTPException(404, "no such session")
    return s


@app.get("/api/config")
def config():
    return {"live": llm.live(), "modes": MODES, "lanes": LANES, "models": MODELS,
            "roles": {k: {**v, "key": k} for k, v in ROLES.items()}}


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
    need(sid)
    seats = [{"role": a["role"], "name": a.get("name") or ROLES[a["role"]]["name"], "model": a.get("model") or ROLES[a["role"]]["model"],
              "lane": a.get("lane") or None, "stance": a.get("stance"), "voice": ROLES[a["role"]]["voice"]} for a in body.agents]
    if not any(s["role"] == "chair" for s in seats) and len(seats) > 1:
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


app.mount("/static", StaticFiles(directory=FRONT), name="static")


@app.get("/")
def index():
    return FileResponse(os.path.join(FRONT, "index.html"))
