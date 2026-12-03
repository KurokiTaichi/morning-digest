# 🌅 Morning Digest

毎朝 LINE に「朝刊（わかりやすい AI・ビジネス）」と「保育ダイジェスト」を届ける自動配信システム

## ✨ 特徴

- **自動キュレーション** — Claude Haiku がリアルタイムで最適な記事を選別
- **配信プロファイル** — 配信の種類ごとに集め先・カテゴリ・選定基準を `src/profiles.py` で定義
- **カード型UI** — LINE フレックスメッセージで見やすく表示
- **完全自動化** — GitHub Actions で毎朝 7:00（JST）に配信
- **格安運用** — 月額コスト約 400 円前後の見込み（Claude Haiku。概要ページ生成を含む）
- **セキュリティ重視** — API キーは暗号化 + GitHub Secrets で管理

## 📋 配信内容

毎朝、2 つのメッセージを 1 回の push でまとめて配信します（LINE の通数は 1 通）。

共通: 採点時に Haiku が記事ごとに「出来事のラベル（topic）」を付け、同じ出来事を報じる記事は 1 件だけにします。

### 朝刊（`digest`）— IT の専門家でなくてもわかる内容に絞る

8 件のうち海外の記事を 3〜4 件入れます（`min_overseas` / `max_overseas`。日本が半数以上）。英語の記事も日本語でかみくだいて要約します。

| カテゴリ | 主な集め先 |
|---------|--------|
| 🤖 AI・テック（やさしめ） | The Verge AI, MIT Technology Review, WIRED, Ben's Bites, One Useful Thing, ITmedia AI+, TechnoEdge |
| 📊 PM・プロダクト | Lenny's Newsletter |
| 📚 ビジネス | TechCrunch |
| 💹 お金・投資 | （上記から該当するもの） |

### 保育ダイジェスト（`hoiku`）— 保育事業者として動向を追う

| カテゴリ | 主な集め先 |
|---------|--------|
| 🏘️ 自治体の制度 / 🏛️ 国の制度 / 📉 人口・統計 / 🏢 企業・業界 / 📎 その他 | Google ニュース（保育園・保育士と制度・こども家庭庁・少子化）、PR TIMES（Google ニュース経由）、厚生労働省 新着 |
| 🌏 海外の動向 | Google News（米国・英国・オーストラリア）、EdSurge・The 74（保育・幼児教育の記事のみ） |

- 入園申込・募集案内・説明会など毎年決まって出るお知らせは除外します（スコア 5 未満は配信しない）
- 8 件のうち海外の記事を 2〜4 件入れます（日本が半数以上）
- 解説ページの最後に「保育事業者にとっての意味」を添えます
- 該当記事がない日は「本日の保育ダイジェストは該当記事がありませんでした」、失敗した日は「⚠️ …生成に失敗しました」の 1 行が届きます

## 🚀 セットアップ

### 1. リポジトリをクローン

```bash
git clone https://github.com/KurokiTaichi/morning-digest.git
cd morning-digest
```

### 2. 環境変数を設定

```bash
cp .env.example .env
```

`.env` に以下の情報を入力：

```env
ANTHROPIC_API_KEY=sk-ant-...
LINE_CHANNEL_ACCESS_TOKEN=...
LINE_USER_ID=U...
```

### 3. 依存関係をインストール

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 4. ローカルテスト

```bash
python -m src.main
```

## 📱 LINE への配信設定

### LINE Messaging API チャネル作成

