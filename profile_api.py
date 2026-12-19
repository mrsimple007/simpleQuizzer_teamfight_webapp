"""Mini App tabs beyond the library: 💎 Premium plans, 👤 Profile (🔥 streak, stats),
🏆 weekly leaderboard and 🃏 flashcards made from the user's own quizzes.

Data: bot repo migrations/2026-12-19_activity_streak_leaderboard.sql (activity_days_simplequiz,
bump_activity, weekly_leaderboard, user_quiz_totals). Payment stays in the bot: the Premium tab
only shows plans and opens t.me/<bot>?start=premium_<plan>, where the bot prices it again.
"""
import asyncio
import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Dict, Iterable, List, Optional

from fastapi import APIRouter, Depends, HTTPException

import library_api as lib

logger = logging.getLogger(__name__)

TASHKENT = timezone(timedelta(hours=5))      # no DST in Uzbekistan
STREAK_LOOKBACK_DAYS = 400
LEADERBOARD_SIZE = 20
FLASHCARDS_MAX = 300

# Mirror of the bot's handlers/premium.py SUBSCRIPTION_PLANS (display only: the bot charges).
PLANS = [
    {"key": "1_month", "months": 1, "price_uzs": 30000},
    {"key": "3_months", "months": 3, "price_uzs": 50000},
    {"key": "6_months", "months": 6, "price_uzs": 90000},
    {"key": "1_year", "months": 12, "price_uzs": 150000},
]
BEST_PLAN = "6_months"


def plans() -> List[Dict]:
    base = PLANS[0]["price_uzs"]
    out = []
    for p in PLANS:
        full = base * p["months"]
        out.append({**p, "full_uzs": full,
                    "discount_pct": round((full - p["price_uzs"]) / full * 100),
                    "per_month_uzs": round(p["price_uzs"] / p["months"] / 100) * 100,
                    "best": p["key"] == BEST_PLAN})
    return out


def today_tashkent(now: Optional[datetime] = None) -> date:
    return (now or datetime.now(timezone.utc)).astimezone(TASHKENT).date()


def streak_of(days: Iterable[date], today: date) -> Dict:
    """🔥 current streak (still alive if the last active day is today or yesterday), best
    streak, whether today counts yet, and the last 7 days (oldest first) for the strip."""
    active = set(days)
    start = today if today in active else today - timedelta(days=1)
    current = 0
    d = start
    while d in active:
        current += 1
        d -= timedelta(days=1)
    best = run = 0
    prev = None
    for d in sorted(active):
        run = run + 1 if prev is not None and d - prev == timedelta(days=1) else 1
        best = max(best, run)
        prev = d
    week = [{"day": (today - timedelta(days=i)).isoformat(), "active": (today - timedelta(days=i)) in active}
            for i in range(6, -1, -1)]
    return {"current": current, "best": max(best, current), "today": today in active, "week": week}


def flashcards_allowed(row: Dict, user_id: int, progress: Optional[Dict], attempted: bool) -> bool:
    """Answers for every question at once: only for the quiz's owner, or someone who has
    already played it through. Protected quizzes (🚗 Avtotest bank) never."""
    data = row.get("quiz_data") or {}
    if data.get("protected") or isinstance(data.get("avtotest"), dict):
        return False
    if row.get("user_id") == user_id:
        return True
    if attempted or (progress or {}).get("finished_at"):
        return True
    n = sum(1 for q in lib.questions_of(row) if lib.playable(q))
    answered = len((progress or {}).get("answers") or {})
    return n > 0 and answered >= n


def card_of(q: Dict, idx: int) -> Dict:
    options = [str(o) if o is not None else "" for o in (q.get("options") or [])]
    return {"idx": idx, "question": str(q.get("question") or ""),
            "answers": [options[i] for i in lib.correct_ids(q)],
            "explanation": str(q.get("explanation") or "") or None,
            "has_image": bool(q.get("image"))}


async def _rpc(name: str, params: Dict) -> Any:
    return (await lib._run(lambda: lib._sb().rpc(name, params).execute())).data


async def _activity_days(user_id: int, today: date) -> List[date]:
    since = (today - timedelta(days=STREAK_LOOKBACK_DAYS)).isoformat()
    try:
        r = await lib._run(lambda: lib._sb().table("activity_days_simplequiz").select("day")
                           .eq("user_id", user_id).gte("day", since).limit(STREAK_LOOKBACK_DAYS + 1).execute())
    except Exception as e:      # migration not run yet: no streak rather than a broken tab
        logger.warning(f"[PROFILE] activity days unavailable: {e}")
        return []
    out = []
    for row in r.data or []:
        try:
            out.append(date.fromisoformat(str(row["day"])[:10]))
        except (KeyError, ValueError):
            continue
    return out


def bump_activity_later(user_id: int, answered: int, correct: int) -> None:
    """Called by library_api for each newly recorded answer; errors only log."""
    async def work():
        try:
            await _rpc("bump_activity", {"p_user_id": user_id, "p_answered": answered, "p_correct": correct})
        except Exception as e:
            logger.warning(f"[PROFILE] activity not counted for {user_id}: {e}")
    asyncio.ensure_future(work())


