"""🏛 Gamification phase 2: the OTM rating, "Kunlik 10" and the ball hooks (game2_api, game_api)."""
import asyncio
from datetime import date
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import game
import game2_api
import game_api
import library_api as lib

UNIS = [{"id": 1, "name": "O'zbekiston Milliy universiteti", "short": "O'zMU", "region": "Toshkent sh.", "kind": "Davlat"},
        {"id": 2, "name": "Toshkent davlat texnika universiteti", "short": "TDTU", "region": "Toshkent sh.", "kind": "Davlat"}]
BOARD = [{"rank": 1, "university_id": 2, "name": "TDTU full", "short": "TDTU", "region": "Toshkent sh.", "kind": "Davlat",
          "score": 900, "members": 12},
         {"rank": 2, "university_id": 1, "name": "O'zMU full", "short": "O'zMU", "region": "Toshkent sh.", "kind": "Davlat",
          "score": 400, "members": 7}]
SET = [{"quiz_id": "q1", "q_idx": 3, "title": "Bio", "question": "Hujayraning energiya stansiyasi?",
        "options": ["Ribosoma", "Mitoxondriya", "Yadro"], "answer": 1, "explanation": "ATF"}] * 10
STUDENTS = [{"rank": 1, "first_name": "Dilnoza", "ball": 250, "is_me": False, "user_id": 777, "xp": 600, "frame": 5, "hidden": False},
            {"rank": 2, "first_name": "Jasur", "ball": 90, "is_me": False, "user_id": 888, "xp": 0, "frame": 0, "hidden": True},
            {"rank": 9, "first_name": "Aziza", "ball": 10, "is_me": True, "user_id": 42, "xp": 50, "frame": 3, "hidden": False}]


class FakeQuery:
    """Enough of the supabase query builder: every call chains, execute() returns rows."""
    def __init__(self, data, log, table):
        self.data, self.log, self.table = data, log, table

    def __getattr__(self, name):
        def call(*a, **k):
            self.log.append((self.table, name, a, k))
            return self
        return call

    def execute(self):
        return SimpleNamespace(data=self.data.get(self.table, []))


@pytest.fixture
def client(monkeypatch):
    calls, log, tables = [], [], {"daily_answers_simplequiz": [], "daily_reports_simplequiz": []}

    async def rpc(name, params):
        calls.append((name, params))
        if name == "otm_week_board":
            return BOARD
        if name == "game_set_university":
            return {"ok": params["p_university_id"] == 1, "reason": "too_soon", "university_id": 1}
        if name == "otm_students":
            return STUDENTS
        if name == "daily_build":
            return SET if params["p_lang"] == "uz" else []
        if name == "game_daily_answer":
            return {"ok": True, "correct": params["p_choice"] == 1, "answer": 1, "counted": True,
                    "ball_added": 10, "answered": 1, "right": 1, "total": 10, "explanation": "ATF"}
        if name == "game_set_remind":
            return params["p_off"]
        return None

    async def profile_row(uid):
        return {"university_id": 2, "university_set_at": "2026-12-01T00:00:00Z", "xp": 600, "frame": 5, "badges": 1}

    async def unis():
        return UNIS

    async def run(fn):
        return fn()
    monkeypatch.setattr(game_api, "_rpc", rpc)
    monkeypatch.setattr(game_api, "_profile_row", profile_row)
    monkeypatch.setattr(game2_api, "universities", unis)
    monkeypatch.setattr(lib, "_run", run)
    monkeypatch.setattr(lib, "_sb", lambda: SimpleNamespace(table=lambda t: FakeQuery(tables, log, t)))
    monkeypatch.setattr(game_api, "phase2", lambda: True)
    game2_api._board["at"] = 0.0
    app = FastAPI()
    app.include_router(game2_api.build_router(lambda: {"id": 42}))
    c = TestClient(app)
    c.calls, c.log, c.tables = calls, log, tables
    return c


def test_off_without_the_switch(client, monkeypatch):
    monkeypatch.setattr(game_api, "phase2", lambda: False)
    for path in ("/api/game/otm", "/api/game/daily", "/api/game/universities"):
        assert client.get(path).status_code == 404
    assert client.calls == []


