# 「概要を読む」ページ 実装計画

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** LINE の各カードに「概要を読む」ボタンを足し、GitHub Pages に置いた日本語の詳しい概要ページへ飛べるようにする。

**Architecture:** 配信する 8 件を先に選ぶ → 本文を取得 → Haiku で要点と解説を生成 → `site/` に静的 HTML を出力 → gh-pages へ公開 → LINE 送信。`main.py` は `build` と `send` の 2 段階に分ける。

**Tech Stack:** Python 3.12（CI）、anthropic、requests、beautifulsoup4、pytest、GitHub Actions、peaceiris/actions-gh-pages@v4

**Spec:** `docs/superpowers/specs/2026-11-28-summary-page-design.md`

## Global Constraints
- ページの URL: `https://kurokitaichi.github.io/morning-digest/YYYY-MM-DD/{n}.html`（n は 1 始まり、日付は **JST**）
- 要点は 3〜5 個、解説は 300〜500 字。モデルは既存の `claude-haiku-4-5-20251001`
- 本文が取れなかった記事のページに表示する文: `本文を取得できなかったため、タイトルとリード文から作った概要です`
- 概要まわりのどこで失敗しても例外を外に出さない。その記事はボタンを「記事を読む」1 つだけにして、LINE 送信は必ず続ける
- コードのコメントは日本語で書く

## Review Focus
1. PDF・画像・巨大なページ・タイムアウト → `fetch_body` は `None` を返す（Task 1 でテスト）
2. Haiku が ```json で囲んだ JSON や壊れた JSON を返す → 囲みは外して読み、壊れていたらその記事の概要を作らない（Task 2 でテスト）
3. タイトルや要約に `<script>` などが入っている → HTML エスケープする。`javascript:` で始まる URL はリンクにしない（Task 3 でテスト）
4. 実行は UTC 22:00 なので、UTC の日付を使うと 1 日ずれる → JST の日付を使う（Task 3 でテスト）
5. Pages への公開が失敗した → それでも LINE は送る（Task 5 のワークフロー条件で担保）

---

### Task 1: Article の項目追加と本文取得

**Files:**
- Modify: `src/collectors/base.py`（Article に項目を追加）
- Create: `src/fetcher.py`、`tests/test_fetcher.py`、`requirements-dev.txt`（`pytest>=8`）
- Modify: `requirements.txt`（`beautifulsoup4>=4.12` を追加）

**Interfaces:**
- Produces: `Article.detail_points: list[str] = field(default_factory=list)`、`Article.detail_explanation: Optional[str] = None`、`Article.detail_from_body: bool = False`
- Produces: `fetch_body(url: str, timeout: int = 10, max_chars: int = 8000) -> Optional[str]`

- [ ] **Step 1: 失敗するテストを書く**（`requests.get` は monkeypatch でモックする）
  - `test_extracts_paragraph_text`: `<html><body><nav>menu</nav><article><p>Hello world</p></article><script>x</script></body></html>` から取った結果に `"Hello world"` が含まれ、`"menu"` と `"x"` は含まれない
  - `test_non_html_returns_none`: `Content-Type: application/pdf` なら `None`
  - `test_request_error_returns_none`: `requests.RequestException` が出たら `None`
  - `test_truncates_to_max_chars`: `max_chars=50` で `len(result) <= 50`
  - `test_too_short_returns_none`: 抽出結果が 200 字未満なら `None`（本文が取れていないとみなす）
- [ ] **Step 2:** `venv/bin/python -m pytest tests/test_fetcher.py -v` を実行し、FAIL することを確認
- [ ] **Step 3:** 実装する。User-Agent は一般的なブラウザ風の文字列にする。`script/style/nav/header/footer/aside` を除去し、`<article>` があればその中、なければ `<body>` の `<p>` の文字を連結する
- [ ] **Step 4:** テストを実行し、PASS することを確認
- [ ] **Step 5:** コミット `feat: 記事本文の取得処理を追加`

### Task 2: 詳しい概要の生成

**Files:**
- Modify: `src/curator.py`
- Create: `tests/test_curator_details.py`

**Interfaces:**
- Consumes: `fetch_body`、Task 1 の Article 項目
- Produces: `ArticleCurator.generate_details(articles: list[Article]) -> list[Article]`（記事ごとに Haiku を 1 回呼び、`detail_*` を埋める）。パース部分は `parse_detail_response(text: str) -> Optional[tuple[list[str], str]]` として、モジュール直下の関数で切り出す

- [ ] **Step 1: 失敗するテストを書く**
  - `test_parse_plain_json`: `'{"points":["a","b","c"],"explanation":"説明"}'` → `(["a","b","c"], "説明")`
  - `test_parse_fenced_json`: 同じ内容を ```json で囲んでも同じ結果になる
  - `test_parse_broken_returns_none`: `'not json'` → `None`
  - `test_parse_empty_points_returns_none`: `points` が空なら `None`
  - `test_generate_details_marks_from_body`: `fetch_body` と `client.messages.create` をモックする。本文ありの記事は `detail_from_body is True`、本文 `None` の記事は `False`、API が例外を出した記事は `detail_explanation is None` で、例外は外に出ない
