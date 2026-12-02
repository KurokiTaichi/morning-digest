# 配信プロファイル化（AI をわかりやすく ＋ 保育ダイジェスト追加）設計書（2026-12-02）

前提: `feature/summary-page`（PR #1: 概要ページ＋Cloudflare Pages 公開）の上に積む。ブランチは `feature/digest-profiles`。

## 1. 目的（ユーザーの言葉から）
1. **AI・IT 配信をわかりやすくしたい**: 今は高度な技術の話が中心で、正直よく理解できていない。日本語だけに絞る必要はない。わかりやすいメディアにしたい
2. **保育の配信を別に追加したい**: ユーザーは保育の仕事・事業に関わっていて、業界の動向を追いたい
   - 中心は 4 つ: 保育園の制度／人口の話／保育関連の国の制度／保育関連企業の新情報・プレスリリース
   - 保育というドメインに関係するなら、それ以外の話題も歓迎
   - **いらない**: 「〇〇市の入園申し込みのご案内」のように、毎年決まって出るお知らせ（入園申込・募集案内・説明会など）
   - **あってよい**: 自治体単位の新しい制度変更

## 2. ゴール／非ゴール／やってはいけないこと
- ゴール
  - 配信の種類（プロファイル）を設定で定義できるようにし、「朝刊（AI・ビジネス）」「保育」の 2 つを毎朝届ける
  - 各記事の「概要を読む」（PR #1 の仕組み）を保育にも使う
- 非ゴール
  - 既読管理や重複配信の防止（日をまたいだ状態保存）
  - 配信時刻を分けること（2 通は同じ実行で送る）
  - LINE 以外の通知先
  - 自動停止の対策
- やってはいけないこと
  - 片方のプロファイルの失敗（収集ゼロ・API エラー・時間切れ）で、もう片方が届かなくなる
  - 保育の配信が自治体の定例のお知らせで埋まる
  - AI 配信が再び開発者向けの専門的な記事ばかりになる

## 3. 方式の検討（ユーザーは A を選択）
| 案 | 内容 | 判断 |
|---|---|---|
| **A. プロファイル化（採用）** | 集め先・カテゴリ・選定基準・件数・要約の視点をプロファイルとして定義し、収集→キュレーション→概要ページ→公開→送信の共通処理に流す | 概要ページや SSRF 対策をそのまま再利用できる。直すのも 1 か所で済む。3 つ目の配信の追加も容易 |
| B. リポジトリを複製 | 保育用に別リポジトリを作る | コードが二重になり、修正も Cloudflare の設定も二重になる |
| C. 朝刊に保育ジャンルを足す | 1 通の中に混ぜる | 「別稼働」の要望を満たさない |

## 4. 設計

### 4.1 プロファイル定義 `src/profiles.py`（新規）
`@dataclass Profile` の項目:
- `key: str`: URL やファイル名に使う英小文字。`"digest"`、`"hoiku"`
- `title: str`: LINE の altText とヘッダーに使う表示名。「朝刊」「保育ダイジェスト」
- `sources: list[Source]`: 後述の 4.2
- `categories: dict[str, Category]`: `Category(label, emoji, description)`。description は振り分けのヒントとして Haiku に渡す
- `selection_guide: str`: スコアリングで重視すること・除外することを書いた自然文。プロンプトにそのまま埋め込む
- `reader_note: str`: 誰向けに書くか（要約・解説の口調と視点）
- `target_count: int`: 最大件数。両方とも 8
- `min_score: int`: これ未満のスコアは配信しない。朝刊 0、保育 5
- `window_hours: int`: 何時間以内の記事を対象にするか。両方とも 24

`PROFILES: list[Profile]` に 2 つを定義する。

**朝刊（`digest`）**: カテゴリは今の 4 つ（ai_tech / pm_product / business / finance）を維持する。ただし ai_tech のラベルを「AI・テクノロジー」から「AI・テック（やさしめ）」のような、わかりやすさが伝わる表現に変えてもよい（実装者の裁量）。
- `selection_guide` の要点
  - 専門知識がない社会人でも理解できるか
  - 生活・仕事・社会への影響が具体的か
  - 論文、ベンチマーク、実装の細部、開発者向けツールのリリースノートはスコアを下げる
- `reader_note`: 「IT の専門家ではない社会人に、専門用語を使わずに説明する」

**保育（`hoiku`）**: カテゴリは 5 つ。
- `local_policy`: 🏘️ 自治体の制度
- `national_policy`: 🏛️ 国の制度
- `population`: 📉 人口・統計
- `industry`: 🏢 企業・業界
- `other`: 📎 その他保育関連

