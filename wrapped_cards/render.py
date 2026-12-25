# COPY of the bot repo's src/wrapped_render.py (2026-12-25, logo badge version), only the imports and
# the font/brand folders changed. It draws the share pictures of the app's 2026 story. Keep in step with
# the bot by copying again; it is dead after 16 Jan 2027 and can then be deleted with wrapped_cards/.
"""🎆 2026 year-in-review cards (Pillow only). ADR 0024.

render_cards(stats, lang, name) -> list of JPEG bytes (1080x1350, 3 to 5 cards):
  1 cover · 2 numbers + accuracy ring · 3 the year as a day-by-day calendar + months
  4 top subjects (if any) · 5 creator + "top X%" dot grid (if either applies)
  6 the family: "Siz SimpleQuizzer oilasidasiz", the whole community's year, New Year wishes
    (when stats.community has 20+ players; wrapped_2026_rank / _one store it)
render_cover(stats, lang, name) -> the cover alone (the bot's one-message teaser).
render_story(stats, lang, name) -> JPEG bytes (1080x1920): the poster to share, with a QR code.
`stats` is the JSON from wrapped_2026_stats; no I/O here.

Look: mesh gradients with film grain, Unbounded (display, OFL, assets/wrapped/fonts) over Manrope
(body), story-style progress bars on top, one accent per card. Latin + Cyrillic only: names and
titles go through clean().
"""
from __future__ import annotations

import io
import math
import re
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from wrapped_cards.cert import BOT_LINK, MONTHS, qr_image
from wrapped_cards.cert import font as cert_font

CW, CH = 1080, 1350
SW, SH = 1080, 1920
M = 84                                    # side margin
RGB = Tuple[int, int, int]
SHARE_URL = "https://t.me/SimpleQuizzer_bot?start=src_wrapped2026"

INK = (14, 11, 30)
PAPER = (246, 242, 232)
WHITE = (255, 255, 255)
VIOLET = (108, 75, 255)
CORAL = (255, 90, 95)
LIME = (198, 255, 61)
SKY = (61, 214, 255)
SUN = (255, 200, 61)
PLUM = (58, 20, 110)
TEAL = (0, 120, 140)

# (mesh colours, accent, text) per card
THEMES = {
    "cover":    ([(28, 12, 70), VIOLET, CORAL, (255, 140, 80)], LIME, WHITE),
    "numbers":  ([(6, 24, 60), (20, 90, 200), SKY, VIOLET], LIME, WHITE),
    "calendar": ([PAPER, (236, 228, 255), (255, 232, 220), PAPER], VIOLET, INK),
    "subjects": ([(10, 30, 22), (20, 90, 60), (90, 160, 40), (10, 50, 40)], LIME, WHITE),
    "creator":  ([(60, 10, 40), CORAL, SUN, PLUM], LIME, WHITE),
    "story":    ([(20, 8, 56), VIOLET, CORAL, (0, 90, 140)], LIME, WHITE),
    "family":   ([(6, 12, 40), (20, 36, 110), (80, 24, 110), (8, 70, 96)], SUN, WHITE),
}