def test_phase2_needs_the_game_switch(monkeypatch):
    monkeypatch.delenv("GAME_PHASE2", raising=False)
    monkeypatch.delenv("GAME_ENABLED", raising=False)
    assert game_api.phase2() is True            # on by default
    monkeypatch.setenv("GAME_ENABLED", "0")
    assert game_api.phase2() is False           # the game switch turns phase 2 off too
    monkeypatch.setenv("GAME_ENABLED", "1")
    monkeypatch.setenv("GAME_PHASE2", "0")
    assert game_api.phase2() is False


def test_otm_board_and_mine(client):
    r = client.get("/api/game/otm").json()
    assert [b["short"] for b in r["board"]] == ["TDTU", "O'zMU"] and r["board"][0]["score"] == 900
    assert r["mine"]["id"] == 2 and r["mine"]["rank"] == 1 and r["mine"]["name"] == UNIS[1]["name"]
    assert r["ball_cap"] == 500


def test_otm_invite_counts(client, monkeypatch):
    client.tables["otm_invites_simplequiz"] = [{"rewarded_at": None}, {"rewarded_at": "2026-12-20T10:00:00Z"},
                                                {"rewarded_at": None}]
    monkeypatch.setattr(game2_api.prof, "today_tashkent", lambda: date(2026, 12, 21))
    assert client.get("/api/game/otm").json()["invites"] == {"joined": 3, "picked": 1, "week": 0, "week_cap": 30}
    q = [e for e in client.log if e[0] == "otm_invites_simplequiz"]
    assert ("otm_invites_simplequiz", "eq", ("inviter_id", 42), {}) in q            # only my own invites

    def broken():
        raise RuntimeError("down")
    monkeypatch.setattr(lib, "_sb", broken)
    game2_api._board["at"] = 0.0
    monkeypatch.setattr(game2_api, "otm_board", lambda: _async([]))
    assert client.get("/api/game/otm").json()["invites"] is None                    # unreadable: card shows the rule


def test_otm_invite_counts_need_a_university(client, monkeypatch):
    async def no_uni(uid):
        return {}
    monkeypatch.setattr(game_api, "_profile_row", no_uni)
    r = client.get("/api/game/otm").json()
    assert r["mine"] is None and r["invites"] is None
    assert not [e for e in client.log if e[0] == "otm_invites_simplequiz"]


async def _async(v):
    return v


def test_otm_board_is_cached(client):
    client.get("/api/game/otm"); client.get("/api/game/otm")
    assert sum(1 for n, _ in client.calls if n == "otm_week_board") == 1


def test_set_university(client):
    assert client.post("/api/game/university", json={"id": 1}).json()["ok"] is True
    assert client.post("/api/game/university", json={"id": 2}).status_code == 409    # once in 30 days
    assert client.post("/api/game/university", json={"id": 0}).status_code == 422


def test_otm_page_first_names_only(client):
    r = client.get("/api/game/otm/2").json()
    assert r["short"] == "TDTU" and r["rank"] == 1
    s = r["students"]
    assert [x["first_name"] for x in s] == ["Dilnoza", "Jasur", "Aziza"]
    assert all("user_id" not in x and "xp" not in x for x in s)
    assert s[0]["level"] == 5 and s[1]["can_open"] is False and s[2]["is_me"]
    assert client.get("/api/game/otm/99").status_code == 404


def test_otm_player_card(client, monkeypatch):
    async def active(uid, today):
        return []
    monkeypatch.setattr(game_api.prof, "_activity_days", active)
    assert client.get("/api/game/otm/2/player/0", params={"name": "Dilnoza"}).json()["correct"] == 250
    assert client.get("/api/game/otm/2/player/1", params={"name": "Jasur"}).status_code == 403
    assert client.get("/api/game/otm/2/player/0", params={"name": "Jasur"}).status_code == 409


def test_daily_hides_answers(client, monkeypatch):
    async def lang(uid):
        return "ru"
    monkeypatch.setattr(game2_api, "user_lang", lang)
    r = client.get("/api/game/daily").json()
    assert r["lang"] == "uz"                      # no Russian set: falls back to Uzbek
    assert len(r["questions"]) == 10
    assert all(set(q) == {"idx", "question", "options"} for q in r["questions"])
    assert ("game_daily_seen", {"p_user_id": 42}) in client.calls


