"""🏛 Gamification phase 2 API: the university (OTM) rating, "Kunlik 10" (the shared daily
set) and reminder settings. Rules: game.py; database: bot repo
migrations/2026-12-21_game_phase2.sql. On by default; 404 when GAME_ENABLED=0 or GAME_PHASE2=0.

The user id comes from verified initData; answers to the daily set never reach the app
before the user answers; boards carry first names only and user ids stay here.
"""
import logging
import time
from datetime import timedelta
from typing import Callable, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

import game
import game_api as g
import library_api as lib
import profile_api as prof

logger = logging.getLogger(__name__)

BOARD_TTL = 60                      # the OTM board is the same for everyone: cache it
_board: Dict[str, object] = {"at": 0.0, "rows": []}
_unis: Dict[str, object] = {"at": 0.0, "rows": []}
_month: Dict[str, object] = {"at": 0.0, "rows": None}
STUDENTS = 20
CERT_TTL = 300                      # cert_month_cut reads every student's month: cache it for 5 minutes
CERT_TEAM_MIN = 300                 # bot repo migrations/2026-12-24_certificates.sql: a team certificate needs 300 ball
_cut: Dict[str, object] = {"at": 0.0, "month": None, "cut": None}


async def otm_board() -> List[Dict]:
    if time.time() - float(_board["at"]) < BOARD_TTL:
        return list(_board["rows"])
    rows = await g._rpc("otm_week_board", {}) or []
    _board.update(at=time.time(), rows=rows)
    return list(rows)


async def otm_month_top(n: int = 3) -> Optional[List[Dict]]:
    """🏆 This month's leaders (owner, 2026-12-20: weekly board, monthly winners). None when the
    2026-12-23 migration isn't run; cached like the week board."""
    if time.time() - float(_month["at"]) >= BOARD_TTL:
        try:
            rows = await g._rpc("otm_month_board", {}) or []
        except Exception as e:
            logger.warning(f"[GAME2] otm_month_board unavailable: {type(e).__name__}")
            rows = None
        _month.update(at=time.time(), rows=rows)
    rows = _month["rows"]
    if rows is None:
        return None
    return [{**uni_view(b), "rank": int(b["rank"]), "score": int(b["score"])} for b in rows if int(b["score"]) > 0][:n]


async def cert_cut(month: str) -> Optional[Dict]:
    """🎖 The month's 3rd-place ball and top 3 universities. None before the 2026-12-24 migration."""
    if _cut["month"] != month or time.time() - float(_cut["at"]) >= CERT_TTL:
        try:
            cut = await g._rpc("cert_month_cut", {"p_month": month})
        except Exception as e:
            logger.warning(f"[GAME2] cert_month_cut unavailable: {type(e).__name__}")
            cut = None
        _cut.update(at=time.time(), month=month, cut=cut if isinstance(cut, dict) else None)
    return _cut["cut"]


async def cert_progress(uid: int, uni_id: Optional[int], today) -> Optional[Dict]:
    """🎖 "Sertifikatgacha": how far the user is from a certificate this month (owner, 2026-12-21:
    the month's top 3 students; every member of the top 3 universities with 300+ ball)."""
    if not uni_id:
        return None
    month = today.replace(day=1).isoformat()
    cut = await cert_cut(month)
    if cut is None:
        return None
    try:
        ball = int(await g._rpc("cert_my_month", {"p_month": month, "p_user_id": uid}) or 0)
    except Exception as e:
        logger.warning(f"[GAME2] cert_my_month unavailable: {type(e).__name__}")
        return None
    third = int(cut.get("third_ball") or 0)
    full = int(cut.get("top_count") or 0) >= 3
    in_top = ball > 0 and (ball >= third if full else True)
    team = next((int(u["place"]) for u in cut.get("unis") or [] if int(u["id"]) == int(uni_id)), None)
    return {"ball": ball, "top_gap": 0 if in_top else max(1, third - ball + 1),
            "team_place": team, "team_min": CERT_TEAM_MIN}


