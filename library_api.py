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
import hmac
import logging
import os
import random
import re
import time
import uuid
from typing import Any, Callable, Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile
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
        from supabase_http import make_client     # HTTP/1.1: one connection per thread, not one shared HTTP/2
        _client = make_client(url, key)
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


# ── answer writes off the request path ──────────────────────────────────────────────
# An answer's reveal needs only the (cached) quiz, so /answer replies at once and the
# progress / mistake writes run after it. Writes for one (user, quiz) run in order, and
# every endpoint that reads them (quiz, finish, reset, mistakes) waits for them first.
_writes: Dict[tuple, "asyncio.Task"] = {}


def _queue_write(key: tuple, work: Callable[[], Any]) -> None:
    prev = _writes.get(key)

    async def run():
        if prev is not None:
            try:
                await prev
            except Exception:
                pass
        try:
            await work()
        except Exception as e:
            logger.error(f"[LIBRARY] background write {key} failed: {e}")

    task = asyncio.ensure_future(run())
    _writes[key] = task
    task.add_done_callback(lambda t, k=key: _writes.pop(k, None) if _writes.get(k) is t else None)


async def _settled(*keys: tuple) -> None:
    """Wait (at most 15 s) for the queued writes of these keys."""
    tasks = [_writes[k] for k in keys if k in _writes]
    if tasks:
        await asyncio.wait([asyncio.shield(t) for t in tasks], timeout=15)


async def _settled_user(user_id: int) -> None:
    await _settled(*[k for k in list(_writes) if k[0] == user_id])


def _avtotest_event(row: Dict, user_id: int, event: str, **fields) -> None:
    """Usage row for Avtotest quizzes (avtotest_api); other quizzes and any error: nothing."""
    if not isinstance((row.get("quiz_data") or {}).get("avtotest"), dict):
        return
    try:
        from avtotest_api import log_quiz_event   # lazy: avtotest_api imports this module
        log_quiz_event(row, user_id, event, **fields)
    except Exception as e:
        logger.warning(f"[AVTOTEST] event skipped: {e}")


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


class SplitConfirmBody(BaseModel):
    batch_size: int
    quiz_time: int = 30
    title: str = Field(min_length=1, max_length=300)
    randomize: str = "sequential"


class AiFromFileBody(BaseModel):
    questions: int = 10
    lang: str = "auto"
    quiz_time: int = 30


class TopicJobBody(BaseModel):
    topic: str = Field(min_length=1, max_length=3000)
    questions: int
    lang: str = "auto"
    quiz_time: int = 30


# ── "Yaratish": AI quiz from a topic or a file, generated by the bot ────────────────
# The bot claims rows of webapp_jobs_simplequiz (bot repo: src/webapp_jobs.py,
# migrations/2026-12-13_webapp_jobs.sql) and charges with its own rules; the numbers
# below only drive the screen and an early "not enough balance" answer.
# An uploaded file is sent into the user's chat with the bot and the job keeps its
# file_id: the bot downloads it from Telegram, so Supabase stores and serves nothing.
MAX_UPLOAD_BYTES = 15 * 1024 * 1024            # the chat's limit
UPLOAD_EXTS = {"pdf", "docx", "doc", "txt", "xlsx", "xls", "rtf", "odt"}
QUESTION_COUNTS = [5, 10, 15, 20, 25, 30]
PREMIUM_COUNTS = [40, 50]
QUIZ_LANGS = {"auto", "uz", "ru", "en", "de", "fr", "es", "ar", "ko", "zh", "hi", "bn", "ur"}
PRICE_SMALL_UZS, PRICE_LARGE_UZS, PRICE_SMALL_MAX = 3000, 4000, 20   # bot: src/pricing.py
FREE_QUIZZES_BEFORE_PAYMENT = 3                                     # bot: main.py
PREMIUM_DAILY_FREE = 3                                              # bot: handlers/premium.py
MAX_ACTIVE_JOBS = 2


def _price_uzs(n: int) -> int:
    return PRICE_SMALL_UZS if n <= PRICE_SMALL_MAX else PRICE_LARGE_UZS


