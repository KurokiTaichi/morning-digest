"""配信プロファイルの定義（集め先・カテゴリ・選定基準・件数）"""
from dataclasses import dataclass
from typing import Optional
from urllib.parse import quote


@dataclass
class Source:
    """記事の集め先（RSS）"""
    name: str
    url: str
    keywords: Optional[list[str]] = None  # 指定時はタイトルかリード文に含む記事だけ残す
    fetch_body: bool = True  # False なら原文の本文を取りにいかない
    max_items: int = 20  # キーワードで絞った後の最大件数
    region: str = "jp"  # "jp"（国内）か "overseas"（海外）


@dataclass
class Category:
    """記事の分類"""
    label: str
    emoji: str
    description: str  # 振り分けのヒントとして Haiku に渡す


@dataclass
class Profile:
    """1 通分の配信の定義"""
    key: str
    title: str
    sources: list[Source]
    categories: dict[str, Category]
    selection_guide: str
    reader_note: str  # 誰向けに書くか（要約・評価理由・解説すべてに使う）
    detail_note: str = ""  # 解説ページだけに付ける追加の指示
    target_count: int = 8
    min_score: int = 0
    window_hours: int = 24
    max_candidates: int = 60
    min_overseas: int = 0  # 海外の記事を最低何件入れるか（候補にあれば）
    max_overseas: Optional[int] = None  # 海外の記事の上限（日本を半数以上にするため）


def google_news(name: str, query: str, max_items: int = 10, edition: str = "JP") -> Source:
    """Google ニュース検索の RSS（リンクが Google 経由なので本文は取りにいかない）
    edition: "JP"（日本語版）または "US" / "GB" / "AU"（英語版。海外の記事として扱う）"""
    lang = "ja" if edition == "JP" else "en"
    hl = "ja" if edition == "JP" else f"en-{edition}"
    url = f"https://news.google.com/rss/search?q={quote(query + ' when:1d')}&hl={hl}&gl={edition}&ceid={edition}:{lang}"
    if edition == "JP":
        return Source(name=f"{name} (jp)", url=url, fetch_body=False, max_items=max_items)
    return Source(name=name, url=url, fetch_body=False, max_items=max_items, region="overseas")


# 英語の教育メディアから保育・幼児教育の記事だけを拾うキーワード
EARLY_YEARS_KEYWORDS = ["child care", "childcare", "early childhood", "preschool", "pre-k", "Pre-K", "daycare", "early learning", "early years"]


DIGEST = Profile(
    key="digest",
    title="朝刊",
    sources=[
        Source("The Verge AI", "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml", region="overseas"),
        Source("MIT Technology Review AI", "https://www.technologyreview.com/topic/artificial-intelligence/feed", region="overseas"),
        Source("WIRED AI", "https://www.wired.com/feed/tag/ai/latest/rss", region="overseas"),
        Source("Ben's Bites", "https://www.bensbites.com/feed", region="overseas"),
        Source("One Useful Thing", "https://www.oneusefulthing.org/feed", region="overseas"),
        Source("ITmedia AI+ (jp)", "https://rss.itmedia.co.jp/rss/2.0/aiplus.xml"),
        Source("TechnoEdge (jp)", "https://www.techno-edge.net/rss20/index.rdf"),
        Source("TechCrunch", "https://techcrunch.com/feed/", region="overseas"),
        Source("Lenny's Newsletter", "https://www.lennysnewsletter.com/feed", region="overseas"),
    ],
    categories={
        "ai_tech": Category("AI・テック（やさしめ）", "🤖", "AI や IT の新しいサービス・使い方・社会への影響"),
        "pm_product": Category("PM・プロダクト", "📊", "プロダクトづくり、企画、ユーザー理解、チーム運営"),
        "business": Category("ビジネス", "📚", "スタートアップ、企業の動き、働き方、本や動画"),
        "finance": Category("お金・投資", "💹", "株、為替、仮想通貨、家計に関わるお金の話"),
    },
    selection_guide=(
        "IT の専門家ではない社会人が読んで理解でき、役に立つ記事を高く評価する。"
        "新しいサービスや使い方、生活・仕事・社会への具体的な影響がわかる記事を優先する。"
        "研究論文、ベンチマーク、モデルの内部構造、実装の細部、開発者向けツールのリリースノートなど"
        "専門知識が前提の記事は低く評価する。"
        "英語の記事であることを理由に低く評価しない。海外の先進的な動きは、日本の読者向けにかみくだいて説明すれば"
        "理解できるので、国内の記事と同じ基準で評価する。"
    ),
    reader_note="IT の専門家ではない社会人向けに、専門用語を避け、使う場合は一言で言い換えて説明する。",
    min_score=0,
    min_overseas=3,
    max_overseas=4,
)

