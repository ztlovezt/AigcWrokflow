import { Router } from "express";
import { z } from "zod";
import { randomUUID } from "node:crypto";
import { validateFields } from "@/lib/middleware";
import u from "@/utils";

const messageSchema = z.object({
  role: z.enum(["system", "user", "assistant", "tool"]),
  content: z.union([
    z.string(),
    z.array(z.object({ type: z.string(), text: z.string().optional() }).passthrough()),
  ]),
});

function partText(content: z.infer<typeof messageSchema>["content"]): string {
  if (typeof content === "string") return content;
  return content.map(part => typeof part.text === "string" ? part.text : "").filter(Boolean).join("\n");
}

function sendOpenAiError(res: import("express").Response, status: number, message: string, code: string) {
  res.status(status).json({ error: { message, type: "invalid_request_error", code } });
}

/**
 * 本机回环 OpenAI 兼容桥：`POST /api/providers/workbuddy/v1/chat/completions`。
 * 让平台 `storyboard_llm._post_chat` 与 fork `streamAi` 无需改动 HTTP 客户端即可调用 WorkBuddy CLI。
 * 安全边界：仅接受 loopback 来源；未登录 / 超时 / 取消一律返回非 200，不伪造成功回包。
 */
export default Router().post("/", validateFields({
  model: z.string().min(1).max(128),
  messages: z.array(messageSchema).min(1).max(500),
  stream: z.boolean().optional(),
  max_tokens: z.number().int().positive().max(32768).optional(),
}), async (req, res) => {
  const remote = req.socket.remoteAddress ?? "";
  if (!["127.0.0.1", "::1", "::ffff:127.0.0.1"].includes(remote)) {
    return sendOpenAiError(res, 403, "WorkBuddy 本地桥仅接受本机回环请求", "forbidden");
  }
  const messages = req.body.messages as Array<z.infer<typeof messageSchema>>;
  const systemPrompt = messages.filter(m => m.role === "system").map(m => partText(m.content)).join("\n\n");
  const dialogue = messages.filter(m => m.role !== "system");
  const lastUser = [...dialogue].reverse().find(m => m.role === "user");
  if (!lastUser) return sendOpenAiError(res, 400, "缺少 user 消息", "invalid_request");
  const history = dialogue.slice(0, -1).map(m => `${m.role === "assistant" ? "助手" : "用户"}：${partText(m.content)}`).join("\n\n");
  const prompt = history ? `以下是此前对话记录：\n${history}\n\n本轮用户请求：\n${partText(lastUser.content)}` : partText(lastUser.content);

  const controller = new AbortController();
  const onClose = () => { if (!res.writableEnded) controller.abort(); };
  req.once("aborted", onClose);

  const wantStream = req.body.stream === true;
  if (wantStream) {
    res.set({ "Content-Type": "text/event-stream; charset=utf-8", "Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no" });
    res.flushHeaders();
  }
  const sendChunk = (delta: string) => {
    if (res.writableEnded || res.destroyed) return;
    res.write(`data: ${JSON.stringify({ id: "chatcmpl-workbuddy", object: "chat.completion.chunk", created: Math.floor(Date.now() / 1000), model: req.body.model, choices: [{ index: 0, delta: { content: delta }, finish_reason: null }] })}\n\n`);
  };

  try {
    const result = await u.workbuddyNative.chatWithWorkbuddy({
      modelId: String(req.body.model),
      ...(systemPrompt ? { systemPrompt } : {}),
      prompt,
      idempotencyKey: `wb-http-${randomUUID()}`,
      signal: controller.signal,
      ...(wantStream ? { onText: sendChunk } : {}),
    });
    if (!result.ok) {
      if (wantStream) {
        res.write(`data: ${JSON.stringify({ error: { message: result.error, code: result.reasonCode } })}\n\n`);
        res.write("data: [DONE]\n\n");
        res.end();
        return;
      }
      const status = result.reasonCode === "auth_required" ? 401 : result.reasonCode === "rate_limited" ? 429 : result.reasonCode === "timeout" ? 504 : 502;
      return sendOpenAiError(res, status, result.error ?? "WorkBuddy 调用失败", result.reasonCode);
    }
    if (wantStream) {
      res.write(`data: ${JSON.stringify({ id: "chatcmpl-workbuddy", object: "chat.completion.chunk", created: Math.floor(Date.now() / 1000), model: req.body.model, choices: [{ index: 0, delta: {}, finish_reason: "stop" }] })}\n\n`);
      res.write("data: [DONE]\n\n");
      res.end();
      return;
    }
    res.json({
      id: `chatcmpl-${randomUUID()}`,
      object: "chat.completion",
      created: Math.floor(Date.now() / 1000),
      model: req.body.model,
      choices: [{ index: 0, message: { role: "assistant", content: result.text }, finish_reason: "stop" }],
      usage: { prompt_tokens: 0, completion_tokens: result.outputTokens ?? 0, total_tokens: result.outputTokens ?? 0 },
    });
  } catch (err) {
    const message = err instanceof Error ? err.message : String(err);
    if (wantStream) {
      if (!res.writableEnded) res.end();
      return;
    }
    if (!res.headersSent) sendOpenAiError(res, 500, message, "cli_error");
  } finally {
    req.off("aborted", onClose);
  }
});
