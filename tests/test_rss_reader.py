"""RSS 収集のテスト（XML 文字列を本物の feedparser で解析させる）"""
import feedparser

from src.collectors import rss_reader
from src.collectors.rss_reader import RSSReader
from src.profiles import Source

REAL_PARSE = feedparser.parse


def rss(items: str) -> str:
    return f'<?xml version="1.0"?><rss version="2.0"><channel><title>t</title>{items}</channel></rss>'


def item(title, desc="", date="Wed, 02 Dec 2026 09:00:00 GMT"):
    return f"<item><title>{title}</title><link>https://example.com/{abs(hash(title))}</link><description><![CDATA[{desc}]]></description><pubDate>{date}</pubDate></item>"


def use_xml(monkeypatch, xml, seen=None):
    """requests.get をモックして XML を返す（timeout の値を seen に記録）"""
    def fake_get(url, timeout=None, headers=None):
        if seen is not None:
            seen.append(timeout)
        return type("R", (), {"content": xml.encode("utf-8"), "raise_for_status": lambda self: None})()
    monkeypatch.setattr(rss_reader.requests, "get", fake_get)


def test_captures_clean_summary(monkeypatch):
    use_xml(monkeypatch, rss(item("a", "<p>保育<b>制度</b>\n改正</p>") + item("b", "あ" * 400)))
    arts = RSSReader([Source("s", "u")]).collect()
    assert arts[0].summary == "保育 制度 改正"
    assert len(arts[1].summary) == 300


def test_uses_updated_when_no_published(monkeypatch):
    xml = """<?xml version="1.0"?>
<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns="http://purl.org/rss/1.0/" xmlns:dc="http://purl.org/dc/elements/1.1/">
<channel rdf:about="x"><title>t</title><link>https://example.com</link><description>d</description></channel>
<item rdf:about="https://example.com/1"><title>保育のお知らせ</title><link>https://example.com/1</link><dc:date>2026-12-02T09:00:00+09:00</dc:date></item>
</rdf:RDF>"""
    use_xml(monkeypatch, xml)
    arts = RSSReader([Source("s", "u")]).collect()
    assert arts[0].published_at is not None


def test_keyword_filter_then_limit(monkeypatch):
    use_xml(monkeypatch, rss(item("天気の話") + item("保育の話1") + item("x", "保育の話2")))
    arts = RSSReader([Source("s", "u", keywords=["保育"], max_items=1)]).collect()
    assert len(arts) == 1
    assert "保育" in arts[0].title + (arts[0].summary or "")


def test_copies_fetch_body_flag(monkeypatch):
    use_xml(monkeypatch, rss(item("a")))
    arts = RSSReader([Source("s", "u", fetch_body=False)]).collect()
    assert arts[0].fetch_body is False


def test_fetches_feed_with_timeout(monkeypatch):
    seen = []
    use_xml(monkeypatch, rss(item("a")), seen)
    RSSReader([Source("s", "u")]).collect()
    assert seen and seen[0] is not None and seen[0] <= 30


def test_copies_region(monkeypatch):
    use_xml(monkeypatch, rss(item("a")))
    arts = RSSReader([Source("s", "u", region="overseas")]).collect()
    assert arts[0].region == "overseas"
