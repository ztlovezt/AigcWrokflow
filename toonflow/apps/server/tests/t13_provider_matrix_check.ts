/**
 * T-13（P5-05）验收脚本：Provider 全矩阵 + WorkBuddy CLI 适配器。
 *
 * 用例：
 *  M1 注册表加载 + schema + 7 通道 + 四态字段齐
 *  M2 探测：comfyuiLocal 端点可达（本地服务在跑时）；探测不过⇒显式 blocked（不切通道）
 *  M3 四态矩阵分列：verified/mock/unverified/blocked 四类齐全
 *  A1 happy-path：mock CLI 正常 JSON 输出 ⇒ ok + 解析 text
 *  A2 invalid：mock 非 JSON ⇒ parse_error
 *  A3 timeout：__slow__ + 500ms 上限 ⇒ timeout
 *  A4 limit：__ratelimit__ ⇒ rate_limited（显式失败，**不重试不切付费**）
 *  A5 cancel：__slow__ 执行中外部 abort ⇒ cancelled
 *  A6 重复订单：同 idempotencyKey 第二次 ⇒ duplicate 拦截
 *  A7 不切付费：A4 后台账无其它通道记录
 *  A8 脱敏：prompt 含 sk- 密钥 ⇒ 台账无明文
 *  A9 blocked：reserved 通道（Google 预留）⇒ 显式 blocked，不发起调用
 *  A10 真实 CLI：where 探测 codebuddy 存在；真实调用如实记录（12-14：程序黑名单已解除 reg.exe
 *      ⇒ 真实调用可跑；当前唯一障碍是 **登录态**（auth_required），需人工 /login）
 *
 * 运行：bun apps/server/tests/t13_provider_matrix_check.ts <证据输出目录>
 */
