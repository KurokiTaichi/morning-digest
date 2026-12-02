# 配信プロファイル化 実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 配信をプロファイル（朝刊＝わかりやすい AI・ビジネス、保育ダイジェスト）として定義し、毎朝 2 通を 1 回の push で届ける。

**Architecture:** `src/profiles.py` の `Profile` が集め先・カテゴリ・選定基準・件数を持つ。収集（RSSReader）→ キュレーション（ArticleCurator）→ 選定・整形（MessageFormatter）→ 概要ページ（page_builder）の各段は Profile を受け取る。main はプロファイルごとに隔離して実行し、`out/{key}.json` を保存する。send はそれを 1 回の push にまとめて送る。

**Tech Stack:** Python 3.12、feedparser、anthropic、requests、beautifulsoup4、pytest、GitHub Actions、wrangler 4.169.0

**Spec:** `docs/superpowers/specs/2026-12-02-digest-profiles-design.md`

## Global Constraints
- プロファイルの key は `"digest"` と `"hoiku"`。URL は `https://{date}.morning-digest-vzptnx.pages.dev/{key}/{n}.html`（date は JST）
- target_count は両方 8。min_score は digest 0、hoiku 5。window_hours は両方 24。max_candidates は両方 60
- Google ニュースの 4 本は `fetch_body=False`、`max_items=10`
- 本文の上限 `max_chars` は 5000
- 概要生成の予算はプロファイルごとに 150 秒
- 採点できなかった記事は `curator_score=None` のままにし、選定から外す。スコア 5 のフォールバックは廃止
- 失敗時の文面は `⚠️ 本日の{title}は生成に失敗しました`、0 件のときは `本日の{title}は該当記事がありませんでした`
- `LineSender.send_notification` の別送は使わない
- コードのコメントは日本語

## Review Focus
1. 採点の返答が一部の ID だけだった → 欠けた記事は None のまま選定から外れる（Task 3 でテスト）
2. 保育で全記事が min_score 未満 → 「該当記事がありませんでした」のテキストになる（Task 4 でテスト）
3. digest が成功し hoiku が例外 → digest は通常のカード、hoiku は失敗の 1 行。両方が同じ push で送られる（Task 5 でテスト）
4. RSS のリード文に HTML や改行が混じる → タグを除去し、空白をつぶして 300 字に収める（Task 2 でテスト）
5. RDF（PR TIMES）で `published_parsed` がない → `updated_parsed` を使う（Task 2 でテスト）

---

### Task 1: プロファイル定義と URL

**Files:** Create `src/profiles.py`、`tests/test_profiles.py`。Modify `src/config.py`（`page_url`）、`tests/test_page_builder.py`

**Interfaces:**
- Produces: `Source(name: str, url: str, keywords: Optional[list[str]] = None, fetch_body: bool = True, max_items: int = 20)`、`Category(label: str, emoji: str, description: str)`、`Profile(key, title, sources, categories: dict[str, Category], selection_guide: str, reader_note: str, target_count=8, min_score=0, window_hours=24, max_candidates=60)`、`PROFILES: list[Profile]`、`get_profile(key) -> Profile`
- Produces: `config.page_url(date_str: str, profile_key: str, n: int) -> str`

- [ ] Step 1: テストを書く
  - `test_profile_keys`: `[p.key for p in PROFILES] == ["digest", "hoiku"]`
  - `test_hoiku_settings`: hoiku の `min_score == 5`、カテゴリの key が `{"local_policy","national_policy","population","industry","other"}`、`fetch_body=False` の Source が 4 つ
  - `test_digest_has_no_hackernews`: digest の Source の url に `ycombinator` と `aiweekly` が含まれない
  - `test_page_url_includes_profile`: `page_url("2026-12-03","hoiku",2) == "https://2026-12-03.morning-digest-vzptnx.pages.dev/hoiku/2.html"`
