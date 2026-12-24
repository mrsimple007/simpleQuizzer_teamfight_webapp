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


@pytest.mark.parametrize("when,early,open_", [
    (datetime(2026, 12, 30, 8, 59, tzinfo=wrapped_api.TASHKENT), "0", False),
    (datetime(2026, 12, 30, 9, 0, tzinfo=wrapped_api.TASHKENT), "0", True),
    (datetime(2026, 12, 25, 12, 0, tzinfo=wrapped_api.TASHKENT), "1", True),       # WRAPPED_EARLY=1
    (datetime(2027, 1, 16, 0, 0, tzinfo=wrapped_api.TASHKENT), "1", False),        # over, even early
])
def test_window(monkeypatch, when, early, open_):
    monkeypatch.setenv("WRAPPED_EARLY", early)
    assert wrapped_api.is_open(when) is open_


def test_no_community_and_no_rank():
    r = wrapped_api.public({"quizzes": 1})
    assert r["community"] is None and r["top_pct"] is None and r["days"] == "" and len(r["months"]) == 12
