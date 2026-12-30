"""🎓 Teacher attestation in the Mini App (bot repo ADR 0025, handlers/attestation.py).

GET  /api/att      what the screen needs: subjects, sections with sizes and price, whether the next
                   test is free, balance, the saved subject + category and "Mening natijalarim".
POST /api/att/pack buy the 🎟 teacher pack from the balance (bot repo src/att_pack.py): 5 tests for
                   10,000 so'm. Short of it: the choice is kept 3 days and the bot buys the pack
                   at the next test once the balance is enough (same as the bot's button).
POST /api/att/job  queue a test: a webapp_jobs_simplequiz row of kind 'attestation' with topic
                   "subject|category|section". The bot (src/webapp_jobs.py -> attestation.process_job)
                   charges with the chat's rules (first test free, premium daily, else balance),
                   generates, saves; the app follows it with GET /api/create/jobs/{id}.
After the test, library_api's finish calls record_finish(): the score is computed here from the
stored progress (never from the client), the subject/category/section come from the quiz itself
inside att_record (bot repo migrations/2027-01-09_attestation_pro.sql).

The lists below mirror the bot (SUBJECTS, CATEGORIES, SECTIONS, MOCK_PARTS); the bot validates
the job again, so a drift fails the job instead of making a wrong test.
"""
import logging
from typing import Any, Callable, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

import game_api as g
import library_api as lib

logger = logging.getLogger(__name__)

SUBJECTS: Dict[str, tuple] = {   # key -> (uz, ru, en), same order as the bot's grid
    "math": ("Matematika", "Математика", "Mathematics"),
    "ona": ("Ona tili va adabiyot", "Узбекский язык и литература", "Uzbek language & literature"),
    "eng": ("Ingliz tili", "Английский язык", "English"),
    "rus": ("Rus tili va adabiyot", "Русский язык и литература", "Russian language & literature"),
    "hist": ("Tarix", "История", "History"),
    "bio": ("Biologiya", "Биология", "Biology"),
    "chem": ("Kimyo", "Химия", "Chemistry"),
    "phys": ("Fizika", "Физика", "Physics"),
    "geo": ("Geografiya", "География", "Geography"),
    "info": ("Informatika", "Информатика", "Computer science"),
    "prim": ("Boshlang'ich ta'lim", "Начальное образование", "Primary education"),
    "huquq": ("Huquq / Tarbiya", "Право / Воспитание", "Law / Upbringing"),
    "jt": ("Jismoniy tarbiya", "Физическая культура", "Physical education"),
    "mus": ("Musiqa madaniyati", "Музыкальная культура", "Music"),
    "art": ("Tasviriy san'at", "ИЗО и черчение", "Fine arts & drawing"),
    "tex": ("Texnologiya", "Технология", "Technology"),
    "iqt": ("Iqtisod asoslari", "Основы экономики", "Economics basics"),
    "chqbt": ("CHQBT (chaqiruvgacha)", "Допризывная подготовка", "Pre-conscription"),
    "davlat": ("O'zbek tili (davlat)", "Узбекский (гос. язык)", "Uzbek (state language)"),
    "ruschet": ("Rus tili (chet tili)", "Русский как иностранный", "Russian (foreign lang.)"),
    "nem": ("Nemis tili", "Немецкий язык", "German"),
    "fra": ("Fransuz tili", "Французский язык", "French"),
    "psix": ("Maktab psixologi", "Школьный психолог", "School psychologist"),
    "defekt": ("Defektolog / logoped", "Дефектолог / логопед", "Special ed / speech"),
    "mtt": ("Tarbiyachi (MTT)", "Воспитатель (ДОУ)", "Preschool teacher"),
    "mttdir": ("Dir. o'rinbosari (MTT)", "Зам. директора (ДОУ)", "Preschool deputy head"),
    "mttpsix": ("Psixolog (MTT)", "Психолог (ДОУ)", "Preschool psychologist"),
    "mttdef": ("Defektolog (MTT)", "Дефектолог (ДОУ)", "Preschool special ed"),
    "mttlogo": ("Logoped (MTT)", "Логопед (ДОУ)", "Preschool speech therapy"),
    "mttjt": ("Jismoniy tarbiya (MTT)", "Физкультура (ДОУ)", "Preschool PE"),
    "mttmus": ("Musiqa rahbari (MTT)", "Муз. руководитель (ДОУ)", "Preschool music"),
}
CATEGORIES = ("oliy", "birinchi", "ikkinchi", "mutaxassis")
SECTIONS = {"mock": (50, 70), "subject": (20, 60), "standard": (10, 60), "pedagogy": (10, 90)}
MOCK_PARTS = (("subject", 35), ("standard", 5), ("pedagogy", 10))
PART_KEYS = tuple(k for k, _ in MOCK_PARTS)
POINTS_PER_QUESTION = 2
THRESHOLDS = {"oliy": [80], "birinchi": [70, 80], "ikkinchi": [60, 70], "mutaxassis": [55, 60]}
FREE_TABLE = "attestation_free_simplequiz"
PACK_TESTS, PACK_UZS = 5, 10_000      # bot repo src/att_pack.py; the database checks the balance
VERDICTS = {"keep_oliy", "down_birinchi", "up_oliy", "keep_birinchi", "down_ikkinchi", "up_birinchi",
            "keep_ikkinchi", "down_mutaxassis", "up_ikkinchi", "keep_post", "fail"}


