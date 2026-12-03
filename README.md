# 🌅 Morning Digest

毎朝 LINE に「**朝刊**（わかりやすい AI・ビジネス）」と「**保育ダイジェスト**」を届ける自動配信システムです。各記事には、原文へのリンクと、AI が作った日本語の概要ページへのリンクが付きます。

## ✨ 特徴

- **2 種類の配信** — 朝刊と保育ダイジェストを、1 回の送信（LINE の通数は 1 日 1 通）でまとめて届ける
- **AI による選定と要約** — Claude Haiku が記事を採点し、カテゴリのバランスと国内・海外の比率を見て 8 件ずつ選ぶ。日本語の要約も作る
- **概要ページ** — 「概要を読む」で、要点と解説のページが開く。閲覧は本人だけに制限
- **時刻どおりに起動** — Cloudflare Worker が毎朝 7:00 に起動し、GitHub の cron を予備にする
- **PC 不要** — すべてクラウド（GitHub Actions・Cloudflare）で動く
- **低コスト** — Claude API だけで月 400〜500 円前後の見込み（他は無料枠）

## 📋 配信内容

採点時に Haiku が記事ごとに「出来事のラベル」を付け、同じ出来事を報じる記事は 1 件だけにします。

### 朝刊（`digest`）— IT の専門家でなくてもわかる内容

8 件のうち、海外の記事を 3〜4 件入れます（日本が半数以上）。英語の記事も日本語でかみくだいて要約します。

| カテゴリ | 主な集め先 |
|---|---|
| 🤖 AI・テック（やさしめ） | The Verge AI, MIT Technology Review, WIRED, Ben's Bites, One Useful Thing, ITmedia AI+, TechnoEdge |
| 📊 PM・プロダクト | Lenny's Newsletter |
| 📚 ビジネス | TechCrunch |
| 💹 お金・投資 | （上記から該当するもの） |

### 保育ダイジェスト（`hoiku`）— 保育事業者として業界の動向を追う

8 件のうち、海外の記事を 2〜4 件入れます。スコア 5 未満の記事は配信しません。

| カテゴリ | 主な集め先 |
|---|---|
| 🏘️ 自治体の制度 / 🏛️ 国の制度 / 📉 人口・統計 / 🏢 企業・業界 / 📎 その他 | Google ニュース（保育園・保育士と制度・こども家庭庁・少子化）、PR TIMES（Google ニュース経由）、厚生労働省 新着 |
| 🌏 海外の動向 | Google News（米国・英国・オーストラリア）、EdSurge・The 74（保育・幼児教育の記事のみ） |

- 入園申込・募集案内・説明会など、毎年決まって出るお知らせは除外します
- 解説ページの最後に「保育事業者にとっての意味」を添えます
- 該当記事がない日は「本日の保育ダイジェストは該当記事がありませんでした」、失敗した日は「⚠️ …生成に失敗しました」の 1 行が届きます（朝刊も同じ）

### LINE のカード

```
┌──────────────────────────────┐
│ 🏛️ 国の制度                   │
│ 📅 3時間前 🇯🇵                 │
│ 日本版DBSのシステム完成が大幅に │
│ 遅れ、施行時の運用に影響が出る… │
│ ★★★★ 事業者の実務に直結する   │
├──────────────────────────────┤
│  記事を読む    │  概要を読む    │
└──────────────────────────────┘
```

- **記事を読む**: 原文のページ
- **概要を読む**: 要点（3〜5 個）と解説（300〜500 字）のページ。初回は Cloudflare のログイン画面が出るので、メールに届くコードでログインする

## 🛠️ 仕組み

```
⏰ 7:00 JST  Cloudflare Worker（cloudflare/dispatcher）が GitHub の workflow_dispatch を呼ぶ
             （予備: GitHub の cron 7:30 JST。その日すでに成功していればスキップ）
        ↓
GitHub Actions（.github/workflows/morning_digest.yml）
  build: プロファイルごと（src/profiles.py: digest → hoiku。1 つの失敗は他に影響しない）
    【収集】   RSS（キーワード絞り込み・リード文つき。各 15 秒のタイムアウト）
    【候補】   24 時間以内・重複除去・新しい順に 60〜80 件
    【採点】   Haiku がスコア・カテゴリ・出来事のラベルを付ける（採点できない記事は除外）
    【選定】   min_score 以上 → 同じ出来事は 1 件 → 海外の下限・上限 → カテゴリのバランス → 8 件
    【要約】   選んだ記事だけ日本語要約と評価理由
    【概要】   本文を取得し要点と解説 → site/{日付}/{プロファイル}/{n}.html
    【保存】   out/{プロファイル}.json（開始時に「生成に失敗」を先に書いておく）
  publish: Cloudflare Pages に日付ブランチで公開（Cloudflare Access で本人のみ閲覧可）
  send:    LINE Messaging API に 1 回の push でまとめて送信（拒否されたら 1 通ずつ送り直す）
```

## 🚀 セットアップ

### 1. リポジトリとローカル環境

```bash
git clone https://github.com/KurokiTaichi/morning-digest.git
cd morning-digest
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
cp .env.example .env   # ANTHROPIC_API_KEY / LINE_CHANNEL_ACCESS_TOKEN / LINE_USER_ID を記入
```

### 2. GitHub Secrets

リポジトリの **Settings → Secrets and variables → Actions** に登録します。