- [ ] Step 2: FAIL を確認する
- [ ] Step 3: 実装する。文面（selection_guide、reader_note、カテゴリの description）は spec 4.1 の要点をそのまま文章化する。集め先の URL は spec 4.2 のとおり
- [ ] Step 4: PASS を確認してコミットする

### Task 2: RSS 収集のプロファイル対応

**Files:** Modify `src/collectors/rss_reader.py`、`src/collectors/base.py`（`Article.fetch_body: bool = True`）。Create `tests/test_rss_reader.py`

**Interfaces:**
- Consumes: `Source`
- Produces: `RSSReader(sources: list[Source]).collect() -> list[Article]`（summary・fetch_body を設定済み。keywords で絞ってから max_items で切る）

- [ ] Step 1: テストを書く（`feedparser.parse` を monkeypatch し、文字列の XML を本物の feedparser で解析させる）
  - `test_captures_clean_summary`: description `<p>保育<b>制度</b>\n改正</p>` → summary が `"保育制度 改正"`。300 字を超えるものは 300 字に切る
  - `test_uses_updated_when_no_published`: `dc:date` だけの RDF item で `published_at` が設定される
  - `test_keyword_filter_then_limit`: keywords=["保育"]、max_items=1。3 件中 2 件が該当するとき、結果は 1 件で、その 1 件は該当記事
  - `test_copies_fetch_body_flag`: `fetch_body=False` の Source の記事は `article.fetch_body is False`
- [ ] Step 2: FAIL を確認する
- [ ] Step 3: 実装する。HTML の除去には BeautifulSoup の `get_text(" ")` を使う
- [ ] Step 4: PASS を確認してコミットする

### Task 3: キュレーションのプロファイル対応

**Files:** Modify `src/curator.py`、`src/fetcher.py`（既定の `max_chars=5000`）。Modify `tests/test_curator_details.py`。Create `tests/test_curator_scoring.py`

**Interfaces:**
- Consumes: `Profile`
- Produces: `ArticleCurator(profile: Profile)`、`build_scoring_prompt(profile, articles) -> str`（モジュール関数）、`class ScoringError(Exception)`、`curate()` は採点の呼び出し自体が失敗したら `ScoringError` を出す。要約・理由の失敗は従来どおり空文字で続行する

- [ ] Step 1: テストを書く
  - `test_scoring_prompt_uses_profile_categories`: hoiku のプロンプトに `local_policy` と selection_guide の一部が含まれ、`ai_tech` は含まれない。記事のリード文（先頭 150 字）も含まれる
  - `test_missing_ids_stay_unscored`: 返答が ID1 だけのとき、2 件目の `curator_score is None`
  - `test_scoring_api_failure_raises`: create が例外 → `ScoringError`
  - `test_scoring_max_tokens_scales`: 60 件なら `max_tokens >= 2400`、5 件なら 1000
  - `test_generate_details_skips_fetch_when_disabled`: `fetch_body=False` の記事では fetch_body 関数が呼ばれず、`detail_from_body is False`
  - `test_detail_prompt_includes_reader_note`: 詳細生成のプロンプトに profile.reader_note が含まれる
  - 既存の `make_curator` は `ArticleCurator.__new__` のあとに `c.profile = get_profile("digest")` を設定するように直す
- [ ] Step 2: FAIL を確認する
- [ ] Step 3: 実装する。要約（100 字）と評価理由のプロンプトにも reader_note を入れる。generate_details の既定予算は 150 秒
- [ ] Step 4: 全テストの PASS を確認してコミットする

### Task 4: 選定・整形・概要ページのプロファイル対応

**Files:** Modify `src/formatter.py`、`src/page_builder.py`。Modify `tests/test_formatter.py`、`tests/test_page_builder.py`

**Interfaces:**
- Produces: `MessageFormatter(profile)`、`select_articles(articles)`（None と min_score 未満を除き、categories の順でバランスを取って target_count 件）、`format_line_message(articles, page_urls=None)`（0 件なら `{"type":"text","text":"本日の{title}は該当記事がありませんでした"}`）、`failure_message(profile) -> dict`（モジュール関数）、`render_page(article, profile)`、`build_pages(articles, date_str, profile, out_dir="site") -> dict[int,str]`（`site/{date}/{key}/{n}.html`）

