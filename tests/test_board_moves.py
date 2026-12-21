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


class _Q:
    def __init__(self, data, log):
        self.data, self.log = data, log

    def __getattr__(self, name):
        def call(*a, **k):
            self.log.append((name, a))
            return self
        return call

    def execute(self):
        from types import SimpleNamespace
        return SimpleNamespace(data=self.data)


def _today_db(monkeypatch, data, log, fail=False):
    import library_api as lib
    from types import SimpleNamespace

    async def run(fn):
        return fn()

    def sb():
        if fail:
            raise RuntimeError("down")
        return SimpleNamespace(table=lambda t: (log.append(("table", t)), _Q(data, log))[1])
    monkeypatch.setattr(lib, "_run", run)
    monkeypatch.setattr(lib, "_sb", sb)
    monkeypatch.setattr(prof, "today_tashkent", lambda: MONDAY)
    game_api._today.update(day=None, at=0.0, vals={})


def test_today_gain_on_rows(monkeypatch):
    log = []
    _today_db(monkeypatch, [{"user_id": 30, "correct": 4}, {"user_id": 20, "correct": 0}], log)
    today = asyncio.run(game_api.board_today(ROWS))
    assert today == {30: 4, 10: 0, 20: 0, 40: 0}
    assert ("eq", ("day", "2026-12-21")) in log and ("table", "activity_days_simplequiz") in log
    rows = game_api.board_view(ROWS, None, today)
    assert rows[0]["today"] == 4 and all("today" not in r for r in rows[1:])
    assert all("user_id" not in r for r in rows)
    n = len(log)
    asyncio.run(game_api.board_today(ROWS))                      # cached for a minute
    assert len(log) == n


def test_today_gain_never_above_total_and_never_raises(monkeypatch):
    _today_db(monkeypatch, [{"user_id": 40, "correct": 50}], [])
    rows = game_api.board_view(ROWS, None, asyncio.run(game_api.board_today(ROWS)))
    assert rows[3]["today"] == 1                                  # the week total is 1
    _today_db(monkeypatch, [], [], fail=True)
    assert asyncio.run(game_api.board_today(ROWS)) == {}
    assert all("today" not in r for r in game_api.board_view(ROWS, None, {}))
