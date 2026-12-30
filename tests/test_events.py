"""📈 Counts for the owner's /app_stats: game_api.event, POST /api/game/seen, room events."""
import asyncio

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import game_api


@pytest.fixture
def bumps(monkeypatch):
    calls = []
    monkeypatch.setattr(game_api, "event", lambda kind, n=1: calls.append(("game_event_bump", {"p_kind": kind, "p_n": n})))
    game_api._seen.clear()
    game_api._seen["day"] = set()
    return calls


def client(uid=42):
    app = FastAPI()
    app.include_router(game_api.build_router(lambda: {"id": uid}))
    return TestClient(app)


def test_rating_open_counted_once_a_day_per_user(bumps):
    c = client(42)
    assert c.post("/api/game/seen", json={"what": "rating"}).json() == {"ok": True}
    c.post("/api/game/seen", json={"what": "rating"})
    client(43).post("/api/game/seen", json={"what": "rating"})
    assert bumps == [("game_event_bump", {"p_kind": "rating_open", "p_n": 1})] * 2


def test_seen_rejects_unknown_screens_and_sends_no_ids(bumps):
    c = client()
    assert c.post("/api/game/seen", json={"what": "admin"}).status_code == 400
    assert c.post("/api/game/seen", json={"what": "x" * 40}).status_code == 422
    assert bumps == []
    c.post("/api/game/seen", json={"what": "rating"})
    assert all(set(p) == {"p_kind", "p_n"} for _, p in bumps)


def test_seen_off_with_the_game_switch(bumps, monkeypatch):
    monkeypatch.setenv("GAME_ENABLED", "0")
    assert client().post("/api/game/seen", json={"what": "rating"}).status_code == 404
    assert bumps == []


def test_event_failure_is_quiet(monkeypatch, caplog):
    async def boom(name, params):
        raise RuntimeError("https://secret-url relation does not exist")

    def later(fn, what):
        asyncio.run(fn())
    monkeypatch.setattr(game_api, "_rpc", boom)
    monkeypatch.setattr(game_api, "_later", later)
    monkeypatch.setattr(game_api, "_event_warned", False)
    game_api.event("duel_room_app")
    game_api.event("duel_room_app")
    msgs = [r.getMessage() for r in caplog.records if "game_event_bump" in r.getMessage()]
    assert msgs == ["[GAME] game_event_bump failed: RuntimeError"]      # once, type only


def test_room_events_by_mode(monkeypatch):
    import main
    got = []
    monkeypatch.setattr(game_api, "event", lambda kind, n=1: got.append(kind))
    duel = main.Room(room_id="r1", quiz_id="q", quiz_data={"questions": [1]}, creator_id=1, mode="duel")
    team = main.Room(room_id="r2", quiz_id="q", quiz_data={"questions": [1]}, creator_id=1)
    main.room_event(duel, "room_app")
    main.room_event(team, "started")
    assert got == ["duel_room_app", "battle_started"]


def test_room_event_never_raises(monkeypatch):
    import main

    def boom(kind, n=1):
        raise RuntimeError("down")
    monkeypatch.setattr(game_api, "event", boom)
    main.room_event(main.Room(room_id="r3", quiz_id="q", quiz_data={}, creator_id=1), "played")


def test_uni_prompt_shown_counted_once_a_day(bumps):
    c = client(42)
    c.post("/api/game/seen", json={"what": "uni_prompt"}); c.post("/api/game/seen", json={"what": "uni_prompt"})
    assert bumps == [("game_event_bump", {"p_kind": "uni_prompt_shown", "p_n": 1})]


def test_first_day_steps_counted_once_a_day(bumps):
    c = client(42)
    for what in ("first_visit", "first_ball", "first_ball_go", "first_visit"):
        assert c.post("/api/game/seen", json={"what": what}).status_code == 200
    assert [p["p_kind"] for _, p in bumps] == ["first_visit_go", "first_ball_shown", "first_ball_go"]


def test_opened_from_daily_button_counted_once_a_day(bumps):
    c = client(43)
    c.post("/api/game/seen", json={"what": "s_daily"}); c.post("/api/game/seen", json={"what": "s_daily"})
    assert bumps == [("game_event_bump", {"p_kind": "open_s_daily", "p_n": 1})]
