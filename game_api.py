"""🎮 Gamification phase 1 API: XP and levels, ⭐ stars, 🎁 daily gift, 🏅 badges,
🧊 streak freeze and the shop. Rules: game.py. Database: bot repo
migrations/2026-12-20_game_phase1.sql. On by default; GAME_ENABLED=0 turns it off.

The user id always comes from verified initData (current_user), never from the body, and
prices come from game.py, never from the app.
"""
import asyncio
import logging
import os
import time
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

import game
import library_api as lib
import profile_api as prof

logger = logging.getLogger(__name__)

APP_OPEN_EVERY = 600          # count an app open at most every 10 min per user
_last_open: Dict[int, float] = {}
_pending = set()


def enabled() -> bool:
    return os.getenv("GAME_ENABLED", "1") != "0"      # on by default; "0" is the kill switch


def phase2() -> bool:
    """Ball, the university rating, "Kunlik 10" and the weekly plan (needs the phase 2
    migration). Only with the game itself on."""
    return enabled() and os.getenv("GAME_PHASE2", "1") != "0"


_premium_cache: Dict[int, tuple] = {}
PREMIUM_TTL = 300


async def is_premium(user_id: int) -> bool:
    """Premium decides the Avtotest ball limit. Cached 5 min; any error counts as free."""
    hit = _premium_cache.get(user_id)
    if hit and hit[0] > time.time():
        return hit[1]
    try:
        r = await lib._run(lambda: lib._sb().table("simplequizzer_users")
                           .select("subscription_end,daily_free_quizzes_used,last_free_quiz_reset")
                           .eq("user_id", str(user_id)).limit(1).execute())
        value = bool(r.data) and bool(lib._free_state(r.data[0])["premium"])
    except Exception as e:
        logger.warning(f"[GAME] premium check failed for {user_id}: {e}")
        value = False
    _premium_cache[user_id] = (time.time() + PREMIUM_TTL, value)
    if len(_premium_cache) > 20000:
        now = time.time()
        for k in [k for k, v in _premium_cache.items() if v[0] <= now]:
            _premium_cache.pop(k, None)
    return value


async def _rpc(name: str, params: Dict) -> Any:
    return (await lib._run(lambda: lib._sb().rpc(name, params).execute())).data


def _later(coro_fn: Callable[[], Any], what: str) -> None:
    """Fire-and-forget write after the reply; failures only log (like bump_activity_later)."""
    async def work():
        try:
            await coro_fn()
        except Exception as e:
            logger.warning(f"[GAME] {what} failed: {e}")
    task = asyncio.ensure_future(work())
    _pending.add(task)
    task.add_done_callback(_pending.discard)


# ── hooks called by library_api ─────────────────────────────────────────────────────

def answer_later(user_id: int, is_correct: bool, avt_quiz_id: Optional[str] = None) -> None:
    """One newly recorded answer: 🔥 streak row always, XP and counters when the game is on,
    and in phase 2 Avtotest ball for a right answer in an Avtotest ticket or exam."""
    if not enabled():
        prof.bump_activity_later(user_id, 1, 1 if is_correct else 0)
        return
    if is_correct and phase2():               # +1 ball for my university, ANS_BALL_CAP a day
        _later(lambda: _rpc("game_award_ball", {"p_user_id": user_id, "p_ball": 1, "p_kind": "ans",
                                                "p_kind_cap": game.ANS_BALL_CAP}), "answer ball")
    if is_correct and avt_quiz_id and phase2():
        async def avt():
            cap = game.avt_cap(await is_premium(user_id))
            await _rpc("game_avt_ball", {"p_user_id": user_id, "p_quiz_id": str(avt_quiz_id),
                                         "p_ball": game.AVT_BALL, "p_cap": cap})
        _later(avt, "avt ball")

    async def work():
        try:
            await _rpc("game_answer", {
                "p_user_id": user_id, "p_answered": 1, "p_correct": 1 if is_correct else 0,
                "p_xp": game.XP_RIGHT if is_correct else 0, "p_xp_cap": game.XP_ANSWER_CAP,
                "p_counters": game.answer_counters(is_correct)})
        except Exception as e:      # migration not run yet: still keep the streak
            logger.warning(f"[GAME] game_answer failed, streak only: {e}")
            await prof._rpc("bump_activity", {"p_user_id": user_id, "p_answered": 1,
                                              "p_correct": 1 if is_correct else 0})
    _later(work, "answer")


