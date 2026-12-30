import { appendFile, mkdir, readFile } from "@toonflow/file";
import { dirname, resolve } from "node:path";
import { resolveWorkspacePath } from "@/utils/workspace/files";
import { getChannel, loadProviderRegistry, type ProviderChannel } from "./registry";

/**
 * P5-05：WorkBuddy CLI（CodeBuddy Code）**调用适配器**。
 *
 * 口径（与 Y16 一致）：
 * * **headless 调用**：`codebuddy --print --output-format json <prompt>`，
 *   stdout 期望 JSON（含 `result`/`text` 字段）；解析失败 ⇒ 结构化错误，不猜输出；
 * * **超时/取消**：硬上限 + AbortSignal 协作取消（杀进程组）；
 * * **重复订单**：同一 `idempotencyKey` 第二次调用 ⇒ 直接拒绝（409 语义），
 *   调用台账落 `.agent/provider-calls.jsonl`（参数与输出**脱敏**后记录）；
 * * **不自动切付费**：本适配器**只**调注册表里指定的那一条通道；
 *   失败就失败，**绝不**自己改道去别的 provider；
 * * **密钥**：CLI 用自己的订阅凭证（用户自装自担）；适配器不传、不读、不记录任何密钥。
 */

export type CliCallRequest = {
  channelId?: string;
  prompt: string;
  idempotencyKey: string;
  timeoutMs?: number;
  signal?: AbortSignal;
};

export type CliReasonCode =
  | "ok" | "duplicate" | "timeout" | "cancelled" | "cli_error" | "rate_limited"
  | "parse_error" | "auth_required" | "blocked";

export type CliCallResult = {
  ok: boolean;
  reasonCode: CliReasonCode;
  text?: string;
  raw?: string;
  elapsedMs: number;
  error?: string;
};

const DEFAULT_TIMEOUT_MS = 120_000;
const LEDGER = ".agent/provider-calls.jsonl";

/** 输出脱敏（与 agent/audit 同口径的键名+值形态，最小副本避免跨层依赖）。 */
const SECRET_VALUE = /(sk-[A-Za-z0-9_-]{8,}|gh[pousr]_[A-Za-z0-9]{8,}|Bearer\s+[A-Za-z0-9._-]{12,}|AKIA[0-9A-Z]{12,})/g;
function redact(text: string): string {
  return text.replace(SECRET_VALUE, "[redacted]");
}

async function ledgerPath(cwd: string) {
  const { path } = await resolveWorkspacePath(cwd, LEDGER, true);
  return path;
}

/** 台账查重：同一 idempotencyKey 已存在 ⇒ 重复订单。 */
async function seenKey(cwd: string, key: string): Promise<boolean> {
  try {
    const raw = await readFile(await ledgerPath(cwd), "utf8");
    return raw.split("\n").some(line => line.includes(`"idempotencyKey":"${key}"`));
  } catch {
    return false;
  }
}

async function appendLedger(cwd: string, entry: Record<string, unknown>): Promise<void> {
  const path = await ledgerPath(cwd);
  await mkdir(dirname(path), { recursive: true });
  await appendFile(path, `${JSON.stringify(entry)}\n`, "utf8");
}

/** 组装 headless 调用参数（输出 JSON 契约；commandArgs 支持 `{toonflowRoot}` 占位）。 */
export function buildCliArgs(channel: ProviderChannel, prompt: string): { command: string; args: string[] } {
  const toonflowRoot = process.env.TOONFLOW_DATA_DIR
    ? resolve(process.env.TOONFLOW_DATA_DIR, "..")
    : resolve(import.meta.dirname, "../../../../..");
  const prefix = (channel.commandArgs ?? []).map(arg => arg.replace("{toonflowRoot}", toonflowRoot));
  return {
    command: channel.command ?? "codebuddy",
    args: [...prefix, "--print", "--output-format", "json", prompt],
  };
}

/** 从 CLI stdout 解析文本（JSON 契约优先，失败即 parse_error，不猜）。 */
export function parseCliOutput(stdout: string): { ok: true; text: string } | { ok: false; error: string; reasonCode?: CliReasonCode } {
  const trimmed = stdout.trim();
  if (!trimmed) return { ok: false, error: "CLI 无输出" };
  // **认证态失效单独识别**（12-14 实测：CLI 会把 "Authentication required" 打到 stdout，
  // 若按 parse_error 归类，调用方会误判成「输出格式问题」，而真相是「需重新 /login」）。
  if (/Authentication required|Session expired|Please use \/login/i.test(trimmed)) {
    return {
      ok: false,
      reasonCode: "auth_required",
      error: "CLI 未登录（需在终端执行 `codebuddy` 后用 /login 登录）",
    };
  }
  try {
    const parsed = JSON.parse(trimmed) as Record<string, unknown>;
    const text = parsed.result ?? parsed.text ?? parsed.content;
    if (typeof text === "string" && text.trim()) return { ok: true, text };
    return { ok: false, error: `CLI JSON 缺 result/text 字段（keys=${Object.keys(parsed).join(",")}）` };
  } catch {
    return { ok: false, error: `CLI 输出不是 JSON（前 120 字符：${redact(trimmed.slice(0, 120))}）` };
  }
}

