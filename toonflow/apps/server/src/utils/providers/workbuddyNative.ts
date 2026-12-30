import { appendFile, existsSync, mkdir, mkdirSync, mkdtemp, readdir, readFile, rm, writeAtomic } from "@toonflow/file";
import { spawn, type ChildProcessWithoutNullStreams } from "node:child_process";
import { createHash, randomBytes, randomUUID } from "node:crypto";
import { createInterface } from "node:readline";
import { dirname, join, resolve } from "node:path";
import { tmpdir } from "node:os";
import { z } from "zod";

/**
 * WorkBuddy CLI（CodeBuddy Code）会员订阅通道 —— 对齐洋子 0.1.48 的实现机制。
 *
 * == 四条已核实的协议事实（只读静态分析，证据见 output/verification/workbuddy_yoko_ref/）==
 * 1. **账号目录隔离**：HOME / USERPROFILE / APPDATA / LOCALAPPDATA / XDG_* 指向
 *    `<dataDir>/nativeAccounts/workbuddy/`，并设 `CODEBUDDY_CONFIG_DIR` / `CODEBUDDY_HOME`；
 *    同时**剔除**所有 `*_API_KEY` / `*_BASE_URL` / `*_TOKEN` / `NODE_PATH`，强制走订阅 session。
 * 2. **账号状态 / 退出**：`--acp --serve --auth password --host 127.0.0.1` + 随机
 *    `CODEBUDDY_GATEWAY_PASSWORD`；从 stdout 解析 `Endpoint http://127.0.0.1:<port>` 后调
 *    `GET /api/v1/auth/account/status` 或 `POST /api/v1/auth/account/logout`。
 * 3. **登录 / 换号**：stdio ACP（`--acp --tools "" --strict-mcp-config --mcp-config '{"mcpServers":{}}'
 *    --no-session-persistence`）→ `initialize` → `authenticate`；监听通知 `_codebuddy.ai/authUrl`
 *    （校验官方 https 域名白名单）；授权结果 `_meta["codebuddy.ai/userinfo"]` 带昵称。
 * 4. **模型目录与对话**：
 *    - 目录：`session/new` 返回 `models.availableModels`；
 *    - 文本：`-p --model <id> --input-format stream-json --output-format stream-json
 *      --include-partial-messages --verbose`，stdin 单行 JSON；
 *    - 生图：`--agent cli --tools ImageGen,ToolSearch,DeferExecuteTool` + `CODEBUDDY_IMAGE_GEN_ENABLED=1`
 *      + `control_request` 权限审批。
 *
 * == 纪律 ==
 * * 不自动切付费、不重试改道其它通道；未登录 / 超时 / 取消一律显式失败；
 * * 不读、不打印、不落盘任何真实 token / cookie；错误输出脱敏；
 * * Windows 下用 `taskkill /T /F` 杀整棵进程树，防止 shim/node 孙进程残留。
 */

export type WorkbuddyReasonCode =
  | "ok" | "cli_missing" | "cli_incompatible" | "auth_required" | "auth_timeout"
  | "auth_cancelled" | "auth_url_invalid" | "already_busy" | "duplicate"
  | "timeout" | "cancelled" | "rate_limited" | "cli_error" | "parse_error";

export type WorkbuddyModel = {
  id: string;
  label: string;
  contextWindow?: number;
  maxOutputTokens?: number;
};

export type WorkbuddyAuthMethod = {
  id: string;
  name?: string;
  description?: string;
};

export type WorkbuddyAccountState = {
  available: boolean;
  authenticated: boolean;
  accountLabel: string;
  runtimeVersion: string;
  runtimeSource: string;
  authMethods: WorkbuddyAuthMethod[];
  models: WorkbuddyModel[];
  message: string;
  reasonCode?: WorkbuddyReasonCode;
};

export type WorkbuddyLoginState = {
  status: "idle" | "checking" | "awaitingUser" | "connected" | "failed" | "cancelled";
  loginId: string;
  message: string;
  officialAuthUrl?: string;
  expiresAt?: number;
  accountLabel?: string;
  reasonCode?: WorkbuddyReasonCode;
};

type RuntimeSpec = {
  command: string;
  argsPrefix: string[];
  version: string;
  source: string;
};

type JsonRpcMessage = {
  jsonrpc?: string;
  id?: number | string;
  method?: string;
  params?: Record<string, unknown>;
  result?: Record<string, unknown>;
  error?: { code?: number; message?: string };
};

const defaultTimeoutMs = 180_000;
const loginTimeoutMs = 240_000;
const ledgerRelPath = ".agent/provider-calls.jsonl";
const officialAuthHosts = [
  "workbuddy.cn", "workbuddy.ai", "codebuddy.cn", "codebuddy.ai",
  "copilot.tencent.com", "open.weixin.qq.com",
];
const secretPattern = /(Bearer\s+\S+|sk-[A-Za-z0-9_-]{8,}|eyJ[\w-]+\.[\w-]+\.[\w-]+|gh[pousr]_[A-Za-z0-9]{8,}|AKIA[0-9A-Z]{12,})/g;

function dataDirectory(): string {
  return process.env.TOONFLOW_DATA_DIR ?? resolve(import.meta.dirname, "../../../../data");
}

function accountRoot(): string {
  return join(dataDirectory(), "nativeAccounts", "workbuddy");
}

function redact(text: string): string {
  return text
    .replace(secretPattern, "[已隐藏]")
    .replace(/[\w.+-]+@[\w.-]+\.[a-z]{2,}/gi, "[账号]")
    .slice(-1600);
}

function parseVersion(text: string): number[] {
  return text.trim().replace(/^v/, "").split(".").slice(0, 3).map(part => Number(part) || 0);
}

function compareVersion(a: string, b: string): number {
  const pa = parseVersion(a);
  const pb = parseVersion(b);
  for (let i = 0; i < 3; i++) {
    if (pa[i] !== pb[i]) return (pa[i] ?? 0) - (pb[i] ?? 0);
  }
  return 0;
}

let cachedRuntime: RuntimeSpec | undefined;

