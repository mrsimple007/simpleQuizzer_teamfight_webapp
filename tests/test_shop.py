"""🛍 Shop v2 (ADR 0019): rarity, earn-only frames, name emoji; prices always from the server."""
import asyncio
from datetime import date, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import game
import game_api

TODAY = date(2026, 12, 21)


def test_ids_never_collide_and_fit_the_database():
    assert not set(game.FRAMES) & set(game.EARN_FRAMES)
    assert all(1 <= i <= 30 for i in list(game.FRAMES) + list(game.EARN_FRAMES) + list(game.EMOJI))
    assert set(game.EARN_FRAMES) == {11, 12, 13}                        # the only bits game_unlock_frames accepts
    assert {i: game.FRAMES[i] for i in range(1, 7)} == {1: 150, 2: 200, 3: 250, 4: 300, 5: 400, 6: 500}
    assert game.FRAMES[9] == 2000 and game.FRAME_RARITY[9] == "legend"
    assert set(game.FRAME_RARITY) == set(game.FRAMES) | set(game.EARN_FRAMES)
    assert all(r in game.RARITY_ORDER for r in game.FRAME_RARITY.values())


def test_emoji_rarity_follows_price():
    assert [game.emoji_rarity(p) for p in (30, 40, 50, 60, 80)] == ["common", "common", "rare", "rare", "epic"]


def test_earned_frames():
    assert game.earned_frames({}, None) == 0
    assert game.earned_frames({"duel_wins": 9, "certificates": 0}, date(2027, 2, 1)) == 0
    assert game.earned_frames({"duel_wins": 10}, None) == 1 << 11
    assert game.earned_frames({"certificates": 2}, None) == 1 << 12
    assert game.earned_frames({}, date(2027, 1, 31)) == 1 << 13


def test_shop_view_items():
    items = {i["id"]: i for i in game.shop_view(stars=60, freezes=0, owned=(1 << 1) | (1 << 11), frame=11,
                                                emoji_owned=1 << 4, emoji=4, stats={"duel_wins": 3, "certificates": 0},
                                                today=TODAY)}
    assert items["freeze"]["kind"] == "use"
    f9 = items["frame_9"]
    assert f9["kind"] == "frame" and f9["price"] == 2000 and f9["rarity"] == "legend" and not f9["can_buy"]
    duel = items["frame_11"]
    assert duel["kind"] == "earn" and duel["owned"] and duel["worn"] and not duel["can_buy"] and duel["have"] == 10
    champ = items["frame_12"]
    assert champ["have"] == 0 and champ["need"] == 1 and not champ["owned"]
    founder = items["frame_13"]
    assert founder["until"] == "2027-02-01" and founder["closed"] is False
    e4, e1, e7 = items["emoji_4"], items["emoji_1"], items["emoji_7"]
    assert e4["owned"] and e4["worn"] and not e4["can_buy"]
    assert e1["can_buy"] and e1["price"] == 30 and e1["rarity"] == "common"
    assert not e7["can_buy"]                                           # 80 > 60
    late = {i["id"]: i for i in game.shop_view(0, 0, 0, 0, today=date(2027, 2, 1))}
    assert late["frame_13"]["closed"] is True
    assert {i["id"]: i for i in game.shop_view(0, 0, 0, 0)}["frame_11"]["have"] == 0


def test_joined_day():
    assert game_api.joined_day(None) is None and game_api.joined_day("bad") is None
    assert game_api.joined_day("2027-01-31T19:30:00+00:00") == date(2027, 2, 1)       # Tashkent is UTC+5
    assert game_api.joined_day("2027-01-31T18:59:00Z") == date(2027, 1, 31)


@pytest.fixture
def client(monkeypatch):
    calls = []

    async def fake_rpc(name, params):
        calls.append((name, params))
        if name == "game_buy":
            return {"ok": True, "stars": 10}
        if name in ("game_set_emoji", "game_set_frame"):
            return True
        return {}
    monkeypatch.setattr(game_api, "_rpc", fake_rpc)
    monkeypatch.setattr(game_api, "enabled", lambda: True)
    app = FastAPI()
    app.include_router(game_api.build_router(lambda: {"id": 42}))
    c = TestClient(app)
    c.calls = calls
    return c


def test_buy_emoji_uses_server_price(client):
    game_api._emoji_of[42] = (9e18, 1)
    assert client.post("/api/game/buy", json={"item": "emoji_7"}).status_code == 200
    assert client.calls[-1] == ("game_buy", {"p_user_id": 42, "p_item": "emoji", "p_price": 80, "p_bit": 7})
    assert 42 not in game_api._emoji_of                                 # the board shows it at once


@pytest.mark.parametrize("item", ["emoji_99", "emoji_0", "emoji_", "frame_11", "frame_12", "frame_13", "frame_14"])
def test_cannot_buy_unknown_or_earn_only(client, item):
    assert client.post("/api/game/buy", json={"item": item}).status_code == 400
    assert client.calls == []


def test_set_emoji(client, monkeypatch):
    assert client.post("/api/game/emoji", json={"emoji": 4}).json() == {"ok": True, "emoji": 4}
    assert client.calls[-1] == ("game_set_emoji", {"p_user_id": 42, "p_emoji": 4})
    assert client.post("/api/game/emoji", json={"emoji": 0}).status_code == 200
    assert client.post("/api/game/emoji", json={"emoji": 20}).status_code == 400
    assert client.post("/api/game/emoji", json={"emoji": 31}).status_code == 422

    async def no(name, params):
        return False
    monkeypatch.setattr(game_api, "_rpc", no)
    assert client.post("/api/game/emoji", json={"emoji": 4}).status_code == 409