def _dt(value) -> Optional["datetime"]:
    from datetime import datetime, timezone
    if not value:
        return None
    try:
        d = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _free_state(row: Dict) -> Dict:
    """Mirror of the bot's get_quiz_gate: the first quizzes are free, then premium users get
    a daily allowance, everyone else pays from the balance."""
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    end = _dt(row.get("subscription_end"))
    premium = bool(end and end > now)
    intro_left = max(0, FREE_QUIZZES_BEFORE_PAYMENT - int(row.get("total_quizzes") or 0))
    daily_left = 0
    if premium:
        last = _dt(row.get("last_free_quiz_reset"))
        used = 0 if (last is None or last.date() < now.date()) else int(row.get("daily_free_quizzes_used") or 0)
        daily_left = max(0, PREMIUM_DAILY_FREE - used)
    return {"premium": premium, "intro_left": intro_left, "daily_left": daily_left,
            "free_now": intro_left > 0 or daily_left > 0}


# ── routes ────────────────────────────────────────────────────────────────────────────

# ── 📚 Collections (a split quiz's parts under one link, bot: handlers/quiz_collections.py) ──
# The bot's col_<id> link and its "📱 Ilovada ochish" button open /app/?s=c_<id>.
# A collection someone else made shows in my library once I opened it in the bot: the bot
# logs an 'open' row in quiz_collection_events for every col_ link (migration
# 2027-01-03_collection_events_user.sql indexes those rows by user).
_COLLECTION_ID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
COLLECTION_MAX_PARTS = 200
OPENED_EVENTS_LIMIT = 200


def is_collection_id(value: str) -> bool:
    return bool(value) and bool(_COLLECTION_ID.match(value))


def part_sizes_of(row: Dict, counts: Dict[str, int]) -> List[int]:
    """Questions per part: the stored part_sizes, else each quiz's num_questions (older rows)."""
    ids = [str(x) for x in (row.get("part_ids") or [])][:COLLECTION_MAX_PARTS]
    sizes = row.get("part_sizes")
    if isinstance(sizes, list) and len(sizes) == len(row.get("part_ids") or []):
        return [int(x or 0) for x in sizes[:COLLECTION_MAX_PARTS]]
    return [int(counts.get(pid) or 0) for pid in ids]


def part_topics_of(row: Dict) -> Optional[List[Dict]]:
    """📑 For a file split by topic (bot repo: handlers/quiz_topics.py), per part:
    {"i": topic index, "topic": name, "tn": part number inside the topic, "tparts": its parts}.
    The name "" = questions above the first topic line. None: no topics (fewer than 2)."""
    names = row.get("part_topics")
    if not isinstance(names, list) or len(names) != len(row.get("part_ids") or []):
        return None
    out: List[Dict] = []
    for name in (str(x or "") for x in names[:COLLECTION_MAX_PARTS]):
        last = out[-1] if out else None
        if last and last["topic"] == name:
            out.append({"i": last["i"], "topic": name, "tn": last["tn"] + 1})
        else:
            out.append({"i": last["i"] + 1 if last else 0, "topic": name, "tn": 1})
    if not out or out[-1]["i"] == 0:
        return None
    counts: Dict[int, int] = {}
    for x in out:
        counts[x["i"]] = x["tn"]
    for x in out:
        x["tparts"] = counts[x["i"]]
    return out


def best_percents(attempts: List[Dict]) -> Dict[str, int]:
    """{quiz_id: best %} from quiz_attempts rows (the bot's collection menu uses the same)."""
    best: Dict[str, int] = {}
    for a in attempts or []:
        total = a.get("total_questions") or 0
        if not total:
            continue
        pct = round((a.get("score") or 0) * 100 / total)
        qid = str(a.get("quiz_id"))
        best[qid] = max(best.get(qid, 0), pct)
    return best


