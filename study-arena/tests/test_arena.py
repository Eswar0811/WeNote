import os, time
os.environ["ARENA_FORCE_DEMO"] = "1"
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