- [ ] **Step 2:** テストを実行し、FAIL することを確認
- [ ] **Step 3:** 実装する。プロンプトの材料は本文があれば本文、なければ `title` と `summary`（RSS のリード文）。出力は JSON のみ（`points` 3〜5 個、`explanation` 300〜500 字の日本語）を指示する。`max_tokens=1500`
- [ ] **Step 4:** テストを実行し、PASS することを確認
- [ ] **Step 5:** コミット `feat: 記事ごとの詳しい概要生成を追加`

### Task 3: 概要ページの生成

**Files:**
- Create: `src/page_builder.py`、`tests/test_page_builder.py`
- Modify: `src/config.py`（`PAGES_BASE_URL = "https://kurokitaichi.github.io/morning-digest"` を追加）

**Interfaces:**
- Consumes: Article（`detail_*`、`curator_summary`、`curator_reason`、`curator_score`、`genre`、`published_at`、`url`、`title`）
- Produces: `jst_date_str(now: Optional[datetime] = None) -> str`（`"YYYY-MM-DD"`）、`render_page(article: Article) -> str`、`build_pages(articles: list[Article], date_str: str, out_dir: str = "site") -> dict[int, str]`（戻り値は「articles のインデックス → 公開 URL」。`detail_explanation` が `None` の記事は含めない）

- [ ] **Step 1: 失敗するテストを書く**
  - `test_jst_date_rolls_over`: `datetime(2026,11,28,22,0,tzinfo=UTC)` → `"2026-11-29"`
  - `test_render_escapes_html`: `curator_summary="<script>alert(1)</script>"` の結果に `<script>alert` が含まれず、`&lt;script&gt;` が含まれる
  - `test_render_rejects_js_url`: `url="javascript:alert(1)"` のとき、結果に `href="javascript:` が含まれない
  - `test_render_fallback_notice`: `detail_from_body=False` なら Global Constraints の表示文が含まれ、`True` なら含まれない
  - `test_build_pages_writes_files_and_skips_missing`: 2 件のうち 1 件だけ概要があるとき、`tmp_path/2026-11-29/1.html` が存在し、戻り値は `{0: f"{PAGES_BASE_URL}/2026-11-29/1.html"}`
- [ ] **Step 2:** テストを実行し、FAIL することを確認
- [ ] **Step 3:** 実装する。テンプレートは `html.escape` を使った f-string（新しい依存は増やさない）。`<meta name="viewport">` を付けたスマホ向け 1 カラムで、ジャンル・日付・見出し・要点・解説・評価理由・「原文を読む」ボタン（http(s) の URL のときだけ表示）を並べる。`<meta name="robots" content="noindex">` も付ける
- [ ] **Step 4:** テストを実行し、PASS することを確認
- [ ] **Step 5:** コミット `feat: 概要ページの HTML 生成を追加`

### Task 4: ボタン 2 つ化と main の 2 段階化

**Files:**
- Modify: `src/formatter.py`、`src/main.py`
- Create: `tests/test_formatter.py`

**Interfaces:**
- Consumes: `generate_details`、`build_pages`、`jst_date_str`
- Produces: `MessageFormatter.select_articles(articles) -> list[Article]`（今の「スコア順に並べてジャンルを偏らせずに選ぶ」処理を外に出したもの）、`MessageFormatter.format_line_message(articles, page_urls: Optional[dict[int, str]] = None) -> dict`（選定済みの記事を受け取り、中では選定しない）
- Produces: CLI `python -m src.main build`（`site/` と `out/message.json` を書く）、`python -m src.main send`（`out/message.json` を送る）、引数なし（build と send を続けて実行。ローカル確認用）