def test_daily_shows_own_past_answers(client):
    client.tables["daily_answers_simplequiz"] = [{"idx": 0, "choice": 2, "correct": False, "counted": True, "lang": "uz"}]
    r = client.get("/api/game/daily").json()
    assert r["answers"]["0"] == {"choice": 2, "correct": False, "counted": True, "answer": 1, "explanation": "ATF"}


def test_daily_answer(client):
    r = client.post("/api/game/daily/answer", json={"lang": "uz", "idx": 0, "choice": 1}).json()
    assert r["correct"] and r["ball_added"] == 10 and r["explanation"] == "ATF"
    name, p = client.calls[-1]
    assert name == "game_daily_answer" and p["p_user_id"] == 42 and p["p_min_gap_ms"] == 1500
    assert client.post("/api/game/daily/answer", json={"lang": "de", "idx": 0, "choice": 1}).status_code == 400
    assert client.post("/api/game/daily/answer", json={"lang": "uz", "idx": 0, "choice": 99}).status_code == 422


def test_report_needs_an_answer(client):
    assert client.post("/api/game/daily/report", json={"lang": "uz", "idx": 0}).status_code == 409
    client.tables["daily_answers_simplequiz"] = [{"idx": 0}]
    assert client.post("/api/game/daily/report", json={"lang": "uz", "idx": 0}).json() == {"ok": True}
    assert any(t == "daily_reports_simplequiz" and n == "upsert" for t, n, _, _ in client.log)


def test_remind_switch(client):
    assert client.post("/api/game/remind", json={"off": True}).json() == {"remind_off": True}


# ── ball hooks (game_api) ──

@pytest.fixture
def hooks(monkeypatch):
    calls = []

    async def rpc(name, params):
        calls.append((name, params))
        return {}
    monkeypatch.setattr(game_api, "_rpc", rpc)
    monkeypatch.setattr(game_api, "enabled", lambda: True)
    monkeypatch.setattr(game_api, "phase2", lambda: True)
    return calls


def _in_loop(fn):
    async def go():
        fn()
        while game_api._pending:
            await asyncio.gather(*list(game_api._pending))
    asyncio.run(go())


def test_avt_ball_uses_premium_cap(hooks, monkeypatch):
    async def prem(uid):
        return uid == 2
    monkeypatch.setattr(game_api, "is_premium", prem)
    _in_loop(lambda: game_api.answer_later(1, True, "quiz-a"))
    _in_loop(lambda: game_api.answer_later(2, True, "quiz-b"))
    _in_loop(lambda: game_api.answer_later(3, False, "quiz-c"))     # wrong: no ball
    _in_loop(lambda: game_api.answer_later(4, True, None))          # not Avtotest: no ball
    avt = [p for n, p in hooks if n == "game_avt_ball"]
    assert avt == [{"p_user_id": 1, "p_quiz_id": "quiz-a", "p_ball": 5, "p_cap": 50},
                   {"p_user_id": 2, "p_quiz_id": "quiz-b", "p_ball": 5, "p_cap": 100}]


def test_right_answer_gives_one_ball(hooks, monkeypatch):
    async def prem(uid):
        return False
    monkeypatch.setattr(game_api, "is_premium", prem)
    _in_loop(lambda: game_api.answer_later(1, True, None))          # any quiz
    _in_loop(lambda: game_api.answer_later(2, False, None))         # wrong: nothing
    _in_loop(lambda: game_api.answer_later(3, True, "quiz-a"))      # Avtotest: +5 and +1
    ans = [p for n, p in hooks if n == "game_award_ball" and p["p_kind"] == "ans"]
    assert ans == [{"p_user_id": 1, "p_ball": 1, "p_kind": "ans", "p_kind_cap": 200},
                   {"p_user_id": 3, "p_ball": 1, "p_kind": "ans", "p_kind_cap": 200}]
    hooks.clear()
    monkeypatch.setattr(game_api, "phase2", lambda: False)
    _in_loop(lambda: game_api.answer_later(1, True, None))
    assert not [n for n, p in hooks if n == "game_award_ball"]      # phase 2 off: no ball