T = {
    "uz": {
        "brand": "SimpleQuizzer · 2026", "sticker": "Yil yakuni",
        "cover_kicker": "SimpleQuizzer bilan", "cover_title": "2026-yilingiz",
        "cover_sub": "{name}, bu yil bilim yo'lingizda nimalar bo'ldi — ko'ring",
        "cover_hint": "Varaqlang",
        "this_year": "Bu yil siz", "quizzes": "ta quiz yechdingiz",
        "questions": "savol", "correct": "to'g'ri javob", "time": "bilim olishga",
        "h": "{h} soat", "hm": "{h} soat {m} daq", "m": "{m} daqiqa", "accuracy": "aniqlik",
        "acc_note": {90: "Ajoyib aniqlik!", 75: "Kuchli natija", 0: "O'sish yo'lidasiz"},
        "calendar": "Yilingiz\nkunma-kun", "best_day": "Eng faol kun", "best_day_n": "{n} ta quiz",
        "best_month": "Eng faol oy", "active_days": "faol kun", "joined": "Biz bilan {y}-yil {m}dan beri",
        "joined_old": "2026-yilgacha ham biz bilan", "less": "kam", "more": "ko'p",
        "months_short": ["Yan", "Fev", "Mar", "Apr", "May", "Iyn", "Iyl", "Avg", "Sen", "Okt", "Noy", "Dek"],
        "subjects": "Sevimli\nmavzularingiz", "times": "{n} marta",
        "creator": "Siz ham ustozsiz", "created": "ta quiz yaratdingiz", "reach": "{r} kishi ularni yechdi",
        "rank_title": "Eng faol", "rank_line": "Har 100 o'quvchidan siz eng yaxshi {p} tasi qatoridasiz",
        "rank_sub": "{n} nafar o'quvchi orasida, to'g'ri javoblar soni bo'yicha",
        "story_title": "Mening 2026-yilim", "s_quizzes": "quiz", "s_correct": "to'g'ri javob",
        "s_accuracy": "aniqlik", "s_days": "faol kun", "s_top": "Sevimli mavzu", "s_rank": "Eng faol {p}%",
        "story_cta": "Sen ham sinab ko'r", "scan": "Skanerlang", "friend": "Do'stim",
        "fam_kicker": "Bizning oila", "fam_title": "Siz SimpleQuizzer\noilasidasiz",
        "fam_players": "o'quvchi", "fam_quizzes": "ta quiz yechildi", "fam_questions": "ta savolga javob berildi",
        "fam_thanks": "Biz bilan birga bo'lganingiz uchun rahmat! 2027-yilda ham birgamiz.",
        "fam_wish": "Yangi yil muborak!", "mln": "mln", "k": "ming",
        "fam_mine": "Ulardan {q} tasi — sizniki", "fam_mine_pct": "Ulardan {q} tasi — sizniki ({p}%)",
    },
    "ru": {
        "brand": "SimpleQuizzer · 2026", "sticker": "Итоги года",
        "cover_kicker": "Вместе с SimpleQuizzer", "cover_title": "Ваш 2026 год",
        "cover_sub": "{name}, посмотрите, каким был ваш путь к знаниям",
        "cover_hint": "Листайте",
        "this_year": "В этом году", "quizzes": "квизов решено",
        "questions": "вопросов", "correct": "верных ответов", "time": "на учёбу",
        "h": "{h} ч", "hm": "{h} ч {m} мин", "m": "{m} мин", "accuracy": "точность",
        "acc_note": {90: "Блестящая точность!", 75: "Сильный результат", 0: "Вы на пути роста"},
        "calendar": "Ваш год\nпо дням", "best_day": "Самый активный день", "best_day_n": "квизов: {n}",
        "best_month": "Лучший месяц", "active_days": "активных дней", "joined": "С нами с {m} {y} года",
        "joined_old": "С нами ещё с 2025 года", "less": "меньше", "more": "больше",
        "months_short": ["Янв", "Фев", "Мар", "Апр", "Май", "Июн", "Июл", "Авг", "Сен", "Окт", "Ноя", "Дек"],
        "subjects": "Ваши\nлюбимые темы", "times": "{n} раз",
        "creator": "Вы ещё и автор", "created": "квизов создано", "reach": "Их решили {r} человек",
        "rank_title": "Топ", "rank_line": "Из каждых 100 участников вы среди {p} лучших",
        "rank_sub": "среди {n} участников, по числу верных ответов",
        "story_title": "Мой 2026 год", "s_quizzes": "квизов", "s_correct": "верных ответов",
        "s_accuracy": "точность", "s_days": "активных дней", "s_top": "Любимая тема", "s_rank": "Топ-{p}%",
        "story_cta": "Попробуй и ты", "scan": "Сканируй", "friend": "Друг",
        "fam_kicker": "Наша семья", "fam_title": "Вы в семье\nSimpleQuizzer",
        "fam_players": "участников", "fam_quizzes": "квизов решено", "fam_questions": "ответов на вопросы",
        "fam_thanks": "Спасибо, что были с нами! В 2027 году — снова вместе.",
        "fam_wish": "С Новым годом!", "mln": "млн", "k": "тыс.",
        "fam_mine": "{q} из них — ваши", "fam_mine_pct": "{q} из них — ваши ({p}%)",
    },
    "en": {
        "brand": "SimpleQuizzer · 2026", "sticker": "Year in review",
        "cover_kicker": "With SimpleQuizzer", "cover_title": "Your 2026",
        "cover_sub": "{name}, here is how your year of learning went",
        "cover_hint": "Swipe",
        "this_year": "This year you", "quizzes": "quizzes solved",
        "questions": "questions", "correct": "right answers", "time": "learning",
        "h": "{h} h", "hm": "{h} h {m} min", "m": "{m} min", "accuracy": "accuracy",
        "acc_note": {90: "Brilliant accuracy!", 75: "Strong result", 0: "Growing every day"},
        "calendar": "Your year,\nday by day", "best_day": "Busiest day", "best_day_n": "{n} quizzes",
        "best_month": "Best month", "active_days": "active days", "joined": "With us since {m} {y}",
        "joined_old": "With us since before 2026", "less": "less", "more": "more",
        "months_short": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
        "subjects": "Your top\nsubjects", "times": "{n} times",
        "creator": "You teach, too", "created": "quizzes created", "reach": "{r} people solved them",
        "rank_title": "Top", "rank_line": "Out of every 100 players, you are among the best {p}",
        "rank_sub": "of {n} players, by right answers",
        "story_title": "My 2026", "s_quizzes": "quizzes", "s_correct": "right answers",
        "s_accuracy": "accuracy", "s_days": "active days", "s_top": "Top subject", "s_rank": "Top {p}%",
        "story_cta": "Try it yourself", "scan": "Scan me", "friend": "Friend",
        "fam_kicker": "Our family", "fam_title": "You are part of\nthe SimpleQuizzer family",
        "fam_players": "learners", "fam_quizzes": "quizzes solved", "fam_questions": "questions answered",
        "fam_thanks": "Thank you for being with us! Together again in 2027.",
        "fam_wish": "Happy New Year!", "mln": "M", "k": "K",
        "fam_mine": "{q} of them were yours", "fam_mine_pct": "{q} of them were yours ({p}%)",
    },
}
MONTHS_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
             "October", "November", "December"]
RANK_SHOWN_UP_TO = 50          # "top 67%" is not a compliment: only the top half
RANK_MIN_PLAYERS = 20
FAMILY_MIN_PLAYERS = 20        # a "family" of 3 testers is not a story

_DRAWABLE = re.compile(r"[^\u0020-\u024F\u0400-\u04FF\u02BB\u02BC\u2018\u2019\u201C\u201D\u2013\u2014\u2026№]")
FONT_DIR = Path(__file__).resolve().parent / "fonts"