- [ ] **Step 1: 失敗するテストを書く**
  - `test_footer_has_two_buttons_when_page_exists`: `page_urls={0: "https://x/1.html"}` のとき、1 枚目のカードの footer の `contents` が 2 個で、ラベルが `["記事を読む", "概要を読む"]`、2 個目の uri が `"https://x/1.html"`
  - `test_footer_single_button_without_page`: `page_urls` に入っていない記事は「記事を読む」1 個だけ
  - `test_format_does_not_reselect`: 10 件渡すと、カードも 10 枚になる
- [ ] **Step 2:** テストを実行し、FAIL することを確認
- [ ] **Step 3:** 実装する。footer は `layout: "horizontal"` にする。main の build では「キュレーション → `select_articles` → `generate_details` → `build_pages(…, jst_date_str())` → `format_line_message(selected, page_urls)` → JSON 保存」の順に処理する。`generate_details` から `build_pages` までは try で囲み、失敗したら `page_urls = {}` にして続行する
- [ ] **Step 4:** `venv/bin/python -m pytest -v` で全テストが PASS することを確認
- [ ] **Step 5:** ローカルで `venv/bin/python -m src.main build` を実行し、`site/<日付>/1.html` をブラウザで開いて見た目を確認する（LINE には送らない）
- [ ] **Step 6:** `.gitignore` に `site/` と `out/` を追加してコミット `feat: 概要を読むボタンと build/send の2段階実行を追加`

### Task 5: ワークフローと Pages の設定

**Files:**
- Modify: `.github/workflows/morning_digest.yml`、`README.md`（概要ページの節を追加）

- [ ] **Step 1:** ワークフローを修正する。`permissions: contents: write` を追加し、手順を `build`（id: build）→ `peaceiris/actions-gh-pages@v4`（`publish_dir: ./site`、`keep_files: true`、`continue-on-error: true`）→ `send`（`if: always() && steps.build.outcome == 'success'`）の順に並べる
- [ ] **Step 2:** `feature/summary-page` ブランチで push し、ユーザーの了承を得てから `gh workflow run morning_digest.yml --ref feature/summary-page` で手動実行する（実際に LINE に届く）
- [ ] **Step 3:** `gh api -X POST repos/KurokiTaichi/morning-digest/pages -f 'source[branch]=gh-pages' -f 'source[path]=/'` で Pages を有効にし、`curl -sI` でページの URL が 200 を返すことを確認
- [ ] **Step 4:** LINE で 2 つのボタンが表示され、「概要を読む」でページが開くことをユーザーに確認してもらう
- [ ] **Step 5:** PR を作成する（テストは実行済み、PR 作成後に URL を表示）

---

### Task 6: 公開先を Cloudflare Pages に変更（spec の追記を参照）

**Files:** `src/config.py`、`src/page_builder.py`、`tests/test_page_builder.py`、`.github/workflows/morning_digest.yml`、`README.md`

**Interfaces:**
- Produces: `page_url(date_str: str, n: int) -> str`（`src/config.py`）。`https://{date_str}.{PAGES_PROJECT}.pages.dev/{n}.html` を返す。`PAGES_PROJECT = "morning-digest-vzptnx"`
- `build_pages` は `page_url` を使う（出力先は `site/{date}/{n}.html` のまま）

- [ ] **Step 1:** `test_build_pages_writes_files_and_skips_missing` の期待値を `{0: "https://2026-11-29.morning-digest-vzptnx.pages.dev/1.html"}` に変えて FAIL を確認
- [ ] **Step 2:** `page_url` を実装し、`PAGES_BASE_URL` を削除して PASS を確認
- [ ] **Step 3:** ワークフローを修正する。`permissions: contents: read`、`actions/checkout` に `persist-credentials: false` を付け、peaceiris を削除する。代わりに `npx wrangler@<固定版> pages project create … || true` と `pages deploy site/<日付> --branch=<日付>` を実行する（`continue-on-error: true`）
- [ ] **Step 4:** README を修正してコミット
