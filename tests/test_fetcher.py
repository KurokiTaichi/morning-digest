"""本文取得処理のテスト"""
import pytest
import requests

from src import fetcher
from src.fetcher import fetch_body

LONG = "本文テキストです。" * 40  # 200字以上の本文


class FakeResponse:
    def __init__(self, text, content_type="text/html; charset=utf-8", status=200,
                 location=None, chunks=None):
        self.text = text
        self.headers = {"Content-Type": content_type}
        if location:
            self.headers["Location"] = location
        self.status_code = status
        self.is_redirect = location is not None
        self.encoding = "utf-8"
        self.chunks = chunks
        self.chunks_read = 0
        self.closed = False

    def iter_content(self, chunk_size=1):
        if self.chunks is None:
            yield self.text.encode("utf-8")
            return
        for c in self.chunks:
            self.chunks_read += 1
            yield c

    def close(self):
        self.closed = True

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))


PUBLIC_IP = "93.184.216.34"


@pytest.fixture(autouse=True)
def fake_dns(monkeypatch):
    """名前解決をモック。private.test だけ内部 IP に解決される"""
    import socket

    def fake_getaddrinfo(host, port=0, *args, **kwargs):
        ip = {"private.test": "10.0.0.5"}.get(host, host if host[0].isdigit() else PUBLIC_IP)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port or 0))]
    monkeypatch.setattr(fetcher.socket, "getaddrinfo", fake_getaddrinfo)


def patch_get(monkeypatch, response=None, exc=None, responses=None):
    calls = []
    queue = list(responses or [])

    def fake_get(url, *args, **kwargs):
        calls.append(url)
        if exc:
            raise exc
        return queue.pop(0) if queue else response
    monkeypatch.setattr(fetcher._session, "get", fake_get)
    return calls


def test_extracts_paragraph_text(monkeypatch):
    html = (
        "<html><body><nav>menu</nav><article><p>Hello world</p>"
        f"<p>{LONG}</p></article><script>x</script></body></html>"
    )
    patch_get(monkeypatch, FakeResponse(html))
    result = fetch_body("https://example.com/a")
    assert "Hello world" in result
    assert "menu" not in result
    assert "x" not in result.replace("テキスト", "")


def test_non_html_returns_none(monkeypatch):
    patch_get(monkeypatch, FakeResponse("%PDF-1.4", content_type="application/pdf"))
    assert fetch_body("https://example.com/a.pdf") is None


def test_request_error_returns_none(monkeypatch):
    patch_get(monkeypatch, exc=requests.RequestException("boom"))
    assert fetch_body("https://example.com/a") is None


def test_truncates_to_max_chars(monkeypatch):
    patch_get(monkeypatch, FakeResponse(f"<html><body><p>{LONG}</p></body></html>"))
    result = fetch_body("https://example.com/a", max_chars=250)
    assert result is not None
    assert len(result) <= 250


def test_too_short_returns_none(monkeypatch):
    patch_get(monkeypatch, FakeResponse("<html><body><p>短い</p></body></html>"))
    assert fetch_body("https://example.com/a") is None


def test_rejects_non_http_scheme(monkeypatch):
    calls = patch_get(monkeypatch, FakeResponse(f"<p>{LONG}</p>"))
    assert fetch_body("file:///etc/passwd") is None
    assert calls == []


def test_rejects_private_ip_host(monkeypatch):
    calls = patch_get(monkeypatch, FakeResponse(f"<p>{LONG}</p>"))
    assert fetch_body("http://127.0.0.1/x") is None
    assert fetch_body("http://private.test/x") is None
    assert calls == []


def test_rejects_redirect_to_metadata_ip(monkeypatch):
    calls = patch_get(monkeypatch, responses=[
        FakeResponse("", status=302, location="http://169.254.169.254/latest"),
        FakeResponse(f"<p>{LONG}</p>"),
    ])
    assert fetch_body("https://example.com/a") is None
    assert calls == ["https://example.com/a"]


def test_follows_public_redirect(monkeypatch):
    patch_get(monkeypatch, responses=[
        FakeResponse("", status=301, location="/b"),
        FakeResponse(f"<html><body><p>{LONG}</p></body></html>"),
    ])
    assert fetch_body("https://example.com/a") is not None


def test_stops_reading_at_size_cap(monkeypatch):
    big = b"<p>" + b"a" * (1024 * 1024)
    resp = FakeResponse("", chunks=[big] * 20)
    patch_get(monkeypatch, resp)
    fetch_body("https://example.com/a")
    assert resp.chunks_read <= 4
    assert resp.closed


def test_falls_back_to_text_without_p_tags(monkeypatch):
    patch_get(monkeypatch, FakeResponse(f"<html><body><font>{LONG}<br>続き</font></body></html>"))
    result = fetch_body("https://example.com/a")
    assert result is not None
    assert "続き" in result


def test_session_refuses_to_connect_to_loopback():
    """名前解決後に実際に接続した相手が内部 IP なら接続を拒否する（DNS rebinding 対策）"""
    import http.server
    import threading

    server = http.server.HTTPServer(("127.0.0.1", 0), http.server.SimpleHTTPRequestHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with pytest.raises(requests.ConnectionError):
            fetcher._session.get(f"http://127.0.0.1:{server.server_port}/", timeout=5)
    finally:
        server.shutdown()
