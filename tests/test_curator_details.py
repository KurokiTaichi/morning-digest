"""詳しい概要の生成処理のテスト"""
from types import SimpleNamespace

from src import curator as curator_mod
from src.collectors.base import Article
from src.curator import ArticleCurator, parse_detail_response
from src.profiles import get_profile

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

    c, _ = make_curator(fake_create)

    arts = [Article(title=t, url=f"https://{t}", source="s") for t in ["a", "b", "c"]]
    result = c.generate_details(arts)

    assert result[0].detail_from_body is True
    assert result[0].detail_points == ["a", "b", "c"]
    assert result[1].detail_from_body is False
    assert result[1].detail_explanation == "説明"
    assert result[2].detail_explanation is None


def make_curator(create):
    calls = {}

    def with_options(**kw):
        calls["options"] = kw
        return SimpleNamespace(messages=SimpleNamespace(create=create))

    c = ArticleCurator.__new__(ArticleCurator)
    c.model = "test"
    c.profile = get_profile("digest")
    c.client = SimpleNamespace(with_options=with_options)
    return c, calls


def test_generate_details_uses_short_api_timeout(monkeypatch):
    monkeypatch.setattr(curator_mod, "fetch_body", lambda url: "本文")
    c, calls = make_curator(lambda **kw: SimpleNamespace(content=[SimpleNamespace(text=GOOD)]))
    c.generate_details([Article(title="a", url="https://a", source="s")])
    assert calls["options"] == {"timeout": 60, "max_retries": 1}


def test_generate_details_stops_after_budget(monkeypatch):
    fetched = []
    monkeypatch.setattr(curator_mod, "fetch_body", lambda url: fetched.append(url) or "本文")
    c, _ = make_curator(lambda **kw: SimpleNamespace(content=[SimpleNamespace(text=GOOD)]))
    arts = [Article(title=t, url=f"https://{t}", source="s") for t in ["a", "b"]]
    result = c.generate_details(arts, budget_seconds=0)
    assert fetched == []
    assert all(a.detail_explanation is None for a in result)


def test_generate_details_skips_fetch_when_disabled(monkeypatch):
    fetched = []
    monkeypatch.setattr(curator_mod, "fetch_body", lambda url: fetched.append(url) or "本文")
    c, _ = make_curator(lambda **kw: SimpleNamespace(content=[SimpleNamespace(text=GOOD)]))
    art = Article(title="a", url="https://news.google.com/x", source="s", fetch_body=False)
    c.generate_details([art])
    assert fetched == []
    assert art.detail_from_body is False
    assert art.detail_explanation == "説明"


def test_detail_prompt_includes_reader_note(monkeypatch):
    monkeypatch.setattr(curator_mod, "fetch_body", lambda url: "本文")
    prompts = []
    c, _ = make_curator(lambda **kw: prompts.append(kw["messages"][0]["content"]) or SimpleNamespace(content=[SimpleNamespace(text=GOOD)]))
    c.profile = get_profile("hoiku")
    c.generate_details([Article(title="a", url="https://a", source="s")])
    assert get_profile("hoiku").reader_note in prompts[0]
    assert get_profile("hoiku").detail_note in prompts[0]
