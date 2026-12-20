from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Header, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from typing import Dict, List, Set, Optional
from pydantic import BaseModel
from collections import defaultdict
from dataclasses import dataclass, field
from urllib.parse import parse_qsl
import asyncio
import hashlib
import hmac
import json
import uuid
import os
import logging
import time
from datetime import datetime, timezone

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/")
async def serve_index():
    return FileResponse("index.html")

@app.get("/index.html")
async def serve_index_html():
    return FileResponse("index.html")

# Mini App (library, player, create): a built React app in app_dist/ (source in web/).
APP_DIST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app_dist")
if os.path.isdir(APP_DIST):
    app.mount("/app/assets", StaticFiles(directory=os.path.join(APP_DIST, "assets")), name="app-assets")

@app.get("/app")
@app.get("/app/")
async def serve_mini_app():
    # Always the newest index.html: it names the hashed asset files of the current build.
    return FileResponse(os.path.join(APP_DIST, "index.html"), headers={"Cache-Control": "no-cache"})

# ==================== AUTH CONFIG ====================
# Env TELEGRAM_BOT_TOKENS: comma-separated tokens of every bot that opens this Mini App.
# They are used only to check Telegram's initData signature, never logged or sent anywhere.
SIGNER_LIST = [s.strip() for s in os.getenv("TELEGRAM_BOT_TOKENS", "").split(",") if s.strip()]
# Local development only: trust the user object sent by the client without a signature.
ALLOW_UNVERIFIED = os.getenv("ALLOW_UNVERIFIED_INIT_DATA", "") == "1"
# Env MULTIPLAYER_API_SECRET: when set, POST /api/create-room requires the same value in X-Api-Secret.
CREATE_ROOM_AUTH = os.getenv("MULTIPLAYER_API_SECRET", "")
INIT_DATA_MAX_AGE = 24 * 3600

PUBLIC_URL = os.getenv("PUBLIC_URL", "https://simplequizzerteamfightwebapp-production.up.railway.app")

MAX_TEAMS = 6
MAX_TEAM_NAME = 20
MAX_QUESTIONS = 500
MAX_ROOMS = 2000

if not SIGNER_LIST and not ALLOW_UNVERIFIED:
    logger.error("TELEGRAM_BOT_TOKENS is not set: players cannot be verified, so nobody can join rooms.")
if ALLOW_UNVERIFIED:
    logger.warning("ALLOW_UNVERIFIED_INIT_DATA=1: user identity is NOT verified. Never use this in production.")


def verify_init_data(init_data: str) -> Optional[dict]:
    """Validate Telegram WebApp initData
    (https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app).
    Returns the user dict if the hash matches one of the configured bots and auth_date is fresh."""
    if not init_data or len(init_data) > 4096:
        return None
    try:
        pairs = dict(parse_qsl(init_data, keep_blank_values=True, strict_parsing=True))
    except ValueError:
        return None
    received_hash = pairs.pop("hash", None)
    if not received_hash:
        return None
    check_string = "\n".join(f"{k}={pairs[k]}" for k in sorted(pairs))
    valid = False
    signer = ""
    for bot_tok in SIGNER_LIST:
        derived = hmac.new(b"WebAppData", bot_tok.encode(), hashlib.sha256).digest()
        expected = hmac.new(derived, check_string.encode(), hashlib.sha256).hexdigest()
        if hmac.compare_digest(expected, received_hash):
            valid = True
            signer = bot_tok
            break
    if not valid:
        logger.warning(f"[AUTH] initData hash matches none of {len(SIGNER_LIST)} configured bot token(s); "
                       "add the opening bot's token to TELEGRAM_BOT_TOKENS")
        return None
    try:
        auth_date = int(pairs.get("auth_date", "0"))
    except ValueError:
        return None
    if time.time() - auth_date > INIT_DATA_MAX_AGE:
        logger.warning("[AUTH] initData expired (older than INIT_DATA_MAX_AGE)")
        return None
    try:
        user = json.loads(pairs.get("user", ""))
    except ValueError:
        return None
    if not isinstance(user, dict) or not isinstance(user.get("id"), int):
        return None
    user["_bot_token"] = signer      # server-side only: the Mini App sends uploads with this bot
    return user