/**
 * 发起一次 CLI 调用（含重复订单拦截 / 超时 / 取消 / 台账）。
 * @param cwd 工作区目录（台账落盘）
 */
export async function callWorkbuddyCli(cwd: string, request: CliCallRequest): Promise<CliCallResult> {
  const started = Date.now();
  const channelId = request.channelId ?? "workbuddyCli";
  const channel = getChannel(await loadProviderRegistry(), channelId);
  if (channel.adapter !== "workbuddyCli") {
    return { ok: false, reasonCode: "blocked", elapsedMs: 0, error: `通道 ${channelId} 不是 workbuddyCli 适配器（${channel.adapter}）` };
  }
  const timeoutMs = request.timeoutMs ?? DEFAULT_TIMEOUT_MS;

  // 重复订单：先查台账（与 P2-05 同一纪律——重复扣费先挡住再说）。
  if (await seenKey(cwd, request.idempotencyKey)) {
    const result: CliCallResult = { ok: false, reasonCode: "duplicate", elapsedMs: Date.now() - started, error: `重复订单已拦截：${request.idempotencyKey}` };
    await appendLedger(cwd, {
      at: new Date().toISOString(), channel: channelId, idempotencyKey: request.idempotencyKey,
      outcome: "duplicate", elapsedMs: result.elapsedMs, prompt: redact(request.prompt.slice(0, 200)),
    });
    return result;
  }

  const { command, args } = buildCliArgs(channel, request.prompt);
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(new Error(`CLI 调用超时（${timeoutMs}ms）`)), timeoutMs);
  const onAbort = () => controller.abort(request.signal?.reason);
  request.signal?.addEventListener("abort", onAbort, { once: true });

  let outcome: CliReasonCode = "ok";
  try {
    const proc = Bun.spawn([command, ...args], {
      stdout: "pipe", stderr: "pipe",
      signal: controller.signal,
      env: { ...process.env },
    });
    const code = await proc.exited;
    const stdout = await new Response(proc.stdout).text();
    const stderr = await new Response(proc.stderr).text();
    // 先判中止来源：进程被杀是超时/取消的结果，不是业务错误。
    if (controller.signal.aborted) {
      const timedOut = !request.signal?.aborted;
      outcome = timedOut ? "timeout" : "cancelled";
      return {
        ok: false, reasonCode: outcome, elapsedMs: Date.now() - started,
        error: timedOut ? `CLI 调用超时（${timeoutMs}ms），进程已终止` : "调用已取消",
      };
    }
    if (code !== 0) {
      const detail = redact((stderr || stdout).slice(0, 300));
      const limited = /429|rate.?limit/i.test(stderr || stdout);
      const unauth = /Authentication required|Session expired|Please use \/login/i.test(stderr + stdout);
      outcome = unauth ? "auth_required" : limited ? "rate_limited" : "cli_error";
      // 限流/错误一律**显式失败**——不重试、不改道其它通道（不自动切付费）。
      return {
        ok: false, reasonCode: outcome,
        elapsedMs: Date.now() - started,
        error: unauth
          ? "CLI 未登录（需在终端执行 `codebuddy` 后用 /login 登录）"
          : `CLI 退出码 ${code}：${detail}`,
      };
    }
    const parsed = parseCliOutput(stdout);
    if (!parsed.ok) {
      outcome = parsed.reasonCode ?? "parse_error";
      return { ok: false, reasonCode: outcome, elapsedMs: Date.now() - started, error: parsed.error, raw: redact(stdout.slice(0, 500)) };
    }
    return { ok: true, reasonCode: "ok", text: parsed.text, elapsedMs: Date.now() - started };
  } catch (error) {
    const timedOut = controller.signal.aborted && !request.signal?.aborted;
    outcome = timedOut ? "timeout" : "cancelled";
    return {
      ok: false, reasonCode: timedOut ? "timeout" : "cancelled",
      elapsedMs: Date.now() - started,
      error: error instanceof Error ? error.message : String(error),
    };
  } finally {
    clearTimeout(timer);
    request.signal?.removeEventListener("abort", onAbort);
    await appendLedger(cwd, {
      at: new Date().toISOString(), channel: channelId, idempotencyKey: request.idempotencyKey,
      outcome, elapsedMs: Date.now() - started, prompt: redact(request.prompt.slice(0, 200)),
    }).catch(() => {});
  }
}