# 👥 players tab (owner, 2026-12-28): the month's top 3 students (the personal certificates),
# my distance to them, and the weekly top 3 prize. Read for everyone at most every CERT_TTL.
WEEK_STARS = [100, 60, 40]           # bot repo src/week_rewards.py STARS
_mtop: Dict[str, object] = {"at": 0.0, "month": None, "rows": None}


async def month_students(month: str) -> Optional[List[Dict]]:
    """This month's 3 best students (picked a university; same ball as the certificates).
    None if unreadable."""
    if _mtop["month"] != month or time.time() - float(_mtop["at"]) >= CERT_TTL:
        try:
            got = await g._rpc("otm_top_students", {"p_user_id": 0, "p_period": "month", "p_limit": 3}) or []
            rows = [{"rank": int(r["rank"]), "first_name": str(r.get("first_name") or "")[:32],
                     "ball": int(r.get("ball") or 0), "uni": (r.get("short") or None)}
                    for r in got if int(r.get("ball") or 0) > 0 and not r.get("is_me")][:3]
        except Exception as e:
            logger.warning(f"[GAME2] month students unavailable: {type(e).__name__}")
            rows = None
        _mtop.update(at=time.time(), month=month, rows=rows)
    return _mtop["rows"]


async def players_month(uid: int, today) -> Optional[Dict]:
    """The players tab's monthly card. None with phase 2 off."""
    if not g.phase2():
        return None
    row = await g._profile_row(uid)
    uni = row.get("university_id")
    return {"top": await month_students(today.replace(day=1).isoformat()) or [],
            "ends": month_end(today), "has_uni": bool(uni),
            "cert": await cert_progress(uid, uni, today) if uni else None,
            "week_stars": WEEK_STARS}


def month_end(today) -> str:
    """The last day of this month (Tashkent), for "N kun qoldi"."""
    import calendar
    return today.replace(day=calendar.monthrange(today.year, today.month)[1]).isoformat()


async def universities(want: Optional[int] = None) -> List[Dict]:
    """Active universities, cached for an hour; want: an id the caller expects (a request just
    approved by an admin), read again when the cached list doesn't have it."""
    fresh = time.time() - float(_unis["at"]) < 3600 and _unis["rows"]
    if fresh and not (want and not any(int(u["id"]) == want for u in _unis["rows"])):
        return list(_unis["rows"])
    r = await lib._run(lambda: lib._sb().table("universities_simplequiz")
                       .select("id,name,short,region,kind").eq("active", True).order("id").execute())
    _unis.update(at=time.time(), rows=r.data or [])
    return list(_unis["rows"])


# ▲▼ for universities: yesterday's ranks from otm_rank_days_simplequiz (otm_snapshot stores
# them at 20:00 with the reminders). Read once a day; none on Monday (a new week).
_moves: Dict[str, object] = {"day": None, "prev": {}}


async def otm_prev_ranks() -> Optional[Dict[int, int]]:
    today = prof.today_tashkent()
    if today.weekday() == 0:
        return None
    if _moves["day"] != today:
        try:
            y = (today - timedelta(days=1)).isoformat()
            r = await lib._run(lambda: lib._sb().table("otm_rank_days_simplequiz")
                               .select("university_id,rank").eq("day", y).execute())
            _moves.update(day=today, prev={int(x["university_id"]): int(x["rank"]) for x in r.data or []})
        except Exception as e:
            logger.warning(f"[GAME2] otm ranks of yesterday unavailable: {type(e).__name__}")
            return None
    return dict(_moves["prev"])        # empty: no snapshot yet (no arrows at all)


def with_move(row: Dict, prev: Optional[Dict[int, int]]) -> Dict:
    if not prev:
        return row
    before = prev.get(int(row["id"]))
    return {**row, **({"move": before - int(row["rank"])} if before else {"new": True})}


