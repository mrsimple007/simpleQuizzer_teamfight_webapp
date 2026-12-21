"""⚔️ Duel and group battle rooms kept 24 hours, playable alone (owner, 2026-12-21).

/app_stats showed 15 duel rooms with 1 played and 19 battles with none: a room lived 1 hour,
only in memory (every deploy wiped it), and a game needed both players online at once.

Now (database: simplequizzer_1/migrations/2026-12-26_async_rooms_and_place_alerts.sql):
- a room is saved in battle_rooms_simplequiz and stays open 24 hours; the server loads it
  back after a deploy;
- anyone with the link can play it alone at any time (main.py times and scores each answer,
  the same points as live). The first result of each player counts (live or alone);
- 1v1: when the friend plays first, the creator is told "your turn"; when the second player
  finishes, the other one gets the result in the bot with a "challenge back" button;
- group battle: when the 24 hours end, the creator gets the final board in the bot.

Every call here is best effort: without the tables (migration not run) or with the database
down, rooms work in memory only, as before. Logs carry the error type only, never tokens.
"""
import html
import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, Iterable, List, Optional

import library_api as lib

logger = logging.getLogger(__name__)

ROOM_HOURS = 24
KEEP_DAYS = 3                 # rows are deleted this long after the room closed
BOARD_LINES = 10              # players listed in the group battle board message
ROOMS = "battle_rooms_simplequiz"
RESULTS = "battle_results_simplequiz"
RESULT_FIELDS = "user_id,first_name,correct,total,score,how,finished_at"

TEXTS: Dict[str, Dict[str, str]] = {
    "uz": {
        "your_turn": "⚔️ <b>{name}</b> duelingizni o'ynadi: <b>{c}/{n}</b> · {s} ochko\n«{title}»\n\n"
                     "Endi sizning navbatingiz! Duel {h} soat ochiq.",
        "won": "🏆 <b>Siz yutdingiz!</b>",
        "lost": "😤 <b>{name} yutdi.</b> Qasos olasizmi?",
        "draw": "🤝 <b>Durang!</b>",
        "duel_head": "⚔️ <b>Duel natijasi</b>\n«{title}»\n\n",
        "line": "{name}: <b>{c}/{n}</b> · {s} ochko",
        "board_head": "🏁 <b>Guruh jangi yakunlandi</b>\n«{title}»\n{k} kishi o'ynadi\n\n",
        "more": "… va yana {k} kishi",
        "btn_play": "▶️ O'ynash",
        "btn_results": "📊 Natijalar",
        "btn_back": "⚔️ Qayta chaqirish",
    },
    "ru": {
        "your_turn": "⚔️ <b>{name}</b> сыграл(а) вашу дуэль: <b>{c}/{n}</b> · {s} очк.\n«{title}»\n\n"
                     "Теперь ваш ход! Дуэль открыта {h} ч.",
        "won": "🏆 <b>Вы победили!</b>",
        "lost": "😤 <b>Победил(а) {name}.</b> Возьмёте реванш?",
        "draw": "🤝 <b>Ничья!</b>",
        "duel_head": "⚔️ <b>Итог дуэли</b>\n«{title}»\n\n",
        "line": "{name}: <b>{c}/{n}</b> · {s} очк.",
        "board_head": "🏁 <b>Битва группы завершена</b>\n«{title}»\nСыграли: {k}\n\n",
        "more": "… и ещё {k}",
        "btn_play": "▶️ Играть",
        "btn_results": "📊 Результаты",
        "btn_back": "⚔️ Реванш",
    },
    "en": {
        "your_turn": "⚔️ <b>{name}</b> played your duel: <b>{c}/{n}</b> · {s} pts\n«{title}»\n\n"
                     "Your turn! The duel is open for {h} hours.",
        "won": "🏆 <b>You won!</b>",
        "lost": "😤 <b>{name} won.</b> Want a rematch?",
        "draw": "🤝 <b>It's a draw!</b>",
        "duel_head": "⚔️ <b>Duel result</b>\n«{title}»\n\n",
        "line": "{name}: <b>{c}/{n}</b> · {s} pts",
        "board_head": "🏁 <b>Group battle finished</b>\n«{title}»\n{k} people played\n\n",
        "more": "… and {k} more",
        "btn_play": "▶️ Play",
        "btn_results": "📊 Results",
        "btn_back": "⚔️ Challenge back",
    },
}


def _t(lang: Optional[str]) -> Dict[str, str]:
    return TEXTS.get(lang or "uz") or TEXTS["uz"]


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _esc(s, n: int = 64) -> str:
    return html.escape(str(s or "")[:n])


