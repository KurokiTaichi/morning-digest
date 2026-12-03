"""採点（スコア・ジャンル付け）のテスト"""
from types import SimpleNamespace

import pytest

from src import curator as curator_mod
from src.collectors.base import Article
from src.curator import ArticleCurator, ScoringError, build_scoring_prompt
from src.profiles import get_profile


def arts(n, summary=None):
    return [Article(title=f"t{i}", url=f"https://e/{i}", source="s", summary=summary) for i in range(n)]


def curator_with(create, profile_key="hoiku"):
    c = ArticleCurator.__new__(ArticleCurator)
    c.model = "test"
    c.profile = get_profile(profile_key)
    client = SimpleNamespace(messages=SimpleNamespace(create=create), options=[])

    def with_options(**kw):
        client.options.append(kw)
        return client
    client.with_options = with_options
    c.client = client
    return c


def reply(text):
    return SimpleNamespace(content=[SimpleNamespace(text=text)])


def test_scoring_prompt_uses_profile_categories():
    hoiku = get_profile("hoiku")
    prompt = build_scoring_prompt(hoiku, arts(1, summary="リ" * 200))
    assert "local_policy" in prompt
    assert hoiku.selection_guide[:30] in prompt
    assert "ai_tech" not in prompt
    assert "リ" * 150 in prompt and "リ" * 151 not in prompt


def test_missing_ids_stay_unscored():
    c = curator_with(lambda **kw: reply('[{"id": 1, "score": 7, "genre": "industry"}]'))
    result = c.score(arts(2))
    assert result[0].curator_score == 7
    assert result[1].curator_score is None


def test_scoring_api_failure_raises():
    def boom(**kw):
        raise RuntimeError("api down")
    with pytest.raises(ScoringError):
        curator_with(boom).score(arts(2))


def test_scoring_max_tokens_scales():
    seen = []
    c = curator_with(lambda **kw: seen.append(kw["max_tokens"]) or reply("[]"))
    c.score(arts(60))
    c.score(arts(5))
    assert seen[0] >= 90 * 60
    assert seen[1] == 1000


def test_summary_prompt_excludes_detail_note():
    """カードの短い要約には『保育事業者にとっての意味』を入れない（解説ページだけに付ける）"""
    prompts = []
    c = curator_with(lambda **kw: prompts.append(kw["messages"][0]["content"]) or reply("ID1: 要約"))
    c.enrich(arts(1))
    hoiku = get_profile("hoiku")
    assert hoiku.detail_note
    assert all(hoiku.detail_note not in p for p in prompts)
    assert any(hoiku.reader_note in p for p in prompts)


def test_score_and_enrich_use_short_timeout():
    c = curator_with(lambda **kw: reply('[{"id": 1, "score": 7, "genre": "industry"}]'))
    c.enrich(c.score(arts(1)))
    assert c.client.options and all(o == {"timeout": 60, "max_retries": 1} for o in c.client.options)
    assert len(c.client.options) >= 3


def test_scoring_parses_topic():
    c = curator_with(lambda **kw: reply('[{"id": 1, "score": 7, "genre": "industry", "topic": "初任給引き上げ"}]'))
    assert c.score(arts(1))[0].topic == "初任給引き上げ"


def test_scoring_prompt_asks_for_topic():
    prompt = build_scoring_prompt(get_profile("hoiku"), arts(2))
    assert '"topic"' in prompt


def test_scoring_parses_truncated_reply():
    """出力上限で途中で切れても、読めた記事のスコアは使う"""
    text = '[\n  {"id": 1, "score": 7, "genre": "industry", "topic": "a"},\n  {"id": 2, "score": 6, "gen'
    c = curator_with(lambda **kw: reply(text))
    result = c.score(arts(2))
    assert result[0].curator_score == 7
    assert result[1].curator_score is None


def test_overseas_articles_forced_to_global_category():
    c = curator_with(lambda **kw: reply('[{"id": 1, "score": 7, "genre": "local_policy", "topic": "x"}]'))
    art = arts(1)[0]
    art.region = "overseas"
    assert c.score([art])[0].genre == "global"
