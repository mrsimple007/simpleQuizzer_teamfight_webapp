"""Supabase PostgREST runs on HTTP/1.1 and retries reads after a dropped connection."""
import os
import sys

import httpx
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import supabase_http as sh  # noqa: E402

URL = "https://example.supabase.co"
KEY = "test-key-placeholder"


def transport_with(results):
    """A RetryReadsTransport whose network layer returns/raises `results` in order."""
    calls = []
    t = sh.RetryReadsTransport(http2=False, sleep=lambda s: None)

    def fake(request):
        calls.append(request.method)
        r = results.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    return t, calls, fake


def run(t, fake, method, monkeypatch):
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", lambda self, req: fake(req))
    return t.handle_request(httpx.Request(method, URL + "/rest/v1/x"))


def test_read_retried_after_dropped_connection(monkeypatch):
    t, calls, fake = transport_with([httpx.RemoteProtocolError("ConnectionTerminated"), httpx.Response(200)])
    assert run(t, fake, "GET", monkeypatch).status_code == 200
    assert calls == ["GET", "GET"]


def test_read_gives_up_after_retries(monkeypatch):
    errs = [httpx.ReadError("eof") for _ in range(sh.READ_RETRIES + 1)]
    t, calls, fake = transport_with(errs)
    with pytest.raises(httpx.ReadError):
        run(t, fake, "GET", monkeypatch)
    assert len(calls) == sh.READ_RETRIES + 1


def test_write_not_retried_after_dropped_connection(monkeypatch):
    t, calls, fake = transport_with([httpx.RemoteProtocolError("ConnectionTerminated"), httpx.Response(200)])
    with pytest.raises(httpx.RemoteProtocolError):
        run(t, fake, "PATCH", monkeypatch)
    assert calls == ["PATCH"]


def test_write_retried_when_connection_never_opened(monkeypatch):
    t, calls, fake = transport_with([httpx.ConnectError("refused"), httpx.Response(201)])
    assert run(t, fake, "POST", monkeypatch).status_code == 201
    assert calls == ["POST", "POST"]


def test_make_client_uses_http1_and_keeps_headers(monkeypatch):
    c = sh.make_client(URL, KEY)
    s = c.postgrest.session
    assert isinstance(s._transport, sh.RetryReadsTransport)
    assert s._transport._pool._http2 is False
    assert s.headers["apikey"] == KEY
    assert str(s.base_url).startswith(URL + "/rest/v1")
    # a real query goes through the new transport, with the API key
    seen = []

    def fake(self, req):
        seen.append(req)
        return httpx.Response(200, json=[{"id": 1}], request=req)

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", fake)
    assert c.table("x").select("id").execute().data == [{"id": 1}]
    assert seen[0].url.path == "/rest/v1/x"
    assert seen[0].headers["apikey"] == KEY