`selection_guide` の要点（ユーザーの目的＝事業者として動向を追う、に合わせる）:
- **優先する**
  - 公定価格・補助金・処遇改善加算などのお金
  - 配置基準・こども誰でも通園制度・認可や監査などの規制や基準の変更
  - 出生数・待機児童・定員割れ・統廃合などの需要の変化
  - 新規参入・M&A・新サービス・人材確保などの業界の動き
  - 他の地域の参考になる、自治体の新しい独自制度
- **除外する（スコア 0〜2）**
  - 入園申込・入所案内・募集要項・説明会・見学会など、毎年決まって出るお知らせ
  - 個別の園の行事・イベント
  - 保育と関係ない記事

`reader_note`: 「保育事業に関わる人向け。解説の最後に『保育事業者にとっての意味』を 1〜2 文で添える」

### 4.2 集め先 `Source`
`@dataclass Source` の項目:
- `name: str`
- `url: str`
- `keywords: list[str] | None = None`: 指定があれば、タイトルかリード文にいずれかを含む記事だけを残す
- `fetch_body: bool = True`: False なら本文を取りにいかない
- `max_items: int = 20`

朝刊の集め先:
- 次の 9 つ（2026-12-02 に取得できることを確認済み）
  - The Verge AI `https://www.theverge.com/rss/ai-artificial-intelligence/index.xml`
  - MIT Technology Review AI `https://www.technologyreview.com/topic/artificial-intelligence/feed`
  - WIRED AI `https://www.wired.com/feed/tag/ai/latest/rss`
  - Ben's Bites `https://www.bensbites.com/feed`
  - One Useful Thing `https://www.oneusefulthing.org/feed`
  - ITmedia AI+ `https://rss.itmedia.co.jp/rss/2.0/aiplus.xml`
  - TechnoEdge `https://www.techno-edge.net/rss20/index.rdf`
  - TechCrunch（ビジネス・スタートアップ枠として維持）
  - Lenny's Newsletter（PM 枠として維持）
- **Hacker News と AI Weekly は外す**（開発者向けで専門的すぎるため）
- GIGAZINE は総合ニュースで雑多なので入れない

保育の集め先:
- Google ニュース検索 RSS（`fetch_body=False`）を 4 本。クエリは `when:1d` 付きで、`https://news.google.com/rss/search?q=<クエリ>&hl=ja&gl=JP&ceid=JP:ja`
  1. `保育園 OR 保育所 OR 認定こども園 OR 待機児童`
  2. `保育士 OR 保育 処遇改善 OR 公定価格 OR 配置基準`
  3. `こども家庭庁 保育 OR こども誰でも通園制度`
  4. `出生数 OR 少子化 保育`
- PR TIMES 全体 `https://prtimes.jp/index.rdf`（`keywords`: 保育, 保育園, 保育所, こども園, 幼稚園, 学童, 待機児童, ベビーシッター, 子育て支援, 託児）
- 厚生労働省 新着 `https://www.mhlw.go.jp/stf/news.rdf`（`keywords`: 保育, 子ども, こども, 児童, 少子, 出生）
- こども家庭庁: 公式 RSS が見つからないので、Google ニュースのクエリ 3 で代替する

### 4.3 収集の変更 `src/collectors/rss_reader.py`
- `RSSReader(sources: list[Source])` に変更する（今は dict）
- リード文 `entry.summary`（または `description`）を、HTML タグを除去して最大 300 字で `Article.summary` に入れる。今は取り込んでいない
- 公開日時は `published_parsed` がなければ `updated_parsed` を使う（PR TIMES の RDF は `dc:date`）
- `keywords` の絞り込みはここで行う
- `Article` に `fetch_body: bool = True` を追加し、Source の値を写す
- Google ニュースのタイトル末尾の「 - 媒体名」はそのまま残す（媒体名がわかるため）
- `HackerNewsCollector` は朝刊では使わなくなる。ファイルは残してよい（実装者の裁量）

### 4.4 キュレーション `src/curator.py`
- `ArticleCurator(profile: Profile)` とする
- スコアリングのプロンプトは次のように変える
  - ジャンル一覧を `profile.categories` から組み立てる（今は `"ai_tech|pm_product|business|finance"` が決め打ち）
  - `profile.selection_guide` を埋め込む
  - タイトルに加えてリード文（最大 150 字）も渡す
- 日本語要約（100 字）と評価理由（40 字）、詳細概要（要点＋解説）のプロンプトに `profile.reader_note` を入れる
- `generate_details` は `article.fetch_body` が False なら本文を取りにいかない。その場合は `detail_from_body=False` とし、タイトル＋リード文から作る（今のフォールバックと同じ）

