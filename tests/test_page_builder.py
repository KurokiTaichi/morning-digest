"""概要ページ生成のテスト"""
from datetime import datetime, timezone

from src.collectors.base import Article
from src.config import page_url
from src.page_builder import build_pages, jst_date_str, render_page
from src.profiles import get_profile

DIGEST = get_profile("digest")

NOTICE = "本文を取得できなかったため、タイトルとリード文から作った概要です"


def make_article(**kw):
    base = dict(
        title="Title", url="https://example.com/a", source="hackernews",
        genre="ai_tech", curator_score=8, curator_summary="見出し",
        curator_reason="理由", detail_points=["p1", "p2", "p3"],
        detail_explanation="解説", detail_from_body=True,
    )
    base.update(kw)
    return Article(**base)


def test_jst_date_rolls_over():
    assert jst_date_str(datetime(2026, 11, 28, 22, 0, tzinfo=timezone.utc)) == "2026-11-29"


def test_render_escapes_html():
    html = render_page(make_article(curator_summary="<script>alert(1)</script>"), DIGEST)
    assert "<script>alert" not in html
    assert "&lt;script&gt;" in html


def test_render_rejects_js_url():
    html = render_page(make_article(url="javascript:alert(1)"), DIGEST)
    assert 'href="javascript:' not in html


def test_render_fallback_notice():
    assert NOTICE in render_page(make_article(detail_from_body=False), DIGEST)
    assert NOTICE not in render_page(make_article(detail_from_body=True), DIGEST)


def test_build_pages_writes_files_and_skips_missing(tmp_path):
    arts = [make_article(), make_article(detail_explanation=None, detail_points=[])]
    urls = build_pages(arts, "2026-11-29", DIGEST, out_dir=str(tmp_path))
    assert (tmp_path / "2026-11-29" / "digest" / "1.html").exists()
    assert not (tmp_path / "2026-11-29" / "digest" / "2.html").exists()
    assert urls == {0: "https://2026-11-29.morning-digest-vzptnx.pages.dev/digest/1.html"}


def test_build_pages_profile_subdir(tmp_path):
    hoiku = get_profile("hoiku")
    urls = build_pages([make_article(genre="national_policy")], "2026-12-03", hoiku, out_dir=str(tmp_path))
    page = tmp_path / "2026-12-03" / "hoiku" / "1.html"
    assert page.exists()
    assert "国の制度" in page.read_text(encoding="utf-8")
    assert urls == {0: page_url("2026-12-03", "hoiku", 1)}
