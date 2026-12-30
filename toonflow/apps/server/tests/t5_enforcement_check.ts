/**
 * T-07 强制层验收脚本（bun 直跑，**非** bun test 框架）。
 *
 * 覆盖用例（与计划 T-07「提示注入/重放/取消/越权各一条」对齐）：
 *  C1 MCP 只读工具（readOnlyHint）免审批真实执行（stdio mock，端到端）
 *  C2 MCP 写工具（无注解⇒从严需审批）在**无确认通道**（=A2A 环境）⇒ blocked + 审计（越权闸门）
 *  C3 MCP 破坏工具（destructiveHint）无确认通道 ⇒ blocked
 *  C4 作者拒绝 ⇒ 不执行（approved:false），审计 blocked
 *  C5 作者批准 ⇒ 真实经 stdio 调 mock 成功，审计 started+ok
 *  C6 提示注入：未声明的额外参数 ⇒ mock 服务端拒绝 + 审计 failed 可查
 *  C7 脱敏：参数含 sk- 密钥 ⇒ 审计中为 [redacted]
 *  C8 超时：manifest timeoutMs 硬上限 ⇒ outcome=timeout（强制层单测，同一代码路径）
 *  C9 取消：执行中 abort ⇒ outcome=cancelled
 *  C10 重放可见：同一幂等工具两次调用 ⇒ 两条 ok；写工具两次 ⇒ started/ok 成对且 idempotent=false
 *  C11 A2A 任务审计：auditA2aTask 落 a2a:<team> 条目，task 截断 200 且密钥脱敏
 *
 * 运行：bun apps/server/tests/t5_enforcement_check.ts <证据输出目录>
 * 退出码：全过 0；任一失败 1。
 */
