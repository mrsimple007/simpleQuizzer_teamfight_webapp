"""⏳ Rooms open 24 hours and playable alone (main.handle_solo, room_store)."""
import asyncio

import pytest
from fastapi.testclient import TestClient

import game_api
import main
import room_store

QUIZ_ID = "quiz-duel-a"
QUIZ = {"title": "Tarix <b>", "quiz_time": 10, "questions": [
    {"question": "Q1", "options": ["a", "b", "c"], "correct_answer": 1},
    {"question": "Q2", "options": ["x", "y"], "correct_answer": "x"},
]}


@pytest.fixture
def env(monkeypatch):
    """Fake database, bot messages and identity; a clock we move by hand."""
    db = {"rooms": {}, "results": [], "sent": []}
    clock = {"t": 5000.0}

    async def save_result(room_id, res):
        if any(r["room_id"] == room_id and r["user_id"] == res["user_id"] for r in db["results"]):
            return False
        db["results"].append({"room_id": room_id, **res})
        return True

    async def load_room(room_id):
        return db["rooms"].get(room_id)

    async def load_results(room_id):
        return [r for r in db["results"] if r["room_id"] == room_id]

    async def send(tokens, chat_id, make_text, room_id, public_url, quiz_id=None, play=False, back=False):
        db["sent"].append({"to": chat_id, "text": make_text("uz"), "play": play, "back": back, "quiz_id": quiz_id})
        return True

    async def save_room(room):
        return True

    monkeypatch.setattr(room_store, "save_result", save_result)
    monkeypatch.setattr(room_store, "load_room", load_room)
    monkeypatch.setattr(room_store, "load_results", load_results)
    monkeypatch.setattr(room_store, "save_room", save_room)
    monkeypatch.setattr(room_store, "send", send)
    monkeypatch.setattr(game_api, "event", lambda kind, n=1: db.setdefault("events", []).append(kind))
    monkeypatch.setattr(game_api, "_later", lambda fn, what: asyncio.ensure_future(fn()))
    monkeypatch.setattr(main.time, "time", lambda: clock["t"])
    monkeypatch.setattr(main, "identify", lambda data: {"id": data["dev_user"]["id"], "first_name": data["dev_user"]["name"],
                                                        "username": "", "_bot_token": "T"})
    main.rooms.clear(); main.solo_runs.clear(); main.connections.clear()
    yield db, clock
    main.rooms.clear(); main.solo_runs.clear(); main.connections.clear()


def make_room(mode="duel", creator=1, rid="room1"):
    room = main.Room(room_id=rid, quiz_id=QUIZ_ID, quiz_data=dict(QUIZ), creator_id=creator, mode=mode, saved=True)
    room.add_default_teams()
    main.rooms[rid] = room
    return room


def connect(c, uid, name, rid="room1"):
    ws = c.websocket_connect(f"/ws/{rid}")
    ws.__enter__()
    assert ws.receive_json()["type"] == "room_state"
    ws.send_json({"type": "auth", "dev_user": {"id": uid, "name": name}})
    ok = ws.receive_json()
    assert ok["type"] == "auth_ok"
    return ws, ok


def until(ws, kind):
    while True:
        m = ws.receive_json()
        if m["type"] == kind:
            return m


def play(ws, clock, answers, wait=1.0):
    """Answer each question after `wait` seconds; returns the solo_done message."""
    ws.send_json({"type": "solo_start"})
    for a in answers:
        q = until(ws, "solo_question")
        clock["t"] += wait
        ws.send_json({"type": "solo_answer", "question_idx": q["question_idx"], "answer": a})
        until(ws, "solo_reveal")
        ws.send_json({"type": "solo_next"})
    return until(ws, "solo_done")