# ── 📣 "invite friends for your university" ──
INVITE_DONE = {
    "uz": "🎉 Do'stingiz {name} <b>{uni}</b> jamoasiga qo'shildi! Sizga <b>+{ball}</b> ball. Universitetingizni birinchi o'ringa olib chiqing!",
    "ru": "🎉 Ваш друг {name} присоединился к команде <b>{uni}</b>! Вам <b>+{ball}</b> баллов. Выведите свой вуз на первое место!",
    "en": "🎉 Your friend {name} joined team <b>{uni}</b>! You get <b>+{ball}</b> points. Take your university to the top!",
}


INVITE_CAPPED = {   # the friend joined, but the inviter already had 30 friends this week (or 10 today)
    "uz": "🎉 Do'stingiz {name} <b>{uni}</b> jamoasiga qo'shildi va <b>+20 ball</b> oldi!\n"
          "Sizning limitingiz to'ldi (haftasiga {cap} ta do'st, kuniga 10 ta). Keyingi do'stlar uchun yana <b>+50</b> beriladi.",
    "ru": "🎉 Ваш друг {name} присоединился к команде <b>{uni}</b> и получил <b>+20 баллов</b>!\n"
          "Ваш лимит исчерпан ({cap} друзей в неделю, 10 в день). Скоро за друзей снова будет <b>+50</b>.",
    "en": "🎉 Your friend {name} joined team <b>{uni}</b> and got <b>+20 points</b>!\n"
          "You have reached your limit ({cap} friends a week, 10 a day). Soon friends give you <b>+50</b> again.",
}
INVITE_WEEK_CAP = 30       # bot repo migrations/2026-12-31_uni_duels_invites_badges.sql


def week_start_utc(today):
    """Monday 00:00 Tashkent (UTC+5) of today's week, as an aware UTC datetime."""
    from datetime import datetime, time as dtime, timezone
    monday = today - timedelta(days=today.weekday())
    return (datetime.combine(monday, dtime(0, 0)) - timedelta(hours=5)).replace(tzinfo=timezone.utc)


def _when(x):
    from datetime import datetime
    try:
        return datetime.fromisoformat(str(x).replace("Z", "+00:00").replace(" ", "T"))
    except ValueError:
        return None


async def my_invites(uid: int) -> Optional[Dict]:
    """Friends who opened the bot from this user's link (joined, +5 ⭐ each), how many of
    them also picked the university (picked), and this week's rewarded friends (week, of
    week_cap; +50 ball each). None if it can't be read."""
    async def read(cols: str):
        return await lib._run(lambda: lib._sb().table("otm_invites_simplequiz").select(cols)
                              .eq("inviter_id", int(uid)).limit(1000).execute())
    try:
        try:
            r = await read("rewarded_at,inviter_ball")
        except Exception:                          # before the 2026-12-31 migration
            r = await read("rewarded_at")
    except Exception as e:
        logger.warning(f"[GAME2] invites count failed: {type(e).__name__}")
        return None
    rows = r.data or []
    start = week_start_utc(prof.today_tashkent())
    week = 0
    for x in rows:
        at = _when(x["rewarded_at"]) if x.get("rewarded_at") else None
        if at and at.tzinfo and at >= start and (x.get("inviter_ball") is None or int(x["inviter_ball"]) > 0):
            week += 1
    return {"joined": len(rows), "picked": sum(1 for x in rows if x.get("rewarded_at")),
            "week": week, "week_cap": INVITE_WEEK_CAP}