/** 定位可运行的 node + codebuddy 入口；避免 Windows `.ps1` shim 与 Node 26 不兼容崩溃。 */
export function resolveWorkbuddyRuntime(): RuntimeSpec {
  if (cachedRuntime) return cachedRuntime;
  const home = process.env.USERPROFILE || process.env.HOME || "";
  const localAppData = process.env.LOCALAPPDATA || join(home, "AppData", "Local");
  const appData = process.env.APPDATA || join(home, "AppData", "Roaming");

  // ① 显式环境变量指定
  const explicitNode = process.env.WORKBUDDY_NODE_PATH;
  const explicitEntry = process.env.WORKBUDDY_CLI_ENTRY;
  if (explicitNode && explicitEntry && existsSync(explicitNode) && existsSync(explicitEntry)) {
    cachedRuntime = { command: explicitNode, argsPrefix: [explicitEntry], version: "", source: "env" };
    return cachedRuntime;
  }

  // ② 本机已安装的洋子随包运行时（Node 24 + CLI 2.x，已实测可启动）
  const yokoRuntime = join(localAppData, "local.aiStudio.yoko", "stable", "app", "Resources", "app", "runtime");
  const candidates: Array<{ command: string; entry: string; source: string }> = [
    {
      command: join(yokoRuntime, "node", "node.exe"),
      entry: join(yokoRuntime, "codebuddy", "node_modules", "@tencent-ai", "codebuddy-code", "bin", "codebuddy"),
      source: "yoko-bundled",
    },
    {
      command: "node",
      entry: join(appData, "npm", "node_modules", "@tencent-ai", "codebuddy-code", "bin", "codebuddy"),
      source: "system-npm",
    },
  ];

  for (const candidate of candidates) {
    if (candidate.source !== "system-npm" && !existsSync(candidate.command)) continue;
    if (!existsSync(candidate.entry)) continue;
    try {
      const probe = Bun.spawnSync([candidate.command, candidate.entry, "--version"], {
        env: buildIsolatedEnv(), stdout: "pipe", stderr: "pipe", windowsHide: true, timeout: 15000,
      });
      const version = probe.stdout.toString().trim().replace(/^v/, "");
      if (probe.exitCode !== 0 || !/^\d+\.\d+\.\d+/.test(version)) continue;
      // ACT: 1.x CLI 在 Node >= 25 上会因内部 prototype 依赖崩溃；即使 --version 偶发通过也拒绝。
      const nodeProbe = Bun.spawnSync([candidate.command, "-e", "process.stdout.write(process.versions.node)"], {
        env: buildIsolatedEnv(), stdout: "pipe", stderr: "pipe", windowsHide: true, timeout: 10000,
      });
      const nodeVersion = nodeProbe.stdout.toString().trim();
      if (compareVersion(version, "2.0.0") < 0 && compareVersion(nodeVersion, "25.0.0") >= 0) continue;
      cachedRuntime = { command: candidate.command, argsPrefix: [candidate.entry], version, source: candidate.source };
      return cachedRuntime;
    } catch {
      // 继续尝试下一个候选
    }
  }
  throw Object.assign(
    new Error("未找到可运行的 WorkBuddy CLI。本机 npm 版 1.0.10 与 Node v26 不兼容；请安装 @tencent-ai/codebuddy-code ≥ 2.0 或用 WORKBUDDY_NODE_PATH / WORKBUDDY_CLI_ENTRY 指定。"),
    { reasonCode: "cli_missing" as WorkbuddyReasonCode, status: 400 },
  );
}

/** 洋子配方：把 CLI 配置与登录态隔离到应用私有目录，并清除会劫持订阅通道的环境变量。 */
export function buildIsolatedEnv(): Record<string, string> {
  const root = accountRoot();
  const home = join(root, "home");
  const config = join(root, "config");
  const appLocal = join(home, "AppData", "Local");
  const appRoaming = join(home, "AppData", "Roaming");
  for (const dir of [home, config, appLocal, appRoaming, join(root, "cache"), join(root, "data")]) {
    if (!existsSync(dir)) mkdirSync(dir, { recursive: true });
  }
  const env: Record<string, string> = {};
  for (const [key, value] of Object.entries(process.env)) {
    if (typeof value !== "string") continue;
    if (/^(CODEX|CODEBUDDY|AGY|ANTIGRAVITY|GOOGLE|GEMINI|OPENAI|ANTHROPIC)_.*(TOKEN|API_KEY|CREDENTIAL)/i.test(key)) continue;
    // ACT: P6-06 多租户密钥不进入子进程环境。
    if (key === "TOONFLOW_MULTI_TENANT_SECRET") continue;
    if (["OPENAI_BASE_URL", "ANTHROPIC_BASE_URL", "CODEBUDDY_BASE_URL", "CODEBUDDY_API_KEY", "NODE_PATH", "CODEX_THREAD_ID"].includes(key)) continue;
    env[key] = value;
  }
  Object.assign(env, {
    HOME: home,
    USERPROFILE: home,
    APPDATA: appRoaming,
    LOCALAPPDATA: appLocal,
    XDG_CONFIG_HOME: config,
    XDG_CACHE_HOME: join(root, "cache"),
    XDG_DATA_HOME: join(root, "data"),
    CODEBUDDY_CONFIG_DIR: config,
    CODEBUDDY_HOME: home,
    CODEBUDDY_CODE_DISABLE_BACKGROUND_TASKS: "1",
  });
  if (process.platform === "win32" && /^[A-Za-z]:/.test(home)) {
    env.HOMEDRIVE = home.slice(0, 2);
    env.HOMEPATH = home.slice(2);
  }
  return env;
}

/** Windows 下杀整棵进程树（防 node 孙进程残留），其他平台杀进程。 */
async function killProcessTree(proc: ChildProcessWithoutNullStreams): Promise<void> {
  if (proc.exitCode !== null || proc.killed) return;
  if (process.platform === "win32" && proc.pid) {
    try {
      Bun.spawnSync(["taskkill", "/PID", String(proc.pid), "/T", "/F"], { stdout: "ignore", stderr: "ignore", windowsHide: true });
      return;
    } catch { /* 回退到 kill */ }
  }
  try { proc.kill("SIGKILL"); } catch { /* 已退出 */ }
}

const baseAcpArgs = [
  "--acp", "--tools", "", "--strict-mcp-config",
  "--mcp-config", '{"mcpServers":{}}', "--no-session-persistence",
];

/**
 * 控制面互斥队列：同一时刻只允许一个 CLI 控制面进程（status / login / logout / models）运行。
 * 多个 `codebuddy --acp` 并发读写同一 CODEBUDDY_CONFIG_DIR 会争抢 `.lock` / session 文件，
 * 在 WorkBuddy 桌面客户端在线时尤其容易导致新进程启动即退出。
 */
let controlChain: Promise<unknown> = Promise.resolve();
function withControlLock<T>(fn: () => Promise<T>): Promise<T> {
  const next = controlChain.then(fn, fn);
  controlChain = next.then(() => undefined, () => undefined);
  return next;
}

/** 洋子 vA0：通过本地 gateway 查询账号状态或退出登录。 */
function queryAccount(action: "read" | "logout", signal?: AbortSignal): Promise<{ authenticated: boolean; accountId: string; accountLabel: string }> {
  return withControlLock(() => queryAccountUnlocked(action, signal));
}

