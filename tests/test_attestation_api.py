"""🎓 /api/att (attestation_api): overview, queuing a test, the score after finish."""
import asyncio
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import attestation_api as att
import game_api
import library_api as lib


class Query:
    """Enough of supabase-py's builder: records the table and what was done to it."""

    def __init__(self, db, table):
        self.db, self.table, self.op = db, table, "select"

    def __getattr__(self, name):
        def step(*a, **k):
            if name in ("insert", "update", "delete"):
                self.op = name
                self.db.writes.append((self.table, name, a[0] if a else None))
            return self
        return step

    def execute(self):
        if self.op == "insert" and self.table == "webapp_jobs_simplequiz":
            return SimpleNamespace(data=[{"id": "job-1"}], count=None)
        data = self.db.tables.get(self.table, [])
        return SimpleNamespace(data=data, count=self.db.active if self.table == "webapp_jobs_simplequiz" else None)


class DB:
    def __init__(self):
        self.tables = {"simplequizzer_users": [{"balance": 0, "language": "ru"}], att.FREE_TABLE: []}
        self.writes, self.active = [], 0
        self.pack, self.buy = {"credits": 0, "intent": False}, {}

    def table(self, name):
        return Query(self, name)


@pytest.fixture
def client(monkeypatch):
    db, calls, events = DB(), [], []

    async def rpc(name, params):
        calls.append((name, params))
        if db.tables.get("_rpc_fails"):
            raise RuntimeError("PGRST202")
        if name == "att_pack_state":
            return db.pack
        if name == "att_pack_buy":
            return db.buy
        if name == "att_pack_intent":
            return True
        return {"profile": {"subject": "hist", "category": "birinchi"}, "tests": 2,
                "groups": [{"subject": "hist", "section": "mock", "tests": 2, "best": 74, "avg": 70, "last": 74,
                            "trend": [66, 74], "verdict": "keep_birinchi",
                            "next": {"score": 80, "gap": 6, "verdict": "up_oliy"}},
                           {"subject": "evil", "section": "mock"}],
                "recent": [{"subject": "hist", "section": "mock", "score": 74, "at": "2026-12-24T10:00:00Z",
                            "user_id": 1}]}

    monkeypatch.setattr(lib, "_sb", lambda: db)
    monkeypatch.setattr(game_api, "_rpc", rpc)
    monkeypatch.setattr(game_api, "event", lambda kind, n=1: events.append(kind))
    app = FastAPI()
    app.include_router(att.build_router(lambda: {"id": 42}))
    c = TestClient(app)
    c.db, c.calls, c.events = db, calls, events
    return c


def test_overview(client):
    r = client.get("/api/att").json()
    assert [s["key"] for s in r["subjects"]][:2] == ["math", "ona"]
    keys = [s["key"] for s in r["subjects"]]               # 31 subjects, same keys as the bot (2026-12-28)
    assert len(keys) == 31 and {"jt", "mus", "art", "mtt", "psix", "mttdir", "mttmus"} <= set(keys)
    mock = next(s for s in r["sections"] if s["key"] == "mock")
    assert mock["n"] == 50 and mock["points"] == 100 and sum(p["n"] for p in mock["parts"]) == 50
    assert r["free_first"] is True and r["profile"] == {"subject": "hist", "category": "birinchi"}
    assert [g["subject"] for g in r["progress"]["groups"]] == ["hist"]
    assert "user_id" not in r["progress"]["recent"][0]
    assert r["language"] == "ru" and r["ready"] is True


def test_overview_before_migration(client):
    client.db.tables["_rpc_fails"] = True
    r = client.get("/api/att").json()
    assert r["ready"] is False and r["progress"]["groups"] == [] and r["profile"] is None


def test_job_free_first(client):
    r = client.post("/api/att/job", json={"subject": "hist", "category": "oliy", "section": "mock"})
    assert r.status_code == 200 and r.json() == {"job_id": "job-1"}
    table, op, row = client.db.writes[-1]
    assert (table, op) == ("webapp_jobs_simplequiz", "insert")
    assert row == {"user_id": 42, "kind": "attestation", "topic": "hist|oliy|mock", "num_questions": 50,
                   "quiz_lang": "ru", "quiz_time": 70}


@pytest.mark.parametrize("body", [
    {"subject": "nope", "category": "oliy", "section": "mock"},
    {"subject": "hist", "category": "nope", "section": "mock"},
    {"subject": "hist", "category": "oliy", "section": "x|y"},
])
def test_job_rejects_unknown_keys(client, body):
    assert client.post("/api/att/job", json=body).status_code == 400
    assert client.db.writes == []


def test_job_needs_balance_after_free(client):
    client.db.tables[att.FREE_TABLE] = [{"user_id": 42}]
    r = client.post("/api/att/job", json={"subject": "hist", "category": "oliy", "section": "subject"})
    assert r.status_code == 402
    client.db.tables["simplequizzer_users"] = [{"balance": 300000, "language": "uz"}]
    assert client.post("/api/att/job", json={"subject": "hist", "category": "oliy",
                                             "section": "subject"}).status_code == 200


def test_job_limit(client):
    client.db.active = lib.MAX_ACTIVE_JOBS
    r = client.post("/api/att/job", json={"subject": "hist", "category": "oliy", "section": "mock"})
    assert r.status_code == 429


# ── finish ──────────────────────────────────────────────────────────────────────────