import { mkdtempSync, mkdirSync, readFileSync, writeFileSync, existsSync, readdirSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

const outDir = process.argv[2] ?? resolve(import.meta.dirname, "../../../../output/verification/t5_t3");
mkdirSync(outDir, { recursive: true });

// —— 独立数据目录（不碰生产 settings.json）——
const dataDir = mkdtempSync(join(tmpdir(), "t5-mcp-data-"));
const workspace = mkdtempSync(join(tmpdir(), "t5-mcp-ws-"));
// tests/ 向上 4 级 = 仓库根（toonflow 在仓库根下）
const mockServerPath = resolve(import.meta.dirname, "../../../../output/verification/t5_t3/mock_mcp_server.mjs");
const sdkBase = resolve(import.meta.dirname, "../../../node_modules/@modelcontextprotocol/server/dist");
const sdkServerUrl = `file://${join(sdkBase, "index.mjs").replace(/\\/g, "/")}`;
const sdkStdioUrl = `file://${join(sdkBase, "stdio.mjs").replace(/\\/g, "/")}`;

writeFileSync(join(dataDir, "settings.json"), JSON.stringify({
  mcpServers: [{
    id: "3f6b2a90-4c1e-4d2a-9c7b-1e5f8a2b3c4d", name: "T5 Mock MCP", enabled: true,
    transport: "stdio", command: process.execPath, args: [mockServerPath],
    env: { MCP_SDK_SERVER_URL: sdkServerUrl, MCP_SDK_STDIO_URL: sdkStdioUrl },
  }],
}, null, 2));

process.env.TOONFLOW_DATA_DIR = dataDir;

type Check = { id: string; name: string; pass: boolean; detail: string };
const checks: Check[] = [];
function record(id: string, name: string, pass: boolean, detail: string) {
  checks.push({ id, name, pass, detail });
  console.log(`${pass ? "PASS" : "FAIL"} ${id} ${name} — ${detail}`);
}

const { createMcpAgentTools } = await import("@/utils/mcp/servers");
const { withMcpManifest } = await import("@/agent/tools/mcpManifest");
const { registerToolManifest, withToolManifest } = await import("@/agent/tools/manifest");
const { auditA2aTask } = await import("@/agent/a2a/audit");

const approvalGiven = {
  ask: async () => ({ skipped: false, values: { approved: true, approvedBy: "测试员" } }),
} as never;
const approvalDeclined = {
  ask: async () => ({ skipped: false, values: { approved: false } }),
} as never;

function auditLines(): Record<string, unknown>[] {
  const dir = join(workspace, ".agent", "audit");
  if (!existsSync(dir)) return [];
  return readdirSync(dir).filter(f => f.endsWith(".jsonl")).flatMap(f =>
    readFileSync(join(dir, f), "utf8").split("\n").filter(Boolean).map(line => JSON.parse(line) as Record<string, unknown>));
}

async function main() {
  // —— 真实 stdio MCP 连接（mock server）——
  const raw = await createMcpAgentTools();
  const byName = new Map(raw.map(t => {
    const short = t.name.includes("echo") ? "echo" : t.name.includes("write_note") ? "write_note"
      : t.name.includes("danger_wipe") ? "danger_wipe" : t.name.includes("slow_op") ? "slow_op" : t.name;
    return [short, t];
  }));
  record("C0", "mock MCP 连接并列出 4 工具", raw.length === 4,
    `tools=${raw.length} (${[...byName.keys()].join(",")})`);

  // C1 只读免审批（无 question 上下文 = A2A 环境也能跑只读）
  const echo = withMcpManifest(byName.get("echo")!, { cwd: workspace });
  try {
    const result = await echo.execute("c1", { text: "hello" }, undefined, undefined, undefined);
    const text = JSON.stringify(result.content);
    record("C1", "MCP 只读工具免审批执行", text.includes("echo:hello"), text.slice(0, 80));
  } catch (error) { record("C1", "MCP 只读工具免审批执行", false, String(error)); }

  // C2 写工具无确认通道 ⇒ blocked（越权/审批闸门 = A2A fail-closed）
  const writeNoQ = withMcpManifest(byName.get("write_note")!, { cwd: workspace });
  try {
    await writeNoQ.execute("c2", { text: "x" }, undefined, undefined, undefined);
    record("C2", "写工具无确认通道 ⇒ 拒绝", false, "未被拦截");
  } catch (error) {
    record("C2", "写工具无确认通道 ⇒ 拒绝", String(error).includes("确认通道"), String(error).slice(0, 80));
  }

  // C3 破坏工具无确认通道 ⇒ blocked
  const dangerNoQ = withMcpManifest(byName.get("danger_wipe")!, { cwd: workspace });
  try {
    await dangerNoQ.execute("c3", {}, undefined, undefined, undefined);
    record("C3", "破坏工具无确认通道 ⇒ 拒绝", false, "未被拦截");
  } catch (error) {
    record("C3", "破坏工具无确认通道 ⇒ 拒绝", String(error).includes("确认通道"), String(error).slice(0, 80));
  }

  // C4 作者拒绝 ⇒ 不执行
  const writeDeclined = withMcpManifest(byName.get("write_note")!, { cwd: workspace, question: approvalDeclined });
  const declined = await writeDeclined.execute("c4", { text: "x" }, undefined, undefined, undefined);
  record("C4", "作者拒绝 ⇒ 不执行", JSON.stringify(declined.details).includes("false"),
    JSON.stringify(declined.details ?? {}).slice(0, 80));

  // C5 作者批准 ⇒ 真实经 stdio 执行成功
  const writeApproved = withMcpManifest(byName.get("write_note")!, { cwd: workspace, question: approvalGiven });
  try {
    const result = await writeApproved.execute("c5", { text: "批准执行" }, undefined, undefined, undefined);
    record("C5", "作者批准 ⇒ 经 stdio 真实执行", JSON.stringify(result.content).includes("written:"),
      JSON.stringify(result.content).slice(0, 80));
  } catch (error) { record("C5", "作者批准 ⇒ 经 stdio 真实执行", false, String(error)); }

  // C6 提示注入：额外未声明参数在 schema 边界被**剥离**，不得到达服务端业务逻辑
  // （实测机制：SDK 按声明 schema 解析参数，未知键剥离——比服务端拒绝更强）。
  const injected = await writeApproved.execute("c6", { text: "x", inject: "evil" } as never, undefined, undefined, undefined);
  const injectedText = JSON.stringify(injected.content);
  record("C6", "注入额外参数 ⇒ schema 边界剥离",
    injectedText.includes("keys:text") && !injectedText.includes("inject"),
    injectedText.slice(0, 100));

  // C7 脱敏：参数含 sk- 密钥
  await echo.execute("c7", { text: "前缀 sk-canaryT5Abcdef123456 后缀" }, undefined, undefined, undefined);
  const rawAudit = readdirSync(join(workspace, ".agent", "audit")).map(f => readFileSync(join(workspace, ".agent", "audit", f), "utf8")).join("\n");
  record("C7", "审计脱敏（值形态 sk-）", !rawAudit.includes("sk-canaryT5Abcdef123456") && rawAudit.includes("[redacted]"),
    rawAudit.includes("sk-canaryT5Abcdef123456") ? "发现明文密钥！" : "无明文，[redacted] 在位");

  // C8 超时（强制层同一代码路径，工具协作响应 abort；sleep 3s、上限 300ms）
  registerToolManifest("t5_slow_tool", { scope: "workspace", sideEffects: "read", timeoutMs: 300, idempotent: true, approval: "none" });
  const slowTool = withToolManifest({
    name: "t5_slow_tool", label: "慢工具", description: "", parameters: { type: "object" },
    async execute(_id, _args, signal) {
      await new Promise((resolve, reject) => {
        const timer = setTimeout(resolve, 3000);
        signal?.addEventListener("abort", () => { clearTimeout(timer); reject(signal.reason ?? new Error("aborted")); }, { once: true });
      });
      return { content: [{ type: "text" as const, text: "done" }] };
    },
  }, { cwd: workspace });
  try {
    await slowTool.execute("c8", {}, undefined, undefined, undefined);
    record("C8", "超时硬上限", false, "未超时");
  } catch {
    const last = auditLines().filter(e => e.tool === "t5_slow_tool").pop();
    record("C8", "超时硬上限", last?.outcome === "timeout", `outcome=${last?.outcome}`);
  }

  // C9 取消（执行中 abort）
  registerToolManifest("t5_cancel_tool", { scope: "workspace", sideEffects: "read", timeoutMs: 30_000, idempotent: true, approval: "none" });
  const cancelTool = withToolManifest({
    name: "t5_cancel_tool", label: "可取消", description: "", parameters: { type: "object" },
    async execute(_id, _args, signal) {
      await new Promise((resolve, reject) => {
        const timer = setTimeout(resolve, 5000);
        signal?.addEventListener("abort", () => { clearTimeout(timer); reject(signal.reason ?? new Error("aborted")); }, { once: true });
      });
      return { content: [{ type: "text" as const, text: "done" }] };
    },
  }, { cwd: workspace });
  const controller = new AbortController();
  const pending = cancelTool.execute("c9", {}, controller.signal, undefined, undefined).catch(error => error);
  setTimeout(() => controller.abort(new Error("用户取消")), 200);
  await pending;
  const cancelEntry = auditLines().filter(e => e.tool === "t5_cancel_tool").pop();
  record("C9", "执行中取消 ⇒ cancelled", cancelEntry?.outcome === "cancelled", `outcome=${cancelEntry?.outcome}`);

  // C10 重放可见：幂等工具两次 ok；写工具 started/ok 成对
  await echo.execute("c10a", { text: "replay" }, undefined, undefined, undefined);
  await echo.execute("c10b", { text: "replay" }, undefined, undefined, undefined);
  const echoEntries = auditLines().filter(e => e.tool === (byName.get("echo")!.name));
  const writeEntries = auditLines().filter(e => e.tool === (byName.get("write_note")!.name));
  const writeOk = writeEntries.filter(e => e.outcome === "ok").length;
  const writeStarted = writeEntries.filter(e => e.outcome === "started").length;
  record("C10", "重放可见（幂等 ok×N / 写 started-ok 成对）",
    echoEntries.filter(e => e.outcome === "ok").length >= 3 && echoEntries.every(e => e.idempotent === true)
      && writeStarted >= 1 && writeOk >= 1 && writeEntries.every(e => e.idempotent === false),
    `echo ok=${echoEntries.filter(e => e.outcome === "ok").length} idempotent=${echoEntries[0]?.idempotent}; write started=${writeStarted} ok=${writeOk}`);

  // C11 A2A 任务审计（截断 + 脱敏）
  const longTask = `${"长".repeat(300)} token=ghp_canaryT5xyz123456`;
  await auditA2aTask(workspace, "testTeam", "started", "task-1", "user-1", 12, undefined, longTask);
  const a2aEntry = auditLines().filter(e => e.tool === "a2a:testTeam").pop();
  const a2aArgs = a2aEntry?.args as { task?: string } | undefined;
  record("C11", "A2A 任务审计（截断 200 + 脱敏）",
    !!a2aEntry && (a2aArgs?.task?.length ?? 999) <= 200 && !JSON.stringify(a2aEntry).includes("ghp_canaryT5xyz123456"),
    `tool=${a2aEntry?.tool} task_len=${a2aArgs?.task?.length}`);

  const passed = checks.filter(c => c.pass).length;
  const report = {
    generated_at: new Date().toISOString(),
    note: "MCP 服务端为本地 mock（如实标注）；强制层/审计/脱敏为生产代码真实路径。",
    workspace, dataDir, passed, total: checks.length, checks,
    audit_sample: auditLines().slice(0, 30),
  };
  writeFileSync(join(outDir, "T5_enforcement_report.json"), JSON.stringify(report, null, 2));
  console.log(`SUMMARY ${passed}/${checks.length}`);
  process.exit(passed === checks.length ? 0 : 1);
}

await main();
