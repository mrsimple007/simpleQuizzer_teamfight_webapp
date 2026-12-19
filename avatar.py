"""🖼 Telegram profile photos for the ratings (players board, a university's students).

The app never gets user ids or the bot token: it asks for "the photos of the board I am
showing" and gets small JPEGs as data URLs keyed by the board position. Hidden profiles
("Profilimni yashirish") get no photo. Telegram itself only returns a photo when the user's
privacy settings let bots see it.

Photos are the smallest size Telegram keeps (160 px), cached in memory: at most
CACHE_MAX users (about 8 KB each), for CACHE_TTL; "no photo" is cached for NONE_TTL.
"""
import asyncio
import base64
import logging
import time
from collections import OrderedDict
from typing import Dict, Iterable, Optional, Tuple

import httpx

logger = logging.getLogger(__name__)

API = "https://api.telegram.org"
CACHE_MAX = 800
CACHE_TTL = 6 * 3600
NONE_TTL = 3600
MAX_BYTES = 150_000
PARALLEL = 5

_cache: "OrderedDict[int, Tuple[float, Optional[str]]]" = OrderedDict()


def _get(uid: int) -> Tuple[bool, Optional[str]]:
    hit = _cache.get(uid)
    if not hit:
        return False, None
    at, url = hit
    if time.time() - at > (CACHE_TTL if url else NONE_TTL):
        _cache.pop(uid, None)
        return False, None
    _cache.move_to_end(uid)
    return True, url


def _put(uid: int, url: Optional[str]) -> None:
    _cache[uid] = (time.time(), url)
    _cache.move_to_end(uid)
    while len(_cache) > CACHE_MAX:
        _cache.popitem(last=False)


async def _fetch(client: httpx.AsyncClient, token: str, uid: int) -> Optional[str]:
    """One user's photo as a data URL, or None. Errors are logged without the URL (it holds the token)."""
    try:
        r = await client.get(f"{API}/bot{token}/getUserProfilePhotos", params={"user_id": uid, "limit": 1})
        photos = (r.json().get("result") or {}).get("photos") or []
        if not photos or not photos[0]:
            return None
        file_id = photos[0][0].get("file_id")              # sizes go small → large: 160 px
        r = await client.get(f"{API}/bot{token}/getFile", params={"file_id": file_id})
        path = (r.json().get("result") or {}).get("file_path")
        if not path:
            return None
        r = await client.get(f"{API}/file/bot{token}/{path}")
        data = r.content
        if r.status_code != 200 or not data or len(data) > MAX_BYTES or not data.startswith(b"\xff\xd8"):
            return None                                     # JPEG only, and small
        return "data:image/jpeg;base64," + base64.b64encode(data).decode("ascii")
    except Exception as e:                                  # never the message: httpx puts the URL in it
        logger.warning(f"[AVATAR] photo fetch failed: {type(e).__name__}")
        raise


async def photos(token: Optional[str], ids: Iterable[Tuple[int, int]]) -> Dict[int, str]:
    """{key: data URL} for (key, user_id) pairs that have a photo. Missing token: nothing."""
    out: Dict[int, str] = {}
    todo = []
    for key, uid in ids:
        known, url = _get(uid)
        if known:
            if url:
                out[key] = url
        else:
            todo.append((key, uid))
    if not todo or not token:
        return out
    sem = asyncio.Semaphore(PARALLEL)
    async with httpx.AsyncClient(timeout=8) as client:
        async def one(key: int, uid: int) -> None:
            async with sem:
                try:
                    url = await _fetch(client, token, uid)
                except Exception:
                    return                                  # not cached: try again next time
                _put(uid, url)
                if url:
                    out[key] = url
        await asyncio.gather(*(one(k, u) for k, u in todo))
    return out
