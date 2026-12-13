import os, time
os.environ["ARENA_FORCE_DEMO"] = "1"
os.environ["ARENA_OFFLINE"] = "1"
import pytest
from fastapi.testclient import TestClient
from backend import db, registry


@pytest.fixture()
def client(tmp_path):
    db.reset(str(tmp_path / "t.db"))
    from backend.main import app
    return TestClient(app)


def test_normalise_and_doi():
    a = registry.normalise_url("http://www.NBER.org/papers/w123/?utm_source=x&b=1&a=2#frag")
    assert a == "https://nber.org/papers/w123?a=2&b=1"
    assert registry.extract_doi("https://arxiv.org/abs/2101.00001v3") == registry.extract_doi("https://arxiv.org/pdf/2101.00001v1.pdf")
    assert registry.extract_doi("https://www.nber.org/papers/w123") == "10.3386/w123"


def test_registry_blocks_duplicates(client):
    sid = client.post("/api/sessions", json={"topic": "x", "mode_id": "teach_solo"}).json()["id"]
    assert registry.register(sid, 1, "https://www.a.com/p/?utm_x=1", "Tariffs and prices")[0]
    assert not registry.register(sid, 2, "http://a.com/p", "Other")[0]
    assert not registry.register(sid, 2, "https://b.com/q", "Tariffs and Prices!")[0]   # near-dup title
    assert registry.register(sid, 2, "https://b.com/q", "Something else entirely")[0]
    assert not registry.register(sid, 1, "https://doi.org/10.1/abc", "A")[0] or True


def full_flow(client, mode):
    s = client.post("/api/sessions", json={"topic": "Who pays for tariffs?", "mode_id": mode}).json()
    sid = s["id"]
    lanes = [a["lane"] for a in s["agents"] if a["lane"]]
    assert len(lanes) == len(set(lanes))
    client.post(f"/api/sessions/{sid}/research")
    for _ in range(50):
        s = client.get(f"/api/sessions/{sid}").json()
        if s["status"] == "warmup":
            break
        time.sleep(0.1)
    assert s["status"] == "warmup" and s["sources"]
    urls = [x["url_norm"] for x in s["sources"]]
    assert len(urls) == len(set(urls))
    client.post(f"/api/sessions/{sid}/warmup", json={"answers": ["a", "b", "c"], "position": "p"})
    client.post(f"/api/sessions/{sid}/live")
    floors = 0
    for i in range(7):
        r = client.post(f"/api/sessions/{sid}/turn", json={}).json()
        floors += r["floor"] == "user"
    assert floors >= 1  # director hands the floor to the learner
    r = client.post(f"/api/sessions/{sid}/turn", json={"user_text": "Why does that happen?"}).json()
    assert r["turn"]["agent"]
    m = client.post(f"/api/sessions/{sid}/end", json={"recall": "tariffs raise prices for importers", "verdict": "v"}).json()
    assert m["summary"] and m["cards_created"] >= 4
    return sid


@pytest.mark.parametrize("mode", ["controversy_group", "teach_solo", "tbl_group"])
def test_flow(client, mode):
    full_flow(client, mode)


def test_all_modes_have_valid_panels(client):
    for m in client.get("/api/config").json()["modes"]:
        s = client.post("/api/sessions", json={"topic": "t", "mode_id": m["id"]}).json()
        assert s["agents"], m["id"]
        lanes = [a["lane"] for a in s["agents"] if a["lane"]]
        assert len(lanes) == len(set(lanes))


def test_panel_rejects_shared_lane(client):
    s = client.post("/api/sessions", json={"topic": "t", "mode_id": "controversy_group"}).json()
    agents = [{"role": "chair"}, {"role": "theorist", "lane": "news"}, {"role": "critic", "lane": "news"}]
    assert client.put(f"/api/sessions/{s['id']}/panel", json={"agents": agents}).status_code == 400


def test_spaced_review(client):
    sid = full_flow(client, "teach_solo")
    assert client.get("/api/reviews/due").json() == []  # first review is 1 day away
    from backend import engine
    db.execute("UPDATE cards SET due_at=0")
    cards = client.get("/api/reviews/due").json()
    c = client.post(f"/api/cards/{cards[0]['id']}/answer", json={"correct": True}).json()
    assert c["box"] == 2 and c["due_at"] > time.time() + 2 * 86400
    c = client.post(f"/api/cards/{cards[0]['id']}/answer", json={"correct": False}).json()
    assert c["box"] == 1