async def notify_inviter(token: Optional[str], inviter: int, friend: str, uni: str, ball: int) -> None:
    """Tell the inviter (their language, the friend's first name only). Never raises; logs the type only."""
    if not token:
        return
    import html as _html
    import httpx
    try:
        lang = await user_lang(inviter)
        texts = INVITE_DONE if ball > 0 else INVITE_CAPPED
        text = texts.get(lang, texts["uz"]).format(
            name=_html.escape(friend.split(" ")[0][:32] or "🙂"), uni=_html.escape(uni), ball=int(ball),
            cap=INVITE_WEEK_CAP)
        async with httpx.AsyncClient(timeout=8) as c:
            await c.post(f"https://api.telegram.org/bot{token}/sendMessage",
                         json={"chat_id": inviter, "text": text, "parse_mode": "HTML"})
    except Exception as e:
        logger.warning(f"[GAME2] invite notice failed: {type(e).__name__}")


DUEL_DONE = {   # ⚔️ Kunlik 10 duel: the friend the user challenged finished the same 10 questions
    "uz": {"won": "⚔️ {name} Kunlik 10 chaqiruvingizni qabul qildi: {f}/{t}. Siz: {m}/{t} — <b>siz yutdingiz!</b> 🏆",
           "lost": "⚔️ {name} Kunlik 10 chaqiruvingizni qabul qildi: {f}/{t}. Siz: {m}/{t} — <b>{name} yutdi.</b> Ertaga qasos oling! 💪",
           "draw": "⚔️ {name} Kunlik 10 chaqiruvingizni qabul qildi: {f}/{t}. Siz: {m}/{t} — <b>durang!</b> 🤝"},
    "ru": {"won": "⚔️ {name} принял(а) ваш вызов в «Kunlik 10»: {f}/{t}. Вы: {m}/{t} — <b>вы победили!</b> 🏆",
           "lost": "⚔️ {name} принял(а) ваш вызов в «Kunlik 10»: {f}/{t}. Вы: {m}/{t} — <b>победа за {name}.</b> Реванш завтра! 💪",
           "draw": "⚔️ {name} принял(а) ваш вызов в «Kunlik 10»: {f}/{t}. Вы: {m}/{t} — <b>ничья!</b> 🤝"},
    "en": {"won": "⚔️ {name} took your Kunlik 10 challenge: {f}/{t}. You: {m}/{t} — <b>you won!</b> 🏆",
           "lost": "⚔️ {name} took your Kunlik 10 challenge: {f}/{t}. You: {m}/{t} — <b>{name} won.</b> Get revenge tomorrow! 💪",
           "draw": "⚔️ {name} took your Kunlik 10 challenge: {f}/{t}. You: {m}/{t} — <b>a draw!</b> 🤝"},
}


def duel_done_text(lang: str, c: Dict) -> str:
    import html as _html
    mine, friend = int(c.get("inviter_right") or 0), int(c.get("friend_right") or 0)
    how = "won" if mine > friend else "lost" if friend > mine else "draw"
    texts = DUEL_DONE.get(lang, DUEL_DONE["uz"])
    return texts[how].format(name=_html.escape(str(c.get("name") or "🙂")[:32]), f=friend, m=mine,
                             t=int(c.get("total") or 10))


async def notify_daily_duel(token: Optional[str], user_id: int) -> None:
    """The friend finished today's set: tell whoever challenged them (once, daily_challenge_done)."""
    c = await g._rpc("daily_challenge_done", {"p_user_id": user_id})
    if not c or not c.get("inviter_id"):
        return
    g.event("kunlik_duel_done")
    if not token:
        return
    import httpx
    inviter = int(c["inviter_id"])
    try:
        text = duel_done_text(await user_lang(inviter), c)
        async with httpx.AsyncClient(timeout=8) as cl:
            await cl.post(f"https://api.telegram.org/bot{token}/sendMessage",
                          json={"chat_id": inviter, "text": text, "parse_mode": "HTML"})
    except Exception as e:
        logger.warning(f"[GAME2] daily duel notice failed: {type(e).__name__}")


async def challenge_lang(user_id: int) -> Optional[str]:
    """The language of today's Kunlik 10 challenge, so a friend gets the same 10 questions.
    None if there is none (or the 2026-12-29 migration is not run yet)."""
    try:
        lang = await g._rpc("daily_challenge_lang", {"p_user_id": user_id})
    except Exception:
        return None
    return lang if lang in game.DAILY_LANGS else None