HOIKU = Profile(
    key="hoiku",
    title="保育ダイジェスト",
    sources=[
        google_news("Google ニュース: 保育園", "保育園 OR 保育所 OR 認定こども園 OR 待機児童"),
        google_news("Google ニュース: 保育士・制度", "保育士 OR 保育 処遇改善 OR 公定価格 OR 配置基準"),
        google_news("Google ニュース: こども家庭庁", "こども家庭庁 保育 OR こども誰でも通園制度"),
        google_news("Google ニュース: 少子化", "出生数 OR 少子化 保育"),
        # PR TIMES の RSS は直近数時間分しか載らないため、Google ニュースで PR TIMES に絞って 1 日分を拾う
        google_news("PR TIMES", "site:prtimes.jp 保育 OR 保育園 OR こども園 OR 保育士 OR 学童", max_items=15),
        Source(
            "厚生労働省 (jp)", "https://www.mhlw.go.jp/stf/news.rdf",
            keywords=["保育", "子ども", "こども", "児童", "少子", "出生"],
        ),
        # 海外（英語）: 政策・先進事例・業界の動き
        google_news("Google News US: child care", 'childcare OR "child care" policy OR funding OR "early childhood"', max_items=8, edition="US"),
        google_news("Google News UK: early years", 'nursery OR childcare "early years"', max_items=8, edition="GB"),
        google_news("Google News AU: childcare", 'childcare OR "early childhood education"', max_items=8, edition="AU"),
        Source("EdSurge", "https://www.edsurge.com/articles_rss", keywords=EARLY_YEARS_KEYWORDS, max_items=5, region="overseas"),
        Source("The 74", "https://www.the74million.org/feed/", keywords=EARLY_YEARS_KEYWORDS, max_items=5, region="overseas"),
    ],
    categories={
        "local_policy": Category("自治体の制度", "🏘️", "日本の市区町村・都道府県の新しい独自制度や制度変更"),
        "national_policy": Category("国の制度", "🏛️", "日本の国・こども家庭庁・厚労省の制度、法改正、予算、公定価格、加算"),
        "population": Category("人口・統計", "📉", "出生数、少子化、待機児童数、定員割れ、園の統廃合の傾向"),
        "industry": Category("企業・業界", "🏢", "保育関連企業の新サービス、プレスリリース、参入、M&A、人材確保"),
        "global": Category("海外の動向", "🌏", "海外の記事はすべてここに分類する（海外の保育政策、先進事例、保育関連企業や業界の動き）"),
        "other": Category("その他保育関連", "📎", "上のどれにも当てはまらない保育関連の話題"),
    },
    selection_guide=(
        "保育の仕事・事業に関わる人が業界の動向を追うために知っておくべき記事を高く評価する。"
        "優先: 公定価格・補助金・処遇改善加算などのお金、配置基準・こども誰でも通園制度・認可や監査などの規制や基準の変更、"
        "出生数・待機児童・定員割れ・統廃合などの需要の変化、新規参入・M&A・新サービス・人材確保などの業界の動き、"
        "他の地域の参考になる自治体の新しい独自制度。"
        "除外（スコア0〜2）: 入園申込・入所案内・募集要項・説明会・見学会など毎年決まって出るお知らせ、"
        "個別の園の行事やイベント、保育と関係のない記事。"
        "海外の記事: 日本の保育事業者の参考になる政策・制度、先進的な取り組み、業界や企業の動きは高く評価する。"
        "英語であることを理由に低く評価しない。海外の個別の事件・裁判や、地域の小さな話題は低く評価する。"
    ),
    reader_note="保育事業に関わる人向けに書く。",
    detail_note="解説の最後に『保育事業者にとっての意味』を1〜2文で添える。",
    min_score=5,
    min_overseas=2,
    max_overseas=4,
    max_candidates=80,
)

PROFILES: list[Profile] = [DIGEST, HOIKU]


def get_profile(key: str) -> Profile:
    """key からプロファイルを取得する"""
    for profile in PROFILES:
        if profile.key == key:
            return profile
    raise KeyError(key)