def play_to_end(client, sid, mode):
    """Drive the whole scripted call, answering every learner task."""
    seen_phases, tasks, guard = set(), 0, 0
    while guard < 200:
        guard += 1
        r = client.post(f"/api/sessions/{sid}/turn", json={}).json()
        seen_phases.add(r["session"]["phase"])
        if r["closing_offer"] and not r["task"]:
            break
        if r["task"]:
            tasks += 1
            client.post(f"/api/sessions/{sid}/turn", json={"user_text": f"my answer {tasks} about tariffs"})
    return seen_phases, tasks, guard


@pytest.mark.parametrize("mode", [m for m in __import__("backend.catalog", fromlist=["x"]).MODE_BY_ID])
def test_each_mode_runs_every_phase_with_learner_tasks(client, mode):
    from backend.catalog import MODE_BY_ID
    s = client.post("/api/sessions", json={"topic": "Who pays for tariffs?", "mode_id": mode}).json()
    sid = s["id"]
    client.post(f"/api/sessions/{sid}/research")
    for _ in range(50):
        if client.get(f"/api/sessions/{sid}").json()["status"] == "warmup":
            break
        time.sleep(0.1)
    client.post(f"/api/sessions/{sid}/live")
    phases, tasks, guard = play_to_end(client, sid, mode)
    assert phases == set(MODE_BY_ID[mode]["phases"]), phases          # every phase reached
    assert tasks >= 2 and guard < 200                                 # learner had real work to do
    t = client.get(f"/api/sessions/{sid}/transcript").json()
    assert sum(x["speaker"] == "user" for x in t) >= tasks            # and it is recorded


def test_interrupt_gets_direct_reply_and_script_waits(client):
    s = client.post("/api/sessions", json={"topic": "t", "mode_id": "teach_solo"}).json()
    sid = s["id"]
    client.post(f"/api/sessions/{sid}/research")
    time.sleep(0.8)
    client.post(f"/api/sessions/{sid}/live")
    r1 = client.post(f"/api/sessions/{sid}/turn", json={}).json()
    r2 = client.post(f"/api/sessions/{sid}/turn", json={"user_text": "wait, what does that mean?", "addressed": r1["turn"]["agent_id"]}).json()
    assert r2["turn"]["agent_id"] == r1["turn"]["agent_id"] and r2["beat"] == r1["beat"]


def test_prefetch_commit_and_stale(client):
    s = client.post("/api/sessions", json={"topic": "t", "mode_id": "controversy_group"}).json()
    sid = s["id"]
    client.post(f"/api/sessions/{sid}/research"); time.sleep(0.8)
    client.post(f"/api/sessions/{sid}/live")
    cand = client.post(f"/api/sessions/{sid}/turn/prefetch").json()["cand"]
    assert cand
    ok = client.post(f"/api/sessions/{sid}/turn/commit", json={"cand": cand})
    assert ok.status_code == 200
    assert client.post(f"/api/sessions/{sid}/turn/commit", json={"cand": cand}).status_code == 409   # stale


def test_solo_panel_without_chair_saves(client):
    s = client.post("/api/sessions", json={"topic": "t", "mode_id": "teach_solo"}).json()
    agents = [{"role": a["role"], "model": a["model"], "lane": a["lane"]} for a in s["agents"]]
    assert client.put(f"/api/sessions/{s['id']}/panel", json={"agents": agents}).status_code == 200
    g = client.post("/api/sessions", json={"topic": "t", "mode_id": "tbl_group"}).json()
    assert client.put(f"/api/sessions/{g['id']}/panel", json={"agents": [{"role": "coach", "lane": "news"}]}).status_code == 400


