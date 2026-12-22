"""⚔️ University duels: a student picks another university and the server gives the challenge
to a random active student there (same language, messages on, profile not hidden). Both sides
answer the same 10 questions from recent "Kunlik 10" sets, alone, within 24 hours.
Win 30 / draw 15 / lose 5 ball for each player's university; only one side played: 15.

Database: bot repo migrations/2026-12-31_uni_duels_invites_badges.sql (uni_duel_* functions;
answers never reach the app before the user answers, user ids stay on this server).
The bot settles duels whose 24 hours are over and sends those notices (src/otm_alerts.py).
"""
import html
import logging
import os
from typing import Callable, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

import game_api as g
import game2_api as g2

logger = logging.getLogger(__name__)

LIMIT = 10                      # challenges a day (SQL has the same number: bot repo 2027-01-04_more_room_a_day.sql; was 3)
PUBLIC_URL = os.getenv("PUBLIC_URL", "https://simplequizzerteamfightwebapp-production.up.railway.app")
_TOKENS = [s.strip() for s in os.getenv("TELEGRAM_BOT_TOKENS", "").split(",") if s.strip()]

REASONS = {"no_uni", "not_uni", "same_uni", "bad_uni", "limit", "no_questions", "no_opponent"}

TEXTS = {
    "uz": {
        "invite": "⚔️ <b>Universitetlar dueli!</b>\n\n{name} (<b>{from_uni}</b>) sizni <b>{to_uni}</b> nomidan duelga chaqirdi.\n"
                  "10 ta savol · 24 soat vaqtingiz bor.\n\n🏆 G'alaba: universitetingizga <b>+30 ball</b>\n"
                  "🤝 Durang: +15 · Mag'lubiyat: +5",
        "play": "⚔️ Duelni boshlash", "mute": "🔕 Xabarlarni o'chirish", "again": "⚔️ Yana duel",
        "your_turn": "⚔️ {name} (<b>{uni}</b>) duelni o'ynab bo'ldi. Endi navbat sizda!\nNatija ikkalangiz o'ynagandan keyin chiqadi.",
        "won": "🏆 <b>Universitetlar dueli: g'alaba!</b>\n\n<b>{me_uni}</b> {m} : {o} <b>{opp_uni}</b> ({opp})\n<b>{me_uni}</b> ga <b>+{ball} ball</b>.",
        "lost": "⚔️ <b>Universitetlar dueli</b>\n\n<b>{me_uni}</b> {m} : {o} <b>{opp_uni}</b> ({opp})\n{opp} yutdi, lekin siz baribir "
                "<b>{me_uni}</b> ga <b>+{ball} ball</b> olib keldingiz. Qasos olasizmi? 💪",
        "draw": "🤝 <b>Universitetlar dueli: durang!</b>\n\n<b>{me_uni}</b> {m} : {o} <b>{opp_uni}</b> ({opp})\n<b>{me_uni}</b> ga <b>+{ball} ball</b>.",
    },
    "ru": {
        "invite": "⚔️ <b>Дуэль университетов!</b>\n\n{name} (<b>{from_uni}</b>) вызывает вас на дуэль за <b>{to_uni}</b>.\n"
                  "10 вопросов · у вас 24 часа.\n\n🏆 Победа: вашему вузу <b>+30 баллов</b>\n"
                  "🤝 Ничья: +15 · Поражение: +5",
        "play": "⚔️ Начать дуэль", "mute": "🔕 Отключить сообщения", "again": "⚔️ Ещё дуэль",
        "your_turn": "⚔️ {name} (<b>{uni}</b>) уже сыграл(а) дуэль. Теперь ваша очередь!\nИтог будет, когда сыграете оба.",
        "won": "🏆 <b>Дуэль университетов: победа!</b>\n\n<b>{me_uni}</b> {m} : {o} <b>{opp_uni}</b> ({opp})\n<b>{me_uni}</b>: <b>+{ball} баллов</b>.",
        "lost": "⚔️ <b>Дуэль университетов</b>\n\n<b>{me_uni}</b> {m} : {o} <b>{opp_uni}</b> ({opp})\nПобеда за {opp}, но вы всё равно "
                "принесли <b>{me_uni}</b> <b>+{ball} баллов</b>. Реванш? 💪",
        "draw": "🤝 <b>Дуэль университетов: ничья!</b>\n\n<b>{me_uni}</b> {m} : {o} <b>{opp_uni}</b> ({opp})\n<b>{me_uni}</b>: <b>+{ball} баллов</b>.",
    },
    "en": {
        "invite": "⚔️ <b>University duel!</b>\n\n{name} (<b>{from_uni}</b>) challenges you to a duel for <b>{to_uni}</b>.\n"
                  "10 questions · you have 24 hours.\n\n🏆 Win: <b>+30 points</b> for your university\n"
                  "🤝 Draw: +15 · Loss: +5",
        "play": "⚔️ Start the duel", "mute": "🔕 Turn off messages", "again": "⚔️ Another duel",
        "your_turn": "⚔️ {name} (<b>{uni}</b>) has played the duel. Your turn!\nThe result comes once you have both played.",
        "won": "🏆 <b>University duel: you won!</b>\n\n<b>{me_uni}</b> {m} : {o} <b>{opp_uni}</b> ({opp})\n<b>+{ball} points</b> for <b>{me_uni}</b>.",
        "lost": "⚔️ <b>University duel</b>\n\n<b>{me_uni}</b> {m} : {o} <b>{opp_uni}</b> ({opp})\n{opp} won, but you still brought "
                "<b>{me_uni}</b> <b>+{ball} points</b>. Revenge? 💪",
        "draw": "🤝 <b>University duel: a draw!</b>\n\n<b>{me_uni}</b> {m} : {o} <b>{opp_uni}</b> ({opp})\n<b>+{ball} points</b> for <b>{me_uni}</b>.",
    },
}


