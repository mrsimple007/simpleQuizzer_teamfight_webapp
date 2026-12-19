"""🖼 avatar.py (photo cache, no token in logs) and ⚔️ duel rooms (main.Room)."""
import asyncio
import logging

import pytest

import avatar


class Resp:
    def __init__(self, json=None, content=b"", status=200):
        self._json, self.content, self.status_code = json or {}, content, status

    def json(self):
        return self._json


class FakeClient:
    def __init__(self, routes, calls, boom=False):
        self.routes, self.calls, self.boom = routes, calls, boom

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def get(self, url, params=None):
        self.calls.append(url)
        if self.boom:
            raise RuntimeError(f"failed {url}")             # httpx-like: the URL is in the message
        for key, resp in self.routes.items():
            if key in url:
                return resp
        return Resp({"ok": True, "result": {"photos": []}})


@pytest.fixture(autouse=True)
def clean():
    avatar._cache.clear()
    yield
    avatar._cache.clear()


def use(monkeypatch, routes, boom=False):
    calls = []
    monkeypatch.setattr(avatar.httpx, "AsyncClient", lambda timeout=None: FakeClient(routes, calls, boom))
    return calls


JPEG = b"\xff\xd8\xff" + b"x" * 100


def test_photo_is_fetched_once_then_cached(monkeypatch):
    calls = use(monkeypatch, {
        "getUserProfilePhotos": Resp({"result": {"photos": [[{"file_id": "F1", "width": 160}]]}}),
        "getFile": Resp({"result": {"file_path": "photos/a.jpg"}}),
        "/file/bot": Resp(content=JPEG),
    })
    out = asyncio.run(avatar.photos("TOKEN", [(0, 7)]))
    assert out[0].startswith("data:image/jpeg;base64,")
    n = len(calls)
    assert asyncio.run(avatar.photos("TOKEN", [(3, 7)]))[3] == out[0]
    assert len(calls) == n                                  # second time: from the cache


def test_no_photo_or_not_a_jpeg_gives_none(monkeypatch):
    use(monkeypatch, {"getUserProfilePhotos": Resp({"result": {"photos": []}})})
    assert asyncio.run(avatar.photos("TOKEN", [(0, 8)])) == {}
    avatar._cache.clear()
    use(monkeypatch, {
        "getUserProfilePhotos": Resp({"result": {"photos": [[{"file_id": "F"}]]}}),
        "getFile": Resp({"result": {"file_path": "p"}}),
        "/file/bot": Resp(content=b"<html>"),
    })
    assert asyncio.run(avatar.photos("TOKEN", [(0, 9)])) == {}


def test_errors_never_log_the_token(monkeypatch, caplog):
    use(monkeypatch, {}, boom=True)
    with caplog.at_level(logging.WARNING):
        assert asyncio.run(avatar.photos("SECRET123", [(0, 1), (1, 2)])) == {}
    assert "SECRET123" not in caplog.text and "photo fetch failed" in caplog.text
    assert 1 not in avatar._cache                           # failures are retried later


def test_no_token_no_calls(monkeypatch):
    calls = use(monkeypatch, {})
    assert asyncio.run(avatar.photos("", [(0, 1)])) == {} and calls == []


def test_cache_is_bounded(monkeypatch):
    monkeypatch.setattr(avatar, "CACHE_MAX", 3)
    for uid in range(5):
        avatar._put(uid, None)
    assert list(avatar._cache) == [2, 3, 4]


# ── ⚔️ duel rooms ──

def duel_room():
    import main
    room = main.Room(room_id="r1", quiz_id="q", quiz_data={"questions": [1]}, creator_id=1, mode="duel")
    room.add_default_teams()
    return main, room


def test_duel_has_two_sides_and_no_new_teams():
    main, room = duel_room()
    assert list(room.teams) == ["team_0", "team_1"]
    assert room.add_team("Mine") is None


def test_duel_sides_creator_friend_then_full():
    main, room = duel_room()
    assert room.duel_side(2) == "team_1"                  # the friend may come first
    room.players[2] = main.Player(user_id=2, username="", first_name="F", team="team_1")
    assert room.duel_side(1) == "team_0"                  # the creator always has their side
    assert room.duel_side(3) is None                      # a third person: full
    assert room.duel_side(2) == "team_1"                  # rejoin keeps the side


def test_team_rooms_unchanged():
    import main
    room = main.Room(room_id="r2", quiz_id="q", quiz_data={}, creator_id=1)
    room.add_default_teams()
    assert len(room.teams) == 3 and room.add_team() is not None
