"""概要ページ（静的 HTML）を生成する"""
import logging
import os
from datetime import datetime, timedelta, timezone
from html import escape
from typing import Optional

from .collectors.base import Article
from .config import page_url
from .profiles import Profile

logger = logging.getLogger(__name__)

JST = timezone(timedelta(hours=9))
FALLBACK_NOTICE = "本文を取得できなかったため、タイトルとリード文から作った概要です"

STYLE = """
body{margin:0;background:#f6f6f4;color:#222;font-family:-apple-system,BlinkMacSystemFont,"Hiragino Sans",sans-serif;line-height:1.75}
main{max-width:640px;margin:0 auto;padding:20px 18px 48px}
.meta{font-size:13px;color:#888}
h1{font-size:20px;line-height:1.5;margin:10px 0 6px}
.orig{font-size:12px;color:#999;margin:0 0 18px}
.notice{font-size:12px;background:#fff4d6;color:#7a5b00;padding:8px 10px;border-radius:6px}
h2{font-size:15px;margin:24px 0 8px;border-left:4px solid #06c755;padding-left:8px}
ul{padding-left:1.2em;margin:0}li{margin:6px 0}
p{margin:0}
.reason{font-size:13px;color:#555}
.btn{display:block;text-align:center;margin-top:28px;padding:12px;background:#06c755;color:#fff;border-radius:8px;text-decoration:none;font-weight:bold}
"""


def jst_date_str(now: Optional[datetime] = None) -> str:
    """日本時間の日付を YYYY-MM-DD で返す"""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return now.astimezone(JST).strftime("%Y-%m-%d")


def _safe_url(url: str) -> Optional[str]:
    """http(s) の URL だけを許可する"""
    return url if url.lower().startswith(("http://", "https://")) else None


def render_page(article: Article, profile: Profile) -> str:
    """1 記事分の概要ページ HTML を返す"""
    category = profile.categories.get(article.genre or "")
    genre_label = f"{category.emoji} {category.label}" if category else "📄 その他"
    date = article.published_at.strftime("%Y/%m/%d") if article.published_at else ""
    headline = article.curator_summary or article.title
    stars = "★" * min(5, (article.curator_score or 0) // 2)

    parts = [
        f'<p class="meta">{escape(genre_label)}{" ・ " + escape(date) if date else ""}</p>',
        f"<h1>{escape(headline)}</h1>",
        f'<p class="orig">{escape(article.title)}</p>',
    ]
    if not article.detail_from_body:
        parts.append(f'<p class="notice">{FALLBACK_NOTICE}</p>')
    points = "".join(f"<li>{escape(p)}</li>" for p in article.detail_points)
    parts.append(f"<h2>要点</h2><ul>{points}</ul>")
    parts.append(f"<h2>解説</h2><p>{escape(article.detail_explanation or '')}</p>")
    if article.curator_reason:
        parts.append(f'<h2>評価</h2><p class="reason">{stars} {escape(article.curator_reason)}</p>')
    url = _safe_url(article.url)
    if url:
        parts.append(f'<a class="btn" href="{escape(url, quote=True)}">原文を読む</a>')

    return (
        '<!doctype html><html lang="ja"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta name="robots" content="noindex">'
        f"<title>{escape(headline[:40])}</title><style>{STYLE}</style></head>"
        f"<body><main>{''.join(parts)}</main></body></html>"
    )


def build_pages(articles: list[Article], date_str: str, profile: Profile, out_dir: str = "site") -> dict[int, str]:
    """概要がある記事のページを site/{date}/{profile.key}/ に書き出し、{記事のインデックス: 公開 URL} を返す"""
    day_dir = os.path.join(out_dir, date_str, profile.key)
    os.makedirs(day_dir, exist_ok=True)
    urls: dict[int, str] = {}
    for i, article in enumerate(articles):
        if not article.detail_explanation:
            continue
        with open(os.path.join(day_dir, f"{i + 1}.html"), "w", encoding="utf-8") as f:
            f.write(render_page(article, profile))
        urls[i] = page_url(date_str, profile.key, i + 1)
    logger.info(f"概要ページを {len(urls)} 件生成: {day_dir}")
    return urls
