"""Mini App library API (Phase 1): the user's tests, the player with resume, mistakes review.

Every route needs `Authorization: tma <initData>` from Telegram.WebApp.initData; the user id
comes only from the verified signature. Correct answers never leave the server before the
user has answered, so shared tests cannot be cheated by reading the page.

Data lives in the bot's Supabase project (env QUIZ_SUPABASE_URL / QUIZ_SUPABASE_KEY, the same
names the bot uses). Needs migrations/2026-12-13_quiz_progress.sql from the bot repo.
Writes use the same tables and functions as the bot, so the bot's "Xatolarim", results
and rankings include answers given in the app.
"""
import asyncio
import hashlib
import logging
import os
import random
import time
import uuid
from typing import Any, Callable, Dict, List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

LIBRARY_LIMIT = 50
MISTAKES_LIMIT = 200
QUIZ_CACHE_TTL = 600
_quiz_cache: Dict[str, tuple] = {}   # quiz_id -> (expires_at, row)

_client = None


def _sb():
    """Supabase client, created on first use so the battle server starts without it."""
    global _client
    if _client is None:
        url, key = os.getenv("QUIZ_SUPABASE_URL"), os.getenv("QUIZ_SUPABASE_KEY")
        if not url or not key:
            raise HTTPException(503, "Library is not configured")
        from supabase import create_client
        _client = create_client(url, key)
    return _client


async def _run(fn: Callable[[], Any]) -> Any:
    """supabase-py is blocking: run it off the event loop so battles keep their timing."""
    return await asyncio.to_thread(fn)


# ── questions: same rules as the bot (src/poll_prep.py, handlers/mistakes.py) ─────────

def _norm(text) -> str:
    return " ".join(str(text).split()).casefold()


def _resolve(answer, options: List[str]) -> Optional[int]:
    if isinstance(answer, bool):
        return None
    if isinstance(answer, int):
        return answer if 0 <= answer < len(options) else None
    if not isinstance(answer, str):
        return None
    if answer in options:
        return options.index(answer)
    wanted = _norm(answer)
    for i, opt in enumerate(options):
        if _norm(opt) == wanted:
            return i
    return None


def correct_ids(q: Dict) -> List[int]:
    options = [str(o) if o is not None else "" for o in (q.get("options") or [])]
    multi = bool(q.get("allows_multiple_answers"))
    raw = q.get("correct_answers") if multi else [q.get("correct_answer")]
    out: List[int] = []
    for ans in raw or []:
        i = _resolve(ans, options)
        if i is not None and i not in out:
            out.append(i)
    return out


def question_key(q: Dict) -> str:
    """Must match handlers/mistakes.py question_key in the bot."""
    raw = str(q.get("question", "")) + "\x1f" + "\x1f".join(map(str, q.get("options") or []))
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:20]


_SNAPSHOT_FIELDS = ("question", "options", "correct_answer", "correct_answers",
                    "allows_multiple_answers", "explanation", "image")


def snapshot(q: Dict) -> Dict:
    return {k: q[k] for k in _SNAPSHOT_FIELDS if k in q}


def public_question(q: Dict, idx: int) -> Dict:
    """What the player may see before answering: no correct answer, no explanation."""
    return {
        "idx": idx,
        "question": str(q.get("question") or ""),
        "options": [str(o) if o is not None else "" for o in (q.get("options") or [])],
        "multiple": bool(q.get("allows_multiple_answers")),
        "has_image": bool(q.get("image")),
    }


def reveal(q: Dict) -> Dict:
    return {"correct": correct_ids(q), "explanation": str(q.get("explanation") or "") or None}


def playable(q: Any) -> bool:
    return isinstance(q, dict) and bool(q.get("question")) and len(q.get("options") or []) >= 2 \
        and bool(correct_ids(q))


# ── data access ───────────────────────────────────────────────────────────────────────