| 名前 | 内容 |
|---|---|
| `ANTHROPIC_API_KEY` | [console.anthropic.com](https://console.anthropic.com) の **API keys** で作成 |
| `LINE_CHANNEL_ACCESS_TOKEN` | [LINE Developers Console](https://developers.line.biz/console/) の Messaging API チャネルで発行 |
| `LINE_USER_ID` | 同チャネルの設定画面で確認 |
| `CLOUDFLARE_API_TOKEN` | Cloudflare の API トークン（権限: Cloudflare Pages の編集） |
| `CLOUDFLARE_ACCOUNT_ID` | Cloudflare ダッシュボードの「Workers & Pages」に表示される Account ID |

`gh secret set 名前` を実行し、**Enter を押したあとに値を貼り付けます**（値をコマンドの後ろに付けない）。

### 3. Cloudflare（概要ページと閲覧制限）

1. Pages プロジェクト `morning-digest-vzptnx` を作成する（ダッシュボードの「Continue to Pages」→「Drag and drop your files」）
2. プロジェクトの **Settings → General → Preview access** で「**Restrict previews**」を押し、プレビュー（毎日の概要ページ）を本人だけに制限する

### 4. Cloudflare Worker（毎朝の起動）

```bash
cd cloudflare/dispatcher
npx wrangler@4.169.0 deploy
npx wrangler@4.169.0 secret put GITHUB_TOKEN --name morning-digest-dispatcher   # Enter のあと、GitHub のトークンを貼り付け
```

GitHub のトークンは https://github.com/settings/personal-access-tokens/new で作ります（fine-grained。Repository access: `morning-digest` のみ、Permissions: **Actions = Read and write**、有効期限は最長 1 年）。

## 🧪 動作確認とテスト

```bash
python -m src.main build     # 記事を集めて out/ と site/ を作る（LINE には送らない。Claude API は使う）
python -m src.main send      # out/*.json を LINE に送る
python -m pytest tests       # Python のテスト
node --test cloudflare/dispatcher/test/index.test.mjs   # Worker のテスト
```

引数なしの `python -m src.main` は build と send を続けて実行するので、**LINE に届きます**。

GitHub Actions を手動で動かす場合（LINE に届きます）:

```bash
gh workflow run morning_digest.yml --ref main
```

## 📝 設定のカスタマイズ

配信の種類は `src/profiles.py` の `PROFILES` で定義します。集め先や選び方の変更は、ほぼこのファイルだけで済みます。

- `sources` — 集め先。`Source(name, url, keywords=None, fetch_body=True, max_items=20, region="jp")`。Google ニュース検索は `google_news(name, query, edition="JP" | "US" | "GB" | "AU")`
- `categories` — カテゴリ（ラベル・絵文字・振り分けのヒント）
- `selection_guide` — 採点で重視すること・除外すること
- `reader_note` / `detail_note` — 誰向けに書くか / 解説ページだけに付ける指示
- `target_count`（8）、`min_score`、`window_hours`（24）、`max_candidates`
- `min_overseas` / `max_overseas` — 海外の記事の下限・上限（集め先の `region` で国内・海外を区別）

プロファイルを追加すると、LINE のメッセージと概要ページのフォルダが 1 つずつ増えます（1 回の push は 5 メッセージまで）。

## 💰 コスト

| サービス | 月額 |
|---|---|
| Claude API（Haiku） | 400〜500 円前後の見込み（採点・要約・最大 16 件の概要）。実額は Anthropic Console の **Usage / Cost** で確認 |
| LINE Messaging API | 無料（1 日 1 通） |
| Cloudflare Pages / Access / Workers | 無料枠内 |
| GitHub Actions | 無料（公開リポジトリ） |

## 🔐 セキュリティ

- API キー類は `.env`（`.gitignore` 対象）と GitHub Secrets / Cloudflare の secret で管理する
- 概要ページは Cloudflare Access で本人のメールアドレスだけが閲覧できる（`noindex` 付き）
- 原文の本文取得は http(s) のみ。内部ネットワークのアドレスへの接続はリダイレクト先や接続直後も含めて拒否し、読み込みは 3MB までに制限する
- ワークフローの権限は `contents: read` と `actions: read` だけ
- Worker の GitHub トークンは、このリポジトリの Actions の読み書きだけに絞る。Worker は HTTP の入口を持たない

## 🐛 トラブルシューティング

| 症状 | 確認すること |
|---|---|
| 何日も届かない | `gh workflow list --all` で `disabled_inactivity` になっていないか。公開リポジトリは 60 日コミットがないと cron が止まる → `gh workflow enable morning_digest.yml` |
| 7 時台に届かず、昼や夜に届く | Worker からの起動が失敗し、予備の GitHub cron（遅れることがある）で届いている。GitHub トークンの期限切れを疑い、作り直して `secret put` し直す（Cloudflare ダッシュボードの Worker のログでも確認できる） |
| 「概要を読む」が開けない | 公開直後の数十秒〜数分は反映待ちで 404 になることがある。ログイン画面が出たら、Cloudflare に登録したメールアドレスでログインする |
| 「⚠️ …生成に失敗しました」が届く | GitHub Actions の実行ログを確認する（RSS の取得や Claude API のエラーなど） |
| LINE に届かない | `LINE_CHANNEL_ACCESS_TOKEN` / `LINE_USER_ID` が正しいか、チャネルが有効か |
| Claude API のエラー | `ANTHROPIC_API_KEY` と、Console のクレジット残高・利用上限 |

## 📄 ライセンス

MIT

## 🙏 謝辞

- [Claude API](https://anthropic.com/) — 記事の採点・要約・概要
- [LINE Messaging API](https://developers.line.biz/) — 配信
- [Cloudflare Pages / Access / Workers](https://www.cloudflare.com/) — 概要ページ・閲覧制限・毎朝の起動
