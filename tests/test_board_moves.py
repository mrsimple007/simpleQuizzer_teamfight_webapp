"""▲▼ rank change since yesterday on the weekly board (game_api.board_moves / board_view)."""
import asyncio
from datetime import date, timedelta

import pytest
from types import SimpleNamespace

import game_api
import library_api as lib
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


def test_recent_gain_last_3_hours(monkeypatch):
    monkeypatch.setattr(prof, "today_tashkent", lambda: MONDAY)
    game_api._snaps.clear()
    t0 = 1_000_000.0
    assert game_api.board_recent(ROWS, now=t0) == {}                              # first snapshot
    later = [dict(r, correct=r["correct"] + d) for r, d in zip(ROWS, (5, 0, 2, 0))]
    assert game_api.board_recent(later, now=t0 + 1800) == {}                      # under an hour: no chips yet
    assert game_api.board_recent(later, now=t0 + 3700) == {30: 5, 20: 2}          # since the oldest snapshot
    rows = game_api.board_view(later, None, {30: 5, 20: 2})
    assert rows[0]["recent"] == 5 and rows[2]["recent"] == 2 and "recent" not in rows[1]
    assert all("today" not in r and "user_id" not in r for r in rows)
    # after 3 hours the first snapshot is dropped: the gain is measured from a newer one
    more = [dict(r, correct=r["correct"] + 1) for r in later]
    got = game_api.board_recent(more, now=t0 + 3 * 3600 + 1300)
    assert got[30] == 1 and got[20] == 1                                       # vs the t0+1800 snapshot
    # a new week drops last week's snapshots
    monkeypatch.setattr(prof, "today_tashkent", lambda: MONDAY + timedelta(days=7))
    assert game_api.board_recent(ROWS, now=t0 + 9 * 3600) == {}


def test_recent_never_above_total():
    rows = game_api.board_view(ROWS, None, {40: 50})
    assert rows[3]["recent"] == 1


def test_players_university(monkeypatch):
    import game2_api
    log = []
    _db_rows = [{"user_id": 30, "university_id": 4}, {"user_id": 10, "university_id": None}]

    async def run(fn):
        return fn()
    monkeypatch.setattr(lib, "_run", run)
    monkeypatch.setattr(lib, "_sb", lambda: SimpleNamespace(table=lambda t: (log.append(t), _Q(_db_rows, log))[1]))

    async def unis():
        return [{"id": 4, "short": "TDIU", "name": "x"}]
    monkeypatch.setattr(game2_api, "universities", unis)
    game_api._unis_of.update(at=0.0, vals={})
    got = asyncio.run(game_api.board_unis(ROWS))
    assert got == {30: "TDIU"}                                                  # no university: nothing
    rows = game_api.board_view(ROWS, None, None, got)
    assert rows[0]["uni"] == "TDIU" and "uni" not in rows[1]
    n = len(log)
    asyncio.run(game_api.board_unis(ROWS))
    assert len(log) == n                                                        # cached

    monkeypatch.setattr(lib, "_sb", lambda: (_ for _ in ()).throw(RuntimeError("down")))
    game_api._unis_of.update(at=0.0, vals={})
    assert asyncio.run(game_api.board_unis(ROWS)) == {}


def test_recent_counts_ball_when_the_board_has_it():
    """2026-12-28: the board is ranked by ball, so "+N" is ball too (correct answers stay a fallback)."""
    game_api._snaps.clear()
    t0 = 1_800_000_000.0
    rows = [{"user_id": 1, "ball": 100, "correct": 50}, {"user_id": 2, "ball": 40, "correct": 90}]
    assert game_api.board_recent(rows, now=t0) == {}
    later = [{"user_id": 1, "ball": 130, "correct": 51}, {"user_id": 2, "ball": 40, "correct": 120}]
    assert game_api.board_recent(later, now=t0 + 3700) == {1: 30}                  # 2 answered, but no new ball
    view = game_api.board_view([{"rank": 1, "first_name": "A", "correct": 51, "ball": 130, "user_id": 1}])
    assert view[0]["ball"] == 130 and "user_id" not in view[0]
    game_api._snaps.clear()