def test_exam_and_fix_ball(hooks):
    _in_loop(lambda: game_api.finish_later(1, 19, 20, exam_passed=True))
    _in_loop(lambda: game_api.mistake_fixed_later(1))
    balls = [p for n, p in hooks if n == "game_award_ball"]
    assert {"p_user_id": 1, "p_ball": 20, "p_kind": "exam", "p_kind_cap": 20} in balls
    assert {"p_user_id": 1, "p_ball": 5, "p_kind": "fix", "p_kind_cap": 50} in balls


def test_no_ball_without_phase2(hooks, monkeypatch):
    monkeypatch.setattr(game_api, "phase2", lambda: False)
    _in_loop(lambda: game_api.answer_later(1, True, "quiz-a"))
    _in_loop(lambda: game_api.finish_later(1, 19, 20, exam_passed=True))
    _in_loop(lambda: game_api.mistake_fixed_later(1))
    assert not [n for n, _ in hooks if n in ("game_avt_ball", "game_award_ball")]


def test_daily_public_and_caps():
    assert game.daily_public(SET[:1]) == [{"idx": 0, "question": SET[0]["question"], "options": SET[0]["options"]}]
    assert game.avt_cap(False) == 50 and game.avt_cap(True) == 100


# ── 🖼 photos for a university's students ──

def test_otm_avatars_skip_hidden_and_send_no_ids(client, monkeypatch):
    import avatar
    seen = {}

    async def photos(token, pairs):
        seen["pairs"] = list(pairs)
        return {k: f"data:image/jpeg;base64,{uid}" for k, uid in seen["pairs"]}
    monkeypatch.setattr(avatar, "photos", photos)
    r = client.get("/api/game/otm/2/avatars").json()
    assert seen["pairs"] == [(0, 777), (2, 42)]              # Jasur is hidden: no photo
    assert set(r["items"]) == {"0", "2"}


def test_daily_set_falls_back_to_uz_when_build_fails(monkeypatch):
    async def rpc(name, params):
        if params["p_lang"] == "en":
            raise RuntimeError("canceling statement due to statement timeout")
        return SET
    monkeypatch.setattr(game2_api.g, "_rpc", rpc)
    lang, qs = asyncio.run(game2_api.daily_set("en", "2026-12-20"))
    assert lang == "uz" and len(qs) == 10


def test_daily_set_uz_failure_still_raises(monkeypatch):
    async def rpc(name, params):
        raise RuntimeError("down")
    monkeypatch.setattr(game2_api.g, "_rpc", rpc)
    with pytest.raises(RuntimeError):
        asyncio.run(game2_api.daily_set("uz", "2026-12-20"))


# ── 📣 university invites and university ▲▼ ──
def _spy(monkeypatch, client, claim):
    """claim: what game_otm_invite_claim returns (or an exception to raise)."""
    later, events, base = [], [], game_api._rpc

    async def rpc(name, params):
        if name == "game_otm_invite_claim":
            client.calls.append((name, params))
            if isinstance(claim, Exception):
                raise claim
            return claim
        return await base(name, params)
    monkeypatch.setattr(game_api, "_rpc", rpc)
    monkeypatch.setattr(game_api, "_later", lambda fn, what: later.append((fn, what)))
    monkeypatch.setattr(game_api, "event", lambda name, *a, **k: events.append(name))
    return later, events


def test_set_university_rewards_a_friends_invite(client, monkeypatch):
    later, events = _spy(monkeypatch, client, {"rewarded": True, "inviter_id": 777, "inviter_ball": 50, "invitee_ball": 20})
    sent = []

    async def notify(token, inviter, friend, uni, ball):
        sent.append((inviter, friend, uni, ball))
    monkeypatch.setattr(game2_api, "notify_inviter", notify)
    r = client.post("/api/game/university", json={"id": 1}).json()
    assert r["ok"] is True and r["invite_bonus"] == 20
    assert "777" not in str(r) and "inviter" not in str(r)          # the inviter's id never reaches the app
    assert ("game_otm_invite_claim", {"p_invitee": 42, "p_university_id": 1}) in client.calls
    assert events == ["otm_invite_joined"] and len(later) == 1
    asyncio.run(later[0][0]())
    assert sent == [(777, "", "O'zMU", 50)]


def test_set_university_without_invite_or_failing_claim(client, monkeypatch):
    for claim in ({"rewarded": False, "reason": "no_invite"}, RuntimeError("db down")):
        later, events = _spy(monkeypatch, client, claim)
        r = client.post("/api/game/university", json={"id": 1})
        assert r.status_code == 200 and "invite_bonus" not in r.json()
        assert later == [] and events == []