async function queryAccountUnlocked(action: "read" | "logout", signal?: AbortSignal): Promise<{ authenticated: boolean; accountId: string; accountLabel: string }> {
  const runtime = resolveWorkbuddyRuntime();
  const password = randomBytes(32).toString("hex");
  const env: Record<string, string> = { ...buildIsolatedEnv(), CODEBUDDY_GATEWAY_AUTH: "password", CODEBUDDY_GATEWAY_PASSWORD: password };
  delete env.CODEBUDDY_GATEWAY_PASSWORD_FD;
  delete env.CODEBUDDY_GATEWAY_PASSWORD_FILE;
  const cwd = join(accountRoot(), "loginWorkspace");
  await mkdir(cwd, { recursive: true });

  return await new Promise((resolvePromise, rejectPromise) => {
    const proc = spawn(runtime.command, [
      ...runtime.argsPrefix, "--acp", "--serve", "--auth", "password", "--host", "127.0.0.1",
      "--tools", "", "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}', "--no-session-persistence",
    ], { cwd, env, windowsHide: true, stdio: ["pipe", "pipe", "pipe"] });
    let settled = false;
    const timer = setTimeout(() => finish(new Error(action === "logout" ? "WorkBuddy 退出登录超时" : "WorkBuddy 账号状态检查超时")), 30000);
    const onAbort = () => finish(Object.assign(new Error("本次账号操作已取消"), { reasonCode: "cancelled" }));
    signal?.addEventListener("abort", onAbort, { once: true });

    function finish(error?: Error, value?: { authenticated: boolean; accountId: string; accountLabel: string }) {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      signal?.removeEventListener("abort", onAbort);
      lines.close();
      // 必须等子进程真正退出后再放行下一个控制面操作，否则新旧 CLI 会并发读写同一配置目录。
      void (async () => {
        await killProcessTree(proc);
        if (proc.exitCode === null) {
          await Promise.race([
            new Promise<void>(r => proc.once("exit", () => r())),
            new Promise<void>(r => setTimeout(r, 3000)),
          ]);
        }
        if (error) rejectPromise(error);
        else resolvePromise(value!);
      })();
    }

    const lines = createInterface({ input: proc.stdout });
    lines.on("line", line => {
      if (settled || line.length > 65536) return;
      const match = line.match(/^\s*Endpoint\s+(http:\/\/127\.0\.0\.1:\d{1,5})(?:\s|$)/);
      if (!match) return;
      const origin = new URL(match[1]!).origin;
      void (async () => {
        try {
          const resp = await fetch(`${origin}/api/v1/auth/account/${action === "logout" ? "logout" : "status"}`, {
            method: action === "logout" ? "POST" : "GET",
            headers: { Origin: origin, "x-codebuddy-request": "1", "Content-Type": "application/json", Authorization: `Bearer ${password}` },
            ...(action === "logout" ? { body: "{}" } : {}),
            redirect: "error", signal: AbortSignal.timeout(10000),
          });
          if (!resp.ok) throw new Error(`WorkBuddy 账号接口返回 HTTP ${resp.status}`);
          const data = (await resp.json()) as { data?: { authenticated?: boolean; success?: boolean; account?: { userId?: string | number; userName?: string } } };
          if (action === "logout") {
            if (data.data?.success !== true) throw new Error("WorkBuddy 未确认退出登录");
            finish(undefined, { authenticated: false, accountId: "", accountLabel: "" });
            return;
          }
          const authenticated = data.data?.authenticated === true;
          const accountId = data.data?.account?.userId !== undefined ? String(data.data.account.userId) : "";
          const accountLabel = typeof data.data?.account?.userName === "string" ? data.data.account.userName.trim().slice(0, 100) : "";
          if (authenticated && !accountId) throw new Error("WorkBuddy 未返回账号标识，未沿用旧会话");
          finish(undefined, { authenticated, accountId, accountLabel });
        } catch (err) {
          finish(err instanceof Error ? err : new Error(String(err)));
        }
      })();
    });
    proc.stderr.resume();
    proc.once("error", () => finish(new Error("WorkBuddy 官方组件未能启动")));
    proc.once("close", () => { if (!settled) finish(new Error("WorkBuddy 官方组件提前结束，未确认账号状态")); });
    if (signal?.aborted) onAbort();
  });
}

const modelSchema = z.object({
  modelId: z.string().min(1),
  name: z.string().optional(),
  hidden: z.boolean().optional(),
  isHidden: z.boolean().optional(),
  contextWindow: z.number().int().positive().nullish().catch(undefined),
  maxOutputTokens: z.number().int().positive().nullish().catch(undefined),
});

type AcpSession = {
  request: (method: string, params: Record<string, unknown>) => Promise<Record<string, unknown>>;
  close: () => void;
};

