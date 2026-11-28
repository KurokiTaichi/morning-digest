"""詳しい概要の生成処理のテスト"""
from types import SimpleNamespace

from src import curator as curator_mod
from src.collectors.base import Article
from src.curator import ArticleCurator, parse_detail_response

GOOD = '{"points":["a","b","c"],"explanation":"説明"}'


def test_parse_plain_json():
    assert parse_detail_response(GOOD) == (["a", "b", "c"], "説明")


def test_parse_fenced_json():
    assert parse_detail_response(f"```json\n{GOOD}\n```") == (["a", "b", "c"], "説明")


def test_parse_broken_returns_none():
    assert parse_detail_response("not json") is None


def test_parse_empty_points_returns_none():
    assert parse_detail_response('{"points":[],"explanation":"説明"}') is None


def test_generate_details_marks_from_body(monkeypatch):
    bodies = {"https://a": "本文A", "https://b": None, "https://c": "本文C"}
    monkeypatch.setattr(curator_mod, "fetch_body", lambda url: bodies[url])

    def fake_create(**kwargs):
        prompt = kwargs["messages"][0]["content"]
        if "本文C" in prompt:
            raise RuntimeError("API error")
        return SimpleNamespace(content=[SimpleNamespace(text=GOOD)])

    c = ArticleCurator.__new__(ArticleCurator)
    c.model = "test"
    c.client = SimpleNamespace(messages=SimpleNamespace(create=fake_create))

    arts = [Article(title=t, url=f"https://{t}", source="s") for t in ["a", "b", "c"]]
    result = c.generate_details(arts)

    assert result[0].detail_from_body is True
    assert result[0].detail_points == ["a", "b", "c"]
    assert result[1].detail_from_body is False
    assert result[1].detail_explanation == "説明"
    assert result[2].detail_explanation is None
