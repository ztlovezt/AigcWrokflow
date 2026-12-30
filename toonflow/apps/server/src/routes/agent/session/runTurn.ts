import { Router } from "express";
import type { AgentEvent } from "@/agent/runtime/types";
import { listAiModels } from "@/utils/ai";
import { getAgentModelConfiguration } from "@/agent/runtime/model";
import { validateFields } from "@/lib/middleware";
import { translateError, translateMessage } from "@/lib/i18n";
import u from "@/utils";
import { buildTurnPrompt, gTiSchema } from "@/agent/dsh/turnInput";
import {
  createFreeSession,
  ensureFreeSessionRoot,
  isFreeSessionRequest,
  readSessionMetaFromFile,
  registerFreeTurn,
} from "@/agent/dsh/sessions";


/**
 * 会话回合（SSE）。
 *
 * - 入参对齐 `gTi`（`message`、`attachments.extractedText`、`mentions`、`sessionKind`、
 *   `zeroSkill`、`mode`、`planAction` 等）+ `sessionFile`（定位 JSONL 会话）。
 * - 免项目（未给 `directory` 或 `sessionKind === "repair"`）⇒ `workspaceAvailable: false`：
 *   只保留对话/技能/文档能力，文件与媒体工具 fail-closed 返回明确中文原因。
 * - 事件流使用标准 SSE（`event: <type>\ndata: <json>\n\n`），事件体为 fork `AgentEvent`，
 *   首帧 `session` 事件携带 `runId` 与 `file`，供 `cancelTurn` 取消。
 */
export default Router().post("/", validateFields(gTiSchema.shape), async (req, res) => {
  if (!isFreeSessionRequest(req)) throw Object.assign(new Error("免项目会话仅限本机工作台使用"), { status: 403 });
  const input = gTiSchema.parse(req.body);

  let sessionFile = input.sessionFile;
  const isRepair = input.sessionKind === "repair";
  let cwd: string;
  let workspaceAvailable: boolean;
  if (isRepair || !input.directory) {
    const kind = isRepair ? "repair" : "standard";
    cwd = await ensureFreeSessionRoot(kind);
    workspaceAvailable = false;
    if (!sessionFile) {
      const created = await createFreeSession({ sessionKind: kind, zeroSkill: input.zeroSkill ?? false, mode: input.mode ?? "standard" });
      sessionFile = (created as { file: string }).file;
    }
  } else {
    cwd = await u.workspace.resolveWorkspace(req, input.directory);
    workspaceAvailable = true;
    if (!sessionFile) sessionFile = (await u.agent.createAgentConversation(cwd) as { file: string }).file;
  }

  // 提前解析模型（在 SSE 头写出前失败可返回标准 HTTP 错误码）。
  const models = input.providerId || input.provider
    ? []
    : await listAiModels();
  const providerId = input.providerId ?? input.provider ?? models[0]?.providerId;
  const modelId = input.modelId ?? input.model ?? (input.providerId || input.provider ? undefined : models[0]?.modelId);
  if (!providerId || !modelId) throw Object.assign(new Error("请先在设置中配置模型供应商"), { status: 400 });
  await getAgentModelConfiguration(providerId, modelId);

  const savedMeta = await readSessionMetaFromFile(cwd, sessionFile);
  const controller = new AbortController();
  let heartbeat: ReturnType<typeof setInterval> | undefined;
  let unregisterRun = () => {};
  let unregisterTurn = () => {};
  const finished = Promise.withResolvers<void>();
  const runId = crypto.randomUUID();

  const close = () => { clearInterval(heartbeat); controller.abort(new DOMException("已停止生成", "AbortError")); };
  const stop = () => { controller.abort(new DOMException("已停止生成", "AbortError")); };
  res.once("close", close);
  req.once("aborted", close);

  try {
    controller.signal.throwIfAborted();
    unregisterRun = u.agent.registerAgentRun({ runId, directory: Promise.resolve(cwd), abort: stop, finished: finished.promise });
    unregisterTurn = registerFreeTurn(cwd, sessionFile, { runId, abort: stop, finished: finished.promise });

    res.status(200).set({
      "Content-Type": "text/event-stream; charset=utf-8",
      "Cache-Control": "no-cache, no-transform",
      "Connection": "keep-alive",
      "X-Accel-Buffering": "no",
    });
    res.flushHeaders();
    const emit = (event: AgentEvent) => {
      if (res.writableEnded || res.destroyed) return;
      const payload = event.type === "error" ? { ...event, message: translateError(new Error(event.message)) } : event;
      res.write(`event: ${payload.type}\ndata: ${JSON.stringify(payload)}\n\n`);
    };
    emit({ type: "session", file: sessionFile, runId });
    heartbeat = setInterval(() => {
      if (!res.destroyed && !res.writableEnded && !res.writableNeedDrain) res.write(": keepalive\n\n");
    }, 20000);

    await u.agent.run({
      prompt: buildTurnPrompt(input),
      cwd,
      providerId,
      modelId,
      sessionFile,
      runId,
      signal: controller.signal,
      onCancel: stop,
      workspaceAvailable,
      zeroSkill: input.zeroSkill ?? savedMeta.zeroSkill,
      ...(input.mode || savedMeta.mode !== "standard" ? { mode: input.mode ?? savedMeta.mode } : {}),
      ...(input.planAction ? { planAction: input.planAction } : {}),
    }, emit);
    if (!res.writableEnded) res.write(`event: done\ndata: ${JSON.stringify({ type: "done", runId })}\n\n`);
  } catch (error) {
    if (controller.signal.aborted) {
      if (!res.writableEnded) res.write(`event: cancelled\ndata: ${JSON.stringify({ type: "cancelled", runId })}\n\n`);
    } else if (!res.headersSent) {
      throw error;
    } else if (!res.writableEnded) {
      const message = error instanceof Error ? translateError(error) : translateMessage("Agent 运行失败");
      res.write(`event: error\ndata: ${JSON.stringify({ type: "error", message, recoverable: true })}\n\n`);
    }
  } finally {
    clearInterval(heartbeat);
    res.off("close", close);
    req.off("aborted", close);
    unregisterTurn();
    unregisterRun();
    finished.resolve();
    if (!res.writableEnded) res.end();
  }
});