class AttJobBody(BaseModel):
    subject: str = Field(min_length=1, max_length=16)
    category: str = Field(min_length=1, max_length=16)
    section: str = Field(min_length=1, max_length=16)


# ── output shaping: only known keys and bounded numbers leave the server ────────────────

def _int(x, lo: int = 0, hi: int = 100000) -> int:
    try:
        return max(lo, min(hi, int(x or 0)))
    except (TypeError, ValueError):
        return lo


def _next(n: Any) -> Optional[Dict]:
    if not isinstance(n, dict) or n.get("verdict") not in VERDICTS:
        return None
    return {"score": _int(n.get("score"), 0, 100), "gap": _int(n.get("gap"), 0, 100), "verdict": n["verdict"]}


def _sections(s: Any) -> Optional[Dict]:
    if not isinstance(s, dict):
        return None
    out = {}
    for k in PART_KEYS:
        v = s.get(k)
        if isinstance(v, list) and len(v) == 2:
            of = _int(v[1], 0, 200)
            out[k] = [min(_int(v[0], 0, 200), of), of]
    return out or None


def public_result(r: Any) -> Optional[Dict]:
    if not isinstance(r, dict) or r.get("subject") not in SUBJECTS or r.get("section") not in SECTIONS:
        return None
    return {
        "subject": r["subject"], "category": r.get("category") if r.get("category") in CATEGORIES else None,
        "section": r["section"], "correct": _int(r.get("correct")), "total": _int(r.get("total")),
        "points": _int(r.get("points")), "max_points": _int(r.get("max_points")),
        "score": _int(r.get("score"), 0, 100),
        "verdict": r.get("verdict") if r.get("verdict") in VERDICTS else None, "next": _next(r.get("next")),
        "last": _int(r["last"], 0, 100) if r.get("last") is not None else None,
        "best": _int(r.get("best"), 0, 100), "record": bool(r.get("record")),
        "sections": _sections(r.get("sections")),
    }


def public_progress(p: Any) -> Dict:
    p = p if isinstance(p, dict) else {}
    groups: List[Dict] = []
    for x in (p.get("groups") or [])[:40]:
        if not isinstance(x, dict) or x.get("subject") not in SUBJECTS or x.get("section") not in SECTIONS:
            continue
        groups.append({"subject": x["subject"], "section": x["section"], "tests": _int(x.get("tests")),
                       "best": _int(x.get("best"), 0, 100), "avg": _int(x.get("avg"), 0, 100),
                       "last": _int(x.get("last"), 0, 100),
                       "trend": [_int(v, 0, 100) for v in (x.get("trend") or [])][-8:],
                       "verdict": x.get("verdict") if x.get("verdict") in VERDICTS else None,
                       "next": _next(x.get("next"))})
    recent = [{"subject": x["subject"], "section": x["section"], "score": _int(x.get("score"), 0, 100),
               "at": str(x.get("at") or "")[:32]}
              for x in (p.get("recent") or [])[:5]
              if isinstance(x, dict) and x.get("subject") in SUBJECTS and x.get("section") in SECTIONS]
    return {"tests": _int(p.get("tests")), "groups": groups, "recent": recent}


def profile_of(p: Any) -> Optional[Dict]:
    prof = (p or {}).get("profile") if isinstance(p, dict) else None
    if isinstance(prof, dict) and prof.get("subject") in SUBJECTS and prof.get("category") in CATEGORIES:
        return {"subject": prof["subject"], "category": prof["category"]}
    return None


