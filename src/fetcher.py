"""記事の原文ページから本文テキストを取得する"""
import logging
from typing import Optional

import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)
# これより短い抽出結果は本文が取れていないとみなす
MIN_BODY_CHARS = 200
# 巨大なページを避けるための上限（バイト）
MAX_HTML_BYTES = 3_000_000
REMOVE_TAGS = ["script", "style", "nav", "header", "footer", "aside", "noscript"]


def fetch_body(url: str, timeout: int = 10, max_chars: int = 8000) -> Optional[str]:
    """URL の本文テキストを返す。取得できない・HTML でない・短すぎる場合は None"""
    try:
        response = requests.get(url, timeout=timeout, headers={"User-Agent": USER_AGENT})
        response.raise_for_status()
    except requests.RequestException as e:
        logger.warning(f"本文の取得に失敗: {url} ({e})")
        return None

    content_type = response.headers.get("Content-Type", "")
    if "html" not in content_type.lower():
        logger.info(f"HTML ではないため本文取得をスキップ: {url} ({content_type})")
        return None

    html = response.text
    if len(html) > MAX_HTML_BYTES:
        html = html[:MAX_HTML_BYTES]

    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(REMOVE_TAGS):
        tag.decompose()

    container = soup.find("article") or soup.body or soup
    paragraphs = [p.get_text(" ", strip=True) for p in container.find_all("p")]
    text = "\n".join(p for p in paragraphs if p)

    if len(text) < MIN_BODY_CHARS:
        return None
    return text[:max_chars]
