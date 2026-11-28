"""本文取得処理のテスト"""
import pytest
import requests

from src import fetcher
from src.fetcher import fetch_body

LONG = "本文テキストです。" * 40  # 200字以上の本文


class FakeResponse:
    def __init__(self, text, content_type="text/html; charset=utf-8", status=200):
        self.text = text
        self.headers = {"Content-Type": content_type}
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))


def patch_get(monkeypatch, response=None, exc=None):
    def fake_get(*args, **kwargs):
        if exc:
            raise exc
        return response
    monkeypatch.setattr(fetcher.requests, "get", fake_get)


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
