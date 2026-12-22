"""⚔️ University duels (uniduel_api) and the fairer invite rules (game2_api), 2026-12-21."""
import asyncio
from datetime import date
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import game2_api
import game_api
import library_api as lib
import uniduel_api

SETTLE = {"id": 5, "result": "to", "from_user": 42, "to_user": 77, "from_right": 7, "to_right": 8, "total": 10,
          "from_ball": 5, "to_ball": 30, "from_name": "Ali", "to_name": "<Bobur>", "from_uni": "SamDU", "to_uni": "TATU"}


class FakeQuery:
    def __init__(self, data, table):
        self.data, self.table = data, table

    def __getattr__(self, name):
        return lambda *a, **k: self

    def execute(self):
        return SimpleNamespace(data=self.data.get(self.table, []))


@pytest.fixture
def client(monkeypatch):
    calls, later, events = [], [], []
    answers = {}

    async def rpc(name, params):
        calls.append((name, params))
        if name == "uni_duel_list":
            return {"items": [{"id": 5, "side": "from", "rival": "Bobur"}], "sent_today": 1}
        if name == "uni_duel_create":
            if params["p_to_uni"] == 9:
                return {"ok": False, "reason": "no_opponent"}
            if params["p_to_uni"] == 8:
                return {"ok": False, "reason": "weird"}
            return {"ok": True, "id": 5, "to_user": 77, "to_name": "Bobur", "from_name": "Ali",
                    "from_uni": "SamDU", "to_uni": "TATU", "lang": "uz", "total": 10}
        if name == "uni_duel_view":
            return {"id": 5, "side": "from"} if params["p_id"] == 5 else None
        if name == "uni_duel_answer":
            return answers.get(params["p_idx"], {"ok": False, "reason": "answered"})
        return None

    async def profile_row(uid):
        return {"university_id": 1}

    async def unis():
        return [{"id": 1, "name": "Samarqand davlat universiteti", "short": "SamDU", "kind": "Davlat"}]

    monkeypatch.setattr(game_api, "_rpc", rpc)
    monkeypatch.setattr(game_api, "_profile_row", profile_row)
    monkeypatch.setattr(game_api, "phase2", lambda: True)
    monkeypatch.setattr(game_api, "_later", lambda fn, what: later.append(what))
    monkeypatch.setattr(game_api, "event", lambda kind, n=1: events.append(kind))
    monkeypatch.setattr(game2_api, "universities", unis)
    app = FastAPI()
    app.include_router(uniduel_api.build_router(lambda: {"id": 42, "_bot_token": ""}))
    c = TestClient(app)
    c.calls, c.later, c.events, c.answers = calls, later, events, answers
    return c


def test_off_without_phase2(client, monkeypatch):
    monkeypatch.setattr(game_api, "phase2", lambda: False)
    assert client.get("/api/game/uniduel").status_code == 404
    assert client.post("/api/game/uniduel", json={"to_uni": 2}).status_code == 404
    assert client.calls == []


def test_overview(client):
    r = client.get("/api/game/uniduel").json()
    assert r["sent_today"] == 1 and r["limit"] == 10 and r["my_uni"] == {"id": 1, "short": "SamDU", "kind": "Davlat"}
    assert ("uni_duel_list", {"p_user_id": 42}) in client.calls


def test_overview_before_migration_is_503(client, monkeypatch):
    async def rpc(name, params):
        raise RuntimeError("function uni_duel_list does not exist")
    monkeypatch.setattr(game_api, "_rpc", rpc)
    assert client.get("/api/game/uniduel").status_code == 503


def test_create_sends_challenge_and_hides_ids(client):
    r = client.post("/api/game/uniduel", json={"to_uni": 2})
    assert r.status_code == 200 and r.json() == {"id": 5, "rival": "Bobur", "rival_uni": "TATU"}
    assert "77" not in r.text                                      # the rival's id stays on the server
    assert client.later == ["uni duel invite"] and client.events == ["uni_duel_create"]
    assert ("uni_duel_create", {"p_user_id": 42, "p_to_uni": 2}) in client.calls


def test_create_reasons(client):
    r = client.post("/api/game/uniduel", json={"to_uni": 9})
    assert r.status_code == 409 and r.json()["detail"] == "no_opponent" and client.events == ["uni_duel_none"]
    r = client.post("/api/game/uniduel", json={"to_uni": 8})
    assert r.status_code == 409 and r.json()["detail"] == "failed"          # unknown reasons are not passed on
    assert client.post("/api/game/uniduel", json={"to_uni": 0}).status_code == 422
    assert client.later == []


def test_view_only_participants(client):
    assert client.get("/api/game/uniduel/5").json()["side"] == "from"
    assert client.get("/api/game/uniduel/6").status_code == 404
    assert client.get("/api/game/uniduel/0").status_code == 404
    assert client.get("/api/game/uniduel/abc").status_code == 422


def test_answer_settles_and_notifies(client):
    client.answers[9] = {"ok": True, "correct": True, "answer": 1, "explanation": "E", "answered": 10, "right": 7,
                         "total": 10, "done": True, "settle": SETTLE, "turn_of": None}
    r = client.post("/api/game/uniduel/5/answer", json={"idx": 9, "choice": 1}).json()
    assert r["result"] == "lost" and r["rival_right"] == 8 and r["ball"] == 5 and r["done"]
    assert "77" not in str(r) and client.later == ["uni duel result"]


def test_answer_your_turn(client):
    client.answers[3] = {"ok": True, "correct": False, "answer": 2, "answered": 10, "right": 4, "total": 10,
                         "done": True, "settle": None, "turn_of": {"duel_id": 5, "user_id": 77, "name": "Ali", "uni": "TATU"}}
    r = client.post("/api/game/uniduel/5/answer", json={"idx": 3, "choice": 0}).json()
    assert "result" not in r and client.later == ["uni duel turn"]