def identify(data: dict) -> Optional[dict]:
    """Return {'id','first_name','username'} for an auth message, or None."""
    user = verify_init_data(data.get("init_data") or "")
    if user is None and data.get("app_token"):
        # Opened from the bot's reply-keyboard button: no initData, a signed token instead
        # (library_api.verify_app_token). The name is the one the app passed along.
        from library_api import verify_app_token
        user = verify_app_token(str(data["app_token"]), SIGNER_LIST)
        if user is not None:
            user["first_name"] = str(data.get("app_name") or "")[:64]
    if user is None and ALLOW_UNVERIFIED:
        dev = data.get("dev_user") or {}
        if isinstance(dev, dict) and isinstance(dev.get("id"), int):
            user = dev
    if user is None:
        return None
    return {
        "id": user["id"],
        "first_name": str(user.get("first_name") or "Player")[:64],
        "username": str(user.get("username") or "")[:64],
    }

# ==================== LIBRARY API (Mini App) ====================
import library_api  # noqa: E402  (needs verify_init_data defined above)
api_user = library_api.make_auth(verify_init_data, SIGNER_LIST, ALLOW_UNVERIFIED)
app.include_router(library_api.build_router(api_user))
import avtotest_api  # noqa: E402
app.include_router(avtotest_api.build_router(api_user, SIGNER_LIST))
import profile_api  # noqa: E402
app.include_router(profile_api.build_router(api_user))
import game_api  # noqa: E402  (🎮 XP, ⭐, 🎁, 🏅: off with GAME_ENABLED=0)
app.include_router(game_api.build_router(api_user))
import game2_api  # noqa: E402  (🏛 OTM rating, Kunlik 10: off with GAME_PHASE2=0)
app.include_router(game2_api.build_router(api_user))

# ==================== TEAM TEMPLATES ===================
TEAM_TEMPLATES = [
    {"color": "#FF6B6B", "emoji": "🔴", "name": "Red"},
    {"color": "#4ECDC4", "emoji": "🔵", "name": "Blue"},
    {"color": "#FFE66D", "emoji": "🟡", "name": "Yellow"},
    {"color": "#A29BFE", "emoji": "🟣", "name": "Purple"},
    {"color": "#55EFC4", "emoji": "🟢", "name": "Green"},
    {"color": "#FD79A8", "emoji": "🩷", "name": "Pink"},
    {"color": "#FFFFFF", "emoji": "⚪️", "name": "White"},
    {"color": "#030303", "emoji": "⚫️", "name": "Black"},
]

# ==================== PERSISTENCE ====================
ROOMS_FILE = "/tmp/rooms_state.json"
ROOM_TTL_SECONDS = 3600  # rooms expire after 1 hour

def save_rooms_to_disk():
    try:
        data = {}
        now = datetime.now(timezone.utc).timestamp()
        for room_id, room in rooms.items():
            if now - room.created_at > ROOM_TTL_SECONDS:
                continue
            if room.state == "finished":
                continue
            data[room_id] = {
                "room_id": room.room_id,
                "quiz_id": room.quiz_id,
                "quiz_data": room.quiz_data,
                "creator_id": room.creator_id,
                "state": "lobby",
                "created_at": room.created_at,
                "next_team_idx": room.next_team_idx,
                "mode": room.mode,
                "teams": {
                    tid: {
                        "team_id": t.team_id,
                        "name": t.name,
                        "color": t.color,
                        "emoji": t.emoji,
                    }
                    for tid, t in room.teams.items()
                },
            }
        with open(ROOMS_FILE, "w") as f:
            json.dump(data, f)
    except Exception as e:
        logger.error(f"Failed to save rooms to disk: {e}")


def load_rooms_from_disk():
    try:
        if not os.path.exists(ROOMS_FILE):
            return
        with open(ROOMS_FILE, "r") as f:
            data = json.load(f)
        now = datetime.now(timezone.utc).timestamp()
        for room_id, rd in data.items():
            if now - rd.get("created_at", 0) > ROOM_TTL_SECONDS:
                continue
            room = Room(
                room_id=rd["room_id"],
                quiz_id=rd["quiz_id"],
                quiz_data=rd["quiz_data"],
                creator_id=rd.get("creator_id"),
                state="lobby",
                created_at=rd.get("created_at", now),
                next_team_idx=rd.get("next_team_idx", 3),
                mode=rd.get("mode") if rd.get("mode") in ROOM_MODES else "team",
            )
            for tid, td in rd.get("teams", {}).items():
                room.teams[tid] = Team(
                    team_id=td["team_id"],
                    name=td["name"],
                    color=td["color"],
                    emoji=td["emoji"],
                )
            rooms[room_id] = room
        logger.info(f"Loaded {len(rooms)} rooms from disk")
    except Exception as e:
        logger.error(f"Failed to load rooms from disk: {e}")