# ── finish: per-section score of a mock exam from the stored answers ────────────────────

def sections_from_results(questions: List[Dict], results: Dict) -> Optional[Dict]:
    out: Dict[str, list] = {}
    for i, q in enumerate(questions):
        sec = q.get("att_section") if isinstance(q, dict) else None
        if sec not in PART_KEYS or not lib.playable(q):
            continue
        cell = out.setdefault(sec, [0, 0])
        cell[1] += 1
        if (results or {}).get(str(i)) is True:
            cell[0] += 1
    return out or None


def is_attestation(row: Dict) -> bool:
    m = (row.get("quiz_data") or {}).get("attestation")
    return isinstance(m, dict) and m.get("section") in SECTIONS


async def record_finish(row: Dict, uid: int, quiz_id: str, progress: Dict, total: int) -> Optional[Dict]:
    """Store the result of an attestation test finished in the app; the result card's numbers, or None."""
    if not is_attestation(row):
        return None
    meta = row["quiz_data"]["attestation"]
    sections = None
    if meta.get("section") == "mock":
        sections = sections_from_results(lib.questions_of(row), progress.get("results") or {})
    try:
        r = await g._rpc("att_record", {"p_user_id": int(uid), "p_quiz_id": str(quiz_id),
                                        "p_correct": int(progress.get("correct") or 0), "p_total": int(total),
                                        "p_sections": sections, "p_source": "app"})
    except Exception as e:                                  # migration not run: the plain result still shows
        logger.warning(f"[ATT] record failed for {uid}: {type(e).__name__}")
        return None
    g.event("att_finish")
    return public_result(r)


# ── account: same rules as the bot's attestation._charge ───────────────────────────────

async def _account(uid: int) -> Dict:
    r = await lib._run(lambda: lib._sb().table("simplequizzer_users")
                       .select("balance,subscription_end,daily_free_quizzes_used,last_free_quiz_reset,language")
                       .eq("user_id", str(uid)).limit(1).execute())
    if not r.data:
        raise HTTPException(409, "Start the bot first")
    return r.data[0]


async def _free_first(uid: int) -> bool:
    """True while the user's one free attestation test is unused. Unknown -> False (no promise)."""
    try:
        r = await lib._run(lambda: lib._sb().table(FREE_TABLE).select("user_id")
                           .eq("user_id", int(uid)).limit(1).execute())
        return not r.data
    except Exception as e:
        logger.warning(f"[ATT] free check failed: {type(e).__name__}")
        return False


async def _pack(uid: int) -> Dict:
    """{credits, intent}: tests left in the pack, and the pack chosen in the last 3 days without
    enough balance. Unknown -> none (the job check then asks for the balance, as before)."""
    try:
        s = await g._rpc("att_pack_state", {"p_user_id": int(uid)}) or {}
        return {"credits": max(int(s.get("credits") or 0), 0), "intent": bool(s.get("intent"))}
    except Exception as e:
        logger.warning(f"[ATT] pack state failed: {type(e).__name__}")
        return {"credits": 0, "intent": False}


def pack_info(pack: Dict, balance_tiyin: int) -> Dict:
    have = max(int(balance_tiyin or 0), 0) // 100
    return {"tests": PACK_TESTS, "price_uzs": PACK_UZS, "each_uzs": PACK_UZS // PACK_TESTS,
            "credits": pack["credits"], "intent": pack["intent"], "need_uzs": max(PACK_UZS - have, 0)}


def pays(free_first: bool, daily_left: int, pack: Dict, balance_tiyin: int, price_uzs: int) -> bool:
    """Will the bot be able to pay for this test? Its order: the free first test, Premium's daily
    one, the pack (bought now if chosen and the balance is enough), then the price."""
    b = int(balance_tiyin or 0)
    return bool(free_first or daily_left > 0 or pack["credits"] > 0
                or (pack["intent"] and b >= PACK_UZS * 100) or b >= price_uzs * 100)


def _lang(row: Dict) -> str:
    return row.get("language") if row.get("language") in ("uz", "ru", "en") else "uz"