def collection_view(row: Dict, user_id: int, sizes: List[int],
                    progress: Dict[str, Dict], best: Dict[str, int]) -> Dict:
    """The collection screen: every part with my state, and the part to go on with
    (one I started first, else the first one not done). With topics every part has its place
    in them, and the question numbers start again in every topic."""
    topics = part_topics_of(row)
    ids = [str(x) for x in (row.get("part_ids") or [])][:COLLECTION_MAX_PARTS]
    parts, start = [], 1
    for n, (pid, size) in enumerate(zip(ids, sizes), 1):
        p = progress.get(pid) or {}
        place = topics[n - 1] if topics else None
        if place and place["tn"] == 1:
            start = 1
        answered = len(p.get("answers") or {})
        if size:
            answered = min(answered, size)
        parts.append({
            "quiz_id": pid, "n": n, "size": size,
            "from": start if size else None, "to": start + size - 1 if size else None,
            "answered": answered, "best": best.get(pid),
            "done": pid in best or bool(p.get("finished_at")),
            **(place or {}),
        })
        start += size
    done = [x for x in parts if x["done"]]
    scored = [x["best"] for x in done if x["best"] is not None]
    nxt = (next((x for x in parts if not x["done"] and x["answered"]), None)
           or next((x for x in parts if not x["done"]), None))
    return {
        "id": row["id"], "title": row.get("title") or "Quiz",
        "total": row.get("total_questions") or sum(sizes),
        "time_per_question": row.get("quiz_time") or 30,
        "is_owner": row.get("user_id") == user_id,
        "parts": parts, "done": len(done), "topics": topics[-1]["i"] + 1 if topics else 0,
        "avg": round(sum(scored) / len(scored)) if scored else None,
        "next": nxt["quiz_id"] if nxt else None,
    }


def part_position(row: Dict, quiz_id: str) -> Optional[Dict]:
    """Where a quiz sits in its collection, for the result screen's "next part"."""
    ids = [str(x) for x in (row.get("part_ids") or [])][:COLLECTION_MAX_PARTS]
    if quiz_id not in ids:
        return None
    n = ids.index(quiz_id) + 1
    topics = part_topics_of(row)
    return {"id": row["id"], "title": row.get("title") or "Quiz", "n": n, "parts": len(ids),
            "next": ids[n] if n < len(ids) else None,
            "place": topics[n - 1] if topics else None,
            "next_place": topics[n] if topics and n < len(ids) else None}


def opened_ids(events: List[Dict], skip: set, limit: int) -> List[str]:
    """Collection ids from my newest 'open' events, newest first, no repeats, minus mine."""
    out: List[str] = []
    for e in events or []:
        cid = e.get("collection_id")
        if cid and cid not in skip and cid not in out:
            out.append(cid)
            if len(out) >= limit:
                break
    return out


def collection_item(c: Dict, mine: bool) -> Dict:
    topics = part_topics_of(c)
    return {"id": c["id"], "title": c["title"], "total": c["total_questions"],
            "parts": c["part_ids"], "created_at": c["created_at"], "mine": mine,
            "topics": topics[-1]["i"] + 1 if topics else 0}


def verify_app_token(token: str, signers: List[str]) -> Optional[dict]:
    """The bot's "📱 Ilovada ochish" keyboard button may open the app without initData, so its
    URL carries "<user id>.<expires>.<hmac>" (bot repo: src/mini_app.py app_token)."""
    try:
        uid_s, exp_s, sig = token.split(".")
        uid, exp = int(uid_s), int(exp_s)
    except (ValueError, AttributeError):
        return None
    if exp < time.time() or len(sig) != 32:
        return None
    msg = f"{uid}.{exp}".encode()
    for bot_token in signers:
        key = hashlib.sha256(b"sq-app-token:" + bot_token.encode()).digest()
        if hmac.compare_digest(hmac.new(key, msg, hashlib.sha256).hexdigest()[:32], sig):
            return {"id": uid, "_bot_token": bot_token}
    return None


