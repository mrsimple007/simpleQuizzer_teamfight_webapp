"""🎮 Gamification phase 1: rules (game.py), freeze-aware streak and the /api/game routes."""
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import game
import game_api
import profile_api as p

TODAY = date(2026, 12, 19)


def days(*offsets):
    return [TODAY - timedelta(days=o) for o in offsets]


def game_on(monkeypatch, on=True):
    monkeypatch.setattr(game_api, "enabled", lambda: on)


# ── levels ──────────────────────────────────────────────────────────────────────────

def test_level_curve():
    assert game.level_of(0) == {"level": 1, "into": 0, "need": 50}
    assert game.level_of(49)["level"] == 1 and game.level_of(50)["level"] == 2
    assert game.level_of(500)["level"] == 5
    assert game.level_of(2250)["level"] == 10
    assert game.level_of(-5)["level"] == 1


def test_level_10_takes_two_to_three_weeks_of_daily_play():
    # a keen player makes ~120 XP on a good day (the answer cap is 200)
    assert 2 * 7 <= game.level_floor(10) / 120 <= 3 * 7


# ── counters ────────────────────────────────────────────────────────────────────────

def test_answer_counters_early_and_night_in_tashkent():
    def t(h):
        return datetime(2026, 12, 19, h, 30, tzinfo=game.TASHKENT)
    assert game.answer_counters(True, t(6)) == {"answers": 1, "right": 1, "early": 1}
    assert game.answer_counters(False, t(12)) == {"answers": 1, "right": 0}
    assert game.answer_counters(True, t(23))["night"] == 1
    # 01:00 UTC is 06:00 in Tashkent
    assert "early" in game.answer_counters(True, datetime(2026, 12, 19, 1, 0, tzinfo=timezone.utc))


def test_finish_counters():
    assert game.finish_counters(10, 10) == {"finished": 1, "perfect": 1}
    assert game.finish_counters(9, 10, exam_passed=True) == {"finished": 1, "exams": 1}
    assert game.finish_counters(0, 0) == {"finished": 1}


# ── freezes ─────────────────────────────────────────────────────────────────────────

def test_missed_days_covers_a_short_gap_only():
    assert game.missed_days(days(2), [], TODAY, 1) == days(1)
    assert game.missed_days(days(3), [], TODAY, 2) == sorted(days(1, 2))
    assert game.missed_days(days(3), [], TODAY, 1) == []          # not enough freezes
    assert game.missed_days(days(5), [], TODAY, 2) == []          # streak already lost
    assert game.missed_days(days(1), [], TODAY, 2) == []          # nothing missed
    assert game.missed_days(days(0), [], TODAY, 2) == []          # only today: nothing before
    assert game.missed_days([], [], TODAY, 2) == []
    assert game.missed_days(days(3), days(2), TODAY, 1) == days(1)  # an earlier freeze counts as seen


def test_streak_bridges_frozen_days_without_counting_them():
    s = p.streak_of(days(0, 2, 3), TODAY, days(1))
    assert s["current"] == 3 and s["best"] == 3
    assert [w["frozen"] for w in s["week"]][-2:] == [True, False]
    assert p.streak_of(days(0, 2, 3), TODAY)["current"] == 1       # no freeze: broken


def test_streak_frozen_yesterday_keeps_it_alive_before_playing():
    s = p.streak_of(days(2, 3), TODAY, days(1))
    assert s["current"] == 2 and s["today"] is False


# ── gift ────────────────────────────────────────────────────────────────────────────

def test_gift_steps():
    y = TODAY - timedelta(days=1)
    assert game.next_gift_step(0, None, [], TODAY) == {"claimed_today": False, "step": 1}
    assert game.next_gift_step(3, y, [], TODAY) == {"claimed_today": False, "step": 4}
    assert game.next_gift_step(3, TODAY, [], TODAY) == {"claimed_today": True, "step": 3}
    assert game.next_gift_step(7, y, [], TODAY)["step"] == 1                          # wraps
    assert game.next_gift_step(3, TODAY - timedelta(days=2), [], TODAY)["step"] == 1   # missed
    assert game.next_gift_step(3, TODAY - timedelta(days=2), [y], TODAY)["step"] == 4  # frozen
    assert len(game.GIFT_REWARDS) == 7


# ── badges and shop ─────────────────────────────────────────────────────────────────

def test_badges():
    ctx = {"counters": {"finished": 10, "perfect": 1, "created": 1}, "best_streak": 7, "level": 5}
    keys = game.badge_keys(game.earned_bits(ctx))
    assert set(keys) == {"first_quiz", "quizzes_10", "perfect", "creator", "streak_7", "level_5"}
    assert game.earned_bits({}) == 0
    assert game.earned_bits({"counters": {"finished": "x"}}) == 0     # junk never crashes
    stars = game.bit_stars()
    assert stars[0] == 20 and stars[9] == 500 and len(stars) == 41
    assert len(game.badges_view(1)) == len(game.BADGES) and game.badges_view(1)[0]["earned"]