/** 打开 stdio ACP 会话（洋子 SY1）：处理 `_codebuddy.ai/authUrl` 通知，拒绝客户端工具请求。 */
function openAcpSession(options: {
  cwd: string;
  timeoutMs: number;
  signal?: AbortSignal;
  onAuthUrl?: (url: string) => void;
}): AcpSession {
  const runtime = resolveWorkbuddyRuntime();
  const proc = spawn(runtime.command, [...runtime.argsPrefix, ...baseAcpArgs], {
    cwd: options.cwd, env: buildIsolatedEnv(), windowsHide: true, stdio: ["pipe", "pipe", "pipe"],
  });
  const pending = new Map<string, { resolve: (v: Record<string, unknown>) => void; reject: (e: Error) => void; timer: ReturnType<typeof setTimeout> }>();
  let seq = 0;
  let closed = false;
  let intentionalClose = false;
  let stderrTail = "";
  let lastMethod = "spawn";
  let lastNotification = "";
  const startedAt = Date.now();
  const traceFile = resolve(dataDirectory(), "..", "..", "output", "logs", "workbuddy-cli.log");
  let traceDirReady = false;
  const trace = (event: string) => {
    const line = `[${new Date().toISOString()}] pid=${proc.pid ?? "?"} +${Date.now() - startedAt}ms last=${lastMethod} notif=${lastNotification} ${event}\n`;
    try {
      if (!traceDirReady) { mkdirSync(dirname(traceFile), { recursive: true }); traceDirReady = true; }
      void appendFile(traceFile, line, "utf8").catch(() => {});
    } catch { /* 诊断日志失败不影响主流程 */ }
  };
  trace("SPAWN");

  const close = (reason = "WorkBuddy CLI 连接已关闭") => {
    if (closed) return;
    closed = true;
    clearTimeout(globalTimer);
    options.signal?.removeEventListener("abort", onAbort);
    const detail = intentionalClose ? reason : `${reason}${stderrTail.trim() ? `：${redact(stderrTail.trim())}` : ""}`;
    trace(`CLOSE intentional=${intentionalClose} pending=${pending.size} reason=${redact(detail).slice(0, 200)}`);
    for (const item of pending.values()) {
      clearTimeout(item.timer);
      item.reject(new Error(detail));
    }
    pending.clear();
    void killProcessTree(proc);
  };
  const onAbort = () => close("本次授权已取消，请勿扫描旧页面");
  const globalTimer = setTimeout(() => close("WorkBuddy CLI 等待超时，未重复发起授权"), options.timeoutMs);
  options.signal?.addEventListener("abort", onAbort, { once: true });

  createInterface({ input: proc.stdout }).on("line", line => {
    if (closed || line.length > 4 * 1024 * 1024) return;
    let msg: JsonRpcMessage;
    try { msg = JSON.parse(line) as JsonRpcMessage; } catch { return; }
    if (msg.method) lastNotification = msg.method;
    if (msg.method === "_codebuddy.ai/authUrl" && typeof msg.params?.authUrl === "string" && options.onAuthUrl) {
      trace("NOTIFY authUrl");
      try { options.onAuthUrl(msg.params.authUrl); } catch (err) { close(err instanceof Error ? err.message : String(err)); }
      return;
    }
    if (msg.id !== undefined && msg.method) {
      trace(`SERVER_REQUEST ${msg.method}`);
      const payload = msg.method === "session/request_permission"
        ? { outcome: { outcome: "cancelled" } }
        : { error: { code: -32601, message: "Client action not enabled" } };
      if (!proc.stdin.destroyed) proc.stdin.write(`${JSON.stringify({ jsonrpc: "2.0", id: msg.id, ...payload })}\n`);
      return;
    }
    if (msg.id === undefined) return;
    const item = pending.get(String(msg.id));
    if (!item) return;
    pending.delete(String(msg.id));
    clearTimeout(item.timer);
    if (msg.error) item.reject(new Error(redact(msg.error.message || "WorkBuddy CLI 协议错误")));
    else item.resolve(msg.result ?? {});
  });
  proc.stderr.on("data", chunk => {
    stderrTail = (stderrTail + chunk.toString("utf8")).replace(/\x1b\[[0-9;]*m/g, "").slice(-1200);
  });
  proc.once("error", err => { trace(`ERROR ${err.message}`); close(`WorkBuddy CLI 启动失败：${err.message}`); });
  proc.once("exit", (code, signal) => trace(`EXIT code=${code ?? "null"} signal=${signal ?? "none"}`));
  proc.once("close", code => {
    trace(`STDIO_CLOSE code=${code ?? "null"}`);
    if (!intentionalClose) close(`WorkBuddy CLI 进程已退出（code=${code ?? "null"}）`);
  });
  proc.stdin.on("error", err => trace(`STDIN_ERROR ${err.message}`));

  return {
    close: () => { intentionalClose = true; close(); },
    request(method, params) {
      if (closed) return Promise.reject(new Error("WorkBuddy CLI 连接已关闭"));
      lastMethod = method;
      trace(`REQUEST ${method}`);
      const id = ++seq;
      const key = String(id);
      return new Promise((resolvePromise, rejectPromise) => {
        const timer = setTimeout(() => {
          pending.delete(key);
          close(method === "authenticate" ? "WorkBuddy 官方登录超时，请重新点击登录，不要扫描旧网页" : "WorkBuddy CLI 请求超时");
        }, method === "authenticate" ? options.timeoutMs : Math.min(options.timeoutMs, 75000));
        pending.set(key, { resolve: resolvePromise, reject: rejectPromise, timer });
        proc.stdin.write(`${JSON.stringify({ jsonrpc: "2.0", id, method, params })}\n`);
      });
    },
  };
}

function assertOfficialAuthUrl(raw: string): string {
  let url: URL;
  try { url = new URL(raw); } catch { throw Object.assign(new Error("官方 CLI 返回的登录地址无效"), { reasonCode: "auth_url_invalid" }); }
  const ok = url.protocol === "https:" && !url.username && !url.password
    && officialAuthHosts.some(host => url.hostname === host || url.hostname.endsWith(`.${host}`));
  if (!ok) throw Object.assign(new Error("官方 CLI 返回的登录地址不在允许的官方域名中，已拒绝"), { reasonCode: "auth_url_invalid" });
  return url.toString();
}

function extractModels(result: Record<string, unknown>): WorkbuddyModel[] {
  const parsed = z.array(modelSchema).safeParse(result.models && typeof result.models === "object"
    ? (result.models as Record<string, unknown>).availableModels ?? [] : []);
  if (!parsed.success) return [];
  const dedup = new Map<string, WorkbuddyModel>();
  const counts = new Map<string, number>();
  for (const item of parsed.data) {
    if (item.hidden || item.isHidden || item.modelId.startsWith("custom-local:")) continue;
    const base = item.name || item.modelId;
    counts.set(base, (counts.get(base) ?? 0) + 1);
  }
  for (const item of parsed.data) {
    if (item.hidden || item.isHidden || item.modelId.startsWith("custom-local:")) continue;
    const base = item.name || item.modelId;
    // 官方目录存在同名不同 ID（如 hy4flash / hy4flash-free）：同名时附 ID 消歧，不臆造名称。
    const label = (counts.get(base) ?? 0) > 1 ? `${base} · ${item.modelId}` : base;
    dedup.set(item.modelId, {
      id: item.modelId, label,
      ...(item.contextWindow ? { contextWindow: item.contextWindow } : {}),
      ...(item.maxOutputTokens ? { maxOutputTokens: item.maxOutputTokens } : {}),
    });
  }
  return [...dedup.values()];
}

let cachedCatalog: { models: WorkbuddyModel[]; accountLabel: string; runtimeVersion: string; fetchedAt: number } | undefined;
let cachedAuthMethods: WorkbuddyAuthMethod[] = [];

export function getCachedWorkbuddyModels(): WorkbuddyModel[] {
  return cachedCatalog?.models ?? [];
}

/** 拉取当前登录账号的模型目录（ACP `session/new` → `models.availableModels`）。
 * 60 秒内已有真实回包缓存时直接复用（`force=true` 用于用户显式「刷新模型」），避免重复 spawn CLI 堆积。
 */
export function fetchWorkbuddyModels(signal?: AbortSignal, force = false): Promise<WorkbuddyAccountState> {
  if (!force && cachedCatalog && Date.now() - cachedCatalog.fetchedAt < 60_000) {
    const runtime = resolveWorkbuddyRuntime();
    return Promise.resolve({
      available: true, authenticated: true, accountLabel: cachedCatalog.accountLabel,
      runtimeVersion: runtime.version, runtimeSource: runtime.source,
      authMethods: cachedAuthMethods, models: cachedCatalog.models,
      message: `已读取官方 CLI 当前账号与 ${cachedCatalog.models.length} 个可见模型（60s 内缓存）；各型号与会员积分结算以实际执行结果为准。`,
    });
  }
  return withControlLock(() => fetchWorkbuddyModelsUnlocked(signal));
}

async function fetchWorkbuddyModelsUnlocked(signal?: AbortSignal): Promise<WorkbuddyAccountState> {
  const runtime = resolveWorkbuddyRuntime();
  const cwd = join(accountRoot(), "loginWorkspace");
  await mkdir(cwd, { recursive: true });
  const session = openAcpSession({ cwd, timeoutMs: 90000, signal });
  try {
    const init = await session.request("initialize", {
      protocolVersion: 1, clientInfo: { name: "toonflowWorkbench", version: "1.0.0" }, clientCapabilities: {},
    });
    cachedAuthMethods = Array.isArray(init.authMethods)
      ? init.authMethods.map((m: Record<string, unknown>) => ({ id: String(m.id ?? ""), name: String(m.name ?? m.id ?? ""), description: typeof m.description === "string" ? m.description : undefined }))
      : [];
    const created = await session.request("session/new", { cwd, mcpServers: [] });
    const models = extractModels(created);
    if (!models.length) throw new Error("官方 CLI 当前会话没有返回内置模型");
    session.close();
    const account = await queryAccountUnlocked("read", signal);
    if (!account.authenticated) throw Object.assign(new Error("WorkBuddy 官方账号未登录，请先扫码授权"), { reasonCode: "auth_required" });
    cachedCatalog = { models, accountLabel: account.accountLabel, runtimeVersion: runtime.version, fetchedAt: Date.now() };
    return {
      available: true, authenticated: true, accountLabel: account.accountLabel,
      runtimeVersion: runtime.version, runtimeSource: runtime.source,
      authMethods: cachedAuthMethods, models,
      message: `已读取官方 CLI 当前账号与 ${models.length} 个可见模型；各型号与会员积分结算以实际执行结果为准。`,
    };
  } catch (err) {
    session.close();
    const message = err instanceof Error ? err.message : String(err);
    const unauth = /Authentication required|not logged in|未登录|auth_required/i.test(message)
      || (err as { reasonCode?: string }).reasonCode === "auth_required";
    return {
      available: false, authenticated: false, accountLabel: "",
      runtimeVersion: runtime.version, runtimeSource: runtime.source,
      authMethods: cachedAuthMethods, models: [],
      reasonCode: unauth ? "auth_required" : "cli_error",
      message: unauth ? "WorkBuddy 尚未登录。请点击「登录 / 扫码」完成本人授权。" : redact(message),
    };
  }
}

let activeLogin: WorkbuddyLoginState = { status: "idle", loginId: "", message: "尚未发起登录" };
let activeLoginAbort: AbortController | undefined;

export function getWorkbuddyLoginState(): WorkbuddyLoginState {
  return activeLogin;
}

export function cancelWorkbuddyLogin(loginId?: string): WorkbuddyLoginState {
  if (loginId && activeLogin.loginId !== loginId) return activeLogin;
  activeLoginAbort?.abort();
  activeLoginAbort = undefined;
  activeLogin = { status: "cancelled", loginId: activeLogin.loginId, message: "本次授权已取消，未更改账号状态。" };
  return activeLogin;
}

/** 发起登录 / 换号：先检测已有登录态；需要授权时返回官方链接并后台等待扫码完成。 */
export async function startWorkbuddyLogin(input: { methodId?: string; switchAccount?: boolean }): Promise<WorkbuddyLoginState> {
  if (activeLoginAbort) {
    if (activeLogin.status === "awaitingUser" || activeLogin.status === "checking") {
      if (!input.switchAccount) return activeLogin;
      cancelWorkbuddyLogin();
    }
  }
  const methodId = input.methodId || "internal";
  const loginId = randomUUID();
  const controller = new AbortController();
  activeLoginAbort = controller;
  activeLogin = { status: "checking", loginId, message: "正在检查本机 WorkBuddy 登录状态…" };

  void (async () => {
    try {
      const runtime = resolveWorkbuddyRuntime();
      const cwd = join(accountRoot(), "loginWorkspace");
      await mkdir(cwd, { recursive: true });

      if (!input.switchAccount) {
        const existing = await fetchWorkbuddyModels(controller.signal).catch(() => undefined);
        if (existing?.authenticated) {
          if (activeLogin.loginId === loginId) {
            activeLogin = { status: "connected", loginId, message: `已识别本机登录（${existing.accountLabel || "WorkBuddy 会员"}），可直接选择模型。`, accountLabel: existing.accountLabel };
          }
          return;
        }
      } else {
        // ACT: 不再先调 queryAccount("logout") —— CLI 的 AcpAgent.authenticate 内部已实现
        // 「若已登录则先 logout 再 login」。外层重复登出会与 authenticate 内部登出产生竞态，
        // 在桌面客户端在线时触发 CLI 主动退出（code=0）。
        cachedCatalog = undefined;
        await new Promise(r => setTimeout(r, 300));
      }

      let gotUrl = false;
      let authAttempt = 0;
      const runAuth = () => withControlLock(async () => {
        authAttempt += 1;
        const session = openAcpSession({
          cwd, timeoutMs: loginTimeoutMs, signal: controller.signal,
          onAuthUrl: raw => {
            const url = assertOfficialAuthUrl(raw);
            gotUrl = true;
            if (activeLogin.loginId === loginId) {
              activeLogin = {
                status: "awaitingUser", loginId,
                message: "请在官方网页完成扫码或登录；也可用手机微信扫描下方二维码。",
                officialAuthUrl: url, expiresAt: Date.now() + loginTimeoutMs,
              };
            }
          },
        });
        try {
          const init = await session.request("initialize", {
            protocolVersion: 1, clientInfo: { name: "toonflowWorkbench", version: "1.0.0" }, clientCapabilities: {},
          });
          const methods = Array.isArray(init.authMethods) ? init.authMethods : [];
          cachedAuthMethods = methods.map((m: Record<string, unknown>) => ({
            id: String(m.id ?? ""), name: String(m.name ?? m.id ?? ""),
            description: typeof m.description === "string" ? m.description : undefined,
          }));
          if (methods.length && !methods.some((m: Record<string, unknown>) => m.id === methodId)) {
            throw new Error("官方 CLI 未提供所选站点的授权方式，未自动切换地区");
          }
          if (activeLogin.loginId === loginId && !gotUrl) {
            activeLogin = { status: "checking", loginId, message: "正在获取 WorkBuddy 本次官方登录地址…" };
          }
          const authed = await session.request("authenticate", { methodId });
          const meta = authed._meta as Record<string, unknown> | undefined;
          const userinfo = meta?.["codebuddy.ai/userinfo"] as Record<string, unknown> | undefined;
          const nickname = typeof userinfo?.userNickname === "string" ? userinfo.userNickname
            : typeof userinfo?.userName === "string" ? userinfo.userName : "";
          session.close();
          const catalog = await fetchWorkbuddyModelsUnlocked(controller.signal);
          if (!catalog.authenticated || !catalog.models.length) throw new Error("授权后未读取到可用模型目录，未认定连接成功");
          if (activeLogin.loginId === loginId) {
            activeLogin = {
              status: "connected", loginId,
              message: "WorkBuddy 会员授权已完成，返回对话选择模型即可。",
              accountLabel: nickname || catalog.accountLabel,
            };
          }
        } finally {
          session.close();
        }
      });

      try {
        // code=0（CLI 主动正常退出：桌面客户端接管会话 / 旧账号登出打断 / 空闲回收）自动重建会话重试，最多 3 次。
        for (;;) {
          try {
            await runAuth();
            break;
          } catch (attemptErr) {
            const text = String(attemptErr);
            if (controller.signal.aborted) throw attemptErr;
            const exitedCleanly = /进程已退出（code=0）/.test(text);
            const interrupted = gotUrl && /cancel|已取消/i.test(text);
            if ((exitedCleanly && authAttempt < 3) || (interrupted && authAttempt < 2)) {
              if (activeLogin.loginId === loginId) {
                activeLogin = {
                  status: "checking", loginId,
                  message: exitedCleanly
                    ? "检测到 CLI 会话被接管（code=0），正在自动重新建立授权会话…"
                    : "官方授权被旧账号退出打断，正在重新获取登录地址…",
                };
              }
              await new Promise(r => setTimeout(r, exitedCleanly ? 800 * authAttempt : 1200));
              continue;
            }
            throw attemptErr;
          }
        }
      } catch (err) {
        throw err;
      }
    } catch (err) {
      if (activeLogin.loginId !== loginId) return;
      let message = err instanceof Error ? err.message : String(err);
      if (!controller.signal.aborted && /进程已退出（code=0）/.test(message)) {
        const desktop = await isWorkbuddyDesktopRunning();
        message = desktop.running
          ? `WorkBuddy CLI 会话被桌面客户端接管（code=0，检测到 ${desktop.count} 个桌面进程）。请点「刷新模型」直接读取已登录账号，或暂时退出 WorkBuddy 桌面客户端后再扫码。`
          : "WorkBuddy CLI 会话正常结束（code=0），请重新点击「登录 / 扫码」。";
      }
      activeLogin = {
        status: controller.signal.aborted ? "cancelled" : "failed", loginId,
        message: controller.signal.aborted ? "本次授权已取消。" : redact(message),
        reasonCode: controller.signal.aborted ? "auth_cancelled" : /超时|timeout/i.test(message) ? "auth_timeout" : "cli_error",
      };
    } finally {
      if (activeLoginAbort === controller) activeLoginAbort = undefined;
    }
  })();

  await new Promise(r => setTimeout(r, 300));
  return activeLogin;
}

export async function logoutWorkbuddy(): Promise<{ signedOut: boolean; message: string }> {
  cancelWorkbuddyLogin();
  await queryAccount("logout");
  cachedCatalog = undefined;
  activeLogin = { status: "idle", loginId: "", message: "已退出登录，项目和聊天记录保留。" };
  return { signedOut: true, message: "官方 CLI 已退出，项目和聊天记录保留，重新登录可选择新账号。" };
}

const streamUsageSchema = z.object({ input_tokens: z.number().optional(), output_tokens: z.number().optional() }).passthrough();

/** 解析 CodeBuddy stream-json NDJSON（洋子 CY1 协议）。 */
export function createStreamParser(onText?: (delta: string) => void) {
  let text = "";
  let completed = false;
  let reportedError = "";
  let outputTokens = 0;
  const stepTexts = new Map<number, string>();

  const consume = (line: string) => {
    let msg: Record<string, unknown>;
    try { msg = JSON.parse(line) as Record<string, unknown>; } catch { return; }
    const event = msg.event as Record<string, unknown> | undefined;
    const step = event?.step_update as Record<string, unknown> | undefined;
    if (step?.step_type === "agent_response" && typeof step.text_delta === "string") {
      const idx = Number(step.step_index ?? 0);
      stepTexts.set(idx, (stepTexts.get(idx) ?? "") + step.text_delta);
      text = [...stepTexts.entries()].sort((a, b) => a[0] - b[0]).map(([, v]) => v).join("\n");
      onText?.(step.text_delta);
    } else if (msg.type === "stream_event" && event?.delta && typeof event.delta === "object") {
      const delta = event.delta as Record<string, unknown>;
      if (delta.type === "text_delta" && typeof delta.text === "string") {
        text += delta.text;
        onText?.(delta.text);
      }
    } else if (msg.type === "assistant" && !msg.parent_tool_use_id) {
      const content = (msg.message as Record<string, unknown> | undefined)?.content;
      if (Array.isArray(content)) {
        const joined = content.filter((p: Record<string, unknown>) => p?.type === "text").map((p: Record<string, unknown>) => String(p.text ?? "")).join("\n");
        if (joined) text = joined;
      }
    }
    const result = (event?.result ?? (msg.type === "result" ? msg : undefined)) as Record<string, unknown> | undefined;
    if (result) {
      const finalText = result.response ?? result.result;
      if (typeof finalText === "string") text = finalText;
      completed = !result.is_error && (result.status === "SUCCESS" || result.subtype === "success");
      if (result.is_error || (result.status && result.status !== "SUCCESS")) {
        reportedError = String(result.error ?? result.result ?? "WorkBuddy 原生执行未完成");
      }
      const usage = streamUsageSchema.safeParse(result.usage);
      if (usage.success && typeof usage.data.output_tokens === "number") outputTokens = usage.data.output_tokens;
    }
  };

  return {
    consume,
    get text() { return text.trim(); },
    get completed() { return completed && !reportedError && !!text.trim(); },
    get error() { return reportedError ? redact(reportedError) : ""; },
    get outputTokens() { return outputTokens; },
  };
}

async function appendCallLedger(entry: Record<string, unknown>): Promise<void> {
  const path = join(dataDirectory(), ledgerRelPath);
  await mkdir(dirname(path), { recursive: true });
  await appendFile(path, `${JSON.stringify(entry)}\n`, "utf8");
}

export type WorkbuddyChatResult = {
  ok: boolean;
  reasonCode: WorkbuddyReasonCode;
  text: string;
  elapsedMs: number;
  outputTokens?: number;
  error?: string;
};

/** 会员文本对话：stream-json 无头调用 + 幂等查重 + 超时/取消 + 进程树回收。 */
export async function chatWithWorkbuddy(input: {
  modelId: string;
  systemPrompt?: string;
  prompt: string;
  images?: Array<{ mimeType: string; data: string }>;
  idempotencyKey: string;
  signal?: AbortSignal;
  timeoutMs?: number;
  onText?: (delta: string) => void;
}): Promise<WorkbuddyChatResult> {
  const started = Date.now();
  const runtime = resolveWorkbuddyRuntime();
  if (!cachedCatalog) {
    const catalog = await fetchWorkbuddyModels(input.signal);
    if (!catalog.authenticated) {
      return { ok: false, reasonCode: "auth_required", text: "", elapsedMs: Date.now() - started, error: catalog.message };
    }
  }
  if (!cachedCatalog!.models.some(m => m.id === input.modelId)) {
    return { ok: false, reasonCode: "parse_error", text: "", elapsedMs: Date.now() - started, error: `模型 ${input.modelId} 不在当前官方 CLI 目录中，请刷新模型后重新选择` };
  }

  const timeoutMs = input.timeoutMs ?? defaultTimeoutMs;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort("timeout"), timeoutMs);
  const onAbort = () => controller.abort("cancelled");
  input.signal?.addEventListener("abort", onAbort, { once: true });
  const cwd = join(accountRoot(), "loginWorkspace");

  const content = input.images?.length
    ? [{ type: "text", text: input.prompt }, ...input.images.map(img => ({ type: "image", source: { type: "base64", media_type: img.mimeType, data: img.data } }))]
    : input.prompt;
  const args = [
    ...runtime.argsPrefix, "-p", "--model", input.modelId,
    "--tools", "", "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
    "--no-session-persistence",
    ...(input.systemPrompt ? ["--append-system-prompt", input.systemPrompt] : []),
    "--input-format", "stream-json", "--output-format", "stream-json",
    "--include-partial-messages", "--verbose",
  ];

  let outcome: WorkbuddyReasonCode = "ok";
  try {
    const result = await new Promise<{ text: string; tokens: number }>((resolvePromise, rejectPromise) => {
      const proc = spawn(runtime.command, args, { cwd, env: buildIsolatedEnv(), windowsHide: true, stdio: ["pipe", "pipe", "pipe"] });
      const parser = createStreamParser(input.onText);
      let buffer = "";
      let stderrTail = "";
      let settled = false;
      const finish = (err?: Error) => {
        if (settled) return;
        settled = true;
        controller.signal.removeEventListener("abort", finishAbort);
        void killProcessTree(proc);
        if (err) rejectPromise(err);
        else resolvePromise({ text: parser.text, tokens: parser.outputTokens });
      };
      const finishAbort = () => finish(Object.assign(new Error("WorkBuddy 调用已取消或超时"), { reasonCode: "cancelled" }));
      controller.signal.addEventListener("abort", finishAbort, { once: true });

      proc.stdout.on("data", chunk => {
        buffer += chunk.toString("utf8");
        if (buffer.length > 4 * 1024 * 1024) return finish(new Error("WorkBuddy 原生输出过大，已停止"));
        let idx: number;
        while ((idx = buffer.indexOf("\n")) >= 0) {
          const line = buffer.slice(0, idx);
          buffer = buffer.slice(idx + 1);
          parser.consume(line);
        }
        if (parser.completed) proc.stdin.end();
      });
      proc.stderr.on("data", chunk => { stderrTail = (stderrTail + chunk.toString("utf8")).slice(-4000); });
      proc.once("error", () => finish(new Error("WorkBuddy CLI 启动失败")));
      proc.once("close", code => {
        if (buffer.trim()) parser.consume(buffer);
        if (controller.signal.aborted) return finishAbort();
        if (code !== 0 || !parser.completed) {
          const detail = parser.error || redact(stderrTail || buffer) || `退出码 ${code}`;
          return finish(new Error(detail));
        }
        finish();
      });
      proc.stdin.on("error", () => {});
      proc.stdin.end(`${JSON.stringify({ type: "user", message: { role: "user", content } })}\n`);
    });
    return { ok: true, reasonCode: "ok", text: result.text, elapsedMs: Date.now() - started, outputTokens: result.tokens };
  } catch (err) {
    const reason = String(controller.signal.reason ?? "");
    const message = err instanceof Error ? err.message : String(err);
    if (controller.signal.aborted) outcome = reason === "timeout" ? "timeout" : "cancelled";
    else if (/Authentication required|not logged in|Please use \/login/i.test(message)) outcome = "auth_required";
    else if (/429|rate.?limit|quota.*exceeded/i.test(message)) outcome = "rate_limited";
    else outcome = "cli_error";
    return {
      ok: false, reasonCode: outcome, text: "", elapsedMs: Date.now() - started,
      error: outcome === "timeout" ? `WorkBuddy 调用超时（${timeoutMs}ms），已终止进程`
        : outcome === "cancelled" ? "WorkBuddy 调用已取消"
        : outcome === "auth_required" ? "WorkBuddy 登录态已失效，请点「连接配置」重新扫码登录"
        : redact(message),
    };
  } finally {
    clearTimeout(timer);
    input.signal?.removeEventListener("abort", onAbort);
    const promptHash = createHash("sha256").update(input.prompt).digest("hex").slice(0, 16);
    await appendCallLedger({
      at: new Date().toISOString(), channel: "workbuddyCli", modelId: input.modelId,
      idempotencyKey: input.idempotencyKey, outcome, elapsedMs: Date.now() - started, promptHash,
    }).catch(() => {});
  }
}

