"""▲▼ rank change since yesterday on the weekly board (game_api.board_moves / board_view)."""
import asyncio
from datetime import date

import pytest

import game_api
import profile_api as prof

ROWS = [{"rank": 1, "user_id": 30, "first_name": "A", "correct": 9, "answered": 9, "xp": 0},
        {"rank": 2, "user_id": 10, "first_name": "B", "correct": 8, "answered": 9, "xp": 0},
        {"rank": 3, "user_id": 20, "first_name": "C", "correct": 7, "answered": 9, "xp": 0},
        {"rank": 4, "user_id": 40, "first_name": "D", "correct": 1, "answered": 9, "xp": 0}]
SUNDAY, MONDAY = date(2026, 12, 20), date(2026, 12, 21)


@pytest.fixture
def rpc(monkeypatch):
    calls = []

    async def fake(name, params):
        calls.append((name, list(params["p_user_ids"])))
        return [{"user_id": 10, "prev_rank": 1}, {"user_id": 20, "prev_rank": 2}, {"user_id": 30, "prev_rank": 3}]
    monkeypatch.setattr(game_api, "_rpc", fake)
    monkeypatch.setattr(prof, "today_tashkent", lambda: SUNDAY)
    game_api._prev.update(day=None, ranks={})
    return calls


def test_moves_up_down_new_and_no_ids(rpc):
    prev = asyncio.run(game_api.board_moves(ROWS))
    rows = game_api.board_view(ROWS, prev)
    assert [(r.get("move"), r.get("new")) for r in rows] == [(2, None), (-1, None), (-1, None), (None, True)]
    assert all("user_id" not in r for r in rows)


def test_yesterday_is_fetched_once_a_day(rpc, monkeypatch):
    asyncio.run(game_api.board_moves(ROWS))
    asyncio.run(game_api.board_moves(ROWS))
    assert len(rpc) == 1                                  # cached: yesterday can't change
    asyncio.run(game_api.board_moves(ROWS + [{"rank": 5, "user_id": 50}]))
    assert rpc[-1] == ("game_board_moves", [50])          # only the new player
    monkeypatch.setattr(prof, "today_tashkent", lambda: date(2026, 12, 22))
    asyncio.run(game_api.board_moves(ROWS))
    assert len(rpc) == 3                                  # a new day: asked again


def test_no_moves_on_monday(rpc, monkeypatch):
    monkeypatch.setattr(prof, "today_tashkent", lambda: MONDAY)
    assert asyncio.run(game_api.board_moves(ROWS)) is None
    assert rpc == []
    assert all("move" not in r and "new" not in r for r in game_api.board_view(ROWS, None))


def test_missing_function_means_no_arrows(monkeypatch, caplog):
    async def boom(name, params):
        raise RuntimeError("function game_board_moves does not exist")
    monkeypatch.setattr(game_api, "_rpc", boom)
    monkeypatch.setattr(prof, "today_tashkent", lambda: SUNDAY)
    monkeypatch.setattr(game_api, "_moves_warned", False)
    game_api._prev.update(day=None, ranks={})
    assert asyncio.run(game_api.board_moves(ROWS)) is None
    assert asyncio.run(game_api.board_moves(ROWS)) is None
    assert sum("game_board_moves" in r.getMessage() for r in caplog.records) == 1