def test_badges_2026_12_21():
    # duel wins, friends and lifetime ball come from game_badge_stats (ctx["stats"]); Kunlik days are counters
    ctx = {"stats": {"duel_wins": 10, "invites": 3, "ball": 1999}, "counters": {"kunlik_done": 7, "kunlik_perfect": 1}}
    keys = set(game.badge_keys(game.earned_bits(ctx)))
    assert keys == {"duel_win", "duel_win_10", "invite_3", "ball_500", "kunlik_7", "kunlik_perfect"}
    big = {"stats": {"duel_wins": 50, "invites": 30, "ball": 10000}, "counters": {"kunlik_done": 30}}
    assert {"duel_win_50", "invite_30", "ball_10000", "kunlik_30"} <= set(game.badge_keys(game.earned_bits(big)))
    assert game.earned_bits({"stats": {"ball": "junk"}}) == 0
    assert {b.group for b in game.BADGES} == {"learn", "streak", "create", "level", "duel", "otm", "kunlik"}
    assert [(b.bit, b.key) for b in game.BADGES[20:23]] == [(20, "duel_win"), (21, "duel_win_10"), (22, "duel_win_50")]
    assert max(b.bit for b in game.BADGES) < 63                           # the database keeps them in a BIGINT


def test_badges_second_set():
    ctx = {"stats": {"uni_beaten": 5, "win_streak": 3, "flawless": 1, "champion": 1, "certificates": 1,
                     "author_players": 50},
           "counters": {"kunlik_early": 1, "kunlik_comeback": 1}}
    keys = set(game.badge_keys(game.earned_bits(ctx)))
    assert keys == {"conqueror", "win_streak_3", "flawless_duel", "champion_week", "certificate",
                    "kunlik_early", "author_50", "comeback"}
    low = {"stats": {"uni_beaten": 4, "win_streak": 2, "author_players": 49}}
    assert game.earned_bits(low) == 0
    view = {b["key"]: b for b in game.badges_view(0)}
    assert view["comeback"]["secret"] is True and "secret" not in view["conqueror"]
    assert [(b.bit, b.key) for b in game.BADGES[32:40]] == [
        (32, "conqueror"), (33, "win_streak_3"), (34, "flawless_duel"), (35, "champion_week"),
        (36, "certificate"), (37, "kunlik_early"), (38, "author_50"), (39, "comeback")]


def test_week_top3_badge():
    """2026-12-28: a week in the players board's top 3 (game_badge_stats.week_top3), 150 ⭐ once."""
    b = game.BADGES[-1]
    assert (b.bit, b.key, b.group, b.stars) == (40, "week_top3", "otm", 150)
    assert game.earned_bits({"stats": {"week_top3": 1}}) == 1 << 40
    assert game.earned_bits({"stats": {"week_top3": 0}}) == 0
    assert game.bit_stars()[40] == 150


def test_author_reach_only_for_authors_and_cached(monkeypatch):
    import asyncio
    calls = []

    async def rpc(name, params):
        calls.append(name)
        return 73
    monkeypatch.setattr(game_api, "_rpc", rpc)
    monkeypatch.setattr(game_api, "phase2", lambda: True)
    game_api._reach_cache.clear()
    assert asyncio.run(game_api.author_reach(5, {"finished": 9})) == {}          # made no quiz: no query
    assert asyncio.run(game_api.author_reach(5, {"created": "x"})) == {}
    assert asyncio.run(game_api.author_reach(5, {"created": 2})) == {"author_players": 73}
    assert asyncio.run(game_api.author_reach(5, {"created": 2})) == {"author_players": 73}
    assert calls == ["game_author_reach"]

    async def broken(name, params):
        raise RuntimeError("statement timeout")
    monkeypatch.setattr(game_api, "_rpc", broken)
    game_api._reach_cache.clear()
    assert asyncio.run(game_api.author_reach(6, {"created": 1})) == {}


def test_badge_bits_are_stable():
    # stored in the database: changing one silently re-awards or loses badges
    assert [(b.bit, b.key) for b in game.BADGES[:5]] == [
        (0, "first_quiz"), (1, "quizzes_10"), (2, "quizzes_50"), (3, "perfect"), (4, "perfect_10")]
    assert all(b.bit < 63 for b in game.BADGES)


def test_shop_view():
    items = {i["id"]: i for i in game.shop_view(stars=160, freezes=2, owned=1 << 1, frame=1)}
    assert items["freeze"]["can_buy"] is False                          # already holds 2
    assert items["frame_1"]["owned"] and items["frame_1"]["worn"] and not items["frame_1"]["can_buy"]
    assert items["frame_2"]["can_buy"] is False                         # 200 > 160
    assert game.shop_view(150, 0, 0, 0)[1]["can_buy"] is True