def _t(lang: str) -> Dict[str, str]:
    return TEXTS.get(lang, TEXTS["uz"])


def _e(x, n: int = 32) -> str:
    return html.escape(str(x or "")[:n], quote=False)


def app_url(start: str) -> str:
    return f"{PUBLIC_URL.rstrip('/')}/app/?s={start}"


def invite_message(lang: str, c: Dict) -> tuple:
    """(text, reply_markup) for the challenged student."""
    t = _t(lang)
    text = t["invite"].format(name=_e(c.get("from_name") or "🙂"), from_uni=_e(c.get("from_uni") or "OTM", 24),
                              to_uni=_e(c.get("to_uni") or "OTM", 24))
    kb = {"inline_keyboard": [[{"text": t["play"], "web_app": {"url": app_url(f"ud_{int(c['id'])}")}}],
                              [{"text": t["mute"], "callback_data": "rmd_off"}]]}
    return text, kb


def result_message(lang: str, s: Dict, side: str) -> tuple:
    """(text, reply_markup) for one side of a duel both sides finished (s: uni_duel_settle)."""
    t = _t(lang)
    other = "to" if side == "from" else "from"
    res = s.get("result")
    how = "draw" if res == "draw" else "won" if res == side else "lost"
    text = t[how].format(me_uni=_e(s.get(f"{side}_uni") or "OTM", 24), opp_uni=_e(s.get(f"{other}_uni") or "OTM", 24),
                         opp=_e(s.get(f"{other}_name") or "🙂"), m=int(s.get(f"{side}_right") or 0),
                         o=int(s.get(f"{other}_right") or 0), ball=int(s.get(f"{side}_ball") or 0))
    kb = {"inline_keyboard": [[{"text": t["again"], "web_app": {"url": app_url("uniduel")}}]]}
    return text, kb


async def send(token: Optional[str], chat_id: int, text: str, markup: Optional[Dict] = None) -> bool:
    """One Telegram message. Tries the user's bot first, then the others. Never raises; logs the type only."""
    import httpx
    tokens = [x for x in [token] + _TOKENS if x]
    for tok in dict.fromkeys(tokens):
        try:
            body = {"chat_id": int(chat_id), "text": text, "parse_mode": "HTML", "disable_web_page_preview": True}
            if markup:
                body["reply_markup"] = markup
            async with httpx.AsyncClient(timeout=8) as c:
                r = await c.post(f"https://api.telegram.org/bot{tok}/sendMessage", json=body)
            if r.status_code == 200:
                return True
        except Exception as e:
            logger.warning(f"[UNIDUEL] send failed: {type(e).__name__}")
    return False


async def notify_invite(token: Optional[str], c: Dict) -> None:
    to = int(c["to_user"])
    text, kb = invite_message(await g2.user_lang(to), c)
    await send(token, to, text, kb)


async def notify_settled(token: Optional[str], s: Dict) -> None:
    for side in ("from", "to"):
        uid = int(s[f"{side}_user"])
        text, kb = result_message(await g2.user_lang(uid), s, side)
        await send(token, uid, text, kb)
    g.event("uni_duel_done")


