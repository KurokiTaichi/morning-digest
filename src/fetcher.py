"""記事の原文ページから本文テキストを取得する"""
import ipaddress
import logging
import socket
import time
from typing import Optional
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.connection import HTTPConnection, HTTPSConnection
from urllib3.connectionpool import HTTPConnectionPool, HTTPSConnectionPool
from urllib3.exceptions import NewConnectionError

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


def _is_public_ip(ip_str: str) -> bool:
    return ipaddress.ip_address(ip_str.split("%")[0]).is_global


class _PeerCheckMixin:
    """接続した直後に相手の IP を確認し、内部 IP なら切断する（DNS rebinding 対策）"""

    def _new_conn(self):
        sock = super()._new_conn()
        peer_ip = sock.getpeername()[0]
        if not _is_public_ip(peer_ip):
            sock.close()
            raise NewConnectionError(self, f"内部 IP への接続を拒否しました: {peer_ip}")
        return sock


class _SafeHTTPConnection(_PeerCheckMixin, HTTPConnection):
    pass


class _SafeHTTPSConnection(_PeerCheckMixin, HTTPSConnection):
    pass


class _SafeHTTPConnectionPool(HTTPConnectionPool):
    ConnectionCls = _SafeHTTPConnection


class _SafeHTTPSConnectionPool(HTTPSConnectionPool):
    ConnectionCls = _SafeHTTPSConnection


class _SafeAdapter(HTTPAdapter):
    def init_poolmanager(self, *args, **kwargs):
        super().init_poolmanager(*args, **kwargs)
        self.poolmanager.pool_classes_by_scheme = {
            "http": _SafeHTTPConnectionPool,
            "https": _SafeHTTPSConnectionPool,
        }


# 記事取得専用のセッション（プロキシ経由だと相手 IP を確かめられないため環境変数のプロキシは使わない）
_session = requests.Session()
_session.trust_env = False
_session.mount("http://", _SafeAdapter())
_session.mount("https://", _SafeAdapter())


def _is_safe_url(url: str) -> bool:
    """http(s) かつ、ホストが公開 IP にだけ解決される URL なら True（内部ネットワークへのアクセスを防ぐ）"""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    try:
        infos = socket.getaddrinfo(parsed.hostname, parsed.port or 443)
    except (socket.gaierror, UnicodeError):
        return False
    return all(_is_public_ip(info[4][0]) for info in infos)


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
        response = _session.get(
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


def fetch_body(url: str, timeout: int = 10, max_chars: int = 5000) -> Optional[str]:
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