def test_otm_invite_link(client, monkeypatch):
    _, events = _spy(monkeypatch, client, {})
    assert client.post("/api/game/otm/invite").json() == {"start": "otm_2_42"}
    assert events == ["otm_invite_share"]

    async def no_uni(uid):
        return {}
    monkeypatch.setattr(game_api, "_profile_row", no_uni)
    assert client.post("/api/game/otm/invite").status_code == 409


def test_notify_inviter_escapes_and_never_raises(monkeypatch):
    import httpx
    posts = []

    class C:
        def __init__(self, **k): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def post(self, url, json):
            posts.append(json)
            raise httpx.ConnectError("boom")

    async def lang(uid):
        return "en"
    monkeypatch.setattr(httpx, "AsyncClient", C)
    monkeypatch.setattr(game2_api, "user_lang", lang)
    asyncio.run(game2_api.notify_inviter("T", 777, "<b>Ali</b> Valiyev", "TDTU", 50))
    assert posts[0]["chat_id"] == 777 and "&lt;b&gt;Ali&lt;/b&gt;" in posts[0]["text"] and "Valiyev" not in posts[0]["text"]
    asyncio.run(game2_api.notify_inviter("", 777, "Ali", "TDTU", 50))     # no token: nothing sent
    assert len(posts) == 1


def test_university_moves(client, monkeypatch):
    from datetime import date
    client.tables["otm_rank_days_simplequiz"] = [{"university_id": 1, "rank": 1}]
    game2_api._moves.update(day=None, prev={})
    monkeypatch.setattr(game2_api.prof, "today_tashkent", lambda: date(2026, 12, 22))     # a Tuesday
    b = client.get("/api/game/otm").json()["board"]
    assert b[0].get("new") is True and b[1]["move"] == -1                # TDTU new on the board, O'zMU 1 → 2
    client.tables["otm_rank_days_simplequiz"] = []
    assert client.get("/api/game/otm").json()["board"][1]["move"] == -1   # cached for the day
    game2_api._moves.update(day=None, prev={})
    monkeypatch.setattr(game2_api.prof, "today_tashkent", lambda: date(2026, 12, 21))     # Monday: a new week
    game2_api._board["at"] = 0.0
    assert all("move" not in x and "new" not in x for x in client.get("/api/game/otm").json()["board"])


# ── 🏛 monthly leaders and "my university isn't in the list" ──
ORIG_UNIS = game2_api.universities                  # before any fixture patches it
def test_otm_month_leaders_and_fallback(client, monkeypatch):
    base = game_api._rpc

    async def rpc(name, params):
        if name == "otm_month_board":
            return [{**BOARD[0], "score": 5000}, {**BOARD[1], "score": 0}]
        return await base(name, params)
    monkeypatch.setattr(game_api, "_rpc", rpc)
    game2_api._month.update(at=0.0, rows=None)
    m = client.get("/api/game/otm").json()["month"]
    assert [x["short"] for x in m["top"]] == ["TDTU"] and m["top"][0]["score"] == 5000      # 0 ball: not a leader
    assert m["ends"].endswith(("-28", "-29", "-30", "-31"))

    async def broken(name, params):
        if name == "otm_month_board":
            raise RuntimeError("function does not exist")
        return await base(name, params)
    monkeypatch.setattr(game_api, "_rpc", broken)
    game2_api._month.update(at=0.0, rows=None)
    assert client.get("/api/game/otm").json()["month"] is None                              # migration not run