# ── database ────────────────────────────────────────────────────────────────────

async def save_room(room) -> bool:
    """Insert the new room (24 hours). False when it could not be saved."""
    created = datetime.fromtimestamp(room.created_at, timezone.utc)
    row = {"room_id": room.room_id, "quiz_id": str(room.quiz_id)[:64],
           "title": str(room.quiz_data.get("title") or "")[:200],
           "quiz_data": room.quiz_data, "creator_id": room.creator_id, "mode": room.mode,
           "created_at": created.isoformat(),
           "expires_at": (created + timedelta(hours=ROOM_HOURS)).isoformat()}
    try:
        await lib._run(lambda: lib._sb().table(ROOMS).upsert(row, on_conflict="room_id").execute())
        return True
    except Exception as e:
        logger.warning(f"[ROOMS] save failed: {type(e).__name__}")
        return False


async def load_room(room_id: str) -> Optional[Dict]:
    """The saved room, or None when it is unknown, closed or the database is unreachable."""
    try:
        r = await lib._run(lambda: lib._sb().table(ROOMS)
                           .select("room_id,quiz_id,quiz_data,creator_id,mode,created_at,expires_at")
                           .eq("room_id", room_id).gt("expires_at", _now().isoformat())
                           .limit(1).execute())
    except Exception as e:
        logger.warning(f"[ROOMS] load failed: {type(e).__name__}")
        return None
    return r.data[0] if r.data else None


async def load_closed(room_id: str) -> Optional[Dict]:
    """A room whose 24 hours ended (kept KEEP_DAYS more): title and mode only, for the
    read-only results page. None when unknown or the database is unreachable."""
    try:
        r = await lib._run(lambda: lib._sb().table(ROOMS).select("room_id,quiz_id,title,mode")
                           .eq("room_id", room_id).lte("expires_at", _now().isoformat())
                           .limit(1).execute())
    except Exception as e:
        logger.warning(f"[ROOMS] closed load failed: {type(e).__name__}")
        return None
    return r.data[0] if r.data else None


async def load_results(room_id: str) -> List[Dict]:
    try:
        r = await lib._run(lambda: lib._sb().table(RESULTS).select(RESULT_FIELDS)
                           .eq("room_id", room_id).limit(500).execute())
        return list(r.data or [])
    except Exception as e:
        logger.warning(f"[ROOMS] results load failed: {type(e).__name__}")
        return []


async def save_result(room_id: str, res: Dict) -> bool:
    """Store one player's result. True when it is new; False when they already had one
    (or the database is down: the result is then kept in memory only)."""
    row = {"room_id": room_id, **{k: res[k] for k in ("user_id", "first_name", "correct", "total", "score", "how")}}
    try:
        r = await lib._run(lambda: lib._sb().table(RESULTS)
                           .upsert(row, on_conflict="room_id,user_id", ignore_duplicates=True).execute())
        return bool(r.data)
    except Exception as e:
        logger.warning(f"[ROOMS] result save failed: {type(e).__name__}")
        return False


async def closed_rooms(limit: int = 50) -> List[Dict]:
    """Rooms whose 24 hours ended and that were not handled yet."""
    try:
        r = await lib._run(lambda: lib._sb().table(ROOMS).select("room_id,quiz_id,title,creator_id,mode")
                           .lt("expires_at", _now().isoformat()).is_("board_sent_at", "null")
                           .limit(limit).execute())
        return list(r.data or [])
    except Exception as e:
        logger.warning(f"[ROOMS] closed rooms failed: {type(e).__name__}")
        return []


async def claim_closed(room_id: str) -> bool:
    """Mark the room handled; True for exactly one caller (safe with several servers)."""
    try:
        r = await lib._run(lambda: lib._sb().table(ROOMS).update({"board_sent_at": _now().isoformat()})
                           .eq("room_id", room_id).is_("board_sent_at", "null").execute())
        return bool(r.data)
    except Exception as e:
        logger.warning(f"[ROOMS] claim failed: {type(e).__name__}")
        return False


async def delete_old() -> None:
    cut = (_now() - timedelta(days=KEEP_DAYS)).isoformat()
    try:
        await lib._run(lambda: lib._sb().table(ROOMS).delete().lt("expires_at", cut).execute())
    except Exception as e:
        logger.warning(f"[ROOMS] cleanup failed: {type(e).__name__}")


# ── results ─────────────────────────────────────────────────────────────────────

def ranked(results: Iterable[Dict]) -> List[Dict]:
    """Best first: points, then right answers, then who finished first."""
    return sorted(results, key=lambda r: (-int(r.get("score") or 0), -int(r.get("correct") or 0),
                                          str(r.get("finished_at") or "")))


