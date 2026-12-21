"""🥇 Top 3 look (ADR 0020): live places for players and members of the top 3 universities."""
import asyncio

import game_api


def _fake(monkeypatch, board, members, fail=()):
    calls = []

    async def rpc(name, params):
        calls.append(name)
        if name in fail:
            raise RuntimeError("down")
        if name == "game_week_board":
            assert params == {"p_user_id": 0, "p_limit": 3}
            return board
        if name == "otm_top_members":
            assert params == {"p_min_ball": 100, "p_top": 3}
            return members
        return {}
    monkeypatch.setattr(game_api, "_rpc", rpc)
    monkeypatch.setattr(game_api, "phase2", lambda: True)
    game_api._tops.update(at=0.0, players={}, unis={})
    return calls


def test_top_places_and_cache(monkeypatch):
    calls = _fake(monkeypatch, [{"user_id": 1, "rank": 1}, {"user_id": 2, "rank": 2}, {"user_id": 3, "rank": 3},
                                {"user_id": 4, "rank": 3}, {"user_id": None, "rank": 2}],
                  [{"user_id": 7, "uni_rank": 1}, {"user_id": 2, "uni_rank": 3}])
    players, unis = asyncio.run(game_api.top_places())
    assert players == {1: 1, 2: 2, 3: 3, 4: 3} and unis == {7: 1, 2: 3}       # ties share 3rd
    assert asyncio.run(game_api.places_of(2)) == {"place": 2, "uni_place": 3}
    assert asyncio.run(game_api.places_of(99)) == {"place": 0, "uni_place": 0}
    assert calls == ["game_week_board", "otm_top_members"]                    # once a minute for everyone


def test_top_places_survive_failures(monkeypatch):
    _fake(monkeypatch, [{"user_id": 1, "rank": 1}], [], fail=("otm_top_members",))
    assert asyncio.run(game_api.top_places()) == ({1: 1}, {})
    _fake(monkeypatch, [], [{"user_id": 7, "uni_rank": 2}], fail=("game_week_board",))
    assert asyncio.run(game_api.top_places()) == ({}, {7: 2})


def test_no_university_places_without_phase2(monkeypatch):
    calls = _fake(monkeypatch, [], [{"user_id": 7, "uni_rank": 2}])
    monkeypatch.setattr(game_api, "phase2", lambda: False)
    assert asyncio.run(game_api.top_places()) == ({}, {})
    assert "otm_top_members" not in calls


def test_board_rows_get_places(monkeypatch):
    _fake(monkeypatch, [], [{"user_id": 5, "uni_rank": 2}])
    rows = [{"user_id": i, "rank": r, "first_name": "A"} for i, r in ((1, 1), (5, 4), (6, 3), (8, 12))]
    asyncio.run(game_api.add_uni_places(rows))
    view = game_api.board_view(rows)
    assert [(v["place"], v["uni_place"]) for v in view] == [(1, 0), (0, 2), (3, 0), (0, 0)]
    assert all("user_id" not in v for v in view)
