"""記事の原文ページから本文テキストを取得する"""
import ipaddress
import logging
import socket
import time
from typing import Optional
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)
# これより短い抽出結果は本文が取れていないとみなす
MIN_BODY_CHARS = 200
# 読み込む HTML の上限（バイト）。超えた分は読まない
MAX_HTML_BYTES = 3_000_000
# リダイレクトをたどる最大回数
MAX_REDIRECTS = 5
REMOVE_TAGS = ["script", "style", "nav", "header", "footer", "aside", "noscript"]


def _is_safe_url(url: str) -> bool:
    """http(s) かつ、ホストが公開 IP にだけ解決される URL なら True（内部ネットワークへのアクセスを防ぐ）"""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    try:
        infos = socket.getaddrinfo(parsed.hostname, parsed.port or 443)
    except (socket.gaierror, UnicodeError):
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if not ip.is_global:
            return False
    return True


def _read_capped(response, deadline: float) -> Optional[bytes]:
    """上限サイズ・制限時間までだけ本文を読む"""
    buf = bytearray()
    for chunk in response.iter_content(chunk_size=65536):
        buf.extend(chunk)
        if len(buf) >= MAX_HTML_BYTES or time.monotonic() > deadline:
            break
    return bytes(buf[:MAX_HTML_BYTES])


def _get_html(url: str, timeout: int) -> Optional[tuple[bytes, Optional[str]]]:
    """リダイレクト先も 1 回ずつ安全確認しながら HTML を取得する"""
    deadline = time.monotonic() + timeout * 2
    for _ in range(MAX_REDIRECTS + 1):
        if not _is_safe_url(url):
            logger.warning(f"安全でない URL のため取得しません: {url}")
            return None
        response = requests.get(
            url, timeout=timeout, headers={"User-Agent": USER_AGENT},
            stream=True, allow_redirects=False,
        )
        try:
            if response.is_redirect:
                url = urljoin(url, response.headers.get("Location", ""))
                continue
            response.raise_for_status()
            content_type = response.headers.get("Content-Type", "")
            if "html" not in content_type.lower():
                logger.info(f"HTML ではないため本文取得をスキップ: {url} ({content_type})")
                return None
            # ヘッダーに charset があればそれを使い、なければ HTML 内の meta から判定させる
            charset = response.encoding if "charset" in content_type.lower() else None
            return _read_capped(response, deadline), charset
        finally:
            response.close()
    logger.warning(f"リダイレクトが多すぎます: {url}")
    return None


def fetch_body(url: str, timeout: int = 10, max_chars: int = 8000) -> Optional[str]:
    """URL の本文テキストを返す。取得できない・HTML でない・短すぎる場合は None"""
    try:
        fetched = _get_html(url, timeout)
    except requests.RequestException as e:
        logger.warning(f"本文の取得に失敗: {url} ({e})")
        return None
    if fetched is None:
        return None

    raw, charset = fetched
    soup = BeautifulSoup(raw, "html.parser", from_encoding=charset)
    for tag in soup(REMOVE_TAGS):
        tag.decompose()

    container = soup.find("article") or soup.body or soup
    paragraphs = [p.get_text(" ", strip=True) for p in container.find_all("p")]
    text = "\n".join(p for p in paragraphs if p)
    if len(text) < MIN_BODY_CHARS:
        # <p> を使っていないページはテキスト全体を使う
        text = container.get_text("\n", strip=True)

    if len(text) < MIN_BODY_CHARS:
        return None
    return text[:max_chars]
