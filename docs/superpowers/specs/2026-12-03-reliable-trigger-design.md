# 毎朝の配信時刻を安定させる（Cloudflare から起動＋GitHub cron を予備）設計メモ（2026-12-03）

## 目的
GitHub Actions の cron（schedule）は、予定の 7:00 JST から 5〜19 時間遅れるようになった（11/29〜12/02 の実績）。朝 7 時台に確実に届けたい。

## 方式（ユーザーが A＋C を選択）
| 案 | 判断 |
|---|---|
| **A. Cloudflare Workers の Cron Trigger から毎朝 GitHub の workflow_dispatch を呼ぶ** | 採用。Workers の定時実行はほぼ正確で、workflow_dispatch はすぐ始まる。無料枠内 |
| B. cron を半端な時刻にずらすだけ | 改善は不確実なので、単独では使わない |
| **C. GitHub の cron を予備として残す** | 採用。Cloudflare が失敗した日も遅れて届く。二重送信は防ぐ |

## 設計
1. **Cloudflare Worker** `cloudflare/dispatcher/`（新規）
   - Cron Trigger `0 22 * * *`（UTC = 7:00 JST）で起動し、`POST /repos/KurokiTaichi/morning-digest/actions/workflows/morning_digest.yml/dispatches`（`{"ref":"main"}`）を呼ぶ
   - GitHub トークンは Worker の secret `GITHUB_TOKEN` に置く。トークンは fine-grained で、対象はこのリポジトリだけ、権限は Actions: Read and write だけ
   - HTTP で外から呼べる入口は作らない（`fetch` には 404 を返す）
   - 失敗したら例外を投げて Cloudflare のログに残す
2. **ワークフロー**
   - cron を `30 22 * * *`（7:30 JST、予備）にずらす
   - 最初に `guard` ジョブを置く。schedule で起動したときだけ、今日（JST）すでに main で成功した実行があるかを GitHub API で調べ、あれば本体をスキップする
   - workflow_dispatch（Cloudflare・手動）は常に実行する
   - `concurrency`（キャンセルしない）で実行を直列にし、Cloudflare 起動の実行中に予備が重なっても、終わってから判定する
   - 権限は `actions: read` を追加する
3. **失敗時の動き**: Cloudflare 起動の実行が失敗（LINE 送信失敗を含む）した場合、成功した実行がないので、予備の cron がもう一度送る

## 運用上の注意
- GitHub トークンには有効期限がある（最長 1 年）。切れても予備の cron で届くが、時刻は遅れる。更新手順は README に書く
- Worker のデプロイは `wrangler deploy`（Workers のコマンドなので、エージェント検出による切り替えの対象外）