# ==================== DATACLASSES ====================
@dataclass
class Player:
    user_id: int
    username: str
    first_name: str
    team: str
    score: int = 0
    answered_questions: Set[int] = field(default_factory=set)

@dataclass
class Team:
    team_id: str
    name: str
    color: str
    emoji: str

@dataclass
class Room:
    room_id: str
    quiz_id: str
    quiz_data: dict
    creator_id: Optional[int] = None
    players: Dict[int, Player] = field(default_factory=dict)
    teams: Dict[str, Team] = field(default_factory=dict)
    state: str = "lobby"
    current_question_idx: int = -1
    question_start_time: Optional[float] = None
    answers_open: bool = False
    created_at: float = field(default_factory=lambda: datetime.now(timezone.utc).timestamp())
    next_team_idx: int = 3
    mode: str = "team"          # "team": pick a team; "duel": 1v1, sides given by the server

    def add_default_teams(self):
        if self.mode == "duel":                     # ⚔️ two sides: the creator (blue) and the friend (red)
            for tid, i in (("team_0", 1), ("team_1", 0)):
                t = TEAM_TEMPLATES[i]
                self.teams[tid] = Team(team_id=tid, name=t["name"], color=t["color"], emoji=t["emoji"])
            return
        for i in range(3):
            t = TEAM_TEMPLATES[i]
            tid = f"team_{i}"
            self.teams[tid] = Team(team_id=tid, name=t["name"], color=t["color"], emoji=t["emoji"])

    def duel_side(self, user_id: int) -> Optional[str]:
        """A duel's side for this user: the creator's side, the friend's side, or None (full)."""
        if user_id == self.creator_id:
            return "team_0"
        mine = self.players.get(user_id)
        if mine:
            return mine.team
        taken = any(p.team == "team_1" for p in self.players.values() if p.user_id != self.creator_id)
        return None if taken else "team_1"

    def add_team(self, custom_name: Optional[str] = None) -> Optional[Team]:
        if self.mode == "duel" or len(self.teams) >= MAX_TEAMS:
            return None
        used_colors = {team.color for team in self.teams.values()}
        chosen = None
        for i in range(self.next_team_idx, self.next_team_idx + len(TEAM_TEMPLATES)):
            candidate = TEAM_TEMPLATES[i % len(TEAM_TEMPLATES)]
            if candidate["color"] not in used_colors:
                chosen = candidate
                break
        if not chosen:
            return None
        self.next_team_idx += 1
        tid = f"team_{len(self.teams)}"
        name = custom_name.strip()[:MAX_TEAM_NAME] if isinstance(custom_name, str) else ""
        new_team = Team(team_id=tid, name=name or chosen["name"], color=chosen["color"], emoji=chosen["emoji"])
        self.teams[tid] = new_team
        return new_team

    def teams_as_dict(self) -> dict:
        result = {}
        for tid, team in self.teams.items():
            result[tid] = {
                "team_id": tid,
                "name": team.name,
                "color": team.color,
                "emoji": team.emoji,
                "players": [
                    {
                        "user_id": p.user_id,
                        "username": p.username,
                        "first_name": p.first_name,
                        "score": p.score,
                    }
                    for p in self.players.values() if p.team == tid
                ],
            }
        return result

# ==================== GLOBAL STATE ====================
rooms: Dict[str, Room] = {}
connections: Dict[str, List[WebSocket]] = defaultdict(list)
# websocket -> verified user id (set only after a successful "auth" message)
socket_users: Dict[WebSocket, int] = {}

# ==================== STARTUP ====================
@app.on_event("startup")
async def startup_event():
    load_rooms_from_disk()
    asyncio.create_task(cleanup_expired_rooms())