def test_university_request(client, monkeypatch):
    base, events, sent = game_api._rpc, [], []
    answers = iter([{"ok": True, "id": 5}, {"ok": False, "reason": "exists", "university_id": 2},
                    {"ok": False, "reason": "limit"}, {"ok": False, "reason": "bad"}])

    async def rpc(name, params):
        if name == "game_uni_request_add":
            sent.append(params)
            return next(answers)
        return await base(name, params)
    monkeypatch.setattr(game_api, "_rpc", rpc)
    monkeypatch.setattr(game_api, "event", lambda kind, *a, **k: events.append(kind))
    body = {"name": "Qarshi xalqaro universiteti", "region": "Qashqadaryo", "kind": "Filial"}
    assert client.post("/api/game/university/request", json=body).json() == {"ok": True}
    assert sent[0] == {"p_user_id": 42, "p_name": body["name"], "p_short": None, "p_region": "Qashqadaryo", "p_kind": "Filial"}
    assert client.post("/api/game/university/request", json=body).json() == {"ok": False, "reason": "exists", "university_id": 2}
    assert client.post("/api/game/university/request", json=body).json() == {"ok": False, "reason": "limit"}
    assert client.post("/api/game/university/request", json=body).status_code == 422
    assert events == ["uni_request"]
    for bad in ({**body, "kind": "Hack"}, {**body, "name": "ab"}, {**body, "short": "x" * 17}, {**body, "region": ""}):
        assert client.post("/api/game/university/request", json=bad).status_code == 422
    assert len(sent) == 4                                       # bad bodies never reach the database


def test_universities_want_refreshes_cache(client, monkeypatch):
    calls = []

    async def run(fn):
        calls.append(1)
        return SimpleNamespace(data=[{"id": 1, "name": "A univ", "short": "A", "region": "R", "kind": "Davlat"}])
    monkeypatch.setattr(game2_api, "universities", ORIG_UNIS)      # the fixture replaces it with a stub
    monkeypatch.setattr(lib, "_run", run)
    game2_api._unis.update(at=0.0, rows=[])
    client.get("/api/game/universities"); client.get("/api/game/universities")
    assert len(calls) == 1                                       # cached
    client.get("/api/game/universities?want=1")
    assert len(calls) == 1                                       # has it: still cached
    client.get("/api/game/universities?want=7")
    assert len(calls) == 2                                       # a new one: read again



# ── 🎖 "Sertifikatgacha": the month's top 3 and the 300-ball team line ──
def _cert_rpc(monkeypatch, cut, mine):
    base, calls = game_api._rpc, []

    async def rpc(name, params):
        if name == "cert_month_cut":
            calls.append(name)
            if isinstance(cut, Exception):
                raise cut
            return cut
        if name == "cert_my_month":
            assert params["p_user_id"] == 42 and params["p_month"].endswith("-01")
            return mine
        return await base(name, params)
    monkeypatch.setattr(game_api, "_rpc", rpc)
    game2_api._cut.update(at=0.0, month=None, cut=None)
    return calls


def test_cert_progress(client, monkeypatch):
    cut = {"third_ball": 1200, "top_count": 3, "unis": [{"id": 1, "place": 1, "score": 9000}, {"id": 2, "place": 2, "score": 7000}]}
    calls = _cert_rpc(monkeypatch, cut, 180)
    c = client.get("/api/game/otm").json()["cert"]
    assert c == {"ball": 180, "top_gap": 1021, "team_place": 2, "team_min": 300}       # my university (id 2) is 2nd
    client.get("/api/game/otm")
    assert calls == ["cert_month_cut"]                                                 # cached

    _cert_rpc(monkeypatch, cut, 1200)
    assert client.get("/api/game/otm").json()["cert"]["top_gap"] == 0                  # on the 3rd place's ball
    _cert_rpc(monkeypatch, {**cut, "unis": [{"id": 1, "place": 1, "score": 9000}]}, 50)
    assert client.get("/api/game/otm").json()["cert"]["team_place"] is None            # not in the top 3
    _cert_rpc(monkeypatch, {"third_ball": 0, "top_count": 1, "unis": []}, 5)
    assert client.get("/api/game/otm").json()["cert"]["top_gap"] == 0                  # fewer than 3 with ball: any ball is top 3
    _cert_rpc(monkeypatch, {"third_ball": 0, "top_count": 1, "unis": []}, 0)
    assert client.get("/api/game/otm").json()["cert"]["top_gap"] == 1


def test_cert_progress_before_the_migration(client, monkeypatch):
    _cert_rpc(monkeypatch, RuntimeError("function does not exist"), 0)
    assert client.get("/api/game/otm").json()["cert"] is None
    _cert_rpc(monkeypatch, None, 0)
    assert client.get("/api/game/otm").json()["cert"] is None


