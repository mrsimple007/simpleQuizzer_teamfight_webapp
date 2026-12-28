"""Gamification phase 1 rules: XP, levels, daily gift, badges, streak freeze, shop.

Pure functions only (no I/O), so every rule is unit-tested. The database side is the bot
repo's migrations/2026-12-20_game_phase1.sql; game_api.py connects the two.
Numbers come from docs/gamification/build-plan.md (owner's decisions, 2026-12-19).
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Dict, Iterable, List, Optional, Set

TASHKENT = timezone(timedelta(hours=5))

# XP
XP_RIGHT = 2            # per right answer in your own quiz or Avtotest
XP_FINISH = 10          # per finished quiz (first finish only)
XP_ANSWER_CAP = 400     # XP from answers per Tashkent day (200 until 2026-12-22)
XP_CREATE = 10          # per quiz made (max CREATE_CAP a day, with STARS_CREATE)
STARS_CREATE = 5
CREATE_CAP = 5           # was 3 (owner, 2026-12-22)
LEVEL_STARS = 20        # ⭐ per level gained

# Phase 2: ball (the university score). Every ball is also XP. Limits per Tashkent day;
# the database applies them (migrations/2026-12-21_game_phase2.sql).
BALL_TOTAL_CAP = 500       # the database's game_award_ball (bot repo 2027-01-04_more_room_a_day.sql); was 300
DAILY_RIGHT_BALL = 10      # per right answer in "Kunlik 10"; +20 for answering all (SQL)
AVT_BALL = 5               # per right Avtotest answer
AVT_CAP_FREE = 50
AVT_CAP_PREMIUM = 100
EXAM_BALL = 20             # passing an Avtotest exam, once a day
ANS_BALL_CAP = 200         # +1 ball per right answer in any quiz, 200 a day (owner, 2026-12-22, was 100; bot repo src/game.py too)
FIX_BALL = 5               # per mistake fixed in review
FIX_CAP = 50
DAILY_MIN_GAP_MS = 1500    # faster answers count for the streak, not for ball
DAILY_LANGS = ("uz", "ru", "en")
UNIVERSITY_KINDS = ("Davlat", "Xususiy", "Filial", "Boshqa")
WEEK_PLAN = {"key": "1_week", "days": 7, "price_uzs": 10000}   # sold in the bot


def avt_cap(premium: bool) -> int:
    return AVT_CAP_PREMIUM if premium else AVT_CAP_FREE


def daily_public(questions: List[Dict]) -> List[Dict]:
    """What the app may see of a daily set: no answers, no source quiz."""
    return [{"idx": i, "question": str(q.get("question") or ""),
             "options": [str(o) for o in (q.get("options") or [])]} for i, q in enumerate(questions)]


# Daily gift: ⭐ for days 1..7; day 7 also gives a streak freeze (database side)
GIFT_REWARDS = [10, 15, 20, 25, 30, 40, 50]

MAX_FREEZES = 2
FREEZE_PRICE = 100
# 🛍 Shop v2 (owner, 2026-12-21, ADR 0019). The app draws every item; the server only knows
# ids, prices, rarity and who may wear what. Ids are bits in the database (1..30): never reuse one.
# Frames for sale: id -> price. 1..6 are the original frames, same prices.
FRAMES = {1: 150, 2: 200, 3: 250, 4: 300, 5: 400, 6: 500,
          7: 700, 8: 1000, 9: 2000, 10: 150}
# Frames that are only earned, never sold: id -> (stat, need). Bits 11..13: the database
# (game_unlock_frames) accepts no other bit for free.
EARN_FRAMES = {11: ("duel_wins", 10), 12: ("certificates", 1), 13: ("founder", 1)}
FOUNDER_BEFORE = date(2027, 2, 1)      # 🏅 Asoschi: game profile made before this Tashkent day
RARITY_ORDER = ("common", "rare", "epic", "legend")
FRAME_RARITY = {1: "common", 2: "common", 10: "common", 3: "rare", 4: "rare", 5: "rare",
                6: "epic", 7: "epic", 8: "epic", 9: "legend", 11: "epic", 12: "legend", 13: "epic"}
# Name emoji: id -> price (the app maps ids to characters). Rarity follows the price.
EMOJI = {1: 30, 2: 30, 3: 40, 4: 50, 5: 50, 6: 60, 7: 80, 8: 80, 9: 80}


def emoji_rarity(price: int) -> str:
    return "common" if price < 50 else "rare" if price < 80 else "epic"


def wearable_frames() -> Set[int]:
    return set(FRAMES) | set(EARN_FRAMES)


def earned_frames(stats: Dict, joined: Optional[date]) -> int:
    """Bits of the earn-only frames this player has reached (owned or not).
    stats: game_badge_stats (duel_wins, certificates). joined: day the game profile was made."""
    have = {"duel_wins": int(stats.get("duel_wins") or 0), "certificates": int(stats.get("certificates") or 0),
            "founder": 1 if joined and joined < FOUNDER_BEFORE else 0}
    mask = 0
    for fid, (stat, need) in EARN_FRAMES.items():
        if have[stat] >= need:
            mask |= 1 << fid
    return mask


def level_floor(level: int) -> int:
    """Total XP needed to reach `level` (level 1 = 0 XP). 25·L·(L−1): level 2 = 50,
    level 5 = 500, level 10 = 2250, about 2–3 weeks of daily play."""
    return 25 * level * (level - 1)


def level_of(xp: int) -> Dict:
    xp = max(0, int(xp or 0))
    level = 1
    while level_floor(level + 1) <= xp and level < 999:
        level += 1
    lo, hi = level_floor(level), level_floor(level + 1)
    return {"level": level, "into": xp - lo, "need": hi - lo}


def answer_counters(is_correct: bool, now: Optional[datetime] = None) -> Dict[str, int]:
    """Lifetime counters for one answer: count, right, and the early-bird / night-owl hours."""
    hour = (now or datetime.now(TASHKENT)).astimezone(TASHKENT).hour
    out = {"answers": 1, "right": 1 if is_correct else 0}
    if hour < 7:
        out["early"] = 1
    elif hour >= 23:
        out["night"] = 1
    return out


def finish_counters(correct: int, total: int, exam_passed: bool = False) -> Dict[str, int]:
    out = {"finished": 1}
    if total > 0 and correct >= total:
        out["perfect"] = 1
    if exam_passed:
        out["exams"] = 1
    return out


def missed_days(active: Iterable[date], frozen: Iterable[date], today: date, freezes: int) -> List[date]:
    """Days a freeze should cover so the 🔥 streak survives: the gap between the last
    active (or frozen) day and yesterday, if it is 1–2 days and there are enough freezes.
    Today never counts as missed: the user still has today to play."""
    seen: Set[date] = {d for d in active if d < today} | {d for d in frozen if d < today}
    if not seen or freezes <= 0:
        return []
    last = max(seen)
    gap = [last + timedelta(days=i) for i in range(1, (today - last).days)]
    if 1 <= len(gap) <= min(freezes, MAX_FREEZES):
        return gap
    return []


# Badges: bit number is stored in the database, so never renumber; only append.
@dataclass(frozen=True)
class Badge:
    bit: int
    key: str
    group: str
    stars: int
    test: Callable[[Dict], bool]
    secret: bool = False        # shown as "???" until earned


def _c(ctx: Dict, key: str) -> int:
    return int((ctx.get("counters") or {}).get(key) or 0)


def _s(ctx: Dict, key: str) -> int:
    """A number from game_badge_stats (duel wins, friends who joined, lifetime ball)."""
    return int((ctx.get("stats") or {}).get(key) or 0)


BADGES: List[Badge] = [
    Badge(0, "first_quiz", "learn", 20, lambda x: _c(x, "finished") >= 1),
    Badge(1, "quizzes_10", "learn", 50, lambda x: _c(x, "finished") >= 10),
    Badge(2, "quizzes_50", "learn", 100, lambda x: _c(x, "finished") >= 50),
    Badge(3, "perfect", "learn", 30, lambda x: _c(x, "perfect") >= 1),
    Badge(4, "perfect_10", "learn", 80, lambda x: _c(x, "perfect") >= 10),
    Badge(5, "answers_100", "learn", 20, lambda x: _c(x, "answers") >= 100),
    Badge(6, "answers_1000", "learn", 100, lambda x: _c(x, "answers") >= 1000),
    Badge(7, "streak_7", "streak", 50, lambda x: x.get("best_streak", 0) >= 7),
    Badge(8, "streak_30", "streak", 200, lambda x: x.get("best_streak", 0) >= 30),
    Badge(9, "streak_100", "streak", 500, lambda x: x.get("best_streak", 0) >= 100),
    Badge(10, "creator", "create", 20, lambda x: _c(x, "created") >= 1),
    Badge(11, "creator_10", "create", 80, lambda x: _c(x, "created") >= 10),
    Badge(12, "avt_exam", "learn", 50, lambda x: _c(x, "exams") >= 1),
    Badge(13, "early", "streak", 20, lambda x: _c(x, "early") >= 1),
    Badge(14, "night", "streak", 20, lambda x: _c(x, "night") >= 1),
    Badge(15, "gift_week", "streak", 30, lambda x: _c(x, "gift7") >= 1),
    Badge(16, "freeze_used", "streak", 20, lambda x: _c(x, "freezes_used") >= 1),
    Badge(17, "level_5", "level", 50, lambda x: x.get("level", 1) >= 5),
    Badge(18, "level_10", "level", 100, lambda x: x.get("level", 1) >= 10),
    Badge(19, "fixed_50", "learn", 50, lambda x: _c(x, "fixed") >= 50),
    # 2026-12-21: duels, friends, university ball, Kunlik 10 (ctx["stats"]: game_badge_stats)
    Badge(20, "duel_win", "duel", 30, lambda x: _s(x, "duel_wins") >= 1),
    Badge(21, "duel_win_10", "duel", 100, lambda x: _s(x, "duel_wins") >= 10),
    Badge(22, "duel_win_50", "duel", 300, lambda x: _s(x, "duel_wins") >= 50),
    Badge(23, "invite_3", "otm", 50, lambda x: _s(x, "invites") >= 3),
    Badge(24, "invite_10", "otm", 150, lambda x: _s(x, "invites") >= 10),
    Badge(25, "invite_30", "otm", 400, lambda x: _s(x, "invites") >= 30),
    Badge(26, "ball_500", "otm", 50, lambda x: _s(x, "ball") >= 500),
    Badge(27, "ball_2000", "otm", 150, lambda x: _s(x, "ball") >= 2000),
    Badge(28, "ball_10000", "otm", 500, lambda x: _s(x, "ball") >= 10000),
    Badge(29, "kunlik_7", "kunlik", 50, lambda x: _c(x, "kunlik_done") >= 7),
    Badge(30, "kunlik_30", "kunlik", 200, lambda x: _c(x, "kunlik_done") >= 30),
    Badge(31, "kunlik_perfect", "kunlik", 50, lambda x: _c(x, "kunlik_perfect") >= 1),
    # 2026-12-21, second set
    Badge(32, "conqueror", "duel", 100, lambda x: _s(x, "uni_beaten") >= 5),
    Badge(33, "win_streak_3", "duel", 80, lambda x: _s(x, "win_streak") >= 3),
    Badge(34, "flawless_duel", "duel", 50, lambda x: _s(x, "flawless") >= 1),
    Badge(35, "champion_week", "otm", 150, lambda x: _s(x, "champion") >= 1),
    Badge(36, "certificate", "otm", 200, lambda x: _s(x, "certificates") >= 1),
    Badge(37, "kunlik_early", "kunlik", 50, lambda x: _c(x, "kunlik_early") >= 1),
    Badge(38, "author_50", "create", 150, lambda x: _s(x, "author_players") >= 50),
    Badge(39, "comeback", "streak", 50, lambda x: _c(x, "kunlik_comeback") >= 1, secret=True),
    # 2026-12-28: a week in the players board's top 3 (bot: week_rewards_simplequiz; the ⭐ come every week)
    Badge(40, "week_top3", "otm", 150, lambda x: _s(x, "week_top3") >= 1),
]
_BY_BIT = {b.bit: b for b in BADGES}
assert len(_BY_BIT) == len(BADGES), "badge bits must be unique"


def earned_bits(ctx: Dict) -> int:
    bits = 0
    for b in BADGES:
        try:
            if b.test(ctx):
                bits |= 1 << b.bit
        except (TypeError, ValueError):
            continue
    return bits


def bit_stars() -> List[int]:
    """⭐ per bit, index = bit (the database reads it 1-based as p_bit_stars[bit + 1])."""
    size = max(_BY_BIT) + 1
    return [(_BY_BIT[i].stars if i in _BY_BIT else 0) for i in range(size)]


def badge_keys(bits: int) -> List[str]:
    return [b.key for b in BADGES if bits & (1 << b.bit)]


def badges_view(held: int) -> List[Dict]:
    return [{"key": b.key, "group": b.group, "stars": b.stars, "earned": bool(held & (1 << b.bit)),
             **({"secret": True} if b.secret else {})} for b in BADGES]


def next_gift_step(gift_step: int, gift_day: Optional[date], frozen: Iterable[date], today: date) -> Dict:
    """What the gift sheet shows: whether today's gift is taken, and which day comes next.
    Mirrors game_claim_gift in SQL (the database decides when claiming)."""
    if gift_day and gift_day >= today:
        return {"claimed_today": True, "step": gift_step}
    frozen_set = set(frozen)
    cont = bool(gift_day) and gift_step > 0 and all(
        (gift_day + timedelta(days=i)) in frozen_set for i in range(1, (today - gift_day).days))
    return {"claimed_today": False, "step": (gift_step % 7) + 1 if cont else 1}


def shop_view(stars: int, freezes: int, owned: int, frame: int, emoji_owned: int = 0, emoji: int = 0,
              stats: Optional[Dict] = None, today: Optional[date] = None) -> List[Dict]:
    """Every shop item. kind: use (freeze), frame (sold), earn (earn-only frame), emoji.
    Earn items carry have/need for the progress bar; `closed` when it can no longer be earned."""
    stats = stats or {}
    items = [{"id": "freeze", "kind": "use", "price": FREEZE_PRICE, "held": freezes, "max": MAX_FREEZES,
              "can_buy": freezes < MAX_FREEZES and stars >= FREEZE_PRICE}]
    for fid, price in FRAMES.items():
        own = bool(owned & (1 << fid))
        items.append({"id": f"frame_{fid}", "kind": "frame", "frame": fid, "price": price,
                      "rarity": FRAME_RARITY[fid], "owned": own, "worn": frame == fid,
                      "can_buy": not own and stars >= price})
    for fid, (stat, need) in EARN_FRAMES.items():
        own = bool(owned & (1 << fid))
        item = {"id": f"frame_{fid}", "kind": "earn", "frame": fid, "price": 0, "rarity": FRAME_RARITY[fid],
                "owned": own, "worn": frame == fid, "can_buy": False, "need": need,
                "have": need if own else min(need, int(stats.get(stat) or 0))}
        if stat == "founder":
            item["until"] = FOUNDER_BEFORE.isoformat()
            item["closed"] = not own and bool(today) and today >= FOUNDER_BEFORE
        items.append(item)
    for eid, price in EMOJI.items():
        own = bool(emoji_owned & (1 << eid))
        items.append({"id": f"emoji_{eid}", "kind": "emoji", "emoji": eid, "price": price,
                      "rarity": emoji_rarity(price), "owned": own, "worn": emoji == eid,
                      "can_buy": not own and stars >= price})
    return items


def parse_date(value) -> Optional[date]:
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None
