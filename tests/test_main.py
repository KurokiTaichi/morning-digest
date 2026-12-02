"""main（プロファイルごとの build と一括 send）のテスト"""
import json
from datetime import datetime, timedelta, timezone

import pytest

from src import main
from src.collectors.base import Article
from src.curator import ScoringError


def make_art(i, minutes_ago=10, genre=None):
    return Article(title=f"t{i}", url=f"https://example.com/{i}", source="s",
                   published_at=datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=minutes_ago),
                   genre=genre)


class FakeCurator:
    """採点は全件 8 点・指定ジャンル、要約・概要は何もしない"""
    seen: list = []

    def __init__(self, profile):
        self.profile = profile

    def score(self, articles):
        FakeCurator.seen.append(list(articles))
        for a in articles:
            a.curator_score = 8
            a.genre = next(iter(self.profile.categories))
        return articles

    def enrich(self, articles):
        return articles

    def generate_details(self, articles, budget_seconds=150):
        return articles


@pytest.fixture
def env(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(main, "validate_env", lambda: None)
    monkeypatch.setattr(main, "ArticleCurator", FakeCurator)
    FakeCurator.seen = []
    return tmp_path


def use_collect(monkeypatch, by_key):
    def fake_collect(profile):
        value = by_key[profile.key]
        if isinstance(value, Exception):
            raise value
        return value
    monkeypatch.setattr(main, "collect", fake_collect)


def load(tmp_path, key):
    return json.load(open(tmp_path / "out" / f"{key}.json", encoding="utf-8"))


def test_one_profile_failure_isolated(env, monkeypatch):
    use_collect(monkeypatch, {"digest": [make_art(1)], "hoiku": RuntimeError("feed down")})
    main.run_build()
    assert load(env, "digest")["type"] == "flex"
    assert load(env, "hoiku") == {"type": "text", "text": "⚠️ 本日の保育ダイジェストは生成に失敗しました"}


def test_scoring_error_writes_failure(env, monkeypatch):
    use_collect(monkeypatch, {"digest": [make_art(1)], "hoiku": [make_art(2)]})

    class Failing(FakeCurator):
        def score(self, articles):
            raise ScoringError("api down")

    monkeypatch.setattr(main, "ArticleCurator", Failing)
    main.run_build()
    assert "生成に失敗しました" in load(env, "digest")["text"]


def test_send_all_single_push_in_order(env, monkeypatch):
    (env / "out").mkdir()
    json.dump({"type": "text", "text": "H"}, open(env / "out" / "hoiku.json", "w"))
    json.dump({"type": "text", "text": "D"}, open(env / "out" / "digest.json", "w"))
    calls = []
    monkeypatch.setattr(main.LineSender, "send_messages", lambda msgs: calls.append(msgs) or True)
    assert main.send_all() is True
    assert calls == [[{"type": "text", "text": "D"}, {"type": "text", "text": "H"}]]


def test_send_all_no_files_returns_false(env, monkeypatch):
    monkeypatch.setattr(main.LineSender, "send_messages", lambda msgs: True)
    assert main.send_all() is False


def test_candidates_sorted_newest_and_capped(env, monkeypatch):
    arts = [make_art(i, minutes_ago=100 - i) for i in range(70)]  # i が大きいほど新しい
    use_collect(monkeypatch, {"digest": arts, "hoiku": []})
    main.run_build()
    seen = FakeCurator.seen[0]
    assert len(seen) == 60
    assert seen[0].title == "t69"
    assert seen[-1].title == "t10"


def test_build_saves_fallback_message_before_detail_pages(env, monkeypatch):
    """概要ページ作成中にジョブが打ち切られても、概要なしのメッセージは保存済みであること"""
    use_collect(monkeypatch, {"digest": [make_art(1)], "hoiku": []})

    def hang(*args, **kwargs):
        raise KeyboardInterrupt  # ジョブの打ち切りを模擬（通常の except では捕まらない）

    monkeypatch.setattr(main, "build_detail_pages", hang)
    with pytest.raises(KeyboardInterrupt):
        main.run_build()
    labels = [b["action"]["label"] for b in load(env, "digest")["contents"]["contents"][0]["footer"]["contents"]]
    assert labels == ["記事を読む"]


def test_run_build_prewrites_failure_for_all_profiles(env, monkeypatch):
    """digest の途中で打ち切られても、hoiku 分も含めて『生成に失敗』が残っていること"""
    def hang(profile):
        raise KeyboardInterrupt
    monkeypatch.setattr(main, "collect", hang)
    with pytest.raises(KeyboardInterrupt):
        main.run_build()
    assert "生成に失敗しました" in load(env, "digest")["text"]
    assert "生成に失敗しました" in load(env, "hoiku")["text"]


def test_send_all_falls_back_to_one_by_one(env, monkeypatch):
    (env / "out").mkdir()
    json.dump({"type": "text", "text": "D"}, open(env / "out" / "digest.json", "w"))
    json.dump({"type": "text", "text": "H"}, open(env / "out" / "hoiku.json", "w"))
    calls = []

    def fake_send(msgs):
        calls.append(msgs)
        return len(msgs) == 1 and msgs[0]["text"] == "H"  # まとめ送信と D は拒否される
    monkeypatch.setattr(main.LineSender, "send_messages", fake_send)
    assert main.send_all() is True
    assert calls == [
        [{"type": "text", "text": "D"}, {"type": "text", "text": "H"}],
        [{"type": "text", "text": "D"}],
        [{"type": "text", "text": "H"}],
    ]