def test_state_unlocks_earned_frames(client, monkeypatch):
    row = {"xp": 0, "stars": 5, "freezes": 0, "frozen_days": [], "badges": 0, "level_paid": 1, "counters": {},
           "owned": 1 << 2, "frame": 2, "emoji": 3, "emoji_owned": 1 << 3, "created_at": "2026-12-01T10:00:00+00:00"}
    calls = client.calls

    async def none(*a):
        return None

    async def active(uid, today):
        return [TODAY]

    async def profile_row(uid):
        return dict(row)

    async def rpc(name, params):
        calls.append((name, params))
        if name == "game_badge_stats":
            return {"duel_wins": 12, "certificates": 0}
        if name == "game_unlock_frames":
            return row["owned"] | params["p_mask"]
        return {}
    monkeypatch.setattr(game_api.lib, "_settled_user", none)
    monkeypatch.setattr(game_api.prof, "_activity_days", active)
    monkeypatch.setattr(game_api.prof, "today_tashkent", lambda: TODAY)
    monkeypatch.setattr(game_api, "_profile_row", profile_row)
    monkeypatch.setattr(game_api, "_rpc", rpc)
    monkeypatch.setattr(game_api, "phase2", lambda: True)
    game_api._stats_cache.clear()
    s = client.get("/api/game").json()
    unlock = [p for n, p in calls if n == "game_unlock_frames"]
    assert unlock == [{"p_user_id": 42, "p_mask": (1 << 11) | (1 << 13)}]
    assert s["new_frames"] == [11, 13] and s["emoji"] == 3 and s["frame"] == 2
    shop = {i["id"]: i for i in s["shop"]}
    assert shop["frame_11"]["owned"] and shop["frame_13"]["owned"] and not shop["frame_12"]["owned"]
    assert shop["emoji_3"]["worn"]

    row["owned"] |= (1 << 11) | (1 << 13)                              # already given: no second call
    calls.clear()
    s = client.get("/api/game").json()
    assert "game_unlock_frames" not in [n for n, _ in calls] and s["new_frames"] == []


def test_state_survives_unlock_failure(client, monkeypatch):
    row = {"xp": 0, "stars": 0, "badges": 0, "level_paid": 1, "counters": {}, "owned": 0,
           "created_at": "2026-12-01T10:00:00+00:00"}

    async def none(*a):
        return None

    async def active(uid, today):
        return []

    async def profile_row(uid):
        return dict(row)

    async def rpc(name, params):
        if name == "game_unlock_frames":
            raise RuntimeError("function does not exist")             # migration not run yet
        return {}
    monkeypatch.setattr(game_api.lib, "_settled_user", none)
    monkeypatch.setattr(game_api.prof, "_activity_days", active)
    monkeypatch.setattr(game_api.prof, "today_tashkent", lambda: TODAY)
    monkeypatch.setattr(game_api, "_profile_row", profile_row)
    monkeypatch.setattr(game_api, "_rpc", rpc)
    game_api._stats_cache.clear()
    s = client.get("/api/game").json()
    assert s["new_frames"] == [] and not {i["id"]: i for i in s["shop"]}["frame_13"]["owned"]


def test_add_emojis_and_board_view(monkeypatch):
    game_api._emoji_of.clear()
    reads = []

    class Q:
        def __init__(self):
            self.ids = None

        def table(self, name):
            return self

        def select(self, cols):
            return self

        def in_(self, col, ids):
            self.ids = ids
            reads.append(list(ids))
            return self

        def execute(self):
            class R:
                data = [{"user_id": i, "emoji": 7 if i == 1 else 0} for i in self.ids if i != 3]
            return R()

    async def run(f):
        return f()
    monkeypatch.setattr(game_api.lib, "_sb", lambda: Q())
    monkeypatch.setattr(game_api.lib, "_run", run)
    rows = [{"user_id": 1, "rank": 1, "first_name": "A"}, {"user_id": 2, "rank": 2, "first_name": "B"},
            {"user_id": 3, "rank": 3, "first_name": "C"}]
    asyncio.run(game_api.add_emojis(rows))
    view = game_api.board_view(rows)
    assert [r["emoji"] for r in view] == [7, 0, 0]
    assert all("user_id" not in r for r in view)
    asyncio.run(game_api.add_emojis(rows))
    assert len(reads) == 1                                              # cached for a minute


def test_add_emojis_failure_leaves_rows(monkeypatch):
    game_api._emoji_of.clear()

    async def run(f):
        raise RuntimeError("down")
    monkeypatch.setattr(game_api.lib, "_run", run)
    rows = [{"user_id": 1, "rank": 1, "first_name": "A"}]
    asyncio.run(game_api.add_emojis(rows))
    assert game_api.board_view(rows)[0]["emoji"] == 0


def test_my_uni_short(monkeypatch):
    import game2_api

    async def unis(want=None):
        return [{"id": 3, "short": "TATU", "name": "Toshkent axborot"}, {"id": 4, "short": "", "name": "Long name university abc"}]
    monkeypatch.setattr(game2_api, "universities", unis)
    assert asyncio.run(game_api.my_uni_short(3)) == "TATU"
    assert asyncio.run(game_api.my_uni_short(4)) == "Long name univer"
    assert asyncio.run(game_api.my_uni_short(9)) is None and asyncio.run(game_api.my_uni_short(None)) is None

    async def down(want=None):
        raise RuntimeError("x")
    monkeypatch.setattr(game2_api, "universities", down)
    assert asyncio.run(game_api.my_uni_short(3)) is None
