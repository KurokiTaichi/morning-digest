"""LINE メッセージ整形のテスト"""
from datetime import datetime, timezone

from src import formatter as formatter_mod
from src.collectors.base import Article
from src.formatter import MessageFormatter, failure_message
from src.profiles import get_profile

DIGEST = get_profile("digest")
HOIKU = get_profile("hoiku")


def make_articles(n):
    return [
        Article(title=f"t{i}", url=f"https://example.com/{i}", source="hackernews",
                genre="ai_tech", curator_score=5, curator_summary=f"s{i}")
        for i in range(n)
    ]


def footer(message, i):
    return message["contents"]["contents"][i]["footer"]["contents"]


def test_footer_has_two_buttons_when_page_exists():
    msg = MessageFormatter(DIGEST).format_line_message(make_articles(2), {0: "https://x/1.html"})
    buttons = footer(msg, 0)
    assert [b["action"]["label"] for b in buttons] == ["記事を読む", "概要を読む"]
    assert buttons[0]["action"]["uri"] == "https://example.com/0"
    assert buttons[1]["action"]["uri"] == "https://x/1.html"


def test_footer_single_button_without_page():
    msg = MessageFormatter(DIGEST).format_line_message(make_articles(2), {0: "https://x/1.html"})
    assert [b["action"]["label"] for b in footer(msg, 1)] == ["記事を読む"]


def test_format_does_not_reselect():
    msg = MessageFormatter(DIGEST).format_line_message(make_articles(10))
    assert len(msg["contents"]["contents"]) == 10


def test_select_articles_limits_to_target():
    assert len(MessageFormatter(DIGEST).select_articles(make_articles(20))) == 8


def test_select_drops_unscored_and_low():
    arts = make_articles(3)
    for a, sc in zip(arts, [None, 3, 7]):
        a.curator_score = sc
        a.genre = "industry"
    assert [a.curator_score for a in MessageFormatter(HOIKU).select_articles(arts)] == [7]


def test_empty_after_filter_returns_text():
    arts = make_articles(2)
    for a in arts:
        a.curator_score = 2
    f = MessageFormatter(HOIKU)
    msg = f.format_line_message(f.select_articles(arts))
    assert msg["type"] == "text"
    assert "該当記事がありませんでした" in msg["text"]
    assert "保育ダイジェスト" in msg["text"]


def test_failure_message_text():
    msg = failure_message(HOIKU)
    assert msg == {"type": "text", "text": "⚠️ 本日の保育ダイジェストは生成に失敗しました"}


def test_header_uses_title_and_jst_date(monkeypatch):
    monkeypatch.setattr(formatter_mod, "_now", lambda: datetime(2026, 12, 2, 22, 30, tzinfo=timezone.utc))
    msg = MessageFormatter(HOIKU).format_line_message(make_articles(1))
    assert "12月03日" in msg["altText"]
    assert "保育ダイジェスト" in msg["altText"]


def test_card_uses_profile_category_label():
    art = make_articles(1)[0]
    art.genre = "national_policy"
    msg = MessageFormatter(HOIKU).format_line_message([art])
    assert "国の制度" in str(msg["contents"]["contents"][0]["body"])


def test_invalid_article_url_has_no_read_button():
    art = make_articles(1)[0]
    art.url = "javascript:alert(1)"
    msg = MessageFormatter(DIGEST).format_line_message([art], {0: "https://x/1.html"})
    assert [b["action"]["label"] for b in footer(msg, 0)] == ["概要を読む"]


def test_non_ascii_url_is_encoded():
    art = make_articles(1)[0]
    art.url = "https://example.com/保育 ニュース"
    uri = footer(MessageFormatter(DIGEST).format_line_message([art]), 0)[0]["action"]["uri"]
    assert uri.isascii() and " " not in uri


def test_no_buttons_means_no_footer():
    """ボタンが 0 個なら footer を付けない（空の box は LINE に拒否される）"""
    art = make_articles(1)[0]
    art.url = "ftp://example.com/x"
    bubble = MessageFormatter(DIGEST).format_line_message([art])["contents"]["contents"][0]
    assert "footer" not in bubble


def scored(n, region, score):
    arts = make_articles(n)
    for i, a in enumerate(arts):
        a.url = f"https://{region}.example.com/{i}"
        a.region = region
        a.curator_score = score
        a.genre = "ai_tech"
    return arts


def test_select_ensures_min_overseas():
    """日本の記事のスコアが高くても、海外の記事を最低 min_overseas 件は入れる"""
    picked = MessageFormatter(DIGEST).select_articles(scored(10, "jp", 9) + scored(5, "overseas", 2))
    assert len(picked) == 8
    assert sum(1 for a in picked if a.region == "overseas") == DIGEST.min_overseas


def test_select_min_overseas_when_few_available():
    picked = MessageFormatter(DIGEST).select_articles(scored(10, "jp", 9) + scored(1, "overseas", 2))
    assert len(picked) == 8
    assert sum(1 for a in picked if a.region == "overseas") == 1


def test_select_caps_overseas_to_half():
    """海外のスコアが高くても、日本が半数以上になるよう海外は max_overseas 件まで"""
    picked = MessageFormatter(DIGEST).select_articles(scored(10, "jp", 2) + scored(10, "overseas", 9))
    assert len(picked) == 8
    assert sum(1 for a in picked if a.region == "overseas") == DIGEST.max_overseas == 4


def test_select_one_per_topic():
    """同じ出来事（topic が同じ）の記事は 1 件だけ選ぶ"""
    arts = scored(3, "jp", 9) + scored(2, "jp", 6)
    for a in arts[:3]:
        a.topic = "初任給引き上げ"
    arts[3].topic, arts[4].topic = "配置基準", "DBS"
    picked = MessageFormatter(DIGEST).select_articles(arts)
    assert [a.topic for a in picked].count("初任給引き上げ") == 1
    assert len(picked) == 3