def make_auth(verify_init_data: Callable[[str], Optional[dict]], signers: List[str],
              allow_unverified: bool) -> Callable:
    """FastAPI dependency: the verified user, from `tma <initData>` or `tok <app token>`."""
    async def current_user(authorization: str = Header(default="")) -> Dict:
        scheme, _, data = authorization.partition(" ")
        scheme = scheme.lower()
        user = None
        if scheme == "tma":
            user = verify_init_data(data)
        elif scheme == "tok":
            user = verify_app_token(data, signers)
        elif allow_unverified and scheme == "dev" and data.isdigit():
            user = {"id": int(data), "first_name": "Dev"}
        if user is None:
            raise HTTPException(401, "Open the app from the bot in Telegram")
        return {"id": int(user["id"]), "first_name": str(user.get("first_name") or "")[:64],
                "username": str(user.get("username") or "")[:64],
                "language_code": str(user.get("language_code") or "")[:8],
                "_bot_token": user.get("_bot_token") or ""}      # the bot that opened the app
    return current_user


def build_router(current_user: Callable) -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.get("/me")
    async def me(user: Dict = Depends(current_user)):
        r = await _run(lambda: _sb().table("simplequizzer_users").select("balance,language,is_premium,first_name")
                       .eq("user_id", str(user["id"])).limit(1).execute())
        row = r.data[0] if r.data else {}
        lang = row.get("language") or user["language_code"][:2] or "uz"
        first = False
        if row:
            import game_api
            game_api.app_opened(user["id"])
            first = await game_api.first_visit(user["id"])
        return {"id": user["id"], "first_name": user["first_name"] or str(row.get("first_name") or "")[:64],
                "language": lang if lang in ("uz", "ru", "en") else "uz",
                "balance_uzs": int((row.get("balance") or 0) // 100),
                "is_premium": bool(row.get("is_premium")), "registered": bool(row),
                "first_visit": first}

    @router.get("/library")
    async def library(user: Dict = Depends(current_user)):
        uid = user["id"]
        await _settled_user(uid)
        lib = await _run(lambda: _sb().rpc("library_quizzes", {"p_user_id": uid, "p_limit": LIBRARY_LIMIT}).execute())
        cols = await _run(lambda: _sb().table("quiz_collections_simplequiz")
                          .select("id,title,total_questions,part_ids,part_topics,created_at")
                          .eq("user_id", uid).order("created_at", desc=True).limit(LIBRARY_LIMIT).execute())
        own = cols.data or []
        opened = await _opened_collections(uid, {c["id"] for c in own})
        tests = lib.data or []
        cont = next((t for t in tests if t["answered"] and not t["finished_at"]
                     and t["answered"] < t["total"]), None)
        return {
            "continue": cont,
            "tests": tests,
            "collections": [collection_item(c, True) for c in own] + [collection_item(c, False) for c in opened],
            "mistakes_total": sum(t["mistakes"] or 0 for t in tests),
        }

    async def _opened_collections(uid: int, own_ids: set) -> List[Dict]:
        """Others' collections I opened in the bot, newest first. [] on any error: the library
        still loads without them."""
        try:
            ev = await _run(lambda: _sb().table("quiz_collection_events").select("collection_id")
                            .eq("user_id", uid).eq("event", "open")
                            .order("created_at", desc=True).limit(OPENED_EVENTS_LIMIT).execute())
            ids = opened_ids(ev.data or [], own_ids, LIBRARY_LIMIT)
            if not ids:
                return []
            r = await _run(lambda: _sb().table("quiz_collections_simplequiz")
                           .select("id,title,total_questions,part_ids,part_topics,created_at").in_("id", ids).execute())
            by_id = {c["id"]: c for c in (r.data or [])}
            return [by_id[i] for i in ids if i in by_id]
        except Exception as e:
            logger.warning(f"[LIBRARY] opened collections: {e}")
            return []

    @router.get("/collection/{collection_id}")
    async def get_collection(collection_id: str, user: Dict = Depends(current_user)):
        if not is_collection_id(collection_id):
            raise HTTPException(404, "not found")
        uid = user["id"]
        await _settled_user(uid)
        r = await _run(lambda: _sb().table("quiz_collections_simplequiz")
                       .select("id,user_id,title,part_ids,part_sizes,part_topics,quiz_time,total_questions")
                       .eq("id", collection_id).limit(1).execute())
        row = (r.data or [None])[0]
        ids = [str(x) for x in ((row or {}).get("part_ids") or [])][:COLLECTION_MAX_PARTS]
        if not row or not ids:
            raise HTTPException(404, "not found")

        sizes_known = isinstance(row.get("part_sizes"), list) and len(row["part_sizes"]) == len(row["part_ids"])

        async def counts():
            if sizes_known:
                return {}
            q = await _run(lambda: _sb().table("quizzes_simplequiz").select("id,num_questions").in_("id", ids).execute())
            return {str(x["id"]): x.get("num_questions") or 0 for x in (q.data or [])}

        async def progress():
            q = await _run(lambda: _sb().table("quiz_progress_simplequiz").select("quiz_id,answers,finished_at")
                           .eq("user_id", uid).in_("quiz_id", ids).execute())
            return {str(x["quiz_id"]): x for x in (q.data or [])}

        async def attempts():
            q = await _run(lambda: _sb().table("quiz_attempts").select("quiz_id,score,total_questions")
                           .eq("user_id", uid).in_("quiz_id", ids).limit(5000).execute())
            return best_percents(q.data or [])

        c, p, b = await asyncio.gather(counts(), progress(), attempts())
        return collection_view(row, uid, part_sizes_of(row, c), p, b)

    @router.get("/quiz/{quiz_id}/collection")
    async def quiz_collection(quiz_id: str, user: Dict = Depends(current_user)):
        """{"collection": {id, title, n, parts, next} | null}: null for a quiz in no collection."""
        if not 0 < len(quiz_id) <= 64:
            return {"collection": None}
        try:
            r = await _run(lambda: _sb().rpc("find_collection_for_part", {"p_quiz_id": quiz_id}).execute())
        except Exception as e:
            logger.warning(f"[LIBRARY] collection of {quiz_id}: {e}")
            return {"collection": None}
        row = (r.data or [None])[0]
        return {"collection": part_position(row, quiz_id) if row else None}

    @router.get("/quiz/{quiz_id}")
    async def get_quiz(quiz_id: str, user: Dict = Depends(current_user)):
        await _settled((user["id"], quiz_id))
        row = await load_quiz(quiz_id)
        qs = questions_of(row)
        progress = await load_progress(user["id"], quiz_id)
        order = order_of(progress, len(qs))
        answers = (progress or {}).get("answers") or {}
        if progress is None:     # first open of this quiz by this user
            _avtotest_event(row, user["id"], "ticket")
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
        uid = user["id"]

        async def save():
            progress = await load_progress(uid, quiz_id)
            order = order_of(progress, len(qs))
            pos = order.index(body.idx) + 1 if body.idx in order else 0
            added = (await _run(lambda: _sb().rpc("record_quiz_answer", {
                "p_user_id": uid, "p_quiz_id": quiz_id, "p_q_idx": body.idx, "p_choice": choice,
                "p_correct": is_correct, "p_next_idx": pos}).execute())).data
            if added:      # 🔥 streak / 🏆 board / 🎮 XP: each answer once (game_api, profile_api)
                import game_api
                avt = isinstance((row.get("quiz_data") or {}).get("avtotest"), dict)
                game_api.answer_later(uid, is_correct, quiz_id if avt else None)
            if added and not is_correct:
                try:
                    await _run(lambda: _sb().rpc("record_quiz_mistake", {
                        "p_user_id": uid, "p_quiz_id": quiz_id, "p_q_key": question_key(q),
                        "p_q_index": body.idx, "p_title": title_of(row), "p_question": snapshot(q)}).execute())
                except Exception as e:
                    logger.warning(f"[LIBRARY] mistake not recorded for {uid}: {e}")
        _queue_write((uid, quiz_id), save)
        return {"is_correct": is_correct, **reveal(q)}

    @router.post("/quiz/{quiz_id}/finish")
    async def finish(quiz_id: str, body: FinishBody, user: Dict = Depends(current_user)):
        await _settled((user["id"], quiz_id))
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
            _avtotest_event(row, uid, "finish", score=progress["correct"], total=total)
            import game_api
            from avtotest_api import exam_passed, meta_of
            meta = meta_of(row) or {}
            game_api.finish_later(uid, progress["correct"], total,
                                  bool(meta.get("exam")) and exam_passed(progress["correct"], total))
        out = {"correct": progress["correct"], "wrong": progress["wrong"],
               "skipped": max(0, total - progress["correct"] - progress["wrong"]), "total": total,
               "saved": bool(upd.data)}
        if upd.data:   # 🎓 attestation test: stored once, with the score card's numbers (attestation_api)
            from attestation_api import record_finish
            att = await record_finish(row, uid, quiz_id, progress, total)
            if att:
                out["attestation"] = att
        return out

    @router.post("/quiz/{quiz_id}/reset")
    async def reset(quiz_id: str, body: ResetBody, user: Dict = Depends(current_user)):
        await _settled((user["id"], quiz_id))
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
        await _settled_user(uid)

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

        async def save():
            if is_correct:   # same as the bot's review: answered right, it leaves the list
                gone = await _run(lambda: _sb().table("quiz_mistakes_simplequiz").delete().eq("user_id", uid)
                                  .eq("quiz_id", body.quiz_id).eq("q_key", body.q_key).execute())
                if gone.data:   # a double tap deletes nothing the second time: counted once
                    import game_api
                    game_api.mistake_fixed_later(uid)
            else:
                await _run(lambda: _sb().rpc("record_quiz_mistake", {
                    "p_user_id": uid, "p_quiz_id": body.quiz_id, "p_q_key": body.q_key,
                    "p_q_index": m.get("q_index") or 0, "p_title": m.get("quiz_title"),
                    "p_question": q}).execute())
        _queue_write((uid, "mistakes"), save)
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
        import game_api
        game_api.created_later(uid)
        return {"id": quiz_id, "questions": len(questions)}

    # ── Yaratish ──────────────────────────────────────────────────────────────────────

    async def _account(uid: int) -> Dict:
        r = await _run(lambda: _sb().table("simplequizzer_users")
                       .select("balance,total_quizzes,subscription_end,daily_free_quizzes_used,"
                               "last_free_quiz_reset,quiz_questions,quiz_time,language")
                       .eq("user_id", str(uid)).limit(1).execute())
        if not r.data:
            raise HTTPException(409, "Start the bot first")
        return r.data[0]

    async def _check_new_job(uid: int, questions: int, lang: str, quiz_time: int) -> None:
        row = await _account(uid)
        free = _free_state(row)
        allowed = QUESTION_COUNTS + (PREMIUM_COUNTS if free["premium"] else [])
        if questions not in allowed:
            raise HTTPException(400, "Unsupported number of questions")
        if lang not in QUIZ_LANGS:
            raise HTTPException(400, "Unsupported language")
        if not 5 <= quiz_time <= 300:
            raise HTTPException(400, "Unsupported time")
        if not free["free_now"] and int(row.get("balance") or 0) < _price_uzs(questions) * 100:
            raise HTTPException(402, "insufficient_balance")
        active = await _run(lambda: _sb().table("webapp_jobs_simplequiz").select("id", count="exact")
                            .eq("user_id", uid).in_("status", ["queued", "processing"]).execute())
        if (active.count or 0) >= MAX_ACTIVE_JOBS:
            raise HTTPException(429, "Too many quizzes in progress")

    async def _insert_job(fields: Dict) -> str:
        r = await _run(lambda: _sb().table("webapp_jobs_simplequiz").insert(fields).execute())
        return r.data[0]["id"]

    _CAPTION = {"uz": "📎 Ilovadan yuklandi, quiz tayyorlanmoqda",
                "ru": "📎 Загружено из приложения, квиз готовится",
                "en": "📎 Uploaded from the app, the quiz is being made"}

    async def _send_to_chat(user: Dict, name: str, data: bytes, content_type: Optional[str]) -> str:
        """sendDocument into the user's chat with the bot that opened the app -> file_id."""
        token = user.get("_bot_token")
        if not token:                         # dev login: no bot to send with
            raise HTTPException(503, "Uploads need the app opened from the bot")
        import httpx
        lang = (user.get("language_code") or "uz")[:2]
        async with httpx.AsyncClient(timeout=60) as client:
            r = await client.post(
                f"https://api.telegram.org/bot{token}/sendDocument",
                data={"chat_id": str(user["id"]), "caption": _CAPTION.get(lang, _CAPTION["uz"]),
                      "disable_notification": "true"},
                files={"document": (name, data, content_type or "application/octet-stream")})
        body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        doc = (body.get("result") or {}).get("document") or {}
        if not body.get("ok") or not doc.get("file_id"):
            logger.warning(f"[CREATE] sendDocument failed for {user['id']}: {body.get('description') or r.status_code}")
            raise HTTPException(502, "Could not hand the file to the bot")
        return doc["file_id"]

    @router.get("/create/options")
    async def create_options(user: Dict = Depends(current_user)):
        row = await _account(user["id"])
        free = _free_state(row)
        default_n = int(row.get("quiz_questions") or 10)
        return {
            "balance_uzs": int((row.get("balance") or 0) // 100),
            "premium": free["premium"],
            "free_now": free["free_now"],
            "intro_left": free["intro_left"],
            "daily_left": free["daily_left"],
            "counts": QUESTION_COUNTS + (PREMIUM_COUNTS if free["premium"] else []),
            "default_questions": default_n if default_n in QUESTION_COUNTS else 10,
            "default_time": int(row.get("quiz_time") or 30),
            "language": row.get("language") if row.get("language") in ("uz", "ru", "en") else "uz",
            "price_small_uzs": PRICE_SMALL_UZS, "price_large_uzs": PRICE_LARGE_UZS,
            "price_small_max": PRICE_SMALL_MAX,
            "max_upload_mb": MAX_UPLOAD_BYTES // (1024 * 1024),
            "exts": sorted(UPLOAD_EXTS),
        }

    @router.post("/create/topic")
    async def create_topic(body: TopicJobBody, user: Dict = Depends(current_user)):
        topic = " ".join(body.topic.split())
        if len(topic) < 5:
            raise HTTPException(400, "Topic is too short")
        await _check_new_job(user["id"], body.questions, body.lang, body.quiz_time)
        job_id = await _insert_job({"user_id": user["id"], "kind": "topic", "topic": topic,
                                    "num_questions": body.questions, "quiz_lang": body.lang,
                                    "quiz_time": body.quiz_time})
        return {"job_id": job_id}

    @router.post("/create/file")
    async def create_file(file: UploadFile = File(...), questions: int = Form(...),
                          lang: str = Form("auto"), quiz_time: int = Form(30),
                          user: Dict = Depends(current_user)):
        name = (file.filename or "file").strip()[-120:]
        ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
        if ext not in UPLOAD_EXTS:
            raise HTTPException(415, "Unsupported file type")
        await _check_new_job(user["id"], questions, lang, quiz_time)
        data = await file.read(MAX_UPLOAD_BYTES + 1)
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "File is too large")
        if not data:
            raise HTTPException(400, "Empty file")
        file_id = await _send_to_chat(user, name, data, file.content_type)
        job_id = await _insert_job({"user_id": user["id"], "kind": "file", "tg_file_id": file_id,
                                    "file_name": name, "num_questions": questions,
                                    "quiz_lang": lang, "quiz_time": quiz_time})
        return {"job_id": job_id}

    # ── "Fayldan quiz" = the chat's "📂 Fayldan quiz tuzish" (split into parts) ───────────

    SPLIT_MAX_BYTES = 20 * 1024 * 1024        # the chat's split limit (Telegram's download cap)
    RANDOMIZE = {"overall", "sequential", "questions_only", "answers_only", "each_start"}
    TIMES = {15, 30, 45, 60, 90, 120}

    async def _own_job(job_id: str, uid: int) -> Dict:
        try:
            uuid.UUID(job_id)
        except ValueError:
            raise HTTPException(404, "Not found")
        r = await _run(lambda: _sb().table("webapp_jobs_simplequiz").select("*")
                       .eq("id", job_id).eq("user_id", uid).limit(1).execute())
        if not r.data:
            raise HTTPException(404, "Not found")
        return r.data[0]

    @router.post("/split/file")
    async def split_file(file: UploadFile = File(...), user: Dict = Depends(current_user)):
        name = (file.filename or "file").strip()[-120:]
        ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
        if ext not in UPLOAD_EXTS:
            raise HTTPException(415, "Unsupported file type")
        await _account(user["id"])                                    # 409 if not registered
        active = await _run(lambda: _sb().table("webapp_jobs_simplequiz").select("id", count="exact")
                            .eq("user_id", user["id"]).in_("status", ["queued", "processing"]).execute())
        if (active.count or 0) >= MAX_ACTIVE_JOBS:
            raise HTTPException(429, "Too many quizzes in progress")
        data = await file.read(SPLIT_MAX_BYTES + 1)
        if len(data) > SPLIT_MAX_BYTES:
            raise HTTPException(413, "File is too large")
        if not data:
            raise HTTPException(400, "Empty file")
        file_id = await _send_to_chat(user, name, data, file.content_type)
        job_id = await _insert_job({"user_id": user["id"], "kind": "split", "stage": "parse",
                                    "tg_file_id": file_id, "file_name": name})
        return {"job_id": job_id}

    @router.post("/split/{job_id}/confirm")
    async def split_confirm(job_id: str, body: SplitConfirmBody, user: Dict = Depends(current_user)):
        job = await _own_job(job_id, user["id"])
        res = job.get("result") or {}
        if job["kind"] != "split" or job["status"] != "parsed" or not res.get("total"):
            raise HTTPException(409, "Not ready")
        if body.batch_size not in {x["size"] for x in res.get("sizes") or []}:
            raise HTTPException(400, "Unsupported part size")
        if body.quiz_time not in TIMES or body.randomize not in RANDOMIZE:
            raise HTTPException(400, "Unsupported option")
        title = " ".join(body.title.split())
        if len(title) < 3:
            raise HTTPException(400, "Title is too short")
        row = await _account(user["id"])
        if int(row.get("balance") or 0) < int(res.get("price_uzs") or 0) * 100:
            raise HTTPException(402, "insufficient_balance")
        await _run(lambda: _sb().table("webapp_jobs_simplequiz").update({
            "stage": "build", "status": "queued", "error": None,
            "options": {"batch_size": body.batch_size, "quiz_time": body.quiz_time,
                        "title": title[:200], "randomize": body.randomize},
        }).eq("id", job_id).eq("status", "parsed").execute())
        return {"job_id": job_id}

    @router.post("/split/{job_id}/ai")
    async def split_to_ai(job_id: str, body: AiFromFileBody, user: Dict = Depends(current_user)):
        """No ready questions in the file: make an AI quiz from its text instead (the chat's tip)."""
        job = await _own_job(job_id, user["id"])
        if job["kind"] != "split" or job["status"] != "failed" or job.get("error") != "no_questions":
            raise HTTPException(409, "Not available")
        await _check_new_job(user["id"], body.questions, body.lang, body.quiz_time)
        new_id = await _insert_job({"user_id": user["id"], "kind": "file", "tg_file_id": job["tg_file_id"],
                                    "file_name": job.get("file_name"), "num_questions": body.questions,
                                    "quiz_lang": body.lang, "quiz_time": body.quiz_time})
        return {"job_id": new_id}

    @router.get("/create/jobs/{job_id}")
    async def create_job(job_id: str, user: Dict = Depends(current_user)):
        try:
            uuid.UUID(job_id)
        except ValueError:
            raise HTTPException(404, "Not found")
        r = await _run(lambda: _sb().table("webapp_jobs_simplequiz")
                       .select("status,error,quiz_id,kind,stage,num_questions,result,created_at")
                       .eq("id", job_id).eq("user_id", user["id"]).limit(1).execute())
        if not r.data:
            raise HTTPException(404, "Not found")
        return r.data[0]

    return router