async def load_quiz(quiz_id: str) -> Dict:
    hit = _quiz_cache.get(quiz_id)
    if hit and hit[0] > time.time():
        return hit[1]
    try:   # quizzes_simplequiz.id is a uuid column: anything else is a 404, not a database error
        uuid.UUID(quiz_id)
    except (ValueError, TypeError):
        raise HTTPException(404, "Quiz not found")
    r = await _run(lambda: _sb().table("quizzes_simplequiz")
                   .select("id,user_id,title,quiz_data,quiz_time").eq("id", quiz_id).limit(1).execute())
    if not r.data:
        raise HTTPException(404, "Quiz not found")
    row = r.data[0]
    _quiz_cache[quiz_id] = (time.time() + QUIZ_CACHE_TTL, row)
    if len(_quiz_cache) > 500:
        now = time.time()
        for k in [k for k, v in _quiz_cache.items() if v[0] <= now]:
            _quiz_cache.pop(k, None)
    return row


_count_cache: Dict[str, tuple] = {}   # quiz_id -> (expires_at, playable question count)
COUNT_CACHE_TTL = 3600


async def playable_counts(quiz_ids: List[str]) -> Dict[str, int]:
    """Questions the player will actually show, so the library total matches the player.
    One query for the ids not cached yet."""
    now = time.time()
    out = {i: v[1] for i in quiz_ids if (v := _count_cache.get(i)) and v[0] > now}
    missing = [i for i in quiz_ids if i not in out]
    if missing:
        r = await _run(lambda: _sb().table("quizzes_simplequiz").select("id,quiz_data")
                       .in_("id", missing).execute())
        for row in r.data or []:
            n = sum(1 for q in questions_of(row) if playable(q))
            out[str(row["id"])] = n
            _count_cache[str(row["id"])] = (now + COUNT_CACHE_TTL, n)
        if len(_count_cache) > 5000:
            for k in [k for k, v in _count_cache.items() if v[0] <= now]:
                _count_cache.pop(k, None)
    return out


def questions_of(row: Dict) -> List[Dict]:
    qs = (row.get("quiz_data") or {}).get("questions") or []
    return qs if isinstance(qs, list) else []


def title_of(row: Dict) -> str:
    return (row.get("title") or (row.get("quiz_data") or {}).get("title") or "Quiz").strip()[:200]


async def load_progress(user_id: int, quiz_id: str) -> Optional[Dict]:
    r = await _run(lambda: _sb().table("quiz_progress_simplequiz").select("*")
                   .eq("user_id", user_id).eq("quiz_id", quiz_id).limit(1).execute())
    return r.data[0] if r.data else None


def order_of(progress: Optional[Dict], n: int) -> List[int]:
    order = (progress or {}).get("q_order")
    if isinstance(order, list) and sorted(order) == list(range(n)):
        return order
    return list(range(n))


# ── request bodies ────────────────────────────────────────────────────────────────────

class AnswerBody(BaseModel):
    idx: int = Field(ge=0, le=10000)                 # question index in the stored quiz
    choice: List[int] = Field(min_length=1, max_length=10)


class ResetBody(BaseModel):
    shuffle: bool = False


class FinishBody(BaseModel):
    time_spent: float = Field(default=0, ge=0, le=7 * 24 * 3600)


class MistakeAnswerBody(BaseModel):
    quiz_id: str = Field(min_length=1, max_length=64)
    q_key: str = Field(min_length=1, max_length=64)
    choice: List[int] = Field(min_length=1, max_length=10)


