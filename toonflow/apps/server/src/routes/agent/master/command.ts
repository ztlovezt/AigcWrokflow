import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { success } from "@/lib/responseFormat";
import u from "@/utils";
import { filmBridgeProjectId, filmBridgeWrite } from "@/agent/bridge/filmBridge";
import { requireHostWorkbench } from "@/agent/dsh/planAndBranchBridge";

/** 确定性中文指令解析（**不调用 LLM**，不消耗算力）。 */
export default Router().post("/", validateFields({
  directory: z.string().min(1).max(4096),
  text: z.string().min(1).max(4000),
}), async (req, res) => {
  requireHostWorkbench(req);
  const { directory, text } = req.body as { directory: string; text: string };
  const cwd = await u.workspace.resolveWorkspace(req, directory);
  const projectId = await filmBridgeProjectId(cwd);
  res.set("Cache-Control", "no-store").json(success(await filmBridgeWrite("master/command", { project_id: projectId, text })));
});
