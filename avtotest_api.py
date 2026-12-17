"""🚗 Avtotest in the Mini App, and question pictures for every quiz.

Tickets are normal quizzes made by the bot's import (bot repo: scripts/avtotest_import.py,
migrations/2026-12-17_avtotest.sql): avtotest_tickets_simplequiz maps (lang, ticket) -> quiz
id, so the app's player, answers, mistakes and results work for them unchanged.

Routes (all need the same auth as library_api):
  GET  /api/avtotest?lang=uz|ru          ticket grid with the user's ✅/❌ per ticket
  POST /api/avtotest/exam {lang}          one of the 300 fixed exams the user has not taken
  GET  /api/image/{quiz_id}/{idx}         a question's picture (Telegram file_id -> bytes)
  GET  /api/mistake-image/{quiz_id}/{key} a picture in the user's own mistakes list

Exams are fixed quizzes made by the import (owner 0); avtotest_pick_exam() picks one, so
nothing is stored per exam and no question bank is held in memory.
Pictures are Telegram file_ids (bot ADR 0006): the server downloads them with the bot tokens
(TELEGRAM_BOT_TOKENS) and keeps at most IMAGE_CACHE_BYTES of them in memory; the phone keeps
them for a week (a file_id never changes its picture). Only pictures inside a quiz the user
is opening, or in their own mistakes, are served; never an arbitrary file_id.
Usage rows go to avtotest_events_simplequiz with source 'app' (bot: /avtotest_stats).
"""
import asyncio
import logging
import time
from collections import OrderedDict
from typing import Callable, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

import library_api as lib

logger = logging.getLogger(__name__)

LANGS = ("uz", "ru")
EXAM_SIZE = 20
EXAM_MAX_MISTAKES = 2
QUIZ_TIME = 75
TICKETS_TTL = 600
IMAGE_CACHE_BYTES = 8 * 1024 * 1024    # ~450 pictures of ~17 KB
IMAGE_MAX_BYTES = 2 * 1024 * 1024      # one picture; bigger ones are not served

_tickets_cache: Dict[str, tuple] = {}            # lang -> (expires, {ticket: row})
_images: "OrderedDict[str, bytes]" = OrderedDict()
_images_size = 0
_open_day = ""
_opened: set = set()


class ExamBody(BaseModel):
    lang: str = "uz"


def _lang(value: Optional[str]) -> str:
    return value if value in LANGS else "uz"


async def tickets(lang: str) -> Dict[int, Dict]:
    hit = _tickets_cache.get(lang)
    if hit and hit[0] > time.time():
        return hit[1]
    r = await lib._run(lambda: lib._sb().table("avtotest_tickets_simplequiz")
                       .select("ticket,quiz_id,questions,pictures").eq("lang", lang).execute())
    rows = {int(x["ticket"]): x for x in (r.data or [])}
    _tickets_cache[lang] = (time.time() + TICKETS_TTL, rows)
    return rows


_pending: set = set()      # keeps fire-and-forget tasks alive until they finish


def first_open_today(user_id: int) -> bool:
    """True once per user per Tashkent day: "open" is one row a day, not one per visit."""
    global _open_day
    day = time.strftime("%Y-%m-%d", time.gmtime(time.time() + 5 * 3600))
    if day != _open_day:
        _open_day = day
        _opened.clear()
    if user_id in _opened:
        return False
    _opened.add(user_id)
    return True


def log_event(user_id: int, event: str, lang: Optional[str] = None, **fields) -> None:
    """Fire-and-forget usage row; a failure never reaches the user."""
    if event == "open" and not first_open_today(user_id):
        return

    async def write():
        row = {"user_id": int(user_id), "event": event, "lang": lang, "source": "app", **fields}
        try:
            await lib._run(lambda: lib._sb().table("avtotest_events_simplequiz").insert(row).execute())
        except Exception as e:
            logger.warning(f"[AVTOTEST] event {event} not logged: {e}")
    task = asyncio.ensure_future(write())
    _pending.add(task)
    task.add_done_callback(_pending.discard)


def log_quiz_event(row: Dict, user_id: int, event: str, **fields) -> None:
    """Called by library_api for any quiz: logs only Avtotest tickets and exams."""
    meta = meta_of(row)
    if not meta:
        return
    extra = {"quiz_id": row.get("id"), "exam": bool(meta.get("exam"))}
    if meta.get("ticket"):
        extra["ticket"] = int(meta["ticket"])
    log_event(user_id, event, meta.get("lang"), **extra, **fields)


def meta_of(row: Dict) -> Optional[Dict]:
    meta = (row.get("quiz_data") or {}).get("avtotest")
    return meta if isinstance(meta, dict) else None


def exam_passed(score: int, total: int) -> bool:
    return total > 0 and total - score <= EXAM_MAX_MISTAKES


