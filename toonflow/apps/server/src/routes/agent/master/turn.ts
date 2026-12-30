import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { success } from "@/lib/responseFormat";
import u from "@/utils";
import { filmBridgeProjectId, filmBridgeWrite } from "@/agent/bridge/filmBridge";
import { extractDirectorJson, requireHostWorkbench } from "@/agent/dsh/planAndBranchBridge";

/**
 * 总导演编排回执。
 *
 * 入参可以是**模型原始输出**（``output``），也可以是**已解析的 JSON**
 * （``reply`` / ``directorActions`` / ``pendingPaidActions``）。
 * 传 ``output`` 时用兜底解析器提取 JSON（洋子 ``ajs`` 的等价物）；
 * 提取不到就交给平台端的确定性中文指令解析器（**不调用 LLM**）。
 */
export default Router().post("/", validateFields({
  directory: z.string().min(1).max(4096),
  output: z.string().max(200000).optional(),
  reply: z.string().max(200000).optional(),
  directorActions: z.array(z.record(z.string(), z.unknown())).max(50).optional(),
  pendingPaidActions: z.array(z.record(z.string(), z.unknown())).max(50).optional(),
  text: z.string().max(4000).optional().describe("确定性中文指令原文（未命中 JSON 契约时走这条）"),
}), async (req, res) => {
  requireHostWorkbench(req);
  const body = req.body as {
    directory: string; output?: string; reply?: string;
    directorActions?: Record<string, unknown>[]; pendingPaidActions?: Record<string, unknown>[]; text?: string;
  };
  const cwd = await u.workspace.resolveWorkspace(req, body.directory);
  const projectId = await filmBridgeProjectId(cwd);

  let payload: { reply?: string; directorActions?: unknown[]; pendingPaidActions?: unknown[] } = {
    reply: body.reply,
    directorActions: body.directorActions,
    pendingPaidActions: body.pendingPaidActions,
  };
  if (body.output) {
    const parsed = extractDirectorJson(body.output);
    if (parsed) {
      payload = {
        reply: typeof parsed.reply === "string" ? parsed.reply : body.reply,
        directorActions: Array.isArray(parsed.directorActions) ? parsed.directorActions : body.directorActions,
        pendingPaidActions: Array.isArray(parsed.pendingPaidActions) ? parsed.pendingPaidActions : body.pendingPaidActions,
      };
    }
  }
  // 没有 JSON 契约可用 ⇒ 走确定性中文指令解析器（不调用 LLM）。
  if (!payload.directorActions && body.text) {
    const command = (await filmBridgeWrite("master/command", { project_id: projectId, text: body.text })) as {
      directorActions?: unknown[];
    };
    payload.directorActions = command?.directorActions ?? [];
  }
  res.set("Cache-Control", "no-store").json(success(await filmBridgeWrite("master/turn", { project_id: projectId, ...payload })));
});