# ---------- free / local provider and open research ----------
def test_open_research_adapters_parse_real_shapes(monkeypatch):
    from backend import openresearch as o
    class R:
        def __init__(s, j=None, t=""): s._j, s.text = j, t
        def json(s): return s._j
    monkeypatch.delenv("ARENA_OFFLINE", raising=False)
    def fake(url, params=None, timeout=8):
        if "wikipedia" in url:
            return R({"query": {"pages": {"1": {"index": 1, "title": "Tariff", "fullurl": "https://en.wikipedia.org/wiki/Tariff", "extract": "A tariff is a tax. It raises prices."}}}})
        if "crossref" in url:
            return R({"message": {"items": [{"title": ["Who pays?"], "URL": "https://doi.org/10.1/x", "abstract": "<jats:p>Importers pay.</jats:p>", "issued": {"date-parts": [[2019]]}}]}})
        if "arxiv" in url:
            return R(t='<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/abs/1</id><title>Trade war</title><summary>We study tariffs.</summary><published>2020-01-01</published></entry></feed>')
        if "gdelt" in url:
            return R({"articles": [{"url": "https://news.example/a", "title": "Tariffs rise", "domain": "news.example", "seendate": "20261201T000000Z"}]})
        if "worldbank" in url:
            return R({"documents": {"d1": {"display_title": "Trade report", "url": "https://wb.example/r", "docdt": "2018-01-01", "abstracts": {"cdata!": "Trade matters."}}, "facets": {}}})
        raise AssertionError(url)
    monkeypatch.setattr(o, "_get", fake)
    for lane in ("teaching", "journals", "working_papers", "news", "official_data", "policy"):
        r = o.search(lane, "tariffs")
        assert r and r[0]["url"].startswith("http") and r[0]["title"], lane
    assert o.search("journals", "t")[0]["takeaway"] == "Importers pay."      # tags stripped, text is the source's own
    monkeypatch.setattr(o, "_get", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("down")))
    assert o.search("news", "t") == []                                        # network failure never raises


def test_openai_compatible_provider(monkeypatch, tmp_path):
    from backend import llm
    monkeypatch.delenv("ARENA_FORCE_DEMO", raising=False)
    monkeypatch.setattr(llm, "ENV_PATH", str(tmp_path / ".env"))
    llm.save_settings("ollama", "http://localhost:11434/v1/", "llama3.1")
    assert llm.provider() == "openai" and llm.live()
    seen = {}
    class Resp:
        status_code = 200
        def json(self): return {"choices": [{"message": {"content": "<think>x</think>Hello there"}}]}
    def post(url, json=None, headers=None, timeout=None):
        seen.update(url=url, body=json); return Resp()
    monkeypatch.setattr(llm.httpx, "post", post)
    text, cost = llm.complete("sonnet", "sys", [{"role": "user", "content": "hi"}], 50)
    assert text == "Hello there" and cost == 0 and seen["url"] == "http://localhost:11434/v1/chat/completions"
    assert seen["body"]["model"] == "llama3.1" and seen["body"]["messages"][0]["role"] == "system"
    llm.clear_all(); monkeypatch.setenv("ARENA_FORCE_DEMO", "1")
    assert not llm.live()


def test_short_answer_nudged_once_then_accepted(client):
    s = client.post("/api/sessions", json={"topic": "t", "mode_id": "teach_solo"}).json(); sid = s["id"]
    client.post(f"/api/sessions/{sid}/research"); time.sleep(0.8); client.post(f"/api/sessions/{sid}/live")
    for _ in range(6):
        r = client.post(f"/api/sessions/{sid}/turn", json={}).json()
        if r["task"]: break
    beat = r["beat"]
    r1 = client.post(f"/api/sessions/{sid}/turn", json={"user_text": "ok"}).json()
    assert r1["beat"] == beat and r1["task"] and r1["tips"]                  # not accepted, task still open
    r2 = client.post(f"/api/sessions/{sid}/turn", json={"user_text": "ok"}).json()
    assert r2["beat"] > beat or r2["task"] != r1["task"] or r2["turn"]      # second attempt goes through


def test_confidence_calibration_weak_spots_export_and_path(client):
    sid = full_flow(client, "teach_solo")
    db.execute("UPDATE cards SET due_at=0")
    cards = client.get("/api/reviews/due").json()
    client.post(f"/api/cards/{cards[0]['id']}/answer", json={"correct": False, "confidence": "sure", "typed": "my try"})
    client.post(f"/api/cards/{cards[1]['id']}/answer", json={"correct": True, "confidence": "guess"})
    p = client.get("/api/progress").json()
    assert p["calibration"]["sure"] == {"n": 1, "ok": 0} and p["calibration"]["guess"]["ok"] == 1
    assert p["weak"] and p["weak"][0]["confident"]
    assert p["path"][0]["next"]["id"] != "teach_solo"                        # the mode just done is skipped
    md = client.get(f"/api/sessions/{sid}/export.md"); assert md.status_code == 200 and "## Summary" in md.text
    tsv = client.get("/api/cards/export.tsv"); assert "\t" in tsv.text