class NewQuestion(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    options: List[str] = Field(min_length=2, max_length=10)
    correct: int = Field(ge=0, le=9)


class NewQuizBody(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    questions: List[NewQuestion] = Field(min_length=1, max_length=200)
    quiz_time: int = Field(default=30, ge=10, le=300)


# ── routes ────────────────────────────────────────────────────────────────────────────

def build_router(verify_init_data: Callable[[str], Optional[dict]], allow_unverified: bool) -> APIRouter:
    router = APIRouter(prefix="/api")

    async def current_user(authorization: str = Header(default="")) -> Dict:
        scheme, _, data = authorization.partition(" ")
        user = verify_init_data(data) if scheme.lower() == "tma" else None
        if user is None and allow_unverified and scheme.lower() == "dev" and data.isdigit():
            user = {"id": int(data), "first_name": "Dev"}
        if user is None:
            raise HTTPException(401, "Open the app from the bot in Telegram")
        return {"id": int(user["id"]), "first_name": str(user.get("first_name") or "")[:64],
                "username": str(user.get("username") or "")[:64],
                "language_code": str(user.get("language_code") or "")[:8]}

    @router.get("/me")
    async def me(user: Dict = Depends(current_user)):
        r = await _run(lambda: _sb().table("simplequizzer_users").select("balance,language,is_premium")
                       .eq("user_id", str(user["id"])).limit(1).execute())
        row = r.data[0] if r.data else {}
        lang = row.get("language") or user["language_code"][:2] or "uz"
        return {"id": user["id"], "first_name": user["first_name"],
                "language": lang if lang in ("uz", "ru", "en") else "uz",
                "balance_uzs": int((row.get("balance") or 0) // 100),
                "is_premium": bool(row.get("is_premium")), "registered": bool(row)}

    @router.get("/library")
    async def library(user: Dict = Depends(current_user)):
        uid = user["id"]
        lib = await _run(lambda: _sb().rpc("library_quizzes", {"p_user_id": uid, "p_limit": LIBRARY_LIMIT}).execute())
        cols = await _run(lambda: _sb().table("quiz_collections_simplequiz")
                          .select("id,title,total_questions,part_ids,created_at")
                          .eq("user_id", uid).order("created_at", desc=True).limit(LIBRARY_LIMIT).execute())
        tests = lib.data or []
        try:
            counts = await playable_counts([t["quiz_id"] for t in tests])
            for t in tests:
                t["total"] = counts.get(t["quiz_id"], t["total"])
        except Exception as e:                    # the stored count is a fine fallback
            logger.warning(f"[LIBRARY] playable counts failed: {e}")
        cont = next((t for t in tests if t["answered"] and not t["finished_at"]
                     and t["answered"] < t["total"]), None)
        return {
            "continue": cont,
            "tests": tests,
            "collections": [{"id": c["id"], "title": c["title"], "total": c["total_questions"],
                             "parts": c["part_ids"], "created_at": c["created_at"]} for c in (cols.data or [])],
            "mistakes_total": sum(t["mistakes"] or 0 for t in tests),
        }

    @router.get("/quiz/{quiz_id}")
    async def get_quiz(quiz_id: str, user: Dict = Depends(current_user)):
        row = await load_quiz(quiz_id)
        qs = questions_of(row)
        progress = await load_progress(user["id"], quiz_id)
        order = order_of(progress, len(qs))
        answers = (progress or {}).get("answers") or {}
        items = []
        for idx in order:
            q = qs[idx]
            if not playable(q):
                continue
            item = public_question(q, idx)
            given = answers.get(str(idx))
            if given is not None:      # already answered: the reveal is no secret any more
                item["answer"] = given
                item.update(reveal(q))
            items.append(item)
        return {
            "id": quiz_id, "title": title_of(row), "time_per_question": row.get("quiz_time") or 30,
            "is_owner": row.get("user_id") == user["id"], "questions": items,
            "progress": {
                "current_idx": (progress or {}).get("current_idx", 0),
                "correct": (progress or {}).get("correct", 0), "wrong": (progress or {}).get("wrong", 0),
                "shuffled": bool((progress or {}).get("q_order")),
                "finished_at": (progress or {}).get("finished_at"),
            },
        }

    @router.post("/quiz/{quiz_id}/answer")
    async def answer(quiz_id: str, body: AnswerBody, user: Dict = Depends(current_user)):
        row = await load_quiz(quiz_id)
        qs = questions_of(row)
        if body.idx >= len(qs) or not playable(qs[body.idx]):
            raise HTTPException(400, "No such question")
        q = qs[body.idx]
        n_opts = len(q.get("options") or [])
        choice = sorted(set(c for c in body.choice if 0 <= c < n_opts))
        if not choice or (len(choice) > 1 and not q.get("allows_multiple_answers")):
            raise HTTPException(400, "Bad choice")
        right = sorted(correct_ids(q))
        is_correct = choice == right
        progress = await load_progress(user["id"], quiz_id)
        order = order_of(progress, len(qs))
        pos = order.index(body.idx) + 1 if body.idx in order else 0
        uid = user["id"]
        added = (await _run(lambda: _sb().rpc("record_quiz_answer", {
            "p_user_id": uid, "p_quiz_id": quiz_id, "p_q_idx": body.idx, "p_choice": choice,
            "p_correct": is_correct, "p_next_idx": pos}).execute())).data
        if added and not is_correct:
            try:
                await _run(lambda: _sb().rpc("record_quiz_mistake", {
                    "p_user_id": uid, "p_quiz_id": quiz_id, "p_q_key": question_key(q), "p_q_index": body.idx,
                    "p_title": title_of(row), "p_question": snapshot(q)}).execute())
            except Exception as e:
                logger.warning(f"[LIBRARY] mistake not recorded for {uid}: {e}")
        return {"is_correct": is_correct, "counted": bool(added), **reveal(q)}

    @router.post("/quiz/{quiz_id}/finish")
    async def finish(quiz_id: str, body: FinishBody, user: Dict = Depends(current_user)):
        row = await load_quiz(quiz_id)
        total = sum(1 for q in questions_of(row) if playable(q))
        progress = await load_progress(user["id"], quiz_id)
        if not progress:
            raise HTTPException(400, "Nothing answered yet")
        if progress.get("finished_at"):
            return {"correct": progress["correct"], "wrong": progress["wrong"], "total": total, "saved": False}
        uid = user["id"]
        now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        upd = await _run(lambda: _sb().table("quiz_progress_simplequiz").update({"finished_at": now_iso})
                         .eq("user_id", uid).eq("quiz_id", quiz_id).is_("finished_at", "null").execute())
        if upd.data:   # only the first finish writes an attempt, even if the button is tapped twice
            await _run(lambda: _sb().table("quiz_attempts").insert({
                "quiz_id": quiz_id, "user_id": uid, "username": user["username"],
                "first_name": user["first_name"] or "Anonymous", "score": progress["correct"],
                "total_questions": total, "time_spent": body.time_spent}).execute())
        return {"correct": progress["correct"], "wrong": progress["wrong"],
                "skipped": max(0, total - progress["correct"] - progress["wrong"]), "total": total,
                "saved": bool(upd.data)}

    @router.post("/quiz/{quiz_id}/reset")
    async def reset(quiz_id: str, body: ResetBody, user: Dict = Depends(current_user)):
        row = await load_quiz(quiz_id)
        n = len(questions_of(row))
        order = list(range(n))
        if body.shuffle:
            random.shuffle(order)
        uid = user["id"]
        now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        await _run(lambda: _sb().table("quiz_progress_simplequiz").upsert({
            "user_id": uid, "quiz_id": quiz_id, "answers": {}, "results": {},
            "q_order": order if body.shuffle else None, "current_idx": 0, "correct": 0, "wrong": 0,
            "started_at": now_iso, "updated_at": now_iso, "finished_at": None,
        }, on_conflict="user_id,quiz_id").execute())
        return {"ok": True}

    @router.get("/mistakes")
    async def mistakes(quiz_id: Optional[str] = None, user: Dict = Depends(current_user)):
        uid = user["id"]

        def q():
            query = (_sb().table("quiz_mistakes_simplequiz")
                     .select("quiz_id,q_key,q_index,quiz_title,question,wrong_count").eq("user_id", uid))
            if quiz_id:
                query = query.eq("quiz_id", quiz_id)
            return query.order("last_wrong_at", desc=True).limit(MISTAKES_LIMIT).execute()
        rows = (await _run(q)).data or []
        items = []
        for r in rows:
            snap = r.get("question") or {}
            if not playable(snap):
                continue
            item = public_question(snap, r.get("q_index") or 0)
            item.update({"quiz_id": r["quiz_id"], "q_key": r["q_key"], "quiz_title": r.get("quiz_title"),
                         "wrong_count": r.get("wrong_count") or 1})
            items.append(item)
        return {"items": items}

    @router.post("/mistakes/answer")
    async def mistake_answer(body: MistakeAnswerBody, user: Dict = Depends(current_user)):
        uid = user["id"]
        r = await _run(lambda: _sb().table("quiz_mistakes_simplequiz")
                       .select("q_index,quiz_title,question").eq("user_id", uid)
                       .eq("quiz_id", body.quiz_id).eq("q_key", body.q_key).limit(1).execute())
        if not r.data:
            raise HTTPException(404, "Already reviewed")
        m = r.data[0]
        q = m.get("question") or {}
        is_correct = sorted(set(body.choice)) == sorted(correct_ids(q))
        if is_correct:   # same as the bot's review: answered right, it leaves the list
            await _run(lambda: _sb().table("quiz_mistakes_simplequiz").delete().eq("user_id", uid)
                       .eq("quiz_id", body.quiz_id).eq("q_key", body.q_key).execute())
        else:
            await _run(lambda: _sb().rpc("record_quiz_mistake", {
                "p_user_id": uid, "p_quiz_id": body.quiz_id, "p_q_key": body.q_key,
                "p_q_index": m.get("q_index") or 0, "p_title": m.get("quiz_title"), "p_question": q}).execute())
        return {"is_correct": is_correct, **reveal(q)}

    @router.post("/quizzes")
    async def create_quiz(body: NewQuizBody, user: Dict = Depends(current_user)):
        """A test the user wrote by hand: no AI, so no charge. Stored like the bot's quizzes,
        so it can be shared, played as polls in the bot and used in group battles."""
        uid = user["id"]
        questions = []
        for i, q in enumerate(body.questions):
            options = [" ".join(o.split())[:300] for o in q.options]
            text = q.question.strip()
            if not text or any(not o for o in options):
                raise HTTPException(400, f"Question {i + 1}: empty text or option")
            if len({o.casefold() for o in options}) != len(options):
                raise HTTPException(400, f"Question {i + 1}: options repeat")
            if q.correct >= len(options):
                raise HTTPException(400, f"Question {i + 1}: no correct answer")
            questions.append({"question": text, "options": options, "correct_answer": options[q.correct]})
        r = await _run(lambda: _sb().table("simplequizzer_users").select("language")
                       .eq("user_id", str(uid)).limit(1).execute())
        if not r.data:   # quizzes_simplequiz.user_id references simplequizzer_users
            raise HTTPException(409, "Start the bot first")
        title = " ".join(body.title.split())
        name = (user["first_name"] or "").strip()
        author = f"{name} (@{user['username']})" if user["username"] else (name or "Unknown")
        quiz_id = str(uuid.uuid4())
        quiz_data = {"title": title, "summary": "", "user_id": uid, "questions": questions,
                     "quiz_time": body.quiz_time, "source": "webapp_manual"}
        await _run(lambda: _sb().table("quizzes_simplequiz").insert({
            "id": quiz_id, "user_id": uid, "quiz_data": quiz_data, "title": title, "summary": "",
            "language": r.data[0].get("language") or "uz", "quiz_time": body.quiz_time,
            "num_questions": len(questions), "author": author}).execute())
        return {"id": quiz_id, "questions": len(questions)}

    return router