async def cleanup_expired_rooms():
    while True:
        await asyncio.sleep(300)
        now = datetime.now(timezone.utc).timestamp()
        expired = [
            rid for rid, room in rooms.items()
            if now - room.created_at > ROOM_TTL_SECONDS or room.state == "finished"
        ]
        for rid in expired:
            rooms.pop(rid, None)
            connections.pop(rid, None)
        if expired:
            logger.info(f"Cleaned up {len(expired)} expired rooms")
        save_rooms_to_disk()

# ==================== REST ENDPOINTS ====================

ROOM_MODES = ("team", "duel")


def room_event(room: "Room", what: str) -> None:
    """Count for /app_stats: duel_<what> or battle_<what> (no ids). Never raises."""
    try:
        game_api.event(f"{'duel' if room.mode == 'duel' else 'battle'}_{what}")
    except Exception as e:
        logger.warning(f"room_event failed: {type(e).__name__}")


class CreateRoomRequest(BaseModel):
    quiz_id: str
    quiz_data: dict
    creator_id: int
    mode: str = "team"

@app.post("/api/create-room")
async def create_room(request: CreateRoomRequest,
                      api_auth: Optional[str] = Header(default=None, alias="X-Api-Secret")):
    if CREATE_ROOM_AUTH and not hmac.compare_digest(api_auth or "", CREATE_ROOM_AUTH):
        raise HTTPException(status_code=401, detail="Unauthorized")
    questions = request.quiz_data.get("questions")
    if not isinstance(questions, list) or not questions or len(questions) > MAX_QUESTIONS:
        raise HTTPException(status_code=400, detail="Invalid quiz")
    if len(rooms) >= MAX_ROOMS:
        raise HTTPException(status_code=503, detail="Too many active rooms")

    room_id = str(uuid.uuid4())[:8]
    room = Room(room_id=room_id, quiz_id=request.quiz_id, quiz_data=request.quiz_data,
                creator_id=request.creator_id, mode=request.mode if request.mode in ROOM_MODES else "team")
    room.add_default_teams()
    rooms[room_id] = room
    save_rooms_to_disk()
    room_event(room, "room_bot")

    return {"room_id": room_id, "web_app_url": f"{PUBLIC_URL}?room={room_id}"}


class AppBattleRequest(BaseModel):
    quiz_id: str
    mode: str = "team"          # "duel": the mini app's ⚔️ buttons


@app.post("/api/battle")
async def create_battle_from_app(body: AppBattleRequest, user: dict = Depends(api_user)):
    """Mini App "Guruh testi": a room for one of the user's quizzes, created by that user."""
    row = await library_api.load_quiz(body.quiz_id)
    questions = [q for q in library_api.questions_of(row) if library_api.playable(q)][:MAX_QUESTIONS]
    if not questions:
        raise HTTPException(status_code=400, detail="This quiz has no playable questions")
    if len(rooms) >= MAX_ROOMS:
        raise HTTPException(status_code=503, detail="Too many active rooms")
    quiz_data = dict(row.get("quiz_data") or {})
    quiz_data.update(questions=questions, title=library_api.title_of(row),
                     quiz_time=int(row.get("quiz_time") or quiz_data.get("quiz_time") or 30))
    room_id = str(uuid.uuid4())[:8]
    room = Room(room_id=room_id, quiz_id=body.quiz_id, quiz_data=quiz_data, creator_id=int(user["id"]),
                mode=body.mode if body.mode in ROOM_MODES else "team")
    room.add_default_teams()
    rooms[room_id] = room
    save_rooms_to_disk()
    room_event(room, "room_app")
    return {"room_id": room_id}


@app.get("/api/room/{room_id}")
async def get_room(room_id: str):
    if room_id not in rooms:
        return {"error": "Room not found"}
    room = rooms[room_id]
    return {
        "room_id": room.room_id,
        "quiz_id": room.quiz_id,
        "quiz_title": room.quiz_data.get("title", "Quiz"),
        "state": room.state,
        "mode": room.mode,
        "teams": room.teams_as_dict(),
        "total_questions": len(room.quiz_data.get("questions", [])),
        "quiz_time": room.quiz_data.get("quiz_time", 30),
    }

# ==================== WEBSOCKET ====================

def _error(code: str, message: str) -> dict:
    return {"type": "error", "code": code, "message": message}