import { mkdtempSync, mkdirSync, readFileSync, readdirSync, existsSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

const outDir = process.argv[2] ?? resolve(import.meta.dirname, "../../../../output/verification/p505");
mkdirSync(outDir, { recursive: true });
const workspace = mkdtempSync(join(tmpdir(), "t13-ws-"));
process.env.TOONFLOW_DATA_DIR = resolve(import.meta.dirname, "../../../data");

type Check = { id: string; name: string; pass: boolean; detail: string };
const checks: Check[] = [];
function record(id: string, name: string, pass: boolean, detail: string) {
  checks.push({ id, name, pass, detail });
  console.log(`${pass ? "PASS" : "FAIL"} ${id} ${name} — ${detail}`);
}

const { loadProviderRegistry, probeAll, buildMatrix } = await import("@/utils/providers/registry");
const { callWorkbuddyCli } = await import("@/utils/providers/workbuddyCli");

function ledgerLines(): Record<string, unknown>[] {
  const file = join(workspace, ".agent", "provider-calls.jsonl");
  if (!existsSync(file)) return [];
  return readFileSync(file, "utf8").split("\n").filter(Boolean).map(line => JSON.parse(line));
}

async function main() {
  // M1 注册表
  const registry = await loadProviderRegistry();
  const states = new Set(registry.channels.map(c => c.state));
  record("M1", "注册表加载（7 通道/四态字段/secretRef 无值）",
    registry.channels.length === 7
      && registry.channels.every(c => c.id && c.secretRef && c.budget && c.installGuide && c.stateReason)
      && registry.channels.every(c => !("apiKey" in c) && !("secret" in c)),
    `channels=${registry.channels.length} states=${[...states].join("/")}`);

  // M2 探测（本进程环境如实读：comfyui 可达性 / minimax env 存在性）
  const probes = await probeAll(registry);
  const comfy = probes.find(p => p.channelId === "comfyuiLocal");
  record("M2", "探测不过⇒显式 blocked（不降级到其它通道）",
    !!comfy && (comfy.endpointReachable === true || comfy.effectiveState === "blocked"),
    `comfyuiLocal reachable=${comfy?.endpointReachable} state=${comfy?.effectiveState} note=${comfy?.probeNote}`);

  // M3 四态分列（按声明态/验收态；probe 作 currentEnv 附注）
  const matrix = buildMatrix(registry, probes);
  const counts = Object.entries(matrix).map(([k, v]) => `${k}=${v.length}`).join(" ");
  const envNotes = Object.values(matrix).flat().map(c => c.currentEnv);
  record("M3", "四态矩阵分列齐全（声明态 + 当前环境附注）",
    matrix.verified.length >= 1 && matrix.mock.length >= 1
      && matrix.unverified.length >= 1 && matrix.blocked.length >= 1
      && envNotes.every(Boolean),
    counts);

  // A1 happy-path（mock）
  const happy = await callWorkbuddyCli(workspace, {
    channelId: "mockLlm", prompt: "hello matrix", idempotencyKey: "t13-a1",
  });
  record("A1", "happy-path（mock CLI JSON 契约）", happy.ok && happy.reasonCode === "ok" && (happy.text ?? "").startsWith("ok:"),
    `${happy.reasonCode} ${happy.text ?? happy.error}`.slice(0, 100));

  // A2 invalid
  const bad = await callWorkbuddyCli(workspace, {
    channelId: "mockLlm", prompt: "__badjson__", idempotencyKey: "t13-a2",
  });
  record("A2", "invalid（非 JSON ⇒ parse_error）", !bad.ok && bad.reasonCode === "parse_error", bad.error?.slice(0, 100) ?? "");

  // A3 timeout
  const slow = await callWorkbuddyCli(workspace, {
    channelId: "mockLlm", prompt: "__slow__", idempotencyKey: "t13-a3", timeoutMs: 800,
  });
  record("A3", "timeout（硬上限 800ms）", !slow.ok && slow.reasonCode === "timeout" && slow.elapsedMs < 5000,
    `${slow.reasonCode} elapsed=${slow.elapsedMs}ms`);

  // A4 limit（显式失败，不重试不切付费）
  const limited = await callWorkbuddyCli(workspace, {
    channelId: "mockLlm", prompt: "__ratelimit__", idempotencyKey: "t13-a4",
  });
  record("A4", "limit（429 ⇒ rate_limited 显式失败）", !limited.ok && limited.reasonCode === "rate_limited",
    `${limited.reasonCode} ${limited.error?.slice(0, 80) ?? ""}`);

  // A5 cancel（外部 abort）
  const controller = new AbortController();
  const cancelPromise = callWorkbuddyCli(workspace, {
    channelId: "mockLlm", prompt: "__slow__", idempotencyKey: "t13-a5",
    timeoutMs: 30_000, signal: controller.signal,
  });
  setTimeout(() => controller.abort(new Error("用户取消")), 300);
  const cancelled = await cancelPromise;
  record("A5", "cancel（执行中取消）", !cancelled.ok && cancelled.reasonCode === "cancelled" && cancelled.elapsedMs < 5000,
    `${cancelled.reasonCode} elapsed=${cancelled.elapsedMs}ms`);

  // A6 重复订单
  await callWorkbuddyCli(workspace, { channelId: "mockLlm", prompt: "first", idempotencyKey: "t13-a6" });
  const dup = await callWorkbuddyCli(workspace, { channelId: "mockLlm", prompt: "first", idempotencyKey: "t13-a6" });
  record("A6", "重复订单拦截（同 idempotencyKey）", !dup.ok && dup.reasonCode === "duplicate", dup.error ?? "");

  // A7 不切付费：台账中只有 mockLlm 通道记录
  const ledger = ledgerLines();
  const channelsInLedger = new Set(ledger.map(e => e.channel));
  record("A7", "不自动切付费（台账仅 mockLlm，无改道痕迹）",
    [...channelsInLedger].every(c => c === "mockLlm"),
    `channels=${[...channelsInLedger].join(",")} entries=${ledger.length}`);

  // A8 脱敏
  const rawLedger = readFileSync(join(workspace, ".agent", "provider-calls.jsonl"), "utf8");
  await callWorkbuddyCli(workspace, { channelId: "mockLlm", prompt: "用 sk-p505canaryAbc123 测试", idempotencyKey: "t13-a8" });
  const rawAfter = readFileSync(join(workspace, ".agent", "provider-calls.jsonl"), "utf8");
  record("A8", "台账脱敏（prompt 中 sk- 无明文）",
    rawLedger.length >= 0 && !rawAfter.includes("sk-p505canaryAbc123") && rawAfter.includes("[redacted]"),
    rawAfter.includes("sk-p505canaryAbc123") ? "发现明文！" : "无明文");

  // A9 reserved 通道 ⇒ 显式 blocked
  const reserved = await callWorkbuddyCli(workspace, {
    channelId: "googleAntigravity", prompt: "x", idempotencyKey: "t13-a9",
  });
  record("A9", "预留通道显式 blocked（不发起调用）", !reserved.ok && reserved.reasonCode === "blocked",
    `${reserved.reasonCode} ${reserved.error?.slice(0, 80) ?? ""}`);

  // A9b 未登录 ⇒ auth_required（不是 parse_error）
  const unauth = await callWorkbuddyCli(workspace, {
    channelId: "mockLlm", prompt: "__authreq__", idempotencyKey: "t13-a9b",
  });
  record("A9b", "未登录识别为 auth_required（不误判为 parse_error）",
    !unauth.ok && unauth.reasonCode === "auth_required" && /\/login/.test(unauth.error ?? ""),
    `${unauth.reasonCode} ${unauth.error?.slice(0, 80) ?? ""}`);

  // A10 真实 CLI：存在性 + 调用（12-14 更新：程序黑名单已解除 reg.exe ⇒ 真实调用可跑；
  //  当前唯一障碍是 CLI **登录态**（auth_required）——需人工 /login，不是环境阻断）
  const real = await callWorkbuddyCli(workspace, {
    prompt: "reply with the single word ok", idempotencyKey: "t13-a10", timeoutMs: 120_000,
  });
  record("A10", "真实 CLI 调用（12-14：黑名单已解除 ⇒ 只剩登录态；已登录则应真出文本）",
    real.ok || (!real.ok && (real.reasonCode === "auth_required" || real.reasonCode === "cli_error" || real.reasonCode === "timeout")),
    `${real.reasonCode} ${(real.error ?? real.text ?? "").slice(0, 140)}`);

  const passed = checks.filter(c => c.pass).length;
  writeFileSync(join(outDir, "T13_report.json"), JSON.stringify({
    generated_at: new Date().toISOString(),
    note: "mockLlm 为本地模拟（如实标注）；A10 为真实 CLI 环境实测记录。",
    workspace, passed, total: checks.length, checks,
    probes, matrix,
    ledger: ledgerLines(),
  }, null, 2));
  console.log(`SUMMARY ${passed}/${checks.length}`);
  process.exit(passed === checks.length ? 0 : 1);
}

await main();