def uni_view(u: Dict) -> Dict:
    return {"id": int(u.get("university_id") or u.get("id")), "name": str(u.get("name") or ""),
            "short": str(u.get("short") or ""), "region": str(u.get("region") or ""),
            "kind": str(u.get("kind") or "")}


async def user_lang(user_id: int) -> str:
    try:
        r = await lib._run(lambda: lib._sb().table("simplequizzer_users").select("language")
                           .eq("user_id", str(user_id)).limit(1).execute())
        lang = (r.data[0].get("language") if r.data else None) or "uz"
    except Exception:
        lang = "uz"
    return lang if lang in game.DAILY_LANGS else "uz"


async def today_lang(user_id: int, today: str) -> Optional[str]:
    """The language the user already plays today's set in (one set per day)."""
    r = await lib._run(lambda: lib._sb().table("daily_answers_simplequiz").select("lang")
                       .eq("user_id", user_id).eq("day", today).limit(1).execute())
    return r.data[0]["lang"] if r.data else None


async def daily_set(lang: str, today: str) -> tuple:
    """(lang, questions): the user's language, or Uzbek if that set can't be made
    (too few questions, or the build failed, e.g. a database timeout)."""
    try:
        qs = await g._rpc("daily_build", {"p_day": today, "p_lang": lang}) or []
    except Exception as e:
        if lang == "uz":
            raise
        logger.warning(f"[GAME2] daily_build {lang} failed, using uz: {type(e).__name__}")
        qs = []
    if not qs and lang != "uz":
        lang = "uz"
        qs = await g._rpc("daily_build", {"p_day": today, "p_lang": lang}) or []
    return lang, qs


class UniBody(BaseModel):
    id: int = Field(ge=1, le=32000)


class UniRequestBody(BaseModel):
    """🏛 "My university isn't in the list": the SQL function trims and checks again."""
    name: str = Field(min_length=3, max_length=150)
    short: Optional[str] = Field(default=None, max_length=16)
    region: str = Field(min_length=2, max_length=60)
    kind: Literal["Davlat", "Xususiy", "Filial", "Boshqa"]


class DailyAnswerBody(BaseModel):
    lang: str = Field(max_length=2)
    idx: int = Field(ge=0, le=19)
    choice: int = Field(ge=0, le=9)


class ReportBody(BaseModel):
    lang: str = Field(max_length=2)
    idx: int = Field(ge=0, le=19)


class RemindBody(BaseModel):
    off: bool