@app.websocket("/ws/{room_id}")
async def websocket_endpoint(websocket: WebSocket, room_id: str):
    await websocket.accept()

    if room_id not in rooms:
        await websocket.send_json(_error("room_not_found", "Room not found"))
        await websocket.close()
        return

    connections[room_id].append(websocket)
    user_id: Optional[int] = None
    profile: Optional[dict] = None

    try:
        room = rooms[room_id]
        await websocket.send_json({
            "type": "room_state",
            "teams": room.teams_as_dict(),
            "state": room.state,
            "mode": room.mode,
            "quiz_time": room.quiz_data.get("quiz_time", 30),
            "total_questions": len(room.quiz_data.get("questions", [])),
        })

        async for raw in websocket.iter_text():
            try:
                data = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(data, dict):
                continue
            msg_type = data.get("type")
            room = rooms.get(room_id)
            if room is None:
                break

            # ----- AUTH (must come first) -----
            if msg_type == "auth":
                profile = identify(data)
                if profile is None:
                    await websocket.send_json({"type": "auth_error"})
                    continue
                user_id = profile["id"]
                socket_users[websocket] = user_id
                await websocket.send_json({
                    "type": "auth_ok",
                    "user_id": user_id,
                    "is_owner": room.creator_id is not None and user_id == room.creator_id,
                })
                continue

            if user_id is None:
                await websocket.send_json(_error("not_authenticated", "Open this room from Telegram"))
                continue

            # ----- ADD TEAM -----
            if msg_type == "add_team":
                if room.state != "lobby":
                    continue
                new_team = room.add_team(custom_name=data.get("custom_name"))
                if new_team:
                    save_rooms_to_disk()
                    await broadcast(room_id, {
                        "type": "teams_updated",
                        "teams": room.teams_as_dict(),
                    })
                else:
                    await websocket.send_json(_error("max_teams", f"Maximum {MAX_TEAMS} teams reached"))

            # ----- JOIN / SWITCH TEAM -----
            elif msg_type == "join":
                if room.state != "lobby":
                    continue
                team = data.get("team")
                if room.mode == "duel":             # no picking: the server gives the side
                    team = room.duel_side(user_id)
                    if team is None:
                        await websocket.send_json(_error("duel_full", "This duel already has two players"))
                        continue
                elif team not in room.teams:
                    team = next(iter(room.teams))

                if user_id not in room.players:
                    room.players[user_id] = Player(
                        user_id=user_id,
                        username=profile["username"],
                        first_name=profile["first_name"],
                        team=team,
                    )
                else:
                    room.players[user_id].team = team

                await broadcast(room_id, {
                    "type": "player_joined",
                    "teams": room.teams_as_dict(),
                })

            # ----- START GAME (room creator only) -----
            elif msg_type == "start_game":
                if user_id != room.creator_id:
                    await websocket.send_json(_error("not_owner", "Only the room creator can start the battle"))
                    continue
                if room.state != "lobby":
                    continue
                teams_with_players = sum(
                    1 for tid in room.teams
                    if any(p.team == tid for p in room.players.values())
                )
                if len(room.players) < 2 or teams_with_players < 2:
                    await websocket.send_json(_error("need_players", "Need at least 2 players on different teams"))
                    continue

                room.state = "countdown"
                asyncio.create_task(run_quiz(room_id))

            # ----- ANSWER -----
            elif msg_type == "answer":
                player = room.players.get(user_id)
                if not player or room.state != "playing":
                    continue

                question_idx = data.get("question_idx")
                answer_idx = data.get("answer")
                # Only the question on screen now, and only until the server reveals the answer.
                # (Late answers used to be accepted after the correct option was revealed.)
                if not room.answers_open or question_idx != room.current_question_idx:
                    continue
                quiz_time = room.quiz_data.get("quiz_time", 30)
                time_elapsed = datetime.now(timezone.utc).timestamp() - room.question_start_time
                if question_idx in player.answered_questions:
                    continue

                question = room.quiz_data["questions"][question_idx]
                options = question.get("options", [])
                if not isinstance(answer_idx, int) or isinstance(answer_idx, bool) \
                        or not 0 <= answer_idx < len(options):
                    continue
                player.answered_questions.add(question_idx)

                correct_answer = question.get("correct_answer")
                if isinstance(correct_answer, int):
                    is_correct = answer_idx == correct_answer
                else:
                    is_correct = options[answer_idx] == correct_answer

                if is_correct:
                    time_ratio = max(0.0, 1.0 - (time_elapsed / max(quiz_time, 1)))
                    points = int(500 + (500 * time_ratio))
                    player.score += points

                    await broadcast(room_id, {
                        "type": "answer_submitted",
                        "user_id": user_id,
                        "first_name": player.first_name,
                        "team": player.team,
                        "is_correct": True,
                        "points": points,
                        "new_score": player.score,
                    })
                else:
                    await broadcast(room_id, {
                        "type": "answer_submitted",
                        "user_id": user_id,
                        "first_name": player.first_name,
                        "team": player.team,
                        "is_correct": False,
                        "points": 0,
                    })

    except WebSocketDisconnect:
        pass
    finally:
        socket_users.pop(websocket, None)
        if websocket in connections.get(room_id, []):
            connections[room_id].remove(websocket)
        room = rooms.get(room_id)
        # Remove the player only in the lobby, and only if they have no other open tab.
        if user_id is not None and room and room.state == "lobby" and user_id in room.players:
            still_here = any(socket_users.get(ws) == user_id for ws in connections.get(room_id, []))
            if not still_here:
                del room.players[user_id]
                await broadcast(room_id, {
                    "type": "player_left",
                    "user_id": user_id,
                    "teams": room.teams_as_dict(),
                })