### 4.5 選定と整形 `src/formatter.py`
- `MessageFormatter(profile)` とする
- `select_articles` は `min_score` 未満を除き、`profile.categories` の順でジャンルのバランスを取りつつ `target_count` 件まで選ぶ
- 0 件のときは「本日の〇〇は該当記事がありませんでした」というテキストメッセージにする
- カードのジャンル表示（絵文字・ラベル）は `profile.categories` から取る
- altText とヘッダーは `profile.title` を使う
- **ついでに直す**: ヘッダーの日付を JST にする（PR #1 で既知の課題として残した「前日の日付が出る」不具合）。`page_builder.jst_date_str` と同じ考え方で行う

### 4.6 概要ページと URL
- 出力先: `site/{date}/{profile.key}/{n}.html`
- URL: `https://{date}.morning-digest-vzptnx.pages.dev/{profile.key}/{n}.html`
  - `config.page_url(date_str, profile_key, n)` にシグネチャを変える
- ページ上のジャンル表示も `profile.categories` から取る
- Cloudflare への公開は今と同じく `site/{date}` を日付ブランチに 1 回で上げる（中にプロファイルごとのフォルダがある）

### 4.7 実行の流れ `src/main.py`
- `build`
  1. プロファイルごとに「収集 → 24 時間で絞る → 重複除去 → キュレーション → 選定 → 概要なしのメッセージを保存 → 概要生成・ページ生成 → リンク付きで保存し直す」を行う
  2. 保存先は `out/{profile.key}.json`
  3. **1 つのプロファイルの例外は捕まえてログに出し、次のプロファイルへ進む**
- `send`
  1. `out/*.json` を `PROFILES` の順に読み、**1 回の push リクエスト**で最大 5 メッセージをまとめて送る
  2. LINE の通数カウントは 1 リクエスト＝1 通なので、月の無料枠（200 通）を消費しにくい
  3. ファイルが 1 つもなければ失敗扱いにする
- 引数なし: build のあと send（ローカル確認用）
- 概要生成の時間予算: プロファイルごとに 150 秒

### 4.8 ワークフロー
- build ステップの `timeout-minutes` を 8 から 12 に、ジョブ全体を 15 から 20 分にする
- send の条件を `hashFiles('out/*.json') != ''` にする
- それ以外は PR #1 のまま

### 4.9 費用（見込み）
- 概要生成が 1 日 8 件から最大 16 件になる
- 費用を抑えるため、本文の上限 `max_chars` を 8000 字から 5000 字に下げる
- 合計の見込みは月 400 円前後（今回の追加分を含む）。実額は Anthropic Console の Usage で確認する

## 4.10 失敗時の扱い（設計確認で決めた実装者判断）
- **プロファイルが失敗・0 件のとき**: 何も届かないと理由がわからない。そこで、同じ push の中に 1 行のテキストを入れて送る（通数は増えない）。
  - 例外のとき: build が `out/{key}.json` に「⚠️ 本日の保育ダイジェストは生成に失敗しました」というテキストメッセージを保存する。
  - 0 件のとき: 「本日の保育ダイジェストは該当記事がありませんでした」を保存する。
  - 今の `LineSender.send_notification` による別の push（収集 0 件・致命的エラー）はやめて、この仕組みに統合する。
  - send が「失敗」とするのは、`out/*.json` が 1 つもないときだけ。
- **採点が失敗したとき**: 今は全記事をスコア 5 にしているが、これをやめる。採点できなかった記事は `curator_score=None` のままにし、選定から外す。
  - 採点の呼び出し自体が失敗した場合: そのプロファイルは上の「生成に失敗」メッセージになる。
  - 朝刊でも同じ扱いにする。全部をスコア 5 で通すと、意味のない朝刊になるため。
- **キュレーションに渡す件数**:
  - 集め先ごとに `max_items`（keywords で絞り込んだ後に適用）で切る。
  - プロファイル全体では新しい順に並べ、`max_candidates` 件で切る（Profile に追加。両方とも 60）。
  - これで、後ろに並んだ集め先がいつも落ちる問題を防ぐ。Google ニュースは 4 本とも `max_items=10` にする。
  - 採点の `max_tokens` は件数に比例させる（1 件あたり 40 トークン目安、最低 1000）。
  - 採点の入力はタイトル＋リード文 150 字なので、60 件でも費用の増加は月数十円にとどまる。
- **公開ステップの条件**: `if: always() && hashFiles('site/**') != ''` にする。build が後半（保育）で時間切れになっても、先に作れた朝刊の概要ページは公開する。

## 5. 実装者の裁量
- プロンプトの細かい文面、カテゴリのラベルの言い回し、HTML の見た目
- `HackerNewsCollector` を消すか残すか
- `config.py` に残す既存の定数（`GENRES`、`RSS_FEEDS`、`TARGET_ARTICLE_COUNT`）の整理のしかた
