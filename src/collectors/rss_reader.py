import logging
import re
from datetime import datetime
from typing import Optional

import feedparser
import requests
from bs4 import BeautifulSoup

from .base import BaseCollector, Article
from ..profiles import Source

logger = logging.getLogger(__name__)

SUMMARY_MAX_CHARS = 300
# フィード取得のタイムアウト（秒）。feedparser 自身は無制限に待つため requests で取る
FEED_TIMEOUT = 15
USER_AGENT = "Mozilla/5.0 (compatible; morning-digest)"


def _clean_summary(raw: str) -> Optional[str]:
    """リード文の HTML タグを除き、空白をつぶして最大 300 字にする"""
    if not raw:
        return None
    text = BeautifulSoup(raw, "html.parser").get_text(" ")
    text = re.sub(r"\s+", " ", text).strip()
    return text[:SUMMARY_MAX_CHARS] or None


def _published_at(entry) -> Optional[datetime]:
    """公開日時（なければ更新日時）を UTC の naive datetime で返す"""
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    return datetime(*parsed[:6]) if parsed else None


class RSSReader(BaseCollector):
    """プロファイルの集め先（RSS）から記事を読む"""

    def __init__(self, sources: list[Source]):
        super().__init__("rss")
        self.sources = sources

    def collect(self) -> list[Article]:
        articles = []
        for source in self.sources:
            try:
                articles.extend(self._collect_source(source))
            except Exception as e:
                logger.error(f"Error fetching RSS feed {source.name}: {e}")
        logger.info(f"Total RSS articles collected: {len(articles)}")
        return articles

    def _collect_source(self, source: Source) -> list[Article]:
        response = requests.get(source.url, timeout=FEED_TIMEOUT, headers={"User-Agent": USER_AGENT})
        response.raise_for_status()
        feed = feedparser.parse(response.content)
        if feed.bozo:
            logger.warning(f"RSS parsing error in {source.name}: {feed.bozo_exception}")

        result = []
        for entry in feed.entries:
            title = entry.get("title", "")
            url = entry.get("link", "")
            if not title or not url:
                continue
            summary = _clean_summary(entry.get("summary") or entry.get("description") or "")
            # キーワード指定があれば、タイトルかリード文に含む記事だけ残す
            if source.keywords:
                haystack = f"{title} {summary or ''}"
                if not any(k in haystack for k in source.keywords):
                    continue
            result.append(Article(
                title=title,
                url=url,
                source=source.name,
                published_at=_published_at(entry),
                summary=summary,
                fetch_body=source.fetch_body,
                region=source.region,
            ))
            if len(result) >= source.max_items:
                break

        logger.info(f"Collected {len(result)} articles from {source.name}")
        return result
