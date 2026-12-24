"""🎆 2026 year-in-review: the story in the Mini App (bot repo ADR 0024).

The bot's teaser message has "🎆 Ilovada ochish" (?s=wrapped). The app asks GET /api/wrapped and
plays the year as a full-screen story. Numbers come from wrapped_2026_view (bot repo
migrations/2027-01-07_wrapped_2026.sql): the row the bot stored for the broadcast, or computed now.
The demo story (?s=wrapped_demo, the admins' /wrapped_preview demo) never calls this endpoint.

Open from 30 Dec 09:00 to 16 Jan 00:00 Tashkent, like the bot's /2026. WRAPPED_EARLY=1 opens it
before that (to check it on the real database). Only the user's own numbers: no user ids or
other people's data leave the server.
"""
import logging
import os
import time
from datetime import datetime, timedelta, timezone
from typing import Callable, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException

import game_api as g

logger = logging.getLogger(__name__)

TASHKENT = timezone(timedelta(hours=5))
OPEN_FROM = datetime(2026, 12, 30, 9, 0, tzinfo=TASHKENT)
OPEN_UNTIL = datetime(2027, 1, 16, 0, 0, tzinfo=TASHKENT)
CACHE_SECONDS = 600
SHARE_LINK = "https://t.me/SimpleQuizzer_bot?start=src_wrapped2026"

_cache: Dict[int, tuple] = {}


def is_open(now: Optional[datetime] = None) -> bool:
    now = now or datetime.now(TASHKENT)
    if now >= OPEN_UNTIL:
        return False
    return now >= OPEN_FROM or os.getenv("WRAPPED_EARLY", "0") == "1"


def _int(x, lo: int = 0, hi: int = 10 ** 12) -> int:
    try:
        return max(lo, min(hi, int(x or 0)))
    except (TypeError, ValueError):
        return lo


def _str(x, n: int) -> str:
    return str(x or "")[:n]


def public(s: Dict) -> Dict:
    """Only the fields the story draws, with types and sizes the app can trust."""
    months = [_int(v) for v in (s.get("months") or [])][:12]
    months += [0] * (12 - len(months))
    days = "".join(c if c in "01234" else "0" for c in _str(s.get("days"), 366))
    subjects: List[Dict] = [{"title": _str(x.get("title"), 80), "n": _int(x.get("n"))}
                            for x in (s.get("subjects") or [])[:3] if isinstance(x, dict) and x.get("title")]
    c = s.get("community") if isinstance(s.get("community"), dict) else {}
    out = {
        "quizzes": _int(s.get("quizzes")), "questions": _int(s.get("questions")), "correct": _int(s.get("correct")),
        "accuracy": _int(s.get("accuracy"), 0, 100), "minutes": _int(s.get("minutes")),
        "active_days": _int(s.get("active_days"), 0, 366), "best_day": _str(s.get("best_day"), 10) or None,
        "best_day_n": _int(s.get("best_day_n")), "best_month": _int(s.get("best_month"), 0, 12),
        "months": months, "days": days, "subjects": subjects,
        "created": _int(s.get("created")), "reach": _int(s.get("reach")),
        "joined": _str(s.get("joined"), 10) or None,
        "top_pct": _int(s["top_pct"], 1, 100) if s.get("top_pct") is not None else None,
        "players": _int(s.get("players")),
        "community": {"players": _int(c.get("players")), "quizzes": _int(c.get("quizzes")),
                      "questions": _int(c.get("questions"))} if c else None,
        "share_link": SHARE_LINK,
    }
    return out


def build_router(current_user: Callable) -> APIRouter:
    router = APIRouter(prefix="/api/wrapped")

    @router.get("")
    async def mine(user: Dict = Depends(current_user)):
        """My 2026. 409 soon/closed outside the window, 503 before the migration, empty: quizzes 0."""
        now = datetime.now(TASHKENT)
        if not is_open(now):
            raise HTTPException(409, "closed" if now >= OPEN_UNTIL else "soon")
        uid = int(user["id"])
        hit = _cache.get(uid)
        if hit and hit[0] > time.time():
            return hit[1]
        try:
            s = await g._rpc("wrapped_2026_view", {"p_user_id": uid}) or {}
        except Exception as e:                              # the migration may not be run yet
            logger.warning(f"[WRAPPED] view failed: {type(e).__name__}")
            raise HTTPException(503, "Not ready")
        out = public(s if isinstance(s, dict) else {})
        _cache[uid] = (time.time() + CACHE_SECONDS, out)
        if len(_cache) > 20000:
            t = time.time()
            for k in [k for k, v in _cache.items() if v[0] <= t]:
                _cache.pop(k, None)
        g.event("wrapped_open")
        return out

    return router
