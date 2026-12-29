"""🧭 First visit (game_api.first_visit): the app opens Kunlik 10 for a brand-new player."""
import asyncio
from types import SimpleNamespace

import game_api
import library_api as lib


class Q:
    """table(...).select().eq().lt().limit().execute() over a dict of rows per table."""

    def __init__(self, rows, log, table):
        self.rows, self.log, self.table, self.filters = rows, log, table, []

    def select(self, *_):
        return self

    def eq(self, k, v):
        self.filters.append(("eq", k, v))
        return self

    def lt(self, k, v):
        self.filters.append(("lt", k, v))
        return self

    def limit(self, _):
        return self

    def execute(self):
        self.log.append((self.table, tuple(self.filters)))
        out = [r for r in self.rows.get(self.table, [])
               if all((r.get(k) == v) if op == "eq" else (r.get(k) < v) for op, k, v in self.filters)]
        return SimpleNamespace(data=out)


def _db(monkeypatch, rows):
    log = []

    async def run(fn):
        return fn()
    monkeypatch.setattr(lib, "_run", run)
    monkeypatch.setattr(lib, "_sb", lambda: SimpleNamespace(table=lambda t: Q(rows, log, t)))
    monkeypatch.setattr(game_api, "phase2", lambda: True)
    monkeypatch.setattr(game_api, "_not_first", {})
    monkeypatch.setattr(game_api.prof, "today_tashkent", lambda: SimpleNamespace(isoformat=lambda: "2026-12-29"))
    return log


def test_brand_new_player_is_a_first_visit(monkeypatch):
    _db(monkeypatch, {"app_days_simplequiz": [{"user_id": 1, "day": "2026-12-29"}]})       # only today
    assert asyncio.run(game_api.first_visit(1)) is True


def test_played_kunlik_or_came_before_is_not(monkeypatch):
    log = _db(monkeypatch, {"daily_answers_simplequiz": [{"user_id": 2}],
                            "app_days_simplequiz": [{"user_id": 3, "day": "2026-12-20"}]})
    assert asyncio.run(game_api.first_visit(2)) is False
    assert asyncio.run(game_api.first_visit(3)) is False
    n = len(log)
    assert asyncio.run(game_api.first_visit(3)) is False and len(log) == n      # cached: no more reads


def test_off_without_phase2_and_on_errors(monkeypatch):
    _db(monkeypatch, {})
    monkeypatch.setattr(game_api, "phase2", lambda: False)
    assert asyncio.run(game_api.first_visit(1)) is False
    monkeypatch.setattr(game_api, "phase2", lambda: True)

    def broken():
        raise RuntimeError("db down")
    monkeypatch.setattr(lib, "_sb", broken)
    assert asyncio.run(game_api.first_visit(1)) is False
