"""🎆 2026 year-in-review: the story in the Mini App (bot repo ADR 0024).

The bot's teaser message has "🎆 Ilovada ochish" (?s=wrapped). The app asks GET /api/wrapped and
plays the year as a full-screen story. Numbers come from wrapped_2026_view (bot repo
migrations/2027-01-07_wrapped_2026.sql): the row the bot stored for the broadcast, or computed now.
The demo story (?s=wrapped_demo, the admins' /wrapped_preview demo) never calls this endpoint.

Open until 16 Jan 00:00 Tashkent, like the bot's /2026 (which works before the broadcast too;
the owner opened it early on 2026-12-24 to see it with real numbers). Only the user's own numbers
and the community totals: no user ids or other people's data leave the server.
"""
import asyncio
import logging
import os
import re
import secrets
import time
from collections import OrderedDict
from datetime import datetime, timedelta, timezone
from typing import Callable, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

import game_api as g

logger = logging.getLogger(__name__)

TASHKENT = timezone(timedelta(hours=5))
OPEN_UNTIL = datetime(2027, 1, 16, 0, 0, tzinfo=TASHKENT)
CACHE_SECONDS = 600
SHARE_LINK = "https://t.me/SimpleQuizzer_bot?start=src_wrapped2026"

_cache: Dict[int, tuple] = {}

# 📤 Share one slide to a Telegram Story: POST /api/wrapped/share draws the slide's picture
# (wrapped_cards, a copy of the bot's card drawer) and keeps it here for a short time under a random
# token; Telegram's servers fetch it from GET /api/wrapped/img/<token>.jpg (no login: the token is the
# key, 24 random bytes). Only the user's own numbers are drawn, as in the story itself.
PICS_TTL = 15 * 60
PICS_MAX = 80                                   # ~300 KB each: at most ~25 MB in memory
SHARES_PER_MIN = 8
_pics: "OrderedDict[str, tuple]" = OrderedDict()   # token -> (expires_at, jpeg)
_rate: Dict[int, List[float]] = {}
_TOKEN = re.compile(r"^[A-Za-z0-9_-]{20,64}$")


def public_base() -> str:
    return os.getenv("PUBLIC_URL", "https://simplequizzerteamfightwebapp-production.up.railway.app").rstrip("/")


def keep_picture(jpeg: bytes, now: Optional[float] = None) -> str:
    now = now or time.time()
    for k in [k for k, v in _pics.items() if v[0] <= now]:
        _pics.pop(k, None)
    while len(_pics) >= PICS_MAX:
        _pics.popitem(last=False)
    token = secrets.token_urlsafe(24)
    _pics[token] = (now + PICS_TTL, jpeg)
    return token


def allowed(uid: int, now: Optional[float] = None) -> bool:
    now = now or time.time()
    hits = [t for t in _rate.get(uid, []) if t > now - 60]
    if len(hits) >= SHARES_PER_MIN:
        _rate[uid] = hits
        return False
    hits.append(now)
    _rate[uid] = hits
    if len(_rate) > 20000:
        for k in [k for k, v in _rate.items() if not v or v[-1] <= now - 60]:
            _rate.pop(k, None)
    return True


class ShareBody(BaseModel):
    slide: str = Field(min_length=1, max_length=16)
    lang: str = Field(default="uz", max_length=2)
    demo: bool = False


def is_open(now: Optional[datetime] = None) -> bool:
    now = now or datetime.now(TASHKENT)
    return now < OPEN_UNTIL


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

    @router.post("/share")
    async def share(body: ShareBody, user: Dict = Depends(current_user)):
        """{url}: a 1080x1920 picture of one slide for Telegram's shareToStory."""
        from wrapped_cards.share import DEMO, SLIDES, picture
        if body.slide not in SLIDES:
            raise HTTPException(400, "Unknown slide")
        uid = int(user["id"])
        if not allowed(uid):
            raise HTTPException(429, "Too many")
        if body.demo:
            stats = dict(DEMO)
        else:
            if not is_open():
                raise HTTPException(409, "closed")
            hit = _cache.get(uid)
            if hit and hit[0] > time.time():
                stats = dict(hit[1])
            else:
                try:
                    stats = public(await g._rpc("wrapped_2026_view", {"p_user_id": uid}) or {})
                except Exception as e:
                    logger.warning(f"[WRAPPED] share view failed: {type(e).__name__}")
                    raise HTTPException(503, "Not ready")
            if not stats.get("quizzes"):
                raise HTTPException(404, "Nothing to share")
        lang = body.lang if body.lang in ("uz", "ru", "en") else "uz"
        try:
            jpeg = await asyncio.to_thread(picture, body.slide, stats, lang, user.get("first_name"))
        except Exception as e:
            logger.error(f"[WRAPPED] share picture failed: {type(e).__name__}: {e}")
            raise HTTPException(500, "Could not draw")
        if not jpeg:
            raise HTTPException(404, "Nothing to share")
        g.event("wrapped_share")
        return {"url": f"{public_base()}/api/wrapped/img/{keep_picture(jpeg)}.jpg"}

    return router


def build_public_router() -> APIRouter:
    """GET /api/wrapped/img/<token>.jpg without login: Telegram's servers fetch the shared picture."""
    router = APIRouter(prefix="/api/wrapped")

    @router.get("/img/{name}")
    async def img(name: str):
        token = name[:-4] if name.endswith(".jpg") else ""
        hit = _pics.get(token) if _TOKEN.match(token or "") else None
        if not hit or hit[0] <= time.time():
            raise HTTPException(404, "Not found")
        return Response(hit[1], media_type="image/jpeg", headers={"Cache-Control": "public, max-age=900"})

    return router
