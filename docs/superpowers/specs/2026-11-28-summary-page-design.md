# 「概要を読む」ページ 設計メモ（2026-11-28）

## 目的
LINE のカードには 100 字の要約しか載らない。原文（多くは英語）を開く前に、日本語で中身をもう少し詳しく確認したい。

## ゴール / 非ゴール
- ゴール: 各カードのボタンを「記事を読む」（原文。今の仕様のまま）と「概要を読む」（自作の概要ページ）の 2 つにする
- 非ゴール: 自動停止の対策（今回はやらない）、LINE の Webhook や返信機能、過去記事の一覧や検索
- やってはいけないこと: 概要ページの生成に失敗したせいで朝刊そのものが届かなくなること

## 方式の検討（GitHub Pages に決定済み）
| 方式 | 判断 |
|---|---|
| **GitHub Pages**（採用） | 無料でサーバー不要。Actions の中だけで完結する |
| Claude のアーティファクト | Actions から自動生成できず、非公開なので LINE のブラウザで開けない |
| LINE のボタンで概要をトーク返信 | Webhook を受けるサーバーが別に必要 |

## 設計
1. **記事の選定を前倒しする**: 今は `formatter._select_balanced_articles` の中で 8 件に絞っている。これを `main.py` 側で先に行い、詳しい概要は配信する 8 件の分だけ作る
2. **本文の取得** `src/fetcher.py`（新規）: `requests` で HTML を取得し、本文テキストを抜き出す（`beautifulsoup4` を追加）。取得に失敗したら RSS の summary、それもなければタイトルだけを材料にする
3. **詳しい概要の生成**（`curator.py` に追加）: Haiku に 1 記事 1 回、JSON で `points`（要点 3〜5 個）と `explanation`（解説 300〜500 字）を返させる。本文が取れなかった記事はページ上に「本文を取得できなかったため、タイトルとリード文から作った概要です」と表示する
4. **ページの生成** `src/page_builder.py`（新規）: `site/YYYY-MM-DD/{n}.html` を作る。スマホ向けの 1 カラムで、内容はジャンル・日付・日本語見出し（今の 100 字要約）・要点・解説・評価理由・「原文を読む」ボタン
5. **公開**: ワークフローで `peaceiris/actions-gh-pages` を使い `gh-pages` ブランチに push する（`keep_files: true` で過去の日付も残す）。URL は `https://kurokitaichi.github.io/morning-digest/YYYY-MM-DD/n.html`
6. **送る順番**: ページを公開してから LINE を送る。`main.py` を「ページと LINE メッセージの JSON を作る」段階と「送る」段階に分け、ワークフローでは「生成 → Pages に公開 → LINE 送信」の順に実行する
7. **ボタン**: `footer` を横並びのボタン 2 つにする。ページ生成に失敗した記事は「記事を読む」だけにする

## 初回だけ必要な作業（GitHub 側の設定）
- 初回の実行で `gh-pages` ブランチができたら、リポジトリ設定で Pages の公開元を `gh-pages` にする（`gh api` で実行）
- ワークフローに `permissions: contents: write` を追加する

## 実装する人の裁量
- 本文抽出の細かいやり方、ページのデザイン、プロンプトの文面

## 変更（2026-11-28 追記）: 公開先を Cloudflare Pages ＋ Access に変更
- 理由: GitHub Pages ではページも `gh-pages` ブランチも誰でも見られる。自分の関心傾向や、他人の記事の詳しい要約が公開されるのを避けたい
- 公開先: Cloudflare Pages（Direct Upload）。プロジェクト名は推測されにくい `morning-digest-vzptnx`
- 日付ごとにブランチを分けて公開する（`--branch=YYYY-MM-DD`）。URL は `https://YYYY-MM-DD.morning-digest-vzptnx.pages.dev/{n}.html`。過去の日付の分もそれぞれ残る
- 閲覧制限: Pages の「プレビューデプロイに Access ポリシーを適用」を有効にし、ユーザーのメールアドレスだけを許可する
- GitHub 側: `gh-pages` ブランチと `contents: write` は不要になる。Secrets に `CLOUDFLARE_API_TOKEN` と `CLOUDFLARE_ACCOUNT_ID` を追加する
- 費用: Pages と Access はどちらも無料枠で使う（Access は 50 人未満なら無料）