def build_router(current_user: Callable) -> APIRouter:
    router = APIRouter(prefix="/api")

    async def _account(uid: int) -> Dict:
        r = await lib._run(lambda: lib._sb().table("simplequizzer_users")
                           .select("balance,subscription_end,daily_free_quizzes_used,last_free_quiz_reset,total_quizzes")
                           .eq("user_id", str(uid)).limit(1).execute())
        return r.data[0] if r.data else {}

    def _premium(row: Dict) -> Dict:
        state = lib._free_state(row)
        end = lib._dt(row.get("subscription_end"))
        return {"active": state["premium"], "end": end.isoformat() if state["premium"] and end else None,
                "daily_left": state["daily_left"], "daily_total": lib.PREMIUM_DAILY_FREE}

    @router.get("/premium")
    async def premium(user: Dict = Depends(current_user)):
        row = await _account(user["id"])
        return {"plans": plans(), **_premium(row)}

    @router.get("/profile")
    async def profile(user: Dict = Depends(current_user)):
        uid = user["id"]
        await lib._settled_user(uid)
        row = await _account(uid)
        today = today_tashkent()
        streak = streak_of(await _activity_days(uid, today), today)
        try:
            t = (await _rpc("user_quiz_totals", {"p_user_id": uid}) or [{}])[0]
        except Exception as e:
            logger.warning(f"[PROFILE] totals unavailable: {e}")
            t = {}
        answered, correct = int(t.get("answered") or 0), int(t.get("correct") or 0)
        return {
            "balance_uzs": int((row.get("balance") or 0) // 100),
            "premium": _premium(row),
            "streak": streak,
            "totals": {"attempts": int(t.get("attempts") or 0), "answered": answered, "correct": correct,
                       "accuracy": round(correct * 100 / answered) if answered else None,
                       "created": int(t.get("created") or 0)},
        }

    @router.get("/leaderboard")
    async def leaderboard(user: Dict = Depends(current_user)):
        uid = user["id"]
        await lib._settled_user(uid)
        try:
            rows = await _rpc("weekly_leaderboard", {"p_user_id": uid, "p_limit": LEADERBOARD_SIZE}) or []
        except Exception as e:
            logger.warning(f"[PROFILE] leaderboard unavailable: {e}")
            rows = []
        today = today_tashkent()
        return {
            "week_start": (today - timedelta(days=today.weekday())).isoformat(),
            "rows": [{"rank": int(r["rank"]), "first_name": str(r.get("first_name") or "")[:32],
                      "correct": int(r["correct"] or 0), "answered": int(r["answered"] or 0),
                      "is_me": bool(r.get("is_me"))} for r in rows],
        }

    @router.get("/flashcards")
    async def flashcard_decks(user: Dict = Depends(current_user)):
        """The library's quizzes that /flashcards/{id} will open for this user."""
        uid = user["id"]
        await lib._settled_user(uid)
        lib_rows = (await _rpc("library_quizzes", {"p_user_id": uid, "p_limit": lib.LIBRARY_LIMIT})) or []
        maybe = [r for r in lib_rows if r.get("total") and (
            r.get("is_owner") or r.get("finished_at") or (r.get("answered") or 0) >= r["total"])]
        sem = asyncio.Semaphore(8)

        async def check(r: Dict) -> Optional[Dict]:
            async with sem:
                try:
                    row = await lib.load_quiz(r["quiz_id"])
                except HTTPException:
                    return None
            # finished_at from the library means a finished run, which flashcards_allowed accepts
            progress = {"finished_at": r.get("finished_at") or ("x" if (r.get("answered") or 0) >= r["total"] else None)}
            if not flashcards_allowed(row, uid, progress, False):
                return None
            return {"quiz_id": r["quiz_id"], "title": r["title"], "total": r["total"],
                    "last_activity": r.get("last_activity")}
        decks = [d for d in await asyncio.gather(*(check(r) for r in maybe)) if d]
        return {"decks": decks}

    @router.get("/flashcards/{quiz_id}")
    async def flashcards(quiz_id: str, user: Dict = Depends(current_user)):
        uid = user["id"]
        await lib._settled((uid, quiz_id))
        row = await lib.load_quiz(quiz_id)
        progress = await lib.load_progress(uid, quiz_id)
        attempted = False
        if row.get("user_id") != uid and not (progress or {}).get("finished_at"):
            r = await lib._run(lambda: lib._sb().table("quiz_attempts").select("quiz_id")
                               .eq("quiz_id", quiz_id).eq("user_id", uid).limit(1).execute())
            attempted = bool(r.data)
        if not flashcards_allowed(row, uid, progress, attempted):
            raise HTTPException(403, "Finish this quiz first")
        cards = [card_of(q, i) for i, q in enumerate(lib.questions_of(row)) if lib.playable(q)]
        return {"id": quiz_id, "title": lib.title_of(row), "cards": cards[:FLASHCARDS_MAX]}

    return router