def build_router(current_user: Callable) -> APIRouter:
    router = APIRouter(prefix="/api/att")

    @router.get("")
    async def overview(user: Dict = Depends(current_user)):
        uid = int(user["id"])
        row = await _account(uid)
        free = lib._free_state({**row, "total_quizzes": lib.FREE_QUIZZES_BEFORE_PAYMENT})  # no intro tests here
        free_first = await _free_first(uid)
        ready = True
        try:
            p = await g._rpc("att_progress", {"p_user_id": uid}) or {}
        except Exception as e:                              # migration not run yet: the screen still works
            logger.warning(f"[ATT] progress failed: {type(e).__name__}")
            p, ready = {}, False
        g.event("att_open")
        pack = await _pack(uid)
        return {
            "subjects": [{"key": k, "uz": v[0], "ru": v[1], "en": v[2]} for k, v in SUBJECTS.items()],
            "categories": [{"key": c, "thresholds": THRESHOLDS[c]} for c in CATEGORIES],
            "sections": [{"key": k, "n": n, "seconds": s, "points": n * POINTS_PER_QUESTION,
                          "price_uzs": lib._price_uzs(n),
                          "parts": [{"key": pk, "n": pn} for pk, pn in MOCK_PARTS] if k == "mock" else None}
                         for k, (n, s) in SECTIONS.items()],
            "free_first": free_first, "daily_left": free["daily_left"], "premium": free["premium"],
            "balance_uzs": int((row.get("balance") or 0) // 100), "language": _lang(row),
            "profile": profile_of(p), "progress": public_progress(p), "ready": ready,
            "pack": pack_info(pack, row.get("balance") or 0),
        }

    @router.post("/job")
    async def new_job(body: AttJobBody, user: Dict = Depends(current_user)):
        if body.subject not in SUBJECTS or body.category not in CATEGORIES or body.section not in SECTIONS:
            raise HTTPException(400, "Unknown subject, category or section")
        uid = int(user["id"])
        row = await _account(uid)
        n, seconds = SECTIONS[body.section]
        free = lib._free_state({**row, "total_quizzes": lib.FREE_QUIZZES_BEFORE_PAYMENT})
        free_first = await _free_first(uid)
        pack = {"credits": 0, "intent": False} if free_first or free["daily_left"] > 0 else await _pack(uid)
        if not pays(free_first, free["daily_left"], pack, row.get("balance") or 0, lib._price_uzs(n)):
            raise HTTPException(402, "insufficient_balance")
        active = await lib._run(lambda: lib._sb().table("webapp_jobs_simplequiz").select("id", count="exact")
                                .eq("user_id", uid).in_("status", ["queued", "processing"]).execute())
        if (active.count or 0) >= lib.MAX_ACTIVE_JOBS:
            raise HTTPException(429, "Too many quizzes in progress")
        r = await lib._run(lambda: lib._sb().table("webapp_jobs_simplequiz").insert({
            "user_id": uid, "kind": "attestation", "topic": f"{body.subject}|{body.category}|{body.section}",
            "num_questions": n, "quiz_lang": _lang(row), "quiz_time": seconds}).execute())
        g.event("att_job")
        return {"job_id": r.data[0]["id"]}

    @router.post("/pack")
    async def buy_pack(user: Dict = Depends(current_user)):
        """🎟 Buy the pack from the balance. Short: keep the choice (3 days) and say how much to add."""
        uid = int(user["id"])
        await _account(uid)
        try:
            r = await g._rpc("att_pack_buy", {"p_user_id": uid, "p_price": PACK_UZS * 100,
                                              "p_credits": PACK_TESTS}) or {}
        except Exception as e:
            logger.error(f"[ATT] pack buy failed for {uid}: {type(e).__name__}")
            raise HTTPException(503, "Try again")
        if r.get("ok"):
            logger.info(f"[ATT_PACK] bought in the app: user {uid}, credits now {r.get('credits')}")
            g.event("att_pack_app")
            return {"ok": True, "credits": int(r.get("credits") or 0),
                    "balance_uzs": int(r.get("balance") or 0) // 100}
        if r.get("reason") != "balance":
            raise HTTPException(503, "Try again")
        try:
            await g._rpc("att_pack_intent", {"p_user_id": uid})
        except Exception as e:
            logger.warning(f"[ATT] pack intent failed: {type(e).__name__}")
        g.event("att_pack_app_short")
        bal = int(r.get("balance") or 0)
        return {"ok": False, "reason": "balance", "balance_uzs": bal // 100,
                "need_uzs": max(PACK_UZS - bal // 100, 0)}

    return router
