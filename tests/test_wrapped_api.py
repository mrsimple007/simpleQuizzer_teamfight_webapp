"""🎆 GET /api/wrapped: the 2026 story's numbers (wrapped_api)."""
from datetime import datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import game_api
import wrapped_api

STATS = {"quizzes": 12, "questions": 120, "correct": 90, "accuracy": 75, "minutes": 95, "active_days": 7,
         "best_day": "2026-05-10", "best_day_n": 3, "best_month": 5, "months": [0, 0, 0, 0, 9, 3],
         "days": "0" * 129 + "4" + "x" * 3 + "0" * 232, "subjects": [{"title": "Tarix", "n": 5}, {"n": 2}, "bad"],
         "created": 1, "reach": 2, "joined": "2026-03-05", "top_pct": 30, "players": 500,
         "community": {"players": 18234, "quizzes": 1214560, "questions": 21873400, "correct": 1},
         "name": "Ali", "lang": "uz", "user_id": 42}


@pytest.fixture
def client(monkeypatch):
    calls, events = [], []

    async def rpc(name, params):
        calls.append((name, params))
        if params["p_user_id"] == 7:
            raise RuntimeError("PGRST202")
        return dict(STATS)

    monkeypatch.setattr(game_api, "_rpc", rpc)
    monkeypatch.setattr(game_api, "event", lambda kind, n=1: events.append(kind))
    monkeypatch.setattr(wrapped_api, "_cache", {})
    monkeypatch.setattr(wrapped_api, "is_open", lambda now=None: True)
    uid = {"id": 42}
    app = FastAPI()
    app.include_router(wrapped_api.build_router(lambda: dict(uid)))
    c = TestClient(app)
    c.calls, c.events, c.uid = calls, events, uid
    return c


def test_returns_only_my_safe_numbers(client):
    r = client.get("/api/wrapped").json()
    assert r["quizzes"] == 12 and r["months"] == [0, 0, 0, 0, 9, 3, 0, 0, 0, 0, 0, 0]
    assert len(r["days"]) == 365 and set(r["days"]) <= set("01234") and r["days"][129] == "4"
    assert r["subjects"] == [{"title": "Tarix", "n": 5}]
    assert r["community"] == {"players": 18234, "quizzes": 1214560, "questions": 21873400}
    assert "user_id" not in r and "name" not in r and r["share_link"].endswith("start=src_wrapped2026")
    assert client.calls == [("wrapped_2026_view", {"p_user_id": 42})] and client.events == ["wrapped_open"]


def test_cached_for_ten_minutes(client):
    client.get("/api/wrapped")
    client.get("/api/wrapped")
    assert len(client.calls) == 1


def test_not_ready_before_migration(client):
    client.uid["id"] = 7
    assert client.get("/api/wrapped").status_code == 503


def test_closed_outside_window(client, monkeypatch):
    monkeypatch.setattr(wrapped_api, "is_open", lambda now=None: False)
    r = client.get("/api/wrapped")
    assert r.status_code == 409 and client.calls == []


@pytest.mark.parametrize("when,open_", [
    (datetime(2026, 12, 24, 20, 0, tzinfo=wrapped_api.TASHKENT), True),           # before the broadcast too
    (datetime(2027, 1, 15, 23, 59, tzinfo=wrapped_api.TASHKENT), True),
    (datetime(2027, 1, 16, 0, 0, tzinfo=wrapped_api.TASHKENT), False),
])
def test_window(when, open_):
    assert wrapped_api.is_open(when) is open_


def test_no_community_and_no_rank():
    r = wrapped_api.public({"quizzes": 1})
    assert r["community"] is None and r["top_pct"] is None and r["days"] == "" and len(r["months"]) == 12


# ── 📤 share one slide to a Story ─────────────────────────────────────────────────────

@pytest.fixture
def share_client(client, monkeypatch):
    monkeypatch.setattr(wrapped_api, "_pics", wrapped_api.OrderedDict())
    monkeypatch.setattr(wrapped_api, "_rate", {})
    app = FastAPI()
    app.include_router(wrapped_api.build_router(lambda: {"id": client.uid["id"], "first_name": "Ali"}))
    app.include_router(wrapped_api.build_public_router())
    c = TestClient(app)
    c.calls, c.uid = client.calls, client.uid
    return c


@pytest.mark.parametrize("slide", ["cover", "numbers", "calendar", "subjects", "rank", "family", "end"])
def test_share_draws_each_slide(share_client, slide):
    r = share_client.post("/api/wrapped/share", json={"slide": slide, "lang": "ru"})
    assert r.status_code == 200, r.text
    url = r.json()["url"]
    assert url.startswith("https://") and url.endswith(".jpg")
    img = share_client.get("/api/wrapped/img/" + url.rsplit("/", 1)[1])
    assert img.status_code == 200 and img.headers["content-type"] == "image/jpeg" and img.content[:3] == b"\xff\xd8\xff"


def test_share_rejects_and_limits(share_client):
    assert share_client.post("/api/wrapped/share", json={"slide": "evil"}).status_code == 400
    assert share_client.get("/api/wrapped/img/nope.jpg").status_code == 404
    assert share_client.get("/api/wrapped/img/" + "a" * 30 + ".png").status_code == 404
    codes = [share_client.post("/api/wrapped/share", json={"slide": "numbers", "demo": True}).status_code
             for _ in range(wrapped_api.SHARES_PER_MIN + 1)]
    assert codes[:-1] == [200] * wrapped_api.SHARES_PER_MIN and codes[-1] == 429


def test_pictures_expire_and_are_capped(monkeypatch):
    monkeypatch.setattr(wrapped_api, "_pics", wrapped_api.OrderedDict())
    t0 = 1000.0
    first = wrapped_api.keep_picture(b"x", now=t0)
    for _ in range(wrapped_api.PICS_MAX):
        wrapped_api.keep_picture(b"y", now=t0)
    assert first not in wrapped_api._pics and len(wrapped_api._pics) == wrapped_api.PICS_MAX
    wrapped_api.keep_picture(b"z", now=t0 + wrapped_api.PICS_TTL + 1)
    assert len(wrapped_api._pics) == 1