# ── routes ──────────────────────────────────────────────────────────────────────────

@pytest.fixture
def client(monkeypatch):
    calls = []

    async def fake_rpc(name, params):
        calls.append((name, params))
        if name == "game_buy":
            return {"ok": True, "stars": 50}
        if name == "game_set_frame":
            return True
        if name == "game_claim_gift":
            return {"claimed": True, "step": 7, "stars_added": 50, "freeze_added": 1, "stars": 70, "freezes": 1}
        return {}
    monkeypatch.setattr(game_api, "_rpc", fake_rpc)
    game_on(monkeypatch)
    app = FastAPI()
    app.include_router(game_api.build_router(lambda: {"id": 42}))
    c = TestClient(app)
    c.calls = calls
    return c


def test_routes_are_off_by_default(client, monkeypatch):
    game_on(monkeypatch, False)
    assert client.get("/api/game").status_code == 404
    assert client.post("/api/game/buy", json={"item": "freeze"}).status_code == 404
    assert client.calls == []


def test_enabled_reads_the_flag(monkeypatch):
    monkeypatch.delenv("GAME_ENABLED", raising=False)
    assert game_api.enabled() is True           # on by default
    monkeypatch.setenv("GAME_ENABLED", "0")
    assert game_api.enabled() is False


def test_buy_uses_server_prices(client):
    r = client.post("/api/game/buy", json={"item": "frame_6", "price": 1})
    assert r.status_code == 200
    name, params = client.calls[-1]
    assert name == "game_buy" and params == {"p_user_id": 42, "p_item": "frame", "p_price": 500, "p_bit": 6}
    client.post("/api/game/buy", json={"item": "freeze"})
    assert client.calls[-1][1]["p_price"] == game.FREEZE_PRICE


@pytest.mark.parametrize("item", ["frame_99", "frame_", "frame_-1", "gold", "freeze2", "frame_0"])
def test_buy_rejects_unknown_items(client, item):
    assert client.post("/api/game/buy", json={"item": item}).status_code == 400
    assert client.calls == []


def test_buy_not_enough_stars(client, monkeypatch):
    async def no(name, params):
        return {"ok": False}
    monkeypatch.setattr(game_api, "_rpc", no)
    assert client.post("/api/game/buy", json={"item": "freeze"}).status_code == 409


def test_frame_must_be_known(client):
    assert client.post("/api/game/frame", json={"frame": 14}).status_code == 400
    assert client.post("/api/game/frame", json={"frame": 13}).status_code == 200   # earn-only: wearable once owned
    assert client.post("/api/game/frame", json={"frame": 2}).json() == {"ok": True, "frame": 2}
    assert client.post("/api/game/frame", json={"frame": 0}).status_code == 200   # take it off


def test_gift_day_7_counts_for_the_badge(client):
    r = client.post("/api/game/gift").json()
    assert r["step"] == 7 and r["freeze_added"] == 1
    assert client.calls[0] == ("game_claim_gift", {"p_user_id": 42, "p_rewards": game.GIFT_REWARDS})
    assert client.calls[1][0] == "game_award" and client.calls[1][1]["p_counters"] == {"gift7": 1}


def test_hooks_do_nothing_when_off(monkeypatch):
    game_on(monkeypatch, False)
    seen = []
    monkeypatch.setattr(game_api.prof, "bump_activity_later", lambda *a: seen.append(a))
    game_api.answer_later(1, True)
    game_api.finish_later(1, 5, 5)
    game_api.created_later(1)
    game_api.app_opened(1)
    assert seen == [(1, 1, 1)] and not game_api._pending


def test_state_uses_a_freeze_and_pays_new_badges(client, monkeypatch):
    row = {"xp": 60, "stars": 10, "freezes": 1, "frozen_days": [], "badges": 0, "level_paid": 1,
           "counters": {"finished": 1}, "gift_step": 2, "gift_day": (TODAY - timedelta(days=1)).isoformat()}

    async def settled(uid):
        return None

    async def active(uid, today):
        return days(2, 3)                       # missed yesterday

    async def profile_row(uid):
        return dict(row)
    calls = client.calls

    async def rpc(name, params):
        calls.append((name, params))
        if name == "game_use_freezes":
            return 1
        if name == "game_grant":
            return {"new_bits": params["p_bits"], "stars": 50}
        return {}
    monkeypatch.setattr(game_api.lib, "_settled_user", settled)
    monkeypatch.setattr(game_api.prof, "_activity_days", active)
    monkeypatch.setattr(game_api.prof, "today_tashkent", lambda: TODAY)
    monkeypatch.setattr(game_api, "_profile_row", profile_row)
    monkeypatch.setattr(game_api, "_rpc", rpc)
    game_api._stats_cache.clear()
    s = client.get("/api/game").json()
    assert s["frozen_today"] == [days(1)[0].isoformat()] and s["freezes"] == 0
    assert s["streak"]["current"] == 2
    assert s["level"] == 2 and s["level_up"] is True
    assert s["new_badges"] == ["first_quiz"] and s["stars"] == 50
    assert s["gift"]["step"] == 3 and s["gift"]["claimed_today"] is False
    names = [n for n, _ in calls if n not in ("game_week_board", "otm_top_members")]   # top 3 look: cached reads
    assert names == ["game_use_freezes", "game_award", "game_badge_stats", "game_grant"]
    calls.clear()
    client.get("/api/game")
    assert "game_badge_stats" not in [n for n, _ in calls]               # cached for a minute