- [ ] Step 1: テストを書く
  - `test_select_drops_unscored_and_low`: hoiku で score [None, 3, 7] → 7 の 1 件だけ
  - `test_empty_after_filter_returns_text`: 全件が min_score 未満 → テキストに「該当記事がありませんでした」と「保育ダイジェスト」が含まれる
  - `test_header_uses_title_and_jst_date`: `datetime` を UTC 2026-12-02 22:30 に固定 → altText に `12月03日` と profile.title が含まれる
  - `test_card_uses_profile_category_label`: hoiku で genre=`national_policy` → カードに「国の制度」が含まれる
  - `test_build_pages_profile_subdir`: `tmp/2026-12-03/hoiku/1.html` ができ、URL が `page_url("2026-12-03","hoiku",1)` と一致する
  - 既存のテストを新しいシグネチャに合わせて直す
- [ ] Step 2: FAIL を確認する
- [ ] Step 3: 実装する。ヘッダー日付は `page_builder.jst_date_str` と同じ JST 変換を使う。`GENRES` への依存はなくす
- [ ] Step 4: 全テストの PASS を確認してコミットする

### Task 5: main の隔離実行と一括送信

**Files:** Modify `src/main.py`、`src/line_sender.py`、`src/config.py`（不要になった定数の整理）。Modify `tests/test_main.py`

**Interfaces:**
- Produces: `build_profile(profile) -> None`（`out/{key}.json` を必ず書く。例外時は failure_message を書く）、`run_build() -> bool`（全プロファイルで例外を隔離する）、`send_all() -> bool`（`out/*.json` を PROFILES の順に読み、`LineSender.send_messages(list[dict])` で 1 回の push。0 ファイルなら False）、`LineSender.send_messages(messages: list[dict]) -> bool`（最大 5 件）

- [ ] Step 1: テストを書く（収集・キュレーションは monkeypatch でスタブする）
  - `test_one_profile_failure_isolated`: digest は正常、hoiku の収集で例外 → `out/digest.json` はカード（flex）、`out/hoiku.json` は「生成に失敗しました」のテキスト
  - `test_scoring_error_writes_failure`: curate が ScoringError → そのプロファイルは失敗のテキスト
  - `test_send_all_single_push_in_order`: send_messages が 1 回だけ呼ばれ、引数は `[digest のメッセージ, hoiku のメッセージ]` の順
  - `test_send_all_no_files_returns_false`
  - `test_candidates_sorted_newest_and_capped`: 70 件を渡すと、キュレーションには新しい順の 60 件が渡る
  - 既存の `test_build_saves_fallback_message_before_detail_pages` を `out/digest.json` 版に直す
- [ ] Step 2: FAIL を確認する
- [ ] Step 3: 実装する。CLI は `build` / `send` / 引数なし（両方）。`window_hours` での絞り込みは published_at がない記事を残す（従来の挙動を維持）
- [ ] Step 4: 全テストの PASS を確認する
- [ ] Step 5: ローカルで `python -m src.main build` を実行し、`out/` の 2 ファイルと `site/<日付>/{digest,hoiku}/` を確認する。保育の記事に入園申込の案内が入っていないかを目で見る（LINE には送らない）
- [ ] Step 6: コミットする

### Task 6: ワークフローと README

**Files:** Modify `.github/workflows/morning_digest.yml`、`README.md`

- [ ] Step 1: build の `timeout-minutes: 12`、ジョブ `20`。公開ステップは `if: always() && hashFiles('site/**') != ''`、send は `if: always() && hashFiles('out/*.json') != ''`
- [ ] Step 2: YAML の構文を確認する（ruby の YAML.load_file）
- [ ] Step 3: README のジャンル・集め先・保育ダイジェストの節を更新してコミットする