# ── text helpers (also used by src/wrapped.py and the tests) ──

def t(lang: Optional[str]) -> Dict:
    return T.get(lang or "uz", T["uz"])


def clean(text: Optional[str], limit: int = 40) -> str:
    """Drop emoji and scripts the fonts lack; collapse spaces; cut to `limit` with an ellipsis."""
    s = re.sub(r"\s+", " ", _DRAWABLE.sub("", text or "")).strip()
    return s if len(s) <= limit else s[: limit - 1].rstrip() + "…"


def num(n) -> str:
    return f"{int(n or 0):,}".replace(",", " ")


def month_name(m: int, lang: str, case: str = "nom") -> str:
    if lang == "en":
        return MONTHS_EN[m - 1]
    if lang == "ru":
        return MONTHS["ru_of" if case == "of" else "ru"][m - 1]
    return MONTHS["uz"][m - 1]


def day_text(iso: Optional[str], lang: str) -> str:
    if not iso:
        return "—"
    d = date.fromisoformat(str(iso)[:10])
    if lang == "en":
        return f"{MONTHS_EN[d.month - 1][:3]} {d.day}"
    if lang == "ru":
        return f"{d.day} {MONTHS['ru_of'][d.month - 1]}"
    return f"{d.day}-{MONTHS['uz'][d.month - 1]}"


def time_text(minutes: int, lang: str) -> str:
    h, m = divmod(int(minutes or 0), 60)
    tt = t(lang)
    if h >= 10 or (h and not m):
        return tt["h"].format(h=h)
    return tt["hm"].format(h=h, m=m) if h else tt["m"].format(m=m)


def show_rank(stats: Dict) -> bool:
    p = stats.get("top_pct")
    return p is not None and int(p) <= RANK_SHOWN_UP_TO and int(stats.get("players") or 0) >= RANK_MIN_PLAYERS


def joined_text(stats: Dict, lang: str) -> Optional[str]:
    j = stats.get("joined")
    if not j:
        return None
    jd = date.fromisoformat(str(j)[:10])
    tt = t(lang)
    if jd.year < 2026:
        return tt["joined_old"]
    return tt["joined"].format(m=month_name(jd.month, lang, "of" if lang == "ru" else "nom"), y=jd.year)


# ── fonts ──

def show_family(stats: Dict) -> bool:
    c = stats.get("community") or {}
    try:
        return int(c.get("players") or 0) >= FAMILY_MIN_PLAYERS
    except (TypeError, ValueError):
        return False


def compact(n, lang: str) -> str:
    """1 234 567 -> "1,2 mln"; under a million: spaced digits."""
    n = int(n or 0)
    if n >= 1_000_000:
        v = f"{n / 1_000_000:.1f}".rstrip("0").rstrip(".")
        return (v if lang == "en" else v.replace(".", ",")) + " " + t(lang)["mln"]
    return num(n)


def my_share(stats: Dict, lang: str) -> Optional[str]:
    """ "Ulardan 148 tasi — sizniki", with the percent when it is at least 0.1% (smaller reads as nothing)."""
    q = int(stats.get("quizzes") or 0)
    total = int((stats.get("community") or {}).get("quizzes") or 0)
    if q <= 0 or total <= 0:
        return None
    p = q * 100 / total
    tt = t(lang)
    if p < 0.1:
        return tt["fam_mine"].format(q=num(q))
    ps = f"{p:.0f}" if p >= 10 else f"{p:.1f}".rstrip("0").rstrip(".")
    return tt["fam_mine_pct"].format(q=num(q), p=ps if lang == "en" else ps.replace(".", ","))


def plan(stats: Dict) -> Tuple[bool, bool, bool]:
    """Which optional cards this user gets: subjects, creator/rank, family."""
    has_sub = bool([s for s in (stats.get("subjects") or []) if clean(s.get("title"))])
    has_cre = bool(int(stats.get("created") or 0) or show_rank(stats))
    return has_sub, has_cre, show_family(stats)


@lru_cache(maxsize=96)
def disp(size: int, weight: int = 800) -> ImageFont.FreeTypeFont:
    """Unbounded (display). Falls back to Manrope if the file is missing."""
    try:
        f = ImageFont.truetype(str(FONT_DIR / "Unbounded-VF.ttf"), size)
        try:
            f.set_variation_by_axes([max(200, min(900, weight))])
        except Exception:
            pass
        return f
    except OSError:
        return cert_font("sans", size, weight)


def body(size: int, weight: int = 600) -> ImageFont.FreeTypeFont:
    return cert_font("sans", size, weight)


# ── painting ──

@lru_cache(maxsize=4)
def _grain(w: int, h: int) -> Image.Image:
    n = Image.effect_noise((w, h), 48).point(lambda v: int(128 + (v - 128) * 0.32))
    return n.convert("RGB")


def mesh(w: int, h: int, colors: Sequence[RGB], seed: int = 0) -> Image.Image:
    """Soft mesh gradient: big blurred colour fields on a small canvas, scaled up, with grain."""
    sw, sh = 120, int(120 * h / w)
    base = Image.new("RGB", (sw, sh), colors[0])
    d = ImageDraw.Draw(base)
    spots = [(0.15, 0.10, 0.75), (0.95, 0.35, 0.70), (0.25, 0.95, 0.80), (0.85, 1.00, 0.55)]
    for i, col in enumerate(colors[1:]):
        x, y, r = spots[(i + seed) % len(spots)]
        rr = r * sw
        d.ellipse((x * sw - rr, y * sh - rr, x * sw + rr, y * sh + rr), fill=col)
    img = base.filter(ImageFilter.GaussianBlur(sw * 0.22)).resize((w, h), Image.BICUBIC)
    return ImageChops.overlay(img, _grain(w, h))