def test_answer_errors(client):
    assert client.post("/api/game/uniduel/5/answer", json={"idx": 1, "choice": 0}).status_code == 409
    client.answers[2] = {"ok": False, "reason": "not_found"}
    assert client.post("/api/game/uniduel/5/answer", json={"idx": 2, "choice": 0}).status_code == 404
    assert client.post("/api/game/uniduel/5/answer", json={"idx": 20, "choice": 0}).status_code == 422


def test_invite_message():
    text, kb = uniduel_api.invite_message("ru", {"id": 5, "from_name": "<Ali>", "from_uni": "SamDU", "to_uni": "TATU"})
    assert "&lt;Ali&gt;" in text and "SamDU" in text and "TATU" in text and "+30" in text
    assert kb["inline_keyboard"][0][0]["web_app"]["url"].endswith("/app/?s=ud_5")
    assert kb["inline_keyboard"][1][0]["callback_data"] == "rmd_off"
    assert "Universitetlar dueli" in uniduel_api.invite_message("xx", {"id": 1})[0]      # unknown language: Uzbek


def test_result_messages_per_side():
    lost, kb = uniduel_api.result_message("uz", SETTLE, "from")
    won, _ = uniduel_api.result_message("en", SETTLE, "to")
    assert "SamDU</b> 7 : 8 <b>TATU" in lost and "+5 ball" in lost and "&lt;Bobur&gt;" in lost
    assert "you won" in won and "TATU</b> 8 : 7 <b>SamDU" in won and "+30 points" in won
    draw, _ = uniduel_api.result_message("ru", {**SETTLE, "result": "draw", "to_right": 7, "from_ball": 15}, "from")
    assert "ничья" in draw and "+15" in draw
    assert kb["inline_keyboard"][0][0]["web_app"]["url"].endswith("?s=uniduel")


def test_send_tries_next_bot(monkeypatch):
    tried = []

    class Client:
        def __init__(self, **k): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False

        async def post(self, url, json):
            tried.append(url.split("/bot")[1].split("/")[0])
            return SimpleNamespace(status_code=403 if len(tried) == 1 else 200)
    import httpx
    monkeypatch.setattr(httpx, "AsyncClient", Client)
    monkeypatch.setattr(uniduel_api, "_TOKENS", ["SECOND_PLACEHOLDER", "THIRD_PLACEHOLDER"])
    assert asyncio.run(uniduel_api.send("FIRST_PLACEHOLDER", 7, "hi")) is True
    assert tried == ["FIRST_PLACEHOLDER", "SECOND_PLACEHOLDER"]


# ── invites: 30 a week, a notice when over the limit ──

def _otm_client(monkeypatch, rows, today):
    async def rpc(name, params):
        return [] if name == "otm_week_board" else None

    async def profile_row(uid):
        return {"university_id": 2}

    async def unis():
        return [{"id": 2, "name": "TATU", "short": "TATU", "region": "", "kind": "Davlat"}]

    async def run(fn):
        return fn()
    monkeypatch.setattr(game_api, "_rpc", rpc)
    monkeypatch.setattr(game_api, "_profile_row", profile_row)
    monkeypatch.setattr(game_api, "phase2", lambda: True)
    monkeypatch.setattr(game2_api, "universities", unis)
    monkeypatch.setattr(lib, "_run", run)
    monkeypatch.setattr(lib, "_sb", lambda: SimpleNamespace(table=lambda t: FakeQuery({"otm_invites_simplequiz": rows}, t)))
    monkeypatch.setattr(game2_api.prof, "today_tashkent", lambda: today)
    game2_api._board["at"] = 0.0
    app = FastAPI()
    app.include_router(game2_api.build_router(lambda: {"id": 42}))
    return TestClient(app)


def test_invite_week_count_from_tashkent_monday(monkeypatch):
    rows = [{"rewarded_at": "2026-12-20T18:59:00+00:00", "inviter_ball": 50},       # Sunday 23:59 Tashkent: last week
            {"rewarded_at": "2026-12-20T19:00:00+00:00", "inviter_ball": 50},       # Monday 00:00 Tashkent: this week
            {"rewarded_at": "2026-12-22T09:00:00.123456+00:00", "inviter_ball": None},   # before the migration: 50
            {"rewarded_at": "2026-12-22T10:00:00+00:00", "inviter_ball": 0},        # over the limit: not counted
            {"rewarded_at": None, "inviter_ball": None}]
    c = _otm_client(monkeypatch, rows, date(2026, 12, 23))
    assert c.get("/api/game/otm").json()["invites"] == {"joined": 5, "picked": 4, "week": 2, "week_cap": 30}


def test_invite_capped_notice(monkeypatch):
    sent = []

    class Client:
        def __init__(self, **k): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def post(self, url, json): sent.append(json)
    import httpx
    monkeypatch.setattr(httpx, "AsyncClient", Client)

    async def lang(uid):
        return "uz"
    monkeypatch.setattr(game2_api, "user_lang", lang)
    asyncio.run(game2_api.notify_inviter("TOKEN_PLACEHOLDER", 7, "Ali Valiyev", "TATU", 0))
    asyncio.run(game2_api.notify_inviter("TOKEN_PLACEHOLDER", 7, "Ali Valiyev", "TATU", 50))
    assert "limitingiz to'ldi" in sent[0]["text"] and "30" in sent[0]["text"] and "+20 ball" in sent[0]["text"]
    assert "+50</b> ball" in sent[1]["text"] and "Valiyev" not in sent[1]["text"]
