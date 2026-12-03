"""main の build 処理のテスト"""
import json

import pytest

from src import main
from src.collectors.base import Article


def test_build_saves_fallback_message_before_detail_pages(monkeypatch, tmp_path):
    """概要ページ作成中にジョブが打ち切られても、概要なしのメッセージは保存済みであること"""
    art = Article(title="t", url="https://example.com/1", source="hackernews",
                  genre="ai_tech", curator_score=8, curator_summary="s")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(main, "validate_env", lambda: None)
    monkeypatch.setattr(main, "HackerNewsCollector", lambda: type("C", (), {"name": "hn", "collect": lambda self: [art]})())
    monkeypatch.setattr(main, "RSSReader", lambda: type("C", (), {"name": "rss", "collect": lambda self: []})())

    class FakeCurator:
        def curate(self, articles):
            return articles

    monkeypatch.setattr(main, "ArticleCurator", FakeCurator)

    def hang(*args, **kwargs):
        raise KeyboardInterrupt  # ジョブの打ち切りを模擬（通常の except では捕まらない）

    monkeypatch.setattr(main, "build_detail_pages", hang)
    with pytest.raises(KeyboardInterrupt):
        main.run_morning_digest(send=False)

    message = json.load(open(tmp_path / "out" / "message.json", encoding="utf-8"))
    labels = [b["action"]["label"] for b in message["contents"]["contents"][0]["footer"]["contents"]]
    assert labels == ["記事を読む"]
