"""Profile tab: plans, 🔥 streak maths and who may see flashcards (profile_api)."""
from datetime import date, datetime, timedelta, timezone

import profile_api as p

TODAY = date(2026, 12, 19)


def days(*offsets):
    return [TODAY - timedelta(days=o) for o in offsets]


def test_plans_discounts_match_the_bot():
    by_key = {x["key"]: x for x in p.plans()}
    assert by_key["1_month"]["discount_pct"] == 0
    assert by_key["3_months"]["discount_pct"] == 44
    assert by_key["6_months"]["discount_pct"] == 50
    assert by_key["1_year"]["discount_pct"] == 58
    assert by_key["1_year"]["per_month_uzs"] == 12500
    assert [x["key"] for x in p.plans() if x["best"]] == ["6_months"]


def test_streak_counts_today_and_back():
    s = p.streak_of(days(0, 1, 2, 5), TODAY)
    assert s["current"] == 3 and s["today"] is True and s["best"] == 3


def test_streak_survives_until_today_is_played():
    s = p.streak_of(days(1, 2), TODAY)
    assert s["current"] == 2 and s["today"] is False


def test_streak_broken_after_a_missed_day():
    s = p.streak_of(days(2, 3, 4, 5), TODAY)
    assert s["current"] == 0 and s["best"] == 4


def test_streak_empty_and_week_strip():
    s = p.streak_of([], TODAY)
    assert s == {"current": 0, "best": 0, "today": False, "week": s["week"]}
    assert [w["day"] for w in s["week"]][-1] == TODAY.isoformat() and len(s["week"]) == 7
    s = p.streak_of(days(0, 6, 30), TODAY)
    assert [w["active"] for w in s["week"]] == [True, False, False, False, False, False, True]


def test_today_uses_tashkent_time():
    late_utc = datetime(2026, 12, 18, 20, 30, tzinfo=timezone.utc)   # 01:30 on the 19th in Tashkent
    assert p.today_tashkent(late_utc) == TODAY


Q = {"question": "2+2?", "options": ["3", "4"], "correct_answer": "4"}


def quiz(owner=1, **data):
    return {"user_id": owner, "quiz_data": {"questions": [Q, Q], **data}}


def test_owner_sees_flashcards():
    assert p.flashcards_allowed(quiz(owner=5), 5, None, False)


def test_others_only_after_playing_it_through():
    row = quiz(owner=1)
    assert not p.flashcards_allowed(row, 2, None, False)
    assert not p.flashcards_allowed(row, 2, {"answers": {"0": [1]}}, False)
    assert p.flashcards_allowed(row, 2, {"answers": {"0": [1], "1": [0]}}, False)
    assert p.flashcards_allowed(row, 2, {"finished_at": "2026-12-19T00:00:00Z"}, False)
    assert p.flashcards_allowed(row, 2, None, True)


def test_protected_and_avtotest_never():
    assert not p.flashcards_allowed(quiz(owner=5, protected=True), 5, None, True)
    assert not p.flashcards_allowed(quiz(owner=5, avtotest={"ticket": 1}), 5, None, True)


def test_card_shows_right_answers_only():
    multi = {"question": "Primes?", "options": ["2", "4", "5"], "allows_multiple_answers": True,
             "correct_answers": ["2", "5"], "explanation": "4 = 2·2"}
    c = p.card_of(multi, 3)
    assert c == {"idx": 3, "question": "Primes?", "answers": ["2", "5"], "explanation": "4 = 2·2",
                 "has_image": False}


def test_profile_shows_the_invite_card(monkeypatch):
    """🎁 /profile carries the invite link's start argument and the friends counts (bot src/referral.py)."""
    from types import SimpleNamespace
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    import game_api
    import library_api as lib

    async def settled(uid):
        return None

    async def run(fn):
        return SimpleNamespace(data=[{"balance": 500000}])

    async def rpc(name, params):
        if name == "referral_stats":
            assert params == {"p_user_id": 42}
            return {"joined": 5, "rewarded": 2}
        return [{"attempts": 1, "answered": 10, "correct": 7, "created": 3}]

    async def no_days(uid, today):
        return []

    async def no_frozen(uid):
        return set()
    monkeypatch.setattr(lib, "_settled_user", settled)
    monkeypatch.setattr(lib, "_run", run)
    monkeypatch.setattr(lib, "_sb", lambda: None)
    monkeypatch.setattr(p, "_rpc", rpc)
    monkeypatch.setattr(p, "_activity_days", no_days)
    monkeypatch.setattr(game_api, "frozen_days", no_frozen)
    app = FastAPI()
    app.include_router(p.build_router(lambda: {"id": 42}))
    r = TestClient(app).get("/api/profile").json()
    assert r["invite"] == {"start": "ref_42", "joined": 5, "rewarded": 2, "max": 200, "reward_uzs": 4000}
    assert r["balance_uzs"] == 5000 and r["totals"]["created"] == 3

    async def broken(name, params):
        if name == "referral_stats":
            raise RuntimeError("no function yet")
        return [{}]
    monkeypatch.setattr(p, "_rpc", broken)
    r = TestClient(app).get("/api/profile").json()
    assert r["invite"]["joined"] == 0 and r["invite"]["start"] == "ref_42"     # still shown before the migration