# ── pictures ──────────────────────────────────────────────────────────────────
def _remember(file_id: str, data: bytes) -> None:
    """Keep the picture, dropping the oldest ones above IMAGE_CACHE_BYTES."""
    global _images_size
    _images[file_id] = data
    _images_size += len(data)
    while _images_size > IMAGE_CACHE_BYTES and len(_images) > 1:
        _, old = _images.popitem(last=False)
        _images_size -= len(old)


async def _download(file_id: str, tokens: List[str]) -> bytes:
    import httpx
    hit = _images.get(file_id)
    if hit is not None:
        _images.move_to_end(file_id)
        return hit
    async with httpx.AsyncClient(timeout=20) as client:
        for token in tokens:
            if not token:
                continue
            try:
                r = await client.get(f"https://api.telegram.org/bot{token}/getFile", params={"file_id": file_id})
                body = r.json()
                path = (body.get("result") or {}).get("file_path")
                size = (body.get("result") or {}).get("file_size") or 0
                if not body.get("ok") or not path or size > IMAGE_MAX_BYTES:
                    continue
                f = await client.get(f"https://api.telegram.org/file/bot{token}/{path}")
                if f.status_code != 200:
                    continue
                data = f.content
                if len(data) > IMAGE_MAX_BYTES:
                    continue
                _remember(file_id, data)
                return data
            except Exception as e:
                logger.warning(f"[IMAGE] getFile failed: {type(e).__name__}")
    raise HTTPException(404, "Picture not available")


def _image_response(data: bytes) -> Response:
    kind = "image/png" if data[:8] == b"\x89PNG\r\n\x1a\n" else "image/jpeg"
    return Response(content=data, media_type=kind, headers={"Cache-Control": "private, max-age=604800, immutable"})


def build_router(current_user: Callable, signers: List[str]) -> APIRouter:
    router = APIRouter(prefix="/api")

    def _tokens(user: Dict) -> List[str]:
        first = user.get("_bot_token") or ""
        return [first] + [s for s in signers if s != first]

    @router.get("/avtotest")
    async def avtotest(lang: str = "uz", user: Dict = Depends(current_user)):
        lang = _lang(lang)
        rows = await tickets(lang)
        status: Dict[int, str] = {}
        if rows:
            by_quiz = {r["quiz_id"]: n for n, r in rows.items()}
            uid = user["id"]
            try:
                a = await lib._run(lambda: lib._sb().table("quiz_attempts")
                                   .select("quiz_id,score,total_questions").eq("user_id", uid)
                                   .in_("quiz_id", list(by_quiz)).execute())
                for x in a.data or []:
                    n = by_quiz.get(x["quiz_id"])
                    if n is None:
                        continue
                    ok = exam_passed(x.get("score") or 0, x.get("total_questions") or 0)
                    status[n] = "passed" if ok or status.get(n) == "passed" else "failed"
            except Exception as e:
                logger.warning(f"[AVTOTEST] attempts unavailable for {uid}: {e}")
        log_event(user["id"], "open", lang)
        return {
            "lang": lang,
            "questions": sum(r["questions"] for r in rows.values()),
            "exam_size": EXAM_SIZE, "exam_max_mistakes": EXAM_MAX_MISTAKES, "seconds": QUIZ_TIME,
            "tickets": [{"ticket": n, "quiz_id": rows[n]["quiz_id"], "questions": rows[n]["questions"],
                         "pictures": rows[n]["pictures"], "status": status.get(n)} for n in sorted(rows)],
        }

    @router.post("/avtotest/exam")
    async def exam(body: ExamBody, user: Dict = Depends(current_user)):
        lang = _lang(body.lang)
        uid = user["id"]
        r = await lib._run(lambda: lib._sb().rpc("avtotest_pick_exam",
                                                 {"p_user_id": uid, "p_lang": lang}).execute())
        if not r.data:
            raise HTTPException(503, "Avtotest is not ready")
        log_event(uid, "exam", lang, quiz_id=r.data, exam=True)
        return {"quiz_id": r.data}

    @router.get("/image/{quiz_id}/{idx}")
    async def image(quiz_id: str, idx: int, user: Dict = Depends(current_user)):
        row = await lib.load_quiz(quiz_id)
        qs = lib.questions_of(row)
        if not 0 <= idx < len(qs) or not isinstance(qs[idx], dict) or not qs[idx].get("image"):
            raise HTTPException(404, "No picture")
        return _image_response(await _download(str(qs[idx]["image"]), _tokens(user)))

    @router.get("/mistake-image/{quiz_id}/{q_key}")
    async def mistake_image(quiz_id: str, q_key: str, user: Dict = Depends(current_user)):
        uid = user["id"]
        r = await lib._run(lambda: lib._sb().table("quiz_mistakes_simplequiz").select("question")
                           .eq("user_id", uid).eq("quiz_id", quiz_id).eq("q_key", q_key).limit(1).execute())
        image = ((r.data or [{}])[0].get("question") or {}).get("image") if r.data else None
        if not image:
            raise HTTPException(404, "No picture")
        return _image_response(await _download(str(image), _tokens(user)))

    return router
