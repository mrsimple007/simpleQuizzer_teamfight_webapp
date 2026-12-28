"""Supabase clients that do not share one HTTP/2 connection across threads.

supabase-py builds its PostgREST session with ``http2=True``. The mini app runs
every DB call in a thread (``asyncio.to_thread``), so they all share ONE HTTP/2
connection. Under load that connection breaks: ConnectionTerminated,
"Received pseudo-header in trailer", LocalProtocolError, KeyError and Cloudflare
"400 Bad Request" pages, and every request in flight on it fails at once
(28 Dec 2026: the players board came back empty, answers lost their ball).
Same fix as the bot (simplequizzer_1/src/supabase_http.py).

``make_client`` swaps that session for an HTTP/1.1 pool: each thread gets its
own keep-alive connection, so one bad connection fails one request, not 30.
Reads (GET/HEAD) that hit a dropped connection are retried; writes are retried
only when the connection could not be opened, because otherwise the server may
already have applied them.
"""
import logging
import time

import httpx
from supabase import Client, create_client

logger = logging.getLogger(__name__)

# asyncio.to_thread uses at most 32 worker threads; keep a few spare connections.
LIMITS = httpx.Limits(max_connections=40, max_keepalive_connections=40, keepalive_expiry=30)
TIMEOUT = httpx.Timeout(60.0, connect=10.0)
READ_RETRIES = 2
RETRY_DELAY = 0.3
SAFE_METHODS = {"GET", "HEAD"}
TRANSIENT = (httpx.RemoteProtocolError, httpx.ReadError, httpx.WriteError, httpx.ConnectError)


class RetryReadsTransport(httpx.HTTPTransport):
    """HTTP/1.1 transport that retries GET/HEAD after a dropped connection."""

    def __init__(self, *args, retries=READ_RETRIES, delay=RETRY_DELAY, sleep=time.sleep, **kwargs):
        super().__init__(*args, **kwargs)
        self.retries = retries
        self.delay = delay
        self.sleep = sleep

    def handle_request(self, request):
        safe = request.method in SAFE_METHODS
        for n in range(1, self.retries + 2):
            try:
                return super().handle_request(request)
            except TRANSIENT as e:
                # A write is retried only if it never reached the server.
                if n > self.retries or not (safe or isinstance(e, httpx.ConnectError)):
                    raise
                logger.warning("[DB] %s %s dropped (%s), retry %d/%d",
                               request.method, request.url.path, type(e).__name__, n, self.retries)
                self.sleep(self.delay * n)


def http1_session(base_url, headers, timeout=TIMEOUT) -> httpx.Client:
    return httpx.Client(
        base_url=base_url,
        headers=headers,
        timeout=timeout,
        follow_redirects=True,
        transport=RetryReadsTransport(http2=False, limits=LIMITS),
    )


def make_client(url, key) -> Client:
    """create_client, with PostgREST on HTTP/1.1 plus read retries."""
    client = create_client(url, key)
    pg = client.postgrest
    old = pg.session
    pg.session = http1_session(old.base_url, old.headers)
    try:
        old.close()
    except Exception:
        pass
    return client
