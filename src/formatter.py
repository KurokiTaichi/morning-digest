import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from requests.utils import requote_uri
from .collectors.base import Article
from .profiles import Profile

logger = logging.getLogger(__name__)

JST = timezone(timedelta(hours=9))


def _now() -> datetime:
    """現在時刻（UTC）。テストで差し替えられるよう関数にしている"""
    return datetime.now(timezone.utc)


# LINE の URI アクションの上限
MAX_URI_LENGTH = 1000


def safe_line_uri(url: str) -> Optional[str]:
    """LINE のボタンに使える URI にする（http(s) のみ、全角や空白はエンコード、1000 字以内）。
    使えなければ None（不正な 1 件で push 全体が拒否されるのを防ぐ）"""
    if not url:
        return None
    uri = requote_uri(url.strip())
    if not uri.lower().startswith(("http://", "https://")) or len(uri) > MAX_URI_LENGTH or not uri.isascii():
        return None
    return uri


def failure_message(profile: Profile) -> dict:
    """プロファイルの生成に失敗したときに送る 1 行"""
    return {"type": "text", "text": f"⚠️ 本日の{profile.title}は生成に失敗しました"}


class MessageFormatter:
    """キュレーション済み記事を LINE フレックスメッセージに整形"""

    def __init__(self, profile: Profile):
        self.profile = profile

    def select_articles(self, articles: list[Article]) -> list[Article]:
        """採点済みかつ min_score 以上の記事をスコア順に並べ、ジャンルが偏らないように選ぶ"""
        scored_articles = [
            a for a in articles
            if a.curator_score is not None and a.curator_score >= self.profile.min_score
        ]
        scored_articles.sort(key=lambda x: x.curator_score, reverse=True)
        unique = self._cap_overseas(self._one_per_topic(scored_articles))
        selected = self._select_balanced_articles(unique, self.profile.target_count)
        return self._ensure_min_overseas(selected, unique)

    def _cap_overseas(self, ranked: list[Article]) -> list[Article]:
        """海外の記事はスコア上位 max_overseas 件だけ残す"""
        if self.profile.max_overseas is None:
            return ranked
        kept, overseas = [], 0
        for article in ranked:
            if article.region == "overseas":
                if overseas >= self.profile.max_overseas:
                    continue
                overseas += 1
            kept.append(article)
        return kept

    @staticmethod
    def _one_per_topic(ranked: list[Article]) -> list[Article]:
        """同じ出来事（topic が同じ）の記事はスコアが最も高い 1 件だけ残す"""
        seen, result = set(), []
        for article in ranked:
            if article.topic:
                if article.topic in seen:
                    continue
                seen.add(article.topic)
            result.append(article)
        return result

    def _ensure_min_overseas(self, selected: list[Article], ranked: list[Article]) -> list[Article]:
        """海外の記事が min_overseas 件に満たなければ、スコアの低い国内記事を高スコアの海外記事と入れ替える"""
        shortage = self.profile.min_overseas - sum(1 for a in selected if a.region == "overseas")
        if shortage <= 0:
            return selected
        extra = [a for a in ranked if a.region == "overseas" and a not in selected][:shortage]
        # 入れ替える国内記事は、スコアの低い順
        domestic = sorted((a for a in selected if a.region != "overseas"), key=lambda a: a.curator_score)
        for new, old in zip(extra, domestic):
            if len(selected) < self.profile.target_count:
                selected.append(new)  # 枠に空きがあれば足すだけ
            else:
                selected[selected.index(old)] = new
        return selected

    def format_line_message(self, articles: list[Article], page_urls: Optional[dict[int, str]] = None) -> dict:
        """選定済みの記事を LINE フレックスメッセージにする（page_urls は {記事のインデックス: 概要ページ URL}）"""
        if not articles:
            return {
                "type": "text",
                "text": f"本日の{self.profile.title}は該当記事がありませんでした"
            }
        return self._build_flex_message(articles, page_urls or {})

    def _get_country_flag(self, source: str) -> str:
        """source から国フラグを取得"""
        source_lower = source.lower()

        # 日本のソース
        if any(jp in source_lower for jp in ["japan", "jp", "日本"]):
            return "🇯🇵"

        # 英語圏のソース（デフォルト）
        return "🇺🇸"

    def _format_date(self, published_at, source: str = "") -> str:
        """記事の作成日時をフォーマット（国フラグ付き）"""
        if not published_at:
            country = self._get_country_flag(source) if source else ""
            return f"📅 日時不明 {country}".strip()

        from datetime import datetime, timezone

        # published_at がタイムゾーン非対応の場合、UTC として扱う
        if published_at.tzinfo is None:
            published_at = published_at.replace(tzinfo=timezone.utc)

        now = datetime.now(timezone.utc)
        diff = now - published_at

        country = self._get_country_flag(source) if source else ""

        if diff.days == 0:
            hours = diff.seconds // 3600
            if hours == 0:
                minutes = diff.seconds // 60
                return f"📅 {minutes}分前 {country}".strip()
            return f"📅 {hours}時間前 {country}".strip()
        elif diff.days == 1:
            return f"📅 1日前 {country}".strip()
        else:
            return f"📅 {published_at.strftime('%Y年%m月%d日')} {country}".strip()

    def _select_balanced_articles(self, articles: list[Article], target_count: int) -> list[Article]:
        """ジャンルバランスを考慮して記事を選択"""
        if not articles:
            return []

        selected = []
        by_genre = {}

        for article in articles:
            genre = article.genre or "unknown"
            if genre not in by_genre:
                by_genre[genre] = []
            by_genre[genre].append(article)

        # プロファイルのカテゴリ順に、各ジャンルの最高スコアを 1 件ずつ
        for genre in list(self.profile.categories) + [g for g in by_genre if g not in self.profile.categories]:
            if by_genre.get(genre):
                selected.append(by_genre[genre][0])

        if len(selected) < target_count:
            remaining = [a for a in articles if a not in selected]
            selected.extend(remaining[:target_count - len(selected)])

        return selected[:target_count]

    @staticmethod
    def _build_buttons(article_url: str, page_url: Optional[str]) -> list[dict]:
        """「記事を読む」と、概要ページがあれば「概要を読む」のボタンを作る"""
        links = []
        if safe_line_uri(article_url):
            links.append(("記事を読む", safe_line_uri(article_url)))
        if page_url:
            links.append(("概要を読む", page_url))
        return [
            {
                "type": "button",
                "action": {"type": "uri", "label": label, "uri": uri},
                "style": "link",
                "height": "sm"
            }
            for label, uri in links
        ]

    def _build_flex_message(self, articles: list[Article], page_urls: dict[int, str]) -> dict:
        """LINE フレックスメッセージを構築"""
        timestamp = _now().astimezone(JST).strftime("%m月%d日")

        # デバッグ
        with_reason = sum(1 for a in articles if a.curator_reason)
        logger.info(f"Building flex message with {len(articles)} articles, {with_reason} with reasons")

        bubbles = []
        for index, article in enumerate(articles):
            category = self.profile.categories.get(article.genre or "")
            emoji = category.emoji if category else "📄"
            genre_label = category.label if category else "その他"

            # スコアを星表示
            score = article.curator_score or 0
            stars = "⭐" * min(5, score // 2)

            body_contents = [
                {
                    "type": "box",
                    "layout": "baseline",
                    "spacing": "sm",
                    "contents": [
                        {
                            "type": "text",
                            "text": emoji,
                            "size": "sm",
                            "color": "#aaaaaa"
                        },
                        {
                            "type": "text",
                            "text": genre_label,
                            "size": "sm",
                            "color": "#aaaaaa",
                            "margin": "md",
                            "flex": 0
                        }
                    ]
                },
                {
                    "type": "text",
                    "text": self._format_date(article.published_at, article.source),
                    "size": "xxs",
                    "color": "#999999",
                    "margin": "md"
                }
            ]

            # 日本語要約をメイン要素として追加
            if article.curator_summary:
                body_contents.append({
                    "type": "text",
                    "text": article.curator_summary,
                    "weight": "bold",
                    "size": "sm",
                    "color": "#333333",
                    "margin": "md",
                    "wrap": True
                })
            else:
                # 要約がない場合、タイトルをフォールバック
                body_contents.append({
                    "type": "text",
                    "text": article.title[:80],
                    "weight": "bold",
                    "size": "sm",
                    "margin": "md",
                    "wrap": True
                })

            # 評価理由があれば追加
            if article.curator_reason:
                star_rating = "★" * min(5, (article.curator_score or 0) // 2) if article.curator_score else ""
                reason_text = f"{star_rating} {article.curator_reason}" if star_rating else article.curator_reason
                body_contents.append({
                    "type": "text",
                    "text": reason_text,
                    "size": "xs",
                    "color": "#666666",
                    "margin": "md",
                    "wrap": True
                })

            bubble = {
                "type": "bubble",
                "body": {
                    "type": "box",
                    "layout": "vertical",
                    "contents": body_contents
                },
            }
            buttons = self._build_buttons(article.url, page_urls.get(index))
            if buttons:  # 空の box は LINE に拒否されるので、ボタンがなければ footer を付けない
                bubble["footer"] = {
                    "type": "box",
                    "layout": "horizontal",
                    "spacing": "sm",
                    "contents": buttons
                }
            bubbles.append(bubble)

        return {
            "type": "flex",
            "altText": f"📰 {timestamp} の{self.profile.title}",
            "contents": {
                "type": "carousel",
                "contents": bubbles
            }
        }