class CreateBody(BaseModel):
    to_uni: int = Field(ge=1, le=32000)


class AnswerBody(BaseModel):
    idx: int = Field(ge=0, le=19)
    choice: int = Field(ge=0, le=9)


def build_router(current_user: Callable) -> APIRouter:
    router = APIRouter(prefix="/api/game/uniduel")

    def _guard():
        if not g.phase2():
            raise HTTPException(404, "Not found")

    @router.get("")
    async def overview(user: Dict = Depends(current_user)):
        """My duels of the last 14 days, today's count and my university (for the picker)."""
        _guard()
        uid = user["id"]
        try:
            d = await g._rpc("uni_duel_list", {"p_user_id": uid}) or {}
        except Exception as e:                       # the migration may not be run yet
            logger.warning(f"[UNIDUEL] list failed: {type(e).__name__}")
            raise HTTPException(503, "Not ready")
        row = await g._profile_row(uid)
        mine = row.get("university_id")
        uni = next((u for u in await g2.universities() if mine and int(u["id"]) == int(mine)), None)
        return {"items": d.get("items") or [], "sent_today": int(d.get("sent_today") or 0), "limit": LIMIT,
                "my_uni": {"id": int(uni["id"]), "short": str(uni.get("short") or uni.get("name") or ""),
                           "kind": str(uni.get("kind") or "")} if uni else None}

    @router.post("")
    async def create(body: CreateBody, user: Dict = Depends(current_user)):
        _guard()
        c = await g._rpc("uni_duel_create", {"p_user_id": user["id"], "p_to_uni": body.to_uni}) or {}
        if not c.get("ok"):
            reason = c.get("reason") if c.get("reason") in REASONS else "failed"
            if reason == "no_opponent":
                g.event("uni_duel_none")
            raise HTTPException(409, reason)
        g.event("uni_duel_create")
        g._later(lambda: notify_invite(user.get("_bot_token"), c), "uni duel invite")
        return {"id": int(c["id"]), "rival": str(c.get("to_name") or "🙂")[:32], "rival_uni": c.get("to_uni")}

    @router.get("/{duel_id}")
    async def view(duel_id: int, user: Dict = Depends(current_user)):
        _guard()
        if not 0 < duel_id < 10 ** 15:
            raise HTTPException(404, "Not found")
        v = await g._rpc("uni_duel_view", {"p_user_id": user["id"], "p_id": duel_id})
        if not v:
            raise HTTPException(404, "Not found")
        return v

    @router.post("/{duel_id}/answer")
    async def answer(duel_id: int, body: AnswerBody, user: Dict = Depends(current_user)):
        _guard()
        if not 0 < duel_id < 10 ** 15:
            raise HTTPException(404, "Not found")
        r = await g._rpc("uni_duel_answer", {"p_user_id": user["id"], "p_id": duel_id,
                                             "p_idx": body.idx, "p_choice": body.choice}) or {}
        if not r.get("ok"):
            reason = r.get("reason") or "failed"
            raise HTTPException(404 if reason == "not_found" else 409, reason)
        out = {"correct": bool(r["correct"]), "answer": int(r["answer"]), "explanation": r.get("explanation") or None,
               "answered": int(r["answered"]), "right": int(r["right"]), "total": int(r["total"]),
               "done": bool(r.get("done"))}
        s = r.get("settle")
        if s:
            side = "from" if int(s["from_user"]) == int(user["id"]) else "to"
            other = "to" if side == "from" else "from"
            res = s.get("result")
            out["result"] = "draw" if res == "draw" else "won" if res == side else "lost"
            out["rival_right"] = int(s.get(f"{other}_right") or 0)
            out["ball"] = int(s.get(f"{side}_ball") or 0)
            g._later(lambda: notify_settled(user.get("_bot_token"), s), "uni duel result")
        elif r.get("done") and r.get("turn_of"):
            turn = r["turn_of"]
            g._later(lambda: send_turn(user.get("_bot_token"), turn), "uni duel turn")
        return out

    return router


async def send_turn(token: Optional[str], turn: Dict) -> None:
    uid = int(turn["user_id"])
    t = _t(await g2.user_lang(uid))
    text = t["your_turn"].format(name=_e(turn.get("name") or "🙂"), uni=_e(turn.get("uni") or "OTM", 24))
    kb = {"inline_keyboard": [[{"text": t["play"], "web_app": {"url": app_url(f"ud_{int(turn['duel_id'])}")}}]]}
    await send(token, uid, text, kb)