def finish_later(user_id: int, correct: int, total: int, exam_passed: bool = False) -> None:
    if not enabled():
        return
    if exam_passed and phase2():
        _later(lambda: _rpc("game_award_ball", {"p_user_id": user_id, "p_ball": game.EXAM_BALL,
                                                "p_kind": "exam", "p_kind_cap": game.EXAM_BALL}), "exam ball")
    _later(lambda: _rpc("game_award", {
        "p_user_id": user_id, "p_xp": game.XP_FINISH, "p_stars": 0, "p_reason": "finish",
        "p_counters": game.finish_counters(correct, total, exam_passed)}), "finish")


def created_later(user_id: int) -> None:
    if not enabled():
        return
    _later(lambda: _rpc("game_award", {
        "p_user_id": user_id, "p_xp": game.XP_CREATE, "p_stars": game.STARS_CREATE, "p_reason": "create",
        "p_cap_key": "created", "p_cap": game.CREATE_CAP, "p_counters": {"created": 1}}), "create")


def mistake_fixed_later(user_id: int) -> None:
    if not enabled():
        return
    if phase2():
        _later(lambda: _rpc("game_award_ball", {"p_user_id": user_id, "p_ball": game.FIX_BALL,
                                                "p_kind": "fix", "p_kind_cap": game.FIX_CAP}), "fix ball")
    _later(lambda: _rpc("game_award", {
        "p_user_id": user_id, "p_xp": 0, "p_stars": 0, "p_reason": "fixed",
        "p_counters": {"fixed": 1}}), "fixed")


# ── counts for the owner's /app_stats (game_events_simplequiz: no user ids) ───────────

SEEN_KINDS = {"rating": "rating_open", "uni_prompt": "uni_prompt_shown",      # what the app may report as opened
              # 🧭 first day: opened straight into Kunlik 10; the "you're in the team" step shown / its button
              "first_visit": "first_visit_go", "first_ball": "first_ball_shown", "first_ball_go": "first_ball_go",
              # opened from a bot button with ?s=daily (the New Year message, reminders): compare with the days before
              "s_daily": "open_s_daily"}
_seen: Dict[str, Any] = {"day": set()}
_event_warned = False


def event(kind: str, n: int = 1) -> None:
    """Fire-and-forget: add n to today's count of kind. Logs one warning per process at most
    (the 2026-12-22_game_stats.sql migration may not be run yet)."""
    async def bump():
        global _event_warned
        try:
            await _rpc("game_event_bump", {"p_kind": kind, "p_n": int(n)})
        except Exception as e:
            if not _event_warned:
                _event_warned = True
                logger.warning(f"[GAME] game_event_bump failed: {type(e).__name__}")
    _later(bump, f"event {kind}")


def seen_once(user_id: int, kind: str) -> bool:
    """True the first time today this user reports kind (kept in memory: a restart may count
    someone twice, which is fine for counts)."""
    day = prof.today_tashkent().isoformat()
    if _seen.get("on") != day:
        _seen["on"], _seen["day"] = day, set()
    key = (user_id, kind)
    if key in _seen["day"] or len(_seen["day"]) > 200000:
        return False
    _seen["day"].add(key)
    return True


_not_first: Dict[int, bool] = {}       # users known not to be on their first visit (never changes back)


async def first_visit(user_id: int) -> bool:
    """🧭 First visit (owner, 2026-12-29): never played "Kunlik 10" and no mini app day before
    today. 51% of new users answered nothing on their first day and 5% of them came back; of
    those who started Kunlik 10, 45%. The app opens Kunlik 10 instead of the library for them.
    Never raises (False). Two small reads, then cached for good once False."""
    if not phase2() or _not_first.get(user_id):
        return False
    try:
        played = await lib._run(lambda: lib._sb().table("daily_answers_simplequiz").select("user_id")
                                .eq("user_id", user_id).limit(1).execute())
        before = played.data or (await lib._run(lambda: lib._sb().table("app_days_simplequiz").select("day")
                                 .eq("user_id", user_id).lt("day", prof.today_tashkent().isoformat())
                                 .limit(1).execute())).data
    except Exception as e:
        logger.warning(f"[GAME] first_visit failed: {type(e).__name__}")
        return False
    if before:
        if len(_not_first) > 50000:
            _not_first.clear()
        _not_first[user_id] = True
        return False
    return True