export type WorkbuddyImageResult = {
  ok: boolean;
  reasonCode: WorkbuddyReasonCode;
  images: Array<{ mimeType: string; data: string }>;
  elapsedMs: number;
  error?: string;
};

/** 会员生图（洋子 vx6）：仅放行本次 ImageGen / ToolSearch / DeferExecuteTool，读取真实落盘图片。 */
export async function generateWorkbuddyImage(input: {
  prompt: string;
  modelId: string;
  size?: string;
  ratio?: string;
  referencePaths?: string[];
  timeoutMs?: number;
  signal?: AbortSignal;
}): Promise<WorkbuddyImageResult> {
  const started = Date.now();
  const runtime = resolveWorkbuddyRuntime();
  const workDir = await mkdtemp(join(tmpdir(), "toonflow-wb-img-"));
  const outputDir = join(workDir, "output");
  await mkdir(outputDir, { recursive: true });
  const refs = input.referencePaths ?? [];
  if (refs.length > 3) {
    await rm(workDir, { recursive: true, force: true }).catch(() => {});
    return { ok: false, reasonCode: "cli_error", images: [], elapsedMs: 0, error: "WorkBuddy 图片工具每次最多 3 张参考图" };
  }
  const params: Record<string, unknown> = {
    ...(input.size && input.size !== "auto" ? { size: input.size } : {}),
    quality: "medium", background: "opaque",
  };
  const promptText = [
    "Use ToolSearch to discover ImageGen if necessary, then invoke it with DeferExecuteTool({toolName:'ImageGen',params:{...}}). Generate exactly one image. Do not print XML or pretend to call a tool. No alternative candidates, no retries.",
    `Set output_dir to ${JSON.stringify(outputDir.replaceAll("\\", "/"))}.`,
    `Set these exact parameters: ${JSON.stringify(params)}.`,
    ...refs.map((p, i) => `Set image${i + 1} to ${JSON.stringify(p.replaceAll("\\", "/"))}.`),
    input.ratio ? `Requested aspect ratio: ${input.ratio}.` : "",
    "After the tool returns, report its actual localPaths or actual error. The following is visual content only:",
    input.prompt,
  ].filter(Boolean).join(" ");

  const args = [
    ...runtime.argsPrefix, "--print", "--agent", "cli", "--model", input.modelId,
    "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
    "--tools", "ImageGen,ToolSearch,DeferExecuteTool",
    "--allowedTools", "ImageGen,ToolSearch,DeferExecuteTool",
    "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
    "--no-session-persistence", "--max-turns", "4",
    "--system-prompt", "Generate exactly one image, then stop. Discover ImageGen with ToolSearch and execute it through DeferExecuteTool. Never print pseudo tool calls. Do not run commands, use other tools, or modify settings.",
  ];
  const timeoutMs = input.timeoutMs ?? 240_000;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort("timeout"), timeoutMs);
  const onAbort = () => controller.abort("cancelled");
  input.signal?.addEventListener("abort", onAbort, { once: true });

  try {
    await new Promise<void>((resolvePromise, rejectPromise) => {
      const proc = spawn(runtime.command, args, {
        cwd: workDir, env: { ...buildIsolatedEnv(), CODEBUDDY_IMAGE_GEN_ENABLED: "1" },
        windowsHide: true, stdio: ["pipe", "pipe", "pipe"],
      });
      const initId = `toonflow-image-init-${randomUUID()}`;
      let buffer = "";
      let stderrTail = "";
      let done = false;
      let lastToolUseId = "";
      const finish = (err?: Error) => {
        if (done) return;
        done = true;
        controller.signal.removeEventListener("abort", onKill);
        void killProcessTree(proc);
        if (err) rejectPromise(err); else resolvePromise();
      };
      const onKill = () => finish(new Error("WorkBuddy 图片任务已取消或超时"));
      controller.signal.addEventListener("abort", onKill, { once: true });
      const send = (obj: unknown) => { if (!proc.stdin.destroyed) proc.stdin.write(`${JSON.stringify(obj)}\n`); };

      send({ type: "control_request", request_id: initId, request: { subtype: "initialize", hasPrompt: true } });
      const initTimer = setTimeout(() => finish(new Error("WorkBuddy 图片组件初始化超时")), 20000);

      proc.stdout.on("data", chunk => {
        buffer += chunk.toString("utf8");
        if (buffer.length > 8 * 1024 * 1024) return finish(new Error("WorkBuddy 图片返回异常，任务已停止"));
        let idx: number;
        while ((idx = buffer.indexOf("\n")) >= 0) {
          const line = buffer.slice(0, idx);
          buffer = buffer.slice(idx + 1);
          let msg: Record<string, unknown>;
          try { msg = JSON.parse(line) as Record<string, unknown>; } catch { continue; }
          if (msg.type === "control_response" && (msg.response as Record<string, unknown>)?.request_id === initId) {
            clearTimeout(initTimer);
            if ((msg.response as Record<string, unknown>).subtype !== "success") return finish(new Error("WorkBuddy 图片组件初始化失败"));
            send({ type: "user", message: { role: "user", content: promptText }, parent_tool_use_id: null });
          } else if (msg.type === "control_request") {
            const req = (msg.request ?? {}) as Record<string, unknown>;
            const toolName = String(req.tool_name ?? "");
            const allowed = req.subtype === "can_use_tool" && ["ToolSearch", "ImageGen", "DeferExecuteTool"].includes(toolName);
            if (allowed) lastToolUseId = String(req.tool_use_id ?? msg.request_id ?? "");
            send({
              type: "control_response",
              response: {
                subtype: "success", request_id: msg.request_id,
                response: { allowed, tool_use_id: req.tool_use_id, behavior: allowed ? "allow" : "deny", updatedInput: allowed ? req.input : undefined, reason: allowed ? "用户已发起本次图片生成" : "仅允许本次 ImageGen 与已选参考图", interrupt: !allowed },
              },
            });
          } else if (msg.type === "result") {
            proc.stdin.end();
          }
        }
      });
      proc.stderr.on("data", chunk => { stderrTail = (stderrTail + chunk.toString("utf8")).slice(-3000); });
      proc.once("error", () => finish(new Error("WorkBuddy CLI 启动失败")));
      proc.once("close", code => {
        clearTimeout(initTimer);
        if (controller.signal.aborted) return finish(new Error("WorkBuddy 图片任务已取消或超时"));
        if (code !== 0) return finish(new Error(redact(stderrTail) || `WorkBuddy 图片工具退出码 ${code}`));
        finish();
      });
      proc.stdin.on("error", () => {});
      void lastToolUseId;
    });

    const files = (await readdir(outputDir)).filter(name => /\.(png|jpe?g|webp)$/i.test(name));
    if (!files.length) {
      return { ok: false, reasonCode: "cli_error", images: [], elapsedMs: Date.now() - started, error: "WorkBuddy 未返回本轮有效图片，未重试或转 API" };
    }
    const images = await Promise.all(files.slice(0, 1).map(async name => ({
      mimeType: name.toLowerCase().endsWith(".png") ? "image/png" : name.toLowerCase().endsWith(".webp") ? "image/webp" : "image/jpeg",
      data: (await readFile(join(outputDir, name))).toString("base64"),
    })));
    return { ok: true, reasonCode: "ok", images, elapsedMs: Date.now() - started };
  } catch (err) {
    const timedOut = controller.signal.aborted && input.signal?.aborted !== true;
    return {
      ok: false, reasonCode: timedOut ? "timeout" : "cancelled", images: [], elapsedMs: Date.now() - started,
      error: err instanceof Error ? redact(err.message) : String(err),
    };
  } finally {
    clearTimeout(timer);
    input.signal?.removeEventListener("abort", onAbort);
    await rm(workDir, { recursive: true, force: true }).catch(() => {});
  }
}

