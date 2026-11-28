"""LINE メッセージ整形のテスト"""
from src.collectors.base import Article
from src.formatter import MessageFormatter


def make_articles(n):
    return [
        Article(title=f"t{i}", url=f"https://example.com/{i}", source="hackernews",
                genre="ai_tech", curator_score=5, curator_summary=f"s{i}")
        for i in range(n)
    ]


def footer(message, i):
    return message["contents"]["contents"][i]["footer"]["contents"]


def test_footer_has_two_buttons_when_page_exists():
    msg = MessageFormatter().format_line_message(make_articles(2), {0: "https://x/1.html"})
    buttons = footer(msg, 0)
    assert [b["action"]["label"] for b in buttons] == ["記事を読む", "概要を読む"]
    assert buttons[0]["action"]["uri"] == "https://example.com/0"
    assert buttons[1]["action"]["uri"] == "https://x/1.html"


def test_footer_single_button_without_page():
    msg = MessageFormatter().format_line_message(make_articles(2), {0: "https://x/1.html"})
    assert [b["action"]["label"] for b in footer(msg, 1)] == ["記事を読む"]


def test_format_does_not_reselect():
    msg = MessageFormatter().format_line_message(make_articles(10))
    assert len(msg["contents"]["contents"]) == 10


def test_select_articles_limits_to_target():
    assert len(MessageFormatter().select_articles(make_articles(20))) == 8