def public(results: Iterable[Dict]) -> List[Dict]:
    """What the room page shows: first name, right answers, points, how."""
    return [{"user_id": int(r["user_id"]), "first_name": str(r.get("first_name") or "")[:64],
             "correct": int(r.get("correct") or 0), "total": int(r.get("total") or 0),
             "score": int(r.get("score") or 0), "how": r.get("how") or "solo"} for r in ranked(results)]


def can_play_alone(mode: str, creator_id: Optional[int], user_id: int, results: Dict[int, Dict]) -> bool:
    """Once per player. A duel takes the creator and one friend (the first to finish)."""
    if user_id in results:
        return False
    if mode != "duel" or user_id == creator_id:
        return True
    return not any(uid != creator_id for uid in results)


def duel_message(lang: str, title: str, me_id: int, results: List[Dict]) -> str:
    t = _t(lang)
    rows = ranked(results)[:2]
    lines = [t["line"].format(name=_esc(r["first_name"], 32), c=r["correct"], n=r["total"], s=r["score"])
             for r in rows]
    if len(rows) < 2 or rows[0]["score"] == rows[1]["score"]:
        verdict = t["draw"]
    elif int(rows[0]["user_id"]) == me_id:
        verdict = t["won"]
    else:
        verdict = t["lost"].format(name=_esc(rows[0]["first_name"], 32))
    return t["duel_head"].format(title=_esc(title, 80)) + "\n".join(lines) + "\n\n" + verdict


def your_turn_message(lang: str, title: str, friend: Dict) -> str:
    return _t(lang)["your_turn"].format(name=_esc(friend["first_name"], 32), c=friend["correct"],
                                        n=friend["total"], s=friend["score"], title=_esc(title, 80), h=ROOM_HOURS)


def board_message(lang: str, title: str, results: List[Dict]) -> str:
    t = _t(lang)
    rows = ranked(results)
    medals = ["🥇", "🥈", "🥉"]
    lines = [f"{medals[i] if i < 3 else f'{i + 1}.'} "
             + t["line"].format(name=_esc(r["first_name"], 32), c=r["correct"], n=r["total"], s=r["score"])
             for i, r in enumerate(rows[:BOARD_LINES])]
    if len(rows) > BOARD_LINES:
        lines.append(t["more"].format(k=len(rows) - BOARD_LINES))
    return t["board_head"].format(title=_esc(title, 80), k=len(rows)) + "\n".join(lines)


# ── bot messages ────────────────────────────────────────────────────────────────

_bot_names: Dict[str, str] = {}


async def _bot_name(client, token: str) -> str:
    if token not in _bot_names:
        try:
            r = await client.get(f"https://api.telegram.org/bot{token}/getMe")
            _bot_names[token] = (r.json().get("result") or {}).get("username") or ""
        except Exception:
            return ""
    return _bot_names[token]


def _markup(lang: str, room_url: str, quiz_id: Optional[str], play: bool, back: bool) -> Dict:
    t = _t(lang)
    rows = [[{"text": t["btn_play" if play else "btn_results"], "web_app": {"url": room_url}}]]
    if back and quiz_id and len(f"create_1v1_{quiz_id}") <= 64:
        rows.append([{"text": t["btn_back"], "callback_data": f"create_1v1_{quiz_id}"}])
    return {"inline_keyboard": rows}


async def send(tokens: List[str], chat_id: int, make_text, room_id: str, public_url: str,
               quiz_id: Optional[str] = None, play: bool = False, back: bool = False) -> bool:
    """Message one user in their language through the first bot that can reach them.
    make_text(lang) builds the text. Never raises."""
    import httpx
    from game2_api import user_lang
    try:
        lang = await user_lang(chat_id)
        text = make_text(lang)
        async with httpx.AsyncClient(timeout=8) as client:
            for token in [t for t in dict.fromkeys(tokens) if t]:
                url = f"{public_url}?room={room_id}"
                name = await _bot_name(client, token)
                if name:
                    url += f"&bot={name}"
                r = await client.post(f"https://api.telegram.org/bot{token}/sendMessage", json={
                    "chat_id": chat_id, "text": text, "parse_mode": "HTML",
                    "reply_markup": _markup(lang, url, quiz_id, play, back)})
                if r.status_code == 200:
                    return True
                if r.status_code not in (400, 403):         # 400/403: this bot can't reach them, try the next
                    return False
    except Exception as e:
        logger.warning(f"[ROOMS] message failed: {type(e).__name__}")
    return False