def test_badge_stats_failure_is_empty(monkeypatch):
    import asyncio

    async def rpc(name, params):
        raise RuntimeError("function does not exist")
    monkeypatch.setattr(game_api, "_rpc", rpc)
    monkeypatch.setattr(game_api, "phase2", lambda: True)
    game_api._stats_cache.clear()
    assert asyncio.run(game_api.badge_stats(5)) == {}
    monkeypatch.setattr(game_api, "phase2", lambda: False)
    game_api._stats_cache.clear()
    assert asyncio.run(game_api.badge_stats(5)) == {}


# ── rating with frames, player cards ────────────────────────────────────────────────

BOARD = [
    {"rank": 1, "first_name": "Dilnoza", "correct": 90, "answered": 100, "is_me": False,
     "user_id": 777, "xp": 600, "frame": 5, "hidden": False},
    {"rank": 2, "first_name": "Jasur", "correct": 80, "answered": 90, "is_me": False,
     "user_id": 888, "xp": 50, "frame": 0, "hidden": True},
    {"rank": 3, "first_name": "Aziza", "correct": 70, "answered": 80, "is_me": True,
     "user_id": 42, "xp": 0, "frame": 0, "hidden": True},
]


def test_board_view_never_sends_user_ids():
    rows = game_api.board_view(BOARD)
    assert all("user_id" not in r and "xp" not in r and "hidden" not in r for r in rows)
    assert rows[0]["level"] == 5 and rows[0]["frame"] == 5 and rows[0]["can_open"] is True
    assert rows[1]["can_open"] is False          # hidden
    assert rows[2]["can_open"] is True           # my own card, even hidden
    assert [r["pos"] for r in rows] == [0, 1, 2]


@pytest.fixture
def card_client(client, monkeypatch):
    seen = []

    async def board(uid, limit):
        return BOARD

    async def profile_row(uid):
        seen.append(uid)
        return {"xp": 600, "frame": 5, "badges": 0b1011, "frozen_days": []}

    async def active(uid, today):
        return days(0, 1, 2)
    monkeypatch.setattr(game_api, "week_board", board)
    monkeypatch.setattr(game_api, "_profile_row", profile_row)
    monkeypatch.setattr(game_api.prof, "_activity_days", active)
    monkeypatch.setattr(game_api.prof, "today_tashkent", lambda: TODAY)
    client.seen = seen
    return client


def test_player_card(card_client):
    r = card_client.get("/api/game/player/0", params={"name": "Dilnoza"})
    assert r.status_code == 200
    c = r.json()
    assert c["first_name"] == "Dilnoza" and c["level"] == 5 and c["frame"] == 5 and c["rank"] == 1
    assert c["badges"] == ["first_quiz", "quizzes_10", "perfect"] and c["streak"]["current"] == 3
    assert "user_id" not in c and card_client.seen == [777]


def test_player_card_checks_the_board(card_client):
    assert card_client.get("/api/game/player/0", params={"name": "Jasur"}).status_code == 409   # board moved
    assert card_client.get("/api/game/player/9", params={"name": "Dilnoza"}).status_code == 409
    assert card_client.get("/api/game/player/-1", params={"name": "Aziza"}).status_code == 409
    assert card_client.get("/api/game/player/1", params={"name": "Jasur"}).status_code == 403  # hidden
    assert card_client.get("/api/game/player/2", params={"name": "Aziza"}).status_code == 200  # me
    assert card_client.seen == [42]


def test_privacy(client, monkeypatch):
    async def rpc(name, params):
        client.calls.append((name, params))
        return params["p_hidden"]
    monkeypatch.setattr(game_api, "_rpc", rpc)
    assert client.post("/api/game/privacy", json={"hidden": True}).json() == {"hidden": True}
    assert client.calls[-1] == ("game_set_hidden", {"p_user_id": 42, "p_hidden": True})