def test_play_alone_scores_on_the_server_once(env):
    db, clock = env
    make_room(mode="team")
    c = TestClient(main.app)
    ws, ok = connect(c, 2, "Ali")
    assert ok["can_solo"] is True
    ws.send_json({"type": "solo_start"})
    q = until(ws, "solo_question")
    assert q["question_text"] == "Q1" and "correct_answer" not in q and q["time_limit"] == 10
    clock["t"] += 5                                         # half the time: 500 + 250
    ws.send_json({"type": "solo_answer", "question_idx": 0, "answer": 1})
    r = until(ws, "solo_reveal")
    assert r["is_correct"] and r["points"] == 750 and r["correct_idx"] == 1
    ws.send_json({"type": "solo_answer", "question_idx": 0, "answer": 1})   # twice: ignored
    ws.send_json({"type": "solo_next"})
    q = until(ws, "solo_question")
    assert q["question_idx"] == 1 and q["score"] == 750
    ws.send_json({"type": "solo_answer", "question_idx": 1, "answer": 1})   # wrong ("y")
    assert until(ws, "solo_reveal")["points"] == 0
    ws.send_json({"type": "solo_next"})
    done = until(ws, "solo_done")
    assert done["me"]["correct"] == 1 and done["me"]["score"] == 750 and done["me"]["how"] == "solo"
    assert [r["user_id"] for r in db["results"]] == [2]
    ws.send_json({"type": "solo_start"})
    assert until(ws, "error")["code"] == "already_played"
    ws.__exit__(None, None, None)


def test_late_answer_scores_nothing_and_away_question_is_missed(env):
    db, clock = env
    make_room(mode="team")
    c = TestClient(main.app)
    ws, _ = connect(c, 2, "Ali")
    ws.send_json({"type": "solo_start"})
    until(ws, "solo_question")
    clock["t"] += 10 + main.SOLO_GRACE + 0.5
    ws.send_json({"type": "solo_answer", "question_idx": 0, "answer": 1})
    assert until(ws, "solo_reveal")["points"] == 0
    ws.send_json({"type": "solo_next"})
    until(ws, "solo_question")                              # Q2 on screen, then they leave
    ws.__exit__(None, None, None)
    clock["t"] += 600
    ws, ok = connect(c, 2, "Ali")
    assert ok["solo_running"] is True
    ws.send_json({"type": "solo_start"})                    # Q2's time ran out while away
    done = until(ws, "solo_done")
    assert done["me"]["correct"] == 0 and done["me"]["total"] == 2
    ws.__exit__(None, None, None)


def test_duel_friend_first_then_creator_gets_both_messages_right(env):
    db, clock = env
    make_room(mode="duel", creator=1)
    c = TestClient(main.app)
    ws, _ = connect(c, 2, "Ali")
    play(ws, clock, [1, 0])                                 # friend: 2/2
    ws.__exit__(None, None, None)
    assert db["sent"][0]["to"] == 1 and db["sent"][0]["play"] is True
    assert "Ali" in db["sent"][0]["text"] and "navbatingiz" in db["sent"][0]["text"]
    ws, ok = connect(c, 1, "Bek")
    assert ok["can_solo"] is True
    play(ws, clock, [0, 1], wait=2)                         # creator: 0/2
    ws.__exit__(None, None, None)
    last = db["sent"][-1]
    assert last["to"] == 2 and last["back"] is True and last["quiz_id"] == QUIZ_ID
    assert "Siz yutdingiz" in last["text"]
    ws, ok = connect(c, 3, "Third")                         # a third person: the duel is taken
    assert ok["can_solo"] is False
    ws.__exit__(None, None, None)


def test_room_loads_back_after_a_deploy_with_who_played(env):
    db, clock = env
    db["rooms"]["abcd1234"] = {"room_id": "abcd1234", "quiz_id": "q", "quiz_data": QUIZ, "creator_id": 1,
                               "mode": "duel", "created_at": main.datetime.now(main.timezone.utc).isoformat()}
    db["results"].append({"room_id": "abcd1234", "user_id": 1, "first_name": "Bek", "correct": 1, "total": 2,
                          "score": 600, "how": "solo"})
    c = TestClient(main.app)
    d = c.get("/api/room/abcd1234").json()
    assert d["open"] is True and d["mode"] == "duel" and d["results"][0]["first_name"] == "Bek"
    assert d["expires_in"] > 23 * 3600
    assert "abcd1234" in main.rooms and 1 in main.rooms["abcd1234"].results


