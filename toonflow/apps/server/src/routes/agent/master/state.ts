import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { success } from "@/lib/responseFormat";
import u from "@/utils";
import { filmBridgeProjectId, filmBridgeRead } from "@/agent/bridge/filmBridge";
import { requireHostWorkbench } from "@/agent/dsh/planAndBranchBridge";

/** 总导演模式状态（仅限主机工作台，非本机 403）。 */
export default Router().get("/", validateFields({
  directory: z.string().min(1).max(4096),
}, "query"), async (req, res) => {
  requireHostWorkbench(req);
  const cwd = await u.workspace.resolveWorkspace(req, req.query.directory as string);
  const projectId = await filmBridgeProjectId(cwd);
  res.set("Cache-Control", "no-store").json(success(await filmBridgeRead("master/state", { project_id: projectId })));
});