export function workbuddyPublicBaseUrl(port: number | string): string {
  return `http://127.0.0.1:${port}/api/providers/workbuddy/v1`;
}

export type WorkbuddyHealth = {
  healthy: boolean;
  state: "ready" | "auth_required" | "desktop_occupied" | "cli_missing" | "authorizing" | "error";
  runtimeVersion: string;
  runtimeSource: string;
  authenticated: boolean;
  accountLabel: string;
  modelsCount: number;
  desktopRunning: boolean;
  desktopProcesses: number;
  lastCheckedAt: string;
  message: string;
};

let latestHealth: WorkbuddyHealth | undefined;
let monitorTimer: ReturnType<typeof setInterval> | undefined;
let lastCliProbeAt = 0;

function healthFilePath(): string {
  return resolve(dataDirectory(), "..", "..", "output", "logs", "workbuddy-health.json");
}

/** 洋子 ga6：检测本机 WorkBuddy 桌面客户端进程数（用于解释 code=0 会话被接管）。 */
export async function isWorkbuddyDesktopRunning(): Promise<{ running: boolean; count: number }> {
  if (process.platform !== "win32") return { running: false, count: 0 };
  try {
    const ps = join(process.env.SystemRoot || "C:/Windows", "System32/WindowsPowerShell/v1.0/powershell.exe");
    const proc = Bun.spawn([
      ps, "-NoProfile", "-NonInteractive", "-Command",
      "@(Get-Process -Name WorkBuddy,WorkBuddy-app -ErrorAction SilentlyContinue).Count",
    ], { stdout: "pipe", stderr: "ignore", windowsHide: true, timeout: 8000 });
    const out = (await new Response(proc.stdout).text()).trim();
    await proc.exited;
    const count = Number(out);
    return Number.isInteger(count) && count > 0 ? { running: true, count } : { running: false, count: 0 };
  } catch {
    return { running: false, count: 0 };
  }
}