def layer(size) -> Tuple[Image.Image, ImageDraw.ImageDraw]:
    lay = Image.new("RGBA", size, (0, 0, 0, 0))
    return lay, ImageDraw.Draw(lay)


def stamp(img: Image.Image, lay: Image.Image) -> Image.Image:
    return Image.alpha_composite(img.convert("RGBA"), lay).convert("RGB")


def wrap(text: str, fnt, max_w: int) -> List[str]:
    out: List[str] = []
    for para in text.split("\n"):
        cur = ""
        for word in para.split():
            if fnt.getlength(word) > max_w:                  # one unbreakable word: cut it
                while len(word) > 1 and fnt.getlength(word + "…") > max_w:
                    word = word[:-1]
                word += "…"
            trial = f"{cur} {word}".strip()
            if fnt.getlength(trial) <= max_w or not cur:
                cur = trial
            else:
                out.append(cur)
                cur = word
        out.append(cur)
    return out


def text(d, xy, s: str, fnt, fill, max_w: int = 912, lh: float = 1.16, anchor: str = "la") -> int:
    x, y = xy
    for ln in wrap(s, fnt, max_w):
        d.text((x, y), ln, font=fnt, fill=fill, anchor=anchor)
        y += int(fnt.size * lh)
    return y


def fit(s: str, max_w: int, size: int, weight: int = 800, min_size: int = 40, family=disp):
    while size > min_size and family(size, weight).getlength(s) > max_w:
        size -= 6
    return family(size, weight)


def hollow(img: Image.Image, xy, s: str, fnt, color, width: int = 5, anchor: str = "la") -> Image.Image:
    """Outlined (hollow) lettering."""
    lay, d = layer(img.size)
    d.text(xy, s, font=fnt, fill=color + (255,), stroke_width=width, stroke_fill=color + (255,), anchor=anchor)
    d.text(xy, s, font=fnt, fill=(0, 0, 0, 0), anchor=anchor)
    return stamp(img, lay)


