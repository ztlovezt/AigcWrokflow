/**
 * MiniMax 大模型调用（OpenAI Chat Completions 兼容）。
 *
 * 用途：T2「一句话搭白模」的 AI authoring 通道 —— 由模型生成 Kiln 程序源码，
 * 渲染仍走本地 Kiln 引擎（离线、无密钥）。Toonflow 自带 agent 路径保持不变；
 * 这是**新增**的直连调用方式。
 *
 * 接口口径（platform.minimax.cn/docs/api-reference/text-chat-openai，2026-12-10 核对）：
 * - POST {base}/v1/chat/completions，`Authorization: Bearer <key>`；
 * - model 枚举含 `MiniMax-M3.1-Flash`；M3.1-Flash 强制开启 thinking
 *   （`reasoning_split=false` 会 400）⇒ 思考内容在 `reasoning_content`，
 *   `content` 为干净正文；
 * - 响应错误看 `base_resp.status_code`（0 = 成功）。
 *
 * 密钥纪律：API key **只**从环境变量 `MINIMAX_API_KEY` 读取（用户提供的
 * 安全配置注入），不写入代码、文档、日志或错误信息；未配置 ⇒ fail-closed。
 */
import { error } from "@/lib/responseFormat";

/** 可调的默认值：思考深度 high（M3.1-Flash 默认 max，成本高；high 足够写程序）。 */
const defaultReasoningEffort = "high";
const defaultMaxCompletionTokens = 65536;
const defaultTimeoutMs = 300_000;

export class MinimaxError extends Error {
  readonly reasonCode: string;
  constructor(reasonCode: string, message: string) {
    super(message);
    this.reasonCode = reasonCode;
  }
}

export type MinimaxMessage = { role: "system" | "user" | "assistant"; content: string };

export type MinimaxChatInput = {
  messages: MinimaxMessage[];
  model?: string;
  reasoningEffort?: string;
  maxCompletionTokens?: number;
  timeoutMs?: number;
};

/** 取安全配置里的密钥（只读 env；不打印、不落盘）。 */
function readApiKey(): string {
  const apiKey = (process.env.MINIMAX_API_KEY ?? "").trim();
  if (!apiKey) {
    throw new MinimaxError(
      "key_missing",
      "未配置 MINIMAX_API_KEY —— 请由用户提供并通过安全配置（环境变量）注入；"
      + "密钥不写入代码或文档",
    );
  }
  return apiKey;
}

/** 调 MiniMax 对话补全，返回助手正文（thinking 已拆分，不含 <think> 标签）。 */
export async function callMinimaxChat(input: MinimaxChatInput): Promise<string> {
  const apiKey = readApiKey();
  const baseUrl = (process.env.MINIMAX_BASE_URL ?? "https://api.minimax.cn")
    .replace(/\/+$/, "");
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), input.timeoutMs ?? defaultTimeoutMs);
  let response: Response;
  try {
    response = await fetch(`${baseUrl}/v1/chat/completions`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${apiKey}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        model: input.model ?? "MiniMax-M3.1-Flash",
        messages: input.messages,
        reasoning_effort: input.reasoningEffort ?? defaultReasoningEffort,
        max_completion_tokens: input.maxCompletionTokens ?? defaultMaxCompletionTokens,
        stream: false,
      }),
      signal: controller.signal,
    });
  } catch (err) {
    clearTimeout(timer);
    const detail = err instanceof Error ? err.message : String(err);
    throw new MinimaxError("network_error", `MiniMax 请求失败：${detail}`);
  }
  clearTimeout(timer);
  if (!response.ok) {
    throw new MinimaxError(
      "http_error",
      `MiniMax 返回 HTTP ${response.status}（不透传响应体，避免密钥/敏感信息泄漏）`,
    );
  }
  const payload = await response.json() as {
    choices?: { message?: { content?: string } }[];
    base_resp?: { status_code?: number; status_msg?: string };
  };
  const statusCode = payload.base_resp?.status_code ?? 0;
  if (statusCode !== 0) {
    throw new MinimaxError(
      "api_error",
      `MiniMax 业务错误 status_code=${statusCode}：${payload.base_resp?.status_msg ?? ""}`,
    );
  }
  const content = payload.choices?.[0]?.message?.content ?? "";
  if (!content.trim()) {
    throw new MinimaxError("empty_content", "MiniMax 返回正文为空");
  }
  return content;
}

/** 剥掉模型可能带的 markdown 代码栅栏，取纯程序文本。 */
export function stripCodeFence(text: string): string {
  const fence = text.match(/```[a-zA-Z]*\s*\n([\s\S]*?)```/);
  const body = fence ? fence[1] : text;
  return body.trim();
}

export function minimaxFailureResponse(err: unknown) {
  const reasonCode = err instanceof MinimaxError ? err.reasonCode : "internal_error";
  const message = err instanceof Error ? err.message : String(err);
  return error(message, { reason_code: reasonCode }, reasonCode === "key_missing" ? 400 : 502);
}