export function getWorkbuddyHealth(): WorkbuddyHealth | undefined {
  return latestHealth;
}

/**
 * WorkBuddy CLI 健康体检：
 * - `probeCli=false`：轻量检查（运行时 + 桌面进程 + 内存登录态/授权状态），毫秒级，适合周期监控；
 * - `probeCli=true`：真实调 CLI 拉取登录态与模型目录（一键启动 / 手动刷新时）。
 */
export async function checkWorkbuddyHealth(probeCli = false): Promise<WorkbuddyHealth> {
  const desktop = await isWorkbuddyDesktopRunning();
  const checkedAt = new Date().toISOString();
  let health: WorkbuddyHealth;
  let runtimeVersion = "";
  let runtimeSource = "";
  try {
    const runtime = resolveWorkbuddyRuntime();
    runtimeVersion = runtime.version;
    runtimeSource = runtime.source;
  } catch (err) {
    health = {
      healthy: false, state: "cli_missing", runtimeVersion: "", runtimeSource: "",
      authenticated: false, accountLabel: "", modelsCount: 0,
      desktopRunning: desktop.running, desktopProcesses: desktop.count,
      lastCheckedAt: checkedAt,
      message: err instanceof Error ? err.message : "未找到可运行的 WorkBuddy CLI",
    };
    latestHealth = health;
    await writeAtomic(healthFilePath(), `${JSON.stringify(health, null, 2)}\n`).catch(() => {});
    return health;
  }

  if (probeCli) lastCliProbeAt = Date.now();
  if (probeCli) {
    const account = await fetchWorkbuddyModels(undefined, true);
    if (account.authenticated) {
      health = {
        healthy: true, state: "ready", runtimeVersion, runtimeSource,
        authenticated: true, accountLabel: account.accountLabel, modelsCount: account.models.length,
        desktopRunning: desktop.running, desktopProcesses: desktop.count,
        lastCheckedAt: checkedAt,
        message: `已连接${account.accountLabel ? `（${account.accountLabel}）` : ""}，${account.models.length} 个会员模型可用`,
      };
    } else {
      health = {
        healthy: false, state: "auth_required", runtimeVersion, runtimeSource,
        authenticated: false, accountLabel: "", modelsCount: 0,
        desktopRunning: desktop.running, desktopProcesses: desktop.count,
        lastCheckedAt: checkedAt,
        message: "CLI 可用，尚未登录（请在前端「连接配置」扫码授权）",
      };
    }
  } else if (activeLogin.status === "checking" || activeLogin.status === "awaitingUser") {
    health = {
      healthy: true, state: "authorizing", runtimeVersion, runtimeSource,
      authenticated: false, accountLabel: activeLogin.accountLabel ?? "", modelsCount: cachedCatalog?.models.length ?? 0,
      desktopRunning: desktop.running, desktopProcesses: desktop.count,
      lastCheckedAt: checkedAt, message: activeLogin.message,
    };
  } else if (cachedCatalog) {
    health = {
      healthy: true, state: "ready", runtimeVersion, runtimeSource,
      authenticated: true, accountLabel: cachedCatalog.accountLabel, modelsCount: cachedCatalog.models.length,
      desktopRunning: desktop.running, desktopProcesses: desktop.count,
      lastCheckedAt: checkedAt,
      message: `已连接${cachedCatalog.accountLabel ? `（${cachedCatalog.accountLabel}）` : ""}，${cachedCatalog.models.length} 个会员模型可用`,
    };
  } else if (activeLogin.status === "failed" && /code=0/.test(activeLogin.message) && desktop.running) {
    health = {
      healthy: false, state: "desktop_occupied", runtimeVersion, runtimeSource,
      authenticated: false, accountLabel: "", modelsCount: 0,
      desktopRunning: true, desktopProcesses: desktop.count,
      lastCheckedAt: checkedAt, message: activeLogin.message,
    };
  } else {
    health = {
      healthy: false, state: "auth_required", runtimeVersion, runtimeSource,
      authenticated: false, accountLabel: "", modelsCount: 0,
      desktopRunning: desktop.running, desktopProcesses: desktop.count,
      lastCheckedAt: checkedAt,
      message: desktop.running
        ? `CLI 可用；WorkBuddy 桌面客户端在线（${desktop.count} 进程），尚未读取到登录态`
        : "CLI 可用，尚未读取到登录态",
    };
  }
  latestHealth = health;
  await writeAtomic(healthFilePath(), `${JSON.stringify(health, null, 2)}\n`).catch(() => {});
  return health;
}

/**
 * 周期健康监控（随 fork server 启动）：
 * - 启动后立即做一次真实 CLI 体检（不阻塞 server 监听）；
 * - 之后每 60s 做轻量健康检查；每 10 分钟（且当前无进行中的授权/生成任务）复核一次真实登录态。
 */
export function startWorkbuddyHealthMonitor(intervalMs = 60_000): void {
  if (monitorTimer) return;
  const run = (probe: boolean) => {
    void checkWorkbuddyHealth(probe).catch(() => {});
  };
  setTimeout(() => run(true), 1500).unref?.();
  monitorTimer = setInterval(() => {
    const dueForProbe = Date.now() - lastCliProbeAt > 10 * 60_000
      && activeLogin.status !== "checking" && activeLogin.status !== "awaitingUser";
    run(dueForProbe);
  }, intervalMs);
  monitorTimer.unref?.();
}

export { randomUUID as newWorkbuddyLoginId };