# ==================== HELPERS ====================

async def broadcast(room_id: str, message: dict):
    for ws in list(connections.get(room_id, [])):
        try:
            await ws.send_json(message)
        except Exception:
            pass

async def run_quiz(room_id: str):
    for i in range(3, 0, -1):
        await broadcast(room_id, {"type": "countdown", "seconds": i})
        await asyncio.sleep(1)

    room = rooms.get(room_id)
    if room is None:
        return
    room.state = "playing"
    room_event(room, "started")
    questions = room.quiz_data.get("questions", [])
    quiz_time = room.quiz_data.get("quiz_time", 30)

    for idx, question in enumerate(questions):
        if room_id not in rooms:
            return
        room = rooms[room_id]
        if room.state != "playing":
            return

        room.current_question_idx = idx
        room.question_start_time = datetime.now(timezone.utc).timestamp()
        room.answers_open = True

        # Determine correct_idx for broadcasting at question end
        correct_answer = question.get("correct_answer")
        correct_idx = -1
        if isinstance(correct_answer, int):
            correct_idx = correct_answer
        else:
            opts = question.get("options", [])
            for i, opt in enumerate(opts):
                if opt == correct_answer:
                    correct_idx = i
                    break

        await broadcast(room_id, {
            "type": "question",
            "question_idx": idx,
            "question_text": question["question"],
            "options": question["options"],
            "time_limit": quiz_time,
            "total_questions": len(questions),
        })

        # Wait for the question time
        await asyncio.sleep(quiz_time)
        room.answers_open = False

        # Broadcast question_ended so clients can reveal correct answer
        await broadcast(room_id, {
            "type": "question_ended",
            "question_idx": idx,
            "correct_idx": correct_idx,
        })

        if idx < len(questions) - 1:
            await asyncio.sleep(2)

    await finish_quiz(room_id)


async def finish_quiz(room_id: str):
    if room_id not in rooms:
        return
    room = rooms[room_id]
    room.state = "finished"
    if len(room.players) >= 2:
        room_event(room, "played")

    team_scores = {tid: 0 for tid in room.teams}
    for player in room.players.values():
        if player.team in team_scores:
            team_scores[player.team] += player.score

    winner_team = max(team_scores, key=team_scores.get) if team_scores else None
    if winner_team and list(team_scores.values()).count(team_scores[winner_team]) > 1:
        winner_team = None                          # a tie at the top: a draw, not the first team
    sorted_players = sorted(room.players.values(), key=lambda p: p.score, reverse=True)

    await broadcast(room_id, {
        "type": "quiz_finished",
        "team_scores": team_scores,
        "teams": room.teams_as_dict(),
        "leaderboard": [
            {
                "user_id": p.user_id,
                "first_name": p.first_name,
                "team": p.team,
                "score": p.score,
            }
            for p in sorted_players
        ],
        "winner_team": winner_team,
    })

    # Clean up finished room after a delay
    await asyncio.sleep(300)
    rooms.pop(room_id, None)
    connections.pop(room_id, None)
    save_rooms_to_disk()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "8080")), workers=1)