def build_router(current_user: Callable) -> APIRouter:
    router = APIRouter(prefix="/api/game")

    def _guard():
        if not g.phase2():
            raise HTTPException(404, "Not found")

    # ── universities ──

    @router.get("/universities")
    async def list_universities(want: Optional[int] = None, user: Dict = Depends(current_user)):
        _guard()
        return {"items": [uni_view(u) for u in await universities(want if want and 0 < want < 32000 else None)]}

    @router.post("/university/request")
    async def request_university(body: UniRequestBody, user: Dict = Depends(current_user)):
        """Stores the request; the bot sends it to the admins (src/uni_requests.py in the bot).
        {ok} or {ok:false, reason: limit | duplicate | exists (+university_id)}."""
        _guard()
        try:
            r = await g._rpc("game_uni_request_add", {"p_user_id": user["id"], "p_name": body.name,
                                                      "p_short": body.short, "p_region": body.region,
                                                      "p_kind": body.kind}) or {}
        except Exception as e:
            logger.warning(f"[GAME2] uni request failed: {type(e).__name__}")
            raise HTTPException(503, "Try again later")
        if r.get("reason") == "bad":
            raise HTTPException(422, "Check the fields")
        if r.get("ok"):
            g.event("uni_request")
            return {"ok": True}
        out = {"ok": False, "reason": str(r.get("reason") or "failed")}
        if r.get("university_id"):
            out["university_id"] = int(r["university_id"])
        return out

    @router.post("/university")
    async def set_university(body: UniBody, user: Dict = Depends(current_user)):
        _guard()
        r = await g._rpc("game_set_university", {"p_user_id": user["id"], "p_university_id": body.id}) or {}
        if not r.get("ok"):
            code = 409 if r.get("reason") == "too_soon" else 400
            raise HTTPException(code, r.get("reason") or "failed")
        _board["at"] = 0.0
        out = {"ok": True, "university_id": r.get("university_id"), "next_change_at": r.get("next_change_at")}
        try:                                  # a friend's "join my university" link: ball for both
            c = await g._rpc("game_otm_invite_claim", {"p_invitee": user["id"], "p_university_id": body.id}) or {}
        except Exception as e:
            logger.warning(f"[GAME2] invite claim failed: {type(e).__name__}")
            c = {}
        if c.get("rewarded"):
            out["invite_bonus"] = int(c.get("invitee_ball") or 0)
            uni = next((u for u in await universities() if int(u["id"]) == body.id), {})
            g._later(lambda: notify_inviter(user.get("_bot_token"), int(c["inviter_id"]), str(user.get("first_name") or ""),
                                            str(uni.get("short") or uni.get("name") or "OTM"), int(c.get("inviter_ball") or 0)),
                     "invite notice")
            g.event("otm_invite_joined")
        return out

    @router.post("/otm/invite")
    async def otm_invite(user: Dict = Depends(current_user)):
        """The start argument of the user's "join my university" link (t.me/<bot>?start=…).
        Counted as a share; ball only when a friend joins (game_otm_invite_claim)."""
        _guard()
        row = await g._profile_row(user["id"])
        uni = row.get("university_id")
        if not uni:
            raise HTTPException(409, "Pick a university first")
        g.event("otm_invite_share")
        return {"start": f"otm_{int(uni)}_{int(user['id'])}"}

    @router.get("/otm")
    async def otm(user: Dict = Depends(current_user)):
        """This week's podium and list, and the user's own university."""
        _guard()
        uid = user["id"]
        board = await otm_board()
        prev = await otm_prev_ranks()
        row = await g._profile_row(uid)
        mine_id = row.get("university_id")
        mine = None
        if mine_id:
            hit = next((b for b in board if int(b["university_id"]) == int(mine_id)), None)
            uni = next((u for u in await universities() if int(u["id"]) == int(mine_id)), None)
            if uni:
                set_at = row.get("university_set_at")
                mine = {**uni_view(uni), "rank": int(hit["rank"]) if hit and int(hit["score"]) > 0 else None,
                        "score": int(hit["score"]) if hit else 0, "members": int(hit["members"]) if hit else 0,
                        "set_at": set_at}
        today = prof.today_tashkent()
        counts = (row.get("day_counts") or {}) if str(row.get("cnt_day") or "")[:10] == today.isoformat() else {}
        return {
            "week_start": (today - timedelta(days=today.weekday())).isoformat(),
            # ranked (ball this week) first, then universities with students but no ball yet (the app collapses them)
            "board": [with_move({**uni_view(b), "rank": int(b["rank"]), "score": int(b["score"]), "members": int(b["members"])}, prev)
                      for b in [x for x in board if int(x["score"]) > 0][:50] + [x for x in board if int(x["score"]) <= 0][:60]],
            "total": len(board),
            "mine": mine,
            "ball_today": int(counts.get("b_total") or 0), "ball_cap": game.BALL_TOTAL_CAP,
            "month": ({"top": top, "ends": month_end(today)} if (top := await otm_month_top()) is not None else None),
            "invites": await my_invites(uid) if mine else None,
            "cert": await cert_progress(uid, mine_id, today) if mine else None,
        }

    @router.get("/otm/{uni_id}")
    async def otm_page(uni_id: int, user: Dict = Depends(current_user)):
        """One university: its place this week and its top students (first names only)."""
        _guard()
        uni = next((u for u in await universities() if int(u["id"]) == uni_id), None)
        if not uni:
            raise HTTPException(404, "Unknown university")
        hit = next((b for b in await otm_board() if int(b["university_id"]) == uni_id), None)
        rows = await g._rpc("otm_students", {"p_university_id": uni_id, "p_user_id": user["id"],
                                             "p_limit": STUDENTS}) or []
        await g.add_emojis(rows)
        players, _ = await g.top_places()
        uni_place = int(hit["rank"]) if hit and 1 <= int(hit["rank"]) <= 3 else 0
        return {
            **uni_view(uni), "rank": int(hit["rank"]) if hit else None,
            "score": int(hit["score"]) if hit else 0, "members": int(hit["members"]) if hit else 0,
            "students": [{"pos": i, "rank": int(r["rank"]), "first_name": str(r.get("first_name") or "")[:32],
                          "ball": int(r.get("ball") or 0), "is_me": bool(r.get("is_me")),
                          "level": game.level_of(int(r.get("xp") or 0))["level"], "frame": int(r.get("frame") or 0),
                          "emoji": int(r.get("emoji") or 0),
                          "place": players.get(int(r["user_id"]), 0) if r.get("user_id") is not None else 0,
                          "uni_place": uni_place if int(r.get("ball") or 0) >= g.TOP_UNI_MIN_BALL else 0,
                          "can_open": bool(r.get("is_me")) or not r.get("hidden")} for i, r in enumerate(rows)],
        }

    @router.get("/otm/{uni_id}/avatars")
    async def otm_avatars(uni_id: int, user: Dict = Depends(current_user)):
        """🖼 Photos of a university's top students, keyed by `pos`. Hidden profiles: none."""
        _guard()
        import avatar
        rows = await g._rpc("otm_students", {"p_university_id": uni_id, "p_user_id": user["id"],
                                             "p_limit": STUDENTS}) or []
        pairs = [(i, int(r["user_id"])) for i, r in enumerate(rows)
                 if r.get("user_id") is not None and (r.get("is_me") or not r.get("hidden"))]
        return {"items": await avatar.photos(user.get("_bot_token"), pairs)}

    @router.get("/otm/{uni_id}/player/{pos}")
    async def otm_player(uni_id: int, pos: int, name: str = "", user: Dict = Depends(current_user)):
        _guard()
        rows = await g._rpc("otm_students", {"p_university_id": uni_id, "p_user_id": user["id"],
                                             "p_limit": STUDENTS}) or []
        r = g.pick_row(rows, pos, name)
        return await g.player_card(r, int(r.get("ball") or 0))

    # ── "Kunlik 10" ──

    @router.get("/daily")
    async def daily(user: Dict = Depends(current_user)):
        _guard()
        uid = user["id"]
        today = prof.today_tashkent().isoformat()
        lang = await today_lang(uid, today) or await challenge_lang(uid) or await user_lang(uid)
        lang, qs = await daily_set(lang, today)
        if not qs:
            return {"day": today, "lang": lang, "questions": [], "answers": {}, "reported": []}
        await g._rpc("game_daily_seen", {"p_user_id": uid})
        r = await lib._run(lambda: lib._sb().table("daily_answers_simplequiz")
                           .select("idx,choice,correct,counted").eq("user_id", uid).eq("day", today).execute())
        answers = {}
        for a in r.data or []:
            i = int(a["idx"])
            if 0 <= i < len(qs):
                q = qs[i]
                answers[str(i)] = {"choice": a["choice"], "correct": a["correct"], "counted": a["counted"],
                                   "answer": q.get("answer"), "explanation": q.get("explanation") or None}
        rep = await lib._run(lambda: lib._sb().table("daily_reports_simplequiz").select("idx")
                             .eq("day", today).eq("lang", lang).eq("user_id", uid).execute())
        return {"day": today, "lang": lang, "questions": game.daily_public(qs), "answers": answers,
                "reported": sorted({int(x["idx"]) for x in rep.data or []})}

    @router.post("/daily/answer")
    async def daily_answer(body: DailyAnswerBody, user: Dict = Depends(current_user)):
        _guard()
        if body.lang not in game.DAILY_LANGS:
            raise HTTPException(400, "Bad language")
        r = await g._rpc("game_daily_answer", {"p_user_id": user["id"], "p_lang": body.lang, "p_idx": body.idx,
                                               "p_choice": body.choice, "p_min_gap_ms": game.DAILY_MIN_GAP_MS}) or {}
        if not r.get("ok"):
            raise HTTPException(409, r.get("reason") or "failed")
        if int(r["answered"]) >= int(r["total"]) > 0:      # finished: a friend who challenged them hears the result
            g._later(lambda: notify_daily_duel(user.get("_bot_token"), user["id"]), "daily duel notice")
            g._later(lambda: g._rpc("game_kunlik_finished", {"p_user_id": user["id"]}), "kunlik finished")
        return {"correct": bool(r["correct"]), "answer": int(r["answer"]), "explanation": r.get("explanation") or None,
                "counted": bool(r["counted"]), "ball_added": int(r.get("ball_added") or 0),
                "answered": int(r["answered"]), "right": int(r["right"]), "total": int(r["total"])}

    @router.get("/daily/rival")
    async def daily_rival(user: Dict = Depends(current_user)):
        """⚔️ After today's set: the friend who challenged the user, else a random player who
        finished the same set. First name, university short and score only."""
        _guard()
        uid = user["id"]
        lang = await today_lang(uid, prof.today_tashkent().isoformat())
        if not lang:
            return {"rival": None}
        try:
            r = await g._rpc("daily_rival", {"p_user_id": uid, "p_lang": lang})
        except Exception as e:                      # the migration may not be run yet
            logger.warning(f"[GAME2] daily_rival failed: {type(e).__name__}")
            return {"rival": None}
        if not r:
            return {"rival": None}
        return {"rival": {"kind": "friend" if r.get("kind") == "friend" else "random",
                          "name": str(r.get("name") or "🙂")[:32], "uni": r.get("uni") or None,
                          "right": int(r.get("right") or 0), "total": int(r.get("total") or 0)}}

    @router.post("/daily/challenge")
    async def daily_challenge(user: Dict = Depends(current_user)):
        """⚔️ The start argument of "challenge a friend on these 10" (t.me/<bot>?start=…). Counted as a share."""
        _guard()
        g.event("kunlik_duel_share")
        return {"start": f"kd_{int(user['id'])}"}

    @router.post("/daily/report")
    async def daily_report(body: ReportBody, user: Dict = Depends(current_user)):
        """"⚠️ Xato savol": only after answering that question; one report per user."""
        _guard()
        uid = user["id"]
        today = prof.today_tashkent().isoformat()
        a = await lib._run(lambda: lib._sb().table("daily_answers_simplequiz").select("idx")
                           .eq("user_id", uid).eq("day", today).eq("lang", body.lang).eq("idx", body.idx)
                           .limit(1).execute())
        if not a.data:
            raise HTTPException(409, "Answer it first")
        await lib._run(lambda: lib._sb().table("daily_reports_simplequiz").upsert(
            {"day": today, "lang": body.lang, "idx": body.idx, "user_id": uid},
            on_conflict="day,lang,idx,user_id", ignore_duplicates=True).execute())
        return {"ok": True}

    # ── reminders ──

    @router.post("/remind")
    async def remind(body: RemindBody, user: Dict = Depends(current_user)):
        _guard()
        off = await g._rpc("game_set_remind", {"p_user_id": user["id"], "p_off": body.off})
        return {"remind_off": bool(off)}

    return router
