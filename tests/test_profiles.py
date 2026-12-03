"""プロファイル定義のテスト"""
from src.config import page_url
from src.profiles import PROFILES, get_profile


def test_profile_keys():
    assert [p.key for p in PROFILES] == ["digest", "hoiku"]


def test_hoiku_settings():
    hoiku = get_profile("hoiku")
    assert hoiku.min_score == 5
    assert set(hoiku.categories) == {"local_policy", "national_policy", "population", "industry", "other"}
    assert sum(1 for s in hoiku.sources if not s.fetch_body) == 5
    # PR TIMES は直近数時間分しか RSS に載らないため、Google ニュース経由で拾う
    assert all("prtimes.jp/index.rdf" not in s.url for s in hoiku.sources)
    assert any("prtimes.jp" in s.url and s.max_items == 15 for s in hoiku.sources)


def test_digest_has_no_hackernews():
    urls = " ".join(s.url for s in get_profile("digest").sources)
    assert "ycombinator" not in urls
    assert "aiweekly" not in urls


def test_page_url_includes_profile():
    assert page_url("2026-12-03", "hoiku", 2) == "https://2026-12-03.morning-digest-vzptnx.pages.dev/hoiku/2.html"


def test_digest_overseas_settings():
    digest = get_profile("digest")
    assert digest.min_overseas == 3
    regions = {s.name: s.region for s in digest.sources}
    assert regions["ITmedia AI+ (jp)"] == "jp" and regions["TechnoEdge (jp)"] == "jp"
    assert sum(1 for r in regions.values() if r == "overseas") == 7
    assert "英語" in digest.selection_guide
    assert all(s.region == "jp" for s in get_profile("hoiku").sources)