def pill(d, xy, s: str, fnt, bg, fg, pad=(26, 14), anchor_right=False) -> Tuple[int, int, int, int]:
    w = int(fnt.getlength(s)) + pad[0] * 2
    h = fnt.size + pad[1] * 2
    x, y = xy
    if anchor_right:
        x -= w
    d.rounded_rectangle((x, y, x + w, y + h), h // 2, fill=bg)
    d.text((x + pad[0], y + h / 2), s, font=fnt, fill=fg, anchor="lm")
    return x, y, x + w, y + h


BRAND_DIR = Path(__file__).resolve().parent / "brand"


@lru_cache(maxsize=8)
def badge(size: int) -> Optional[Image.Image]:
    """The SimpleQuizzer logo mark on its navy rounded square (assets/brand/badge.png), or None."""
    try:
        return Image.open(BRAND_DIR / "badge.png").convert("RGBA").resize((size, size), Image.LANCZOS)
    except Exception:
        return None


def put_badge(img: Image.Image, xy: Tuple[int, int], size: int = 58) -> None:
    """Paste the logo badge; without the file, the old white 'SQ' circle."""
    b = badge(size)
    if b is not None:
        if img.mode == "RGBA":
            img.alpha_composite(b, xy)
        else:
            img.paste(b, xy, b)
        return
    d = ImageDraw.Draw(img)
    x, y = xy
    d.ellipse((x, y, x + size, y + size), fill=WHITE)
    d.text((x + size / 2, y + size / 2), "SQ", font=disp(22, 800), fill=INK, anchor="mm")


def chrome(img: Image.Image, idx: int, total: int, lang: str, fg: RGB) -> Image.Image:
    """Story-style progress bars, the brand mark and the bot link: the same frame on every card."""
    lay, d = layer(img.size)
    w, h = img.size
    gap, top = 10, 40
    seg = (w - 2 * M - gap * (total - 1)) / total
    for i in range(total):
        x0 = M + i * (seg + gap)
        a = 235 if i <= idx else 70
        d.rounded_rectangle((x0, top, x0 + seg, top + 7), 4, fill=fg + (a,))
    put_badge(lay, (M, 79), 64)
    d.text((M + 84, 111), t(lang)["brand"], font=body(30, 700), fill=fg + (235,), anchor="lm")
    d.text((w - M, h - 64), BOT_LINK, font=body(28, 600), fill=fg + (190,), anchor="rs")
    return stamp(img, lay)


def jpeg(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=86, optimize=True, progressive=True)
    return buf.getvalue()


# ── cards ──

def card_cover(stats, lang, name, idx, total) -> bytes:
    cols, acc, fg = THEMES["cover"]
    tt = t(lang)
    img = mesh(CW, CH, cols, 0)
    img = hollow(img, (M - 10, 215), "20", disp(360, 900), WHITE, 6)
    lay, d = layer(img.size)
    d.text((M - 10, 520), "26", font=disp(360, 900), fill=acc + (255,))
    img = stamp(img, lay)
    # rotated sticker
    st, sd = layer((520, 150))
    sf = disp(40, 800)
    sw = int(sf.getlength(tt["sticker"])) + 70
    sd.rounded_rectangle((10, 30, 10 + sw, 120), 45, fill=CORAL + (255,))
    sd.text((10 + sw / 2, 75), tt["sticker"], font=sf, fill=WHITE + (255,), anchor="mm")
    st = st.rotate(8, resample=Image.BICUBIC, expand=True)
    base = img.convert("RGBA")
    base.alpha_composite(st, (CW - M - st.width + 30, 250))
    img = base.convert("RGB")
    d = ImageDraw.Draw(img)
    d.text((M, 905), tt["cover_kicker"], font=body(40, 800), fill=acc)
    y = text(d, (M, 962), tt["cover_title"], fit(tt["cover_title"], 900, 84, 800), fg)
    text(d, (M, y + 14), tt["cover_sub"].format(name=name), body(36, 700), WHITE, max_w=860, lh=1.3)
    hint = tt["cover_hint"] + "  →"
    pill(d, (CW - M, CH - 170), hint, body(30, 800), acc, INK, anchor_right=True)
    return jpeg(chrome(img, idx, total, lang, fg))


def ring(img: Image.Image, center, r: int, width: int, pct: float, color: RGB, track=(255, 255, 255)) -> Image.Image:
    ss = 3                                               # supersample for smooth arcs
    size = (2 * r + width) * ss
    lay = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    box = (width * ss / 2, width * ss / 2, size - width * ss / 2, size - width * ss / 2)
    d.arc(box, 0, 360, fill=track + (60,), width=width * ss)
    if pct > 0:
        d.arc(box, -90, -90 + 360 * min(pct, 100) / 100, fill=color + (255,), width=width * ss)
        for ang in (-90, -90 + 360 * min(pct, 100) / 100):     # round caps
            a = math.radians(ang)
            cx = size / 2 + (r - width / 2) * ss * math.cos(a)
            cy = size / 2 + (r - width / 2) * ss * math.sin(a)
            d.ellipse((cx - width * ss / 2, cy - width * ss / 2, cx + width * ss / 2, cy + width * ss / 2),
                      fill=color + (255,))
    lay = lay.resize((size // ss, size // ss), Image.LANCZOS)
    base = img.convert("RGBA")
    base.alpha_composite(lay, (int(center[0] - lay.width / 2), int(center[1] - lay.height / 2)))
    return base.convert("RGB")


def card_numbers(stats, lang, idx, total) -> bytes:
    cols, acc, fg = THEMES["numbers"]
    tt = t(lang)
    img = mesh(CW, CH, cols, 1)
    d = ImageDraw.Draw(img)
    d.text((M, 215), tt["this_year"], font=body(40, 700), fill=(200, 230, 255))
    big = num(stats.get("quizzes"))
    d.text((M - 6, 270), big, font=fit(big, 912, 330, 900), fill=acc)
    d.text((M, 640), tt["quizzes"], font=disp(54, 800), fill=fg)
    # accuracy ring
    a = int(stats.get("accuracy") or 0)
    cx, cy, r = M + 175, 960, 150
    img = ring(img, (cx, cy), r, 34, a, acc)
    d = ImageDraw.Draw(img)
    d.text((cx, cy - 14), f"{a}%", font=fit(f"{a}%", 2 * (r - 34) - 40, 64, 900), fill=fg, anchor="mm")
    d.text((cx, cy + 52), tt["accuracy"], font=body(28, 700), fill=(200, 230, 255), anchor="mm")
    note = next(v for k, v in sorted(tt["acc_note"].items(), reverse=True) if a >= k)
    # three stats, stacked right of the ring
    rows = [(num(stats.get("questions")), tt["questions"]), (num(stats.get("correct")), tt["correct"]),
            (time_text(stats.get("minutes") or 0, lang), tt["time"])]
    x0, y = cx + r + 80, 790
    lay, ld = layer(img.size)
    for v, lab in rows:
        ld.rounded_rectangle((x0, y, CW - M, y + 104), 26, fill=(255, 255, 255, 34), outline=(255, 255, 255, 70), width=2)
        lf = body(26, 700)
        room = CW - M - x0 - 26 - 24 - int(lf.getlength(lab)) - 20
        ld.text((x0 + 26, y + 52), v, font=fit(v, room, 44, 800, 22), fill=fg + (255,), anchor="lm")
        ld.text((CW - M - 24, y + 52), lab, font=lf, fill=(200, 230, 255, 255), anchor="rm")
        y += 120
    img = stamp(img, lay)
    d = ImageDraw.Draw(img)
    pill(d, (M, 1170), note, body(30, 800), acc, INK)
    return jpeg(chrome(img, idx, total, lang, fg))


LEVELS = [(226, 219, 204), (196, 182, 255), (150, 120, 255), (108, 75, 255), (255, 90, 95)]


def card_calendar(stats, lang, idx, total) -> bytes:
    cols, acc, fg = THEMES["calendar"]
    tt = t(lang)
    img = mesh(CW, CH, cols, 2)
    d = ImageDraw.Draw(img)
    text(d, (M, 190), tt["calendar"], disp(64, 800), fg, lh=1.12)
    # heatmap: 53 weeks x 7 days, 1 Jan 2026 is a Thursday
    days = (stats.get("days") or "").ljust(365, "0")[:365]
    cell, gap = 13, 4
    gx, gy = M + 4, 420
    best = stats.get("best_day")
    best_i = (date.fromisoformat(best) - date(2026, 1, 1)).days if best else -1
    for i, ch in enumerate(days):
        c, r = divmod(i + 3, 7)
        x, y = gx + c * (cell + gap), gy + r * (cell + gap)
        d.rounded_rectangle((x, y, x + cell, y + cell), 3, fill=LEVELS[int(ch) if ch in "01234" else 0])
        if i == best_i:
            d.rounded_rectangle((x - 4, y - 4, x + cell + 4, y + cell + 4), 5, outline=INK, width=3)
    ms = tt["months_short"]
    for m in range(12):
        first = (date(2026, m + 1, 1) - date(2026, 1, 1)).days
        d.text((gx + ((first + 3) // 7) * (cell + gap), gy - 34), ms[m], font=body(22, 700), fill=(90, 84, 110))
    # legend
    ly = gy + 7 * (cell + gap) + 18
    lx = CW - M - 5 * (cell + gap) - 120
    d.text((lx - 10, ly + cell / 2), tt["less"], font=body(20, 600), fill=(90, 84, 110), anchor="rm")
    for k, col in enumerate(LEVELS):
        x = lx + k * (cell + gap)
        d.rounded_rectangle((x, ly, x + cell, ly + cell), 3, fill=col)
    d.text((lx + 5 * (cell + gap) + 8, ly + cell / 2), tt["more"], font=body(20, 600), fill=(90, 84, 110), anchor="lm")
    # month bars
    months = [int(x or 0) for x in (stats.get("months") or [0] * 12)][:12]
    top = max(months) or 1
    bm = int(stats.get("best_month") or 0)
    if bm:
        d.text((M, 640), tt["best_month"] + " · ", font=body(30, 700), fill=(70, 64, 90))
        d.text((M + body(30, 700).getlength(tt["best_month"] + " · "), 640), month_name(bm, lang).capitalize(),
               font=body(30, 800), fill=CORAL)
    bx, by, bh, bw = M, 700, 210, (CW - 2 * M) / 12
    for m, v in enumerate(months):
        h = max(6, int(bh * v / top))
        x0 = bx + m * bw + 8
        col = CORAL if m + 1 == bm else VIOLET
        d.rounded_rectangle((x0, by + bh - h, x0 + bw - 16, by + bh), 10, fill=col)
        d.text((x0 + (bw - 16) / 2, by + bh + 30), ms[m][0], font=body(22, 700), fill=(90, 84, 110), anchor="mm")
    # facts row
    d.line((M, 990, CW - M, 990), fill=(214, 206, 190), width=2)
    y = 1025
    facts = [(day_text(best, lang), tt["best_day"] + " · " + tt["best_day_n"].format(n=num(stats.get("best_day_n"))), CORAL),
             (num(stats.get("active_days")), tt["active_days"], VIOLET)]
    x = M
    for v, lab, col in facts:
        d.text((x, y), v, font=disp(50, 800), fill=col)
        d.text((x, y + 70), lab, font=body(24, 700), fill=(70, 64, 90))
        x += 540
    jt = joined_text(stats, lang)
    if jt:
        pill(d, (M, 1150), jt, body(26, 700), INK, PAPER, pad=(24, 12))
    return jpeg(chrome(img, idx, total, lang, INK))


def card_subjects(stats, lang, idx, total) -> Optional[bytes]:
    subs = [s for s in (stats.get("subjects") or []) if clean(s.get("title"))][:3]
    if not subs:
        return None
    cols, acc, fg = THEMES["subjects"]
    tt = t(lang)
    img = mesh(CW, CH, cols, 3)
    d = ImageDraw.Draw(img)
    text(d, (M, 190), tt["subjects"], disp(64, 800), fg, lh=1.12)
    top = max(int(s.get("n") or 0) for s in subs) or 1
    y = 470
    for i, s in enumerate(subs):
        h = 220 if i == 0 else 170
        img = hollow(img, (M - 4, y - 6), str(i + 1), disp(h - 40, 900), acc if i == 0 else WHITE, 4)
        d = ImageDraw.Draw(img)
        x0 = M + 210
        title = clean(s.get("title"), 44)
        tf = fit(title, CW - M - x0, 52 if i == 0 else 42, 800, 30)
        ty = text(d, (x0, y + 8), title, tf, fg, max_w=CW - M - x0, lh=1.1)
        frac = int(s.get("n") or 0) / top
        bar_w = int((CW - M - x0) * max(0.12, frac))
        lay, ld = layer(img.size)
        ld.rounded_rectangle((x0, ty + 14, CW - M, ty + 34), 10, fill=(255, 255, 255, 40))
        ld.rounded_rectangle((x0, ty + 14, x0 + bar_w, ty + 34), 10, fill=(acc if i == 0 else WHITE) + (255,))
        img = stamp(img, lay)
        d = ImageDraw.Draw(img)
        d.text((x0, ty + 50), tt["times"].format(n=num(s.get("n"))), font=body(28, 700), fill=(200, 235, 210))
        y += h + 60
    return jpeg(chrome(img, idx, total, lang, fg))


def dots(img: Image.Image, x0: int, y0: int, size: int, lit: int, on: RGB) -> Image.Image:
    lay, d = layer(img.size)
    step = size / 10
    r = step * 0.34
    for i in range(100):
        cx, cy = x0 + (i % 10) * step + step / 2, y0 + (i // 10) * step + step / 2
        col = on + (255,) if i < lit else (255, 255, 255, 60)
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=col)
    return stamp(img, lay)


def card_creator(stats, lang, idx, total) -> Optional[bytes]:
    created, ranked = int(stats.get("created") or 0), show_rank(stats)
    if not created and not ranked:
        return None
    cols, acc, fg = THEMES["creator"]
    tt = t(lang)
    img = mesh(CW, CH, cols, 0)
    d = ImageDraw.Draw(img)
    y = 200
    if ranked:
        p = int(stats["top_pct"])
        d.text((M, y), tt["rank_title"], font=disp(60, 800), fill=fg)
        big = f"{p}%"
        d.text((M - 6, y + 80), big, font=fit(big, 500, 250, 900), fill=acc)
        img = dots(img, CW - M - 330, y + 40, 330, p, acc)
        d = ImageDraw.Draw(img)
        y = text(d, (M, y + 400), tt["rank_line"].format(p=p), body(38, 800), fg, max_w=912, lh=1.25)
        y = text(d, (M, y + 6), tt["rank_sub"].format(n=num(stats.get("players"))), body(28, 600), (255, 225, 210),
                 max_w=912) + 40
    if created:
        if ranked:
            lay, ld = layer(img.size)
            ld.rounded_rectangle((M, y, CW - M, y + 300), 36, fill=(255, 255, 255, 36), outline=(255, 255, 255, 80), width=2)
            img = stamp(img, lay)
            d = ImageDraw.Draw(img)
            d.text((M + 40, y + 36), tt["creator"], font=body(32, 800), fill=(255, 225, 210))
            d.text((M + 40, y + 86), num(created), font=disp(110, 900), fill=fg)
            d.text((M + 40 + disp(110, 900).getlength(num(created)) + 24, y + 150), tt["created"], font=body(32, 800), fill=fg)
            if int(stats.get("reach") or 0):
                d.text((M + 40, y + 232), tt["reach"].format(r=num(stats["reach"])), font=body(30, 700), fill=acc)
        else:
            d.text((M, y), tt["creator"], font=disp(60, 800), fill=fg)
            d.text((M - 6, y + 90), num(created), font=fit(num(created), 912, 300, 900), fill=acc)
            y = text(d, (M, y + 440), tt["created"], disp(56, 800), fg)
            if int(stats.get("reach") or 0):
                pill(d, (M, y + 30), tt["reach"].format(r=num(stats["reach"])), body(34, 800), acc, INK)
    return jpeg(chrome(img, idx, total, lang, fg))


def snow(img: Image.Image, n: int, seed: int) -> Image.Image:
    """Soft falling-snow dots, denser at the top."""
    import random
    rnd = random.Random(seed)
    lay, d = layer(img.size)
    w, h = img.size
    for _ in range(n):
        x, y = rnd.uniform(0, w), h * rnd.random() ** 1.6
        r = rnd.choice((2, 3, 3, 4, 6))
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, rnd.randint(60, 190)))
    return stamp(img, lay)


def card_family(stats, lang, idx, total) -> Optional[bytes]:
    """The last card: the whole community's year and the New Year wish."""
    if not show_family(stats):
        return None
    c = stats["community"]
    cols, acc, fg = THEMES["family"]
    tt = t(lang)
    img = mesh(CW, CH, cols, 2)
    # "2027" in outline, standing up along the right edge, beside the numbers
    f27 = disp(190, 900)
    w27 = int(f27.getlength("2027")) + 20
    strip, sd = layer((w27, 230))
    sd.text((10, 200), "2027", font=f27, fill=(255, 255, 255, 150), stroke_width=3, stroke_fill=(255, 255, 255, 150),
            anchor="ls")
    sd.text((10, 200), "2027", font=f27, fill=(0, 0, 0, 0), anchor="ls")
    strip = strip.rotate(90, resample=Image.BICUBIC, expand=True)
    base = img.convert("RGBA")
    base.alpha_composite(strip, (CW - M - strip.width + 40, 470))
    img = snow(base.convert("RGB"), 110, 2027)
    d = ImageDraw.Draw(img)
    pill(d, (M, 178), tt["fam_kicker"], body(30, 800), CORAL, WHITE)
    y = text(d, (M, 268), tt["fam_title"], fit(max(tt["fam_title"].split("\n"), key=len), 912, 74, 800), fg, lh=1.12)
    rows = [(num(c.get("players")), tt["fam_players"], acc),
            (compact(c.get("quizzes"), lang), tt["fam_quizzes"], WHITE)]
    if int(c.get("questions") or 0):
        rows.append((compact(c.get("questions"), lang), tt["fam_questions"], WHITE))
    y += 40
    mine = my_share(stats, lang)
    for k, (v, lab, col) in enumerate(rows):
        f = fit(v, 680, 104, 900)
        d.text((M - 4, y), v, font=f, fill=col)
        d.text((M, y + 114), lab, font=body(30, 700), fill=(210, 220, 255))
        y += 160
        if k == 1 and mine:                              # right under "1,2 mln ta quiz yechildi"
            pill(d, (M, y + 10), mine, body(30, 800), acc, INK, pad=(22, 10))
            y += 84
    d.line((M, y + 4, 780, y + 4), fill=(255, 255, 255), width=2)          # stops short of the 2027 strip
    y = text(d, (M, y + 34), tt["fam_thanks"], body(34, 800), fg, max_w=690, lh=1.3)
    d.text((M, y + 18), tt["fam_wish"], font=disp(46, 800), fill=acc)
    return jpeg(chrome(img, idx, total, lang, fg))


def render_cards(stats: Dict, lang: str, name: Optional[str] = None) -> List[bytes]:
    lang = lang if lang in T else "uz"
    name = clean(name or stats.get("name"), 24) or t(lang)["friend"]
    has_sub, has_cre, has_fam = plan(stats)
    total = 3 + has_sub + has_cre + has_fam
    out = [card_cover(stats, lang, name, 0, total), card_numbers(stats, lang, 1, total),
           card_calendar(stats, lang, 2, total)]
    i = 3
    if has_sub:
        out.append(card_subjects(stats, lang, i, total))
        i += 1
    if has_cre:
        out.append(card_creator(stats, lang, i, total))
        i += 1
    if has_fam:
        out.append(card_family(stats, lang, i, total))
    return out


def render_cover(stats: Dict, lang: str, name: Optional[str] = None) -> bytes:
    """The first card alone, for the one-message teaser (same progress bars as the album)."""
    lang = lang if lang in T else "uz"
    name = clean(name or stats.get("name"), 24) or t(lang)["friend"]
    return card_cover(stats, lang, name, 0, 3 + sum(plan(stats)))


# ── story poster ──

def render_story(stats: Dict, lang: str, name: Optional[str] = None) -> bytes:
    lang = lang if lang in T else "uz"
    cols, acc, fg = THEMES["story"]
    tt = t(lang)
    name = clean(name or stats.get("name"), 24) or tt["friend"]
    img = mesh(SW, SH, cols, 1)
    yf = fit("2026", SW - 2 * M + 10, 300, 900)
    img = hollow(img, (M - 8, 150), "20", yf, WHITE, 5)
    lay, d = layer(img.size)
    d.text((M - 8 + yf.getlength("20"), 150), "26", font=yf, fill=acc + (255,))
    img = stamp(img, lay)
    d = ImageDraw.Draw(img)
    d.text((M, 520), tt["story_title"], font=fit(tt["story_title"], 912, 72, 800), fill=fg)
    d.text((M, 615), name, font=body(44, 700), fill=(225, 220, 255))
    # 2x2 glass tiles
    tiles = [(num(stats.get("quizzes")), tt["s_quizzes"]), (num(stats.get("correct")), tt["s_correct"]),
             (f"{int(stats.get('accuracy') or 0)}%", tt["s_accuracy"]), (num(stats.get("active_days")), tt["s_days"])]
    gw, gh, gap, y0 = (SW - 2 * M - 28) // 2, 228, 28, 712
    lay, ld = layer(img.size)
    for i, (v, lab) in enumerate(tiles):
        x, y = M + (i % 2) * (gw + gap), y0 + (i // 2) * (gh + gap)
        ld.rounded_rectangle((x, y, x + gw, y + gh), 40, fill=(255, 255, 255, 34), outline=(255, 255, 255, 80), width=2)
        ld.text((x + 36, y + 40), v, font=fit(v, gw - 72, 104, 900), fill=(acc if i == 0 else WHITE) + (255,))
        ld.text((x + 36, y + gh - 44), lab, font=body(32, 700), fill=(225, 220, 255, 255), anchor="ls")
    img = stamp(img, lay)
    d = ImageDraw.Draw(img)
    # the year in months
    months = [int(x or 0) for x in (stats.get("months") or [0] * 12)][:12]
    topm = max(months) or 1
    bm = int(stats.get("best_month") or 0)
    by, bh, bw = 1236, 104, (SW - 2 * M) / 12
    ms = tt["months_short"]
    for m, v in enumerate(months):
        h = max(6, int(bh * v / topm))
        x0 = M + m * bw + 6
        col = acc if m + 1 == bm else (200, 190, 255)
        d.rounded_rectangle((x0, by + bh - h, x0 + bw - 12, by + bh), 8, fill=col)
        d.text((x0 + (bw - 12) / 2, by + bh + 26), ms[m][0], font=body(20, 700), fill=(225, 220, 255), anchor="mm")
    y = 1400
    subs = [s for s in (stats.get("subjects") or []) if clean(s.get("title"))]
    ranked = show_rank(stats)
    if ranked:                                           # rank pill on the right of this row
        pill(d, (SW - M, y + 6), tt["s_rank"].format(p=int(stats["top_pct"])), disp(34, 800), acc, INK,
             pad=(30, 16), anchor_right=True)
    if subs:
        title_w = SW - 2 * M - (330 if ranked else 0)
        d.text((M, y), tt["s_top"], font=body(30, 700), fill=(225, 220, 255))
        t1 = clean(subs[0]["title"], 40)
        text(d, (M, y + 44), t1, fit(t1, title_w, 52, 800, 30), fg, max_w=title_w, lh=1.1)
    # footer: CTA + QR
    q = qr_image(SHARE_URL, 230, dark=INK, light=WHITE)
    fy = SH - 300
    if q is not None:
        lay, ld = layer(img.size)
        ld.rounded_rectangle((SW - M - 270, fy, SW - M, fy + 270), 32, fill=WHITE + (255,))
        img = stamp(img, lay)
        img.paste(q.convert("RGB"), (SW - M - 250, fy + 20))
        d = ImageDraw.Draw(img)
    d.text((M, fy + 40), tt["story_cta"], font=body(40, 700), fill=(225, 220, 255))
    d.text((M, fy + 110), "@SimpleQuizzer_bot", font=fit("@SimpleQuizzer_bot", SW - 2 * M - 300, 56, 800), fill=fg)
    d.text((M, fy + 210), tt["scan"] + "  →", font=body(32, 800), fill=acc)
    put_badge(img, (M, 37), 64)
    d.text((M + 84, 69), tt["brand"], font=body(30, 700), fill=WHITE, anchor="lm")
    return jpeg(img)
