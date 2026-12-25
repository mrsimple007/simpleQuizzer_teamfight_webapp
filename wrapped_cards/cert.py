"""The parts of the bot's src/certificate_render.py that wrapped_cards/render.py uses (a copy)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

RGB = Tuple[int, int, int]
FONT_DIR = Path(__file__).resolve().parent / "fonts"
BOT_LINK = "t.me/SimpleQuizzer_bot"

MONTHS = {
    "uz": ["yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr"],
    "ru": ["январь", "февраль", "март", "апрель", "май", "июнь", "июль", "август", "сентябрь", "октябрь", "ноябрь", "декабрь"],
    "ru_in": ["январе", "феврале", "марте", "апреле", "мае", "июне", "июле", "августе", "сентябре", "октябре", "ноябре", "декабре"],
    "ru_of": ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря"],
    "en": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
}


@lru_cache(maxsize=64)
def font(family: str, size: int, weight: int = 400) -> ImageFont.FreeTypeFont:
    path = {"serif": "CormorantGaramond-VF.ttf", "italic": "CormorantGaramond-Italic-VF.ttf",
            "sans": "Manrope-VF.ttf", "num": "BodoniModa-VF.ttf"}[family]   # num: lining figures
    f = ImageFont.truetype(str(FONT_DIR / path), size)
    lo, hi = {"sans": (200, 800), "num": (400, 900)}.get(family, (300, 700))
    try:
        wt = max(lo, min(hi, weight))
        f.set_variation_by_axes([wt, 14] if family == "num" else [wt])   # Bodoni: weight, optical size
    except Exception:                                    # a FreeType without variations: default weight
        pass
    return f


def qr_image(data: str, px: int, dark: RGB = (12, 18, 44), light: RGB = (246, 240, 226)) -> Optional[Image.Image]:
    try:
        import qrcode
    except ImportError:                                 # no QR without the library; the link is printed anyway
        return None
    q = qrcode.QRCode(border=0, error_correction=qrcode.constants.ERROR_CORRECT_M)
    q.add_data(data)
    q.make(fit=True)
    mtx = q.get_matrix()
    n = len(mtx)
    quiet = 2
    cell = px / (n + quiet * 2)
    img = Image.new("RGB", (px, px), light)
    d = ImageDraw.Draw(img)
    for r, row in enumerate(mtx):
        for c, on in enumerate(row):
            if on:
                x0, y0 = (c + quiet) * cell, (r + quiet) * cell
                d.rectangle([x0, y0, x0 + cell, y0 + cell], fill=dark)
    return img