def _row(section="mock"):
    qs = ([{"question": f"s{i}", "options": ["a", "b"], "correct_answer": "a", "att_section": "subject"}
           for i in range(35)]
          + [{"question": f"t{i}", "options": ["a", "b"], "correct_answer": "a", "att_section": "standard"}
             for i in range(5)]
          + [{"question": f"p{i}", "options": ["a", "b"], "correct_answer": "a", "att_section": "pedagogy"}
             for i in range(10)])
    return {"quiz_data": {"questions": qs, "attestation": {"subject": "hist", "category": "oliy",
                                                           "section": section}}}


def test_sections_from_results():
    results = {str(i): True for i in range(50) if i % 2 == 0}
    results["1"] = False
    assert att.sections_from_results(_row()["quiz_data"]["questions"], results) == {
        "subject": [18, 35], "standard": [2, 5], "pedagogy": [5, 10]}


def test_record_finish_sends_server_numbers(monkeypatch):
    calls = []

    async def rpc(name, params):
        calls.append((name, params))
        return {"subject": "hist", "category": "oliy", "section": "mock", "correct": 37, "total": 50,
                "points": 74, "max_points": 100, "score": 74, "verdict": "down_birinchi",
                "next": {"score": 80, "gap": 6, "verdict": "keep_oliy"}, "last": None, "best": 74,
                "record": False, "sections": {"subject": [26, 35], "standard": [4, 5], "pedagogy": [99, 10]},
                "user_id": 42}

    monkeypatch.setattr(game_api, "_rpc", rpc)
    monkeypatch.setattr(game_api, "event", lambda kind, n=1: None)
    progress = {"correct": 37, "results": {str(i): True for i in range(37)}}
    out = asyncio.run(att.record_finish(_row(), 42, "q-1", progress, 50))
    name, params = calls[0]
    assert name == "att_record" and params["p_source"] == "app" and params["p_correct"] == 37
    assert params["p_sections"] == {"subject": [35, 35], "standard": [2, 5], "pedagogy": [0, 10]}
    assert out["score"] == 74 and out["sections"]["pedagogy"] == [10, 10] and "user_id" not in out


def test_record_finish_skips_other_quizzes_and_survives_errors(monkeypatch):
    async def rpc(name, params):
        raise RuntimeError("PGRST202")

    monkeypatch.setattr(game_api, "_rpc", rpc)
    assert asyncio.run(att.record_finish({"quiz_data": {"questions": []}}, 1, "q", {}, 10)) is None
    assert asyncio.run(att.record_finish(_row("subject"), 1, "q", {"correct": 3}, 20)) is None


def test_public_result_rejects_unknown():
    assert att.public_result(None) is None
    assert att.public_result({"subject": "x", "section": "mock"}) is None
    r = att.public_result({"subject": "hist", "section": "subject", "verdict": "<script>", "score": 900})
    assert r["verdict"] is None and r["score"] == 100


def test_overview_shows_the_pack(client):
    client.db.tables["simplequizzer_users"] = [{"balance": 200000, "language": "uz"}]
    client.db.pack = {"credits": 3, "intent": False}
    p = client.get("/api/att").json()["pack"]
    assert p == {"tests": 5, "price_uzs": 10000, "each_uzs": 2000, "credits": 3, "intent": False, "need_uzs": 8000}


def test_job_paid_by_the_pack_with_a_low_balance(client):
    """29 Dec: a teacher with pack tests and 2,000 so'm got "not enough balance" for the mock."""
    client.db.tables[att.FREE_TABLE] = [{"user_id": 42}]
    client.db.tables["simplequizzer_users"] = [{"balance": 200000, "language": "uz"}]
    body = {"subject": "hist", "category": "oliy", "section": "mock"}
    assert client.post("/api/att/job", json=body).status_code == 402
    client.db.pack = {"credits": 1, "intent": False}
    assert client.post("/api/att/job", json=body).status_code == 200


def test_job_when_the_chosen_pack_is_now_affordable(client):
    client.db.tables[att.FREE_TABLE] = [{"user_id": 42}]
    client.db.pack = {"credits": 0, "intent": True}
    body = {"subject": "hist", "category": "oliy", "section": "mock"}
    client.db.tables["simplequizzer_users"] = [{"balance": 900000, "language": "uz"}]     # 9,000: mock yes, pack no
    assert client.post("/api/att/job", json=body).status_code == 200                      # the price pays
    client.db.tables["simplequizzer_users"] = [{"balance": 300000, "language": "uz"}]
    assert client.post("/api/att/job", json=body).status_code == 402                      # 3,000 < mock 4,000
    client.db.tables["simplequizzer_users"] = [{"balance": 1000000, "language": "uz"}]
    assert client.post("/api/att/job", json=body).status_code == 200                      # the bot buys the pack


def test_buy_pack(client):
    client.db.buy = {"ok": True, "credits": 5, "balance": 200000}
    r = client.post("/api/att/pack").json()
    assert r == {"ok": True, "credits": 5, "balance_uzs": 2000}
    assert ("att_pack_buy", {"p_user_id": 42, "p_price": 1000000, "p_credits": 5}) in client.calls
    assert "att_pack_app" in client.events


def test_buy_pack_short_keeps_the_choice_and_says_how_much(client):
    client.db.buy = {"ok": False, "reason": "balance", "balance": 300000}
    r = client.post("/api/att/pack").json()
    assert r == {"ok": False, "reason": "balance", "balance_uzs": 3000, "need_uzs": 7000}
    assert ("att_pack_intent", {"p_user_id": 42}) in client.calls


def test_buy_pack_error(client):
    client.db.buy = {"ok": False, "reason": "bad"}
    assert client.post("/api/att/pack").status_code == 503