# ── 0-ball universities after the ranked ones; no place for my university without ball ──
def test_board_ranked_first_and_no_place_without_ball(client, monkeypatch):
    base = game_api._rpc
    board = [{**BOARD[0], "rank": 1}, {**BOARD[1], "rank": 2, "score": 0}, {**BOARD[0], "university_id": 9, "rank": 2, "score": 0}]

    async def rpc(name, params):
        return board if name == "otm_week_board" else await base(name, params)
    monkeypatch.setattr(game_api, "_rpc", rpc)
    game2_api._board["at"] = 0.0
    d = client.get("/api/game/otm").json()
    assert [b["score"] for b in d["board"]] == [900, 0, 0] and d["total"] == 3
    # the fixture's user is in university 2 (TDTU): ranked
    assert d["mine"]["rank"] == 1

    board[0] = {**BOARD[0], "rank": 1, "score": 0}
    game2_api._board["at"] = 0.0
    assert client.get("/api/game/otm").json()["mine"]["rank"] is None        # 0 ball: no place, not "1"


# ── ⚔️ Kunlik 10 duel ──

def test_daily_uses_challenge_language_before_first_answer(client, monkeypatch):
    real = game_api._rpc

    async def rpc(name, params):
        if name == "daily_challenge_lang":
            client.calls.append((name, params))
            return "uz"
        return await real(name, params)
    monkeypatch.setattr(game_api, "_rpc", rpc)
    monkeypatch.setattr(game2_api, "user_lang", lambda uid: (_ for _ in ()).throw(AssertionError("not needed")))
    r = client.get("/api/game/daily").json()
    assert r["lang"] == "uz" and ("daily_challenge_lang", {"p_user_id": 42}) in client.calls


def test_daily_challenge_lang_missing_migration_falls_back(monkeypatch):
    async def rpc(name, params):
        raise RuntimeError("function does not exist")
    monkeypatch.setattr(game_api, "_rpc", rpc)
    assert asyncio.run(game2_api.challenge_lang(42)) is None


def test_daily_rival_needs_play_and_hides_ids(client, monkeypatch):
    real = game_api._rpc
    assert client.get("/api/game/daily/rival").json() == {"rival": None}       # not played today

    async def rpc(name, params):
        if name == "daily_rival":
            client.calls.append((name, params))
            return {"kind": "friend", "name": "Aziza", "uni": "TDIU", "right": 9, "total": 10, "user_id": 777}
        return await real(name, params)
    monkeypatch.setattr(game_api, "_rpc", rpc)
    client.tables["daily_answers_simplequiz"] = [{"lang": "ru"}]
    r = client.get("/api/game/daily/rival").json()
    assert r == {"rival": {"kind": "friend", "name": "Aziza", "uni": "TDIU", "right": 9, "total": 10}}
    assert ("daily_rival", {"p_user_id": 42, "p_lang": "ru"}) in client.calls


def test_daily_rival_rpc_error_is_none(client, monkeypatch):
    async def rpc(name, params):
        raise RuntimeError("boom")
    monkeypatch.setattr(game_api, "_rpc", rpc)
    client.tables["daily_answers_simplequiz"] = [{"lang": "uz"}]
    assert client.get("/api/game/daily/rival").json() == {"rival": None}


def test_daily_challenge_link(client):
    assert client.post("/api/game/daily/challenge").json() == {"start": "kd_42"}


def test_last_answer_notifies_challenger(client, monkeypatch):
    real = game_api._rpc
    seen = []

    async def rpc(name, params):
        if name == "game_daily_answer":
            return {"ok": True, "correct": True, "answer": 1, "counted": True, "ball_added": 30,
                    "answered": params["p_idx"] + 1, "right": 9, "total": 10}
        return await real(name, params)
    monkeypatch.setattr(game_api, "_rpc", rpc)
    monkeypatch.setattr(game_api, "_later", lambda fn, what: seen.append(what))
    client.post("/api/game/daily/answer", json={"lang": "uz", "idx": 9, "choice": 1})
    assert seen == ["daily duel notice", "kunlik finished"]
    seen.clear()
    client.post("/api/game/daily/answer", json={"lang": "uz", "idx": 4, "choice": 1})   # answered 5 of 10
    assert seen == []