def app_opened(user_id: int) -> None:
    """Counted from /api/me, at most every APP_OPEN_EVERY seconds per user."""
    if not enabled():
        return
    now = time.time()
    if now - _last_open.get(user_id, 0) < APP_OPEN_EVERY:
        return
    _last_open[user_id] = now
    if len(_last_open) > 20000:
        for k in [k for k, t in _last_open.items() if now - t > APP_OPEN_EVERY]:
            _last_open.pop(k, None)
    _later(lambda: _rpc("app_open", {"p_user_id": user_id}), "app_open")


async def frozen_days(user_id: int) -> List[date]:
    """Days a 🧊 freeze covered, for the 🔥 streak on the profile."""
    if not enabled():
        return []
    try:
        row = await _profile_row(user_id)
    except Exception:
        return []
    return [d for d in (game.parse_date(x) for x in (row.get("frozen_days") or [])) if d]


async def _profile_row(user_id: int) -> Dict:
    r = await lib._run(lambda: lib._sb().table("game_profile_simplequiz").select("*")
                       .eq("user_id", user_id).limit(1).execute())
    return r.data[0] if r.data else {}


# ── routes ──────────────────────────────────────────────────────────────────────────

class BuyBody(BaseModel):
    item: str = Field(max_length=16)


class FrameBody(BaseModel):
    frame: int = Field(ge=0, le=30)


class EmojiBody(BaseModel):
    emoji: int = Field(ge=0, le=30)