1. [LINE Developers Console](https://developers.line.biz/console/) にアクセス
2. 新規チャネルを作成（Messaging API）
3. **Channel access token** をコピー → `.env` に入力
4. **User ID** を取得 → `.env` に入力

## 🔧 GitHub Actions での自動実行

### Secrets に登録

GitHub リポジトリの **Settings → Secrets and variables** に以下を登録：

```
ANTHROPIC_API_KEY
LINE_CHANNEL_ACCESS_TOKEN
LINE_USER_ID
```

### 自動配信スケジュール

毎朝 **7:00（JST）** に自動実行

手動実行したい場合：
```bash
gh workflow run morning_digest.yml -R <owner>/<repo>
```

## 📊 配信メッセージ例

```
┌─────────────────────────────────┐
│ 🤖 AI・テクノロジー               │
│ ━━━━━━━━━━━━━━━━━━━━━━━━━━━━  │
│ New AI Model Beats GPT-4         │
│                                  │
│ OpenAI が新型AIモデルを発表。    │
│ 自動推論機能が大幅改善され、    │
│ 従来のモデルより35%高速化。    │
│ 複雑な問題解決能力も向上し...   │
│                                  │
│ 📅 2時間前                       │
│ ⭐⭐⭐⭐⭐                      │
│                                  │
│ ┌──────────────────────────┐   │
│ │    記事を読む              │   │
│ └──────────────────────────┘   │
└─────────────────────────────────┘
```

## 🛠️ アーキテクチャ

```
プロファイルごと（src/profiles.py: digest → hoiku の順。1 つの失敗は他に影響しない）
  【収集】 RSS（キーワード絞り込み・リード文つき）
  【候補】 24 時間以内・重複除去・新しい順に最大 60 件
  【採点】 Claude Haiku がプロファイルの基準でスコアとカテゴリを付ける（採点できない記事は除外）
  【選定】 min_score 以上を、カテゴリのバランスを取って最大 8 件
  【要約】 選んだ記事だけ日本語要約と評価理由
  【概要ページ】 本文取得＋要点と解説 → site/{日付}/{プロファイル}/{n}.html
  【保存】 out/{プロファイル}.json
        ↓
【公開】 Cloudflare Pages（日付ブランチ、Access で本人のみ閲覧可）
        ↓
【配信】 LINE Messaging API に 1 回の push でまとめて送信
```

## 💰 コスト試算

- **Claude API（Haiku）** — 月額 400 円前後の見込み（採点・要約・最大 16 件の概要。実額は Anthropic Console の Usage で確認）
- **LINE Messaging API** — 月額 $0（1 日 1 通、無料枠内）
- **Cloudflare Pages / Access** — 月額 $0（無料枠内）
- **GitHub Actions** — 月額 $0（公開リポジトリ）

## 📚 API キー取得方法

### ANTHROPIC_API_KEY

1. [console.anthropic.com](https://console.anthropic.com) にログイン
2. **API keys** → **Create Key**
3. トークンをコピー

### LINE_CHANNEL_ACCESS_TOKEN & LINE_USER_ID

1. [LINE Developers Console](https://developers.line.biz/console/) にログイン
2. Messaging API チャネルを選択
3. **Channel access token** をコピー
4. チャネル設定で **User ID** を確認

## 🔐 セキュリティ

- API キーは `.env`（`.gitignore` 対象）で管理
- GitHub Secrets で暗号化保管
- 本番環境（GitHub Actions）では環境変数として注入
- ローカル開発時は `~/.secrets/` で暗号化ストレージを活用可能

## 📝 設定カスタマイズ

配信の種類は `src/profiles.py` の `PROFILES` で定義します。`Profile` の主な項目:

- `sources` — 集め先（`Source(name, url, keywords=None, fetch_body=True, max_items=20)`）。Google ニュース検索は `google_news(name, query)`
- `categories` — カテゴリ（ラベル・絵文字・振り分けのヒント）
- `selection_guide` — 採点で重視すること・除外すること
- `reader_note` / `detail_note` — 誰向けに書くか / 解説ページだけに付ける指示
- `target_count`（8）、`min_score`、`window_hours`（24）、`max_candidates`（60）、`min_overseas`（海外記事の最低件数。集め先の `region` で国内／海外を区別）

プロファイルを追加すると、LINE のメッセージと概要ページのフォルダが 1 つ増えます（1 回の push は 5 メッセージまで）。

## 🐛 トラブルシューティング

### LINE にメッセージが届かない

- API キーが正しいか確認
- LINE チャネルが有効になっているか確認
- User ID が正しいか確認

### Claude API エラーが出る

- `ANTHROPIC_API_KEY` が正しく設定されているか確認
- アカウントの利用限度額を確認

## 📄 ライセンス

MIT

## 🙏 謝辞

- [Claude API](https://anthropic.com/) — AI キュレーション
- [LINE Messaging API](https://developers.line.biz/) — 配信インフラ
- [Cloudflare Pages](https://pages.cloudflare.com/) — 概要ページの配信

## 📝 概要ページ（「概要を読む」ボタン）

各カードには「記事を読む」（原文）と「概要を読む」の 2 つのボタンがあります。

- 概要ページは、配信する記事の本文を取得し、Claude Haiku が作った要点（3〜5 個）と解説（300〜500 字）を載せた静的 HTML です
- GitHub Actions で `site/` に生成し、Cloudflare Pages に日付ごとのブランチで公開します（`https://YYYY-MM-DD.morning-digest-vzptnx.pages.dev/{プロファイル}/n.html`）
- 閲覧は Cloudflare Access で本人のメールアドレスだけに制限しています（プレビューデプロイに Access ポリシーを適用）
- 必要な GitHub Secrets: `CLOUDFLARE_API_TOKEN`（Cloudflare Pages: 編集）、`CLOUDFLARE_ACCOUNT_ID`
- 実行は `python -m src.main build`（全プロファイルのページと `out/*.json` を作る）→ Pages に公開 → `python -m src.main send`（まとめて LINE 送信）の順です。引数なしなら build と send を続けて実行します
- 本文を取得できなかった記事は、タイトルとリード文から概要を作り、ページ上にその旨を表示します。概要を作れなかった記事は「記事を読む」ボタンだけになります
- テスト: `pip install -r requirements-dev.txt && python -m pytest tests`

## ⏰ 毎朝の起動（Cloudflare Worker ＋ GitHub cron の予備）

GitHub Actions の cron は数時間遅れることがあるため、起動は 2 段構えです。

- **メイン**: Cloudflare Worker `morning-digest-dispatcher`（`cloudflare/dispatcher/`）が毎朝 7:00 JST に `workflow_dispatch` を呼びます
- **予備**: GitHub の cron（7:30 JST 予約）。その日（JST）すでに main で成功した実行があれば、`guard` ジョブが本体をスキップするので二重には届きません

### Worker のデプロイ

```bash
cd cloudflare/dispatcher
npx wrangler@4.169.0 deploy
npx wrangler@4.169.0 secret put GITHUB_TOKEN   # Enter のあと、GitHub のトークンを貼り付け
node --test test/index.test.mjs                 # テスト
```

### GitHub トークンの作り直し（有効期限が切れたとき）

期限が切れると Worker からの起動が失敗し、予備の cron（遅れることがある）だけで届くようになります。

1. https://github.com/settings/personal-access-tokens/new で fine-grained トークンを作る（Repository access: `morning-digest` のみ、Permissions: Actions = Read and write）
2. `cloudflare/dispatcher` で `npx wrangler@4.169.0 secret put GITHUB_TOKEN` を実行し、新しいトークンを登録する

