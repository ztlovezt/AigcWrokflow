import { Router } from "express";
import { z } from "zod";
import { validateFields } from "@/lib/middleware";
import { success } from "@/lib/responseFormat";
import u from "@/utils";
import { filmBridgeProjectId, filmBridgeWrite } from "@/agent/bridge/filmBridge";
import { invalidateDirectorMode, requireHostWorkbench } from "@/agent/dsh/planAndBranchBridge";

/** 切换双模式（classic ⇄ director_master）。 */
export default Router().post("/", validateFields({
  directory: z.string().min(1).max(4096),
  mode: z.enum(["classic", "director_master"]),
}), async (req, res) => {
  requireHostWorkbench(req);
  const { directory, mode } = req.body as { directory: string; mode: "classic" | "director_master" };
  const cwd = await u.workspace.resolveWorkspace(req, directory);
  const projectId = await filmBridgeProjectId(cwd);
  invalidateDirectorMode(cwd);
  res.set("Cache-Control", "no-store").json(success(await filmBridgeWrite("master/mode", { project_id: projectId, mode })));
});