def joined_day(created_at) -> Optional[date]:
    """Tashkent day a game profile was made (for 🏅 Asoschi). None if unknown."""
    if not created_at:
        return None
    try:
        dt = datetime.fromisoformat(str(created_at).replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(game.TASHKENT).date()


class SeenBody(BaseModel):
    what: str = Field(max_length=16)


class HiddenBody(BaseModel):
    hidden: bool


async def player_card(r: Dict, score: int) -> Dict:
    """A player's public card from a board row (first name, rank, score; game profile)."""
    other = int(r["user_id"])
    row = await _profile_row(other)
    today = prof.today_tashkent()
    frozen = [d for d in (game.parse_date(x) for x in (row.get("frozen_days") or [])) if d]
    streak = prof.streak_of(await prof._activity_days(other, today), today, frozen)
    held = int(row.get("badges") or 0)
    lvl = game.level_of(int(row.get("xp") or 0))
    return {"first_name": str(r.get("first_name") or "")[:32], "is_me": bool(r.get("is_me")),
            "rank": int(r["rank"]), "correct": score, "level": lvl["level"], "into": lvl["into"],
            "need": lvl["need"], "frame": int(row.get("frame") or 0), "emoji": int(row.get("emoji") or 0),
            **(await places_of(other)),
            "streak": {"current": streak["current"], "best": streak["best"]},
            "badges": game.badge_keys(held), "badges_total": len(game.BADGES)}


def pick_row(rows: List[Dict], pos: int, name: str) -> Dict:
    """The row the app tapped: it must still be at `pos` with the same first name."""
    if not 0 <= pos < len(rows) or str(rows[pos].get("first_name") or "")[:32] != name[:32]:
        raise HTTPException(409, "Rating changed")
    r = rows[pos]
    if r.get("hidden") and not r.get("is_me"):
        raise HTTPException(403, "Hidden profile")
    return r


# ── this week's rating with frames and levels; player cards ─────────────────────────

async def week_board(user_id: int, limit: int) -> List[Dict]:
    """Rows of game_week_board. They carry user_id: never send them to the app as they are."""
    return await _rpc("game_week_board", {"p_user_id": user_id, "p_limit": limit}) or []


# 🥇 top 3 look (owner, 2026-12-21, ADR 0020): live, read once a minute for everyone.
# players: this week's top 3 of the players board. unis: members of the top 3 universities
# with TOP_UNI_MIN_BALL+ ball this week. The avatar shows gold / silver / bronze while it lasts.
TOP_TTL = 60
TOP_UNI_MIN_BALL = 100
_tops: Dict[str, Any] = {"at": 0.0, "players": {}, "unis": {}}


async def top_places() -> Tuple[Dict[int, int], Dict[int, int]]:
    """({user_id: place 1..3}, {user_id: university place 1..3}). Empty parts if unreadable."""
    if time.time() - float(_tops["at"]) < TOP_TTL:
        return _tops["players"], _tops["unis"]
    players: Dict[int, int] = {}
    unis: Dict[int, int] = {}
    try:
        players = {int(r["user_id"]): int(r["rank"]) for r in await week_board(0, 3)
                   if r.get("user_id") is not None and 1 <= int(r["rank"]) <= 3}
    except Exception as e:
        logger.warning(f"[GAME] top players unavailable: {type(e).__name__}")
    if phase2():
        try:
            unis = {int(r["user_id"]): int(r["uni_rank"]) for r in
                    await _rpc("otm_top_members", {"p_min_ball": TOP_UNI_MIN_BALL, "p_top": 3}) or []}
        except Exception as e:
            logger.warning(f"[GAME] top university members unavailable: {type(e).__name__}")
    _tops.update(at=time.time(), players=players, unis=unis)
    return players, unis


async def places_of(user_id: int) -> Dict[str, int]:
    players, unis = await top_places()
    return {"place": players.get(int(user_id), 0), "uni_place": unis.get(int(user_id), 0)}


async def add_uni_places(rows: List[Dict]) -> None:
    """Puts r["uni_place"] (1..3, 0 = none) on board rows that carry user_id."""
    _, unis = await top_places()
    for r in rows:
        if r.get("user_id") is not None:
            r["uni_place"] = unis.get(int(r["user_id"]), 0)


# ▲▼ yesterday's rank on this week's board (game_board_moves). It cannot change during the
# day, so it is fetched once a day per player and kept in memory.
_prev: Dict[str, Any] = {"day": None, "ranks": {}}
_moves_warned = False
PREV_CACHE_MAX = 20000


async def board_moves(rows: List[Dict]) -> Optional[Dict[int, Optional[int]]]:
    """{user_id: yesterday's rank or None (not on the board yesterday)} for the rows.
    None on Monday (the week starts over) or if the function is missing (migration not run)."""
    global _moves_warned
    today = prof.today_tashkent()
    if today.weekday() == 0:
        return None
    if _prev["day"] != today or len(_prev["ranks"]) > PREV_CACHE_MAX:
        _prev["day"], _prev["ranks"] = today, {}
    known: Dict[int, Optional[int]] = _prev["ranks"]
    ids = [int(r["user_id"]) for r in rows if r.get("user_id") is not None]
    missing = [i for i in ids if i not in known][:101]
    if missing:
        try:
            got = await _rpc("game_board_moves", {"p_user_ids": missing}) or []
        except Exception as e:
            if not _moves_warned:
                _moves_warned = True
                logger.warning(f"[GAME] game_board_moves unavailable: {type(e).__name__}")
            return None
        prev = {int(g["user_id"]): int(g["prev_rank"]) for g in got}
        for i in missing:
            known[i] = prev.get(i)
    return {i: known.get(i) for i in ids}


# "+N": ball each player added in about the last 3 hours (owner, 2026-12-21: not "today", which on
# Monday equals the week total; 2026-12-28: ball, as the board is ranked by ball). activity_days has
# days only, so the board's own numbers are kept: a snapshot of {user_id: week's ball} every 10 minutes, in memory (one
# process). The gain is measured against the oldest snapshot of the same week that is at most
# about 3 hours old, once it is at least an hour old; after a restart chips come back in an hour.
RECENT_WINDOW = 3 * 3600
RECENT_MIN_AGE = 3600
SNAP_EVERY = 600
_snaps: List[Tuple[float, str, Dict[int, int]]] = []


def board_recent(rows: List[Dict], now: Optional[float] = None) -> Dict[int, int]:
    """{user_id: ball gained in the last ~3 hours} for rows on both boards; > 0 only."""
    now = time.time() if now is None else now
    today = prof.today_tashkent()
    week = (today - timedelta(days=today.weekday())).isoformat()
    cur = {int(r["user_id"]): int(r.get("ball") if r.get("ball") is not None else r.get("correct") or 0)
           for r in rows if r.get("user_id") is not None}
    while _snaps and (now - _snaps[0][0] > RECENT_WINDOW + SNAP_EVERY or _snaps[0][1] != week):
        _snaps.pop(0)
    if not _snaps or now - _snaps[-1][0] >= SNAP_EVERY:
        _snaps.append((now, week, dict(cur)))
    else:                                   # players first seen in this 10 minutes join the last snapshot
        for uid, c in cur.items():
            _snaps[-1][2].setdefault(uid, c)
    base = next((s for s in _snaps if now - s[0] <= RECENT_WINDOW + SNAP_EVERY), None)
    if base is None or now - base[0] < RECENT_MIN_AGE:
        return {}
    return {uid: c - base[2][uid] for uid, c in cur.items() if uid in base[2] and c > base[2][uid]}


# 🏛 each player's university (short name) on the players board; none when not picked.
_unis_of: Dict[str, Any] = {"at": 0.0, "vals": {}}
UNIS_TTL = 300


async def board_unis(rows: List[Dict]) -> Dict[int, str]:
    """{user_id: university short name} for the rows that picked one. {} if it can't be read."""
    import game2_api
    ids = [int(r["user_id"]) for r in rows if r.get("user_id") is not None]
    if time.time() - float(_unis_of["at"]) > UNIS_TTL or len(_unis_of["vals"]) > PREV_CACHE_MAX:
        _unis_of.update(at=time.time(), vals={})
    vals: Dict[int, Optional[int]] = _unis_of["vals"]
    missing = [i for i in ids if i not in vals][:200]
    if missing:
        try:
            r = await lib._run(lambda: lib._sb().table("game_profile_simplequiz").select("user_id,university_id")
                               .in_("user_id", missing).execute())
        except Exception as e:
            logger.warning(f"[GAME] players' universities unavailable: {type(e).__name__}")
            return {}
        got = {int(x["user_id"]): x.get("university_id") for x in (r.data or [])}
        for i in missing:
            vals[i] = int(got[i]) if got.get(i) else None
    try:
        short = {int(u["id"]): (u.get("short") or u.get("name") or "") for u in await game2_api.universities()}
    except Exception as e:
        logger.warning(f"[GAME] university list unavailable: {type(e).__name__}")
        return {}
    return {i: short[vals[i]] for i in ids if vals.get(i) and short.get(vals[i])}


async def my_uni_short(university_id) -> Optional[str]:
    """Short name of a university id (list cached an hour in game2_api). None if unknown."""
    if not university_id:
        return None
    try:
        import game2_api
        u = next((x for x in await game2_api.universities() if int(x["id"]) == int(university_id)), None)
    except Exception as e:
        logger.warning(f"[GAME] university name unavailable: {type(e).__name__}")
        return None
    return str(u.get("short") or u.get("name") or "")[:16] or None if u else None


# 😀 name emoji on boards: read for the rows shown, kept a minute (a new one shows within 60s).
_emoji_of: Dict[int, tuple] = {}
EMOJI_TTL = 60


async def add_emojis(rows: List[Dict]) -> None:
    """Puts each row's worn emoji id in r["emoji"] (0 = none). Leaves rows alone if it can't read."""
    now = time.time()
    ids = [int(r["user_id"]) for r in rows if r.get("user_id") is not None]
    missing = [i for i in ids if not (i in _emoji_of and now - _emoji_of[i][0] < EMOJI_TTL)][:200]
    if missing:
        try:
            res = await lib._run(lambda: lib._sb().table("game_profile_simplequiz").select("user_id,emoji")
                                 .in_("user_id", missing).execute())
        except Exception as e:
            logger.warning(f"[GAME] players' emoji unavailable: {type(e).__name__}")
            return
        if len(_emoji_of) > PREV_CACHE_MAX:
            _emoji_of.clear()
        got = {int(x["user_id"]): int(x.get("emoji") or 0) for x in (res.data or [])}
        for i in missing:
            _emoji_of[i] = (now, got.get(i, 0))
    for r in rows:
        if r.get("user_id") is not None and int(r["user_id"]) in _emoji_of:
            r["emoji"] = _emoji_of[int(r["user_id"])][1]


def forget_emoji(user_id: int) -> None:
    """After wearing or buying an emoji: the player sees it on the board at once."""
    _emoji_of.pop(int(user_id), None)


def board_view(rows: List[Dict], prev: Optional[Dict[int, Optional[int]]] = None,
               recent: Optional[Dict[int, int]] = None, unis: Optional[Dict[int, str]] = None) -> List[Dict]:
    """What the app may see: rank, first name, score, level, frame, and whether a card opens.
    `pos` is the row's place in this list; the card route checks it against the name.
    With `prev` (board_moves): `move` = places gained since yesterday (negative: lost),
    `new` = not on the board yesterday. With `recent` (board_recent): `recent` = ball added in
    the last ~3 hours, when above 0. `ball` = this week's ball (the board is ranked by it). With `unis` (board_unis): `uni` = the player's
    university short name, when picked. Never the user id."""
    out = []
    for pos, r in enumerate(rows):
        me = bool(r.get("is_me"))
        row = {"pos": pos, "rank": int(r["rank"]), "first_name": str(r.get("first_name") or "")[:32],
               "correct": int(r.get("correct") or 0), "answered": int(r.get("answered") or 0),
               "ball": int(r.get("ball") or 0),
               "is_me": me, "level": game.level_of(int(r.get("xp") or 0))["level"],
               "frame": int(r.get("frame") or 0), "emoji": int(r.get("emoji") or 0),
               "place": int(r["rank"]) if 1 <= int(r["rank"]) <= 3 else 0,
               "uni_place": int(r.get("uni_place") or 0),
               "can_open": me or not r.get("hidden")}
        if prev is not None and r.get("user_id") is not None:
            before = prev.get(int(r["user_id"]))
            if before is None:
                row["new"] = True
            else:
                row["move"] = before - row["rank"]
        if recent and r.get("user_id") is not None and recent.get(int(r["user_id"]), 0) > 0:
            row["recent"] = min(int(recent[int(r["user_id"])]), row["correct"])
        if unis and r.get("user_id") is not None and unis.get(int(r["user_id"])):
            row["uni"] = str(unis[int(r["user_id"])])[:16]
        out.append(row)
    return out


_stats_cache: Dict[int, tuple] = {}
STATS_TTL = 60


async def badge_stats(uid: int) -> Dict:
    """Duel wins, friends who joined, lifetime ball (game_badge_stats), cached a minute per
    user: the home screen loads the game state on every open. {} if it can't be read
    (the 2026-12-31 migration may not be run yet): those badges just wait."""
    if not phase2():
        return {}
    hit = _stats_cache.get(uid)
    now = time.monotonic()
    if hit and now - hit[0] < STATS_TTL:
        return hit[1]
    try:
        stats = await _rpc("game_badge_stats", {"p_user_id": uid}) or {}
    except Exception as e:
        logger.warning(f"[GAME] badge stats failed: {type(e).__name__}")
        stats = {}
    if len(_stats_cache) > 5000:
        _stats_cache.clear()
    _stats_cache[uid] = (now, stats)
    return stats


_reach_cache: Dict[int, tuple] = {}
REACH_TTL = 600


async def author_reach(uid: int, counters: Dict) -> Dict:
    """👥 {"author_players": n}: other people who played my quizzes (game_author_reach, reads
    quiz_attempts). Only for authors, cached 10 minutes. {} on any failure."""
    try:
        made = int(counters.get("created") or 0)
    except (TypeError, ValueError):
        made = 0
    if not phase2() or made < 1:
        return {}
    hit = _reach_cache.get(uid)
    now = time.monotonic()
    if hit and now - hit[0] < REACH_TTL:
        return hit[1]
    try:
        out = {"author_players": int(await _rpc("game_author_reach", {"p_user_id": uid}) or 0)}
    except Exception as e:
        logger.warning(f"[GAME] author reach failed: {type(e).__name__}")
        out = {}
    if len(_reach_cache) > 5000:
        _reach_cache.clear()
    _reach_cache[uid] = (now, out)
    return out


def build_router(current_user: Callable) -> APIRouter:
    router = APIRouter(prefix="/api/game")

    def _guard():
        if not enabled():
            raise HTTPException(404, "Not found")

    async def _state(uid: int) -> Dict:
        await lib._settled_user(uid)
        today = prof.today_tashkent()
        try:
            row = await _profile_row(uid)
        except Exception as e:
            logger.warning(f"[GAME] profile unavailable: {e}")
            raise HTTPException(503, "Game is not ready")
        active = await prof._activity_days(uid, today)
        frozen = [d for d in (game.parse_date(x) for x in (row.get("frozen_days") or [])) if d]

        # 🧊 a missed day is covered automatically while freezes last
        freezes = int(row.get("freezes") or 0)
        froze: List[date] = []
        missed = game.missed_days(active, frozen, today, freezes)
        if missed:
            used = await _rpc("game_use_freezes", {"p_user_id": uid, "p_days": [d.isoformat() for d in missed]})
            if used:
                froze = missed
                frozen += missed
                freezes -= int(used)
                await _rpc("game_award", {"p_user_id": uid, "p_xp": 0, "p_stars": 0, "p_reason": "freeze",
                                          "p_counters": {"freezes_used": int(used)}})
                row = await _profile_row(uid)

        streak = prof.streak_of(active, today, frozen)
        xp = int(row.get("xp") or 0)
        lvl = game.level_of(xp)
        counters = row.get("counters") or {}
        ctx = {"counters": counters, "best_streak": streak["best"], "level": lvl["level"],
               "stats": {**await badge_stats(uid), **await author_reach(uid, counters)}}
        held = int(row.get("badges") or 0)
        bits = game.earned_bits(ctx)
        level_paid = int(row.get("level_paid") or 1)
        new_keys: List[str] = []
        level_up = lvl["level"] > level_paid
        if (bits & ~held) or level_up:
            g = await _rpc("game_grant", {"p_user_id": uid, "p_bits": bits, "p_bit_stars": game.bit_stars(),
                                          "p_level": lvl["level"], "p_level_stars": game.LEVEL_STARS}) or {}
            new_bits = int(g.get("new_bits") or 0)
            new_keys = game.badge_keys(new_bits)
            held |= new_bits
            row["stars"] = g.get("stars", row.get("stars"))

        # 🏅 earn-only frames (Duel ustasi, Chempion, Asoschi): given for free once reached
        owned = int(row.get("owned") or 0)
        new_frames: List[int] = []
        if row:
            reach = game.earned_frames(ctx["stats"], joined_day(row.get("created_at")))
            if reach & ~owned:
                try:
                    after = await _rpc("game_unlock_frames", {"p_user_id": uid, "p_mask": reach})
                    if after is not None:
                        new_frames = [f for f in game.EARN_FRAMES if (int(after) & ~owned) & (1 << f)]
                        owned = int(after)
                except Exception as e:
                    logger.warning(f"[GAME] frame unlock failed: {type(e).__name__}")

        uni_short = await my_uni_short(row.get("university_id"))

        stars = int(row.get("stars") or 0)
        gift_day = game.parse_date(row.get("gift_day"))
        gift = game.next_gift_step(int(row.get("gift_step") or 0), gift_day, frozen, today)
        return {
            "xp": xp, **lvl, "stars": stars, "freezes": freezes,
            "frozen_today": [d.isoformat() for d in froze],
            "streak": streak,
            "gift": {**gift, "rewards": game.GIFT_REWARDS},
            "badges": game.badges_view(held), "new_badges": new_keys,
            "level_up": level_up,
            "frame": int(row.get("frame") or 0),
            "emoji": int(row.get("emoji") or 0),
            **(await places_of(uid)),
            "new_frames": new_frames,
            "hidden": bool(row.get("hidden")),
            "phase2": phase2(),
            "ball_today": int(((row.get("day_counts") or {}) if str(row.get("cnt_day") or "")[:10] == today.isoformat()
                               else {}).get("b_total") or 0),
            "ball_cap": game.BALL_TOTAL_CAP,
            "university_id": row.get("university_id"),
            "uni": uni_short,                       # short name, for the 🏛 Universitet frame tag
            "remind_off": bool(row.get("remind_off")),
            "shop": game.shop_view(stars, freezes, owned, int(row.get("frame") or 0),
                                   int(row.get("emoji_owned") or 0), int(row.get("emoji") or 0),
                                   ctx["stats"], today),
        }

    @router.get("")
    async def state(user: Dict = Depends(current_user)):
        _guard()
        return await _state(user["id"])

    @router.post("/gift")
    async def claim_gift(user: Dict = Depends(current_user)):
        _guard()
        uid = user["id"]
        r = await _rpc("game_claim_gift", {"p_user_id": uid, "p_rewards": game.GIFT_REWARDS}) or {}
        if r.get("claimed") and int(r.get("step") or 0) == 7:
            await _rpc("game_award", {"p_user_id": uid, "p_xp": 0, "p_stars": 0, "p_reason": "gift7",
                                      "p_counters": {"gift7": 1}})
        return {"claimed": bool(r.get("claimed")), "step": int(r.get("step") or 0),
                "stars_added": int(r.get("stars_added") or 0), "freeze_added": int(r.get("freeze_added") or 0),
                "stars": int(r.get("stars") or 0), "freezes": int(r.get("freezes") or 0)}

    @router.post("/buy")
    async def buy(body: BuyBody, user: Dict = Depends(current_user)):
        _guard()
        uid = user["id"]
        if body.item == "freeze":
            params = {"p_user_id": uid, "p_item": "freeze", "p_price": game.FREEZE_PRICE, "p_bit": 0}
        elif body.item.startswith("frame_") and body.item[6:].isdigit() and int(body.item[6:]) in game.FRAMES:
            fid = int(body.item[6:])
            params = {"p_user_id": uid, "p_item": "frame", "p_price": game.FRAMES[fid], "p_bit": fid}
        elif body.item.startswith("emoji_") and body.item[6:].isdigit() and int(body.item[6:]) in game.EMOJI:
            eid = int(body.item[6:])
            params = {"p_user_id": uid, "p_item": "emoji", "p_price": game.EMOJI[eid], "p_bit": eid}
        else:
            raise HTTPException(400, "Unknown item")
        r = await _rpc("game_buy", params) or {}
        if not r.get("ok"):
            raise HTTPException(409, "Not enough stars or already owned")
        if body.item.startswith("emoji_"):
            forget_emoji(uid)
        return {"ok": True, "stars": int(r.get("stars") or 0)}

    @router.post("/frame")
    async def set_frame(body: FrameBody, user: Dict = Depends(current_user)):
        _guard()
        if body.frame and body.frame not in game.wearable_frames():
            raise HTTPException(400, "Unknown frame")
        ok = await _rpc("game_set_frame", {"p_user_id": user["id"], "p_frame": body.frame})
        if not ok:
            raise HTTPException(409, "Frame not owned")
        return {"ok": True, "frame": body.frame}

    @router.post("/emoji")
    async def set_emoji(body: EmojiBody, user: Dict = Depends(current_user)):
        _guard()
        if body.emoji and body.emoji not in game.EMOJI:
            raise HTTPException(400, "Unknown emoji")
        ok = await _rpc("game_set_emoji", {"p_user_id": user["id"], "p_emoji": body.emoji})
        if not ok:
            raise HTTPException(409, "Emoji not owned")
        forget_emoji(user["id"])
        return {"ok": True, "emoji": body.emoji}

    @router.post("/privacy")
    async def privacy(body: HiddenBody, user: Dict = Depends(current_user)):
        _guard()
        hidden = await _rpc("game_set_hidden", {"p_user_id": user["id"], "p_hidden": body.hidden})
        return {"hidden": bool(hidden)}

    @router.post("/seen")
    async def seen(body: SeenBody, user: Dict = Depends(current_user)):
        """The app reports a screen opened (only SEEN_KINDS); counted once a day per user."""
        _guard()
        kind = SEEN_KINDS.get(body.what)
        if not kind:
            raise HTTPException(400, "Unknown screen")
        if seen_once(int(user["id"]), kind):
            event(kind)
        return {"ok": True}

    @router.get("/avatars")
    async def board_avatars(user: Dict = Depends(current_user)):
        """🖼 Photos for this week's board, keyed by `pos` (avatar.py). Hidden profiles: none."""
        _guard()
        import avatar
        rows = await week_board(user["id"], prof.LEADERBOARD_SIZE)
        pairs = [(i, int(r["user_id"])) for i, r in enumerate(rows) if r.get("is_me") or not r.get("hidden")]
        return {"items": await avatar.photos(user.get("_bot_token"), pairs)}

    @router.get("/player/{pos}")
    async def player(pos: int, name: str = "", user: Dict = Depends(current_user)):
        """Card of a player on this week's rating (and only of one: no lookup by id).
        `pos` and `name` come from the board the app shows; if the board moved since, 409."""
        _guard()
        uid = user["id"]
        r = pick_row(await week_board(uid, prof.LEADERBOARD_SIZE), pos, name)
        return await player_card(r, int(r.get("ball") if r.get("ball") is not None else r.get("correct") or 0))

    return router