def test_notify_daily_duel_sends_once_in_inviter_language(monkeypatch):
    sent = []

    async def rpc(name, params):
        if name == "daily_challenge_done":
            return {"inviter_id": 7, "name": "<Bek>", "friend_right": 9, "inviter_right": 8, "total": 10}
        return None

    class Client:
        def __init__(self, **k): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def post(self, url, json): sent.append(json)
    import httpx
    monkeypatch.setattr(httpx, "AsyncClient", Client)
    monkeypatch.setattr(game_api, "_rpc", rpc)
    monkeypatch.setattr(game_api, "event", lambda *a, **k: None)

    async def lang(uid):
        return "ru"
    monkeypatch.setattr(game2_api, "user_lang", lang)
    asyncio.run(game2_api.notify_daily_duel("TOKEN_PLACEHOLDER", 42))
    assert sent and sent[0]["chat_id"] == 7 and "победа за &lt;Bek&gt;" in sent[0]["text"] and "9/10" in sent[0]["text"]


def test_duel_done_text_outcomes():
    base = {"name": "Ali", "total": 10}
    assert "siz yutdingiz" in game2_api.duel_done_text("uz", {**base, "inviter_right": 9, "friend_right": 5})
    assert "durang" in game2_api.duel_done_text("uz", {**base, "inviter_right": 5, "friend_right": 5})
    assert "Ali won" in game2_api.duel_done_text("en", {**base, "inviter_right": 1, "friend_right": 5})
    assert "siz yutdingiz" in game2_api.duel_done_text("xx", {**base, "inviter_right": 9, "friend_right": 5})


def test_otm_page_top3_look(client, monkeypatch):
    """University 2 is 1st this week: its students with 100+ ball get uni_place 1; players in the
    players' top 3 get their own place too."""
    async def tops():
        return {int(STUDENTS[1]["user_id"]): 2}, {}
    monkeypatch.setattr(game_api, "top_places", tops)
    s = client.get("/api/game/otm/2").json()["students"]
    want = [1 if int(x.get("ball") or 0) >= 100 else 0 for x in STUDENTS]
    assert [x["uni_place"] for x in s] == want and any(want)
    assert [x["place"] for x in s] == [0, 2, 0]


# ── 👥 players tab: the month's top 3 students, my certificate gap, the weekly prize (2026-12-28) ──
def test_players_month_card(client, monkeypatch):
    cut = {"third_ball": 1200, "top_count": 3, "unis": [{"id": 2, "place": 1, "score": 9000}]}
    _cert_rpc(monkeypatch, cut, 180)
    base, seen = game_api._rpc, []

    async def rpc(name, params):
        if name == "otm_top_students":
            seen.append(params)
            return [{"rank": 1, "first_name": "Dilnoza Karimova", "ball": 2600, "is_me": False, "short": "TDTU"},
                    {"rank": 2, "first_name": "Jasur", "ball": 2400, "is_me": False, "short": None},
                    {"rank": 3, "first_name": "Ali", "ball": 0, "is_me": False, "short": "O'zMU"}]
        return await base(name, params)
    monkeypatch.setattr(game_api, "_rpc", rpc)
    game2_api._mtop.update(at=0.0, month=None, rows=None)
    m = asyncio.run(game2_api.players_month(42, date(2026, 12, 28)))
    assert m["top"] == [{"rank": 1, "first_name": "Dilnoza Karimova", "ball": 2600, "uni": "TDTU"},
                        {"rank": 2, "first_name": "Jasur", "ball": 2400, "uni": None}]    # 0 ball left out
    assert m["ends"] == "2026-12-31" and m["has_uni"] is True and m["week_stars"] == [100, 60, 40]
    assert m["cert"]["top_gap"] == 1021
    assert seen == [{"p_user_id": 0, "p_period": "month", "p_limit": 3}]                # one read for everyone
    asyncio.run(game2_api.players_month(7, date(2026, 12, 28)))
    assert len(seen) == 1                                                               # cached

    async def no_uni(uid):
        return {}
    monkeypatch.setattr(game_api, "_profile_row", no_uni)
    m = asyncio.run(game2_api.players_month(42, date(2026, 12, 28)))
    assert m["has_uni"] is False and m["cert"] is None and len(m["top"]) == 2
    monkeypatch.setattr(game_api, "phase2", lambda: False)
    assert asyncio.run(game2_api.players_month(42, date(2026, 12, 28))) is None
