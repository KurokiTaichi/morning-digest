// 毎朝 GitHub の workflow_dispatch を呼ぶ Worker のテスト
import { test } from "node:test";
import assert from "node:assert/strict";
import worker, { dispatchWorkflow } from "../src/index.js";

const env = { GITHUB_TOKEN: "t0ken" };

test("main ブランチで morning_digest.yml の dispatch を呼ぶ", async () => {
  const calls = [];
  const fakeFetch = async (url, init) => { calls.push({ url, init }); return new Response(null, { status: 204 }); };
  await dispatchWorkflow(env, fakeFetch);
  assert.equal(calls.length, 1);
  assert.equal(calls[0].url, "https://api.github.com/repos/KurokiTaichi/morning-digest/actions/workflows/morning_digest.yml/dispatches");
  assert.equal(calls[0].init.method, "POST");
  assert.deepEqual(JSON.parse(calls[0].init.body), { ref: "main" });
  assert.equal(calls[0].init.headers.Authorization, "Bearer t0ken");
  assert.ok(calls[0].init.headers["User-Agent"]);
});

test("GitHub がエラーを返したら例外を投げる（Cloudflare のログに残す）", async () => {
  const fakeFetch = async () => new Response("Bad credentials", { status: 401 });
  await assert.rejects(() => dispatchWorkflow(env, fakeFetch), /401/);
});

test("トークン未設定なら呼ばずに例外", async () => {
  let called = false;
  await assert.rejects(() => dispatchWorkflow({}, async () => { called = true; }), /GITHUB_TOKEN/);
  assert.equal(called, false);
});

test("HTTP の入口は 404 を返す（外から起動させない）", async () => {
  const res = await worker.fetch(new Request("https://example.com/"), env);
  assert.equal(res.status, 404);
});
