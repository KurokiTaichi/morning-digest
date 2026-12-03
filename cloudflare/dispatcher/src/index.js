// 毎朝 7:00 JST に GitHub Actions の Morning Digest を起動する Cloudflare Worker
// （GitHub の cron は数時間遅れることがあるため、Cloudflare の Cron Trigger から workflow_dispatch を呼ぶ）

const DISPATCH_URL =
  "https://api.github.com/repos/KurokiTaichi/morning-digest/actions/workflows/morning_digest.yml/dispatches";

/** GitHub の workflow_dispatch を呼ぶ。失敗したら例外を投げる */
export async function dispatchWorkflow(env, fetchImpl = fetch) {
  if (!env.GITHUB_TOKEN) {
    throw new Error("GITHUB_TOKEN が設定されていません（wrangler secret put GITHUB_TOKEN）");
  }
  const res = await fetchImpl(DISPATCH_URL, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${env.GITHUB_TOKEN}`,
      Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
      "User-Agent": "morning-digest-dispatcher",
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ ref: "main" }),
  });
  if (res.status !== 204) {
    throw new Error(`workflow_dispatch に失敗: ${res.status} ${await res.text()}`);
  }
}

export default {
  // Cron Trigger（wrangler.toml の crons）で呼ばれる
  async scheduled(_event, env, ctx) {
    ctx.waitUntil(dispatchWorkflow(env));
  },
  // 外から起動できないよう、HTTP の入口は何もしない
  async fetch() {
    return new Response("Not Found", { status: 404 });
  },
};