def test_closed_and_unknown_rooms(env, monkeypatch):
    async def closed(room_id):
        return {"room_id": room_id, "quiz_id": "q", "title": "T", "mode": "team"} if room_id == "dead1234" else None
    monkeypatch.setattr(room_store, "load_closed", closed)
    c = TestClient(main.app)
    d = c.get("/api/room/dead1234").json()
    assert d["open"] is False and d["state"] == "closed"
    assert c.get("/api/room/nope5678").json() == {"error": "Room not found"}


def test_old_room_is_not_open(env):
    room = make_room()
    room.created_at -= main.ROOM_TTL_SECONDS + 1
    assert asyncio.run(main.get_or_load("room1")) is None


def test_live_game_saves_results_but_not_for_someone_playing_alone(env, monkeypatch):
    db, clock = env
    room = make_room(mode="team")
    for uid, score, correct in ((1, 900, 1), (2, 1500, 2), (3, 0, 0)):
        room.players[uid] = main.Player(user_id=uid, username="", first_name=f"P{uid}", team="team_0",
                                        score=score, correct=correct)
    main.solo_runs[("room1", 3)] = main.SoloRun(room_id="room1", user_id=3, first_name="P3")

    async def no_sleep(s):
        return None
    monkeypatch.setattr(main.asyncio, "sleep", no_sleep)
    asyncio.run(main.finish_quiz("room1"))
    assert sorted((r["user_id"], r["how"], r["correct"]) for r in db["results"]) == [(1, "live", 1), (2, "live", 2)]
    assert room.state == "lobby" and not room.players and "room1" in main.rooms


def test_closing_sends_the_board_only_for_group_battles_played_alone(env, monkeypatch):
    db, clock = env
    rows = [{"room_id": "t1", "title": "A", "creator_id": 7, "mode": "team"},
            {"room_id": "t2", "title": "B", "creator_id": 7, "mode": "team"},
            {"room_id": "d1", "title": "C", "creator_id": 7, "mode": "duel"},
            {"room_id": "t3", "title": "D", "creator_id": 7, "mode": "team"}]
    for rid, how in (("t1", "solo"), ("t2", "live"), ("d1", "solo"), ("t3", "solo")):
        db["results"].append({"room_id": rid, "user_id": 5, "first_name": "Zara", "correct": 3, "total": 5,
                              "score": 2000, "how": how})

    async def closed_rooms(limit=50):
        return rows

    async def claim(room_id):
        return room_id != "t3"                              # another server took t3
    monkeypatch.setattr(room_store, "closed_rooms", closed_rooms)
    monkeypatch.setattr(room_store, "claim_closed", claim)
    asyncio.run(main.close_rooms())
    assert len(db["sent"]) == 1 and db["sent"][0]["to"] == 7 and "Zara" in db["sent"][0]["text"]


# ── room_store texts and rules ──

R = [{"user_id": 1, "first_name": "Bek", "correct": 2, "total": 5, "score": 1200, "how": "solo", "finished_at": "2"},
     {"user_id": 2, "first_name": "<Ali>", "correct": 4, "total": 5, "score": 3000, "how": "live", "finished_at": "1"}]


def test_duel_message_winner_loser_draw_and_escaping():
    assert "Siz yutdingiz" in room_store.duel_message("uz", "T", 2, R)
    lost = room_store.duel_message("ru", "T", 1, R)
    assert "&lt;Ali&gt;" in lost and "<Ali>" not in lost and "реванш" in lost
    draw = [dict(R[0], score=5), dict(R[1], score=5)]
    assert "Durang" in room_store.duel_message("uz", "T", 1, draw)
    assert "&lt;b&gt;x" in room_store.duel_message("en", "<b>x", 1, R)


def test_board_message_lists_ten_then_more():
    rows = [dict(R[0], user_id=i, score=i) for i in range(13)]
    text = room_store.board_message("uz", "T", rows)
    assert "13 kishi" in text and "🥇" in text and "yana 3 kishi" in text and text.count("ochko") == 10


def test_can_play_alone_rules():
    assert room_store.can_play_alone("team", 1, 5, {6: {}})
    assert not room_store.can_play_alone("team", 1, 5, {5: {}})
    assert room_store.can_play_alone("duel", 1, 1, {2: {}})          # creator after the friend
    assert room_store.can_play_alone("duel", 1, 2, {1: {}})          # friend after the creator
    assert not room_store.can_play_alone("duel", 1, 3, {2: {}})      # a third person
