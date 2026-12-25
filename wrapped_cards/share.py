"""One story picture (1080x1920 JPEG) per slide of the app's 2026 story, for Telegram's "post to Story".

The bot's cards are 4:5; a story is 9:16, so a card sits on a blurred, darkened copy of itself.
The "end" slide (and "rank" when there is no creator card) uses the bot's own 9:16 share story.
"""
from __future__ import annotations

import io
import random
from typing import Dict, Optional

from PIL import Image, ImageDraw, ImageFilter

from wrapped_cards import render as R

SLIDES = ("cover", "numbers", "calendar", "subjects", "rank", "family", "end")
SW, SH = 1080, 1920


def _demo() -> Dict:
    """The bot's /wrapped_preview demo year (src/wrapped.DEMO), for the app's demo story."""
    rnd = random.Random(2026)
    peaks = {4: 2, 5: 3, 9: 2, 10: 2}
    days = []
    for i in range(365):
        m = 1 + min(11, i // 30.5)
        p = 0.15 + 0.15 * peaks.get(int(m), 0)
        days.append(str(min(4, int(rnd.random() * 5 * p * 2))) if rnd.random() < p + 0.15 else "0")
    d = "".join(days)
    return {"quizzes": 148, "questions": 3120, "correct": 2604, "accuracy": 83, "minutes": 1745,
            "active_days": sum(c != "0" for c in d), "best_day": "2026-05-10", "best_day_n": 14, "best_month": 5,
            "subjects": [{"title": "Oila kodeksi", "n": 22}, {"title": "O'zbekiston tarixi", "n": 17},
                         {"title": "Ingliz tili B2", "n": 9}],
            "created": 12, "reach": 431, "joined": "2026-03-05", "top_pct": 4, "players": 18234,
            "months": [0, 0, 6, 11, 31, 9, 4, 7, 22, 26, 18, 14], "days": d,
            "community": {"players": 18234, "quizzes": 1214560, "questions": 21873400}}


DEMO = _demo()


def _story_frame(card_jpeg: bytes) -> bytes:
    card = Image.open(io.BytesIO(card_jpeg)).convert("RGB")
    bg = card.resize((SW, int(card.height * SW / card.width))).resize((SW, SH))
    bg = bg.filter(ImageFilter.GaussianBlur(48))
    bg = Image.blend(bg, Image.new("RGB", (SW, SH), (6, 10, 26)), 0.45)
    w = SW - 2 * 60
    h = int(card.height * w / card.width)
    card = card.resize((w, h), Image.LANCZOS)
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=44, fill=255)
    y = (SH - h) // 2 - 40
    shadow = Image.new("L", (SW, SH), 0)
    ImageDraw.Draw(shadow).rounded_rectangle((60, y + 24, 60 + w, y + 24 + h), radius=44, fill=150)
    bg.paste((0, 0, 0), (0, 0), shadow.filter(ImageFilter.GaussianBlur(30)))
    bg.paste(card, (60, y), mask)
    d = ImageDraw.Draw(bg)
    d.text((SW // 2, SH - 150), "@SimpleQuizzer_bot", font=R.body(40, 800), fill=(255, 255, 255), anchor="mm")
    return R.jpeg(bg)


def picture(slide: str, stats: Dict, lang: str, name: Optional[str]) -> Optional[bytes]:
    """The story picture of one slide, or None when the slide has nothing to show for this user."""
    lang = lang if lang in R.T else "uz"
    nm = R.clean(name or "", 24) or R.t(lang)["friend"]
    has_sub, has_cre, has_fam = R.plan(stats)
    total = 3 + has_sub + has_cre + has_fam
    if slide == "end" or (slide == "rank" and not has_cre):
        return R.render_story(stats, lang, nm)
    if slide == "cover":
        card = R.card_cover(stats, lang, nm, 0, total)
    elif slide == "numbers":
        card = R.card_numbers(stats, lang, 1, total)
    elif slide == "calendar":
        card = R.card_calendar(stats, lang, 2, total)
    elif slide == "subjects":
        card = R.card_subjects(stats, lang, 3, total) if has_sub else None
    elif slide == "rank":
        card = R.card_creator(stats, lang, 3 + has_sub, total)
    elif slide == "family":
        card = R.card_family(stats, lang, total - 1, total) if has_fam else None
    else:
        return None
    return _story_frame(card) if card else None
