from dataclasses import dataclass, field
from abc import ABC, abstractmethod
from typing import Optional
from datetime import datetime


@dataclass
class Article:
    """記事データクラス"""
    title: str
    url: str
    source: str
    published_at: Optional[datetime] = None
    summary: Optional[str] = None
    genre: Optional[str] = None
    curator_score: Optional[int] = None  # Claude キュレーション後のスコア（0-10）
    curator_summary: Optional[str] = None  # Claude による日本語要約
    curator_reason: Optional[str] = None  # Claude による評価理由
    detail_points: list[str] = field(default_factory=list)  # 概要ページ用の要点
    detail_explanation: Optional[str] = None  # 概要ページ用の解説
    detail_from_body: bool = False  # 本文をもとに概要を作れたか
    fetch_body: bool = True  # 原文の本文を取りにいくか（Google ニュースは False）
    region: str = "jp"  # "jp"（国内）か "overseas"（海外）
    topic: Optional[str] = None  # 採点時に付く「出来事」のラベル（同じ出来事の重複除去に使う）


class BaseCollector(ABC):
    """全コレクターの抽象基底クラス"""

    def __init__(self, name: str):
        self.name = name

    @abstractmethod
    def collect(self) -> list[Article]:
        """記事を収集して返す"""
        pass

    def filter_recent(self, articles: list[Article], hours: int = 24) -> list[Article]:
        """指定時間以内の記事をフィルタ"""
        if not articles or not articles[0].published_at:
            return articles

        now = datetime.utcnow()
        return [
            a for a in articles
            if a.published_at and (now - a.published_at).total_seconds() < hours * 3600
        ]

    def limit(self, articles: list[Article], count: int) -> list[Article]:
        """記事数を制限"""
        return articles[:count]
